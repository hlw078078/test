# -*- coding: utf-8 -*-
"""自选股 + 池2逻辑回测 (阳线 + T0→T1→T3链式)"""
import sys, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daily_stock_pick import read_day_file

TDX_PATH = r"C:\new_tdx"
LOOKBACK_DAYS = 15
VOL_TOLERANCE = 0.05
TARGET_RETURN = 5.0
START_DATE = "20240101"
END_DATE = "20260509"


def is_zt(records, idx, code_6d):
    if idx < 1: return False
    prev_close = records[idx - 1]['close']
    if prev_close <= 0: return False
    pct = (records[idx]['close'] - prev_close) / prev_close * 100
    limit_pct = 19.5 if code_6d[:2] in ('30', '68') else 9.3
    if pct < limit_pct: return False
    if records[idx]['high'] > 0 and abs(records[idx]['close'] - records[idx]['high']) / records[idx]['high'] > 0.001:
        return False
    return True


def check_pool2(idx, records, code_6d):
    """池2: 阳线 + T0→T1→T3 (T0=涨停日量)"""
    if records[idx]['close'] < records[idx]['open']: return False
    t3_vol = records[idx]['volume']
    if t3_vol <= 0: return False
    start = max(1, idx - LOOKBACK_DAYS)
    for t0 in range(idx - 1, start - 1, -1):
        if not is_zt(records, t0, code_6d): continue
        t0_vol = records[t0]['volume']
        if t0_vol <= 0: continue
        t1_vol = None
        for j in range(t0 + 1, idx):
            v = records[j]['volume']
            if v > 0 and 1 - VOL_TOLERANCE <= v / t0_vol <= 1 + VOL_TOLERANCE:
                t1_vol = v; break
        if t1_vol is None: continue
        if 1 - VOL_TOLERANCE <= t3_vol / t1_vol <= 1 + VOL_TOLERANCE:
            return True
    return False


def backtest_stock(prefix, code_6d):
    if prefix == 'sh':
        fpath = os.path.join(TDX_PATH, "vipdoc", "sh", "lday", f"sh{code_6d}.day")
    else:
        fpath = os.path.join(TDX_PATH, "vipdoc", "sz", "lday", f"sz{code_6d}.day")
    if not os.path.exists(fpath):
        return None
    records = read_day_file(fpath)
    if len(records) < 60:
        return None
    n = len(records)
    signals = []
    for idx in range(1, n):
        date_str = str(records[idx]['date'])
        if date_str < START_DATE or date_str > END_DATE: continue
        if is_zt(records, idx, code_6d): continue
        if not check_pool2(idx, records, code_6d): continue
        if idx + 1 >= n: continue
        entry = records[idx]['close']
        if entry <= 0: continue
        next_high = records[idx + 1]['high']
        if next_high <= 0: continue
        ret = (next_high - entry) / entry * 100
        signals.append({
            'date': date_str, 'entry': round(entry, 2),
            'next_high': round(next_high, 2), 'ret': round(ret, 2),
            'hit': ret >= TARGET_RETURN
        })
    return signals


def main():
    print("=" * 70)
    print("  自选股 + 池2(阳线+T0→T1→T3链式) 回测")
    print(f"  范围: {START_DATE} ~ {END_DATE}  目标: 次日最高≥+5%")
    print("=" * 70)

    # 读自选股
    zxg_path = os.path.join(TDX_PATH, "T0002", "blocknew", "zxg.blk")
    stocks = []
    with open(zxg_path, 'r', encoding='gbk') as f:
        for line in f:
            line = line.strip()
            if len(line) >= 7:
                mkt = line[0]
                code = line[1:7]
                prefix = 'sh' if mkt == '1' else 'sz'
                stocks.append((prefix, code, f"{prefix}.{code}"))

    print(f"\n  自选股: {len(stocks)}只\n")
    print(f"  {'代码':>12} {'信号':>5} {'达标+5%':>8} {'达标率':>8} {'均收益':>8}  {'最近信号日期'}")

    results = []
    all_signals = []
    no_data = 0
    no_signal = 0

    for prefix, code_6d, full_code in stocks:
        sigs = backtest_stock(prefix, code_6d)
        if sigs is None:
            no_data += 1
            continue
        if not sigs:
            no_signal += 1
            continue

        total = len(sigs)
        hits = sum(1 for s in sigs if s['hit'])
        hit_rate = hits / total * 100
        avg_ret = sum(s['ret'] for s in sigs) / total
        recent = ', '.join(s['date'][4:] for s in sigs[-3:])

        print(f"  {full_code:>12} {total:>5} {hits:>8} {hit_rate:>7.1f}% {avg_ret:>7.2f}%  {recent}")

        results.append({'code': full_code, 'total': total, 'hits': hits,
                       'hit_rate': hit_rate, 'avg_ret': avg_ret})
        all_signals.extend(sigs)

    # 汇总
    print(f"\n{'='*70}")
    print(f"  汇总")
    print(f"{'='*70}")
    print(f"  总股票: {len(stocks)}  无数据: {no_data}  无信号: {no_signal}  有信号: {len(results)}")

    if all_signals:
        total = len(all_signals)
        hits = sum(1 for s in all_signals if s['hit'])
        avg = sum(s['ret'] for s in all_signals) / total
        print(f"  总信号: {total}  达标+5%: {hits} ({hits/total*100:.1f}%)  均收益: {avg:.2f}%")

        # 按达标率排行
        results.sort(key=lambda x: (-x['hit_rate'], -x['total']))
        print(f"\n  TOP10 达标率排行:")
        print(f"  {'排名':>4} {'代码':>12} {'信号':>5} {'达标+5%':>8} {'达标率':>8} {'均收益':>8}")
        for i, r in enumerate(results[:10]):
            print(f"  {i+1:>4} {r['code']:>12} {r['total']:>5} {r['hits']:>8} {r['hit_rate']:>7.1f}% {r['avg_ret']:>7.2f}%")

        # 信号最多的
        by_signals = sorted(results, key=lambda x: -x['total'])
        print(f"\n  TOP10 信号最多:")
        print(f"  {'排名':>4} {'代码':>12} {'信号':>5} {'达标+5%':>8} {'达标率':>8} {'均收益':>8}")
        for i, r in enumerate(by_signals[:10]):
            print(f"  {i+1:>4} {r['code']:>12} {r['total']:>5} {r['hits']:>8} {r['hit_rate']:>7.1f}% {r['avg_ret']:>7.2f}%")

        # 收益分布
        buckets = [(0, 0), (0, 3), (3, 5), (5, 8), (8, 100)]
        labels = ["<0%", "0~3%", "3~5%", "5~8%", "≥8%"]
        counts = [0]*5
        for s in all_signals:
            for bi, (lo, hi) in enumerate(buckets):
                if lo <= s['ret'] < hi: counts[bi] += 1; break
        print(f"\n  收益分布: " + ', '.join(f"{l}:{c}({c/total*100:.0f}%)" for l, c in zip(labels, counts)))
    else:
        print("  无任何信号")

    print(f"\n{'='*70}")
    print("  回测完毕")


if __name__ == '__main__':
    main()
