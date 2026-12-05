$logDir = Join-Path $PSScriptRoot '..\logs'
$ts = "20260814_100222"
$out = New-Object System.Text.StringBuilder
function L($m){ [void]$out.AppendLine($m) }

# 端口统一取自 _shared/env-config.json（环境变量优先）
. (Join-Path $PSScriptRoot '..\..\_shared\Resolve-EnvConfig.ps1')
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

L("== 等待 Served($backendPort)/Adapter($adapterPort)/Frontend($frontendPort) ==")
L("Served($backendPort)    : $(Wait-Port $backendPort 420)")
L("Adapter($adapterPort)   : $(Wait-Port $adapterPort 420)")
L("Frontend($frontendPort)  : $(Wait-Port $frontendPort 600)")

# Frontend HTTP
L("== Frontend HTTP ==")
$feOK=$false
for($i=0;$i -lt 30;$i++){
  try { $r=Invoke-WebRequest -Uri "http://${bempHost}:$frontendPort/" -TimeoutSec 15 -UseBasicParsing -ErrorAction Stop; if($r.StatusCode -eq 200){ L("HTTP 200 ($(($r.Content).Length)b) at attempt $($i+1)"); $feOK=$true; break } }
  catch { L("attempt $($i+1): $($_.Exception.Message)") }
  Start-Sleep -Seconds 20
}
if(-not $feOK){ L("Frontend NOT ready after wait") }

# Live snapshot: tail of each service log (Get-Content shared read)
L("")
L("==================================================")
L("  实时日志快照 (批次 $ts)")
L("==================================================")
foreach($n in @("Redis","ZooKeeper","Served","Adapter","Frontend")){
  $f=Join-Path $logDir "$($n)_startup_$ts.log"
  if(Test-Path $f){
    $bytes=(Get-Item $f).Length
    L("")
    L("----- $n  (stdout $bytes bytes, 尾部 12 行) -----")
    $tail=Get-Content -Path $f -Tail 12 -ErrorAction SilentlyContinue
    foreach($l in $tail){ if($l -and $l.Trim().Length -gt 0){ L($l.Trim()) } }
  } else { L("----- $n : 无日志 -----") }
}

[System.IO.File]::WriteAllText((Join-Path $logDir "_live_snapshot.txt"), $out.ToString(), [System.Text.UTF8Encoding]::new($false))
L("")
L("DONE")
