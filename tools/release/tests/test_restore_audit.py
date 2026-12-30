import hashlib
import json
from pathlib import Path
import sys
import tempfile
import subprocess
import unittest
import zipfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from restore_audit import audit_package
from twrp_package import device_config, restore_preflight_readme
from manage import ROOT, profile


class RestoreAuditTests(unittest.TestCase):
    def test_z3s_restore_geometry(self):
        config = device_config(profile('z3s'), 'restore', 'restore', False)
        self.assertFalse(config['allow_writes'])
        self.assertFalse(config['installer_validated'])
        self.assertEqual(config['models'], ['SM-G988B'])
        self.assertEqual(config['products'], ['z3s'])
        # Inclusive 4 KiB LBAs measured on the 128 GB z3s. The optional
        # up_param size needs separate confirmation in recovery.
        ranges = {'boot': (31120, 46223), 'recovery': (46224, 63071),
                  'super': (103424, 2407423), 'userdata': (2850304, 31232511)}
        for name, (first, last) in ranges.items():
            self.assertEqual(config['partitions'][name], (last - first + 1) * 4096)
        self.assertEqual(config['stash_offset'], config['partitions']['super'] - (2 << 20))
        self.assertEqual(config['android_super'], {
            'metadata_max_size': 65536, 'metadata_slots': 2, 'logical_block_size': 4096,
            'alignment': 1048576, 'first_logical_sector': 2048,
            'groups': [{'name': 'group_basic', 'max_size': 9432989696}]})

    def make(self, root, change=None, extra=False, instructions=None):
        path = root / 'restore_preflight.zip'
        config = device_config(profile('x1slte'), 'restore', 'restore', False)
        if change:
            change(config)
        elf = bytearray(64)
        elf[:6] = b'\x7fELF\x02\x01'
        elf[18:20] = b'\xb7\x00'
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('installer.json', json.dumps(config))
            z.writestr('README.txt', instructions or restore_preflight_readme(profile('x1slte')))
            z.writestr('META-INF/com/google/android/update-binary', elf)
            z.writestr('META-INF/com/google/android/updater-script', '# native')
            if extra:
                z.writestr('firmware.bin', b'private firmware')
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        Path(str(path) + '.sha256').write_text(f'{sha}  {path.name}\n')
        Path(str(path) + '.build.json').write_text(json.dumps(dict(zip_sha256=sha, action='restore',
            source_dirty=False, writes_enabled=False, hardware_qualified=False, device='x1slte', source_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip())))
        return path

    def test_exact_preflight_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(audit_package(self.make(Path(d)))['writes_enabled'])

    def test_preflight_has_no_destructive_directions(self):
        instructions = restore_preflight_readme(profile('z3s'))
        self.assertIn('PREFLIGHT ONLY', instructions)
        self.assertIn('Do not wipe or format anything', instructions)
        for phrase in ('Wipe >', 'Format Data', 'Volume Up', 'Odin'):
            self.assertNotIn(phrase, instructions)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, 'instructions'):
                audit_package(self.make(Path(d), instructions=restore_preflight_readme(profile('x1slte'))
                                        + 'Wipe > Format Data'))

    def test_rejects_extra_firmware_even_with_valid_checksums(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, 'inventory'):
                audit_package(self.make(Path(d), extra=True))

    def test_rejects_enabled_writes_or_unexpected_partition(self):
        for change in (lambda c: c.update(allow_writes=True),
                       lambda c: c['partitions'].update(efs=1024)):
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaisesRegex(ValueError, 'config'):
                    audit_package(self.make(Path(d), change))

    def test_rejects_modified_zip(self):
        with tempfile.TemporaryDirectory() as d:
            path = self.make(Path(d))
            path.write_bytes(path.read_bytes() + b'tamper')
            with self.assertRaisesRegex(ValueError, 'checksum'):
                audit_package(path)
