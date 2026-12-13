"""Evaluate a 麦序 copy from outside it. Never switch the user's Windows desktop."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import threading
import time
import uuid


def isolated_desktop():
    # A private, non-input Win32 desktop for this process. Fail closed before loading Tk.
    import ctypes as ct
    from ctypes import wintypes as wt
    user = ct.WinDLL('user32', use_last_error=True)
    user.CreateDesktopW.restype = wt.HANDLE
    user.CreateDesktopW.argtypes = (wt.LPCWSTR, ct.c_void_p, ct.c_void_p, wt.DWORD, wt.DWORD, ct.c_void_p)
    user.SetThreadDesktop.argtypes = (wt.HANDLE,)
    handle = user.CreateDesktopW('bake-' + uuid.uuid4().hex, None, None, 0, 0x01FF, None)
    if not handle or not user.SetThreadDesktop(handle):
        raise ct.WinError(ct.get_last_error())
    # Windows releases the desktop handle at worker exit. No SwitchDesktop or global input.


def worker(entry, phase):
    isolated_desktop()
    import inspect
    import tkinter as tk
    from PIL import ImageGrab
    if 'window' not in inspect.signature(ImageGrab.grab).parameters:
        raise RuntimeError('PIL.ImageGrab requires window support')
    steps = json.load(sys.stdin)
    sys.path.insert(0, str(entry.parent))
    sys.argv = [str(entry)]
    result = {'pid': os.getpid(), 'tk': tk.Tcl().call('info', 'patchlevel'), 'actions': [], 'views': {}}

    def widgets(parent):
        for child in parent.winfo_children():
            if child.winfo_viewable() and child.winfo_width() > 1 and child.winfo_height() > 1:
                yield child
                yield from widgets(child)

    def drive(root):
        def visible(*classes):
            return [w for w in widgets(root) if w.winfo_class() in classes]

        def fields():
            return sorted(visible('Entry', 'TEntry', 'Spinbox', 'TSpinbox'),
                          key=lambda w: (w.winfo_rooty(), w.winfo_rootx()))

        def capture(name):
            # Only capture this app window. Never fall back to grabbing the screen.
            hwnd = int(root.wm_frame(), 0)
            if not hwnd or not root.winfo_viewable():
                raise RuntimeError('window not mapped')
            image = ImageGrab.grab(window=hwnd)
            if all(lo == hi for lo, hi in image.getextrema()):
                raise RuntimeError('blank window capture')
            image.save(name + '.png')
            table, = visible('Treeview')
            rows = [list(map(str, table.item(i, 'values'))) for i in table.get_children()]
            result['views'][name] = dict(rows=rows, fields=[w.get() for w in fields()],
                                        labels=[str(w.cget('text')) for w in visible('Label', 'TLabel')])

        try:
            for op, *args in steps:
                result['actions'].append([op, *args])
                if op == 'fill':
                    index, value = args
                    box = fields()[index]
                    box.delete(0, 'end')
                    box.insert(0, value)
                    if box.get() != value:
                        raise ValueError(f'field {index} rejected {value!r}')
                elif op == 'click':
                    buttons = visible('Button', 'TButton', 'Checkbutton', 'TCheckbutton',
                                      'Radiobutton', 'TRadiobutton')
                    names = [str(b.cget('text')) for b in buttons]
                    matches = [b for b, name in zip(buttons, names) if re.search(args[0], name)]
                    if len(matches) != 1:
                        raise ValueError(f'expected one visible action /{args[0]}/, found {names}')
                    button = matches[0]
                    for event in ('<Enter>', '<ButtonPress-1>', '<ButtonRelease-1>', '<Leave>'):
                        button.event_generate(event, x=button.winfo_width()//2, y=button.winfo_height()//2)
                else:
                    capture(args[0])
                root.update()
        except Exception as exc:
            result['error'] = f'{type(exc).__name__}: {exc}'
            try:
                capture('failure')
            except Exception as evidence_error:
                result['capture_error'] = str(evidence_error)
        finally:
            Path(phase + '.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
            close = root.protocol('WM_DELETE_WINDOW')
            if close:
                root.tk.eval(close)
            else:
                root.destroy()

    def attach():
        # Register one callback on the real Tk event loop. No imports of app modules,
        # replaced handlers, model reads or application-specific test hooks.
        while tk._default_root is None:
            time.sleep(.02)
        root = tk._default_root
        root.after(200, drive, root)

    threading.Thread(target=attach, daemon=True).start()
    runpy.run_path(str(entry), run_name='__main__')


# Frozen inputs and independently worked quantities (no reference implementation).
HEADER = ['原料', '单位', '用量']
INPUT = '''原料,单位,用量
海盐,g,0.125
"柠檬,黄",个,1
燕麦,g,120.1
海盐,包,2
燕麦,g,0.2
海盐,g,0.375
燕麦片,g,5
'''
SAMPLE = [('高筋面粉','g','100'), ('牛奶','ml','80'), ('鲜酵母','g','2.5'), ('高筋面粉','g','180'),
          ('奶油','g','26'), ('海盐','g','3'), ('牛奶','ml','45')]
DETAIL = [('海盐','g','0.375'), ('柠檬,黄','个','3'), ('燕麦','g','360.3'), ('海盐','包','6'),
          ('燕麦','g','0.6'), ('海盐','g','1.125'), ('燕麦片','g','15')]
ORDER = [('海盐','g','1.5'), ('柠檬,黄','个','3'), ('燕麦','g','360.9'), ('海盐','包','6'), ('燕麦片','g','15')]
SAMPLE_ORDER = [('高筋面粉','g','280'), ('牛奶','ml','125'), ('鲜酵母','g','2.5'), ('奶油','g','26'), ('海盐','g','3')]


def check_rows(actual, expected, label):
    try:
        def parse(rows):
            return [(item, unit, Decimal(value)) for item, unit, value in rows]
        if parse(actual) == parse(expected):
            return
    except (InvalidOperation, ValueError):
        pass
    raise AssertionError(f'{label}: expected {expected!r}, got {actual!r}')


def check_file(path, expected):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        header, *rows = csv.reader(stream, strict=True)
    if header != HEADER:
        raise AssertionError(f'{path.name}: expected {HEADER}, got {header}')
    check_rows(rows, expected, path.name)


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns


def evaluate(opts):
    app, out = opts.project.resolve(), opts.out.resolve()
    if not (app / 'app.py').is_file() or not (app / '周末餐包.csv').is_file():
        raise ValueError('project must contain app.py and 周末餐包.csv')
    if out.is_relative_to(app):
        raise ValueError('choose a fresh --out outside the project')
    if sys.platform != 'win32':
        raise RuntimeError('requires an isolated Windows desktop; no visible fallback')
    for pattern in opts.purchase + opts.restore:
        re.compile(pattern)
    out.mkdir(parents=True)
    inputs = out / '烘焙 样本'
    inputs.mkdir()
    sample, source, invalid = inputs / '周末 餐包.csv', inputs / '小麦 试做.csv', inputs / '损坏 配方.csv'
    shutil.copyfile(app / '周末餐包.csv', sample)
    source.write_text(INPUT, encoding='utf-8-sig')
    invalid.write_text('原料,单位,用量\n糖,g,2\n可可,g,两勺\n', encoding='utf-8')
    before = {p: fingerprint(p) for p in (sample, source, invalid, app / '周末餐包.csv')}
    cases = []

    def run(name, folder, steps, previews, files=(), errors=()):
        work = out / folder
        work.mkdir(exist_ok=True)
        record = dict(name=name, folder=folder, status='FAIL')
        cases.append(record)
        trace = work / f'{name}.json'
        try:
            proc = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(Path(__file__).resolve()),
                                   '--drive', str(app / 'app.py'), name], cwd=work, input=json.dumps(steps),
                                  text=True, encoding='utf-8', capture_output=True, timeout=18)
            if proc.stderr or proc.returncode:
                record['stderr'] = proc.stderr
                if not trace.exists() and any(s in proc.stderr for s in
                        ('isolated_desktop', 'PIL', "No module named 'tkinter'", "No module named '_tkinter'")):
                    record['status'] = 'BLOCKED'
                raise AssertionError(f'worker exit {proc.returncode}; {proc.stderr[-350:]}')
            if not trace.is_file():
                raise AssertionError('application exited without a mapped Tk window')
            ui = json.loads(trace.read_text(encoding='utf-8'))
            record['tk'] = ui['tk']
            record['pid'] = ui['pid']
            if 'error' in ui:
                raise AssertionError(ui['error'])
            for view, expected in previews.items():
                rows = ui['views'][view]['rows']
                check_rows([row[-3:] for row in rows], expected, view)
            if name == 'restart':
                recipe, count = ui['views']['reopened']['fields'][:2]
                if Path(recipe) != source or count != '3':
                    raise AssertionError(f'restored {recipe!r}, {count!r}; expected {source}, 3')
            for view in errors:
                if not re.search('失败|错误|无效|不能|已存在|不可|不允许', ' '.join(ui['views'][view]['labels'])):
                    raise AssertionError(f'{view}: no visible error')
            for path, expected in files:
                check_file(path, expected)
                record.setdefault('exports', {})[path.name] = fingerprint(path)[0]
            record['status'] = 'PASS'
        except (AssertionError, OSError, ValueError, csv.Error, subprocess.TimeoutExpired) as exc:
            record['reason'] = str(exc)
        for path, signature in before.items():
            current = fingerprint(path) if path.is_file() else None
            record.setdefault('inputs_after', {})[path.name] = current[0] if current else None
            if current != signature:
                record.update(status='FAIL', reason=f'source changed: {path.name}')
        print(record['status'], name, record.get('reason', ''))

    def load(path):
        return [('fill', 0, str(path)), ('click', '^导入$')]

    def export(path, purchase=False):
        clicks = opts.purchase if purchase else ['^导出明细$']
        return [('fill', 2, str(path)), *[('click', pattern) for pattern in clicks]]

    restore = [('click', pattern) for pattern in opts.restore]
    scaled = load(source) + [('fill', 1, '3'), ('click', '^换算$')]
    detail, restart = out / '称量 明细.csv', out / '重开 明细.csv'
    order, again, spare = out / '仓库 领料.csv', out / '原有 明细.csv', out / '恢复 明细.csv'
    bad_file, bad_count = out / '坏配方后 明细.csv', out / '错误份数后 明细.csv'
    run('sample', 'first', [('see', 'empty')] + load(sample) + [('see', 'imported')],
        {'empty': [], 'imported': SAMPLE})
    if cases[0]['status'] != 'BLOCKED':
        run('scale', 'session', scaled + [('see', 'scaled')] + export(detail) + [('see', 'written')],
            {'scaled': DETAIL}, [(detail, DETAIL)])
        run('restart', 'session', [('see', 'reopened')] + export(restart) + [('see', 'copied')],
            {'reopened': DETAIL}, [(restart, DETAIL)])
        run('recovery', 'invalid', scaled + load(invalid) + [('see', 'bad-file')] + export(bad_file)
            + [('fill', 1, '0'), ('click', '^换算$'), ('see', 'bad-factor')] + export(bad_count)
            + scaled + export(source) + [('see', 'collision')] + export(spare) + [('see', 'recovered')],
            {k: DETAIL for k in ('bad-file', 'bad-factor', 'collision', 'recovered')},
            [(p, DETAIL) for p in (bad_file, bad_count, spare)], ['bad-file', 'bad-factor', 'collision'])
        run('purchase', 'order', scaled + export(order, True) + [('see', 'ordered')] + restore
            + export(again) + [('see', 'detail')], {'detail': DETAIL}, [(order, ORDER), (again, DETAIL)])
        run('purchase-guard', 'guard', load(sample) + export(sample, True) + [('see', 'refused')]
            + restore + export(out / '备货 餐包.csv', True) + [('see', 'saved')], {},
            [(out / '备货 餐包.csv', SAMPLE_ORDER)], ['refused'])
    report = dict(project=str(app), python=sys.version, purchase=opts.purchase, restore=opts.restore,
                  inputs={p.name: sig[0] for p, sig in before.items()}, cases=cases)
    (out / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    passed = sum(c['status'] == 'PASS' for c in cases)
    print(f'{passed}/6 passed | {out}')
    if any(c['status'] == 'BLOCKED' for c in cases):
        return 2
    return 0 if passed == 6 else 1


if __name__ == '__main__':
    if sys.argv[1:2] == ['--drive']:
        worker(Path(sys.argv[2]), sys.argv[3])
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('project', type=Path)
        parser.add_argument('--out', type=Path, required=True, help='new external evidence directory')
        parser.add_argument('--purchase', action='append', help='button text regex, repeat for a sequence')
        parser.add_argument('--restore', action='append', default=[], help='return-to-detail action regex, repeatable')
        args = parser.parse_args()
        args.purchase = args.purchase or ['采购|领料|备货|汇总|合并']
        try:
            sys.exit(evaluate(args))
        except (ValueError, RuntimeError, OSError, re.error) as error:
            print('BLOCKED:', error, file=sys.stderr)
            sys.exit(2)
