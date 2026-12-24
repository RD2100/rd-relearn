"""Synthetic local tests, never use a live rules directory."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import bridge
from memory import Memory


class BridgeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="模拟 项目 ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.env = {"LOCALAPPDATA": temp.name, "HOME": temp.name}
        with patch.dict(os.environ, self.env):
            self.path = bridge.notebook()

    def run_cli(self, *args):
        raw = subprocess.check_output([sys.executable, "-E", "-s", "-S", "-B", "-X", "utf8",
                                       str(bridge.ROOT / "bridge.py"), *args],
                                      env=dict(os.environ, **self.env), cwd=self.base)
        return json.loads(raw)

    def test_cli_consent(self):
        self.assertEqual(self.run_cli("suggest", "演示", "仅用样例")["status"], "pending")
        self.assertEqual(self.run_cli("recall", "演示"), {"status": "none"})
        book = Memory(self.path)
        self.addCleanup(book.db.close)
        book.change("Agent", 1, "approve")
        self.assertEqual(self.run_cli("recall", "演示")["action"], "仅用样例")
        self.assertEqual(self.run_cli("recall", "演")["status"], "none")
        book.change("Agent", 1, "stop")
        self.assertEqual(self.run_cli("recall", "演示")["status"], "none")

    def test_isolation(self):
        with patch.dict(os.environ, self.env), patch.object(bridge, "ROOT", self.base):
            other = bridge.notebook()
        self.assertNotEqual(self.path, other)
        for path in (other, self.path.parents[2] / "rules.sqlite3"):
            book = Memory(path)
            book.change("Agent", book.draft("Agent", "当演示时，测试"), "approve")
            book.db.close()
        self.assertEqual(self.run_cli("recall", "演示")["status"], "none")

    def test_format(self):
        for scene in ("演示时，只", "", "演示\n订单"):
            with self.assertRaises(ValueError):
                bridge.suggest(self.path, scene, "样例")


if __name__ == "__main__":
    unittest.main()
