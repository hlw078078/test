# -*- coding: utf-8 -*-
"""
全A股扫描：寻找类似维科技术(600152)的T0-T3+阳线标的
条件: T0涨停→T1量同→缩量→T3阳线量再现→T3后涨停潜力
"""
import os, struct, json, sys, urllib.request
from datetime import datetime, date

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


def find_t0t3(rec, vr, cp):
    """找T0-T3模式，返回每个模式的详情"""
    n = len(rec)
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
            if not mid or min(mid) >= t0_vr * 0.80: continue
            patterns.append({
                't0': t0, 't3': t3,
                't0_vr': t0_vr, 't3_vr': vr[t3], 'min_mid': min(mid),
                't3_yang': rec[t3]['close'] > rec[t3]['open'],
                'limit_after_5d': len([d for d in limit_days if d > t3 and d <= t3 + 5]),
                'close_t3': rec[t3]['close'],
                'close_t3plus5': rec[min(t3+5, n-1)]['close'] if t3+5 < n else None,
            })
            break
    return patterns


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
            }
    except:
        pass
    return result


def main():
    today = date.today()
    now = datetime.now()
    print(f"{'='*70}")
    print(f"  全A股扫描: 维科技术模式选股 - {today.isoformat()} {now.strftime('%H:%M')}")
    print(f"  条件: T0涨停→T1量同→缩量→T3阳线量再现→近5天出现")
    print(f"{'='*70}")

    tdx_dirs = {'sh': os.path.join(TDX_PATH, 'vipdoc', 'sh', 'lday'),
                'sz': os.path.join(TDX_PATH, 'vipdoc', 'sz', 'lday')}

    # ======= 第一轮：全量扫描找模式 =======
    # 同时记录每只股票的历史T0-T3胜率（阳线/阴线分档）
    total_files = sum(len([f for f in os.listdir(d) if f.endswith('.day')]) for d in tdx_dirs.values() if os.path.exists(d))
    print(f"\n  全A股扫描: {total_files}只...")

    # 结果容器
    candidates = []    # (code, prefix, last_pattern, hist_stats)
    scanned = 0
    last_report = 0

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
            if len(rec) < 100: continue

            cp = code[:2]
            vr = get_vr(rec)
            patterns = find_t0t3(rec, vr, cp)
            if not patterns: continue

            # 历史统计
            total_pat = len(patterns)
            yang_pats = [p for p in patterns if p['t3_yang']]
            yin_pats = [p for p in patterns if not p['t3_yang']]

            # 阳线T3历史胜率
            yang_win = sum(1 for p in yang_pats if p['limit_after_5d'] > 0) if yang_pats else 0
            yin_win = sum(1 for p in yin_pats if p['limit_after_5d'] > 0) if yin_pats else 0

            # 最近一次T3
            last = patterns[-1]
            t3_idx = last['t3']
            days_ago = len(rec) - 1 - t3_idx

            # 只关心近5天的
            if days_ago > 5: continue

            # T3必须是阳线
            if not last['t3_yang']: continue

            # 基础涨停基因（T0之前的涨停次数）
            limit_before_t0 = sum(1 for i in range(1, last['t0']) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp))

            candidates.append({
                'code': code, 'prefix': prefix,
                'name': code,  # placeholder
                'total_limit': len([i for i in range(1, len(rec)) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]),
                'limit_before_t0': limit_before_t0,
                'patterns_total': total_pat,
                'yang_count': len(yang_pats),
                'yin_count': len(yin_pats),
                'yang_win': yang_win,
                'yin_win': yin_win,
                'yang_rate': round(yang_win/len(yang_pats)*100, 1) if yang_pats else 0,
                'yin_rate': round(yin_win/len(yin_pats)*100, 1) if yin_pats else 0,
                'total_rate': round((yang_win + yin_win)/total_pat*100, 1),
                'days_ago': days_ago,
                't0_vr': round(last['t0_vr'], 2),
                't3_vr': round(last['t3_vr'], 2),
                'min_mid': round(last['min_mid'], 2),
                'close_t3': last['close_t3'],
                'limit_after_5d': last['limit_after_5d'],
                't3_idx': t3_idx,
                'rec_len': len(rec),
                'rec': rec,  # keep for real-time price lookup
            })

            scanned += 1
            if scanned % 500 == 0:
                print(f"  进度: {scanned}只匹配 | 候选{len(candidates)}只")

    print(f"  扫描完成 | 候选T3阳线标的: {len(candidates)}只")

    if not candidates:
        print("\n  无符合条件的股票")
        return

    # ======= 第二轮：获取实时行情 =======
    code_list = [(c['code'], c['prefix']) for c in candidates]
    print(f"\n  获取{len(code_list)}只实时行情...")
    spot = spot_from_tencent(code_list)

    for c in candidates:
        s = spot.get(c['code'], {})
        c['name'] = s.get('name', c['code'])
        c['price'] = s.get('price', c['close_t3'])
        c['change'] = s.get('change', 0)
        c['turnover'] = s.get('turnover', 0)

    # ======= 评分排名 =======
    # 评分维度（模仿维科技术的特征）：
    # 1. 阳线T3历史胜率越高越好 (权重40)
    # 2. T3距今越近越好 (权重25)
    # 3. 涨停基因越强越好 (权重20)
    # 4. T0-T3模式总次数越多越好 (权重15)
    for c in candidates:
        score = 0
        # 阳线胜率评分 (0-40)
        score += min(40, c['yang_rate'] * 0.7)
        # 新鲜度 (0-25): 距今0天25分, 5天0分
        score += max(0, 25 - c['days_ago'] * 5)
        # 涨停基因 (0-20)
        score += min(20, c['total_limit'] * 0.5)
        # 模式次数 (0-15)
        score += min(15, c['patterns_total'] * 1.5)
        # 最终加权（类似维科技术的特征得分）
        c['score'] = round(score, 1)

    candidates.sort(key=lambda x: x['score'], reverse=True)

    # ======= 输出 =======
    print(f"\n{'='*70}")
    print(f"  维科技术模式选股排名（T3阳线+近5天出现）")
    print(f"{'='*70}")

    top_n = min(20, len(candidates))
    for i in range(top_n):
        c = candidates[i]
        print(f"\n  {'─'*66}")
        sim_tag = ' <<<' if c['code'] == '600152' else ''
        print(f"  #{i+1} {c['code']} {c['name']}  总分{c['score']}{sim_tag}")
        print(f"  {'─'*66}")
        print(f"    现价{c['price']:.2f} | 今日{c['change']:+.1f}% | 换手{c.get('turnover',0):.1f}%")
        print(f"    涨停{c['total_limit']}次 | T3距今{c['days_ago']}天 | T3阳线{c['close_t3']:.2f}")
        print(f"    模式: {c['patterns_total']}次历史 | 阳线涨停率{c['yang_rate']}%({c['yang_win']}/{c['yang_count']}) | 阴线涨停率{c['yin_rate']}%({c['yin_win']}/{c['yin_count']})")
        print(f"    量比: T0={c['t0_vr']}x -> 缩量{c['min_mid']}x -> T3={c['t3_vr']}x")

    # ======= 重点推荐 =======
    # 类似维科特征: 阳线胜率>=40% + 涨停基因>=20 + T3距今<=3天
    recommended = [c for c in candidates if c['yang_rate'] >= 40 and c['total_limit'] >= 20 and c['days_ago'] <= 3]

    print(f"\n{'='*70}")
    print(f"  重点推荐（阳线胜率>=40% + 涨停>=20次 + T3<=3天）")
    print(f"{'='*70}")

    if recommended:
        for i, c in enumerate(recommended, 1):
            tag = ' ★维科技术' if c['code'] == '600152' else ''
            yang_hist = f"阳线{c['yang_win']}/{c['yang_count']}={c['yang_rate']}%"
            print(f"\n  {i}. {c['code']} {c['name']}  总分{c['score']}{tag}")
            print(f"     涨停{c['total_limit']}次 | T3距今{c['days_ago']}天 | 今日{c['change']:+.1f}% | 现价{c['price']:.2f}")
            print(f"     历史模式{c['patterns_total']}次 | {yang_hist} | 阴线{c['yin_win']}/{c['yin_count']}={c['yin_rate']}%")
    else:
        print("\n  无符合严格条件的标的")

    # 保存结果
    export = [{
        'code': c['code'], 'name': c['name'],
        'score': c['score'], 'total_limit': c['total_limit'],
        'yang_rate': c['yang_rate'], 'yin_rate': c['yin_rate'],
        'patterns_total': c['patterns_total'],
        'days_ago': c['days_ago'], 'change': c['change'],
        'price': c['price'],
    } for c in candidates[:30]]
    json.dump(export, open(r'C:\Users\Administrator\scan_like_weike_result.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    print(f"\n{'='*70}")
    print(f"  完成 | 全A股扫描 | 候选{len(candidates)}只 | 推荐{len(recommended)}只")
    print(f"{'='*70}")


if __name__ == '__main__':
    main()
