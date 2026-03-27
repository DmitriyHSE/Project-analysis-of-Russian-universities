import json
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import pandas as pd

class Direction:
    def __init__(self, code, name, level, vuz_urls):
        self.code = code
        self.name = name
        self.level = level
        self.vuz_urls = set(vuz_urls)

LEVEL_TRANSLATE = {
    'bakalavriat': 'бакалавриат',
    'magistratura': 'магистратура',
    'specialitet': 'специалитет'
}
REVERSE_LEVEL = {v: k for k, v in LEVEL_TRANSLATE.items()}

class App(tk.Tk):
    def __init__(self, data_file="vuzopedia_data.json"):
        super().__init__()
        self.title("Анализ направлений подготовки")
        self.geometry("1200x700")
        self.minsize(1000, 600)

        self.data_file = Path(data_file)
        if not self.data_file.exists():
            messagebox.showerror("Ошибка", f"Файл данных {data_file} не найден.\nСначала запустите collect_all_data.py")
            self.destroy()
            return

        self.directions = []      # список всех объектов Direction
        self.universities = {}    # url -> название
        self._load_data()

        # Словарь для хранения выбранных направлений: ключ = уникальный идентификатор (code|level|name)
        self.selected_keys = set()
        # Словарь для быстрого поиска Direction по ключу
        self.direction_by_key = {}

        for d in self.directions:
            key = f"{d.code}|{d.level}|{d.name}"
            self.direction_by_key[key] = d

        self._build_ui()
        self._populate_table()

        self._setup_styles()

    def _setup_styles(self):
        style = ttk.Style()
        style.configure("Treeview", rowheight=25)
        style.map("Treeview",
                  background=[('selected', '#0078d7'), ('!selected', 'white')],
                  foreground=[('selected', 'white'), ('!selected', 'black')])
        self.tree.tag_configure('checked', background='#c8e6f5')
        self.tree.tag_configure('unchecked', background='white')

    def _load_data(self):
        with open(self.data_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        self.universities = data['universities']
        for d in data['directions']:
            self.directions.append(Direction(
                code=d['code'],
                name=d['name'],
                level=d['level'],
                vuz_urls=d['vuz_urls']
            ))

    def _build_ui(self):
        main = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        main.pack(fill="both", expand=True)

        left_frame = ttk.Frame(main)
        main.add(left_frame, weight=3)

        right_frame = ttk.Frame(main, width=250)
        main.add(right_frame, weight=1)

        # ---------- Левая панель ----------
        filter_frame = ttk.LabelFrame(left_frame, text="Фильтры", padding=8)
        filter_frame.pack(fill="x", pady=(0, 8), padx=5)

        ttk.Label(filter_frame, text="Код:").grid(row=0, column=0, padx=4, sticky="w")
        self.code_filter = tk.StringVar()
        ttk.Entry(filter_frame, textvariable=self.code_filter, width=15).grid(row=0, column=1, padx=4)

        ttk.Label(filter_frame, text="Название:").grid(row=0, column=2, padx=4, sticky="w")
        self.name_filter = tk.StringVar()
        ttk.Entry(filter_frame, textvariable=self.name_filter, width=30).grid(row=0, column=3, padx=4)

        ttk.Label(filter_frame, text="Уровень:").grid(row=0, column=4, padx=4, sticky="w")
        self.level_filter = tk.StringVar()
        level_combo = ttk.Combobox(filter_frame, textvariable=self.level_filter,
                                   values=["", "бакалавриат", "магистратура", "специалитет"],
                                   width=15)
        level_combo.grid(row=0, column=5, padx=4)
        level_combo.set("")

        ttk.Button(filter_frame, text="Применить", command=self._apply_filter).grid(row=0, column=6, padx=8)

        tree_frame = ttk.Frame(left_frame)
        tree_frame.pack(fill="both", expand=True, padx=5, pady=5)

        columns = ("code", "name", "level")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=20, selectmode="none")
        self.tree.heading("code", text="Код")
        self.tree.heading("name", text="Название")
        self.tree.heading("level", text="Уровень")
        self.tree.column("code", width=100)
        self.tree.column("name", width=450)
        self.tree.column("level", width=120)

        self.check_vars = {}
        self.tree.bind('<Button-1>', self._toggle_check)

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        btn_frame = ttk.Frame(left_frame)
        btn_frame.pack(fill="x", pady=12, padx=5)

        ttk.Button(btn_frame, text="Сформировать Excel для выбранных направлений", command=self.generate_excel).pack(side="left", padx=4)
        ttk.Button(btn_frame, text="Выбрать всё", command=self.select_all).pack(side="left", padx=4)
        ttk.Button(btn_frame, text="Снять все", command=self.deselect_all).pack(side="left", padx=4)

        # ---------- Правая панель ----------
        ttk.Label(right_frame, text="Выбранные направления", font=('', 12, 'bold')).pack(pady=(10, 5))

        self.selected_listbox = tk.Listbox(right_frame, height=20, selectmode=tk.SINGLE)
        self.selected_listbox.pack(fill="both", expand=True, padx=5, pady=5)

        list_btn_frame = ttk.Frame(right_frame)
        list_btn_frame.pack(fill="x", pady=5)

        ttk.Button(list_btn_frame, text="Удалить выбранное", command=self.remove_selected_from_list).pack(side="left", padx=5)
        ttk.Button(list_btn_frame, text="Очистить всё", command=self.clear_selected).pack(side="left", padx=5)

        self.status = ttk.Label(right_frame, text="Готово")
        self.status.pack(side="bottom", fill="x", pady=(8,0))

    def _apply_filter(self):
        # Применяем фильтр, но не сбрасываем выбранные направления
        self._populate_table()

    def _populate_table(self):
        # Очищаем таблицу, но не сбрасываем self.selected_keys
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.check_vars.clear()

        code_filter = self.code_filter.get().strip().lower()
        name_filter = self.name_filter.get().strip().lower()
        level_filter_ru = self.level_filter.get().strip().lower()
        level_filter_eng = REVERSE_LEVEL.get(level_filter_ru, "")

        # Заполняем таблицу заново
        for d in self.directions:
            if code_filter and code_filter not in d.code.lower():
                continue
            if name_filter and name_filter not in d.name.lower():
                continue
            if level_filter_eng and d.level != level_filter_eng:
                continue

            key = f"{d.code}|{d.level}|{d.name}"
            values = (d.code, d.name, LEVEL_TRANSLATE.get(d.level, d.level))
            item_id = self.tree.insert("", "end", values=values)
            # Устанавливаем галочку, если направление выбрано
            is_checked = key in self.selected_keys
            var = tk.BooleanVar(value=is_checked)
            self.check_vars[item_id] = var
            if is_checked:
                self.tree.item(item_id, tags=('checked',))
            else:
                self.tree.item(item_id, tags=('unchecked',))

        # Обновляем боковой список
        self._refresh_selected_list()

    def _refresh_selected_list(self):
        # Обновляем содержимое бокового списка на основе self.selected_keys
        self.selected_listbox.delete(0, tk.END)
        # Сортируем ключи для удобства
        for key in sorted(self.selected_keys):
            parts = key.split('|')
            code, level, name = parts[0], parts[1], parts[2]
            level_ru = LEVEL_TRANSLATE.get(level, level)
            display = f"{code} - {name} ({level_ru})"
            self.selected_listbox.insert(tk.END, display)

    def _toggle_check(self, event):
        item = self.tree.identify_row(event.y)
        if not item:
            return
        var = self.check_vars.get(item)
        if not var:
            return
        # Переключаем состояние
        new_state = not var.get()
        var.set(new_state)
        # Получаем данные направления из строки
        values = self.tree.item(item, "values")
        if not values:
            return
        code, name_ru, level_ru = values
        level_eng = REVERSE_LEVEL.get(level_ru, level_ru)
        key = f"{code}|{level_eng}|{name_ru}"
        if new_state:
            self.selected_keys.add(key)
            self.tree.item(item, tags=('checked',))
        else:
            self.selected_keys.discard(key)
            self.tree.item(item, tags=('unchecked',))
        self._refresh_selected_list()

    def select_all(self):
        for item, var in self.check_vars.items():
            if not var.get():
                var.set(True)
                self.tree.item(item, tags=('checked',))
                values = self.tree.item(item, "values")
                if values:
                    code, name_ru, level_ru = values
                    level_eng = REVERSE_LEVEL.get(level_ru, level_ru)
                    key = f"{code}|{level_eng}|{name_ru}"
                    self.selected_keys.add(key)
        self._refresh_selected_list()

    def deselect_all(self):
        for item, var in self.check_vars.items():
            if var.get():
                var.set(False)
                self.tree.item(item, tags=('unchecked',))
        self.selected_keys.clear()
        self._refresh_selected_list()

    def remove_selected_from_list(self):
        selection = self.selected_listbox.curselection()
        if not selection:
            return
        idx = selection[0]
        display = self.selected_listbox.get(idx)
        # Находим ключ по отображаемому тексту (простой способ: разобрать строку)
        # Формат: "код - название (уровень)"
        match = re.match(r'^(\d{2}\.\d{2}\.\d{2}) - (.+) \((.+)\)$', display)
        if not match:
            return
        code, name, level_ru = match.groups()
        level_eng = REVERSE_LEVEL.get(level_ru, level_ru)
        key = f"{code}|{level_eng}|{name}"
        if key in self.selected_keys:
            self.selected_keys.remove(key)
            # Снимаем галочку в таблице, если строка видна
            for item, var in self.check_vars.items():
                values = self.tree.item(item, "values")
                if values:
                    c, n, l = values
                    if c == code and n == name and l == level_ru:
                        if var.get():
                            var.set(False)
                            self.tree.item(item, tags=('unchecked',))
                        break
        self._refresh_selected_list()

    def clear_selected(self):
        self.deselect_all()

    def generate_excel(self):
        if not self.selected_keys:
            messagebox.showwarning("Нет выбора", "Не выбрано ни одного направления.")
            return

        selected_dirs = [self.direction_by_key[key] for key in self.selected_keys if key in self.direction_by_key]

        all_vuz_urls = set()
        for d in selected_dirs:
            all_vuz_urls.update(d.vuz_urls)

        rows = []
        for url in sorted(all_vuz_urls):
            row = {'Наименование ВУЗа': self.universities.get(url, url), 'Ссылка': url}
            for d in selected_dirs:
                col_name = f"{LEVEL_TRANSLATE.get(d.level, d.level)}_{d.code} {d.name}"
                present = url in d.vuz_urls
                row[col_name] = 'Есть' if present else 'Нет'
            rows.append(row)

        if not rows:
            messagebox.showinfo("Нет данных", "Для выбранных направлений не найдено вузов.")
            return

        df = pd.DataFrame(rows)
        cols = ['Наименование ВУЗа', 'Ссылка'] + [f"{LEVEL_TRANSLATE.get(d.level, d.level)}_{d.code} {d.name}" for d in selected_dirs]
        df = df[cols]
        df = df.sort_values('Наименование ВУЗа').reset_index(drop=True)

        file_path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel files", "*.xlsx")])
        if file_path:
            df.to_excel(file_path, index=False)
            messagebox.showinfo("Готово", f"Файл сохранён:\n{file_path}")
            self.status.config(text=f"Сформирован файл: {Path(file_path).name}")

if __name__ == "__main__":
    import re  # нужно для разбора строки
    app = App()
    app.mainloop()