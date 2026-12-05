param(
    # 默认项目 key 从 _shared/env-config.json 的 bank 节解析（禁止在命令里写死项目 key）
    [string]$ProjectKey = '',
    [string]$Severities = '',
    [switch]$SinceLeakPeriod,
    [string]$OutputJson = ''
)

# 主机/端口/项目 key 统一走共享配置，避免端口或银行变化时本脚本失效
. (Join-Path $PSScriptRoot "..\..\_shared\Resolve-EnvConfig.ps1")
$sharedConfig = Get-GlobalEnvConfig
$sonarBase = Resolve-EnvPlaceholder $sharedConfig.services.sonarqube.host
if ([string]::IsNullOrEmpty($ProjectKey)) {
    $ProjectKey = Resolve-EnvPlaceholder $sharedConfig.bank.sonarProjectKey
}

$uri = "$sonarBase/api/issues/search?componentKeys=$ProjectKey&ps=500&resolved=false"
if ($Severities -ne '') { $uri += "&severities=$Severities" }
if ($SinceLeakPeriod) { $uri += '&sinceLeakPeriod=true' }

try {
    # 走技能侧 Token 解析链，避免匿名/失效 Token 导致 401 被误判为"无问题"
    . (Join-Path $PSScriptRoot 'resolve-sonar-token.ps1')
    $token = (Resolve-SonarToken).Token
    $resp = Invoke-WebRequest -Uri $uri -Method GET -UseBasicParsing -TimeoutSec 30 -Headers @{Authorization="Bearer $token"}
    $data = $resp.Content | ConvertFrom-Json

    Write-Output "Project: $ProjectKey"
    Write-Output "Total: $($data.paging.total)"
    Write-Output "Returned: $($data.issues.Count)"
    Write-Output "----"

    $bySev = $data.issues | Group-Object severity
    foreach ($g in $bySev) {
        Write-Output "[$($g.Name)] -> $($g.Count)"
    }

    if ($OutputJson -ne '') {
        $data | ConvertTo-Json -Depth 10 | Out-File -FilePath $OutputJson -Encoding utf8
        Write-Output "----"
        Write-Output "Saved raw to $OutputJson"
    }
} catch {
    Write-Output "ERROR: $_"
    exit 1
}
