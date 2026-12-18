<#
.SYNOPSIS
    BEMP service launcher - config driven, zero hardcoded paths/ports.
    Starts Redis / ZooKeeper / Served / Adapter / Frontend (or a subset) using a
    WMI-detached process so services survive the launching session. All parameters
    come from config/config.json (+ optional config/local.json override). No literal
    paths or ports exist in this script.

.EXAMPLE
    .\start-bemp.ps1                                  # start all (default profile)
    .\start-bemp.ps1 -Profile ${BANK_CODE}              # explicit profile (value of BANK_CODE, e.g. from _shared/env-config.json)
    .\start-bemp.ps1 -Service "redis,zookeeper"        # subset
    .\start-bemp.ps1 -Service served,adapter -ForceRestart
    .\start-bemp.ps1 -Compile                         # also rebuild deploy modules
    .\start-bemp.ps1 -Status                          # report only, no start
#>

param(
    [string]$Profile,
    [string]$Service,
    [switch]$Compile,
    [switch]$SkipCompile,
    [switch]$ForceRestart,
    [switch]$Status,
    [string]$ConfigPath,
    [string]$LocalPath
)

$ErrorActionPreference = 'Continue'
# Suppress the progress-stream noise that Invoke-WebRequest emits (e.g. "正在读取 Web 响应")
$ProgressPreference = 'SilentlyContinue'

# ---- locate config ----
$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Definition
if (-not $ConfigPath) { $ConfigPath = Join-Path $scriptRoot '..\config\config.json' }
if (-not $LocalPath)  { $LocalPath  = Join-Path $scriptRoot '..\config\local.json' }
$cfgPath  = Resolve-Path $ConfigPath  -ErrorAction Stop
$locPath  = $LocalPath
$locExists = Test-Path $LocalPath
if (-not $locExists) { Write-Warning "local config not found: $LocalPath (using config.json only)" }

$cfg = Get-Content $cfgPath  -Raw -Encoding UTF8 | ConvertFrom-Json
$loc = if ($locExists) { Get-Content $locPath -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }

