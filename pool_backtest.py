# -*- coding: utf-8 -*-
"""
三池策略历史回测 - T0→T1→T3链式逻辑
池1: 涨停量阴线买入 (阴线 + T0→T1→T3链式, T0=涨停日量)
池2: 涨停量阳K线买入 (阳线 + T0→T1→T3链式, T0=涨停日量)
池3: 涨停前日量阴线买入 (阴线 + T0→T1→T3链式, T0=涨停前日量)

测试: T3信号日买入(收盘价) → 次日最高价止盈
统计: 信号数, 达标+5%数, 达标率, 平均收益率
"""
import sys, os, struct
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from daily_stock_pick import (
    read_day_file, get_all_stock_codes, STOCK_GENE
)

TDX_PATH = r"C:\new_tdx"
LOOKBACK_DAYS = 15   # 涨停窗口（与实时选股一致）
VOL_TOLERANCE = 0.05
MIN_PRICE = 5
TARGET_RETURN = 5.0  # 目标次日最高涨幅%

# 回测时间范围
START_DATE = "20250101"
END_DATE = "20260509"


def is_zt(records, idx, code_6d):
    """判断第idx天是否为涨停日"""
    if idx < 1:
        return False
    prev_close = records[idx - 1]['close']
    if prev_close <= 0:
        return False
    pct = (records[idx]['close'] - prev_close) / prev_close * 100
    code_prefix = code_6d[:2]
    limit_pct = 19.5 if code_prefix in ('30', '68') else 9.3
    if pct < limit_pct:
        return False
    # 封死涨停
    if records[idx]['high'] > 0 and abs(records[idx]['close'] - records[idx]['high']) / records[idx]['high'] > 0.001:
        return False
    return True


def calc_rsi(prices, n=14):
    if len(prices) < n + 1:
        return None
    g = l = 0
    for i in range(-n, 0):
        d = prices[i] - prices[i-1]
        if d > 0: g += d
        else: l -= d
    ag, al = g / n, l / n
    return 100 if al == 0 else 100 - 100 / (1 + ag / al)


def backtest_pool(name, check_signal_fn, records, code_6d, full_code):
    """通用回测函数
    check_signal_fn(idx, records, code_6d) → True/False 是否匹配买入条件
    """
    n = len(records)
    signals = []

    for idx in range(1, n):
        # 跳过回测范围之外的日期
        date_str = str(records[idx]['date'])
        if date_str < START_DATE or date_str > END_DATE:
            continue

        # 今天不能是涨停日（涨停日买入不符合逻辑）
        if is_zt(records, idx, code_6d):
            continue

        # 检查买入条件
        if not check_signal_fn(idx, records, code_6d):
            continue

        # 需要次日数据
        if idx + 1 >= n:
            continue

        # 买入价 = 信号日收盘价
        entry = records[idx]['close']
        if entry <= 0:
            continue

        # 次日最高价
        next_high = records[idx + 1]['high']
        if next_high <= 0:
            continue

        ret = (next_high - entry) / entry * 100
        hit_target = ret >= TARGET_RETURN

        signals.append({
            'date': date_str,
            'entry': round(entry, 2),
            'next_high': round(next_high, 2),
            'ret': round(ret, 2),
            'hit': hit_target,
        })

    return signals


def check_pool1(idx, records, code_6d):
    """池1: 阴线 + T0→T1→T3链式 (T3=idx, T0=涨停日)"""
    if records[idx]['close'] >= records[idx]['open']:
        return False  # 非阴线
    t3_vol = records[idx]['volume']  # T3 = 信号日成交量
    if t3_vol <= 0:
        return False

    # 往前找涨停(T0)
    start = max(1, idx - LOOKBACK_DAYS)
    for t0 in range(idx - 1, start - 1, -1):
        if not is_zt(records, t0, code_6d):
            continue
        t0_vol = records[t0]['volume']
        if t0_vol <= 0:
            continue

        # Step 1: 找T1 — T0之后、idx之前，量≈T0±5%
        t1_vol = None
        for j in range(t0 + 1, idx):
            v = records[j]['volume']
            if v > 0 and 1 - VOL_TOLERANCE <= v / t0_vol <= 1 + VOL_TOLERANCE:
                t1_vol = v
                break

        if t1_vol is None:
            continue  # 没找到T1，找更早的涨停

        # Step 2: T3量 ≈ T1量 ±5%
        if 1 - VOL_TOLERANCE <= t3_vol / t1_vol <= 1 + VOL_TOLERANCE:
            return True
        # 此T0不匹配，继续找更早的涨停
    return False


