#!/usr/bin/env python3
"""Verify lab commit, source identity, patches, models and final build artifacts."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PATCH_SHA256 = 'BCD3BCB52AB17C577B08162D78B828C6E73845EC6A52FE11E6B19C37BD94AE2A'
SPLIT_PATCH_SHA256 = 'BB8C114E9832A90ABFB803899A4AB5072122EB21AD2D40000F4949786A93DB7B'
KVMEM_BUILD_PATCH_SHA256 = 'F53D3DFFA99F09297AFDF913264060F094B356C4B169475898BBF4C8AD6D636D'
EXPECTED = {
    'iq8r': ('6048448B1FFBB29DF9ED44D5277CC00FC71DB686959CC67F678C203E4D1D80AC', 3267162112),
    'bf16': ('F3C69DDA8A22FD5D2007711800AF8D8C23CBC753B419BAA0832058A5184413A1', 5501632512),
}
HISTORICAL = {
    'bin/r3di_iqr_gpu_test.exe': 'B465B0EE9169F8299A2F452A0B5B0E17B6E4EC7040B663D7ABDD18F887ED69D4',
    'radiance_home/kernels/libr3diqr.dll': '630C1714B77FEC4DFC0EB66F78BB85276B2C33B86B10E539D7576F753213164B',
    'bin/radiance-kvmem-server.exe': '71DB1994D42E9FFB7B7FB128B4298B237985D25531E6A73B1A552711B0C53CC9',
}


def sha256(path: Path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest().upper()


def git(repo: Path, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], text=True, encoding='utf-8').strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--kvmem', type=Path, required=True)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--iq8r-model', type=Path, required=True)
    parser.add_argument('--bf16-model', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    source, build, repo = args.source.resolve(), args.build.resolve(), args.repo.resolve()
    kvmem = args.kvmem.resolve()
    out = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    failures, warnings = [], []
    result = {'passed': False, 'lab': {}, 'kvmem': {}, 'source': {}, 'patches': {}, 'models': {}, 'artifacts': [],
              'warnings': warnings, 'failures': failures}
    try:
        dirty = git(repo, 'status', '--porcelain')
        commit = git(repo, 'rev-parse', 'HEAD')
        result['lab'] = {'path': str(repo), 'commit': commit, 'clean': not dirty, 'status': dirty}
        if dirty:
            failures.append('lab repository has uncommitted changes')
        kvmem_head = git(kvmem, 'rev-parse', 'HEAD')
        kvmem_changed = git(kvmem, 'diff', '--name-only').splitlines()
        kvmem_diff_check = subprocess.run(['git', '-C', str(kvmem), 'diff', '--check'], capture_output=True, text=True)
        result['kvmem'] = {'path': str(kvmem), 'head': kvmem_head, 'changed_files': kvmem_changed,
                           'diff_check_exit': kvmem_diff_check.returncode}
        if kvmem_head != 'ecfcc82f75348f453982a21352397e2d39c45a25':
            failures.append(f'unexpected KVMem HEAD: {kvmem_head}')
        if kvmem_changed != ['backends/radiance/CMakeLists.txt']:
            failures.append(f'unexpected KVMem changed-file inventory: {kvmem_changed}')
        if kvmem_diff_check.returncode:
            failures.append('KVMem git diff --check failed: ' + kvmem_diff_check.stdout + kvmem_diff_check.stderr)
        if (source / '.git').exists():
            head = git(source, 'rev-parse', 'HEAD')
            changed = git(source, 'diff', '--name-only').splitlines()
            diff_check = subprocess.run(['git', '-C', str(source), 'diff', '--check'], capture_output=True, text=True)
            result['source'] = {'head': head, 'git_metadata': True, 'changed_files': changed, 'diff_check_exit': diff_check.returncode}
            if diff_check.returncode:
                failures.append('source git diff --check failed: ' + diff_check.stdout + diff_check.stderr)
        else:
            manifest = json.loads((source / '.radiance-source-manifest.json').read_text(encoding='utf-8'))
            head = manifest['revision']
            patch_path = repo / 'patches/minicpm5-iq8r-group256-rdna3.patch'
            changed = sorted(line.split(' b/', 1)[1] for line in patch_path.read_text(encoding='utf-8').splitlines()
                             if line.startswith('diff --git a/') and ' b/' in line)
            reverse = subprocess.run(['git', '-C', str(source), 'apply', '--reverse', '--check', str(patch_path)],
                                     capture_output=True, text=True)
            result['source'] = {'head': head, 'git_metadata': False, 'changed_files': changed,
                                'offline_reverse_patch_check_exit': reverse.returncode}
            if reverse.returncode:
                failures.append('offline reverse patch check failed: ' + reverse.stdout + reverse.stderr)
        if head != 'ddcb9c69bb6c9ff270f8436bd4c059fba88ac6b7':
            failures.append(f'unexpected Radiance HEAD: {head}')
        if any(path.startswith('libr3d/') for path in changed):
            failures.append('split-KV or another libr3d change is present in the Group256 baseline')
        source_check = subprocess.run([sys.executable, str(repo / 'scripts/SourceIdentity.py'), 'patched',
            '--source', str(source), '--expected-csv', str(repo / 'manifests/group256-source-files-sha256.csv'),
            '--out', str(out.parent / 'hash-source-files.json')], capture_output=True, text=True)
        result['source']['patched_files_verified'] = source_check.returncode == 0
        if source_check.returncode:
            failures.append('patched source verification failed: ' + source_check.stdout + source_check.stderr)
    except (subprocess.CalledProcessError, OSError) as error:
        failures.append(f'Git/source inspection failed: {error}')
    patch_specs = {
        'kvmem-rdna3-test-gating': ('patches/kvmem-rdna3-libr4d-test-gating.patch', KVMEM_BUILD_PATCH_SHA256),
        'group256': ('patches/minicpm5-iq8r-group256-rdna3.patch', PATCH_SHA256),
        'splitkv-independent-not-applied': ('patches/minicpm5-attention-splitkv16-rdna3.patch', SPLIT_PATCH_SHA256),
    }
    for name, (relative, expected_hash) in patch_specs.items():
        path = repo / relative
        actual = sha256(path)
        result['patches'][name] = {'path': str(path), 'sha256': actual, 'expected_sha256': expected_hash}
        if actual != expected_hash:
            failures.append(f'{name} patch SHA256 mismatch')
    for name, model in (('iq8r', args.iq8r_model.resolve()), ('bf16', args.bf16_model.resolve())):
        expected_hash, expected_bytes = EXPECTED[name]
        actual = sha256(model)
        size = model.stat().st_size
        result['models'][name] = {'path': str(model), 'bytes': size, 'sha256': actual,
            'expected_bytes': expected_bytes, 'expected_sha256': expected_hash}
        if actual != expected_hash or size != expected_bytes:
            failures.append(f'{name} model identity mismatch')
    artifact_paths = sorted(set(HISTORICAL) | {'radiance_home/kernels/libr3d.dll', 'radiance_home/architectures/llama_dense_fp8.dll'})
    for relative in artifact_paths:
        path = build / relative
        if not path.is_file():
            failures.append(f'missing artifact: {relative}')
            continue
        actual = sha256(path)
        historical = HISTORICAL.get(relative)
        item = {'path': relative, 'bytes': path.stat().st_size, 'sha256': actual,
                'historical_sha256': historical, 'matches_historical': actual == historical if historical else None}
        result['artifacts'].append(item)
        if historical and actual != historical:
            warnings.append(f'{relative}: newly built binary differs from historical bytes; new end-to-end evidence must reference {actual}, not the historical hash')
    result['binary_identity_policy'] = 'Historical binary equality is informational, not a portability requirement. Any different final binary must have its own regression and model evidence.'
    result['passed'] = not failures
    out.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
