# -*- coding: utf-8 -*-
"""
T0-T3成交量复制模式 - 全A股历史回测
回测T0涨停→T1量同→缩量→T3量复现→T3后是否连续涨停
"""
import os, struct, json, sys
from datetime import datetime

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

TDX_PATH = r"C:\new_tdx"


def read_day(fpath):
    r = []
    try:
        with open(fpath, 'rb') as f:
            while True:
                d = f.read(32)
                if len(d) < 32: break
                (dt, op, hi, lo, cl, amt, vol, _) = struct.unpack('iiiiifii', d)
                r.append({'close': cl/100, 'open': op/100, 'high': hi/100,
                          'low': lo/100, 'volume': int(vol), 'amount': amt,
                          'date': str(dt)})
    except:
        pass
    return r


def is_limit_up(close, prev_close, cp):
    if close <= 0 or prev_close <= 0: return False
    pct = (close - prev_close) / prev_close * 100
    return pct >= (18.5 if cp in ('30','68') else 9.3)


def get_vol_ratios(rec):
    """计算每日量比（vs 20日均量）"""
    n = len(rec)
    ratios = []
    for i in range(n):
        if i >= 20:
            a20 = sum(rec[j]['volume'] for j in range(i-20, i)) / 20
            ratios.append(rec[i]['volume'] / a20 if a20 > 0 else 1.0)
        else:
            ratios.append(1.0)
    return ratios


