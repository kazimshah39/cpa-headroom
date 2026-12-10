#!/usr/bin/env python3
"""Download checksum-pinned host and Combo Access fixtures for native integration."""
import argparse
import hashlib
import io
from pathlib import Path
import tarfile
import urllib.request
import zipfile

HOST_VERSION = '8.1.13'
COMBO_VERSION = '0.1.13'
TARGETS = {
    'linux/amd64': ('27b21577cc3b25b594a2b028d2e96b0f299b5e40e1d9722dff5a1cb7d0035ee8', 'ab7bc5247d27125669bd91944e606016e3ffa07118e79b6342543f3c885a573b'),
    'linux/arm64': ('51cfbbeffd104fde7a3829116130453d8aae46e841666a0080c6960f2b3f96bf', '7ab6286154e6151b7930d21b6dfb54e4f682d39ccd8226748478879f41360306'),
    'darwin/amd64': ('5f8bea6c505b74ab219b67d380760a71f485d3180ec551dd953707fce214569a', '8d664c1efdbdf7f87ba2c48ed8851bbf2980738d71eefc1ac4878f8a271c7adc'),
    'darwin/arm64': ('353b042d28108547a2e8a1ea1b50b66fd04a9096681de4456f03df402ca40a8b', '5ead34ad95fcc64f6a17fd1684e56fd51e92180eeec10ac7fb2b8b2258752a68'),
    'windows/amd64': ('d08996b22d67f9e2a72d500b86a5fd38bb76b5e9a854d84e1cbf2ff97829df3c', '0d5bd74d036e5bef5dc183ee4f1b79c9d1501a713935e2cd7863a934c3e1403a'),
    'windows/arm64': ('bbc1898ea3a0dae4e2555569b0ebd1df979b6f9b0cc98cd345ea15cb119f0aca', 'f11576eb1483d00c9c2efe732a53c11e191ff34c2b4cd51c94e23471ce092de8'),
}
INTEL_HOST_HASHES = {'8.1.19': 'fdcbd9f301e4c0f5c31c95791d38289a48883c7a6c8771b6a580507ec5f5fff5'}
EXT = {'linux': 'so', 'darwin': 'dylib', 'windows': 'dll'}


def fetch(owner_repo, version, name, digest):
    url = f'https://github.com/{owner_repo}/releases/download/v{version}/{name}'
    with urllib.request.urlopen(url, timeout=90) as res:
        body = res.read()
    if hashlib.sha256(body).hexdigest() != digest:
        raise ValueError(f'Checksum mismatch: {name}')
    print(f'Verified {name}')
    return io.BytesIO(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('platform', choices=TARGETS)
    parser.add_argument('output', type=Path)
    parser.add_argument('--host-version', default=HOST_VERSION, choices=(HOST_VERSION, *INTEL_HOST_HASHES))
    args = parser.parse_args()
    if args.host_version != HOST_VERSION and args.platform != 'darwin/amd64':
        parser.error('alternate host fixtures are only pinned for Intel Macs')
    os_name, arch = args.platform.split('/')
    windows = os_name == 'windows'
    host_name = 'cli-proxy-api.exe' if windows else 'cli-proxy-api'
    label = 'aarch64' if arch == 'arm64' else arch
    suffix = 'zip' if windows else 'tar.gz'
    host_hash, combo_hash = TARGETS[args.platform]
    host_hash = INTEL_HOST_HASHES.get(args.host_version, host_hash)
    host_asset = f'CLIProxyAPI_{args.host_version}_{os_name}_{label}.{suffix}'
    combo_asset = f'cpa-combo-access_{COMBO_VERSION}_{os_name}_{arch}.zip'
    host = fetch('router-for-me/CLIProxyAPI', args.host_version, host_asset, host_hash)
    if windows:
        with zipfile.ZipFile(host) as z:
            binary = z.read(host_name)
    else:
        with tarfile.open(fileobj=host, mode='r:gz') as t, t.extractfile(host_name) as member:
            binary = member.read()
    args.output.mkdir(parents=True, exist_ok=True)
    path = args.output / host_name
    path.write_bytes(binary)
    path.chmod(0o755)
    combo = fetch('kazimshah39/cpa-plugin-combo-access', COMBO_VERSION, combo_asset, combo_hash)
    ext = EXT[os_name]
    with zipfile.ZipFile(combo) as z:
        (args.output / f'cpa-combo-access-v{COMBO_VERSION}.{ext}').write_bytes(z.read(f'cpa-combo-access.{ext}'))


if __name__ == '__main__':
    main()
