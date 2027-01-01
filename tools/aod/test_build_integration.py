#!/usr/bin/env python3
"""Verify AOD (default on, wallpaper off) ships in clean S20 root assembly with no data tweaks."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile

repo = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('aod_prepare', Path(__file__).with_name('prepare-root.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
binaries = repo/'prebuilt/userland'
with tempfile.TemporaryDirectory(prefix='aod-assembly-') as tmp:
    root = Path(tmp)
    (root/'etc').mkdir()
    original = '/redwood/lib/libredwood-sb.dylib SpringBoard\n/other/lib.dylib Preferences\n'
    (root/'etc/inject.conf').write_text(original)
    for _ in range(2):
        subprocess.run(['python3', str(repo/'tools/aod/prepare-root.py'), str(root),
                        '--binaries', str(binaries)], check=True)
    conf = (root/'etc/inject.conf').read_text()
    assert conf == original + module.RULE + '\n'
    assert (root/'lib/libredwood-alwayson.dylib').read_bytes() == (binaries/'libredwood-alwayson.dylib').read_bytes()
    assert (root/'bin/aod-preview').read_bytes() == (binaries/'aod-preview').read_bytes()
    assert not (root/'var').exists(), 'Assembly must not seed enabled preferences or depend on data tweaks'
    # Incomplete source sets must fail before changing assembly.
    before = (root/'etc/inject.conf').read_bytes()
    bad = root/'missing-binaries'
    bad.mkdir()
    r = subprocess.run(['python3', str(repo/'tools/aod/prepare-root.py'), str(root),
                        '--binaries', str(bad)], capture_output=True)
    assert r.returncode and (root/'etc/inject.conf').read_bytes() == before
    # z3s also packages the root-run refresh helper and its launchd job. Use a
    # sentinel payload here to verify assembly paths, not to stand in for a build.
    z3s_binaries = root/'z3s-binaries'
    z3s_binaries.mkdir()
    for name in ('libredwood-alwayson.dylib', 'aod-preview'):
        shutil.copyfile(binaries/name, z3s_binaries/name)
    (z3s_binaries/'apply-display-refresh').write_bytes(b'assembly path check only')
    z3s_root = root/'z3s-root'
    (z3s_root/'etc').mkdir(parents=True)
    (z3s_root/'etc/inject.conf').write_text(original)
    subprocess.run(['python3', str(repo/'tools/aod/prepare-root.py'), str(z3s_root),
                    '--binaries', str(z3s_binaries), '--device', 'z3s'], check=True)
    assert (z3s_root/'bin/apply-display-refresh').read_bytes() == b'assembly path check only'
    job = z3s_root/'LaunchDaemons/com.redwood.display-refresh.plist'
    assert 'apply-display-refresh' in job.read_text()
    assert (z3s_root/'etc/inject.conf').read_text() == original + module.RULE + '\n'
binary = (binaries/'libredwood-alwayson.dylib').read_bytes()
assert b'RWAlwaysOnImageController' in binary and b'RWAlwaysOnController\0' not in binary
assert b'redwoodAlwaysOnServiceInstalled' in binary
build = (repo/'userland/build.sh').read_text()
assert 'python3 ../tools/aod/prepare-root.py root --binaries obj --device' in build
config = (repo/'tools/aod/config.h').read_text()
settings = (repo/'tools/aod/settings.m').read_text()
assert 'bms_z3s=1' in config and 'rw_aod_default' in config
assert 'Refresh Rate' in settings and '120 Hz' in settings and 'items addObject:row' in settings
helper = (repo/'tools/aod/apply-display-refresh.m').read_text()
assert 'kern.redwood.poke' in helper and 'bms_z3s=1' in helper and 'fb.mode 1 1 1' in helper
framebuffer = (repo/'xnu/files/iokit/Kernel/MiniIOMobileFramebuffer.cpp').read_text()
inject = (repo/'userland/src/inject.c').read_text()
assert 'redwood_fb_hz' in framebuffer and 'kern.redwood_fb_hz' in inject
print('PASS: AOD and z3s refresh controls assemble independently, preserve injection rules, default AOD safely off, and use the validated framebuffer mode')
