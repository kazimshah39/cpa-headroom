"""Create one native CLIProxyAPI plugin archive for the current runner."""
from pathlib import Path
import hashlib
import os
import platform
import re
import zipfile

root = Path(__file__).resolve().parents[1]
version = re.search(r'(?m)^\s*version\s*=\s*"([0-9.]+)"', (root / 'plugin.go').read_text()).group(1)
goos = os.environ.get('GOOS') or {'Linux': 'linux', 'Darwin': 'darwin', 'Windows': 'windows'}[platform.system()]
goarch = os.environ.get('GOARCH') or {'x86_64': 'amd64', 'aarch64': 'arm64', 'arm64': 'arm64', 'AMD64': 'amd64'}[platform.machine()]
extension = {'linux': 'so', 'darwin': 'dylib', 'windows': 'dll'}[goos]
library = root / 'dist' / f'cpa-headroom.{extension}'
archive = root / 'dist' / f'cpa-headroom_{version}_{goos}_{goarch}.zip'
assert library.is_file(), library
notices = ['LICENSE', 'licenses/Apache-2.0', 'licenses/Go-LICENSE', 'licenses/Go-PATENTS', 'licenses/go-yaml-LICENSE', 'licenses/go-yaml-NOTICE']
with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
    z.write(library, library.name)
    for notice in notices:
        z.write(root / notice, notice)
with zipfile.ZipFile(archive) as z:
    assert z.namelist() == [library.name, *notices]
    assert z.testzip() is None
with archive.open('rb') as f:
    digest = hashlib.file_digest(f, 'sha256').hexdigest()
(root / 'dist' / 'checksums.txt').write_text(f'{digest}  {archive.name}\n', encoding='ascii', newline='\n')
print(archive.name)
