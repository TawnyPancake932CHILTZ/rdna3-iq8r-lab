[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$WorkRoot,
    [Parameter(Mandatory=$true)][string]$Config
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $Config -PathType Leaf)) { throw "Missing config: $Config" }
$null = Get-Content -LiteralPath $Config -Raw | ConvertFrom-Json
if (Test-Path -LiteralPath $WorkRoot) {
    if (@(Get-ChildItem -LiteralPath $WorkRoot -Force).Count -ne 0) { throw 'WorkRoot must be empty; never overwrite an earlier experiment.' }
} else {
    New-Item -ItemType Directory -Path $WorkRoot | Out-Null
}
Copy-Item -LiteralPath $Config -Destination (Join-Path $WorkRoot 'config.json')
Write-Host 'Experiment workspace initialized. Add explicit validation commands before running a model.'
Write-Host 'Do not claim success until results.md contains raw-log-backed passing checks.'