def check_pool2(idx, records, code_6d):
    """池2: 阳线 + T0→T1→T3链式 (T3=idx, T0=涨停日)"""
    if records[idx]['close'] < records[idx]['open']:
        return False  # 非阳线
    t3_vol = records[idx]['volume']
    if t3_vol <= 0:
        return False

    start = max(1, idx - LOOKBACK_DAYS)
    for t0 in range(idx - 1, start - 1, -1):
        if not is_zt(records, t0, code_6d):
            continue
        t0_vol = records[t0]['volume']
        if t0_vol <= 0:
            continue

        # Step 1: 找T1 — T0之后、idx之前，量≈T0±5%
        t1_vol = None
        for j in range(t0 + 1, idx):
            v = records[j]['volume']
            if v > 0 and 1 - VOL_TOLERANCE <= v / t0_vol <= 1 + VOL_TOLERANCE:
                t1_vol = v
                break

        if t1_vol is None:
            continue

        # Step 2: T3量 ≈ T1量 ±5%
        if 1 - VOL_TOLERANCE <= t3_vol / t1_vol <= 1 + VOL_TOLERANCE:
            return True
    return False


def check_pool3(idx, records, code_6d):
    """池3: 阴线 + T0→T1→T3链式 (T3=idx, T0=涨停前日量)"""
    if records[idx]['close'] >= records[idx]['open']:
        return False
    t3_vol = records[idx]['volume']  # T3 = 信号日成交量
    if t3_vol <= 0:
        return False

    start = max(1, idx - LOOKBACK_DAYS)
    for zt_idx in range(idx - 1, start - 1, -1):
        if not is_zt(records, zt_idx, code_6d):
            continue
        if zt_idx < 1:
            continue
        # T0 = 涨停前日成交量
        t0_vol = records[zt_idx - 1]['volume']
        if t0_vol <= 0:
            continue

        # Step 1: 找T1 — 涨停日之后、idx之前，量≈T0±5%
        t1_vol = None
        for j in range(zt_idx + 1, idx):
            v = records[j]['volume']
            if v > 0 and 1 - VOL_TOLERANCE <= v / t0_vol <= 1 + VOL_TOLERANCE:
                t1_vol = v
                break

        if t1_vol is None:
            continue

        # Step 2: T3量 ≈ T1量 ±5%
        if 1 - VOL_TOLERANCE <= t3_vol / t1_vol <= 1 + VOL_TOLERANCE:
            return True
    return False


def fmt_result(name, signals, elapsed):
    total = len(signals)
    if total == 0:
        print(f"\n{'='*60}")
        print(f"  {name}")
        print(f"{'='*60}")
        print(f"  总信号: 0")
        print(f"  耗时: {elapsed:.0f}s")
        return

    hits = sum(1 for s in signals if s['hit'])
    hit_rate = hits / total * 100
    avg_ret = sum(s['ret'] for s in signals) / total
    max_ret = max(s['ret'] for s in signals)
    min_ret = min(s['ret'] for s in signals)

    print(f"\n{'='*60}")
    print(f"  {name}")
    print(f"{'='*60}")
    print(f"  总信号数: {total}")
    print(f"  达标+5%: {hits} ({hit_rate:.1f}%)")
    print(f"  平均次日最高涨幅: {avg_ret:.2f}%")
    print(f"  最大涨幅: {max_ret:.2f}%")
    print(f"  最小涨幅: {min_ret:.2f}%")
    print(f"  耗时: {elapsed:.0f}s")

    # 按达标率分组
    buckets = [(0, 0), (0, 3), (3, 5), (5, 8), (8, 100)]
    bucket_labels = ["<0%", "0~3%", "3~5%", "5~8%", "≥8%"]
    counts = [0] * len(buckets)
    for s in signals:
        for bi, (lo, hi) in enumerate(buckets):
            if lo <= s['ret'] < hi:
                counts[bi] += 1
                break
    print(f"  分布:")
    for bi in range(len(buckets)):
        pct = counts[bi] / total * 100
        bar = "█" * int(pct / 2)
        print(f"    {bucket_labels[bi]:>6}: {counts[bi]:>4} ({pct:>5.1f}%) {bar}")


