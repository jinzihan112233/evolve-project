"""Local recipe sheets. The bakery template uses decimal, not binary, quantities."""
import csv
from decimal import Decimal
from pathlib import Path
import re

HEADER = ['原料', '单位', '用量']


def load(path):
    if Path(path).suffix.lower() != '.csv':
        raise ValueError('请选择 CSV 配方。')
    rows = []
    with open(path, encoding='utf-8-sig', newline='') as file:
        reader = csv.reader(file, strict=True)
        if next(reader, None) != HEADER:
            raise ValueError('表头应为：原料,单位,用量。')
        for line, fields in enumerate(reader, 2):
            if len(fields) != 3 or not all(x.strip() for x in fields):
                raise ValueError(f'第 {line} 行需要三个非空字段。')
            item, unit, amount = (x.strip() for x in fields)
            if not re.fullmatch(r'[0-9]{1,8}(?:\.[0-9]{1,3})?', amount) or not Decimal(amount):
                raise ValueError(f'第 {line} 行的用量应为正数，最多三位小数。')
            rows.append((item, unit, Decimal(amount)))
    if not rows:
        raise ValueError('配方中还没有原料。')
    return rows


def scale(rows, batches):
    if not re.fullmatch(r'[1-9][0-9]?', batches):
        raise ValueError('份数应为 1 到 99 的整数。')
    return [(name, unit, amount * int(batches)) for name, unit, amount in rows]


def number(value):
    return format(value.normalize(), 'f')


def save(path, rows):
    if Path(path).suffix.lower() != '.csv':
        raise ValueError('请填写新的 CSV 保存路径。')
    with open(path, 'x', encoding='utf-8-sig', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(HEADER)
        writer.writerows((item, unit, number(amount)) for item, unit, amount in rows)
