# -*- coding: utf-8 -*-
"""全市场池2扫描 - 只输出≥60%达标率个股"""
import sys, os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daily_stock_pick import read_day_file, get_all_stock_codes

TDX_PATH = r"C:\new_tdx"
LOOKBACK_DAYS = 15
VOL_TOLERANCE = 0.05
TARGET = 5.0
START = "20240101"
END = "20260509"
MIN_SIGNALS = 3  # 至少3次信号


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


def check(idx, records, code_6d):
    """池2: 阳线 + T0→T1→T3"""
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
    print("=" * 70)
    print("  全市场池2扫描 (阳线+T0→T1→T3)  目标≥60%达标率")
    print(f"  范围:{START}~{END}  目标≥+{TARGET}%  最少{MIN_SIGNALS}次信号")
    print("=" * 70)

    all_codes = get_all_stock_codes()
    total = len(all_codes)
    t0 = datetime.now()
    results = []
    checked = 0

    for i, (full_code, prefix, code_6d) in enumerate(all_codes, 1):
        fpath = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code_6d}.day")
        if not os.path.exists(fpath): continue
        records = read_day_file(fpath)
        if len(records) < 60: continue
        checked += 1

        n = len(records)
        signals = []
        for idx in range(1, n):
            ds = str(records[idx]['date'])
            if ds < START or ds > END: continue
            if is_zt(records, idx, code_6d): continue
            if not check(idx, records, code_6d): continue
            if idx+1 >= n: continue
            entry = records[idx]['close']
            if entry <= 0: continue
            nh = records[idx+1]['high']
            if nh <= 0: continue
            ret = (nh-entry)/entry*100
            signals.append({'date': ds, 'ret': ret, 'hit': ret >= TARGET})

        if len(signals) >= MIN_SIGNALS:
            hits = sum(1 for s in signals if s['hit'])
            rate = hits / len(signals) * 100
            if rate >= 60:
                avg_r = sum(s['ret'] for s in signals) / len(signals)
                results.append({
                    'code': full_code, 'total': len(signals), 'hits': hits,
                    'rate': rate, 'avg_ret': avg_r,
                })

        if i % 1000 == 0:
            elapsed = (datetime.now()-t0).total_seconds()
            print(f"\r  进度: {i}/{total}  合格:{checked}  候选:{len(results)}  {elapsed:.0f}s", end='', flush=True)

    elapsed = (datetime.now()-t0).total_seconds()
    print(f"\r  扫描完成: {checked}只有效数据  耗时:{elapsed:.0f}s\n")

    if not results:
        print("  无≥60%达标率个股")
        return

    results.sort(key=lambda x: (-x['rate'], -x['total']))

    print(f"  ≥60%达标率个股: {len(results)}只\n")
    print(f"  {'排名':>4} {'代码':>12} {'信号':>5} {'达标':>5} {'达标率':>8} {'均收益':>8}")
    print(f"  {'-'*48}")
    for i, r in enumerate(results):
        print(f"  {i+1:>4} {r['code']:>12} {r['total']:>5} {r['hits']:>5} {r['rate']:>7.1f}% {r['avg_ret']:>7.2f}%")

    print(f"\n{'='*70}")
    print(f"  完毕  总耗时:{elapsed:.0f}s")


if __name__ == '__main__':
    main()
