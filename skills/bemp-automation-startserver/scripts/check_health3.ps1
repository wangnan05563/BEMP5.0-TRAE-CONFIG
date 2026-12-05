$logDir = Join-Path $PSScriptRoot '..\logs'
$ts = "20260814_093254"
$out = New-Object System.Text.StringBuilder
function L($m){ [void]$out.AppendLine($m) }

# 工具路径与端口统一取自 _shared/env-config.json（环境变量优先）
. (Join-Path $PSScriptRoot '..\..\_shared\Resolve-EnvConfig.ps1')
$redisCli     = Resolve-EnvPlaceholder '${ENV:REDIS_CLI}'
$redisPort    = Resolve-EnvPlaceholder '${ENV:BEMP_REDIS_PORT:6379}'
$zkPort       = Resolve-EnvPlaceholder '${ENV:BEMP_ZK_PORT:21811}'
$backendPort  = Resolve-EnvPlaceholder '${ENV:BEMP_BACKEND_PORT:8010}'
$adapterPort  = Resolve-EnvPlaceholder '${ENV:BEMP_ADAPTER_PORT:8090}'
$frontendPort = Resolve-EnvPlaceholder '${ENV:BEMP_FRONTEND_PORT:8091}'
$bempHost     = Resolve-EnvPlaceholder '${ENV:BEMP_HOST:127.0.0.1}'

function Wait-Port($port,$max){
  $t=0
  while($t -lt $max){
    $c=Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if($c){ return $true }
    Start-Sleep -Seconds 10; $t+=10
  }
  return $false
}

L("== 等待 Served($backendPort)/Adapter($adapterPort) 端口 ==")
$sOK = Wait-Port $backendPort 360
$aOK = Wait-Port $adapterPort 360
L("Served($backendPort) listening: $sOK")
L("Adapter($adapterPort) listening: $aOK")

# SpringBoot markers
function Marker($name,$port){
  $f = Join-Path $logDir "$($name)_startup_$ts.log"
  if(-not (Test-Path $f)){ return "${name}: NO LOG" }
  $started = Select-String -Path $f -Pattern "Started .*AppStarter" -Quiet -ErrorAction SilentlyContinue
  $fail = Select-String -Path $f -Pattern "APPLICATION FAILED TO START|Error starting ApplicationContext" -Quiet -ErrorAction SilentlyContinue
  if($fail){ return "${name}: FAIL (APPLICATION FAILED)" }
  if($started){ return "${name}: STARTED OK" }
  return "${name}: not-started-yet"
}
L("== SpringBoot markers ==")
L((Marker "Served" $backendPort))
L((Marker "Adapter" $adapterPort))

# Redis
L("== Redis ==")
try { $pong = & $redisCli -p $redisPort PING 2>&1; L("PING -> $pong") } catch { L("PING error: $_") }
try { $g = & $redisCli -p $redisPort CONFIG GET stop-writes-on-bgsave-error 2>&1; L("stop-writes-on-bgsave-error -> $($g -join ' ')") } catch { L("CONFIG GET error: $_") }

# ZooKeeper ruok
L("== ZooKeeper ==")
try {
  $tcp = New-Object System.Net.Sockets.TcpClient
  $tcp.Connect($bempHost,[int]$zkPort)
  $s = $tcp.GetStream()
  $b = [System.Text.Encoding]::ASCII.GetBytes("ruok`n")
  $s.Write($b,0,$b.Length)
  $buf = New-Object byte[] 64
  $n = $s.Read($buf,0,64)
  $resp = [System.Text.Encoding]::ASCII.GetString($buf,0,$n)
  L("ruok response: $resp")
  $tcp.Close()
} catch { L("ZK probe error: $_") }

# Frontend HTTP
L("== Frontend ==")
try {
  $r = Invoke-WebRequest -Uri "http://${bempHost}:$frontendPort/" -TimeoutSec 30 -UseBasicParsing -ErrorAction Stop
  L("HTTP $($r.StatusCode) ($(($r.Content).Length) bytes)")
} catch { L("HTTP error: $_") }

[System.IO.File]::WriteAllText((Join-Path $logDir "_health_check3.txt"), $out.ToString(), [System.Text.UTF8Encoding]::new($false))
L("DONE")
