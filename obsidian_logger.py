# -*- coding: utf-8 -*-
"""
Obsidian 选股日志写入工具
被 morning_pick_0925 / daily_stock_pick / run_all_pools / factor_scan / daily_review 调用
"""
import os
from datetime import date

OBSIDIAN_VAULT = r"C:\Users\Administrator\Desktop\炒股笔记"
SUB_DIR = "克劳德日志"


def write_obsidian(script_title, conditions, headers, rows, extra_md=None):
    """
    写入选股信号到 Obsidian。
    每天一个文件 YYYY-MM-DD_选股信号.md，每个脚本以 H2 段追加。

    Args:
        script_title: 任务名称（如 "每日选股"）
        conditions: 选股条件描述
        headers: 表格列名列表
        rows: 表格行列表，每行是字符串列表
        extra_md: 可选，额外 markdown 文本追加在表格下方
    """
    out_dir = os.path.join(OBSIDIAN_VAULT, SUB_DIR)
    os.makedirs(out_dir, exist_ok=True)

    today_str = date.today().isoformat()
    path = os.path.join(out_dir, f"{today_str}_选股信号.md")

    is_new = not os.path.exists(path)

    lines = []
    if is_new:
        lines.append(f"# 选股信号 {today_str}")
        lines.append("")

    lines.append(f"## {script_title}")
    lines.append("")
    lines.append(f"**选股条件**: {conditions}")
    lines.append("")

    if rows and headers:
        lines.append('| ' + ' | '.join(headers) + ' |')
        lines.append('|' + '|'.join('---' for _ in headers) + '|')
        for row in rows:
            padded = [str(c) if c is not None else '' for c in row]
            if len(padded) < len(headers):
                padded += [''] * (len(headers) - len(padded))
            lines.append('| ' + ' | '.join(padded) + ' |')
    else:
        lines.append("无今日选股结果。")

    lines.append("")
    if extra_md:
        lines.append(extra_md)
        lines.append("")

    lines.append("---")
    lines.append("")

    with open(path, 'a', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    print(f"  [Obsidian] 日志已写入: {path}")
