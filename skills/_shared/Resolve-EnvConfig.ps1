<#
.SYNOPSIS
    BEMP Skills Global Environment Config Resolver
.DESCRIPTION
    Provides ${ENV:VAR_NAME} placeholder resolution. Skill modules dot-source this file.
    Reads values from environment variables, falls back to environmentDefaults in env-config.json.
.USAGE
    . "$PSScriptRoot\..\..\_shared\Resolve-EnvConfig.ps1"
    $resolvedValue = Resolve-EnvPlaceholder "${ENV:JAVA_HOME}"
    $globalConfig = Get-GlobalEnvConfig
#>

function Remove-InlineJsonComments {
    <#
    .SYNOPSIS
        安全剥离 JSON 文本中的 // 注释（整行 + 行内尾部）。
    .DESCRIPTION
        逐字符扫描，跟踪是否在双引号字符串内。只在引号外识别 "//"。
        额外保护："//" 前的字符是 ":" 或 "/" 时不剥（避免误杀 http://, https://, ftp:// 等 URL 协议）。
        不删除 ORACLE_HOST 真值，不改变 environmentDefaults 最终值——注释本来就不进解析结果。
    #>
    param([Parameter(Mandatory = $true)][string]$Text)

    $sb = New-Object System.Text.StringBuilder
    $inQuote = $false
    $prevChar = [char]0
    $i = 0
    while ($i -lt $Text.Length) {
        $c = $Text[$i]
        if (-not $inQuote -and $c -eq '/' -and ($i + 1) -lt $Text.Length -and $Text[$i + 1] -eq '/') {
            # URL 协议保护：前一个字符是 ':' 时跳过（http: 后面的 //）
            if ($prevChar -eq ':') {
                [void]$sb.Append($c); $prevChar = $c; $i++
                [void]$sb.Append('/'); $prevChar = '/'; $i++
                continue
            }
            # 行内或整行 // 注释：直接跳过到行尾
            while ($i -lt $Text.Length -and $Text[$i] -ne "`n") { $i++ }
            continue
        }
        if ($c -eq '"' -and $prevChar -ne '\') { $inQuote = -not $inQuote }
        [void]$sb.Append($c)
        $prevChar = $c
        $i++
    }
    return $sb.ToString()
}

function Get-BraceCountOutsideQuotes {
    <#
    .SYNOPSIS
        返回一行中不在双引号字符串内的 { 和 } 数量。
    .DESCRIPTION
        JSON 字符串值内可能包含花括号（如 "path": "D:\\{test}"），
        这些不能计入对象嵌套深度。本函数逐字符扫描并跟踪引号状态。
    #>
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
        清洗 JSON 文本中同一对象范围内的重复 key，保留最后一次出现。
    .DESCRIPTION
        PowerShell 5.1 的 ConvertFrom-Json 已内置"后值覆盖"语义，但在更严格的
        解析器（如某些 PS7 模式下、或显式使用 JavaScriptSerializer）下可能抛异常。
        本函数是防御性降级：逐行扫描 + 括号深度检测（忽略引号内花括号），
        标记先出现的重复 key 所在行并删除，保留最后一次出现的值。
        只在行首位置匹配 "key": 模式，不影响字符串值内部、不处理数组元素。
    #>
    param([Parameter(Mandatory = $true)][string]$JsonText)

    $lines = @($JsonText -split "`r?`n")
    # 每层一个 hashtable 记录该层 key 的"最后出现行号"
    $depthTable = @(@{})   # 初始层 level 0
    $deleteSet  = @{}      # 待删除行号（int -> $true）

    for ($i = 0; $i -lt $lines.Count; $i++) {
        $line = $lines[$i]

        # 先检测当前层的行首 key（在处理括号之前——"key": { 的 key 属于当前层）
        if ($line -match '^\s*"([^"]+)"\s*:') {
            $key = $Matches[1]
            $cur = $depthTable[$depthTable.Count - 1]
            if ($cur.ContainsKey($key)) {
                # 该 key 在当前层已出现过，标记上一次出现行为删除
                $deleteSet[[int]$cur[$key]] = $true
            }
            # 更新为当前行号
            $cur[$key] = $i
        }

        # 处理括号深度变化（跳过引号内的花括号）
        $info = Get-BraceCountOutsideQuotes $line
        for ($c = 0; $c -lt $info.Close; $c++) {
            if ($depthTable.Count -gt 1) { $depthTable = $depthTable[0..($depthTable.Count - 2)] }
        }
        for ($o = 0; $o -lt $info.Open; $o++) {
            $depthTable += @{}
        }
    }

    # 过滤：重建只保留非待删除行的数组
    $kept = @()
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if (-not $deleteSet.ContainsKey($i)) { $kept += $lines[$i] }
    }

    return ($kept -join "`n")
}