# ---- placeholder resolver ----
# environmentDefaults 缓存：与 start-bemp-env.ps1 共用 _shared/env-config.json 这一份真值。
# 若只读进程环境变量，批量通道会残留 ${ENV:...} 字面量（很多 BANK_*/REDIS_* 只写在
# environmentDefaults 里），随后被当作路径传给 Test-Path/WMI，报出与真实原因无关的错误。
function Remove-InlineJsonComments {
    param([Parameter(Mandatory = $true)][string]$Text)
    # 字符级扫描：只在引号外剥离 // 注释，前一个字符是 ':' 时跳过（保护 http:// 等 URL 协议）
    $sb = New-Object System.Text.StringBuilder
    $inQuote = $false; $prevChar = [char]0; $i = 0
    while ($i -lt $Text.Length) {
        $c = $Text[$i]
        if (-not $inQuote -and $c -eq '/' -and ($i + 1) -lt $Text.Length -and $Text[$i + 1] -eq '/') {
            if ($prevChar -eq ':') {
                [void]$sb.Append($c); $prevChar = $c; $i++
                [void]$sb.Append('/'); $prevChar = '/'; $i++
                continue
            }
            while ($i -lt $Text.Length -and $Text[$i] -ne "`n") { $i++ }
            continue
        }
        if ($c -eq '"' -and $prevChar -ne '\') { $inQuote = -not $inQuote }
        [void]$sb.Append($c); $prevChar = $c; $i++
    }
    return $sb.ToString()
}

function Get-BraceCountOutsideQuotes {
    param([Parameter(Mandatory = $true)][string]$Line)
    $open = 0; $close = 0; $inQuote = $false; $prevChar = [char]0
    for ($i = 0; $i -lt $Line.Length; $i++) {
        $c = $Line[$i]
        if (-not $inQuote) {
            if ($c -eq '{') { $open++ }
            elseif ($c -eq '}') { $close++ }
        }
        if ($c -eq '"' -and $prevChar -ne '\') { $inQuote = -not $inQuote }
        $prevChar = $c
    }
    return [PSCustomObject]@{ Open = $open; Close = $close }
}

function Remove-DuplicateKeysKeepLast {
    <#
    .SYNOPSIS
        与 _shared/Resolve-EnvConfig.ps1 中的同名函数保持一致：
        清洗 JSON 同一对象内的重复 key，保留最后一次出现。
    #>
    param([Parameter(Mandatory = $true)][string]$JsonText)

    $lines = @($JsonText -split "`r?`n")
    $depthTable = @(@{})
    $deleteSet  = @{}

    for ($i = 0; $i -lt $lines.Count; $i++) {
        $line = $lines[$i]
        if ($line -match '^\s*"([^"]+)"\s*:') {
            $key = $Matches[1]
            $cur = $depthTable[$depthTable.Count - 1]
            if ($cur.ContainsKey($key)) {
                $deleteSet[[int]$cur[$key]] = $true
            }
            $cur[$key] = $i
        }
        $info = Get-BraceCountOutsideQuotes $line
        for ($c = 0; $c -lt $info.Close; $c++) {
            if ($depthTable.Count -gt 1) { $depthTable = $depthTable[0..($depthTable.Count - 2)] }
        }
        for ($o = 0; $o -lt $info.Open; $o++) {
            $depthTable += @{}
        }
    }

    $kept = @()
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if (-not $deleteSet.ContainsKey($i)) { $kept += $lines[$i] }
    }
    return ($kept -join "`n")
}

$script:EnvDefaultsCache = $null
function Get-EnvDefault($name) {
    if ($null -eq $script:EnvDefaultsCache) {
        $script:EnvDefaultsCache = @{}
        $sharedCfg = Join-Path $scriptRoot '..\..\_shared\env-config.json'
        if (Test-Path $sharedCfg) {
            $jsonRaw = Get-Content $sharedCfg -Raw -Encoding UTF8
            $json = [regex]::Replace($jsonRaw, '(?m)^\s*//.*$', '')
            $json = Remove-InlineJsonComments $json
            try {
                $j = $json | ConvertFrom-Json
                if ($j.environmentDefaults) {
                    foreach ($p in $j.environmentDefaults.PSObject.Properties) {
                        if (-not $p.Name.StartsWith('_')) { $script:EnvDefaultsCache[$p.Name] = [string]$p.Value }
                    }
                }
            } catch [ArgumentException] {
                # 重复键降级：用 Remove-DuplicateKeysKeepLast 清洗后重试（后值覆盖前值）
                Write-Warning "Get-EnvDefault 检测到重复键，启用降级解析（后值覆盖前值）"
                try {
                    $jDedup = (Remove-DuplicateKeysKeepLast $json) | ConvertFrom-Json
                    if ($jDedup.environmentDefaults) {
                        foreach ($p in $jDedup.environmentDefaults.PSObject.Properties) {
                            if (-not $p.Name.StartsWith('_')) { $script:EnvDefaultsCache[$p.Name] = [string]$p.Value }
                        }
                    }
                } catch {
                    $msg = $_.Exception.Message; $errLine = -1
                    if ($msg -match 'line\s+(\d+)' -or $msg -match 'LineNumber=(\d+)') { $errLine = [int]$Matches[1] }
                    Write-Warning "Get-EnvDefault 降级解析也失败: $msg"
                    if ($errLine -gt 0) { Write-Warning "  -> error near line $errLine of cleaned JSON (source: $sharedCfg)" }
                }
            } catch {
                $msg = $_.Exception.Message; $errLine = -1
                if ($msg -match 'line\s+(\d+)' -or $msg -match 'LineNumber=(\d+)') { $errLine = [int]$Matches[1] }
                Write-Warning "Failed to parse env-config.json for environmentDefaults fallback: $msg"
                if ($errLine -gt 0) { Write-Warning "  -> error near line $errLine of cleaned JSON (source: $sharedCfg)" }
            }
        }
    }
    return $script:EnvDefaultsCache[$name]
}

function Get-ByPath($obj, $path) {
    if ($null -eq $obj -or [string]::IsNullOrEmpty($path)) { return $null }
    $cur = $obj
    foreach ($seg in ($path -split '\.')) {
        if ($null -eq $cur) { return $null }
        if ($cur -is [hashtable]) {
            if ($cur.ContainsKey($seg)) { $cur = $cur[$seg] } else { return $null }
        } elseif ($cur -is [System.Management.Automation.PSCustomObject]) {
            if ($cur.PSObject.Properties[$seg]) { $cur = $cur.$seg } else { return $null }
        } else { return $null }
    }
    return $cur
}

function Resolve-Value($val) {
    if ($null -eq $val) { return $null }
    if ($val -is [string]) {
        $s = $val
        # 收敛判据用"前后值是否相同"：MatchEvaluator 脚本块在子作用域执行，
        # 在里面给外部 $changed 赋值不会回传，多轮解析会永远只跑一轮。
        for ($i = 0; $i -lt 6; $i++) {
        $prev = $s
        $s = [regex]::Replace($s, '\$\{([^}]+)\}', {
            param($m)
            $content = $m.Groups[1].Value
            $scope = $null; $rest = $content
            if ($content.Contains(':')) {
                $idx = $content.IndexOf(':')
                $scope = $content.Substring(0, $idx)
                $rest  = $content.Substring($idx + 1)
            }
            $resolved = $null
            # config 方言大小写不统一（${ENV:X} 与 ${env:X} 并存），scope 比较必须显式
            # 小写化，否则大写方言会误入 cfg 内查找分支并残留字面量
            $scopeLower = if ($null -ne $scope) { $scope.ToLowerInvariant() } else { $null }
            if ($scopeLower -eq 'env') {
                # inline default（${ENV:VAR:default}）只按第一个 ':' 拆分：默认值本身
                # 可能含 ':'（如 Windows 盘符路径），切分会破坏默认值语义
                $envName = $rest; $envDefault = $null
                if ($rest.Contains(':')) {
                    $eidx = $rest.IndexOf(':')
                    $envName    = $rest.Substring(0, $eidx)
                    $envDefault = $rest.Substring($eidx + 1)
                }
                $resolved = [Environment]::GetEnvironmentVariable($envName)
                if ([string]::IsNullOrEmpty($resolved) -and $null -ne $envDefault) { $resolved = $envDefault }
                # 进程环境缺失时回退 _shared 的 environmentDefaults，与 start-bemp-env.ps1 行为对齐
                if ([string]::IsNullOrEmpty($resolved)) { $resolved = Get-EnvDefault $envName }
            } elseif ($scopeLower -eq 'local') {
                $resolved = Get-ByPath $loc $rest
            } else {
                # no scope or global/profiles/... -> resolve within cfg
                $resolved = Get-ByPath $cfg $content
            }
            if ($null -eq $resolved) { return $m.Value }   # leave unresolved token
            return [string]$resolved
        })
        if ($s -eq $prev) { break }
    }
    return $s
}
if ($val -is [System.Management.Automation.PSCustomObject] -or $val -is [hashtable] -or $val -is [System.Collections.IEnumerable]) {
    return Resolve-Object $val
}
return $val
}

function Resolve-Object($obj) {
    if ($obj -is [System.Management.Automation.PSCustomObject]) {
        $out = @{}
        foreach ($p in $obj.PSObject.Properties) { $out[$p.Name] = Resolve-Object $p.Value }
        return $out
    }
    if ($obj -is [hashtable]) {
        $out = @{}
        foreach ($k in $obj.Keys) { $out[$k] = Resolve-Object $obj[$k] }
        return $out
    }
    if ($obj -is [System.Collections.IEnumerable] -and $obj -isnot [string]) {
        $arr = @()
        foreach ($it in $obj) { $arr += Resolve-Object $it }
        return $arr
    }
    return Resolve-Value $obj
}

# ---- merge selected profile into services ----
function Merge-Obj($base, $override) {
    if ($null -eq $override) { return $base }
    if (($base -is [System.Management.Automation.PSCustomObject] -or $base -is [hashtable]) -and
        ($override -is [System.Management.Automation.PSCustomObject] -or $override -is [hashtable])) {
        $out = @{}
        foreach ($p in $base.PSObject.Properties) { $out[$p.Name] = $base.$($p.Name) }
        foreach ($p in $override.PSObject.Properties) {
            $bn = if ($out.ContainsKey($p.Name)) { $out[$p.Name] } else { $null }
            $out[$p.Name] = Merge-Obj $bn $override.$($p.Name)
        }
        return $out
    }
    return $override
}

# ---- 显式注入 BANK_CODE ----
# 仅作用于当前 PowerShell 进程，确保 ${ENV:BANK_CODE} 占位符能被正确解析。
# 兜底真值统一来自 _shared/env-config.json 的 environmentDefaults.BANK_CODE（唯一配置入口），
# 脚本不写死银行名；只在用户未显式设置环境变量且默认值非空时注入，避免覆盖用户自定义值。
if (-not [Environment]::GetEnvironmentVariable('BANK_CODE')) {
    $bankCodeDefault = Get-EnvDefault 'BANK_CODE'
    if (-not [string]::IsNullOrWhiteSpace($bankCodeDefault)) {
        $env:BANK_CODE = $bankCodeDefault
        Write-Host "注入 `$env:BANK_CODE = '$bankCodeDefault'（来自 _shared/env-config.json environmentDefaults，原环境变量未设置）"
    }
}

# defaultProfile 本身也是占位符（${ENV:BANK_CODE}）：不解析会拿字面量当 profile 名，
# 导致 profile 段全部取空、后续路径拼成 "ext-${ENV:BANK_PROJECT_DIR}" 这类无效值
$selectedProfile = if ($Profile) { Resolve-Value $Profile } else { Resolve-Value $cfg.defaultProfile }
if ([string]::IsNullOrEmpty($selectedProfile) -or $selectedProfile -match '\$\{') {
    Write-Error "无法解析 profile 名（defaultProfile='$($cfg.defaultProfile)'）。请设置环境变量 BANK_CODE，或在 _shared/env-config.json 的 environmentDefaults 中配置 BANK_CODE。"
    exit 2
}
Write-Host "Selected profile: $selectedProfile"

# resolve globals
$G = Resolve-Object $cfg.global
# 解析失败必须硬失败：残留的 ${ENV:...} 会被当作路径传给 Test-Path/WMI，
# 报出 "DriveNotFoundException" 这类与真实原因无关的误导性错误
$unresolvedGlobal = @()
foreach ($key in @('workspaceRoot','banksProjectPath','frontendProjectPath','javaHome','nodePath','mavenHome','logDir')) {
    if ([string]$G[$key] -match '\$\{') { $unresolvedGlobal += "global.$key=$($G[$key])" }
}
if ($unresolvedGlobal.Count -gt 0) {
    foreach ($u in $unresolvedGlobal) { Write-Error "占位符未解析: $u" }
    Write-Error "请在 _shared/env-config.json 的 environmentDefaults 中补齐上述变量，或通过环境变量注入后重试。"
    exit 2
}

# build effective services: base services <- profile.services override
$effServices = @{}
foreach ($svcName in ($cfg.services.PSObject.Properties.Name)) {
    $base = $cfg.services.$svcName
    $profSvc = Get-ByPath $cfg "profiles.$selectedProfile.services.$svcName"
    # v2 结构把服务参数直接挂在 profile 下（profiles.<bank>.<svc>），旧结构在 .services 下
    if ($null -eq $profSvc) { $profSvc = Get-ByPath $cfg "profiles.$selectedProfile.$svcName" }
    $merged = Merge-Obj $base $profSvc
    $effServices[$svcName] = Resolve-Object $merged
}
# also pull profile-level values (redis/zookeeper/frontend specifics) used at launch
$prof = Resolve-Object (Get-ByPath $cfg "profiles.$selectedProfile")
if ($null -eq $prof) {
    Write-Error "profile '$selectedProfile' 不存在于 config.json（可用: $((@($cfg.profiles.PSObject.Properties.Name)) -join ', ')）"
    exit 2
}

# ---- helpers ----
function Test-PortListening($port) {
    try {
        $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        return ($null -ne $c -and @($c).Count -gt 0)
    } catch { return $false }
}

function Stop-PortOwner($port) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    $killed = @()
    foreach ($c in $conns) {
        # NOTE: never assign $pid -- it's a read-only auto-variable (current PID).
        $ownerPid = $c.OwningProcess
        $pr = Get-Process -Id $ownerPid -ErrorAction SilentlyContinue
        if ($pr) { try { $pr.Kill(); $killed += $ownerPid } catch {} }
    }
    return $killed
}

