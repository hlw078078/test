# -*- coding: utf-8 -*-
"""
回测T0-T3成交量复制模式：
T0=涨停日 → T1量同T0 → T1→T3缩量过程 → T3量再同T0 → T3后连续涨停
"""
import os, struct, json, sys, urllib.request
from datetime import datetime, date
from collections import defaultdict

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

TDX_PATH = r"C:\new_tdx"

# ----- 读板块 -----
def read_all_blocks():
    blk_dir = os.path.join(TDX_PATH, "T0002", "blocknew")
    stock_map = {}  # code -> {prefix, blocks: []}
    for fname in os.listdir(blk_dir):
        if not fname.endswith('.blk') or fname in ('blocknew.cfg', 'blocknew.clr'):
            continue
        fpath = os.path.join(blk_dir, fname)
        with open(fpath, 'rb') as f:
            text = f.read().decode('gbk', errors='ignore')
        bname = fname.replace('.blk', '')
        for line in text.splitlines():
            line = line.strip()
            if len(line) >= 7:
                mkt = line[0]
                code = line[1:7]
                if mkt == '1': prefix = 'sh'
                elif mkt == '0': prefix = 'sz'
                else: continue
                if code not in stock_map:
                    stock_map[code] = {'prefix': prefix, 'blocks': []}
                if bname not in stock_map[code]['blocks']:
                    stock_map[code]['blocks'].append(bname)
    return stock_map

# ----- 读取日线 -----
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

# ----- 涨停判断 -----
def is_limit_up(close, prev_close, code_prefix):
    if close <= 0 or prev_close <= 0: return False
    pct = (close - prev_close) / prev_close * 100
    return pct >= (18.5 if code_prefix in ('30','68') else 9.3)

# ----- 获取实时行情（腾讯）-----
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
            result[code] = {'name': fields[1], 'price': round(price, 2),
                            'change': round(change, 2), 'turnover': float(fields[38]) if len(fields) > 38 and fields[38] else 0}
    except:
        pass
    return result

# ===== 核心分析 =====
def analyze_t0t3_pattern(rec, code_prefix):
    """
    扫描T0-T3成交量复制模式
    返回匹配的(T3_idx, pattern_info)列表
    """
    n = len(rec)
    if n < 60:
        return []

    # 计算每日量比（vs 20日均量）
    vol_ratios = []
    for i in range(n):
        if i >= 20:
            a20 = sum(rec[j]['volume'] for j in range(i-20, i)) / 20
            vol_ratios.append(rec[i]['volume'] / a20 if a20 > 0 else 1.0)
        else:
            vol_ratios.append(1.0)

    # 找所有涨停日
    limit_days = []
    for i in range(1, n):
        if is_limit_up(rec[i]['close'], rec[i-1]['close'], code_prefix):
            limit_days.append(i)

    matches = []

    for t0 in limit_days:
        t0_vr = vol_ratios[t0]
        if t0_vr < 0.5 or t0_vr > 5:
            continue  # 涨停日量比太离谱的不算

        # T1: 涨停次日，量比接近T0（±25%）
        t1 = t0 + 1
        if t1 >= n:
            continue
        t1_vr = vol_ratios[t1]
        if abs(t1_vr - t0_vr) / max(t0_vr, 0.01) > 0.25:
            continue  # T1与T0量比偏差>25%，不匹配

        # T1→T3之间：必须有缩量过程（至少一天量比 < T0的75%）
        # 同时T3量比再次接近T0（±25%）
        # T3必须在T1之后且在最近60天内
        found_t3 = None
        min_vr_between = 999
        for t3 in range(t1 + 2, min(n, t0 + 60)):
            t3_vr = vol_ratios[t3]
            # 记录中间最小量比
            between_vrs = vol_ratios[t1+1:t3]
            if between_vrs:
                local_min = min(between_vrs)
                min_vr_between = min(min_vr_between, local_min)

            if abs(t3_vr - t0_vr) / max(t0_vr, 0.01) > 0.25:
                continue  # T3量比不匹配T0

            # 确认中间有缩量（至少一天量比 < T0的75%）
            if min_vr_between >= t0_vr * 0.75:
                continue

            # T3后是否有连续涨停（3天内至少再出现1个涨停）
            limit_after = [d for d in limit_days if t0 < d <= t3 + 5 and d > t3]
            if not limit_after:
                continue  # T3后无涨停

            found_t3 = t3
            break

        if found_t3 is not None:
            matches.append({
                't0': t0,
                't1': t1,
                't3': found_t3,
                't0_vr': round(t0_vr, 2),
                't1_vr': round(t1_vr, 2),
                't3_vr': round(vol_ratios[found_t3], 2),
                'min_vr_between': round(min_vr_between, 2),
                'limit_after': [d for d in limit_days if t0 < d <= found_t3 + 5 and d > found_t3],
                'close_t0': round(rec[t0]['close'], 2),
                'close_t3': round(rec[found_t3]['close'], 2),
            })

    return matches


