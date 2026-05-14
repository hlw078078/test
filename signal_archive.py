# -*- coding: utf-8 -*-
"""
信号档案模块 - 所有选股脚本共用
保存完整信号特征（来源、行业、评分、龙虎榜等），用于后续策略回顾分析

使用方式:
  from signal_archive import save_signals
  save_signals("每日选股", signals_list)
"""
import csv, os
from datetime import datetime, date

SIGNAL_LOG = r"C:\stock\signal_log.csv"
SIGNAL_RESULTS = r"C:\stock\signal_results.csv"


def _normalize_code(code):
    """统一为6位代码，去掉 sz./sh./bj. 前缀"""
    code = code.strip()
    if '.' in code:
        code = code.split('.')[1]
    return code.zfill(6)


def save_signals(source_name, signals):
    """保存信号到档案

    Args:
        source_name: 来源名称 ("每日选股"/"集合竞价精选"/"三池扫描"/"因子选股")
        signals: list[dict], 每项含:
            - code: 股票代码 (必须)
            - price: 推荐价 (可选)
            - sector: 行业/板块 (可选)
            - score: 评分 (可选)
            - lhb_flags: 龙虎榜标记 (可选)
            - extra: 备注 (可选)
    """
    today_str = date.today().isoformat()
    is_new = not os.path.exists(SIGNAL_LOG) or os.path.getsize(SIGNAL_LOG) == 0

    with open(SIGNAL_LOG, 'a', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(['来源', '推送日期', '股票代码', '价格', '行业', '评分', '龙虎榜', '备注'])
        for s in signals:
            code = _normalize_code(s.get('code', ''))
            if not code:
                continue
            writer.writerow([
                source_name,
                today_str,
                code,
                s.get('price', ''),
                s.get('sector', s.get('industry', '')),
                s.get('score', ''),
                s.get('lhb_flags', ''),
                s.get('extra', ''),
            ])

    print(f"  [信号档案] {source_name}: {len(signals)}条已记录")


def get_signals_by_date(target_date):
    """按日期读取信号档案

    Args:
        target_date: str, YYYY-MM-DD 格式日期

    Returns: list[dict], 含全部字段
    """
    if not os.path.exists(SIGNAL_LOG):
        return []

    records = []
    try:
        with open(SIGNAL_LOG, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                rd = row.get('推送日期', '').strip()
                if rd != target_date:
                    continue
                records.append({
                    'source': row.get('来源', '').strip(),
                    'date': rd,
                    'code': row.get('股票代码', '').strip(),
                    'price': row.get('价格', '').strip(),
                    'sector': row.get('行业', '').strip(),
                    'score': row.get('评分', '').strip(),
                    'lhb_flags': row.get('龙虎榜', '').strip(),
                    'extra': row.get('备注', '').strip(),
                })
    except Exception as e:
        print(f"  [信号档案] 读取失败: {e}")

    return records


def get_all_signals():
    """读取全部信号档案

    Returns: list[dict], 按推送日期排序
    """
    if not os.path.exists(SIGNAL_LOG):
        return []

    records = []
    try:
        with open(SIGNAL_LOG, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                records.append({
                    'source': row.get('来源', '').strip(),
                    'date': row.get('推送日期', '').strip(),
                    'code': row.get('股票代码', '').strip(),
                    'price': row.get('价格', '').strip(),
                    'sector': row.get('行业', '').strip(),
                    'score': row.get('评分', '').strip(),
                    'lhb_flags': row.get('龙虎榜', '').strip(),
                    'extra': row.get('备注', '').strip(),
                })
    except Exception as e:
        print(f"  [信号档案] 读取失败: {e}")

    return records


def save_review_results(results):
    """追加复盘结果到 signal_results.csv

    Args:
        results: list[dict], 含 source/date/code/price/sector/score/lhb_flags/next_high/return_pct
    """
    is_new = not os.path.exists(SIGNAL_RESULTS) or os.path.getsize(SIGNAL_RESULTS) == 0
    with open(SIGNAL_RESULTS, 'a', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow([
                '来源', '推送日期', '股票代码', '价格',
                '行业', '评分', '龙虎榜', '备注',
                '次日最高价', '涨跌幅%',
            ])
        for r in results:
            high_str = f"{r['next_high']:.2f}" if r.get('next_high') is not None else ''
            ret_str = f"{r['return_pct']:.2f}" if r.get('return_pct') is not None else ''
            writer.writerow([
                r.get('source', ''),
                r.get('date', ''),
                r.get('code', ''),
                r.get('price', ''),
                r.get('sector', ''),
                r.get('score', ''),
                r.get('lhb_flags', ''),
                r.get('extra', ''),
                high_str,
                ret_str,
            ])
    print(f"  [信号档案] 复盘结果已追加: {len(results)}条")
