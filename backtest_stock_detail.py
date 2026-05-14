# -*- coding: utf-8 -*-
"""
针对盛新锂能(002240)和维科技术(600152)的T0-T3模式详细回测
分析T3阳线/阴线买入的胜率差异
"""
import os, struct, sys
from datetime import datetime

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

TDX_PATH = r"C:\new_tdx"

TARGETS = [
    ('002240', 'sz', '盛新锂能'),
    ('600152', 'sh', '维科技术'),
]

def read_day(fpath):
    r = []
    try:
        with open(fpath, 'rb') as f:
            while True:
                d = f.read(32)
                if len(d) < 32: break
                (dt, op, hi, lo, cl, amt, vol, _) = struct.unpack('iiiiifii', d)
                r.append({'close': cl/100, 'open': op/100, 'high': hi/100,
                          'low': lo/100, 'volume': int(vol), 'date': str(dt)})
    except:
        pass
    return r

def is_limit_up(close, prev_close, cp):
    if close <= 0 or prev_close <= 0: return False
    pct = (close - prev_close) / prev_close * 100
    return pct >= (18.5 if cp in ('30','68') else 9.3)

def analyze_stock(code, prefix, name):
    fpath = os.path.join(TDX_PATH, 'vipdoc', prefix, 'lday', f"{prefix}{code}.day")
    rec = read_day(fpath)
    if len(rec) < 90:
        print(f"  {code} {name}: 数据不足({len(rec)}天)")
        return

    n = len(rec)
    cp = code[:2]

    # 量比
    vr = []
    for i in range(n):
        if i >= 20:
            a20 = sum(rec[j]['volume'] for j in range(i-20, i)) / 20
            vr.append(rec[i]['volume'] / a20 if a20 > 0 else 1.0)
        else:
            vr.append(1.0)

    limit_days = [i for i in range(1, n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]

    patterns = []
    for t0 in limit_days:
        t0_vr = vr[t0]
        if t0_vr < 0.5 or t0_vr > 5: continue
        t1 = t0 + 1
        if t1 >= n: continue
        if abs(vr[t1] - t0_vr) / max(t0_vr, 0.01) > 0.30: continue
        for t3 in range(t1 + 3, min(n, t0 + 45)):
            if abs(vr[t3] - t0_vr) / max(t0_vr, 0.01) > 0.30: continue
            mid = vr[t1+1:t3]
            if not mid: continue
            if min(mid) >= t0_vr * 0.80: continue
            limit_after = [d for d in limit_days if d > t3 and d <= t3 + 5]
            patterns.append({
                't0': t0, 't1': t1, 't3': t3,
                't0_vr': t0_vr, 't3_vr': vr[t3], 'min_mid': min(mid),
                't3_open': rec[t3]['open'], 't3_close': rec[t3]['close'],
                't3_yang': rec[t3]['close'] > rec[t3]['open'],  # 阳线=收盘>开盘
                'limit_after_5d': len(limit_after),
                'close_t3plus5': rec[min(t3+5, n-1)]['close'] if t3+5 < n else None,
                'close_t3': rec[t3]['close'],
                't3plus1_close': rec[t3+1]['close'] if t3+1 < n else None,
                't3plus1_open': rec[t3+1]['open'] if t3+1 < n else None,
            })
            break

    if not patterns:
        print(f"  {code} {name}: 无T0-T3模式")
        return

    total = len(patterns)
    win_5d = sum(1 for p in patterns if p['limit_after_5d'] > 0)
    multi_5d = sum(1 for p in patterns if p['limit_after_5d'] >= 2)

    # 阳线/阴线分组
    yang = [p for p in patterns if p['t3_yang']]
    yin = [p for p in patterns if not p['t3_yang']]

    print(f"\n{'='*66}")
    print(f"  {code} {name}  |  总涨停{len(limit_days)}次 | T0-T3模式{total}次")
    print(f"{'='*66}")
    print(f"  整体: T3后5天涨停{win_5d}次 ({win_5d/total*100:.1f}%) | 连板{multi_5d}次 ({multi_5d/total*100:.1f}%)")

    # === 阳线 vs 阴线 ===
    print(f"\n  【T3形态 vs 胜率】")
    for label, group in [('阳线(T3收涨)', yang), ('阴线(T3收跌)', yin)]:
        if not group:
            print(f"    {label}: 无数据")
            continue
        gw = sum(1 for p in group if p['limit_after_5d'] > 0)
        gm = sum(1 for p in group if p['limit_after_5d'] >= 2)
        returns = []
        for p in group:
            if p['close_t3plus5']:
                r = (p['close_t3plus5'] - p['close_t3']) / p['close_t3'] * 100
                returns.append(r)
        avg_r = sum(returns)/len(returns) if returns else 0
        win_trades = sum(1 for r in returns if r > 0)
        print(f"    {label}: {len(group)}次 涨停{gw}次({gw/len(group)*100:.1f}%) 连板{gm}次({gm/len(group)*100:.1f}%)")
        print(f"           平均T3后5日涨幅{avg_r:.2f}% | 胜率{win_trades/len(returns)*100:.1f}%" if returns else "")

    # === T3次日开盘买入 vs T3收盘买入 ===
    print(f"\n  【买入时机对比（T3后次日开盘买入 vs T3收盘买入）】")
    for label, group in [('阳线T3', yang), ('阴线T3', yin)]:
        if not group: continue
        # 收盘买入
        close_buy_win = 0
        open_buy_win = 0
        close_returns = []
        open_returns = []
        for p in group:
            if p['close_t3plus5']:
                cr = (p['close_t3plus5'] - p['close_t3']) / p['close_t3'] * 100
                close_returns.append(cr)
                if cr > 0: close_buy_win += 1
            if p['t3plus1_close'] and p['t3plus1_open']:
                # 次日开盘买入，T3+5日收盘卖出
                # 用T3+1开盘价买入，T3+5收盘价卖出
                # 简化：用T3+1到T3+5的涨幅
                pass

        avg_cr = sum(close_returns)/len(close_returns) if close_returns else 0
        print(f"    {label}收盘买入: 平均涨幅{avg_cr:.2f}% | 胜率{close_buy_win/len(close_returns)*100:.1f}%")
        # 开盘买入：T3+1开盘买入，T3+5收盘卖出
        open_ret_list = []
        for p in group:
            if p['t3plus1_open'] and p['close_t3plus5'] and p['t3plus1_open'] > 0:
                r = (p['close_t3plus5'] - p['t3plus1_open']) / p['t3plus1_open'] * 100
                open_ret_list.append(r)
        if open_ret_list:
            avg_or = sum(open_ret_list)/len(open_ret_list)
            ow = sum(1 for r in open_ret_list if r > 0)
            print(f"           次日开盘买入: 平均涨幅{avg_or:.2f}% | 胜率{ow/len(open_ret_list)*100:.1f}%")

    # === T3次日涨跌 ===
    print(f"\n  【T3次日(T3+1)表现】")
    for label, group in [('阳线T3', yang), ('阴线T3', yin)]:
        if not group: continue
        up = sum(1 for p in group if p['t3plus1_close'] and p['t3plus1_close'] > p['t3_close'])
        dn = sum(1 for p in group if p['t3plus1_close'] and p['t3plus1_close'] < p['t3_close'])
        print(f"    {label}后次日: 上涨{up}次({up/len(group)*100:.1f}%) 下跌{dn}次({dn/len(group)*100:.1f}%)")

    # === 按年份趋势 ===
    print(f"\n  【近年趋势】")
    for year in range(2022, 2027):
        year_pats = [p for p in patterns if int(rec[p['t3']]['date'][:4]) == year]
        if not year_pats: continue
        yw = sum(1 for p in year_pats if p['limit_after_5d'] > 0)
        print(f"    {year}年: {len(year_pats)}次 T3后涨停{yw}次({yw/len(year_pats)*100:.1f}%)")


for code, prefix, name in TARGETS:
    analyze_stock(code, prefix, name)
    print()
