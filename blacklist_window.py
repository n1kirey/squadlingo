# Чёрный список: окно добавления записи (правый щелчок → «В чёрный список…»)
# и окно списка («Настройки → Чёрный список…» или щелчок по «Скрыто сообщений: N»).
# Правила работы списка — в filters.py.

import tkinter as tk
from tkinter import ttk

import filters
import theme
import titlebar
from ui import t


def ask_rule(parent, message=None):
    """Окно новой записи. message — сообщение, по которому щёлкнули (подставляем ник и текст).
    Возвращает {"kind", "value", "action"} или None."""
    top = tk.Toplevel(parent)
    top.title(t("blacklist.add_title"))
    top.resizable(False, False)
    if parent.winfo_viewable():
        top.transient(parent)
    content = titlebar.decorate(top, minimize=False, maximize=False).body
    result = {"rule": None}

    kind = tk.StringVar(value="nick")
    action = tk.StringVar(value="hide")
    nick = tk.Entry(content, width=40)
    phrase = tk.Entry(content, width=40)
    if message:
        nick.insert(0, message.get("nick", ""))
        text = message.get("text", "")
        phrase.insert(0, text if len(text) <= 60 else "")

    tk.Label(content, text=t("blacklist.what")).grid(
        row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(12, 4))
    tk.Radiobutton(content, text=t("blacklist.nick"), variable=kind, value="nick").grid(row=1, column=0, sticky="w", padx=12)
    nick.grid(row=1, column=1, sticky="w", padx=(0, 12), pady=2)
    tk.Radiobutton(content, text=t("blacklist.phrase"), variable=kind, value="phrase").grid(row=2, column=0, sticky="w", padx=12)
    phrase.grid(row=2, column=1, sticky="w", padx=(0, 12), pady=2)
    phrase.bind("<FocusIn>", lambda event: kind.set("phrase"))
    nick.bind("<FocusIn>", lambda event: kind.set("nick"))

    tk.Label(content, text=t("blacklist.what_to_do")).grid(row=3, column=0, columnspan=2, sticky="w", padx=12, pady=(10, 2))
    tk.Radiobutton(content, text=t("blacklist.hide_option"), variable=action,
                   value="hide").grid(row=4, column=0, columnspan=2, sticky="w", padx=12)
    tk.Radiobutton(content, text=t("blacklist.raw_option"), variable=action,
                   value="raw").grid(row=5, column=0, columnspan=2, sticky="w", padx=12)
    tk.Label(content, fg=theme.MUTED, justify="left", wraplength=460, text=t("blacklist.rules")).grid(row=6, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 0))
    error = tk.Label(content, fg=theme.ERROR, text="")
    error.grid(row=7, column=0, columnspan=2, sticky="w", padx=12)

    def ok(event=None):
        value = (nick if kind.get() == "nick" else phrase).get().strip()
        if not value:
            error.config(text=t("blacklist.empty"))
            return
        result["rule"] = {"kind": kind.get(), "value": value, "action": action.get()}
        top.destroy()

    buttons = tk.Frame(content)
    buttons.grid(row=8, column=0, columnspan=2, sticky="e", padx=12, pady=12)
    tk.Button(buttons, text=t("common.cancel"), command=top.destroy).pack(side="left", padx=6)
    tk.Button(buttons, text=t("common.add"), command=ok).pack(side="left")
    top.bind("<Return>", ok)
    top.bind("<Escape>", lambda event: top.destroy())

    top.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - top.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - top.winfo_reqheight()) // 3
    top.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    top.focus_force()
    top.grab_set()
    parent.wait_window(top)
    return result["rule"]


class BlacklistEditor:
    """Список записей и последние скрытые сообщения."""

    def __init__(self, root, rules, hidden, on_saved):
        """rules: список записей (копия), hidden: последние скрытые сообщения,
        on_saved(новые_записи) — после «Сохранить»."""
        self.rules = [dict(rule) for rule in rules]
        self.on_saved = on_saved

        self.top = tk.Toplevel(root)
        self.top.title(t("blacklist.title"))
        self.titlebar = titlebar.decorate(self.top)
        self.content = self.titlebar.body
        self.top.geometry(theme.size(self.top, 840, 560))

        tk.Label(self.content, text=t("blacklist.rules_label")).pack(anchor="w", padx=12, pady=(10, 2))
        frame = tk.Frame(self.content)
        frame.pack(fill="both", expand=True, padx=12)
        self.table = ttk.Treeview(frame, columns=("kind", "value", "action"), show="headings", height=8)
        for column, title, width in (("kind", t("blacklist.col_kind"), 80),
                                     ("value", t("blacklist.col_value"), 380),
                                     ("action", t("blacklist.col_action"), 140)):
            self.table.heading(column, text=title)
            self.table.column(column, width=width, stretch=column == "value")
        self.table.pack(side="left", fill="both", expand=True)
        buttons = tk.Frame(frame)
        buttons.pack(side="right", fill="y", padx=(8, 0))
        tk.Button(buttons, text=t("common.add"), width=16, command=self.add).pack(pady=2)
        tk.Button(buttons, text=t("common.delete"), width=16, command=self.delete).pack(pady=2)
        tk.Button(buttons, text=t("blacklist.toggle"), width=16, command=self.toggle).pack(pady=2)
        self.fill()

        tk.Label(self.content, text=t("blacklist.hidden_list", n=len(hidden))).pack(
            anchor="w", padx=12, pady=(10, 2))
        self.hidden = tk.Listbox(self.content, height=8, activestyle="none")
        self.hidden.pack(fill="both", expand=True, padx=12)
        for message in reversed(hidden):
            self.hidden.insert("end", f"{message.get('nick', '')}: {message.get('text', '')}")
        if not hidden:
            self.hidden.insert("end", t("blacklist.nothing_hidden"))

        bottom = tk.Frame(self.content)
        bottom.pack(fill="x", padx=12, pady=12)
        tk.Button(bottom, text=t("common.save"), command=self.save).pack(side="right")
        tk.Button(bottom, text=t("common.cancel"), command=self.top.destroy).pack(side="right", padx=6)

    def fill(self):
        self.table.delete(*self.table.get_children())
        for index, rule in enumerate(self.rules):
            self.table.insert("", "end", iid=str(index), values=(
                filters.kind_name(rule.get("kind")), rule.get("value", ""),
                filters.action_name(rule.get("action"))))

    def selected(self):
        selection = self.table.selection()
        return int(selection[0]) if selection else None

    def add(self):
        rule = ask_rule(self.top)
        if rule:
            # Та же запись второй раз не добавляется (новое действие заменяет старое).
            holder = {"blacklist": self.rules}
            filters.add_rule(holder, rule)
            self.rules = holder["blacklist"]
            self.fill()

    def delete(self):
        index = self.selected()
        if index is not None:
            del self.rules[index]
            self.fill()

    def toggle(self):
        index = self.selected()
        if index is not None:
            rule = self.rules[index]
            rule["action"] = "raw" if rule.get("action") == "hide" else "hide"
            self.fill()
            self.table.selection_set(str(index))

    def save(self):
        self.on_saved(self.rules)
        self.top.destroy()