function Print-ConvertError {
    <#
    .SYNOPSIS
        将 ConvertFrom-Json 错误格式化输出到 stderr，含行号、列号、上下文片段。
    #>
    param(
        [Parameter(Mandatory = $true)][string]$CleanJson,
        [Parameter(Mandatory = $true)]$RawError,
        [Parameter(Mandatory = $true)][string]$ConfigPath
    )

    $msg = $RawError.Exception.Message
    $errLine = -1; $errCol = -1; $snippet = ''
    if ($msg -match 'line\s+(\d+)(?:\s+position\s+(\d+))?' -or $msg -match 'LineNumber=(\d+)') {
        $errLine = [int]$Matches[1]; $errCol = if ($Matches[2]) { [int]$Matches[2] } else { -1 }
    }
    if ($errLine -gt 0) {
        $lines = $CleanJson -split "`n"
        $start = [Math]::Max(0, $errLine - 3); $end = [Math]::Min($lines.Count - 1, $errLine + 2)
        for ($k = $start; $k -le $end; $k++) {
            $marker = if ($k -eq $errLine - 1) { '>>>' } else { '   ' }
            $snippet += "$marker L$($k+1): $($lines[$k].TrimEnd("`r"))`n"
        }
    }
    Write-Error "ConvertFrom-Json failed on $ConfigPath"
    Write-Error "  Message: $msg"
    if ($errLine -gt 0) { Write-Error "  LineNumber=$errLine, Col=$errCol`n$snippet" }
}

function Get-GlobalEnvConfig {
    $sharedDir = $PSScriptRoot
    if (-not (Test-Path $sharedDir)) {
        $sharedDir = Join-Path (Split-Path $PSScriptRoot -Parent) "_shared"
    }
    $configPath = Join-Path $sharedDir "env-config.json"
    if (Test-Path $configPath) {
        $jsonRaw = Get-Content $configPath -Raw -Encoding UTF8
        # 两步清洗：先整行 //（兼容旧 regex，快路径），再走字符级行内剥离（引号安全 + URL 保护）
        $json = [regex]::Replace($jsonRaw, '(?m)^\s*//.*$', '')
        $json = Remove-InlineJsonComments $json
        try {
            return ($json | ConvertFrom-Json)
        } catch [ArgumentException] {
            # PowerShell 5 对同一对象内的重复键（如 environmentDefaults 内两个 ORACLE_HOST）
            # 抛 ArgumentException。降级：用 Remove-DuplicateKeysKeepLast 清洗后重试。
            Write-Warning "ConvertFrom-Json 检测到重复键（ArgumentException），启用降级解析（后值覆盖前值）"
            Write-Warning "  原始错误: $($_.Exception.Message)"
            try {
                $jsonDedup = Remove-DuplicateKeysKeepLast $json
                return ($jsonDedup | ConvertFrom-Json)
            } catch {
                # 降级也失败，打印详细片段
                Print-ConvertError -CleanJson $json -RawError $_ -ConfigPath $configPath
                return $null
            }
        } catch {
            # 其他异常（格式损坏等）
            Print-ConvertError -CleanJson $json -RawError $_ -ConfigPath $configPath
            return $null
        }
    }
    return $null
}

function Resolve-EnvPlaceholder {
    param(
        [Parameter(Mandatory = $true)]
        [AllowEmptyString()]
        [string]$Value
    )

    if ([string]::IsNullOrEmpty($Value)) { return $Value }

    # 与 load-config.js / load_config.py 对齐：同时支持 ${ENV:VAR} 与 ${ENV:VAR:内联默认值}
    # 内联默认值可能含 ':'（如 Windows 盘符路径），用 [^}]* 整体捕获，不做冒号切分
    $pattern = '\$\{ENV:([A-Za-z_][A-Za-z0-9_]*)(?::([^}]*))?\}'
    $result = $Value

    $matches = [regex]::Matches($Value, $pattern)
    foreach ($m in $matches) {
        $varName = $m.Groups[1].Value
        $inlineDefault = if ($m.Groups[2].Success) { $m.Groups[2].Value } else { $null }
        $envVal = [Environment]::GetEnvironmentVariable($varName)

        if ([string]::IsNullOrEmpty($envVal)) {
            $globalConfig = Get-GlobalEnvConfig
            if ($globalConfig -and $globalConfig.environmentDefaults) {
                $defaultVal = $globalConfig.environmentDefaults.PSObject.Properties | Where-Object { $_.Name -eq $varName } | Select-Object -First 1
                if ($defaultVal -and -not [string]::IsNullOrEmpty($defaultVal.Value)) {
                    $envVal = $defaultVal.Value
                }
            }
        }

        # 解析优先级：环境变量 > environmentDefaults > inline default
        if ([string]::IsNullOrEmpty($envVal) -and $null -ne $inlineDefault) {
            $envVal = $inlineDefault
        }

        if ([string]::IsNullOrEmpty($envVal)) {
            Write-Warning "环境变量 $varName 未设置，请通过 PowerShell 设置: `$env:$varName = '<实际值>'"
            Write-Warning "或编辑 env-config.json 中 environmentDefaults.$varName 填入实际值"
        }
        elseif ($envVal -like "##PLEASE_SET_*##") {
            Write-Warning "密码环境变量 $varName 未配置！请设置: `$env:$varName = '<实际密码>'"
            $envVal = ""
        }

        $result = $result.Replace($m.Value, $envVal)
    }

    return $result
}

