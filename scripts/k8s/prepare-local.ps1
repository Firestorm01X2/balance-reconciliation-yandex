# Собирает образы текущей рабочей копии без публикации в реестре.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Cluster,
    [ValidatePattern('^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}$')][string]$Tag = 'local'
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$components = [ordered]@{
    'backend' = 'backend'
    'database-service' = 'database_service'
    'frontend' = 'frontend'
    'seed' = 'seed'
}
$images = foreach ($component in $components.GetEnumerator()) {
    $image = "balance-$($component.Key):$Tag"
    docker build --tag $image (Join-Path $root $component.Value) | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Не удалось собрать $image" }
    $image
}
docker image inspect postgres:15 --format '{{.Id}}' 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    docker pull postgres:15
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось получить postgres:15' }
}
k3d image import @images postgres:15 --cluster $Cluster
if ($LASTEXITCODE -ne 0) { throw "Ошибка импорта образов в $Cluster" }
