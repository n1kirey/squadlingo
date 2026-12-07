# Редактор своих фраз: папки и фразы для каталога (горячая клавиша фраз).
# Во время боя каталог только читается, а править фразы нужно здесь.

import tkinter as tk
from tkinter import messagebox, ttk

import theme
import titlebar

import phrases
from ui import t


class PhrasesEditor:
    def __init__(self, root, path, on_saved):
        """path: файл фраз игры. on_saved(items) вызывается после сохранения."""
        self.path = path
        self.on_saved = on_saved

        self.top = tk.Toplevel(root)
        self.top.title(t("phrases.title"))
        # Своя полоса заголовка; содержимое окна кладём в self.content.
        self.titlebar = titlebar.decorate(self.top)
        self.content = self.titlebar.body
        self.top.geometry(theme.size(self.top, 620, 560))

        self.tree = ttk.Treeview(self.content, show="tree")
        self.tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)

        buttons = tk.Frame(self.content)
        buttons.pack(side="right", fill="y", padx=8, pady=8)
        for text, command in [(t("phrases.new_phrase"), self.add_phrase),
                              (t("phrases.new_folder"), self.add_folder),
                              (t("common.edit"), self.edit),
                              (t("common.delete"), self.delete),
                              (t("common.up"), lambda: self.move(-1)),
                              (t("common.down"), lambda: self.move(1))]:
            tk.Button(buttons, text=text, width=14, command=command).pack(pady=2)
        tk.Label(buttons, text="").pack(pady=6)
        tk.Button(buttons, text=t("common.save"), width=14, command=self.save).pack(pady=2)
        tk.Label(buttons, text=t("phrases.hint"), wraplength=150,
                 fg=theme.MUTED, justify="left").pack(pady=10)

        self.tree.bind("<Double-1>", lambda event: self.edit())
        self.fill("", phrases.load(path))

    # ---------- дерево <-> список ----------

    def fill(self, parent, items):
        for item in items:
            if "folder" in item:
                node = self.tree.insert(parent, "end", text="📁 " + item["folder"],
                                        values=("folder",), open=True)
                self.fill(node, item.get("items", []))
            else:
                self.tree.insert(parent, "end", text=item["text"], values=("phrase",))

    def collect(self, parent=""):
        items = []
        for node in self.tree.get_children(parent):
            if self.is_folder(node):
                items.append({"folder": self.tree.item(node, "text")[2:],
                              "items": self.collect(node)})
            else:
                items.append({"text": self.tree.item(node, "text")})
        return items

    def is_folder(self, node):
        return self.tree.item(node, "values")[0] == "folder"

    # ---------- кнопки ----------

    def target_parent(self):
        """Куда добавлять: в выбранную папку или рядом с выбранной фразой."""
        selected = self.tree.selection()
        if not selected:
            return ""
        node = selected[0]
        return node if self.is_folder(node) else self.tree.parent(node)

    def add_phrase(self):
        text = titlebar.ask_string(t("phrases.new_phrase"), t("phrases.ask_text_new"), parent=self.top)
        if text and text.strip():
            self.tree.insert(self.target_parent(), "end", text=text.strip(), values=("phrase",))

    def add_folder(self):
        name = titlebar.ask_string(t("phrases.new_folder"), t("phrases.ask_folder"), parent=self.top)
        if name and name.strip():
            self.tree.insert(self.target_parent(), "end", text="📁 " + name.strip(),
                             values=("folder",), open=True)

    def edit(self):
        selected = self.tree.selection()
        if not selected:
            return
        node = selected[0]
        old = self.tree.item(node, "text")
        if self.is_folder(node):
            new = titlebar.ask_string(t("phrases.folder"), t("phrases.ask_name"), initialvalue=old[2:], parent=self.top)
            if new and new.strip():
                self.tree.item(node, text="📁 " + new.strip())
        else:
            new = titlebar.ask_string(t("phrases.phrase"), t("phrases.ask_text"), initialvalue=old, parent=self.top)
            if new and new.strip():
                self.tree.item(node, text=new.strip())

    def delete(self):
        selected = self.tree.selection()
        if selected and messagebox.askyesno(t("common.delete"), t("common.delete_selected"), parent=self.top):
            self.tree.delete(selected[0])

    def move(self, step):
        selected = self.tree.selection()
        if not selected:
            return
        node = selected[0]
        parent = self.tree.parent(node)
        index = self.tree.index(node) + step
        if 0 <= index < len(self.tree.get_children(parent)):
            self.tree.move(node, parent, index)

    def save(self):
        items = self.collect()
        phrases.save(self.path, items)
        self.on_saved(items)
        self.top.destroy()
