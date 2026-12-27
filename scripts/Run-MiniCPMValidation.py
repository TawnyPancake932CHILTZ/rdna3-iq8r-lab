#!/usr/bin/env python3
"""Controlled MiniCPM IQ8R/BF16 HTTP and KVMem validation on one Windows GPU."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

MARKERS = ('ZEPHYR-731904', 'COPPER-285163')
FILLER = 'The quick brown fox jumps over the lazy dog near the quiet river bank. '


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest().upper()


def absolute_without_following_links(path: Path) -> Path:
    """Normalize an absolute path without resolving junctions/symlinks."""
    return Path(os.path.abspath(os.fspath(path)))


def port_is_free(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(('127.0.0.1', port)) != 0


def response_text(body: dict) -> str:
    message = body['choices'][0]['message']
    return (message.get('content') or '') + '\n' + (message.get('reasoning_content') or '')


def post(base: str, alias: str, messages, max_tokens: int, timeout: int):
    payload = {
        'model': alias,
        'messages': messages,
        'temperature': 0,
        'top_p': 1,
        'seed': 12345,
        'max_tokens': max_tokens,
        'chat_template_kwargs': {'enable_thinking': False},
        'stream': False,
    }
    request = urllib.request.Request(base + '/v1/chat/completions', method='POST',
        data=json.dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'})
    started = time.monotonic()
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = json.loads(response.read().decode('utf-8'))
        status = response.status
    if status != 200 or not body.get('choices'):
        raise RuntimeError(f'invalid completion response: HTTP {status}, {body}')
    return body, time.monotonic() - started


def server_command(build: Path, model: Path, port: int, alias: str):
    exe = build / 'bin/radiance-kvmem-server.exe'
    home = build / 'radiance_home'
    return [str(exe), '--model', str(model), '--radiance-home', str(home),
        '--host', '127.0.0.1', '--port', str(port), '--served-model-name', alias,
        '--kernels', 'libr3diqr,libr3d', '--tp', '1', '--max-num-seqs', '1',
        '--max-model-len', '8192', '--max-num-batched-tokens', '256',
        '--num-speculative-tokens', '0', '--spec-ngram', '0', '--mm-max-patches', '0',
        '--placement', 'all_vram', '--embedding-placement', 'vram',
        '--kv-cache-dtype', 'bf16', '--state-cache-dtype', 'f32',
        '--gpu-headroom-mib', '1024', '--host-headroom-mib', '8192',
        '--no-prefix-cache', '--prefix-cache-mib', '0', '--deterministic',
        '--kvmem-budget', '512', '--kvmem-block-tokens', '128',
        '--kvmem-replay-tokens', '512', '--kvmem-query-tokens', '256',
        '--kvmem-query-replay-tokens', '512', '--kvmem-host-mib', '2048',
        '--kvmem-sink-tokens', '128', '--kvmem-recent-tokens', '256',
        '--kvmem-cache-sessions', '1', '--kvmem-cache-min-tokens', '0',
        '--kvmem-rolling-generation', '--kvmem-drafter', 'off', '-vv']


def clean_env(build: Path, rocm: Path):
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(('RADIANCE_', 'KVMEM_', 'KV_DIAG_', 'ROCM', 'HIP_')):
            env.pop(key, None)
    env['PATH'] = os.pathsep.join([str(build / 'bin'), str(build / 'radiance_home/kernels'), str(rocm / 'bin'), env.get('PATH', '')])
    env.update({'ROCM_PATH': str(rocm), 'HIP_PATH': str(rocm),
        'RADIANCE_HOME': str(build / 'radiance_home'), 'RADIANCE_HIP_SMALL_D2H': '1',
        'KVMEM_CAPTURE_EARLY_SEAL': '1', 'OMP_NUM_THREADS': '2'})
    return env


def tail(path: Path, count=120):
    if not path.exists():
        return '<no log>'
    return '\n'.join(path.read_text(encoding='utf-8', errors='replace').splitlines()[-count:])


def run_side(label: str, model: Path, build: Path, rocm: Path, out: Path, port: int, startup_timeout: int, request_timeout: int):
    side = out / label
    side.mkdir()
    log = side / 'server.log'
    alias = 'minicpm5-validation'
    command = server_command(build, model, port, alias)
    (side / 'server-argv.json').write_text(json.dumps(command, indent=2), encoding='utf-8')
    env = clean_env(build, rocm)
    public_env_keys = ('ROCM_PATH', 'HIP_PATH', 'RADIANCE_HOME', 'RADIANCE_HIP_SMALL_D2H',
                       'KVMEM_CAPTURE_EARLY_SEAL', 'OMP_NUM_THREADS')
    public_env = {key: env[key] for key in public_env_keys}
    (side / 'environment.json').write_text(json.dumps(public_env, indent=2), encoding='utf-8')
    base = f'http://127.0.0.1:{port}'
    process = None
    records = []
    try:
        with log.open('wb') as stream:
            flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0
            process = subprocess.Popen(command, cwd=build / 'bin', env=env, stdin=subprocess.DEVNULL,
                stdout=stream, stderr=subprocess.STDOUT, creationflags=flags)
            deadline = time.monotonic() + startup_timeout
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f'{label} server exited with {process.returncode} during load')
                try:
                    with urllib.request.urlopen(base + '/v1/models', timeout=3) as response:
                        if response.status == 200:
                            break
                except (urllib.error.URLError, TimeoutError, ConnectionError):
                    time.sleep(2)
            else:
                raise RuntimeError(f'{label} server did not become ready in {startup_timeout}s')

            def ask(name, messages, max_tokens):
                body, wall = post(base, alias, messages, max_tokens, request_timeout)
                (side / f'{name}-response.json').write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding='utf-8')
                usage = body.get('usage') or {}
                timings = body.get('timings') or {}
                record = {'name': name, 'wall_seconds': wall, 'finish_reason': body['choices'][0].get('finish_reason'),
                    'text': response_text(body), 'usage': usage, 'timings': timings,
                    'response_file': f'{name}-response.json', 'passed': True}
                records.append(record)
                return record

            short = ask('short-ok', [{'role': 'user', 'content': 'Reply with exactly OK and nothing else.'}], 32)
            short['passed'] = short['text'].strip().splitlines()[0].strip() == 'OK'
            continuous = ask('continuous-128', [{'role': 'user', 'content': 'Write a detailed description of a quiet morning beside a lake.'}], 128)
            continuous['passed'] = bool(continuous['text'].strip())
            json_case = ask('json-object', [{'role': 'user', 'content': 'Return only a JSON object with exactly two keys: status whose value is "ok", and count whose numeric value is 2.'}], 64)
            try:
                parsed = json.loads(json_case['text'].strip())
                json_case['passed'] = parsed == {'status': 'ok', 'count': 2}
            except (ValueError, TypeError):
                json_case['passed'] = False
            for name, question in (('arithmetic-a', 'Calculate 347 multiplied by 829. Return only the integer.'),
                                   ('arithmetic-b', 'Calculate 1256 multiplied by 743. Return only the integer.')):
                arithmetic = ask(name, [{'role': 'user', 'content': question}], 64)
                arithmetic['quality_note'] = 'Recorded probe only; arithmetic correctness is not a Group256 pass/fail criterion.'

            long_prompt = (f'ARCHIVE_MARKER_START = {MARKERS[0]}\n' + (FILLER + '\n') * 300 +
                f'ARCHIVE_MARKER_END = {MARKERS[1]}\n'
                'Reply with the exact values of ARCHIVE_MARKER_START and ARCHIVE_MARKER_END and nothing else.')
            long_messages = [{'role': 'user', 'content': long_prompt}]
            long_case = ask('long-marker', long_messages, 96)
            long_case['markers_recovered'] = {marker: marker in long_case['text'] for marker in MARKERS}
            long_case['passed'] = all(long_case['markers_recovered'].values())
            prompt_tokens = long_case['usage'].get('prompt_tokens', 0)
            long_case['prompt_tokens'] = prompt_tokens
            long_case['passed'] = long_case['passed'] and 4300 <= prompt_tokens <= 5000
            long_response = json.loads((side / long_case['response_file']).read_text(encoding='utf-8'))
            long_assistant_content = long_response['choices'][0]['message'].get('content') or ''
            followup_messages = long_messages + [
                {'role': 'assistant', 'content': long_assistant_content},
                {'role': 'user', 'content': 'Without rereading this instruction, repeat the two archive marker values exactly.'}]
            followup = ask('long-followup-prefix', followup_messages, 96)
            followup['markers_recovered'] = {marker: marker in followup['text'] for marker in MARKERS}
            cached = (followup['usage'].get('prompt_tokens_details') or {}).get('cached_tokens', 0) or followup['timings'].get('cache_n', 0)
            followup['cached_tokens'] = cached
            followup['passed'] = all(followup['markers_recovered'].values()) and cached > 0
    except Exception:
        print(f'===== {label} server log tail =====')
        print(tail(log))
        raise
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        if process is not None:
            (side / 'server-exit-code.txt').write_text(str(process.returncode), encoding='utf-8')
    log_text = log.read_text(encoding='utf-8', errors='replace')
    selections = re.findall(r'KVMEM_SELECTION_SUMMARY[^\n]*spill=(\d+)\s+restore=(\d+)', log_text)
    spill = sum(int(item[0]) for item in selections)
    restore = sum(int(item[1]) for item in selections)
    (side / 'kvmem-lines.log').write_text('\n'.join(line for line in log_text.splitlines()
        if 'KVMEM_' in line or 'HISTORY_' in line) + '\n', encoding='utf-8')
    kvmem = {'selection_summaries': len(selections), 'spill': spill, 'restore': restore,
             'spill_restore_passed': spill > 0 and restore > 0}
    (side / 'kvmem-summary.json').write_text(json.dumps(kvmem, indent=2), encoding='utf-8')
    passed = all(record['passed'] for record in records) and kvmem['spill_restore_passed']
    summary = {'label': label, 'model': str(model), 'model_bytes': model.stat().st_size,
        'model_sha256': sha256(model), 'server_command': command, 'passed': passed,
        'tests': records, 'kvmem': kvmem,
        'quality_limits': 'Arithmetic is observational. These probes are not a comprehensive model-quality evaluation.'}
    (side / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    if not passed:
        print(tail(log))
        raise RuntimeError(f'{label} validation failed; see {side / "summary.json"}')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--rocm', type=Path, required=True)
    parser.add_argument('--iq8r-model', type=Path, required=True)
    parser.add_argument('--bf16-model', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--port', type=int, default=18427)
    parser.add_argument('--startup-timeout', type=int, default=600)
    parser.add_argument('--request-timeout', type=int, default=600)
    args = parser.parse_args()
    build = absolute_without_following_links(args.build)
    rocm = absolute_without_following_links(args.rocm)
    iq8r = absolute_without_following_links(args.iq8r_model)
    bf16 = absolute_without_following_links(args.bf16_model)
    out = absolute_without_following_links(args.out)
    if not port_is_free(args.port):
        parser.error(f'port is already in use: {args.port}; stop other model services first')
    for path in (build / 'bin/radiance-kvmem-server.exe', build / 'radiance_home/kernels/libr3diqr.dll',
                 build / 'radiance_home/kernels/libr3d.dll', iq8r, bf16, rocm / 'bin'):
        if not path.exists():
            parser.error(f'missing dependency: {path}')
    if iq8r == bf16:
        parser.error('IQ8R and BF16 paths must differ')
    out.mkdir(parents=True, exist_ok=False)
    started = datetime.now(timezone.utc).isoformat()
    try:
        iq8r_result = run_side('iq8r', iq8r, build, rocm, out, args.port, args.startup_timeout, args.request_timeout)
        if not port_is_free(args.port):
            raise RuntimeError('IQ8R server did not release the port; refusing to start BF16')
        bf16_result = run_side('bf16', bf16, build, rocm, out, args.port, args.startup_timeout, args.request_timeout)
    except Exception as error:
        failure = {'started_utc': started, 'finished_utc': datetime.now(timezone.utc).isoformat(),
                   'passed': False, 'error': str(error)}
        (out / 'summary.json').write_text(json.dumps(failure, indent=2), encoding='utf-8')
        raise
    comparison = []
    for left, right in zip(iq8r_result['tests'], bf16_result['tests']):
        lps = (left['timings'] or {}).get('predicted_per_second')
        rps = (right['timings'] or {}).get('predicted_per_second')
        comparison.append({'name': left['name'], 'iq8r_tokens_per_second': lps,
            'bf16_tokens_per_second': rps, 'iq8r_over_bf16': lps / rps if lps and rps else None})
    result = {'started_utc': started, 'finished_utc': datetime.now(timezone.utc).isoformat(),
        'passed': True, 'controlled_variables': 'Same executable, Radiance home, plugins, port, service arguments, prompts, sampling and request limits; only model file changed.',
        'iq8r': iq8r_result, 'bf16': bf16_result, 'quantization_comparison': comparison,
        'not_a_splitkv_comparison': True, 'not_a_group256_ablation': True}
    (out / 'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': True, 'comparison': comparison}, indent=2))
    print('MINICPM_VALIDATION_PASS')


if __name__ == '__main__':
    sys.exit(main())
