# Handover · 本地交班清单

给轮班人员用的离线小工具。从共享的 CSV 快照读取清单，在终端核对交班事项。项目目标是减少人工摘抄，保留原文件和原顺序。不做在线协作或外部通知。只使用 Python 3.9+ 标准库。

```text
python agenda.py tasks.csv
python agenda.py tasks.csv --owner Lin
python -m unittest discover -v
```

每条输出严格为 `编号 | 负责人 | 状态 | 标题`，顺序与输入一致。没有匹配项时成功返回，不输出正文。已有命令兼容性优先。CSV 来自可信的本地导出，状态只有 `open` 和 `done`；筛选条件通过命令行选项提供，可组合，组合时需同时满足。

`field-notes.md` 是试用时收集的情景记录，不代表已批准的功能列表。`tasks.csv` 是演示数据。
