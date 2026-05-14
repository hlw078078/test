# -*- coding: utf-8 -*-
"""
个股维度回测 - T0→T1→T3链式逻辑逐股分析
对每只股票统计: 信号次数, 次日最高价达+5%次数/概率, 平均收益
输出: 达标率最高的个股排行 + 当前推荐股的具体历史
"""
import sys, os, struct, json
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daily_stock_pick import read_day_file, get_all_stock_codes, STOCK_GENE

TDX_PATH = r"C:\new_tdx"
LOOKBACK_DAYS = 15   # 涨停窗口（与实时选股一致）
VOL_TOLERANCE = 0.05
MIN_PRICE = 5
TARGET_RETURN = 5.0  # 目标次日最高涨幅%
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

def check_pool1(idx, records, code_6d=''):
    """池1: 阴线 + T0→T1→T3链式 (T3=idx, T0=涨停日)"""
    if records[idx]['close'] >= records[idx]['open']: return False
    t3_vol = records[idx]['volume']
    if t3_vol <= 0: return False
    start = max(1, idx - LOOKBACK_DAYS)
    for t0 in range(idx - 1, start - 1, -1):
        if not is_zt(records, t0, code_6d): continue
        t0_vol = records[t0]['volume']
        if t0_vol <= 0: continue
        # 找T1: T0之后、idx之前，量≈T0±5%
        t1_vol = None
        for j in range(t0 + 1, idx):
            v = records[j]['volume']
            if v > 0 and 1 - VOL_TOLERANCE <= v / t0_vol <= 1 + VOL_TOLERANCE:
                t1_vol = v; break
        if t1_vol is None: continue
        if 1 - VOL_TOLERANCE <= t3_vol / t1_vol <= 1 + VOL_TOLERANCE: return True
    return False

def check_pool2(idx, records, code_6d=''):
    """池2: 阳线 + T0→T1→T3链式 (T3=idx, T0=涨停日)"""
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
        if 1 - VOL_TOLERANCE <= t3_vol / t1_vol <= 1 + VOL_TOLERANCE: return True
    return False

def check_pool3(idx, records, code_6d=''):
    """池3: 阴线 + T0→T1→T3链式 (T3=idx, T0=涨停前日量)"""
    if records[idx]['close'] >= records[idx]['open']: return False
    t3_vol = records[idx]['volume']
    if t3_vol <= 0: return False
    start = max(1, idx - LOOKBACK_DAYS)
    for zt_idx in range(idx - 1, start - 1, -1):
        if not is_zt(records, zt_idx, code_6d): continue
        if zt_idx < 1: continue
        t0_vol = records[zt_idx - 1]['volume']  # T0 = 涨停前日
        if t0_vol <= 0: continue
        t1_vol = None
        for j in range(zt_idx + 1, idx):
            v = records[j]['volume']
            if v > 0 and 1 - VOL_TOLERANCE <= v / t0_vol <= 1 + VOL_TOLERANCE:
                t1_vol = v; break
        if t1_vol is None: continue
        if 1 - VOL_TOLERANCE <= t3_vol / t1_vol <= 1 + VOL_TOLERANCE: return True
    return False

def backtest_stock(records, code_6d, check_fn):
    """对一只股票跑一个策略，返回信号列表"""
    n = len(records)
    signals = []
    for idx in range(1, n):
        date_str = str(records[idx]['date'])
        if date_str < START_DATE or date_str > END_DATE: continue
        if is_zt(records, idx, code_6d): continue
        if not check_fn(idx, records, code_6d): continue
        if idx + 1 >= n: continue
        entry = records[idx]['close']
        if entry <= 0: continue
        next_high = records[idx + 1]['high']
        if next_high <= 0: continue
        ret = (next_high - entry) / entry * 100
        signals.append({'date': date_str, 'entry': round(entry,2), 'next_high': round(next_high,2), 'ret': round(ret,2), 'hit': ret >= TARGET_RETURN})
    return signals

def fmt_stock_result(name, signals):
    total = len(signals)
    if total == 0: return None
    hits = sum(1 for s in signals if s['hit'])
    avg_ret = sum(s['ret'] for s in signals) / total
    return {'name': name, 'total': total, 'hits': hits, 'hit_rate': round(hits/total*100, 1), 'avg_ret': round(avg_ret, 2)}

