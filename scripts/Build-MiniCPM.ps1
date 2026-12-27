[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$WorkRoot,
    [Parameter(Mandatory=$true)][string]$Rocm,
    [Parameter(Mandatory=$true)][string]$JsonInclude,
    [string]$KvmemMirror,
    [string]$RadianceArchive,
    [ValidateRange(1, 64)][int]$Jobs = 8
)
$ErrorActionPreference = 'Stop'
$LabRoot = Split-Path -Parent $PSScriptRoot
$WorkRoot = [System.IO.Path]::GetFullPath($WorkRoot)
$Rocm = [System.IO.Path]::GetFullPath($Rocm)
$JsonInclude = [System.IO.Path]::GetFullPath($JsonInclude)
if ($WorkRoot -match '[^\x20-\x7E]' -or $WorkRoot -match '\s') { throw 'WorkRoot must be an ASCII path without whitespace.' }
if (Test-Path -LiteralPath $WorkRoot) {
    if (@(Get-ChildItem -LiteralPath $WorkRoot -Force).Count -ne 0) { throw "WorkRoot must not be reused: $WorkRoot" }
} else {
    New-Item -ItemType Directory -Path $WorkRoot | Out-Null
}
$LogDir = Join-Path $WorkRoot 'logs'
$StateDir = Join-Path $WorkRoot 'state'
New-Item -ItemType Directory -Path $LogDir, $StateDir | Out-Null
$NativeLog = Join-Path $LogDir 'native-commands.log'
$script:NativeCommandIndex = 0
Start-Transcript -LiteralPath (Join-Path $LogDir 'build-transcript.txt') | Out-Null
function Invoke-Checked([string]$FilePath, [string[]]$CommandArgs) {
    $script:NativeCommandIndex++
    $Header = "`n===== COMMAND $script:NativeCommandIndex =====`n> $FilePath $($CommandArgs -join ' ')"
    Write-Host $Header
    $Header | Out-File -LiteralPath $NativeLog -Append -Encoding utf8
    # Windows PowerShell 5.1 can promote native stderr to a terminating error
    # under EAP=Stop. Preserve raw output first, then gate only on the exit code.
    $PreviousPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    # Buffer one command at a time so Windows PowerShell 5.1 does not mix
    # Out-File UTF-8 headers with Tee-Object's UTF-16LE default encoding.
    $Output = @(& $FilePath @CommandArgs 2>&1)
    $Code = $LASTEXITCODE
    $ErrorActionPreference = $PreviousPreference
    $Output | ForEach-Object { Write-Host $_ }
    $Output | Out-File -LiteralPath $NativeLog -Append -Encoding utf8
    if ($Code -ne 0) { throw "$FilePath exited with code $Code; see $NativeLog (command $script:NativeCommandIndex)" }
}
try {
    $Python = (Get-Command python -ErrorAction Stop).Source
    foreach ($Variable in @(Get-ChildItem Env: | Where-Object { $_.Name -match '^(RADIANCE_|KVMEM_|KV_DIAG_|ROCM|HIP_|GIT_CONFIG_(COUNT|KEY_|VALUE_))' -or $_.Name -in @('CC', 'CXX', 'CMAKE_PREFIX_PATH') })) {
        Remove-Item -LiteralPath ('Env:' + $Variable.Name)
    }
    $ProgramFilesX86 = [Environment]::GetFolderPath([Environment+SpecialFolder]::ProgramFilesX86)
    if (-not $ProgramFilesX86) { $ProgramFilesX86 = ${env:ProgramFiles(x86)} }
    if (-not $ProgramFilesX86) { throw 'Could not locate 32-bit Program Files; VS 2022 Build Tools discovery is unavailable.' }
    # Some agent/service shells omit these standard variables; Launch-VsDevShell.ps1 also needs them.
    Set-Item -LiteralPath 'Env:ProgramFiles(x86)' -Value $ProgramFilesX86
    if (-not $env:ProgramFiles) {
        $ProgramFiles64 = [Environment]::GetFolderPath([Environment+SpecialFolder]::ProgramFiles)
        if ($ProgramFiles64) { Set-Item -LiteralPath 'Env:ProgramFiles' -Value $ProgramFiles64 }
    }
    $VSWhere = Join-Path $ProgramFilesX86 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (-not (Get-Command rc.exe -ErrorAction SilentlyContinue)) {
        if (-not (Test-Path -LiteralPath $VSWhere -PathType Leaf)) { throw 'rc.exe and vswhere.exe were not found. Install VS 2022 C++ Build Tools and the Windows SDK.' }
        $VSRoot = (& $VSWhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath | Select-Object -First 1)
        if (-not $VSRoot) { throw 'No VS 2022 x64 C++ toolset installation was found.' }
        $DevShell = Join-Path $VSRoot 'Common7\Tools\Launch-VsDevShell.ps1'
        if (-not (Test-Path -LiteralPath $DevShell -PathType Leaf)) { throw "VS developer environment script missing: $DevShell" }
        & $DevShell -Arch amd64 -HostArch amd64
    }
    $Rc = (Get-Command rc.exe -ErrorAction Stop).Source
    $CMake = (Get-Command cmake -ErrorAction Stop).Source
    $Ninja = (Get-Command ninja -ErrorAction Stop).Source
    $Git = (Get-Command git -ErrorAction Stop).Source
    $SourceDir = Join-Path $WorkRoot 'src'
    $Kvmem = Join-Path $SourceDir 'kvmem'
    $Radiance = Join-Path $SourceDir 'radiance-native'
    New-Item -ItemType Directory -Path $SourceDir | Out-Null
    $Offline = [bool]$KvmemMirror -or [bool]$RadianceArchive
    if ($Offline -and (-not $KvmemMirror -or -not $RadianceArchive)) { throw 'Offline mode requires both KvmemMirror and RadianceArchive.' }
    if ($Offline) {
        Invoke-Checked $Git @('clone', '--no-local', $KvmemMirror, $Kvmem)
        Invoke-Checked $Git @('-C', $Kvmem, 'checkout', '--detach', 'ecfcc82f75348f453982a21352397e2d39c45a25')
        if (Test-Path -LiteralPath (Join-Path $RadianceArchive '.git')) { throw 'RadianceArchive must be the checksummed source snapshot, not a working Git checkout.' }
        if (-not (Test-Path -LiteralPath (Join-Path $RadianceArchive '.radiance-source-manifest.json') -PathType Leaf)) { throw 'RadianceArchive lacks its pinned source manifest.' }
        Copy-Item -LiteralPath $RadianceArchive -Destination $Radiance -Recurse
        $SourceManifest = Get-Content -LiteralPath (Join-Path $Radiance '.radiance-source-manifest.json') -Raw | ConvertFrom-Json
        $Pin = Get-Content -LiteralPath (Join-Path $LabRoot 'manifests\pre-baseline.json') -Raw | ConvertFrom-Json
        if ($SourceManifest.revision -ne $Pin.radiance.commit) { throw 'Offline Radiance archive revision mismatch.' }
        if (Compare-Object @($SourceManifest.patches) @($Pin.base_patch_sha256_ordered)) { throw 'Offline Radiance base patch chain mismatch.' }
        $RadianceHead = $SourceManifest.revision
    } else {
        Invoke-Checked $Git @('init', $Kvmem)
        Invoke-Checked $Git @('-C', $Kvmem, 'remote', 'add', 'origin', 'https://github.com/kvmem/kvmem.git')
        Invoke-Checked $Git @('-C', $Kvmem, 'fetch', '--depth=1', 'origin', 'ecfcc82f75348f453982a21352397e2d39c45a25')
        Invoke-Checked $Git @('-C', $Kvmem, 'checkout', '--detach', 'FETCH_HEAD')
    }
    $KvmemHead = (& $Git -C $Kvmem rev-parse HEAD).Trim()
    if ($KvmemHead -ne 'ecfcc82f75348f453982a21352397e2d39c45a25') { throw "Unexpected KVMem HEAD: $KvmemHead" }
    & $Git -C $Kvmem status --short --branch | Set-Content -LiteralPath (Join-Path $StateDir 'kvmem-git-status.txt') -Encoding utf8
    if ($LASTEXITCODE -ne 0) { throw 'Could not record the independent KVMem clone status.' }
    $KvmemDirty = @(& $Git -C $Kvmem status --porcelain=v1)
    if ($LASTEXITCODE -ne 0 -or $KvmemDirty.Count -ne 0) { throw "Independent KVMem clone is not clean: $($KvmemDirty -join '; ')" }
    [ordered]@{ head = $KvmemHead; clone_mode = $(if ($Offline) { '--no-local' } else { 'online-depth-1-fetch' }); status = 'clean-before-build-patch'; status_porcelain = @($KvmemDirty) } |
        ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $StateDir 'kvmem-source-identity.json') -Encoding utf8
    $KvmemPatch = Join-Path $LabRoot 'patches\kvmem-rdna3-libr4d-test-gating.patch'
    $KvmemPatchHash = (Get-FileHash -LiteralPath $KvmemPatch -Algorithm SHA256).Hash
    if ($KvmemPatchHash -ne 'F53D3DFFA99F09297AFDF913264060F094B356C4B169475898BBF4C8AD6D636D') { throw "KVMem RDNA3 test-gating patch SHA256 mismatch: $KvmemPatchHash" }
    Invoke-Checked $Git @('-C', $Kvmem, 'apply', '--check', $KvmemPatch)
    Invoke-Checked $Git @('-C', $Kvmem, 'apply', $KvmemPatch)
    Invoke-Checked $Git @('-C', $Kvmem, 'diff', '--check')
    $KvmemPatchedFiles = @(& $Git -C $Kvmem diff --name-only)
    if (Compare-Object $KvmemPatchedFiles @('backends/radiance/CMakeLists.txt')) { throw "Unexpected KVMem build patch inventory: $($KvmemPatchedFiles -join ', ')" }
    & $Git -C $Kvmem status --short --branch | Set-Content -LiteralPath (Join-Path $StateDir 'kvmem-git-status-after-build-patch.txt') -Encoding utf8
    if (-not $Offline) {
        $Prepare = Join-Path $Kvmem 'backends\radiance\tools\prepare_native.py'
        Invoke-Checked $Python @($Prepare, '--destination', $Radiance)
        $RadianceHead = (& $Git -C $Radiance rev-parse HEAD).Trim()
    }
    if ($RadianceHead -ne 'ddcb9c69bb6c9ff270f8436bd4c059fba88ac6b7') { throw "Unexpected Radiance HEAD: $RadianceHead" }
    Invoke-Checked $Python @((Join-Path $PSScriptRoot 'SourceIdentity.py'), 'baseline', '--source', $Radiance, '--expected-csv', (Join-Path $LabRoot 'manifests\baseline-radiance-source-manifest.csv'), '--out', (Join-Path $StateDir 'baseline-source-verification.json'))
    $Patch = Join-Path $LabRoot 'patches\minicpm5-iq8r-group256-rdna3.patch'
    $PatchHash = (Get-FileHash -LiteralPath $Patch -Algorithm SHA256).Hash
    if ($PatchHash -ne 'BCD3BCB52AB17C577B08162D78B828C6E73845EC6A52FE11E6B19C37BD94AE2A') { throw "Group256 patch SHA256 mismatch: $PatchHash" }
    Invoke-Checked $Git @('-C', $Radiance, 'apply', '--check', $Patch)
    Invoke-Checked $Git @('-C', $Radiance, 'apply', $Patch)
    if (-not $Offline) { Invoke-Checked $Git @('-C', $Radiance, 'diff', '--check') }
    Invoke-Checked $Python @((Join-Path $PSScriptRoot 'SourceIdentity.py'), 'patched', '--source', $Radiance, '--expected-csv', (Join-Path $LabRoot 'manifests\group256-source-files-sha256.csv'), '--out', (Join-Path $StateDir 'group256-source-verification.json'))
    $ExpectedChanged = @(Select-String -LiteralPath $Patch -Pattern '^diff --git a/(.+?) b/' | ForEach-Object { $_.Matches[0].Groups[1].Value } | Sort-Object)
    $Changed = if ($Offline) { $ExpectedChanged } else { @(& $Git -C $Radiance diff --name-only | Sort-Object) }
    if (Compare-Object $Changed $ExpectedChanged) { throw "Patched file inventory differs. Actual: $($Changed -join ', ')" }
    $SourceDiff = Join-Path $StateDir 'applied-group256.diff'
    if ($Offline) { Copy-Item -LiteralPath $Patch -Destination $SourceDiff } else { & $Git -C $Radiance diff --binary | Out-File -LiteralPath $SourceDiff -Encoding utf8 }
    if ((Get-FileHash -LiteralPath $SourceDiff -Algorithm SHA256).Hash.Length -ne 64) { throw 'Could not hash applied source diff.' }

    $Build = Join-Path $WorkRoot 'build'
    if (Test-Path -LiteralPath $Build) { throw "Build directory unexpectedly exists: $Build" }
    $RocmPosix = $Rocm.Replace('\', '/')
    $BuildPosix = $Build.Replace('\', '/')
    $RadiancePosix = $Radiance.Replace('\', '/')
    $KvmemPosix = $Kvmem.Replace('\', '/')
    $JsonPosix = $JsonInclude.Replace('\', '/')
    $NinjaPosix = $Ninja.Replace('\', '/')
    $RcPosix = $Rc.Replace('\', '/')
    $Clang = (Join-Path $Rocm 'lib\llvm\bin\clang.exe').Replace('\', '/')
    $ClangXX = (Join-Path $Rocm 'lib\llvm\bin\clang++.exe').Replace('\', '/')
    $HipFlags = "--rocm-path=`"$RocmPosix`" --rocm-device-lib-path=`"$RocmPosix/lib/llvm/amdgcn/bitcode`""
    $env:ROCM_PATH = $Rocm
    $env:HIP_PATH = $Rocm
    $env:PATH = "$(Split-Path -Parent $Ninja);$Rocm\bin;$env:PATH"
    $CMakeArgs = @(
        '-S', $RadiancePosix, '-B', $BuildPosix, '-G', 'Ninja',
        "-DCMAKE_MAKE_PROGRAM=$NinjaPosix", '-DCMAKE_BUILD_TYPE=Release',
        "-DCMAKE_C_COMPILER=$Clang", "-DCMAKE_CXX_COMPILER=$ClangXX", "-DCMAKE_HIP_COMPILER=$ClangXX",
        "-DCMAKE_RC_COMPILER=$RcPosix", '-DCMAKE_HIP_ARCHITECTURES=gfx1101', '-DCMAKE_HIP_PLATFORM=amd',
        "-DCMAKE_HIP_COMPILER_ROCM_ROOT=$RocmPosix", "-DCMAKE_HIP_FLAGS=$HipFlags",
        '-DRAD_GPU_TARGETS=gfx1101', "-DRAD_HIPCC=$RocmPosix/bin/hipcc.exe", "-DRAD_HIP_RUNTIME=$RocmPosix/lib/amdhip64.lib",
        '-DRAD_WITH_HIP=ON', '-DRAD_CORE_GENERIC_GPU_TARGETS=OFF', '-DRAD_WITH_FFMPEG=OFF', '-DRAD_BUILD_TESTS=ON',
        '-DR3D_QUALIFY_QWEN_IQR=ON', "-DRAD_KVMEM_SOURCE_DIR=$KvmemPosix",
        "-DKVMEM_RADIANCE_JSON_INCLUDE_DIR=$JsonPosix",
        "-DCMAKE_INSTALL_PREFIX=$BuildPosix/install", "-DRAD_DEFAULT_HOME=$BuildPosix/radiance_home"
    )
    [ordered]@{ kvmem_commit = $KvmemHead; radiance_commit = $RadianceHead;
        kvmem_build_patch_sha256 = $KvmemPatchHash; group256_patch_sha256 = $PatchHash;
        source_mode = $(if ($Offline) { 'pinned-offline-source-and-git-mirror' } else { 'online-pinned-prepare-native' });
        configure = @($CMake) + $CMakeArgs; targets = @('radiance-kvmem-server', 'llama_dense_fp8', 'libr3d', 'libr3diqr', 'r3di_iqr_gpu_test');
        rocm = $Rocm; rc = $Rc; split_patch_applied = $false; ornith_patch_applied = $false } |
        ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $StateDir 'build-inputs.json') -Encoding utf8
    Invoke-Checked $CMake $CMakeArgs
    $NinjaFile = Join-Path $Build 'build.ninja'
    if (-not (Test-Path -LiteralPath $NinjaFile -PathType Leaf)) { throw "CMake returned success but did not generate $NinjaFile" }
    $RequiredTargets = @('radiance-kvmem-server', 'llama_dense_fp8', 'libr3d', 'libr3diqr', 'r3di_iqr_gpu_test')
    $TargetOutput = @(& $Ninja -C $Build -t targets all 2>&1)
    if ($LASTEXITCODE -ne 0) { throw "Could not enumerate Ninja targets; see $NativeLog" }
    $TargetOutput | Out-File -LiteralPath (Join-Path $LogDir 'ninja-targets.txt') -Encoding utf8
    $AvailableTargets = @($TargetOutput | ForEach-Object { ("$_" -split ':', 2)[0] })
    $MissingTargets = @($RequiredTargets | Where-Object { $_ -notin $AvailableTargets })
    if ($MissingTargets.Count -ne 0) { throw "Required Ninja targets missing: $($MissingTargets -join ', '). See $(Join-Path $LogDir 'ninja-targets.txt')" }
    Invoke-Checked $CMake (@('--build', $Build, '--parallel', "$Jobs", '--target') + $RequiredTargets)
    $Artifacts = @(
        'bin\radiance-kvmem-server.exe', 'bin\r3di_iqr_gpu_test.exe',
        'radiance_home\kernels\libr3diqr.dll', 'radiance_home\kernels\libr3d.dll',
        'radiance_home\architectures\llama_dense_fp8.dll'
    )
    $ArtifactRows = foreach ($Relative in $Artifacts) {
        $Path = Join-Path $Build $Relative
        if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Expected build artifact missing: $Path" }
        $Item = Get-Item -LiteralPath $Path
        [ordered]@{ path = $Relative.Replace('\', '/'); bytes = $Item.Length; last_write_utc = $Item.LastWriteTimeUtc.ToString('o'); sha256 = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash }
    }
    $ArtifactRows | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $StateDir 'artifacts.json') -Encoding utf8
    $ArtifactRows | Format-Table -AutoSize
    Write-Host 'CLEAN_BUILD_PASS'
} finally {
    Stop-Transcript | Out-Null
}
