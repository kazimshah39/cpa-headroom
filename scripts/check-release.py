#!/usr/bin/env python3
"""Verify every release archive and write or check the combined SHA-256 file."""
import argparse
import hashlib
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.search(r'(?m)^\s*version\s*=\s*"([0-9.]+)"', (ROOT / 'plugin.go').read_text())[1]
EXT = {'linux': 'so', 'darwin': 'dylib', 'windows': 'dll'}
NOTICES = {'LICENSE', 'licenses/Apache-2.0', 'licenses/Go-LICENSE', 'licenses/Go-PATENTS', 'licenses/go-yaml-LICENSE', 'licenses/go-yaml-NOTICE'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--write-checksums', action='store_true')
    args = p.parse_args()
    base = args.directory
    archives = {f'cpa-headroom_{VERSION}_{os_name}_{arch}.zip': ext
                for os_name, ext in EXT.items()
                for arch in (('arm64',) if os_name == 'darwin' else ('amd64', 'arm64'))}
    if {path.name for path in base.glob('*.zip')} != archives.keys():
        raise ValueError('Expected exactly five current-version platform archives')
    sums = []
    for name, ext in sorted(archives.items()):
        archive = base / name
        with zipfile.ZipFile(archive) as z:
            lib = f'cpa-headroom.{ext}'
            expected = NOTICES | {lib}
            if set(z.namelist()) != expected or len(z.namelist()) != len(expected) or z.testzip() is not None:
                raise ValueError(f'Unexpected or corrupt ZIP contents: {name}')
            if not z.getinfo(lib).file_size:
                raise ValueError(f'Empty library: {name}')
            for notice in NOTICES:
                if (ROOT / notice).read_bytes() != z.read(notice):
                    raise ValueError(f'Incorrect notice {notice}: {name}')
        with archive.open('rb') as f:
            sums.append(f'{hashlib.file_digest(f, "sha256").hexdigest()}  {name}\n')
    checksums = base / 'checksums.txt'
    manifest = ''.join(sums)
    if args.write_checksums:
        checksums.write_text(manifest, encoding='ascii', newline='\n')
    elif checksums.read_text(encoding='ascii') != manifest:
        raise ValueError('Incorrect checksums.txt')
    print(f'Verified all five v{VERSION} archives and checksums.txt')


if __name__ == '__main__':
    main()
