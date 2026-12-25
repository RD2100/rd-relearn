"""Isolated, synthetic checks for the optional phrase index."""
from datetime import date
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import bridge
import lookup
from memory import Memory


class IndexTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="示例 索引 ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        change = patch.dict(os.environ, {"LOCALAPPDATA": temp.name, "HOME": temp.name})
        change.start()
        self.addCleanup(change.stop)
        root = patch.object(bridge, "ROOT", self.base)
        root.start()
        self.addCleanup(root.stop)
        self.file = self.base / "scene-index.json"
        lookup.init_example(self.file)
        self.book = Memory(bridge.notebook())
        self.addCleanup(self.book.db.close)
        self.scene, self.alias = "南桥店订单演示", "南桥店订单展示"

    def ask(self, key):
        return lookup.lookup(key, self.file)

    def test_lifecycle(self):
        key = self.book.draft("Agent", "当南桥店订单演示时，三图")
        self.assertEqual(self.ask(self.alias), {"status": "none", "scene": self.scene})
        self.book.change("Agent", key, "approve")
        self.assertEqual(bridge.recall(bridge.notebook(), self.alias), {"status": "none"})
        self.assertEqual(self.ask(" 给南桥过一遍下单流程 "), self.ask(self.scene))
        self.assertEqual(self.ask(self.alias)["action"], "三图")
        new = self.book.draft("Agent", "当南桥店订单演示时，等待确认")
        self.assertEqual(self.ask(self.alias)["action"], "三图")
        self.book.change("Agent", new, "approve", key)
        self.assertEqual(self.ask(self.alias)["action"], "等待确认")
        self.book.change("Agent", new, "stop")
        self.assertEqual(self.ask(self.alias), {"status": "none", "scene": self.scene})

    def test_expiry_and_neighbor(self):
        for name in ("南桥", "北岸"):
            key = self.book.draft("Agent", f"当{name}店订单演示时，{name}的交法")
            self.book.change("Agent", key, "approve")
        with self.book.db:
            self.book.db.execute("UPDATE rules SET until_day=? WHERE scene=?",
                                 (date.today().isoformat(), self.scene))
        before = bridge.notebook().read_bytes()
        self.assertEqual(self.ask(self.alias)["status"], "none")
        self.assertEqual(bridge.notebook().read_bytes(), before)
        self.assertEqual(self.ask("北岸店订单展示")["action"], "北岸的交法")
        self.assertEqual(self.ask("订单展示"), {"status": "unmapped"})
        self.assertEqual(self.ask("南桥店訂单展示"), {"status": "unmapped"})

    def test_other_real_name_blocks_alias(self):
        k = self.book.draft("Agent", "当南桥店订单演示时，三图")
        self.book.change("Agent", k, "approve")
        old = self.book.draft("Agent", "当南桥店订单展示时，别的事项")
        for op in (None, "approve", "stop"):
            if op:
                self.book.change("Agent", old, op)
            self.assertEqual(self.ask(self.alias), {"status": "conflict"})
        self.assertEqual(self.ask(self.scene)["action"], "三图")

    def test_personal_and_other_copies_excluded(self):
        k = self.book.draft("个人", "当南桥店订单演示时，仅自己")
        self.book.change("个人", k, "approve")
        self.assertEqual(self.ask(self.alias)["status"], "none")
        k = self.book.draft("Agent", "当南桥店订单演示时，三图")
        self.book.change("Agent", k, "approve")
        with patch.object(bridge, "ROOT", self.base / "另一本"):
            self.assertEqual(self.ask(self.alias)["status"], "none")

    def test_legacy_ideographic_space_and_read_only(self):
        name = "南桥　订单"
        key = self.book.draft("Agent", f"当{name}时，三图")
        self.book.change("Agent", key, "approve")
        self.file.write_text('{"南桥　订单":["南桥讲解"],"北岸":["北店"]}', encoding="utf-8")
        self.assertEqual(bridge.recall(bridge.notebook(), name)["action"], "三图")
        self.assertEqual(self.ask("南桥讲解")["action"], "三图")
        self.assertEqual(self.ask(name)["action"], "三图")
        self.assertEqual(self.ask("北店"), {"status": "none", "scene": "北岸"})
        with patch.object(bridge, "ROOT", self.base / "空"):
            path = bridge.notebook(create=False)
            self.assertFalse(path.parent.exists())
            self.assertEqual(self.ask(name)["status"], "none")
            self.assertFalse(path.parent.exists())

    def test_bad_index(self):
        for text in ('[]', '{', '{"甲":[],"甲":[]}', '{"甲":["乙"],"乙":[]}',
                     '{"甲":["同名"],"乙":[" 同名"]}', '{"甲":[null]}', '{"甲":"乙"}',
                     '{"甲":[{}]}', '{" ":[]}', '{"甲":["a\\nb"]}', '{"甲":["' + "a"*201 + '"]}'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.file.write_text(text, encoding="utf-8")
                self.ask("甲")
        self.file.write_text('{"甲":["乙"]}', encoding="utf-8-sig")
        self.assertEqual(self.ask("乙"), {"status": "none", "scene": "甲"})

    def test_cli_and_no_clobber(self):
        # Run a fresh copy. The real installation's index and notebook stay out.
        program = self.base / "新副本"
        program.mkdir()
        for name in ("lookup.py", "bridge.py", "memory.py"):
            shutil.copyfile(Path(__file__).with_name(name), program / name)

        def run(*args):
            return subprocess.run([sys.executable, "-E", "-s", "-S", "-B", "-X", "utf8",
                                   str(program / "lookup.py"), *args], cwd=self.base,
                                  capture_output=True, encoding="utf-8")

        self.assertNotEqual(run("--query", "南桥").returncode, 0)
        self.assertEqual(json.loads(run("--init-example").stdout)["status"], "created")
        self.assertEqual(json.loads(run("--query", self.alias).stdout)["scene"], self.scene)
        index = program / "scene-index.json"
        index.write_text("bad data", encoding="utf-8")
        for args in [("--init-example",), ("--query", "南桥"), ("--query", "")]:
            result = run(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
        self.assertEqual(index.read_text(encoding="utf-8"), "bad data")


if __name__ == "__main__":
    unittest.main()