function Quote-Arg($t) {
    if ($null -eq $t) { return '' }
    $s = [string]$t
    if ($s.Contains(' ') -or $s.Contains(';') -or $s.Contains('"')) { return '"' + $s + '"' }
    return $s
}

function Start-Wrapped($name, $port, $cmdBody, $work, $envHash) {
    if (Test-PortListening $port) { return "[SKIP] $name already listening on $port" }
    # Uses the shared script-scope $batchTs (set by the launcher before the loop)
    # so every per-service log in this run shares ONE timestamp that matches the
    # _launch_summary_<batchTs>.txt marker -- required for tail_bemp_logs.ps1 to
    # correlate marker + logs.
    $cmdPath = Join-Path $G.logDir "run_$($name)_$batchTs.cmd"
    $logFile = Join-Path $G.logDir "$($name)_startup_$batchTs.log"
    $lines = @('@echo off')
    if ($envHash) {
        foreach ($k in $envHash.Keys) { $lines += "set `"$($k)=$($envHash[$k])`"" }
    }
    $lines += "$cmdBody >> `"$logFile`" 2>&1"
    try {
        [System.IO.File]::WriteAllText($cmdPath, ($lines -join "`r`n"), [System.Text.UTF8Encoding]::new($false))
        $cmdLine = "cmd.exe /c ""$cmdPath"""
        # Keep the default CREATE_NEW_CONSOLE so WMI reliably launches the process
        # (CREATE_NO_WINDOW alone was found to prevent the process from starting at
        # all). Hide the console via ShowWindow=0 (SW_HIDE) so the user does not see
        # a blank window. The wrapper still redirects service stdout/stderr to the
        # log file (captured for diagnosis + fatal-keyword scan). View live logs in
        # your own terminal via .\scripts\tail_bemp_logs.ps1.
        $startup = ([wmiclass]"Win32_ProcessStartup").CreateInstance()
        $startup["ShowWindow"] = 0
        $res = Invoke-WmiMethod -Class Win32_Process -Name Create -ArgumentList @($cmdLine, $work, $startup, $null)
        if ($res.ReturnValue -eq 0) {
            return "[OK]   $name PID=$($res.ProcessId) (port $port) log=$logFile [detached, hidden]"
        }
        return "[FAIL] $name WMI Create returned $($res.ReturnValue)"
    } catch {
        return "[FAIL] $name WMI launch error: $_"
    }
}

function Wait-Port($port, $timeoutSec) {
    $elapsed = 0
    while ($elapsed -lt $timeoutSec) {
        if (Test-PortListening $port) { return $true }
        Start-Sleep -Seconds 1; $elapsed++
    }
    return $false
}

function Test-Health($svcName, $svc, $logFile) {
    $hc = if ($svc.healthCheck) { $svc.healthCheck } else { @{ type='port' } }
    $port = $svc.port
    $to = if ($hc.timeoutSec) { $hc.timeoutSec } else { 120 }
    # port must be listening
    if (-not (Wait-Port $port $to)) { return "FAIL:$svcName port $port not listening within ${to}s" }
    # http probe
    if ($hc.type -eq 'http') {
        $path = if ($hc.path) { $hc.path } else { '/' }
        $expected = if ($hc.expectedStatus) { $hc.expectedStatus } else { @(200) }
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$port$path" -TimeoutSec 10 -UseBasicParsing -ErrorAction SilentlyContinue
            # Invoke-WebRequest with -ErrorAction SilentlyContinue may still leave
            # $r null on a connection failure; dereference only after a null guard
            # to avoid a terminating "method on null" error that would abort the
            # whole launch (and wrongly report the run as FAILED).
            if ($null -eq $r) {
                return "WARN:$svcName port $port HTTP probe returned no response (service still warming up?)"
            }
            $code = [int]$r.StatusCode
            if ($expected -contains $code -or ($code -ge 200 -and $code -lt 400)) {
                return "OK:$svcName port $port HTTP $code"
            }
            return "WARN:$svcName port $port HTTP $code (expected $($expected -join ','))"
        } catch {
            # Invoke-WebRequest throws on 4xx/5xx; extract the status code from the response
            $resp = $_.Exception.Response
            if ($resp -and $resp.StatusCode) {
                $code = [int]$resp.StatusCode
                if ($expected -contains $code) { return "OK:$svcName port $port HTTP $code" }
                return "WARN:$svcName port $port HTTP $code (expected $($expected -join ','))"
            }
            return "WARN:$svcName port $port HTTP probe failed ($($_.Exception.Message.Split([Environment]::NewLine)[0]))"
        }
    }
    return "OK:$svcName port $port listening"
}

function Scan-FatalLog($logFile) {
    if (-not (Test-Path $logFile)) { return $null }
    try {
        $txt = Get-Content $logFile -Encoding UTF8 -Raw -ErrorAction SilentlyContinue
        if ($null -eq $txt) { return $null }
        foreach ($kw in $cfg.launch.fatalLogKeywords) {
            if ($txt.Contains($kw)) { return "fatal keyword in log: $kw" }
        }
    } catch {}
    return $null
}

# ---- determine launch set ----
$allNames = @($effServices.Keys)
if ($Service) {
    $wanted = $Service -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ }
    $launchSet = $wanted | Where-Object { $effServices.ContainsKey($_) }
} else {
    $launchSet = $allNames | Where-Object { $effServices[$_].enabled -ne $false }
}

