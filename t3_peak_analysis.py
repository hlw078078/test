# -*- coding: utf-8 -*-
"""12只100%达标股 — T3后N日最高收益分析"""
import sys, os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daily_stock_pick import read_day_file

TDX_PATH = r"C:\new_tdx"
LOOKBACK_DAYS = 15
VOL_TOLERANCE = 0.05
START = "20240101"
END = "20260509"

STOCKS = [
    ("sh.600611", "sh", "600611"),
    ("sz.002104", "sz", "002104"),
    ("sz.300379", "sz", "300379"),
    ("sh.600408", "sh", "600408"),
    ("sz.000411", "sz", "000411"),
    ("sz.000592", "sz", "000592"),
    ("sz.300175", "sz", "300175"),
    ("sz.300311", "sz", "300311"),
    ("sz.300469", "sz", "300469"),
    ("sz.300746", "sz", "300746"),
    ("sz.301000", "sz", "301000"),
    ("sz.301078", "sz", "301078"),
]

WINDOWS = [1, 2, 3, 5, 10, 15, 20]  # T3后N个交易日


def is_zt(records, idx, code_6d):
    if idx < 1: return False
    prev = records[idx-1]['close']
    if prev <= 0: return False
    pct = (records[idx]['close'] - prev) / prev * 100
    limit = 19.5 if code_6d[:2] in ('30','68') else 9.3
    if pct < limit: return False
    if records[idx]['high'] > 0 and abs(records[idx]['close'] - records[idx]['high']) / records[idx]['high'] > 0.001:
        return False
    return True


def check_pool2(idx, records, code_6d):
    if records[idx]['close'] < records[idx]['open']: return False
    t3 = records[idx]['volume']
    if t3 <= 0: return False
    start = max(1, idx - LOOKBACK_DAYS)
    for t0 in range(idx-1, start-1, -1):
        if not is_zt(records, t0, code_6d): continue
        t0v = records[t0]['volume']
        if t0v <= 0: continue
        t1v = None
        for j in range(t0+1, idx):
            v = records[j]['volume']
            if v > 0 and 1-VOL_TOLERANCE <= v/t0v <= 1+VOL_TOLERANCE:
                t1v = v; break
        if t1v is None: continue
        if 1-VOL_TOLERANCE <= t3/t1v <= 1+VOL_TOLERANCE:
            return True
    return False


def main():
    print("=" * 75)
    print("  12只100%达标股 — T3后N日最高收益分析")
    print("=" * 75)

    all_by_window = {w: [] for w in WINDOWS}  # 每个窗口所有收益
    stock_summary = []

    for full_code, prefix, code_6d in STOCKS:
        fpath = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code_6d}.day")
        if not os.path.exists(fpath): continue
        records = read_day_file(fpath)
        if len(records) < 60: continue
        n = len(records)

        signals = []
        for idx in range(1, n):
            ds = str(records[idx]['date'])
            if ds < START or ds > END: continue
            if is_zt(records, idx, code_6d): continue
            if not check_pool2(idx, records, code_6d): continue
            entry = records[idx]['close']
            if entry <= 0: continue

            # 计算每个窗口的最高价和收益
            window_returns = {}
            highest_ret = -999
            best_window = 0
            for w in WINDOWS:
                if idx + w >= n: break
                max_high = max(records[idx+j]['high'] for j in range(1, w+1) if records[idx+j]['high'] > 0)
                if max_high > 0:
                    ret = (max_high - entry) / entry * 100
                    window_returns[w] = round(ret, 2)
                    all_by_window[w].append(ret)
                    if ret > highest_ret:
                        highest_ret = ret
                        best_window = w

            signals.append({
                'date': ds, 'entry': round(entry, 2),
                'window_returns': window_returns,
                'best_window': best_window,
                'best_ret': round(highest_ret, 2),
            })

        if not signals:
            continue

        # 个股汇总
        best_ws = [s['best_window'] for s in signals]
        avg_best_w = sum(best_ws) / len(best_ws)
        avg_best_ret = sum(s['best_ret'] for s in signals) / len(signals)

        stock_summary.append({
            'code': full_code, 'signals': len(signals),
            'avg_best_ret': round(avg_best_ret, 2),
            'avg_best_w': round(avg_best_w, 1),
            'best_dist': {w: best_ws.count(w) for w in WINDOWS},
            'signals_detail': signals,
        })

    # ── 输出 ──
    print(f"\n  {'代码':>12} {'信号':>4} {'T3次日':>8} {'2日':>8} {'3日':>8} {'5日':>8} {'10日':>8} {'15日':>8} {'20日':>8}  {'最佳日':>7} {'最佳收益':>9}")
    print(f"  {'-'*90}")

    for ss in stock_summary:
        # 汇总每个窗口的平均收益
        avgs = {}
        for w in WINDOWS:
            vals = [s['window_returns'][w] for s in ss['signals_detail'] if w in s['window_returns']]
            avgs[w] = round(sum(vals)/len(vals), 2) if vals else 0

        print(f"  {ss['code']:>12} {ss['signals']:>4} {avgs[1]:>7.2f}% {avgs[2]:>7.2f}% {avgs[3]:>7.2f}% {avgs[5]:>7.2f}% {avgs[10]:>7.2f}% {avgs[15]:>7.2f}% {avgs[20]:>7.2f}%  {ss['avg_best_w']:>5.1f}天 {ss['avg_best_ret']:>8.2f}%")

    # ── 全市场汇总 ──
    print(f"\n{'='*75}")
    print(f"  汇总 — 各窗口平均收益")
    print(f"{'='*75}")
    print(f"  {'窗口':>8} {'样本':>6} {'平均收益':>8} {'≥5%占比':>8} {'≥10%占比':>8} {'≥20%占比':>8}")
    print(f"  {'-'*50}")

    for w in WINDOWS:
        vals = [v for v in all_by_window[w] if v is not None]
        if not vals:
            continue
        avg = sum(vals) / len(vals)
        g5 = sum(1 for v in vals if v >= 5) / len(vals) * 100
        g10 = sum(1 for v in vals if v >= 10) / len(vals) * 100
        g20 = sum(1 for v in vals if v >= 20) / len(vals) * 100
        print(f"  {'T3+'+str(w)+'天':>8} {len(vals):>6} {avg:>7.2f}% {g5:>7.1f}% {g10:>7.1f}% {g20:>7.1f}%")

    # ── 最佳窗口分布 ──
    print(f"\n  T3后收益最高点出现在哪天:")
    all_best = []
    for ss in stock_summary:
        all_best.extend(ss['best_dist'].items())
    dist = {}
    for w in WINDOWS:
        dist[w] = sum(v for k, v in all_best if k == w)
    total_best = sum(dist.values())
    for w in WINDOWS:
        cnt = dist[w]
        bar = '█' * (cnt * 50 // total_best) if total_best > 0 else ''
        print(f"    T3+{w:>2}天: {cnt:>3}次 ({cnt/total_best*100:>5.1f}%) {bar}")

    print(f"\n{'='*75}")
    print("  分析完毕")


if __name__ == '__main__':
    main()
