#!/usr/bin/env python3
"""Run the real IQR GPU numerical and complete qualification suites."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--rocm', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    build, rocm, out = args.build.resolve(), args.rocm.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    executable = build / 'bin/r3di_iqr_gpu_test.exe'
    plugin = build / 'radiance_home/kernels/libr3diqr.dll'
    for path in (executable, plugin, rocm / 'bin'):
        if not path.exists():
            parser.error(f'missing runtime dependency: {path}')
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(('RADIANCE_', 'KVMEM_', 'KV_DIAG_', 'ROCM', 'HIP_')):
            env.pop(key, None)
    env['PATH'] = os.pathsep.join([str(build / 'bin'), str(build / 'radiance_home/kernels'), str(rocm / 'bin'), env.get('PATH', '')])
    env['ROCM_PATH'] = str(rocm)
    env['HIP_PATH'] = str(rocm)
    env['RADIANCE_HIP_SMALL_D2H'] = '1'
    results = []
    try:
        for name, extra, marker in (
            ('iq8r-group256', ['--iq8r'], 'IQ8R_GROUP256_NUMERICAL_PASS'),
            ('full-group128-group256', [], 'IQR_GPU_QUALIFICATION_PASS'),
        ):
            log = out / f'{name}.log'
            command = [str(executable), str(plugin), *extra]
            with log.open('w', encoding='utf-8', errors='replace') as stream:
                completed = subprocess.run(command, env=env, cwd=build, stdout=stream, stderr=subprocess.STDOUT)
            text = log.read_text(encoding='utf-8', errors='replace')
            passed = completed.returncode == 0 and marker in text
            results.append({'name': name, 'argv': command, 'exit_code': completed.returncode,
                            'required_marker': marker, 'marker_found': marker in text,
                            'log': log.name, 'passed': passed})
            print(f'===== {name}: exit={completed.returncode}, marker={marker in text} =====')
            if not passed:
                print('\n'.join(text.splitlines()[-120:]))
                raise RuntimeError(f'{name} failed; raw log: {log}')
            print('\n'.join(line for line in text.splitlines() if marker in line))
        summary = {'created_utc': datetime.now(timezone.utc).isoformat(), 'passed': True, 'tests': results}
    except Exception as error:
        summary = {'created_utc': datetime.now(timezone.utc).isoformat(), 'passed': False,
                   'error': str(error), 'tests': results}
        (out / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        raise
    (out / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print('REGRESSION_PASS')


if __name__ == '__main__':
    sys.exit(main())