# ---- topological order by dependencies ----
$ordered = @()
$visited = @{}
function Visit($n) {
    if ($visited[$n]) { return }
    $visited[$n] = $true
    $deps = if ($effServices[$n].dependencies) { $effServices[$n].dependencies } else { @() }
    foreach ($d in $deps) { if ($effServices.ContainsKey($d)) { Visit $d } }
    $script:ordered += $n
}
foreach ($n in $launchSet) { Visit $n }

Write-Host "`n=== Launch order: $($ordered -join ' -> ') ==="

# ---- STATUS mode: report only ----
if ($Status) {
    Write-Host "`n=== STATUS ==="
    foreach ($n in $ordered) {
        $svc = $effServices[$n]
        $up = Test-PortListening $svc.port
        $extra = ''
        if ($up -and $svc.healthCheck -and $svc.healthCheck.type -eq 'http') {
            $p = if ($svc.healthCheck.path) { $svc.healthCheck.path } else { '/' }
            $expected = if ($svc.healthCheck.expectedStatus) { $svc.healthCheck.expectedStatus } else { @(200) }
            try {
                $r = Invoke-WebRequest -Uri "http://127.0.0.1:$($svc.port)$p" -TimeoutSec 8 -UseBasicParsing -ErrorAction SilentlyContinue
                $extra = " HTTP $($r.StatusCode)"
            } catch {
                # Invoke-WebRequest throws on 4xx/5xx; extract the status code from the response
                $resp = $_.Exception.Response
                if ($resp -and $resp.StatusCode) {
                    $code = [int]$resp.StatusCode
                    if ($expected -contains $code -or ($code -ge 200 -and $code -lt 400)) { $extra = " HTTP $code" } else { $extra = " HTTP $code (warn)" }
                } else { $extra = ' HTTP probe failed' }
            }
        }
        Write-Host ("[{0}] {1} (port {2}) {3}{4}" -f $(if($up){'UP'}else{'DOWN'}), $n, $svc.port, $(if($up){'LISTENING'}else{'free'}), $extra)
    }
    exit 0
}

