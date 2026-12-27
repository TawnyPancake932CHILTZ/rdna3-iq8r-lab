[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$WorkRoot,
    [Parameter(Mandatory=$true)][string]$Rocm,
    [Parameter(Mandatory=$true)][string]$JsonInclude,
    [Parameter(Mandatory=$true)][string]$IQ8RModel,
    [Parameter(Mandatory=$true)][string]$BF16Model
)
$ErrorActionPreference = 'Stop'
$Expected = @{
    $IQ8RModel = @{ Bytes = 3267162112; SHA256 = '6048448B1FFBB29DF9ED44D5277CC00FC71DB686959CC67F678C203E4D1D80AC' }
    $BF16Model = @{ Bytes = 5501632512; SHA256 = 'F3C69DDA8A22FD5D2007711800AF8D8C23CBC753B419BAA0832058A5184413A1' }
}
function Assert-PortablePath([string]$Path, [string]$Name) {
    if ($Path -match '[^\x20-\x7E]' -or $Path -match '\s') { throw "$Name must be an ASCII path without whitespace: $Path" }
}
Assert-PortablePath $WorkRoot 'WorkRoot'
Assert-PortablePath $IQ8RModel 'IQ8RModel'
Assert-PortablePath $BF16Model 'BF16Model'
if (Test-Path -LiteralPath $WorkRoot) {
    if (-not (Get-Item -LiteralPath $WorkRoot).PSIsContainer) { throw "WorkRoot is not a directory: $WorkRoot" }
    if (@(Get-ChildItem -LiteralPath $WorkRoot -Force).Count -ne 0) { throw "WorkRoot must be empty: $WorkRoot" }
}
foreach ($Tool in @('git', 'cmake', 'ninja')) {
    if (-not (Get-Command $Tool -ErrorAction SilentlyContinue)) { throw "Required tool not found: $Tool" }
}
$Python = Get-Command python -ErrorAction SilentlyContinue
if (-not $Python) { throw 'Python 3 was not found as python. Install it or activate the intended environment.' }
foreach ($Path in @($Rocm, $JsonInclude, $IQ8RModel, $BF16Model)) {
    if (-not (Test-Path -LiteralPath $Path)) { throw "Required path not found: $Path" }
}
foreach ($Relative in @('bin\hipcc.exe', 'lib\amdhip64.lib', 'lib\llvm\bin\clang.exe', 'lib\llvm\bin\clang++.exe')) {
    $Path = Join-Path $Rocm $Relative
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "ROCm/HIP component missing: $Path" }
}
$JsonHeader = Join-Path $JsonInclude 'nlohmann\json.hpp'
if (-not (Test-Path -LiteralPath $JsonHeader -PathType Leaf)) { throw "Missing nlohmann/json.hpp: $JsonHeader" }
$JsonHash = (Get-FileHash -LiteralPath $JsonHeader -Algorithm SHA256).Hash
if ($JsonHash -ne 'aaf127c04cb31c406e5b04a63f1ae89369fccde6d8fa7cdda1ed4f32dfc5de63') { throw "Unexpected json.hpp SHA256: $JsonHash" }
$Results = [ordered]@{ tools = [ordered]@{}; models = @(); json_sha256 = $JsonHash }
foreach ($Tool in @('git', 'cmake', 'ninja', 'python')) {
    $Version = (& $Tool --version 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0) { throw "Cannot query $Tool version" }
    $Results.tools[$Tool] = $Version
}
foreach ($Model in @($IQ8RModel, $BF16Model)) {
    $Item = Get-Item -LiteralPath $Model
    $Hash = (Get-FileHash -LiteralPath $Model -Algorithm SHA256).Hash
    $Want = $Expected[$Model]
    if ($Item.Length -ne $Want.Bytes) { throw "Model size mismatch: $Model" }
    if ($Hash -ne $Want.SHA256) { throw "Model SHA256 mismatch: $Model; actual $Hash" }
    $Results.models += [ordered]@{ path = $Item.FullName; bytes = $Item.Length; sha256 = $Hash }
}
$Results | ConvertTo-Json -Depth 6
Write-Host 'ENVIRONMENT_PRECHECK_PASS'
