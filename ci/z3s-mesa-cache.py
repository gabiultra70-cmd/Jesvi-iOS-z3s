#!/usr/bin/env python3
"""Cache just the outputs of the two host Mesa builds. Never cache test results."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.cache/z3s-host-mesa'
MAC = sys.platform == 'darwin'
# Keep each destination fixed. Paths read from a manifest are never used as
# extraction paths. Rebuild when any compiler, SDK, Mesa or driver input changes.
if MAC:
    base = ROOT / '.cache/mesa-macos-test'
    drivers = base / 'build-softpipe-panfrost/src/gallium'
    outputs = [drivers / 'targets/osmesa/libOSMesa.8.dylib',
               drivers / 'drivers/panfrost/libredwoodair.dylib',
               drivers / 'drivers/panfrost/air_run',
               base / 'out/exported-gl.txt', base / 'out/gl.xml']
else:
    src = ROOT / 'build/mesa-host/build/src'
    drivers = src / 'gallium/drivers/freedreno'
    outputs = [src / 'compiler/air/air2nir', drivers / 'ir3_compiler',
               drivers / 'air_run', drivers / 'libredwoodair.so', drivers / 'air_metal_test']


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for buf in iter(lambda: f.read(1024 * 1024), b''):
            h.update(buf)
    return h.hexdigest()


def sources(root):
    inputs = ['tools/mesa', 'ci/z3s-mesa-cache.py',
              '.github/workflows/ci.yml', '.github/actions/z3s-mesa/action.yml']
    if MAC:
        inputs += ['tools/mk-mesa.sh', 'ci/check-z3s-graphics.sh']
    else:
        inputs += ['tools/air/mk-host.sh', 'ci/check-z3s-air.sh']
    paths = subprocess.check_output(['git', 'ls-files', '-z', '--', *inputs], cwd=root).decode().split('\0')
    if not any(paths):
        raise ValueError('Missing tracked Mesa inputs')
    h = hashlib.sha256()
    for path in sorted(filter(None, paths)):
        h.update(path.encode() + b'\0' + sha(root / path).encode())
    return h


def key():
    def command(*cmd):
        return subprocess.check_output(cmd, cwd=ROOT, stderr=subprocess.STDOUT)

    h = sources(ROOT)
    for item in (platform.system(), platform.machine(), platform.release(),
                 os.environ.get('ImageOS', ''), os.environ.get('ImageVersion', ''),
                 os.environ.get('GITHUB_REPOSITORY', ''), os.environ.get('GITHUB_REF', '')):
        h.update(b'\0' + item.encode())
    for tool in ('cc', 'c++'):
        h.update(command(tool, '--version'))
    if MAC:
        h.update(command('xcodebuild', '-version'))
        h.update(command('xcrun', '--sdk', 'macosx', '--show-sdk-build-version'))
        h.update(sha(Path(command('xcrun', '--find', 'ld').decode().strip())).encode())
    else:
        h.update(command('ld', '--version'))
    return 'z3s-host-mesa-v1-' + h.hexdigest()


def inspect(directory, identity):
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['key'] != identity or len(manifest['sha256']) != len(outputs):
        raise ValueError('Mesa cache inputs or inventory differ')
    files = [directory / str(i) for i in range(len(outputs))]
    for file, digest in zip(files, manifest['sha256']):
        if file.is_symlink() or not file.is_file() or file.stat().st_size == 0 or sha(file) != digest:
            raise ValueError('Invalid cached file ' + file.name)
    return files


def store(identity):
    CACHE.mkdir(parents=True, exist_ok=True)
    digests = []
    for i, original in enumerate(outputs):
        if not original.is_file() or not original.stat().st_size:
            raise ValueError('Missing host build output ' + str(original))
        shutil.copyfile(original, CACHE / str(i))
        digests.append(sha(original))
    (CACHE / 'manifest.json').write_text(
        json.dumps({'key': identity, 'sha256': digests}) + '\n', encoding='utf-8')
    inspect(CACHE, identity)
    print('PASS: verified all five new Mesa host outputs')


def restore(identity):
    files = inspect(CACHE, identity)
    for file, dest in zip(files, outputs):
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_symlink() or ROOT not in dest.resolve().parents:
            raise ValueError('Invalid host build destination')
        shutil.copyfile(file, dest)
        dest.chmod(stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
    if not MAC:
        for binary in outputs:
            deps = subprocess.check_output(['ldd', str(binary)], text=True)
            if 'not found' in deps:
                raise ValueError(f'Unresolved dependencies for {binary.name}: {deps}')
    print('PASS: restored all five host Mesa outputs with matching inputs and hashes')


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'key':
        print(key())
    elif mode in ('store', 'restore', 'check'):
        identity = sys.argv[2]
        if identity != key():
            sys.exit('Mesa inputs changed during this job')
        if mode == 'store':
            store(identity)
        elif mode == 'restore':
            restore(identity)
        else:
            for file, dest in zip(inspect(CACHE, identity), outputs):
                if sha(file) != sha(dest):
                    sys.exit(f'Host Mesa output changed after restoration: {dest}')
            print('PASS: rechecked host outputs before running the new tests')
    else:
        sys.exit('usage: z3s-mesa-cache.py key | store KEY | restore KEY | check KEY')
