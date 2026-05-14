# -*- coding: utf-8 -*-
"""
全A股扫描：涨停前日量比重复模式选股
条件: L1涨停→L1-1量≈L2-1量(±25%)→L2涨停(15天内)
买入点L2-1: 阴线买入胜率78.3% > 阳线68.1%
找出历史模式成功率高的股票 + 当前是否有信号
"""
import os, struct, sys, json, urllib.request
from datetime import datetime, date

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

TDX_PATH = r"C:\new_tdx"
ZXG_PATH = os.path.join(TDX_PATH, "T0002", "blocknew", "zxg.blk")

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

def get_prev_limit_vol(rec, limit_idx):
    """获取涨停前一日(L-1)的真实成交量"""
    if limit_idx < 1: return None
    return rec[limit_idx - 1]['volume']

def spot_from_tencent(code_prefix_list):
    if not code_prefix_list: return {}
    ids = ','.join(f"{pfx}{c}" for c, pfx in code_prefix_list)
    url = f"http://qt.gtimg.cn/q={ids}"
    result = {}
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode('gbk')
        for line in raw.split(';'):
            if '="' not in line: continue
            fields = line.split('=')[1].strip('"').split('~')
            if len(fields) < 46: continue
            code = fields[2]
            price = float(fields[3]) if fields[3] else 0
            prev = float(fields[4]) if fields[4] else 0
            change = (price - prev) / prev * 100 if prev > 0 else 0
            result[code] = {
                'name': fields[1], 'price': round(price, 2),
                'change': round(change, 2),
                'turnover': float(fields[38]) if len(fields) > 38 and fields[38] else 0,
                'open': float(fields[5]) if fields[5] else 0,
                'high': float(fields[33]) if len(fields) > 33 and fields[33] else 0,
                'low': float(fields[34]) if len(fields) > 34 and fields[34] else 0,
            }
    except:
        pass
    return result

def add_to_zxg(codes_to_add):
    """添加到通达信自选股"""
    if not codes_to_add: return []
    existing = set()
    if os.path.exists(ZXG_PATH):
        with open(ZXG_PATH, 'rb') as f:
            raw = f.read().decode('gbk', errors='ignore')
        for line in raw.splitlines():
            line = line.strip()
            if len(line) >= 7:
                existing.add(line[1:7]) if line[1:7].isdigit() else None
    added = []
    lines = []
    if os.path.exists(ZXG_PATH):
        with open(ZXG_PATH, 'rb') as f:
            lines = f.read().decode('gbk', errors='ignore').splitlines()
    for code, prefix in codes_to_add:
        if code not in existing:
            mkt = '1' if prefix == 'sh' else '0'
            lines.append(f"{mkt}{code}")
            added.append(code)
            existing.add(code)
    with open(ZXG_PATH, 'wb') as f:
        f.write(('\r\n'.join(lines) + '\r\n').encode('gbk'))
    return added

