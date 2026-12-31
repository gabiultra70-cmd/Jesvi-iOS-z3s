#!/usr/bin/env python3
"""Check cache validation with private temporary text files. Nothing is executed."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

spec = spec_from_file_location("mesa_cache", Path(__file__).with_name("z3s-mesa-cache.py"))
cache = module_from_spec(spec)
spec.loader.exec_module(cache)


class MesaCacheTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_sources(self):
        subprocess.run(["git", "init", "-q"], check=True, cwd=self.root)
        with self.assertRaises(ValueError):
            cache.sources(self.root)
        source = self.root / "tools/mesa/air/air_metal.c"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"first revision")
        subprocess.run(["git", "add", "--", "tools"], check=True, cwd=self.root)
        first = cache.sources(self.root).hexdigest()
        (self.root / "unrelated.txt").write_bytes(b"untracked")
        self.assertEqual(first, cache.sources(self.root).hexdigest())
        source.write_bytes(b"second revision")
        self.assertNotEqual(first, cache.sources(self.root).hexdigest())

    def test_inventory(self):
        files = [self.root / str(i) for i in range(len(cache.outputs))]
        for f in files:
            f.write_bytes(f.name.encode())
        hashes = [cache.sha(f) for f in files]
        manifest = self.root / "manifest.json"
        manifest.write_text(json.dumps({"key": "x", "sha256": hashes}), encoding="utf-8")
        self.assertEqual(cache.inspect(self.root, "x"), files)
        with self.assertRaises(ValueError):
            cache.inspect(self.root, "other")
        files[0].write_bytes(b"changed")
        with self.assertRaises(ValueError):
            cache.inspect(self.root, "x")
        files[0].write_bytes(b"0")
        files[1].unlink()
        with self.assertRaises(ValueError):
            cache.inspect(self.root, "x")
        files[1].write_bytes(b"1")
        manifest.write_text(json.dumps({"key": "x", "sha256": hashes[1:]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            cache.inspect(self.root, "x")


if __name__ == "__main__":
    unittest.main(verbosity=2)
