# -*- coding: utf-8 -*-
"""
三池策略回测 - 新条件
条件: 涨停后出现阴线/阳线 + 收盘价在5日均线上方 + 量比T0±8%(池1/2)/T0-1±8%(池3)
目标: 次日最高价 ≥ +5%
"""
import sys, os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daily_stock_pick import read_day_file, get_all_stock_codes

TDX_PATH = r"C:\new_tdx"
LOOKBACK_DAYS = 15     # 近15日内有涨停
MIN_PRICE = 5
TARGET_RETURN = 5.0
VOL_TOLERANCE = 0.08  # ±8%
START_DATE = "20240101"
END_DATE = "20260509"

def is_zt(records, idx, code_6d):
    if idx < 1: return False
    prev_close = records[idx - 1]['close']
    if prev_close <= 0: return False
    pct = (records[idx]['close'] - prev_close) / prev_close * 100
    limit_pct = 19.5 if code_6d[:2] in ('30','68') else 9.3
    if pct < limit_pct: return False
    if records[idx]['high'] > 0 and abs(records[idx]['close'] - records[idx]['high']) / records[idx]['high'] > 0.001:
        return False
    return True

def above_ma5(records, idx):
    """收盘价在5日均线上方"""
    if idx < 5: return False
    cl = [r['close'] for r in records[:idx+1]]
    ma5 = sum(cl[-5:]) / 5
    return cl[-1] > ma5

def check_signal(records, idx, code_6d, pool_type):
    """检查信号: 涨停后 + MA5上 + 阴阳线 + 量比±8%"""
    if is_zt(records, idx, code_6d): return False

    # 阴阳线
    is_yang = records[idx]['close'] >= records[idx]['open']
    if pool_type == 1 and is_yang: return False
    if pool_type == 2 and not is_yang: return False
    if pool_type == 3 and is_yang: return False

    # MA5上方
    if idx < 5: return False
    cl = [r['close'] for r in records[:idx+1]]
    if cl[-1] <= sum(cl[-5:]) / 5: return False

    # 找最近涨停 + 量比
    today_vol = records[idx]['volume']
    if today_vol <= 0: return False
    start = max(1, idx - LOOKBACK_DAYS)
    for t0 in range(idx - 1, start - 1, -1):
        if not is_zt(records, t0, code_6d): continue
        if pool_type == 3:
            if t0 < 1: break
            ref_vol = records[t0 - 1]['volume']
        else:
            ref_vol = records[t0]['volume']
        if ref_vol > 0 and 1 - VOL_TOLERANCE <= today_vol / ref_vol <= 1 + VOL_TOLERANCE:
            return True
        break
    return False


def run_backtest(all_codes, pool_type):
    total_signals = 0
    total_hits = 0
    stock_stats = {}

    for full_code, prefix, code_6d in all_codes:
        if prefix == 'sh':
            fpath = os.path.join(TDX_PATH, "vipdoc", "sh", "lday", "sh%s.day" % code_6d)
        else:
            fpath = os.path.join(TDX_PATH, "vipdoc", "sz", "lday", "sz%s.day" % code_6d)
        if not os.path.exists(fpath): continue

        records = read_day_file(fpath)
        if len(records) < 60 or records[-1]['close'] < MIN_PRICE: continue

        sigs = 0; hits = 0; ret_sum = 0.0
        for idx in range(1, len(records)):
            date_str = str(records[idx]['date'])
            if date_str < START_DATE or date_str > END_DATE: continue
            if not check_signal(records, idx, code_6d, pool_type): continue

            if idx + 1 >= len(records): continue
            entry = records[idx]['close']
            if entry <= 0: continue
            next_high = records[idx + 1]['high']
            if next_high <= 0: continue
            ret = (next_high - entry) / entry * 100
            sigs += 1
            ret_sum += ret
            if ret >= TARGET_RETURN: hits += 1

        if sigs >= 3:
            stock_stats[full_code] = {
                'sigs': sigs, 'hits': hits,
                'rate': hits/sigs*100,
                'avg_ret': ret_sum/sigs
            }
        total_signals += sigs
        total_hits += hits

    return total_signals, total_hits, stock_stats


def main():
    import sys
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    print("=" * 70)
    print("  三池策略回测 - 新条件: 涨停后+5日线上方+阴阳线")
    print(f"  范围: {START_DATE} ~ {END_DATE}  目标: 次日最高价 >= +{TARGET_RETURN}%")
    print(f"  条件: 近15日涨停 + MA5上方 + 阴阳线 + 量比±8%")
    print("=" * 70)

    all_codes = get_all_stock_codes()
    t_start = datetime.now()

    for pool_type, pname in [(1, "池1:涨停后阴线+MA5上"), (2, "池2:涨停后阳线+MA5上"), (3, "池3:涨停后阴线+MA5上")]:
        t_sub = datetime.now()
        sigs, hits, stock_stats = run_backtest(all_codes, pool_type)

        rate = hits / sigs * 100 if sigs > 0 else 0

        # 个股排行
        ranked = sorted(stock_stats.items(), key=lambda x: x[1]['rate'], reverse=True)
        ranked_5 = [s for s in ranked if s[1]['sigs'] >= 5]  # 至少5次信号

        elapsed = (datetime.now() - t_sub).total_seconds()

        print(f"\n{'='*70}")
        print(f"  {pname}")
        print(f"  总信号: {sigs}  达标+5%: {hits} ({rate:.1f}%)  耗时: {elapsed:.0f}s")
        print(f"  有信号个股: {len(stock_stats)}只 (>=3次: {len(ranked)}只, >=5次: {len(ranked_5)}只)")
        print(f"{'='*70}")

        if ranked_5:
            print(f"  {'排名':>4} {'代码':>12} {'信号':>6} {'达标':>6} {'达标率':>8} {'均收益':>8}")
            print(f"  {'-'*50}")
            top_n = min(20, len(ranked_5))
            for ri in range(top_n):
                code, st = ranked_5[ri]
                print(f"  {ri+1:>4} {code:>12} {st['sigs']:>6} {st['hits']:>6} {st['rate']:>6.1f}% {st['avg_ret']:>7.2f}%")

            # 达标率>80%的个股
            high_quality = [s for s in ranked_5 if s[1]['rate'] >= 80]
            if high_quality:
                print(f"\n  达标率>=80%的个股 ({len(high_quality)}只):")
                for code, st in high_quality[:10]:
                    print(f"    {code} {st['rate']:.0f}%({st['hits']}/{st['sigs']}) 均收益{st['avg_ret']:.2f}%")
        else:
            print("  无≥5次信号的个股")

        # 今日推荐股票表现
        today_codes = {"sz.002921": "联诚精密", "sh.603127": "昭衍新药", "sh.688135": "利扬芯片"}
        print(f"\n  今日推荐股表现:")
        for fc, cn in today_codes.items():
            st = stock_stats.get(fc)
            if st:
                print(f"    {fc} {cn}: {st['sigs']}次信号 {st['hits']}次达标({st['rate']:.1f}%) 均收益{st['avg_ret']:.2f}%")
            else:
                print(f"    {fc} {cn}: 无信号记录")

    print(f"\n\n总耗时: {(datetime.now()-t_start).total_seconds():.0f}s")


if __name__ == '__main__':
    main()
