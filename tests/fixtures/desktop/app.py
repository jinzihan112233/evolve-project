"""麦序 — an offline scale desk for small batches."""
import csv
import json
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import filedialog, ttk

import recipe

PAPER, INK, MUTED = '#f8f6ef', '#233a30', '#627167'
PINE, LIGHT, RUST = '#216046', '#e7eee3', '#a53b20'
FONT = 'Microsoft YaHei UI'
HISTORY = Path('.maixu.json')


def label(parent, text, size=10, color=INK, bold=False):
    return tk.Label(parent, text=text, fg=color, bg=PAPER, padx=0, pady=0,
                    font=(FONT, size, 'bold' if bold else 'normal'))


def button(parent, text, action, primary=False):
    return tk.Button(parent, text=text, command=action, cursor='hand2', relief='flat', bd=0,
                     bg=PINE if primary else LIGHT, fg='white' if primary else PINE,
                     activebackground=INK, activeforeground='white', padx=15, pady=7,
                     font=(FONT, 10, 'bold'))


def entry(parent, variable, width):
    return tk.Entry(parent, textvariable=variable, width=width, font=(FONT, 10),
                    fg=INK, relief='flat', highlightthickness=1,
                    highlightbackground='#d7dcd1', highlightcolor=PINE)


class Desk:
    def __init__(self, root):
        root.title('麦序  ·  配料换算')
        root.configure(bg=PAPER, padx=28, pady=22)
        root.minsize(740, 510)
        self.source = tk.StringVar()
        self.batches = tk.StringVar(value='1')
        self.target = tk.StringVar()
        self.rows = []

        top = tk.Frame(root, bg=PAPER)
        top.pack(fill='x', pady=(0, 20))
        mark = tk.Canvas(top, width=44, height=44, bg=PAPER, highlightthickness=0)
        mark.pack(side='left', padx=(0, 12))
        mark.create_oval(0, 0, 43, 43, fill=PINE, outline='')
        mark.create_line(22, 35, 22, 13, fill=PAPER, width=2)
        for y in (17, 24, 31):
            for dx in (-9, 9):
                mark.create_line(22, y, 22+dx/2, y-1, 22+dx, y-7,
                                 width=3, fill=PAPER, smooth=True)
        label(top, '麦序', 20, bold=True).pack(side='left')
        label(top, '配料换算', 11, MUTED).pack(side='left', padx=14, pady=(6, 0))
        label(top, '本地工作台   /   CSV', 9, MUTED).pack(side='right')
        self.file_row(root, '配方路径', self.source, '导入', self.load)

        tools = tk.Frame(root, bg=PAPER)
        tools.pack(fill='x', pady=(23, 10))
        self.preview = label(tools, '明细预览', 12, bold=True)
        self.preview.pack(side='left')
        button(tools, '换算', self.calculate).pack(side='right')
        entry(tools, self.batches, 6).pack(side='right', ipady=6, padx=8)
        label(tools, '份数').pack(side='right')

        style = ttk.Style(root)
        style.theme_use('clam')
        style.configure('Treeview', font=(FONT, 10), rowheight=32, foreground=INK,
                        borderwidth=0, background='white', fieldbackground='white')
        style.configure('Treeview.Heading', font=(FONT, 10, 'bold'), background=LIGHT,
                        foreground=PINE, relief='flat', padding=7)
        style.map('Treeview', background=[('selected', PINE)], foreground=[('selected', 'white')])
        box = tk.Frame(root, bg='white')
        box.pack(fill='both', expand=True)
        self.table = ttk.Treeview(box, columns=['序号', *recipe.HEADER], show='headings', height=8)
        for key, width in zip(self.table['columns'], (78, 360, 128, 150)):
            anchor = 'w' if key == '原料' else 'center'
            self.table.heading(key, text=key, anchor=anchor)
            self.table.column(key, width=width, anchor=anchor)
        self.table.tag_configure('stripe', background='#f7f9f5')
        scroll = ttk.Scrollbar(box, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.file_row(root, '保存到', self.target, '导出明细', self.export, save=True)
        self.status = label(root, '先导入一份 CSV 配方。可直接粘贴路径，或点「浏览」。', 10, MUTED)
        self.status.pack(anchor='w', pady=(13, 0))
        if HISTORY.is_file():
            try:
                state = json.loads(HISTORY.read_text(encoding='utf-8'))
                self.source.set(state['source'])
                self.load(str(state['batches']))
            except (ValueError, OSError, TypeError, KeyError):
                self.error('无法恢复工作台，请重新导入。')

    def file_row(self, root, title, variable, action_name, action, save=False):
        def browse():
            dialog = filedialog.asksaveasfilename if save else filedialog.askopenfilename
            name = dialog(parent=root, defaultextension='.csv', filetypes=[('CSV', '*.csv')])
            if name:
                variable.set(name)

        row = tk.Frame(root, bg=PAPER)
        row.pack(fill='x', pady=(20 if save else 0, 0))
        label(row, title, bold=True).pack(side='left', padx=(0, 12))
        box = entry(row, variable, 28)
        box.pack(side='left', fill='x', expand=True, ipady=7)
        variable.trace_add('write', lambda *_: box.after_idle(box.xview_moveto, 1))
        button(row, '浏览', browse).pack(side='left', padx=8)
        button(row, action_name, action, primary=True).pack(side='left')

    def error(self, message):
        self.status.config(text=f'操作失败：{message}', fg=RUST)

    def load(self, batches='1'):
        try:
            path = Path(self.source.get()).resolve()
            rows = recipe.load(path)
            scaled = recipe.scale(rows, batches)
        except (ValueError, OSError, TypeError, csv.Error) as exc:
            self.error(str(exc) if type(exc) is ValueError else '无法读取配方，请检查路径与格式。')
            return
        self.file, self.rows = path, rows
        self.source.set(str(path))
        self.batches.set(batches)
        self.target.set('')
        self.display(scaled)

    def calculate(self):
        if not self.rows:
            return self.error('请先导入配方。')
        try:
            self.display(recipe.scale(self.rows, self.batches.get()))
        except ValueError as exc:
            self.error(exc)

    def display(self, scaled):
        self.current = scaled
        self.table.delete(*self.table.get_children())
        for i, (item, unit, amount) in enumerate(scaled, 1):
            self.table.insert('', 'end', values=(f'{i:02}', item, unit, recipe.number(amount)),
                              tags=('stripe',) if i % 2 == 0 else ())
        self.preview.config(text=f'明细预览   /   {self.batches.get()} 份 · {len(scaled)} 行')
        self.status.config(text=f'当前配方：{self.file.name}     明细按制作顺序排列。', fg=PINE)
        state = {'source': str(self.file), 'batches': self.batches.get()}
        try:
            with tempfile.NamedTemporaryFile('w', dir='.', encoding='utf-8', delete=False) as f:
                json.dump(state, f, ensure_ascii=False)
            Path(f.name).replace(HISTORY)
        except OSError:
            self.status.config(text='预览已更新，但未能保存本次工作记录。', fg=RUST)

    def export(self):
        if not self.rows:
            return self.error('请先导入配方。')
        try:
            recipe.save(self.target.get(), self.current)
        except FileExistsError:
            return self.error('文件已存在，请换一个新文件名。')
        except (OSError, ValueError):
            return self.error('无法写入，请检查 CSV 路径。')
        self.status.config(text=f'明细已导出：{Path(self.target.get()).name}', fg=PINE)


if __name__ == '__main__':
    window = tk.Tk()
    desk = Desk(window)
    window.mainloop()