def main():
    print("=" * 60)
    print("  三池策略历史回测 - 次日最高价达标率分析")
    print(f"  回测范围: {START_DATE} ~ {END_DATE}")
    print(f"  目标: 次日最高价 ≥ +{TARGET_RETURN}%")
    print(f"  参数: 量比±{VOL_TOLERANCE*100}%, 回溯{LOOKBACK_DAYS}天涨停")
    print("=" * 60)

    all_codes = get_all_stock_codes()
    print(f"\n总股票数: {len(all_codes)}")

    pool1_signals = []
    pool2_signals = []
    pool3_signals = []
    total = len(all_codes)
    t_start = datetime.now()

    for i, (full_code, prefix, code_6d) in enumerate(all_codes, 1):
        if prefix == 'sh':
            fpath = os.path.join(TDX_PATH, "vipdoc", "sh", "lday", "sh%s.day" % code_6d)
        elif prefix == 'sz':
            fpath = os.path.join(TDX_PATH, "vipdoc", "sz", "lday", "sz%s.day" % code_6d)
        else:
            continue
        if not os.path.exists(fpath):
            continue

        records = read_day_file(fpath)
        if len(records) < 60:
            continue

        # 过滤低价股（用最后一条价格）
        if records[-1]['close'] < MIN_PRICE:
            continue

        p1 = backtest_pool("池1", check_pool1, records, code_6d, full_code)
        p2 = backtest_pool("池2", check_pool2, records, code_6d, full_code)
        p3 = backtest_pool("池3", check_pool3, records, code_6d, full_code)

        pool1_signals.extend(p1)
        pool2_signals.extend(p2)
        pool3_signals.extend(p3)

        if i % 500 == 0 or i == total:
            elapsed = (datetime.now() - t_start).total_seconds()
            print(f"\r  进度: {i}/{total}  "
                  f"池1:{len(pool1_signals)} 池2:{len(pool2_signals)} 池3:{len(pool3_signals)}  "
                  f"耗时:{elapsed:.0f}s", end='', flush=True)

    elapsed = (datetime.now() - t_start).total_seconds()
    print()

    fmt_result("池1: 涨停量阴线买入", pool1_signals, elapsed)
    fmt_result("池2: 涨停量阳K线买入", pool2_signals, elapsed)
    fmt_result("池3: 涨停前日量阴线买入", pool3_signals, elapsed)

    # 汇总
    all_sigs = pool1_signals + pool2_signals + pool3_signals
    if all_sigs:
        print(f"\n{'='*60}")
        print(f"  三池汇总")
        print(f"{'='*60}")
        print(f"  总信号: {len(all_sigs)}")
        hits = sum(1 for s in all_sigs if s['hit'])
        print(f"  达标+5%: {hits} ({hits/len(all_sigs)*100:.1f}%)")
        avg = sum(s['ret'] for s in all_sigs) / len(all_sigs)
        print(f"  平均收益: {avg:.2f}%")
        print(f"\n  {'='*60}")
        print(f"  结论: 达标率{'' if hits == len(all_sigs) else '未达到'}100%")

    print(f"\n总耗时: {elapsed:.0f}s")


if __name__ == '__main__':
    main()
