# SonarQube 地址从 _shared 解析（环境变量 > environmentDefaults），禁止写死端口
. (Join-Path $PSScriptRoot "..\..\_shared\Resolve-EnvConfig.ps1")
$sharedConfig = Get-GlobalEnvConfig
$sonarBase = Resolve-EnvPlaceholder $sharedConfig.services.sonarqube.host

try {
    $status = Invoke-RestMethod -Uri "$sonarBase/api/system/status" -Method GET -TimeoutSec 5
    Write-Output "SonarQube状态: $($status.status)"
    Write-Output "版本: $($status.version)"
} catch {
    Write-Output "SonarQube服务不可用: $_"
}

if (Test-Path 'Env:SONARQUBE_TOKEN') {
    Write-Output "Token已设置"
} else {
    Write-Output "Token未设置"
}
