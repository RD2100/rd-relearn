import sqlite3
import unittest
from datetime import date, timedelta
from unittest.mock import patch

from memory import Memory


class Tests(unittest.TestCase):
    def setUp(self):
        self.m = Memory(":memory:")
        self.addCleanup(self.m.db.close)
        self.key = self.m.draft("A", "当演示时，使用样例")

    def test_review(self):
        self.assertFalse(self.m.rows("A"))
        self.m.change("A", self.key, "approve")
        self.assertEqual(self.m.rows("A", keyword="样例")[0]["id"], self.key)
        self.assertFalse(self.m.rows("A", keyword="%"))
        self.assertFalse(self.m.rows("B"))
        with self.assertRaises(ValueError):
            self.m.change("B", self.key, "delete")

    def test_replace_and_expire(self):
        self.m.change("A", self.key, "approve")
        tomorrow = date.today() + timedelta(days=1)
        new = self.m.draft("A", "当演示时，只放截图", tomorrow.isoformat())
        with self.assertRaises(ValueError):
            self.m.change("A", new, "approve")
        self.m.change("A", new, "approve", self.key)
        self.assertEqual([r["id"] for r in self.m.rows("A")], [new])
        with patch("memory.date") as clock:
            clock.today.return_value = tomorrow
            self.assertFalse(self.m.rows("A"))
        self.assertFalse(self.m.rows("A"))
        self.assertEqual(self.m.rows("A", "expired")[0]["id"], new)

    def test_feedback(self):
        self.m.change("A", self.key, "approve")
        self.m.change("A", self.key, "good")
        self.m.change("A", self.key, "bad")
        self.assertFalse(self.m.rows("A"))
        row = self.m.rows("A", "retired")[0]
        self.assertEqual((row["good"], row["bad"]), (1, 1))
        with self.assertRaises(ValueError):
            self.m.change("A", self.key, "approve")
        self.m.change("A", self.key, "delete")
        self.assertFalse(self.m.rows("A", "retired"))

    def test_preserve_action(self):
        for action in ("请假", "请客户确认", "请勿上传"):
            key = self.m.draft("B", "当有事时，" + action)
            self.assertEqual(self.m.rows("B", "draft")[0]["action"], action)
            self.m.change("B", key, "delete")

    def test_dedup(self):
        for line in ("当演示时，使用样例", "随便", "当 时，做法"):
            with self.assertRaises(ValueError):
                self.m.draft("A", line)
        with self.assertRaises(ValueError):
            self.m.draft("A", "当查账时，核对来源", "2000-01-01")

    def test_failed_replacement(self):
        self.m.change("A", self.key, "approve")
        new = self.m.draft("A", "当演示时，只放截图")
        self.m.db.execute("""CREATE TRIGGER fail BEFORE UPDATE ON rules
            WHEN NEW.state='active' BEGIN SELECT RAISE(ABORT,'test'); END;""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.m.change("A", new, "approve", self.key)
        self.assertEqual(self.m.rows("A")[0]["id"], self.key)


if __name__ == "__main__":
    unittest.main()
