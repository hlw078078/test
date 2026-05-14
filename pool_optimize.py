# -*- coding: utf-8 -*-
"""
三池策略参数优化回测
测试不同参数组合下的次日最高价+8%达标率
"""
import sys, os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from daily_stock_pick import read_day_file, get_all_stock_codes

TDX_PATH = r"C:\new_tdx"
LOOKBACK_DAYS = 60
MIN_PRICE = 5
TARGET_RETURN = 8.0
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

def check_ma_bullish(records, idx):
    """均线多头: MA5 > MA10 > MA20 且 收盘价 > MA5"""
    if idx < 20: return False
    cl = [r['close'] for r in records[:idx+1]]
    ma5 = sum(cl[-5:]) / 5
    ma10 = sum(cl[-10:]) / 10
    ma20 = sum(cl[-20:]) / 20
    return ma5 > ma10 > ma20 and cl[-1] > ma5

def check_pool(records, idx, code_6d, pool_type, vol_tol, require_ma):
    """通用池条件检查"""
    today_vol = records[idx]['volume']
    if today_vol <= 0: return False

    # 阴阳线
    is_yang = records[idx]['close'] >= records[idx]['open']
    if pool_type == 1 and is_yang: return False   # 池1: 阴线
    if pool_type == 2 and not is_yang: return False  # 池2: 阳线
    if pool_type == 3 and is_yang: return False   # 池3: 阴线

    start = max(1, idx - LOOKBACK_DAYS)
    for t0 in range(idx - 1, start - 1, -1):
        if not is_zt(records, t0, code_6d): continue
        if pool_type == 3:
            # 池3: 量≈T0-1
            if t0 < 1: break
            ref_vol = records[t0 - 1]['volume']
        else:
            # 池1/2: 量≈T0
            ref_vol = records[t0]['volume']
        if ref_vol > 0 and 1 - vol_tol <= today_vol / ref_vol <= 1 + vol_tol:
            if require_ma and not check_ma_bullish(records, idx):
                return False
            return True
        break
    return False

def run_backtest(all_codes, vol_tol, require_ma, pool_type, target_ret):
    """跑一组参数的回测"""
    total_signals = 0
    total_hits = 0
    stock_stats = {}  # {code: {signals, hits}}

    for full_code, prefix, code_6d in all_codes:
        if prefix == 'sh':
            fpath = os.path.join(TDX_PATH, "vipdoc", "sh", "lday", "sh%s.day" % code_6d)
        else:
            fpath = os.path.join(TDX_PATH, "vipdoc", "sz", "lday", "sz%s.day" % code_6d)
        if not os.path.exists(fpath): continue

        records = read_day_file(fpath)
        if len(records) < 60 or records[-1]['close'] < MIN_PRICE: continue

        sigs = 0; hits = 0
        for idx in range(1, len(records)):
            date_str = str(records[idx]['date'])
            if date_str < START_DATE or date_str > END_DATE: continue
            if is_zt(records, idx, code_6d): continue
            if not check_pool(records, idx, code_6d, pool_type, vol_tol, require_ma): continue
            if idx + 1 >= len(records): continue
            entry = records[idx]['close']
            if entry <= 0: continue
            next_high = records[idx + 1]['high']
            if next_high <= 0: continue
            ret = (next_high - entry) / entry * 100
            sigs += 1
            if ret >= target_ret: hits += 1

        if sigs >= 3:
            stock_stats[full_code] = {'sigs': sigs, 'hits': hits, 'rate': hits/sigs*100}
        total_signals += sigs
        total_hits += hits

    return total_signals, total_hits, stock_stats


def main():
    print("=" * 70)
    print("  三池策略参数优化回测")
    print(f"  范围: {START_DATE} ~ {END_DATE}  目标: 次日最高价≥+{TARGET_RETURN}%")
    print("=" * 70)

    all_codes = get_all_stock_codes()
    t_start = datetime.now()

    # 测试组合
    tests = []
    for pool_type, pname in [(1, "池1阴线量T0"), (2, "池2阳线量T0"), (3, "池3阴线量T0-1")]:
        for vt in [0.05, 0.03, 0.02, 0.01]:
            for ma in [False, True]:
                tests.append((pool_type, pname, vt, ma))

    print(f"\n共 {len(tests)} 组参数组合，扫描中...")

    results = []
    for idx, (pool_type, pname, vt, ma) in enumerate(tests, 1):
        t_sub = datetime.now()
        sigs, hits, stock_stats = run_backtest(all_codes, vt, ma, pool_type, TARGET_RETURN)

        # 找这组参数下达标率最高的个股
        best_stock = None
        best_rate = 0
        for code, st in stock_stats.items():
            if st['sigs'] >= 5 and st['rate'] > best_rate:
                best_rate = st['rate']
                best_stock = f"{code} {st['rate']:.0f}%({st['hits']}/{st['sigs']})"

        rate = hits / sigs * 100 if sigs > 0 else 0
        elapsed = (datetime.now() - t_sub).total_seconds()
        results.append({
            'pool': pname, 'vt': vt, 'ma': ma,
            'sigs': sigs, 'hits': hits, 'rate': rate,
            'best': best_stock or '-'
        })
        ma_tag = "MA多头" if ma else "无MA"
        print(f"  [{idx:02d}] {pname} ±{vt*100:.0f}% {ma_tag}: "
              f"信号{sigs} 达标+8%:{hits}({rate:.1f}%) "
              f"最优:{best_stock} 耗时{elapsed:.0f}s")

    # 结果排序 - 按达标率
    results.sort(key=lambda r: r['rate'], reverse=True)

    print(f"\n\n{'='*70}")
    print(f"  参数组合排行 (按达标率)")
    print(f"{'='*70}")
    print(f"  {'排名':>4} {'策略':^14} {'容差':>6} {'均线':>6} {'信号':>8} {'达标':>8} {'达标率':>8}")
    print(f"  {'-'*55}")
    for ri, r in enumerate(results, 1):
        ma_tag = "MA_ok" if r['ma'] else "MA_no"
        print(f"  {ri:>4} {r['pool']:>10} ±{r['vt']*100:.0f}% {ma_tag:>6} "
              f"{r['sigs']:>6} {r['hits']:>6} {r['rate']:>6.1f}%")

    # 达标率最高组合的个股排行
    best_test = results[0]
    print(f"\n\n{'='*70}")
    print(f"  最优组合个股排行: {best_test['pool']} ±{best_test['vt']*100:.0f}% "
          f"{'MA多头' if best_test['ma'] else '无MA'}")
    print(f"  整体: 信号{best_test['sigs']} 达标+8%:{best_test['hits']}({best_test['rate']:.1f}%)")
    print("=" * 70)
    # 重新跑最优组合获取个股数据
    _, _, stock_stats = run_backtest(all_codes, best_test['vt'], best_test['ma'],
                                     1 if '池1' in best_test['pool'] else (2 if '池2' in best_test['pool'] else 3),
                                     TARGET_RETURN)
    ranked = sorted(stock_stats.items(), key=lambda x: x[1]['rate'], reverse=True)
    ranked = [s for s in ranked if s[1]['sigs'] >= 5]
    print(f"  {'代码':>12} {'信号':>6} {'达标':>6} {'达标率':>8} {'均收益':>8}")
    print(f"  {'-'*45}")
    for code, st in ranked[:20]:
        print(f"  {code:>12} {st['sigs']:>6} {st['hits']:>6} {st['rate']:>6.1f}%")

    print(f"\n总耗时: {(datetime.now()-t_start).total_seconds():.0f}s")


if __name__ == '__main__':
    main()
