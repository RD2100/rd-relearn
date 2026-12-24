"""Offline personal notebook. No background collectors or assistant connections."""
from pathlib import Path
import os
import sqlite3
import tkinter as tk
from tkinter import messagebox, ttk

from memory import Memory

STATES = {"生效中": "active", "待确认": "draft", "已停用": "retired", "已到期": "expired"}
SAMPLE = "当给客户演示时，只用样例订单"


class App:
    def __init__(self, root, book, shared=False):
        self.book = book
        root.title("rd-relearn   /   " + ("Agent 审核" if shared else "个人规则本"))
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", font=("Microsoft YaHei UI", 10), background="#F4F6F3", foreground="#172F2F")
        style.configure("Treeview", rowheight=32, fieldbackground="white", background="white")
        style.configure("Treeview.Heading", background="#E0E9E5", padding=5)
        style.map("Treeview", background=[("selected", "#176852")], foreground=[("selected", "white")])
        style.configure("TButton", padding=(7, 5))
        style.configure("Primary.TButton", background="#125F4C", foreground="white")
        style.map("Primary.TButton", background=[("active", "#104636")])
        root.minsize(800, 500)
        frame = ttk.Frame(root, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Agent   /   先审后用" if shared else "哪些经验，下次还要用？", font=("Microsoft YaHei UI", 17, "bold")).pack(anchor="w")
        ttk.Label(frame, text="批准后，连接此副本的助手可以查询，云端助手可能上传内容。只用公开短句。" if shared else "个人规则本  ·  仅本地明文保存。Agent 接口无法查询这里的记录。").pack(anchor="w", pady=6)

        def bar():
            box = ttk.Frame(frame)
            box.pack(fill="x", pady=5)
            return box

        def entry(box, title, width, initial=""):
            ttk.Label(box, text=title).pack(side="left")
            var = tk.StringVar(value=initial)
            ttk.Entry(box, textvariable=var, width=width).pack(side="left", padx=(4, 10))
            return var

        top = bar()
        if shared:
            self.project = tk.StringVar(value="Agent")
            ttk.Label(top, text="共享规则").pack(side="left")
        else:
            self.project = entry(top, "项目", 16, "示例小店")
        self.state = tk.StringVar(value="待确认" if shared else "生效中")
        ttk.Combobox(top, values=list(STATES), textvariable=self.state,
                     state="readonly", width=9).pack(side="left", padx=6)
        self.query = entry(top, "查找", 18)
        ttk.Button(top, text="刷新", command=self.refresh).pack(side="left")
        line = bar()
        self.rule = entry(line, "经验", 39, SAMPLE)
        self.until = entry(line, "停用日", 12)
        ttk.Button(line, text="提取草稿", style="Primary.TButton", command=self.add).pack(side="left")
        ttk.Label(frame, text="格式为「当场景时，做法」。同项目同场景只保留一条生效规则。停用日可留空，或填 YYYY-MM-DD。").pack(anchor="w")
        body = bar()
        self.tree = ttk.Treeview(body, show="headings", selectmode="browse",
                                 columns=("scene", "action", "until", "feedback"), height=9)
        for col, label, width in zip(self.tree["columns"], ("场景", "做法", "停用日", "有效 / 无效"), (145, 315, 110, 95)):
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width)
        scroll = ttk.Scrollbar(body, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(fill="x", expand=True)
        self.detail = tk.StringVar()
        ttk.Label(frame, textvariable=self.detail, wraplength=720).pack(anchor="w")
        self.tree.bind("<<TreeviewSelect>>", self.show)
        bottom = bar()
        self.buttons = {}
        for op, title in (("approve", "确认生效"), ("good", "这次有用"), ("bad", "无效并停用"),
                          ("stop", "停用"), ("delete", "删除记录")):
            btn = ttk.Button(bottom, text=title, style="Primary.TButton" if op == "approve" else "TButton", command=lambda k=op: self.apply(k))
            btn.pack(side="left", padx=3)
            self.buttons[op] = btn
        for var in (self.project, self.state, self.query):
            var.trace_add("write", self.refresh)
        self.hint = tk.StringVar()
        ttk.Label(frame, textvariable=self.hint, foreground="#415951").pack(anchor="w", pady=5)
        self.refresh()

    def refresh(self, *_):
        self.tree.delete(*self.tree.get_children())
        self.detail.set("")
        state = STATES[self.state.get()]
        for op, btn in self.buttons.items():
            enabled = op == "delete" or (state == "draft" and op in ("approve", "stop")) or (
                state == "active" and op in ("good", "bad", "stop"))
            btn.configure(state="normal" if enabled else "disabled")
        self.visible = {}
        for r in self.book.rows(self.project.get(), state, self.query.get().strip()):
            key = str(r["id"])
            self.visible[key] = r
            self.tree.insert("", "end", iid=key, values=(r["scene"], r["action"],
                             r["until_day"] or "未设置", f"{r['good']} / {r['bad']}"))

        self.hint.set(f"{self.state.get()}  ·  {len(self.visible)} 条    " +
                      ("选中一条查看全文并操作。" if self.visible else "没有匹配记录。可提取示例，或在助手提交后点刷新。"))

    def show(self, *_):
        picked = self.tree.selection()
        if picked and picked[0] in self.visible:
            r = self.visible[picked[0]]
            self.detail.set(f"当{r['scene']}时，{r['action']}")

    def add(self):
        try:
            key = self.book.draft(self.project.get(), self.rule.get(), self.until.get())
        except ValueError as exc:
            messagebox.showwarning("未保存", str(exc))
            return
        self.query.set("")
        self.state.set("待确认")
        self.tree.selection_set(str(key))
        self.rule.set("")
        self.until.set("")

    def apply(self, op):
        chosen = self.tree.selection()
        if not chosen:
            messagebox.showinfo("提示", "请先选中一条记录")
            return
        row = self.visible[chosen[0]]
        project = row["project"]
        previous = None
        prompt = f"{project}  /  {row['scene']}\n{row['action']}\n停用日：{row['until_day'] or '未设置'}"
        if op == "approve":
            for old in self.book.rows(project):
                if old["scene"] == row["scene"]:
                    previous = old["id"]
                    prompt += "\n\n将同时停用旧规则：\n" + old["action"]
            if not messagebox.askyesno("确认生效？", prompt):
                return
        if op == "delete" and not messagebox.askyesno("永久删除这条记录？", prompt):
            return
        try:
            self.book.change(project, row["id"], op, previous)
        except ValueError as exc:
            messagebox.showwarning("未变更", str(exc))
            self.refresh()
            return
        if op == "approve":
            self.state.set("生效中")
        self.refresh()


def launch(path=None, shared=False):
    root = tk.Tk()
    try:
        base = Path(os.environ["LOCALAPPDATA"]) if os.name == "nt" else Path.home() / ".local/share"
        folder = base / "rd-relearn"
        if path is None:
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            path = folder / "rules.sqlite3"
        memory = Memory(path)
        def failure(*_):
            messagebox.showerror("操作异常", "请重新打开应用核对结果。请勿删除数据库。")
            root.destroy()
        root.report_callback_exception = failure
        App(root, memory, shared)
        root.mainloop()
        memory.db.close()
    except (OSError, KeyError, sqlite3.Error):
        messagebox.showerror("无法打开", "本地存储不可用。请检查权限、磁盘空间或其他窗口。")
        raise SystemExit(1)


if __name__ == "__main__":
    launch()
