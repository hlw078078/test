# -*- coding: utf-8 -*-
"""
回测模式：涨停前一日量比在两次涨停间重复（15天内）
条件：L1涨停 → L1-1量比 ≈ L2-1量比 → L2涨停（15天内）
比较：L2-1日阳线/阴线买入的胜率差异
"""
import os, struct, sys, json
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
                          'low': lo/100, 'volume': int(vol), 'date': str(dt)})
    except:
        pass
    return r

def is_limit_up(close, prev_close, cp):
    if close <= 0 or prev_close <= 0: return False
    pct = (close - prev_close) / prev_close * 100
    return pct >= (18.5 if cp in ('30','68') else 9.3)

def get_vr(rec):
    n = len(rec)
    vr = []
    for i in range(n):
        if i >= 20:
            a20 = sum(rec[j]['volume'] for j in range(i-20, i)) / 20
            vr.append(rec[i]['volume'] / a20 if a20 > 0 else 1.0)
        else:
            vr.append(1.0)
    return vr

def main():
    start = datetime.now()
    print(f"{'='*70}")
    print(f"  涨停前日量比重复模式回测")
    print(f"  条件: L1涨停→L1-1量≈L2-1量(±25%)→L2涨停(15天内)")
    print(f"  买入点: L2前一日(L2-1) → 比较阳线/阴线胜率")
    print(f"{'='*70}")

    tdx_dirs = {
        'sh': os.path.join(TDX_PATH, 'vipdoc', 'sh', 'lday'),
        'sz': os.path.join(TDX_PATH, 'vipdoc', 'sz', 'lday'),
    }

    total_stocks = 0
    all_matches = []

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
            if len(rec) < 120: continue
            cp = code[:2]
            vr = get_vr(rec)
            n = len(rec)

            # 所有涨停日
            limit_days = [i for i in range(1, n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]

            for li in range(len(limit_days)):
                l1 = limit_days[li]
                # L1-1必须存在
                if l1 < 1: continue
                l1_prev = l1 - 1
                l1_prev_vr = vr[l1_prev]

                # 寻找后续15天内的涨停
                for lj in range(li + 1, len(limit_days)):
                    l2 = limit_days[lj]
                    gap = l2 - l1
                    if gap > 15: break  # 15天以内
                    if l2 < 1: continue
                    l2_prev = l2 - 1
                    l2_prev_vr = vr[l2_prev]

                    # L1-1量比 ≈ L2-1量比（偏差±25%）
                    if abs(l2_prev_vr - l1_prev_vr) / max(l1_prev_vr, 0.01) > 0.25:
                        continue

                    # L2-1日K线形态
                    l2_prev_open = rec[l2_prev]['open']
                    l2_prev_close = rec[l2_prev]['close']
                    is_yang = l2_prev_close > l2_prev_open
                    is_yin = l2_prev_close < l2_prev_open

                    # L2后5天是否有涨停（连续涨停）
                    l2_after_limits = [d for d in limit_days if d > l2 and d <= l2 + 5]
                    l2_after_limits_10 = [d for d in limit_days if d > l2 and d <= l2 + 10]

                    # L2-1买入到L2+5的涨幅
                    close_buy = rec[l2_prev]['close']
                    close_l2 = rec[l2]['close']
                    close_l2plus5 = rec[min(l2+5, n-1)]['close'] if l2+5 < n else None
                    close_l2plus10 = rec[min(l2+10, n-1)]['close'] if l2+10 < n else None

                    ret_l2 = (close_l2 - close_buy) / close_buy * 100 if close_buy > 0 else 0
                    ret_5d = (close_l2plus5 - close_buy) / close_buy * 100 if close_l2plus5 and close_buy > 0 else None
                    ret_10d = (close_l2plus10 - close_buy) / close_buy * 100 if close_l2plus10 and close_buy > 0 else None

                    all_matches.append({
                        'code': code, 'prefix': prefix,
                        'l1_idx': l1, 'l2_idx': l2, 'gap': gap,
                        'l1_prev_vr': round(l1_prev_vr, 2),
                        'l2_prev_vr': round(l2_prev_vr, 2),
                        'l2_prev_yang': is_yang,
                        'l2_prev_yin': is_yin,
                        'l2_prev_open': l2_prev_open,
                        'l2_prev_close': l2_prev_close,
                        'l2_close': close_l2,
                        'l2_after_5d': len(l2_after_limits),
                        'l2_after_10d': len(l2_after_limits_10),
                        'ret_to_l2': round(ret_l2, 2),
                        'ret_5d': round(ret_5d, 2) if ret_5d is not None else None,
                        'ret_10d': round(ret_10d, 2) if ret_10d is not None else None,
                        'date_l2_prev': rec[l2_prev]['date'],
                    })

            total_stocks += 1
            if total_stocks % 1000 == 0:
                print(f"  扫描: {total_stocks}只 | 匹配模式: {len(all_matches)}次")

    print(f"  扫描完成: {total_stocks}只 | 匹配模式: {len(all_matches)}次")

    if not all_matches:
        print("\n  无匹配模式")
        return

    total = len(all_matches)

    # ===== 整体统计 =====
    yang = [m for m in all_matches if m['l2_prev_yang']]
    yin = [m for m in all_matches if m['l2_prev_yin']]
    ping = [m for m in all_matches if not m['l2_prev_yang'] and not m['l2_prev_yin']]

    print(f"\n{'='*70}")
    print(f"  一、整体统计")
    print(f"{'='*70}")
    print(f"  总匹配次数: {total}")
    print(f"  L2-1阳线: {len(yang)}次 ({len(yang)/total*100:.1f}%)")
    print(f"  L2-1阴线: {len(yin)}次 ({len(yin)/total*100:.1f}%)")
    print(f"  L2-1平盘: {len(ping)}次 ({len(ping)/total*100:.1f}%)")
    print(f"  平均L1→L2间隔: {sum(m['gap'] for m in all_matches)/total:.1f}天")

    # ===== 核心：阳线 vs 阴线 L2涨停日表现 =====
    print(f"\n{'='*70}")
    print(f"  二、阳线 vs 阴线 → L2涨停日表现")
    print(f"{'='*70}")

    for label, grp in [('阳线(L2-1收涨)', yang), ('阴线(L2-1收跌)', yin)]:
        if not grp: continue
        cnt = len(grp)

        # L2当天涨幅
        avg_ret_l2 = sum(m['ret_to_l2'] for m in grp) / cnt

        # L2后连板
        multi_2 = sum(1 for m in grp if m['l2_after_5d'] >= 1)  # 至少再1板
        multi_3 = sum(1 for m in grp if m['l2_after_5d'] >= 2)  # 至少再2板

        # L2-1买入→L2+5涨幅
        rets_5d = [m['ret_5d'] for m in grp if m['ret_5d'] is not None]
        rets_10d = [m['ret_10d'] for m in grp if m['ret_10d'] is not None]

        avg_5d = sum(rets_5d)/len(rets_5d) if rets_5d else 0
        avg_10d = sum(rets_10d)/len(rets_10d) if rets_10d else 0
        win_5d = sum(1 for r in rets_5d if r > 0)
        win_10d = sum(1 for r in rets_10d if r > 0)

        print(f"\n  {label}: {cnt}次")
        print(f"  L2当天平均涨幅: {avg_ret_l2:.2f}%")
        print(f"  L2后5天连板: {multi_2}次({multi_2/cnt*100:.1f}%) | 再2板: {multi_3}次({multi_3/cnt*100:.1f}%)")

        if rets_5d:
            print(f"  L2-1买入→L2+5: 平均{avg_5d:.2f}% 胜率{win_5d}/{len(rets_5d)}={win_5d/len(rets_5d)*100:.1f}%")
        if rets_10d:
            print(f"  L2-1买入→L2+10: 平均{avg_10d:.2f}% 胜率{win_10d}/{len(rets_10d)}={win_10d/len(rets_10d)*100:.1f}%")

        # 盈亏比
        wins = [r for r in rets_5d if r > 0]
        losses = [r for r in rets_5d if r < 0]
        if wins and losses:
            avg_win = sum(wins)/len(wins)
            avg_loss = abs(sum(losses)/len(losses))
            print(f"  盈亏比(L2+5): {avg_win/avg_loss:.2f} (平均赢{avg_win:.2f}% / 平均亏-{avg_loss:.2f}%)")

    # ===== 按间隔天数分档 =====
    print(f"\n{'='*70}")
    print(f"  三、按L1→L2间隔分档")
    print(f"{'='*70}")
    for lo, hi, label in [(1, 3, '1-3天'), (4, 7, '4-7天'), (8, 11, '8-11天'), (12, 15, '12-15天')]:
        subset = [m for m in all_matches if lo <= m['gap'] <= hi]
        if not subset: continue
        yang_s = [m for m in subset if m['l2_prev_yang']]
        yin_s = [m for m in subset if m['l2_prev_yin']]
        rets = [m['ret_5d'] for m in subset if m['ret_5d'] is not None]
        avg_r = sum(rets)/len(rets) if rets else 0
        win = sum(1 for r in rets if r > 0)
        print(f"  间隔{label}: {len(subset)}次 阳线{len(yang_s)}阴线{len(yin_s)} | L2-1买入+5日平均{avg_r:.2f}% 胜率{win}/{len(rets)}={win/len(rets)*100:.1f}%")

    # ===== 按量比重复精度分档 =====
    print(f"\n{'='*70}")
    print(f"  四、按量比匹配精度分档")
    print(f"{'='*70}")
    for lo, hi, label in [(0, 0.05, '±5%以内'), (0.05, 0.10, '±5%~10%'), (0.10, 0.18, '±10%~18%'), (0.18, 0.26, '±18%~25%')]:
        subset = [m for m in all_matches if lo < abs(m['l2_prev_vr']-m['l1_prev_vr'])/max(m['l1_prev_vr'],0.01) <= hi]
        if not subset: continue
        yang_s = [m for m in subset if m['l2_prev_yang']]
        yin_s = [m for m in subset if m['l2_prev_yin']]
        rets = [m['ret_5d'] for m in subset if m['ret_5d'] is not None]
        avg_r = sum(rets)/len(rets) if rets else 0
        win = sum(1 for r in rets if r > 0)
        print(f"  精度{label}: {len(subset)}次 阳线{len(yang_s)}阴线{len(yin_s)} | L2-1买入+5日平均{avg_r:.2f}% 胜率{win}/{len(rets)}={win/len(rets)*100:.1f}%")

    # ===== L2-1成交量绝对值分档 =====
    print(f"\n{'='*70}")
    print(f"  五、按L2-1量比分档")
    print(f"{'='*70}")
    for lo, hi, label in [(0, 0.5, '<0.5x(极低量)'), (0.5, 1.0, '0.5~1.0x(缩量)'), (1.0, 2.0, '1.0~2.0x(均量)'), (2.0, 10, '2.0x+(放量)')]:
        subset = [m for m in all_matches if lo < m['l2_prev_vr'] <= hi]
        if not subset: continue
        yang_s = [m for m in subset if m['l2_prev_yang']]
        yin_s = [m for m in subset if m['l2_prev_yin']]
        rets = [m['ret_5d'] for m in subset if m['ret_5d'] is not None]
        avg_r = sum(rets)/len(rets) if rets else 0
        win = sum(1 for r in rets if r > 0)
        multi = sum(1 for m in subset if m['l2_after_5d'] >= 1)
        print(f"  L2-1量比{label}: {len(subset)}次 阳线{len(yang_s)}阴线{len(yin_s)} | 连板{multi}次({multi/len(subset)*100:.1f}%) | +5日平均{avg_r:.2f}% 胜率{win}/{len(rets)}={win/len(rets)*100:.1f}%")

    # ===== 涨幅分布 =====
    print(f"\n{'='*70}")
    print(f"  六、L2-1买入→L2+5日涨幅分布")
    print(f"{'='*70}")
    all_rets_5d = [m['ret_5d'] for m in all_matches if m['ret_5d'] is not None]
    if all_rets_5d:
        bands = [(-999, -10, '亏>10%'), (-10, -3, '亏3~10%'), (-3, 0, '微亏0~3%'),
                 (0, 3, '微盈0~3%'), (3, 10, '盈3~10%'), (10, 20, '盈10~20%'), (20, 999, '盈>20%')]
        for lo, hi, label in bands:
            cnt = sum(1 for r in all_rets_5d if lo < r <= hi)
            if cnt:
                print(f"    {label}: {cnt}次({cnt/len(all_rets_5d)*100:.1f}%)")

    # ===== 按板块汇总（只展示出现最多的板块）=====
    print(f"\n{'='*70}")
    print(f"  七、个股出现次数排行")
    print(f"{'='*70}")
    stock_cnt = {}
    for m in all_matches:
        k = m['code']
        if k not in stock_cnt:
            stock_cnt[k] = {'count': 0, 'yang': 0, 'yin': 0, 'rets': []}
        stock_cnt[k]['count'] += 1
        if m['l2_prev_yang']: stock_cnt[k]['yang'] += 1
        if m['l2_prev_yin']: stock_cnt[k]['yin'] += 1
        if m['ret_5d'] is not None:
            stock_cnt[k]['rets'].append(m['ret_5d'])
    top_stocks = sorted(stock_cnt.items(), key=lambda x: x[1]['count'], reverse=True)[:20]
    for code, info in top_stocks:
        avg_r = sum(info['rets'])/len(info['rets']) if info['rets'] else 0
        print(f"    {code}: {info['count']}次 阳线{info['yang']}阴线{info['yin']} | 平均+5日{avg_r:.2f}%")

    elapsed = (datetime.now() - start).total_seconds()
    print(f"\n{'='*70}")
    print(f"  回测完成 | 耗时{elapsed:.0f}s | 扫描{total_stocks}只 | 匹配{total}次")
    print(f"{'='*70}")

    # 保存
    result = {
        'total_matches': total,
        'yang_count': len(yang), 'yin_count': len(yin),
        'yang_pct': round(len(yang)/total*100, 1) if total else 0,
        'yin_pct': round(len(yin)/total*100, 1) if total else 0,
        'avg_gap': round(sum(m['gap'] for m in all_matches)/total, 1) if total else 0,
        'avg_ret_5d': round(sum(m['ret_5d'] for m in all_matches if m['ret_5d'] is not None)/len([m for m in all_matches if m['ret_5d'] is not None]), 2) if any(m['ret_5d'] is not None for m in all_matches) else 0,
        'timestamp': datetime.now().isoformat(),
    }
    json.dump(result, open(r'C:\Users\Administrator\backtest_vol_repeat_result.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f"  结果已保存到 backtest_vol_repeat_result.json")


if __name__ == '__main__':
    main()
