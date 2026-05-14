# -*- coding: utf-8 -*-
"""池3新逻辑回测: T0→T1 (去掉T3), T1阴线买入, 次日最高≥+5%"""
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
    print("  池3新逻辑: T0(涨停前日量)->T1(阴线买入) 次日最高>=+5%")
    print(f"  范围:{START}~{END}  容差:+-5%  回溯:{LOOKBACK_DAYS}天")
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
            # 阴线
            if records[t1_idx]['close'] >= records[t1_idx]['open']: continue
            t1_vol = records[t1_idx]['volume']
            if t1_vol <= 0: continue

            # 找涨停日(T0=涨停前日量)
            start_i = max(1, t1_idx - LOOKBACK_DAYS)
            matched = False
            for zt_idx in range(t1_idx-1, start_i-1, -1):
                if not is_zt(records, zt_idx, code_6d): continue
                if zt_idx < 1: continue
                t0_vol = records[zt_idx-1]['volume']  # T0=涨停前日
                if t0_vol <= 0: continue
                if 1-VOL_TOLERANCE <= t1_vol/t0_vol <= 1+VOL_TOLERANCE:
                    matched = True
                break  # 只找最近涨停
            if not matched: continue

            # T1+1次日最高
            if t1_idx+1 >= n: continue
            nh = records[t1_idx+1]['high']
            if nh <= 0: continue
            entry = records[t1_idx]['close']
            ret = (nh - entry) / entry * 100
            signals.append({'date': ds, 'ret': round(ret,2), 'hit': ret >= TARGET})

        if len(signals) >= MIN_SIGNALS:
            hits = sum(1 for s in signals if s['hit'])
            rate = hits / len(signals) * 100
            if rate >= 50:
                avg_r = sum(s['ret'] for s in signals) / len(signals)
                results.append({'code': full_code, 'total': len(signals), 'hits': hits,
                               'rate': rate, 'avg_ret': avg_r})

        if i % 1000 == 0:
            elapsed = (datetime.now()-t0).total_seconds()
            print(f"\r  进度: {i}/{total}  合格:{checked}  候选:{len(results)}  {elapsed:.0f}s", end='', flush=True)

    elapsed = (datetime.now()-t0).total_seconds()
    print(f"\r  扫描完成: {checked}只有效数据  耗时:{elapsed:.0f}s\n")

    results.sort(key=lambda x: (-x['rate'], -x['total']))

    # 全市场统计
    all_hits = sum(r['hits'] for r in results)
    all_sigs = sum(r['total'] for r in results)

    print(f"  >=50%达标率个股: {len(results)}只")
    print(f"  总信号: {all_sigs}  达标+5%: {all_hits} ({all_hits/all_sigs*100:.1f}%)" if all_sigs else "")

    print(f"\n  {'排名':>4} {'代码':>12} {'信号':>5} {'达标':>5} {'达标率':>8} {'均收益':>8}")
    print(f"  {'-'*48}")
    for i, r in enumerate(results[:30]):
        print(f"  {i+1:>4} {r['code']:>12} {r['total']:>5} {r['hits']:>5} {r['rate']:>7.1f}% {r['avg_ret']:>7.2f}%")

    # 与老池3对比
    print(f"\n  {'='*70}")
    print(f"  对比:")
    print(f"  老池3(T0->T1->T3): 6423信号 23.1%达标率 均收益+2.97%")
    print(f"  新池3(T0->T1无T3): {all_sigs}信号 {all_hits/all_sigs*100:.1f}%达标率 均收益+{sum(r['avg_ret']*r['total'] for r in results)/all_sigs:.2f}%" if all_sigs else "  无数据")

    print(f"\n总耗时: {elapsed:.0f}s")


if __name__ == '__main__':
    main()