def find_t0t3_patterns(rec, cp):
    """
    扫描所有历史T0-T3模式，返回每次出现的(T3_idx, info)
    这版放宽条件更完整地捕捉模式
    """
    n = len(rec)
    if n < 90: return []

    vr = get_vol_ratios(rec)
    limit_days = [i for i in range(1, n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]

    patterns = []

    # 遍历每个涨停作为T0
    for t0 in limit_days:
        t0_vr = vr[t0]
        if t0_vr < 0.5 or t0_vr > 5:
            continue

        # T1: 涨停次日，量比接近T0（偏差<=30%）
        t1 = t0 + 1
        if t1 >= n: continue
        t1_vr = vr[t1]
        if abs(t1_vr - t0_vr) / max(t0_vr, 0.01) > 0.30:
            continue

        # T1→T3之间寻找T3
        found = None
        for t3 in range(t1 + 3, min(n, t0 + 45)):
            t3_vr = vr[t3]

            # T3量比匹配T0（偏差<=30%）
            if abs(t3_vr - t0_vr) / max(t0_vr, 0.01) > 0.30:
                continue

            # 中间必须有缩量（至少一天量比 < T0的80%）
            mid = vr[t1+1:t3]
            if not mid: continue
            min_mid = min(mid)
            if min_mid >= t0_vr * 0.80:
                continue

            # T3后5天内是否有涨停
            limit_after = [d for d in limit_days if d > t3 and d <= t3 + 5]
            found = (t3, {
                't0': t0, 't1': t1, 't3': t3,
                't0_vr': round(t0_vr, 2),
                't1_vr': round(t1_vr, 2),
                't3_vr': round(t3_vr, 2),
                'min_vr': round(min_mid, 2),
                'limit_before': len([d for d in limit_days if d < t0]),
                'limit_after_5d': len(limit_after),
                'limit_after_10d': len([d for d in limit_days if d > t3 and d <= t3 + 10]),
                'close_t0': round(rec[t0]['close'], 2),
                'close_t3': round(rec[t3]['close'], 2),
                'close_t3plus5': round(rec[min(t3+5, n-1)]['close'], 2) if t3+5 < n else None,
                'close_t3plus10': round(rec[min(t3+10, n-1)]['close'], 2) if t3+10 < n else None,
            })
            break  # 每个T0只取最近一次T3

        if found:
            patterns.append(found[1])

    return patterns


def main():
    start = datetime.now()
    print(f"{'='*70}")
    print(f"  T0-T3成交量复制模式 - 全A股历史回测")
    print(f"  条件: T0涨停(量0.5~5x)→T1量同(+/-30%)→缩量(<-80%)→T3量再现→T3后5d涨停")
    print(f"{'='*70}")

    tdx_dirs = {
        'sh': os.path.join(TDX_PATH, 'vipdoc', 'sh', 'lday'),
        'sz': os.path.join(TDX_PATH, 'vipdoc', 'sz', 'lday'),
    }

    # 统计
    all_patterns = []
    stock_count = 0
    scanned = 0

    for prefix, lday_dir in tdx_dirs.items():
        if not os.path.exists(lday_dir): continue
        for fname in os.listdir(lday_dir):
            if not fname.endswith('.day'): continue
            code = fname.replace('.day', '').replace(prefix, '')
            if len(code) != 6 or not code.isdigit(): continue
            if code.startswith('688'): continue
            if prefix == 'sh' and code[:3] not in ('600','601','603','605'): continue
            if prefix == 'sz' and code[:3] not in ('000','001','002','003','300'): continue

            fpath = os.path.join(lday_dir, fname)
            rec = read_day(fpath)
            if len(rec) < 120: continue  # 至少120天数据做回测

            cp = code[:2]
            pats = find_t0t3_patterns(rec, cp)
            for p in pats:
                p['code'] = code
                all_patterns.append(p)

            stock_count += 1
            scanned += 1
            if scanned % 1000 == 0:
                print(f"  扫描: {scanned}只 | 模式数: {len(all_patterns)}")

    print(f"  扫描完成: {stock_count}只 | 有效模式: {len(all_patterns)}次")

    if not all_patterns:
        print("\n  历史中无T0-T3模式")
        return

    # ---- 分析 ----
    # 1) 整体胜率
    total = len(all_patterns)
    has_zt_5d = sum(1 for p in all_patterns if p['limit_after_5d'] > 0)
    has_zt_10d = sum(1 for p in all_patterns if p['limit_after_10d'] > 0)
    multi_zt_5d = sum(1 for p in all_patterns if p['limit_after_5d'] >= 2)
    multi_zt_10d = sum(1 for p in all_patterns if p['limit_after_10d'] >= 2)

    print(f"\n{'='*70}")
    print(f"  一、整体胜率统计")
    print(f"{'='*70}")
    print(f"  总模式次数: {total}")
    print(f"  T3后5天内涨停: {has_zt_5d}次 ({has_zt_5d/total*100:.1f}%)")
    print(f"  T3后10天内涨停: {has_zt_10d}次 ({has_zt_10d/total*100:.1f}%)")
    print(f"  T3后5天内连板(≥2次): {multi_zt_5d}次 ({multi_zt_5d/total*100:.1f}%)")
    print(f"  T3后10天内连板(≥2次): {multi_zt_10d}次 ({multi_zt_10d/total*100:.1f}%)")

    # 2) 按缩量深度分档
    print(f"\n{'='*70}")
    print(f"  二、按缩量深度分档（T1→T3之间最低量比 / T0量比）")
    print(f"{'='*70}")
    bands = [
        ('<30% (极度缩量)', 0, 0.3),
        ('30%~50%', 0.3, 0.5),
        ('50%~70%', 0.5, 0.7),
        ('70%~80%', 0.7, 0.8),
    ]
    for label, lo, hi in bands:
        subset = [p for p in all_patterns if lo < p['min_vr']/max(p['t0_vr'],0.01) <= hi]
        if not subset: continue
        win = sum(1 for p in subset if p['limit_after_5d'] > 0)
        multi = sum(1 for p in subset if p['limit_after_5d'] >= 2)
        print(f"  缩量{label}: {len(subset)}次 涨停{win}次({win/len(subset)*100:.1f}%) 连板{multi}次({multi/len(subset)*100:.1f}%)")

    # 3) 按涨停基因分档
    print(f"\n{'='*70}")
    print(f"  三、按历史涨停基因分档（T0之前涨停次数）")
    print(f"{'='*70}")
    for label, lo, hi in [('0-5次(弱势)', 0, 5), ('6-15次(中等)', 6, 15), ('16-30次(强势)', 16, 30), ('30次+(妖股)', 31, 999)]:
        subset = [p for p in all_patterns if lo <= p['limit_before'] <= hi]
        if not subset: continue
        win = sum(1 for p in subset if p['limit_after_5d'] > 0)
        avg_ret = []
        for p in subset:
            if p['close_t3plus5']:
                r = (p['close_t3plus5'] - p['close_t3']) / p['close_t3'] * 100
                avg_ret.append(r)
        avg_r = sum(avg_ret)/len(avg_ret) if avg_ret else 0
        print(f"  {label}: {len(subset)}次 涨停{win}次({win/len(subset)*100:.1f}%) 平均T3后5日涨幅{avg_r:.1f}%")

    # 4) 盈利分布
    print(f"\n{'='*70}")
    print(f"  四、T3后5日涨幅分布")
    print(f"{'='*70}")
    returns = []
    avg_ret = 0
    win_trades = 0
    for p in all_patterns:
        if p['close_t3plus5']:
            r = (p['close_t3plus5'] - p['close_t3']) / p['close_t3'] * 100
            returns.append(r)
    if returns:
        win_trades = sum(1 for r in returns if r > 0)
        loss_trades = sum(1 for r in returns if r < 0)
        avg_ret = sum(returns)/len(returns)
        max_ret = max(returns)
        min_ret = min(returns)
        print(f"  平均涨幅: {avg_ret:.2f}%")
        print(f"  盈利交易: {win_trades}/{len(returns)} ({win_trades/len(returns)*100:.1f}%)")
        print(f"  亏损交易: {loss_trades}/{len(returns)} ({loss_trades/len(returns)*100:.1f}%)")
        print(f"  最大涨幅: +{max_ret:.1f}%")
        print(f"  最大亏损: {min_ret:.1f}%")

        # 盈亏比
        avg_win = sum(r for r in returns if r > 0) / win_trades if win_trades > 0 else 0
        avg_loss = abs(sum(r for r in returns if r < 0) / loss_trades) if loss_trades > 0 else 0
        if avg_loss > 0:
            print(f"  平均盈利: +{avg_win:.2f}% | 平均亏损: -{avg_loss:.2f}% | 盈亏比: {avg_win/avg_loss:.2f}")

    elapsed = (datetime.now() - start).total_seconds()
    print(f"\n{'='*70}")
    print(f"  回测完成 | 耗时 {elapsed:.0f}s | 扫描{stock_count}只 | 模式{total}次")
    print(f"{'='*70}")

    # ---- 保存结果 ----
    result = {
        'total_patterns': total,
        'win_5d_rate': round(has_zt_5d/total*100, 1) if total > 0 else 0,
        'win_10d_rate': round(has_zt_10d/total*100, 1) if total > 0 else 0,
        'multi_zt_5d': round(multi_zt_5d/total*100, 1) if total > 0 else 0,
        'avg_return_5d': round(avg_ret, 2) if returns else 0,
        'win_trades': win_trades if returns else 0,
        'total_trades': len(returns) if returns else 0,
        'timestamp': datetime.now().isoformat(),
    }
    json.dump(result, open(r'C:\Users\Administrator\backtest_t0t3_result.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f"\n  结果已保存到 backtest_t0t3_result.json")


if __name__ == '__main__':
    main()