function Resolve-EnvConfigProperty {
    param(
        [Parameter(Mandatory = $true)]
        [object]$ConfigObject,
        [Parameter(Mandatory = $true)]
        [string]$PropertyPath
    )

    $parts = $PropertyPath -split '\.'
    $current = $ConfigObject
    foreach ($part in $parts) {
        if ($current -is [System.Management.Automation.PSCustomObject]) {
            $current = $current.PSObject.Properties | Where-Object { $_.Name -eq $part } | Select-Object -First 1
            if ($current) { $current = $current.Value } else { return $null }
        } elseif ($current -is [System.Collections.IDictionary]) {
            if ($current.Contains($part)) { $current = $current[$part] } else { return $null }
        } else {
            return $null
        }
    }

    if ($current -is [string]) {
        return Resolve-EnvPlaceholder $current
    }
    return $current
}

function Get-ResolvedPath {
    param(
        [Parameter(Mandatory = $true)]
        [string]$PathValue,
        [string]$RelativeTo = ""
    )

    $resolved = Resolve-EnvPlaceholder $PathValue
    if ([string]::IsNullOrEmpty($resolved)) { return $resolved }

    if (-not [System.IO.Path]::IsPathRooted($resolved) -and -not [string]::IsNullOrEmpty($RelativeTo)) {
        $resolved = Join-Path $RelativeTo $resolved
    }

    return $resolved
}

function Get-ServicePort {
    param(
        [string]$ServiceName,
        [int]$DefaultPort = 0
    )

    $globalConfig = Get-GlobalEnvConfig
    if ($globalConfig -and $globalConfig.services) {
        $svc = $globalConfig.services.PSObject.Properties | Where-Object { $_.Name -eq $ServiceName } | Select-Object -First 1
        if ($svc -and $svc.Value.port) {
            return $svc.Value.port
        }
    }
    return $DefaultPort
}

function Resolve-AllConfigPlaceholders {
    param(
        [Parameter(Mandatory = $true)]
        [object]$Config
    )

    if ($Config -is [string]) {
        return Resolve-EnvPlaceholder $Config
    }
    elseif ($Config -is [System.Management.Automation.PSCustomObject]) {
        $result = [ordered]@{}
        foreach ($prop in $Config.PSObject.Properties) {
            # key 也可能承载占位符（如 banks 的 key 写作 ${ENV:BANK_CODE}），
            # 只解析 value 会导致按属性名取银行段时取空——W9 加固实证缺陷。
            # `_` 前缀 key 是文档/元字段，其中的 ${ENV:VAR_NAME} 只是示例文本，
            # key 和 value 均不参与解析
            if ($prop.Name.StartsWith('_')) {
                $result[$prop.Name] = $prop.Value
                continue
            }
            $key = if ($prop.Name -like '*${ENV:*') { Resolve-EnvPlaceholder $prop.Name } else { $prop.Name }
            $result[$key] = Resolve-AllConfigPlaceholders $prop.Value
        }
        return [PSCustomObject]$result
    }
    elseif ($Config -is [System.Collections.IList]) {
        $resolved = @()
        foreach ($item in $Config) {
            $resolved += ,(Resolve-AllConfigPlaceholders $item)
        }
        return $resolved
    }
    else {
        return $Config
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    Export-ModuleMember -Function Resolve-EnvPlaceholder, Resolve-EnvConfigProperty, Resolve-AllConfigPlaceholders, Get-ResolvedPath, Get-ServicePort, Get-GlobalEnvConfig
}
