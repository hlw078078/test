# -*- coding: utf-8 -*-
"""三池股票针对性回测 - 只测池内股票，T0→T1→T3链式逻辑"""
import sys, os, struct
from datetime import datetime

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


def check_pool1(idx, records, code_6d):
    """池1: 阴线 + T0→T1→T3 (T0=涨停日量)"""
    if records[idx]['close'] >= records[idx]['open']: return False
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


def check_pool3(idx, records, code_6d):
    """池3: 阴线 + T0→T1→T3 (T0=涨停前日量)"""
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
        if 1 - VOL_TOLERANCE <= t3_vol / t1_vol <= 1 + VOL_TOLERANCE:
            return True
    return False


def backtest_stock(full_code, prefix, code_6d, check_fn, pool_name):
    """对一只股票跑回测，返回信号列表"""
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
        if not check_fn(idx, records, code_6d): continue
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


def read_pool_stocks():
    """读取三个池子的股票列表"""
    blk_dir = os.path.join(TDX_PATH, "T0002", "blocknew")
    pool_map = {
        '涨停量阴线买入.blk': ('池1', 'check_pool1'),
        '涨停量阳K线买入.blk': ('池2', 'check_pool2'),
        '涨停前日量阴买入.blk': ('池3', 'check_pool3'),
    }
    pools = {}
    for fn, (pname, _) in pool_map.items():
        path = os.path.join(blk_dir, fn)
        if not os.path.exists(path):
            continue
        codes = []
        with open(path, 'r', encoding='gbk') as f:
            for line in f:
                line = line.strip()
                if len(line) >= 7:
                    market = line[0]
                    code_6d = line[1:7]
                    prefix = 'sh' if market == '1' else 'sz'
                    codes.append((f"{prefix}.{code_6d}", prefix, code_6d))
        pools[pname] = codes
    return pools


def main():
    print("=" * 70)
    print("  三池股票针对性回测 - T0→T1→T3链式逻辑")
    print(f"  回测范围: {START_DATE} ~ {END_DATE}")
    print(f"  目标: 次日最高价 ≥ +{TARGET_RETURN}%")
    print("=" * 70)

    pools = read_pool_stocks()
    check_fns = {'池1': check_pool1, '池2': check_pool2, '池3': check_pool3}

    for pname in ['池1', '池2', '池3']:
        codes = pools.get(pname, [])
        if not codes:
            print(f"\n  {pname}: 无股票")
            continue

        print(f"\n{'='*70}")
        print(f"  {pname} ({len(codes)}只)")
        print(f"{'='*70}")
        print(f"  {'代码':>12} {'名称':>8} {'信号':>5} {'达标+5%':>8} {'达标率':>8} {'均收益':>8}  {'最近信号'}")

        all_signals = []
        for full_code, prefix, code_6d in codes:
            sigs = backtest_stock(full_code, prefix, code_6d, check_fns[pname], pname)
            if sigs is None:
                print(f"  {full_code:>12} {'无数据':>8}")
                continue
            if not sigs:
                print(f"  {full_code:>12} {'无信号':>8}")
                continue

            total = len(sigs)
            hits = sum(1 for s in sigs if s['hit'])
            hit_rate = hits / total * 100
            avg_ret = sum(s['ret'] for s in sigs) / total
            recent_dates = ', '.join(s['date'][4:] for s in sigs[-3:])

            print(f"  {full_code:>12} {'':>8} {total:>5} {hits:>8} {hit_rate:>7.1f}% {avg_ret:>7.2f}%  {recent_dates}")

            all_signals.extend(sigs)

        if all_signals:
            total = len(all_signals)
            hits = sum(1 for s in all_signals if s['hit'])
            avg = sum(s['ret'] for s in all_signals) / total
            print(f"  {'─'*60}")
            print(f"  {'池合计':>12} {'':>8} {total:>5} {hits:>8} {hits/total*100:>7.1f}% {avg:>7.2f}%")

            # 收益分布
            buckets = [(0, 0), (0, 3), (3, 5), (5, 8), (8, 100)]
            labels = ["<0%", "0~3%", "3~5%", "5~8%", "≥8%"]
            counts = [0]*5
            for s in all_signals:
                for bi, (lo, hi) in enumerate(buckets):
                    if lo <= s['ret'] < hi: counts[bi] += 1; break
            print(f"  分布:", ', '.join(f"{l}:{c}" for l, c in zip(labels, counts)))

    print(f"\n{'='*70}")
    print("  回测完毕")
    print(f"{'='*70}")


if __name__ == '__main__':
    main()
