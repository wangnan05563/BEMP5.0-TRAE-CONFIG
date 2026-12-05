$sb = New-Object System.Text.StringBuilder
$logDir = Join-Path $PSScriptRoot '..\logs'
function L($m){ [void]$sb.AppendLine($m) }

# 工具路径与端口统一取自 _shared/env-config.json（环境变量优先）
. (Join-Path $PSScriptRoot '..\..\_shared\Resolve-EnvConfig.ps1')
$redisCli     = Resolve-EnvPlaceholder '${ENV:REDIS_CLI}'
$redisPort    = Resolve-EnvPlaceholder '${ENV:BEMP_REDIS_PORT:6379}'
$zkPort       = Resolve-EnvPlaceholder '${ENV:BEMP_ZK_PORT:21811}'
$backendPort  = Resolve-EnvPlaceholder '${ENV:BEMP_BACKEND_PORT:8010}'
$adapterPort  = Resolve-EnvPlaceholder '${ENV:BEMP_ADAPTER_PORT:8090}'
$frontendPort = Resolve-EnvPlaceholder '${ENV:BEMP_FRONTEND_PORT:8091}'
$bempHost     = Resolve-EnvPlaceholder '${ENV:BEMP_HOST:127.0.0.1}'

L("=== HTTP / TCP PROBES ===")
foreach($u in @("http://${bempHost}:$backendPort/","http://${bempHost}:$adapterPort/","http://${bempHost}:$frontendPort/")){
  try {
    $r = Invoke-WebRequest -Uri $u -TimeoutSec 8 -UseBasicParsing -ErrorAction Stop
    L("$u -> HTTP $($r.StatusCode) ($(($r.Content).Length) bytes)")
  } catch {
    $ex = $_.Exception
    if($ex.Response){ L("$u -> HTTP $($ex.Response.StatusCode) (server up, returned non-200)") }
    else { L("$u -> CONNECT ERROR: $($ex.Message)") }
  }
}

L("=== REDIS ===")
try { $p=& $redisCli -p $redisPort ping 2>&1; L("redis ping -> $p") } catch { L("redis error: $_") }

L("=== ZOOKEEPER (TCP connect) ===")
try {
  $tcp=New-Object System.Net.Sockets.TcpClient($bempHost,[int]$zkPort); 
  L("zk TCP $zkPort -> CONNECTED (LocalPort=$($tcp.Client.LocalEndPoint.Port))"); $tcp.Close()
} catch { L("zk TCP error: $_") }

[System.IO.File]::WriteAllText("${logDir}\_final_verify.txt", $sb.ToString(), [System.Text.UTF8Encoding]::new($false))
L("DONE")
