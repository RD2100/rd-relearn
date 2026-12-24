"""Local rule lifecycle. All state transitions run in SQLite transactions."""
from datetime import date
import re
import sqlite3


def fields(line):
    """Extract a draft from a deliberately small, explicit sentence format."""
    parts = re.fullmatch(r"当(.+?)时[，,](.+)", line.strip())
    if not parts:
        raise ValueError("请写成「当给客户演示时，只用样例订单」")
    return tuple(s.strip() for s in parts.groups())


class Memory:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=2)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS rules(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project TEXT NOT NULL, scene TEXT NOT NULL, action TEXT NOT NULL,
              until_day TEXT NOT NULL, state TEXT NOT NULL,
              good INTEGER NOT NULL DEFAULT 0, bad INTEGER NOT NULL DEFAULT 0);
            CREATE UNIQUE INDEX IF NOT EXISTS one_active
              ON rules(project,scene) WHERE state='active';
        """)

    def expire(self):
        self.db.execute("""UPDATE rules SET state='expired'
            WHERE state IN ('draft','active') AND until_day!='' AND until_day<=?""",
                        (date.today().isoformat(),))

    def draft(self, project, line, until=""):
        scene, action = fields(line)
        project, until = project.strip(), until.strip()
        if not project or not scene or not action or max(map(len, (project, scene, action))) > 200:
            raise ValueError("项目、场景和做法都要填写，每项最多 200 字")
        if until:
            try:
                until = date.fromisoformat(until).isoformat()
            except ValueError:
                raise ValueError("停用日请填写 YYYY-MM-DD") from None
            if until <= date.today().isoformat():
                raise ValueError("停用日须晚于今天")
        with self.db:
            self.expire()
            args = (project, scene, action, until)
            if self.db.execute("""SELECT 1 FROM rules WHERE project=? AND scene=?
                    AND action=? AND until_day=? AND state IN ('draft','active')""", args).fetchone():
                raise ValueError("已存在相同规则")
            return self.db.execute("""INSERT INTO rules(project,scene,action,until_day,state)
                VALUES(?,?,?,?,'draft')""", args).lastrowid

    def rows(self, project, state="active", keyword=""):
        with self.db:
            self.expire()
            return self.db.execute("""SELECT * FROM rules WHERE project=? AND state=?
              AND (instr(scene,?) OR instr(action,?)) ORDER BY id DESC""",
                                   (project.strip(), state, keyword, keyword)).fetchall()

    def change(self, project, key, op, previous=None):
        with self.db:
            self.expire()
            row = self.db.execute("SELECT * FROM rules WHERE project=? AND id=?",
                                  (project.strip(), key)).fetchone()
            if not row:
                raise ValueError("记录不存在，请刷新")
            state = row["state"]
            if op == "delete":
                self.db.execute("DELETE FROM rules WHERE id=?", (key,))
                return
            if op == "approve" and state == "draft":
                old = self.db.execute("""SELECT id FROM rules WHERE project=? AND scene=?
                    AND state='active'""", (row["project"], row["scene"])).fetchone()
                if (old[0] if old else None) != previous:
                    raise ValueError("生效规则已变动，请重新确认")
                if old:
                    self.db.execute("UPDATE rules SET state='retired' WHERE id=?", (previous,))
                self.db.execute("UPDATE rules SET state='active' WHERE id=?", (key,))
            elif op == "stop" and state in ("draft", "active"):
                self.db.execute("UPDATE rules SET state='retired' WHERE id=?", (key,))
            elif op == "good" and state == "active":
                self.db.execute("UPDATE rules SET good=good+1 WHERE id=?", (key,))
            elif op == "bad" and state == "active":
                self.db.execute("UPDATE rules SET bad=bad+1,state='retired' WHERE id=?", (key,))
            else:
                raise ValueError("规则状态已变动或已到期，请刷新")