# ---- optional compile ----
$doCompile = $false
if ($Compile) { $doCompile = $true }
elseif ($cfg.compile.enabled -and -not $SkipCompile) { $doCompile = $true }

if ($doCompile) {
    $mods = @()
    foreach ($n in $ordered) {
        $cm = Get-ByPath $prof "$n.compileModules"
        if ($cm) { $mods += $cm }
    }
    if ($mods.Count -gt 0) {
        $mods = $mods | Sort-Object -Unique
        Write-Host "`n=== Compiling modules: $($mods -join ',') ==="
        $env:JAVA_HOME = $G.javaHome
        $env:PATH = "$($G.javaHome)\bin;" + [Environment]::GetEnvironmentVariable('PATH')
        $mvn = Join-Path $G.mavenHome 'bin\mvn.cmd'
        $mvnArgs = "$($cfg.compile.mavenCommand) -pl $($mods -join ',')"
        if ($cfg.compile.useLocalRepo -and $G.mavenLocalRepo) { $mvnArgs += " -Dmaven.repo.local=$($G.mavenLocalRepo)" }
        $ts = Get-Date -Format 'yyyyMMdd_HHmmss'
        $clog = Join-Path $G.logDir "compile_$ts.log"
        Write-Host "mvn $mvnArgs  (log=$clog)"
        try {
            Push-Location $G.banksProjectPath
            & $mvn $mvnArgs.Split(' ') 2>&1 | Out-File -FilePath $clog -Encoding UTF8
            Pop-Location
            Write-Host "Compile finished (exit logged to $clog)"
        } catch {
            Write-Warning "Compile error: $_"
        }
    }
}

