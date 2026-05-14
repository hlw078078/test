# -*- coding: utf-8 -*-
"""池3新逻辑: >=80%达标率个股"""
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
MIN_SIGNALS = 3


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


def main():
    print("=" * 70)
    print("  池3新逻辑: T0(涨停前日)->T1(阴线买入) >=80%达标率")
    print(f"  范围:{START}~{END}  容差:+-5%  最少{MIN_SIGNALS}次信号")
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
        for t1_idx in range(1, n):
            ds = str(records[t1_idx]['date'])
            if ds < START or ds > END: continue
            if is_zt(records, t1_idx, code_6d): continue
            if records[t1_idx]['close'] >= records[t1_idx]['open']: continue  # 阴线
            t1_vol = records[t1_idx]['volume']
            if t1_vol <= 0: continue

            start_i = max(1, t1_idx - LOOKBACK_DAYS)
            matched = False
            for zt_idx in range(t1_idx-1, start_i-1, -1):
                if not is_zt(records, zt_idx, code_6d): continue
                if zt_idx < 1: continue
                t0_vol = records[zt_idx-1]['volume']
                if t0_vol <= 0: continue
                if 1-VOL_TOLERANCE <= t1_vol/t0_vol <= 1+VOL_TOLERANCE:
                    matched = True
                break
            if not matched: continue

            if t1_idx+1 >= n: continue
            nh = records[t1_idx+1]['high']
            if nh <= 0: continue
            entry = records[t1_idx]['close']
            ret = (nh - entry) / entry * 100
            signals.append({'date': ds, 'ret': round(ret,2), 'hit': ret >= TARGET})

        if len(signals) >= MIN_SIGNALS:
            hits = sum(1 for s in signals if s['hit'])
            rate = hits / len(signals) * 100
            if rate >= 80:
                avg_r = sum(s['ret'] for s in signals) / len(signals)
                results.append({'code': full_code, 'total': len(signals), 'hits': hits,
                               'rate': rate, 'avg_ret': avg_r})

        if i % 1000 == 0:
            elapsed = (datetime.now()-t0).total_seconds()
            print(f"\r  进度: {i}/{total}  合格:{checked}  >=80%:{len(results)}  {elapsed:.0f}s", end='', flush=True)

    elapsed = (datetime.now()-t0).total_seconds()
    print(f"\r  扫描完成: {checked}只  >=80%达标率: {len(results)}只  耗时:{elapsed:.0f}s\n")

    results.sort(key=lambda x: (-x['rate'], -x['total']))

    if not results:
        print("  无>=80%个股")
        return

    # 分组
    g100 = [r for r in results if r['rate'] == 100]
    g80 = [r for r in results if 80 <= r['rate'] < 100]

    print(f"  100%达标率: {len(g100)}只")
    for r in g100:
        print(f"    {r['code']:>12}  {r['total']}次/{r['hits']}达  均收益{r['avg_ret']:+.2f}%")

    print(f"\n  80%~99%达标率: {len(g80)}只")
    for r in g80:
        print(f"    {r['code']:>12}  {r['total']}次/{r['hits']}达  {r['rate']:.0f}%  均收益{r['avg_ret']:+.2f}%")

    print(f"\n  合计: {len(results)}只 >=80%")
    print(f"总耗时: {elapsed:.0f}s")


if __name__ == '__main__':
    main()
