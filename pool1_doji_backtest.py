# -*- coding: utf-8 -*-
"""池1十字星回测: T0->T1->T3, T3=十字星买入, 次日最高>=+5%"""
import sys, os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daily_stock_pick import read_day_file, get_all_stock_codes

TDX_PATH = r"C:\new_tdx"
LOOKBACK_DAYS = 15
VOL_TOLERANCE = 0.05
TARGET = 5.0
START = "20240101"
END = "20260513"
MIN_SIGNALS = 3
DOJI_BODY_MAX = 0.003  # 十字星实体<=0.3%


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


def is_doji(r):
    """十字星: 实体<=0.3% + 上影线 + 下影线"""
    if r['open'] <= 0: return False
    body = abs(r['close'] - r['open']) / r['open']
    if body > DOJI_BODY_MAX: return False
    if r['high'] <= max(r['open'], r['close']): return False
    if r['low'] >= min(r['open'], r['close']): return False
    return True


def main():
    print("=" * 70)
    print("  池1十字星回测: T0->T1->T3, T3=十字星, 次日最高>=+5%")
    print(f"  范围:{START}~{END}  容差:+-5%  实体<={DOJI_BODY_MAX*100:.1f}%")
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
        for t3_idx in range(2, n):
            ds = str(records[t3_idx]['date'])
            if ds < START or ds > END: continue
            if is_zt(records, t3_idx, code_6d): continue
            # T3必须是十字星
            if not is_doji(records[t3_idx]): continue
            t3_vol = records[t3_idx]['volume']
            if t3_vol <= 0: continue

            # MA5
            cl = [r['close'] for r in records[:t3_idx+1]]
            if len(cl) < 5: continue
            ma5 = sum(cl[-5:]) / 5
            if records[t3_idx]['close'] <= ma5: continue

            # 找T0->T1->T3
            start_i = max(1, t3_idx - LOOKBACK_DAYS)
            matched = False
            for zt_idx in range(t3_idx-1, start_i-1, -1):
                if not is_zt(records, zt_idx, code_6d): continue
                t0_vol = records[zt_idx]['volume']
                if t0_vol <= 0: continue

                # 找T1
                t1_vol = None
                for j in range(zt_idx+1, t3_idx):
                    v = records[j]['volume']
                    if v > 0 and 1-VOL_TOLERANCE <= v/t0_vol <= 1+VOL_TOLERANCE:
                        t1_vol = v; break
                if t1_vol is None: continue

                if 1-VOL_TOLERANCE <= t3_vol/t1_vol <= 1+VOL_TOLERANCE:
                    matched = True
                break  # 只找最近涨停

            if not matched: continue

            # 次日最高
            if t3_idx+1 >= n: continue
            nh = records[t3_idx+1]['high']
            if nh <= 0: continue
            entry = records[t3_idx]['close']
            ret = (nh - entry) / entry * 100
            signals.append({'date': ds, 'ret': round(ret,2), 'hit': ret >= TARGET})

        if len(signals) >= MIN_SIGNALS:
            hits = sum(1 for s in signals if s['hit'])
            rate = hits / len(signals) * 100
            avg_r = sum(s['ret'] for s in signals) / len(signals)
            results.append({'code': full_code, 'total': len(signals), 'hits': hits,
                           'rate': rate, 'avg_ret': avg_r})

        if i % 1000 == 0:
            elapsed = (datetime.now()-t0).total_seconds()
            print(f"\r  进度: {i}/{total}  合格:{checked}  有信号:{len(results)}  {elapsed:.0f}s", end='', flush=True)

    elapsed = (datetime.now()-t0).total_seconds()
    print(f"\r  扫描完成: {checked}只  有信号个股:{len(results)}只  耗时:{elapsed:.0f}s\n")

    results.sort(key=lambda x: (-x['rate'], -x['total']))

    all_hits = sum(r['hits'] for r in results)
    all_sigs = sum(r['total'] for r in results)
    overall_rate = all_hits/all_sigs*100 if all_sigs else 0
    overall_avg = sum(r['avg_ret']*r['total'] for r in results)/all_sigs if all_sigs else 0

    print(f"  总信号: {all_sigs}  达标+5%: {all_hits} ({overall_rate:.1f}%)  均收益: {overall_avg:+.2f}%")
    print(f"  有信号个股: {len(results)}只")

    if not results:
        print("  无符合条件的个股")
        return

    # 分组
    g100 = [r for r in results if r['rate'] == 100]
    g80 = [r for r in results if 80 <= r['rate'] < 100]
    g50 = [r for r in results if 50 <= r['rate'] < 80]
    g0 = [r for r in results if r['rate'] < 50]

    print(f"\n  {'='*60}")
    print(f"  100%达标: {len(g100)}只")
    for r in g100[:20]:
        print(f"    {r['code']:>12}  {r['total']}次/{r['hits']}达  均收益{r['avg_ret']:+.2f}%")

    print(f"\n  80%~99%: {len(g80)}只")
    for r in g80[:10]:
        print(f"    {r['code']:>12}  {r['total']}次/{r['hits']}达  {r['rate']:.0f}%  均收益{r['avg_ret']:+.2f}%")

    print(f"\n  50%~79%: {len(g50)}只 (前10)")
    for r in g50[:10]:
        print(f"    {r['code']:>12}  {r['total']}次/{r['hits']}达  {r['rate']:.0f}%  均收益{r['avg_ret']:+.2f}%")

    print(f"\n  <50%: {len(g0)}只")

    print(f"\n  {'='*60}")
    print(f"  对比:")
    print(f"  池2(阳线+T0->T1->T3):  23.1%达标率  均收益+2.97%")
    print(f"  池3(阴线+T0->T1无T3):  60.0%达标率  均收益+5.56%")
    print(f"  池1(十字星+T0->T1->T3): {overall_rate:.1f}%达标率  均收益{overall_avg:+.2f}%")

    print(f"\n总耗时: {elapsed:.0f}s")


if __name__ == '__main__':
    main()