def scan_all_a_shares():
    """全A股扫描，返回所有TDX文件中匹配T0-T3模式的股票"""
    tdx_dirs = {
        'sh': os.path.join(TDX_PATH, 'vipdoc', 'sh', 'lday'),
        'sz': os.path.join(TDX_PATH, 'vipdoc', 'sz', 'lday'),
    }

    # 先统计总数
    total = 0
    for lday_dir in tdx_dirs.values():
        if os.path.exists(lday_dir):
            total += len([f for f in os.listdir(lday_dir) if f.endswith('.day')])

    print(f"\n  全A股扫描: 约{total}只...")

    matches_all = []  # (code, prefix, matches_list)
    processed = 0
    last_report = 0

    for prefix, lday_dir in tdx_dirs.items():
        if not os.path.exists(lday_dir):
            continue
        for fname in os.listdir(lday_dir):
            if not fname.endswith('.day'):
                continue
            code = fname.replace('.day', '').replace(prefix, '')
            if len(code) != 6 or not code.isdigit():
                continue
            # 排除科创板、非A股
            if code.startswith('688'):
                continue
            if prefix == 'sh' and code[:3] not in ('600','601','603','605'):
                continue
            if prefix == 'sz' and code[:3] not in ('000','001','002','003','300'):
                continue

            fpath = os.path.join(lday_dir, fname)
            rec = read_day(fpath)
            if len(rec) < 60:
                continue

            cp = code[:2]
            m = analyze_t0t3_pattern(rec, cp)
            if m:
                # 检查最近一次T3是否在近5天
                last = m[-1]
                t3_idx = last['t3']
                days_ago = len(rec) - 1 - t3_idx
                if days_ago <= 5:
                    matches_all.append((code, prefix, m, rec))

            processed += 1
            if processed - last_report >= 500:
                pct = processed * 100 // total
                print(f"    进度: {processed}/{total} ({pct}%)  已找到{len(matches_all)}只匹配")
                last_report = processed

    print(f"  扫描完成: {processed}只 | 模式匹配{len(matches_all)}只")
    return matches_all


def main():
    today = date.today()
    print(f"{'='*70}")
    print(f"  T0-T3成交量复制模式 - 全A股扫描 - {today.isoformat()}")
    print(f"  模式: T0涨停->T1量同T0->缩量->T3量复现->T3后涨停")
    print(f"{'='*70}")

    # 全A股扫描
    matches_all = scan_all_a_shares()

    if not matches_all:
        print("\n  全A股无匹配结果")
        return

    # 批量获取实时行情
    code_list = [(c, pfx) for c, pfx, _, _ in matches_all]
    print(f"\n  获取{len(code_list)}只实时行情...")
    spot = spot_from_tencent(code_list)
    print(f"  实时行情: {len(spot)}只")

    results = []

    for code, prefix, m_list, rec in matches_all:
        last = m_list[-1]
        t3_idx = last['t3']
        days_ago = len(rec) - 1 - t3_idx

        s = spot.get(code, {})
        name = s.get('name', code)
        now_price = s.get('price', rec[-1]['close'])
        now_chg = s.get('change', 0)
        now_tr = s.get('turnover', 0)

        results.append({
            'code': code, 'name': name,
            't3_days_ago': days_ago,
            't0_vr': last['t0_vr'], 't1_vr': last['t1_vr'],
            't3_vr': last['t3_vr'], 'min_vr_between': last['min_vr_between'],
            't0_price': last['close_t0'], 't3_price': last['close_t3'],
            'limit_after': len(last['limit_after']),
            'price': now_price, 'change': now_chg,
            'turnover': now_tr,
            't0_idx': last['t0'], 't3_idx': t3_idx,
            'rec_len': len(rec),
        })

    # 排序：T3距今最近 + T3后涨停数多优先
    results.sort(key=lambda r: (r['t3_days_ago'], -r['limit_after'], r['code']))

    print(f"\n  {'='*70}")
    print(f"  全A股匹配结果（T3出现近5天内）")
    print(f"  {'='*70}")

    if not results:
        print("\n  当前无符合条件的T0-T3成交量复制模式")
        return

    for i, r in enumerate(results, 1):
        print(f"\n  {'─'*66}")
        zt_tag = ' ★' if r['limit_after'] >= 2 else ''
        print(f"  #{i} {r['code']} {r['name']}{zt_tag}")
        print(f"  {'─'*66}")
        print(f"    现价{r['price']:.2f} | 涨幅{r['change']:+.1f}% | 换手{r.get('turnover',0):.1f}%")
        print(f"    T0(涨停)量比{r['t0_vr']}x  价{r['t0_price']:.2f}")
        print(f"    T1(量同)量比{r['t1_vr']}x -> 缩量最低{r['min_vr_between']}x -> T3(再现)量比{r['t3_vr']}x 距今{r['t3_days_ago']}天")
        print(f"    T3后涨停{r['limit_after']}次")

    # 重点推荐：T3距今<=2天 + T3后有涨停
    hot = [r for r in results if r['t3_days_ago'] <= 2 and r['limit_after'] >= 1]

    print(f"\n{'='*70}")
    print(f"  重点关注（T3近2天+T3后有涨停）")
    print(f"{'='*70}")
    if hot:
        for i, r in enumerate(hot, 1):
            print(f"\n  {i}. {r['code']} {r['name']}")
            print(f"     现价{r['price']:.2f} | 涨幅{r['change']:+.1f}%")
            print(f"     T3距今{r['t3_days_ago']}天 | T3后涨停{r['limit_after']}次 | 当前量比{r.get('t3_vr','?')}x")
    else:
        print("\n  暂无符合重点关注条件的标的")

    print(f"\n{'='*70}")
    print(f"  全A股扫描完成 | 匹配{len(results)}只 | 重点关注{len(hot)}只")
    print(f"{'='*70}")


if __name__ == '__main__':
    main()