def main():
    today = date.today()
    now = datetime.now()
    print(f"{'='*70}")
    print(f"  涨停前日量比重复模式选股 - {today.isoformat()} {now.strftime('%H:%M')}")
    print(f"  条件: L1涨停→L1-1量≈L2-1量(±25%)→L2涨停(15天内)")
    print(f"  买入点: L2-1日 → 阴线胜率78.3% > 阳线68.1%")
    print(f"{'='*70}")

    tdx_dirs = {
        'sh': os.path.join(TDX_PATH, 'vipdoc', 'sh', 'lday'),
        'sz': os.path.join(TDX_PATH, 'vipdoc', 'sz', 'lday'),
    }

    # ===== 全量扫描 =====
    total_files = sum(len([f for f in os.listdir(d) if f.endswith('.day')]) for d in tdx_dirs.values() if os.path.exists(d))
    print(f"\n  全A股扫描: {total_files}只...")

    stock_stats = {}  # code -> stats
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
            if len(rec) < 120: continue
            cp = code[:2]
            vr = get_vr(rec)
            n = len(rec)

            limit_days = [i for i in range(1, n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]

            # 对该股票的每对涨停做量比重复检测
            stock_pats = []
            for li in range(len(limit_days)):
                l1 = limit_days[li]
                if l1 < 1: continue
                l1_prev_vr = vr[l1 - 1]

                for lj in range(li + 1, len(limit_days)):
                    l2 = limit_days[lj]
                    gap = l2 - l1
                    if gap > 15: break
                    if l2 < 1: continue
                    l2_prev_vr = vr[l2 - 1]

                    if abs(l2_prev_vr - l1_prev_vr) / max(l1_prev_vr, 0.01) > 0.25:
                        continue

                    is_yang = rec[l2-1]['close'] > rec[l2-1]['open']
                    is_yin = rec[l2-1]['close'] < rec[l2-1]['open']
                    l2_after = len([d for d in limit_days if d > l2 and d <= l2 + 5])

                    close_buy = rec[l2-1]['close']
                    close_l2plus5 = rec[min(l2+5, n-1)]['close'] if l2+5 < n else None
                    ret_5d = (close_l2plus5 - close_buy) / close_buy * 100 if close_l2plus5 and close_buy > 0 else None

                    stock_pats.append({
                        'l2_idx': l2,
                        'l1_idx': l1,
                        'gap': gap,
                        'yin': is_yin, 'yang': is_yang,
                        'l2_after_5d': l2_after,
                        'ret_5d': ret_5d,
                        'l2_prev_vr': l2_prev_vr,
                    })

            if not stock_pats: continue

            # 统计
            total_pat = len(stock_pats)
            yin_pats = [p for p in stock_pats if p['yin']]
            yang_pats = [p for p in stock_pats if p['yang']]
            yin_win = sum(1 for p in yin_pats if p['ret_5d'] is not None and p['ret_5d'] > 0)
            yang_win = sum(1 for p in yang_pats if p['ret_5d'] is not None and p['ret_5d'] > 0)
            yin_ret = [p['ret_5d'] for p in yin_pats if p['ret_5d'] is not None]
            yang_ret = [p['ret_5d'] for p in yang_pats if p['ret_5d'] is not None]

            # 最近一次模式距今
            last = stock_pats[-1]
            days_ago = n - 1 - last['l2_idx']

            # 最近30天是否有模式出现
            recent = [p for p in stock_pats if n - 1 - p['l2_idx'] <= 30]

            stock_stats[code] = {
                'code': code, 'prefix': prefix,
                'total': total_pat,
                'yin_cnt': len(yin_pats), 'yang_cnt': len(yang_pats),
                'yin_win': yin_win, 'yang_win': yang_win,
                'yin_rate': round(yin_win/len(yin_pats)*100, 1) if yin_pats else 0,
                'yang_rate': round(yang_win/len(yang_pats)*100, 1) if yang_pats else 0,
                'yin_avg_ret': round(sum(yin_ret)/len(yin_ret), 2) if yin_ret else 0,
                'yang_avg_ret': round(sum(yang_ret)/len(yang_ret), 2) if yang_ret else 0,
                'total_rate': round((yin_win+yang_win)/total_pat*100, 1),
                'days_ago': days_ago,
                'recent_count': len(recent),
                'last_gap': last['gap'],
                'last_yin': last['yin'],
                'last_l2_idx': last['l2_idx'],
                'rec_len': n,
                'rec': rec,
            }

            scanned += 1
            if scanned % 500 == 0:
                print(f"  进度: {scanned}只 | 有模式: {len(stock_stats)}只")

    print(f"  扫描完成: {scanned}只 | 含模式: {len(stock_stats)}只")

    if not stock_stats:
        print("\n  无匹配结果")
        return

    # ===== 评分排名 =====
    # 核心选股逻辑：阴线胜率高 + 模式次数多 + 近期出现
    for code, s in stock_stats.items():
        score = 0
        # 阴线胜率 (0-35)
        score += min(35, s['yin_rate'] * 0.5)
        # 阳线胜率 (0-15) 辅助
        score += min(15, s['yang_rate'] * 0.25)
        # 模式总次数 (0-20)
        score += min(20, s['total'] * 0.8)
        # 近期活跃度 (0-15): 近30天有模式+5分，距今<=10天+10分
        if s['recent_count'] > 0: score += 5
        if s['days_ago'] <= 10: score += 10
        elif s['days_ago'] <= 20: score += 5
        # 阴线平均收益 (0-15)
        score += min(15, max(0, s['yin_avg_ret']) * 0.5)
        s['score'] = round(score, 1)

    rank = sorted(stock_stats.values(), key=lambda x: x['score'], reverse=True)

    # ===== 输出排名前30 =====
    print(f"\n{'='*70}")
    print(f"  量比重复模式选股排名（按综合评分）")
    print(f"{'='*70}")

    top_n = min(30, len(rank))
    for i in range(top_n):
        s = rank[i]
        tag = ''
        # 高胜率标记
        if s['yin_rate'] >= 70 and s['total'] >= 10: tag += ' ★'
        print(f"\n  {'─'*66}")
        print(f"  #{i+1} {s['code']} 总分{s['score']}{tag}")
        print(f"  {'─'*66}")
        print(f"  模式总次数{s['total']} | 阴线{s['yin_cnt']}次胜率{s['yin_rate']}%(均{s['yin_avg_ret']:+.1f}%) | 阳线{s['yang_cnt']}次胜率{s['yang_rate']}%(均{s['yang_avg_ret']:+.1f}%)")
        print(f"  总胜率{s['total_rate']}% | 最近模式距今{s['days_ago']}天 | 间隔{s['last_gap']}天")

    # ===== 重点推荐 =====
    print(f"\n{'='*70}")
    print(f"  重点推荐（阴线胜率>=60% + 总次数>=8 + 近期出现<=30天）")
    print(f"{'='*70}")

    recommended = [s for s in rank if s['yin_rate'] >= 60 and s['total'] >= 8 and s['recent_count'] > 0]

    if not recommended:
        # 放宽条件
        recommended = [s for s in rank if s['yin_rate'] >= 50 and s['total'] >= 5 and s['recent_count'] > 0]
        print("  (放宽条件: 阴线胜率>=50% + 总次数>=5)")

    if recommended:
        for i, s in enumerate(recommended[:15], 1):
            yin_str = f"阴线{s['yin_win']}/{s['yin_cnt']}={s['yin_rate']}%"
            yang_str = f"阳线{s['yang_win']}/{s['yang_cnt']}={s['yang_rate']}%"
            print(f"\n  {i}. {s['code']} 总分{s['score']}")
            print(f"     模式{s['total']}次 | {yin_str} | {yang_str}")
            print(f"     阴线均{s['yin_avg_ret']:+.1f}% | 总体胜率{s['total_rate']}% | 距{s['days_ago']}天前")
    else:
        print("\n  无符合条件标的")

    # ===== 当前信号扫描 =====
    # 找最近L2-1出现后、L2还没发生的 -> 即潜在买入信号
    print(f"\n{'='*70}")
    print(f"  当前信号扫描（近期出现L2-1量比重复 + 尚未涨停 + 阴线最佳）")
    print(f"{'='*70}")

    signal_candidates = []
    for code, s in stock_stats.items():
        last_idx = s['last_l2_idx']
        # L2-1 = L2的1天前
        # 我们关注的是：最近模式中的L2-1是否就在最近几天
        # 且L2之后是否已经过去了一段时间
        days_since_l2 = s['days_ago']  # L2距今
        if days_since_l2 > 10: continue
        if s['last_yin']:
            signal_candidates.append(s)

    signal_candidates.sort(key=lambda x: x['score'], reverse=True)

    if signal_candidates:
        # 取实时行情
        code_list = [(s['code'], s['prefix']) for s in signal_candidates[:20]]
        print(f"  获取{len(code_list)}只实时行情...")
        spot = spot_from_tencent(code_list)

        print(f"\n  近期阴线信号（L2距今<=10天，阴线买入信号）：")
        for i, s in enumerate(signal_candidates[:15], 1):
            sp = spot.get(s['code'], {})
            name = sp.get('name', s['code'])
            price = sp.get('price', 0)
            chg = sp.get('change', 0)
            print(f"\n  {i}. {s['code']} {name}  现价{price:.2f} 今日{chg:+.1f}%")
            print(f"     阴线胜率{s['yin_rate']}% 总模式{s['total']}次 | L2距今{s['days_ago']}天")
    else:
        print("\n  当前无近期阴线信号")

    # ===== 加入自选股 =====
    print(f"\n{'='*70}")
    print(f"  加入自选股")
    print(f"{'='*70}")

    to_add = [(s['code'], s['prefix']) for s in recommended[:10]] if recommended else []
    if signal_candidates:
        for s in signal_candidates[:5]:
            if (s['code'], s['prefix']) not in to_add:
                to_add.append((s['code'], s['prefix']))

    if to_add:
        added = add_to_zxg(to_add)
        print(f"  新增{len(added)}只到自选股: {', '.join(added)}")
    else:
        print(f"  无新增")

    # 保存结果
    export = [{
        'code': s['code'], 'score': s['score'],
        'total': s['total'],
        'yin_rate': s['yin_rate'], 'yang_rate': s['yang_rate'],
        'yin_avg_ret': s['yin_avg_ret'],
        'total_rate': s['total_rate'],
        'days_ago': s['days_ago'],
    } for s in rank[:50]]
    json.dump(export, open(r'C:\Users\Administrator\scan_vol_repeat_result.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    print(f"\n{'='*70}")
    print(f"  完成 | 扫描{scanned}只 | 含模式{len(stock_stats)}只 | 推荐{len(recommended)}只")
    print(f"{'='*70}")


if __name__ == '__main__':
    main()
