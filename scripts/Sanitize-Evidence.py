#!/usr/bin/env python3
"""Create path-sanitized public copies without modifying source evidence."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = [
    (re.compile(r'(?<![A-Za-z0-9_])[A-Za-z]:[\\/][^\s\"\'<>|]*'), '<LOCAL_PATH>'),
    (re.compile(r'(?<![A-Za-z0-9_])(?:\\\\)[^\s\"\'<>|]+'), '<NETWORK_PATH>'),
]
TEXT_SUFFIXES = {'.json', '.log', '.md', '.txt', '.csv', '.diff'}


def sanitize(text: str) -> str:
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def sanitize_json_value(value):
    if isinstance(value, str):
        return sanitize(value)
    if isinstance(value, list):
        return [sanitize_json_value(item) for item in value]
    if isinstance(value, dict):
        return {sanitize(key) if isinstance(key, str) else key: sanitize_json_value(item)
                for key, item in value.items()}
    return value


def main():
    copied = []
    for source_root in sorted((ROOT / 'evidence').glob('*/original')):
        destination_root = source_root.with_name('sanitized')
        destination_root.mkdir(parents=True, exist_ok=True)
        for source in sorted(source_root.rglob('*')):
            if not source.is_file() or source.suffix.lower() not in TEXT_SUFFIXES:
                continue
            relative = source.relative_to(source_root)
            destination = destination_root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            text = source.read_text(encoding='utf-8-sig', errors='replace')
            banner = 'SANITIZED COPY: local absolute paths replaced with <LOCAL_PATH>; source evidence is not modified.\n'
            if source.suffix.lower() == '.json':
                # Keep JSON machine-readable even when paths occur inside escaped quotes.
                sanitized_text = sanitize(text)
                try:
                    json.loads(sanitized_text)
                except json.JSONDecodeError:
                    sanitized_text = json.dumps(sanitize_json_value(json.loads(text)),
                        ensure_ascii=False, indent=2) + '\n'
                destination.write_text(sanitized_text, encoding='utf-8')
            else:
                destination.write_text(banner + sanitize(text), encoding='utf-8')
            copied.append(str(relative))
        (destination_root / 'SANITIZATION.md').write_text(
            '# Sanitized public evidence\n\nThese are derived copies. Absolute local paths were replaced with `<LOCAL_PATH>`. '
            'The original evidence remains local and is excluded from Git. These derived files do not claim the original file hashes; '
            'artifact/model/source hashes contained inside the evidence are unchanged.\n', encoding='utf-8')
        print(f'{source_root.parent.name}: {len(copied)} cumulative text files sanitized')


if __name__ == '__main__':
    main()