# ---- launch ----
# Single batch timestamp shared by all per-service logs AND the _launch_summary
# marker, so tail_bemp_logs.ps1 can correlate marker + logs.
$batchTs = Get-Date -Format 'yyyyMMdd_HHmmss'
$javaExe = Join-Path $G.javaHome 'bin\java.exe'
# NODE_PATH 归一化为 node.exe 文件路径，直接 Join-Path 会拼出 "...\node.exe\npm.cmd"
$nodeBin = if (Test-Path $G.nodePath -PathType Container) { $G.nodePath } else { Split-Path $G.nodePath -Parent }
$npmExe  = Join-Path $nodeBin 'npm.cmd'

$results = @()
foreach ($n in $ordered) {
    $svc = $effServices[$n]
    $port = $svc.port
    if (Test-PortListening $port) {
        if ($ForceRestart) {
            $k = Stop-PortOwner $port
            Write-Host "ForceRestart: killed PIDs $($k -join ',') on port $port"
            Start-Sleep -Seconds 2
        } else {
            $results += "[SKIP] $n already listening on $port"
            continue
        }
    }

    $res = $null
    switch ($svc.type) {
        'redis' {
            # v2 结构：可执行文件在 services.executable，profile 只承载业务参数；
            # dataDir/redisCli 未在 profile 声明时回退 _shared environmentDefaults
            $redis = $prof.redis
            $redisExe = if ($svc.executable) { $svc.executable } else { $redis.exe }
            $dataDir  = if ($redis.dataDir) { $redis.dataDir } else { Get-EnvDefault 'REDIS_DATA_DIR' }
            $redisCli = if ($redis.redisCli) { $redis.redisCli } else { Get-EnvDefault 'REDIS_CLI' }
            $args = @()
            if ($dataDir) { $args += @('--dir', (Quote-Arg $dataDir)) }
            if ($redis.extraArgs) { $args += $redis.extraArgs }
            $body = (Quote-Arg $redisExe) + ' ' + ($args -join ' ')
            $work = if ($dataDir) { $dataDir } else { $G.workspaceRoot }
            $res = Start-Wrapped -name $n -port $port -cmdBody $body -work $work -Env @{}
            # wait ready then run postStart
            if ($res -like '[OK]*' -and (Wait-Port $port 30)) {
                foreach ($cmd in $redis.postStart) {
                    try { & $redisCli -p $port $cmd.Split(' ') 2>$null | Out-Null; $results += "[OK]   redis postStart: $cmd" } catch { $results += "[WARN] redis postStart failed: $cmd" }
                }
            }
        }
        'zookeeper' {
            # ZOOKEEPER_EXE 已是 zkServer.cmd 全路径，工作目录取其所在 bin
            $zk = $prof.zookeeper
            $zkExe = if ($svc.executable) { $svc.executable } else { $zk.exe }
            $wait = if ($zk.readinessWaitSec) { $zk.readinessWaitSec } else { 45 }
            $res = Start-Wrapped -name $n -port $port -cmdBody (Quote-Arg $zkExe) -work (Split-Path $zkExe -Parent) -Env $zk.env
            if ($res -like '[OK]*') { Wait-Port $port $wait | Out-Null }
        }
        'springboot' {
            # profile 字段名为 modulePath/warFile（v2 结构），兼容旧的 module/warDir 写法
            $sb = $prof.$n
            $module = if ($sb.modulePath) { $sb.modulePath } else { $sb.module }
            $warDir = if ($sb.warFile) { $sb.warFile } else { $sb.warDir }
            $work = Join-Path $G.banksProjectPath ($module + '\target\' + $warDir)
            $jvm = @()
            if ($sb.jvmOptions) { $jvm += ($sb.jvmOptions -split '\s+') }
            # 需求私有 -D 参数由调用方经环境变量/本地覆盖注入，配置为空串时不追加，
            # 避免 split 产生空参数破坏 java 命令行
            if ($sb.extraJvmOptions) {
                $extra = ([string]$sb.extraJvmOptions).Trim()
                if ($extra) { $jvm += ($extra -split '\s+') }
            }
            $jvm += @('-Dfile.encoding=UTF-8','-Dsun.stdout.encoding=UTF-8','-Dsun.stderr.encoding=UTF-8')
            $jvm += @('-cp', 'WEB-INF\classes;WEB-INF\lib\*', $sb.mainClass)
            $body = (Quote-Arg $javaExe) + ' ' + (($jvm | ForEach-Object { Quote-Arg $_ }) -join ' ')
            $res = Start-Wrapped -name $n -port $port -cmdBody $body -work $work -Env @{ 'JAVA_HOME' = $G.javaHome }
        }
        'frontend' {
            $fe = $prof.frontend
            $work = $G.frontendProjectPath
            $startParts = ($fe.startCommand -split '\s+')
            $body = (Quote-Arg $npmExe) + ' ' + (($startParts | ForEach-Object { Quote-Arg $_ }) -join ' ')
            $nodeMem = if ($fe.nodeMemoryLimitMb) { $fe.nodeMemoryLimitMb } else { 8192 }
            $curPath = [Environment]::GetEnvironmentVariable('PATH')
            if ($curPath -notlike "$nodeBin*") { $curPath = "$nodeBin;$curPath" }
            $res = Start-Wrapped -name $n -port $port -cmdBody $body -work $work -Env @{ 'NODE_ENV'='development'; 'NODE_OPTIONS'="--max_old_space_size=$nodeMem"; 'PATH'=$curPath }
        }
        'cmd' {
            $body = $svc.command
            $work = if ($svc.workdir) { $svc.workdir } else { $G.workspaceRoot }
            $res = Start-Wrapped -name $n -port $port -cmdBody $body -work $work -Env ($svc.env)
        }
        default { $res = "[FAIL] $n unknown type: $($svc.type)" }
    }
    $results += $res
}

# ---- health check ----
# The health-check phase MUST NOT abort the launch. Services like Spring Boot
# (served/adapter) take ~200s to warm up, and a transient HTTP probe timeout or a
# stray exception must degrade to a WARN line -- not terminate the script and
# suppress the summary + tail hint (which would falsely mark the whole run FAILED
# even when every service actually launched). Wrap each probe defensively.
Write-Host "`n=== Health check ==="
foreach ($n in $ordered) {
    $svc = $effServices[$n]
    # find the log file produced this run (most recent for this service)
    $logFile = $null
    # locate newest startup log for this service
    try {
        $cand = Get-ChildItem (Join-Path $G.logDir "$($n)_startup_*.log") -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($cand) { $logFile = $cand.FullName }
    } catch { $logFile = $null }
    $h = $null; $fatal = $null
    try {
        $h = Test-Health $n $svc $logFile
        $fatal = if ($logFile) { Scan-FatalLog $logFile } else { $null }
    } catch {
        $h = "WARN:$n health check threw: $($_.Exception.Message.Split([Environment]::NewLine)[0])"
        $fatal = $null
    }
    if (-not $h) { $h = "WARN:$n health check produced no result" }
    if ($fatal) { Write-Host "$h  -> $fatal" } else { Write-Host $h }
    $results += $h
}

# ---- summary ----
$sumFile = Join-Path $G.logDir "_launch_summary_$batchTs.txt"
[System.IO.File]::WriteAllLines($sumFile, $results, [System.Text.UTF8Encoding]::new($false))
Write-Host "`n===== BEMP launch summary (profile $selectedProfile, batch $batchTs) ====="
$results | ForEach-Object { Write-Host $_ }
Write-Host "Summary saved: $sumFile"

# ---- live log tail hint ----
# The launcher process is detached from any visible terminal (the agent runs in a
# sandbox), so print the exact command the user can paste into their own IDE
# terminal to see real-time scrolling logs (merged + colored, UTF-8).
$tailScript = Join-Path $scriptRoot 'tail_bemp_logs.ps1'
if (Test-Path $tailScript) {
    $tailAbs = (Resolve-Path $tailScript).Path
    Write-Host ""
    Write-Host "查看实时滚动日志（在自己的 IDE 终端运行）：" -ForegroundColor Cyan
    Write-Host ("  & '{0}'" -f $tailAbs) -ForegroundColor Cyan
}