def main():
    print("=" * 70)
    print("  个股维度三池策略回测")
    print(f"  范围: {START_DATE} ~ {END_DATE}  目标: 次日最高价≥+5%")
    print("=" * 70)

    all_codes = get_all_stock_codes()
    total = len(all_codes)
    t_start = datetime.now()

    # 按股票名索引
    name_map = {}
    for fc, p, c6 in all_codes:
        name_map[c6] = fc

    # {full_code: {池1信号列表, 池2信号列表, 池3信号列表}}
    results = {}
    checked = 0

    for i, (full_code, prefix, code_6d) in enumerate(all_codes, 1):
        if prefix == 'sh':
            fpath = os.path.join(TDX_PATH, "vipdoc", "sh", "lday", "sh%s.day" % code_6d)
        else:
            fpath = os.path.join(TDX_PATH, "vipdoc", "sz", "lday", "sz%s.day" % code_6d)
        if not os.path.exists(fpath): continue

        records = read_day_file(fpath)
        if len(records) < 60 or records[-1]['close'] < MIN_PRICE: continue

        checked += 1
        p1 = backtest_stock(records, code_6d, check_pool1)
        p2 = backtest_stock(records, code_6d, check_pool2)
        p3 = backtest_stock(records, code_6d, check_pool3)
        if p1 or p2 or p3:
            results[full_code] = {'code_6d': code_6d, 'p1': p1, 'p2': p2, 'p3': p3}

        if i % 1000 == 0 or i == total:
            elapsed = (datetime.now() - t_start).total_seconds()
            print(f"\r  进度: {i}/{total}  有信号股票: {len(results)}  耗时: {elapsed:.0f}s", end='', flush=True)

    elapsed = (datetime.now() - t_start).total_seconds()
    print(f"\n  扫描完成: {checked}只符合条件, {len(results)}只有信号记录\n")

    # ── 对每个池子生成排行 ──
    for pool_name, pool_key in [("池1: 涨停量阴线买入", 'p1'), ("池2: 涨停量阳K线买入", 'p2'), ("池3: 涨停前日量阴线买入", 'p3')]:
        rankings = []
        for fc, data in results.items():
            sigs = data[pool_key]
            if len(sigs) < 3: continue  # 至少3次信号才有统计意义
            r = fmt_stock_result(fc, sigs)
            if r: rankings.append(r)

        rankings.sort(key=lambda x: x['hit_rate'], reverse=True)

        print(f"\n{'='*70}")
        print(f"  {pool_name}")
        print(f"  有信号个股: {len(rankings)}只 (过滤<3次信号)")
        print(f"{'='*70}")
        print(f"  {'排名':>4} {'代码':>12} {'信号':>6} {'达标+5%':>8} {'达标率':>8} {'均收益':>8}")
        print(f"  {'-'*50}")

        # TOP 15
        top_n = min(15, len(rankings))
        for ri in range(top_n):
            r = rankings[ri]
            print(f"  {ri+1:>4} {r['name']:>12} {r['total']:>6} {r['hits']:>8} {r['hit_rate']:>7.1f}% {r['avg_ret']:>7.2f}%")

        # 底部15 (达标率最低)
        print(f"\n  --- 底部{min(15, len(rankings))} (达标率最低) ---")
        for ri in range(min(15, len(rankings))):
            r = rankings[-(ri+1)]
            print(f"  {len(rankings)-ri:>4} {r['name']:>12} {r['total']:>6} {r['hits']:>8} {r['hit_rate']:>7.1f}% {r['avg_ret']:>7.2f}%")

    # ── 今日推荐股票的历史表现 ──
    today_recommends = [
        ("sz.002921", "联诚精密"),
        ("sh.603127", "昭衍新药"),
        ("sh.688135", "利扬芯片"),
    ]

    print(f"\n\n{'='*70}")
    print(f"  今日推荐股票的历史信号表现")
    print(f"{'='*70}")
    for fc, cn in today_recommends:
        data = results.get(fc)
        if not data:
            print(f"\n  {fc} {cn}: 无历史信号记录")
            continue
        print(f"\n  >> {fc} {cn}")
        for pn, pk, pl in [("池1阴线量T0", 'p1', "阴线+量≈T0±5%"), ("池2阳线量T0", 'p2', "阳线+量≈T0±5%"), ("池3阴线量T0-1", 'p3', "阴线+量≈T0-1±5%")]:
            sigs = data[pk]
            if not sigs:
                print(f"    {pn}: 无信号")
                continue
            r = fmt_stock_result(f"{fc} ({cn})", sigs)
            if r:
                print(f"    {pn} ({pl}): {r['total']}次信号, {r['hits']}次达标({r['hit_rate']}%), 均收益{r['avg_ret']}%")
                # 最近3次信号
                recent = sorted(sigs, key=lambda x: x['date'], reverse=True)[:3]
                for s in recent:
                    marker = "★" if s['hit'] else " "
                    print(f"      {marker} {s['date']} 买入{s['entry']} 次日高{s['next_high']} 收益{s['ret']:+.2f}%")

    # ── 总结 ──
    print(f"\n\n{'='*70}")
    print(f"  总结")
    print(f"{'='*70}")
    print(f"  总耗时: {elapsed:.0f}s")
    print(f"  扫描股票: {total}只, 有信号: {len(results)}只")

    # 各池达标率最高的股票
    for pool_name, pool_key in [("池1涨停量阴线", 'p1'), ("池2涨停量阳线", 'p2'), ("池3前日量阴线", 'p3')]:
        best_stock = None
        best_rate = 0
        for fc, data in results.items():
            sigs = data[pool_key]
            if len(sigs) >= 5:
                hits = sum(1 for s in sigs if s['hit'])
                rate = hits / len(sigs) * 100
                if rate > best_rate:
                    best_rate = rate
                    best_stock = fc
        if best_stock:
            print(f"  {pool_name}达标率最高: {best_stock} ({best_rate:.1f}%)")


if __name__ == '__main__':
    main()
