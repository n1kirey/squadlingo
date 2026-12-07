# Редактор словарей сленга: сокращение -> значение по-русски.
#
# Вкладки: «Общий» (действует во всех играх) и по вкладке на каждую игру.
# Если сокращение есть и в общем, и в словаре игры, берётся значение игры.
# Импорт и экспорт работают с открытой вкладкой: что выбрали, туда и добавляется.

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import slang
import theme
import titlebar
from ui import t


class SlangTab:
    """Одна вкладка: таблица одного словаря."""

    def __init__(self, notebook, title, path):
        self.title = title
        self.path = path
        self.frame = tk.Frame(notebook)
        notebook.add(self.frame, text=title)
        self.table = ttk.Treeview(self.frame, columns=("meaning",), show="tree headings")
        self.table.heading("#0", text=t("slang.col_abbreviation"))
        self.table.heading("meaning", text=t("slang.col_meaning"))
        self.table.column("#0", width=140, stretch=False)
        self.table.pack(fill="both", expand=True)
        for abbreviation, meaning in sorted(slang.load(path).items()):
            self.table.insert("", "end", text=abbreviation, values=(meaning,))

    def items(self):
        result = {}
        for node in self.table.get_children(""):
            result[self.table.item(node, "text")] = str(self.table.item(node, "values")[0])
        return result


class SlangEditor:
    def __init__(self, root, dictionaries, on_saved, select=None):
        """dictionaries: [(название вкладки, путь к файлу), ...], первая — «Общий».
        on_saved() вызывается после сохранения. select: какую вкладку открыть."""
        self.on_saved = on_saved

        self.top = tk.Toplevel(root)
        self.top.title(t("slang.title"))
        self.titlebar = titlebar.decorate(self.top)
        self.content = self.titlebar.body
        self.top.geometry(theme.size(self.top, 760, 580))

        left = tk.Frame(self.content)
        left.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        # Подсказка под таблицей (справа она не помещалась под кнопками).
        tk.Label(left, fg=theme.MUTED, justify="left", anchor="w", wraplength=540,
                 text=t("slang.hint")).pack(side="bottom", fill="x", pady=(6, 0))
        self.notebook = ttk.Notebook(left)
        self.notebook.pack(fill="both", expand=True)
        self.tabs = [SlangTab(self.notebook, title, path) for title, path in dictionaries]
        for index, tab in enumerate(self.tabs):
            tab.table.bind("<Double-1>", lambda event: self.edit())
            if select and tab.title == select:
                self.notebook.select(index)

        buttons = tk.Frame(self.content)
        buttons.pack(side="right", fill="y", padx=8, pady=8)
        tk.Button(buttons, text=t("common.add"), width=14, command=self.add).pack(pady=2)
        tk.Button(buttons, text=t("common.edit"), width=14, command=self.edit).pack(pady=2)
        tk.Button(buttons, text=t("common.delete"), width=14, command=self.delete).pack(pady=2)
        tk.Button(buttons, text=t("common.import"), width=14, command=self.import_file).pack(pady=2)
        tk.Button(buttons, text=t("common.export"), width=14, command=self.export_file).pack(pady=2)
        tk.Label(buttons, text="").pack(pady=4)
        tk.Button(buttons, text=t("common.save"), width=14, command=self.save).pack(pady=2)

    def tab(self):
        return self.tabs[self.notebook.index(self.notebook.select())]

    def ask(self, abbreviation="", meaning=""):
        abbreviation = titlebar.ask_string(t("slang.col_abbreviation"), t("slang.ask_abbreviation"),
                                           initialvalue=abbreviation, parent=self.top)
        if not abbreviation or not abbreviation.strip():
            return None
        meaning = titlebar.ask_string(t("slang.col_meaning"), t("slang.ask_meaning", abbreviation=abbreviation.strip()),
                                      initialvalue=meaning, parent=self.top)
        if not meaning or not meaning.strip():
            return None
        return abbreviation.strip(), meaning.strip()

    def find(self, table, abbreviation, skip=None):
        """Строка таблицы с тем же сокращением («GG» = «gg») или None."""
        key = slang.normalize(abbreviation)
        for node in table.get_children(""):
            if node != skip and slang.normalize(table.item(node, "text")) == key:
                return node
        return None

    def add(self):
        answer = self.ask()
        if not answer:
            return
        table = self.tab().table
        same = self.find(table, answer[0])
        if same:
            # Такое сокращение уже есть: меняем его значение, а не добавляем второе.
            table.item(same, text=answer[0], values=(answer[1],))
        else:
            same = table.insert("", "end", text=answer[0], values=(answer[1],))
        table.selection_set(same)
        table.see(same)

    def edit(self):
        table = self.tab().table
        selected = table.selection()
        if not selected:
            return
        node = selected[0]
        answer = self.ask(table.item(node, "text"), table.item(node, "values")[0])
        if answer:
            other = self.find(table, answer[0], skip=node)
            if other:
                table.delete(other)        # переименовали в уже имеющееся: без дубля
            table.item(node, text=answer[0], values=(answer[1],))

    def delete(self):
        table = self.tab().table
        selected = table.selection()
        if selected and messagebox.askyesno(t("common.delete"), t("common.delete_selected"), parent=self.top):
            table.delete(selected[0])

    def import_file(self):
        """Добавляет из JSON {"сокращение": "значение"} в открытую вкладку только новые
        записи. Ваши записи (и их значения) не меняются."""
        tab = self.tab()
        path = filedialog.askopenfilename(parent=self.top, title=t("slang.import_title", name=tab.title),
                                          filetypes=[("JSON", "*.json"), (t("common.all_files"), "*.*")])
        if not path:
            return
        try:
            data = slang.load(path)
            if not isinstance(data, dict):
                raise ValueError(t("slang.expected_dict"))
        except (OSError, ValueError) as error:
            messagebox.showerror(t("common.import_plain"), t("common.read_failed", error=error), parent=self.top)
            return
        current = tab.items()
        merged, added = slang.merge(current, data)
        for abbreviation, meaning in merged.items():
            if abbreviation not in current:
                tab.table.insert("", "end", text=abbreviation, values=(meaning,))
        messagebox.showinfo(t("common.import_plain"), t("slang.imported", name=tab.title, n=added,
                                                        total=len(data)), parent=self.top)

    def export_file(self):
        tab = self.tab()
        path = filedialog.asksaveasfilename(parent=self.top, title=t("slang.export_title", name=tab.title),
                                            defaultextension=".json",
                                            initialfile=t("slang.export_file", name=tab.title) + ".json",
                                            filetypes=[("JSON", "*.json")])
        if path:
            slang.save(path, tab.items())

    def save(self):
        for tab in self.tabs:
            slang.save(tab.path, tab.items())
        self.on_saved()
        self.top.destroy()
