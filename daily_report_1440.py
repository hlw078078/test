# -*- coding: utf-8 -*-
"""
每日14:40 推荐股票复盘
- 今日成交量+日K线形态
- 在T0-T3回测中的历史胜率对照
"""
import os, struct, sys, json, urllib.request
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
    except: pass
    return r

def is_limit_up(close, prev_close, cp):
    if close <= 0 or prev_close <= 0: return False
    return (close - prev_close) / prev_close * 100 >= (18.5 if cp in ('30','68') else 9.3)

def get_vr(rec):
    n = len(rec)
    vr = []
    for i in range(n):
        if i >= 20:
            a20 = sum(rec[j]['volume'] for j in range(i-20,i)) / 20
            vr.append(rec[i]['volume']/a20 if a20>0 else 1.0)
        else:
            vr.append(1.0)
    return vr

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
            op = float(fields[5]) if fields[5] else 0
            hi = float(fields[33]) if len(fields)>33 and fields[33] else 0
            lo = float(fields[34]) if len(fields)>34 and fields[34] else 0
            vol = float(fields[6]) if fields[6] else 0  # 手
            amt = float(fields[37]) if len(fields)>37 and fields[37] else 0  # 成交额
            result[code] = {
                'name': fields[1], 'price': round(price, 2),
                'change': round((price-prev)/prev*100, 2) if prev>0 else 0,
                'open': op, 'high': hi, 'low': lo,
                'volume': int(vol), 'amount': amt,
                'turnover': float(fields[38]) if len(fields)>38 and fields[38] else 0,
            }
    except: pass
    return result

# ===== 主逻辑 =====
today = date.today()
now = datetime.now()

# 重点股票列表（从之前推荐中精选）
STOCKS = [
    ('603516', 'sh', '淳中科技'),
    ('603256', 'sh', '宏和科技'),
    ('603220', 'sh', '中贝通信'),
    ('002432', 'sz', '九安医疗'),
    ('603778', 'sh', '国晟科技'),
    ('002796', 'sz', '世嘉科技'),
    ('600396', 'sh', '华电辽能'),
    ('002361', 'sz', '神剑股份'),
    ('601869', 'sh', '长飞光纤'),
    ('603629', 'sh', '利通电子'),
    ('001203', 'sz', '大中矿业'),
    ('603906', 'sh', '龙蟠科技'),
    ('603115', 'sh', '海星股份'),
    ('600152', 'sh', '维科技术'),
]

print(f"{'='*75}")
print(f"  T0-T3模式每日复盘  {today.isoformat()} {now.strftime('%H:%M')}")
print(f"{'='*75}")

# 获取实时行情
code_list = [(c, p) for c, p, _ in STOCKS]
spot = spot_from_tencent(code_list)

for code, prefix, name in STOCKS:
    s = spot.get(code, {})
    if not s:
        print(f"\n  {code} {name}: 无实时数据")
        continue

    price = s['price']; chg = s['change']; vol = s['volume']
    op = s['open']; hi = s['high']; lo = s['low']
    prev_close = price / (1 + chg/100) if chg != 0 else price

    # 今日K线
    is_yang = price > op
    is_yin = price < op
    body = abs(price - op)
    upper = hi - max(op, price)
    lower = min(op, price) - lo
    candle = '阳线' if is_yang else '阴线' if is_yin else '十字星'

    # 今日涨幅
    pct = chg

    # ===== 读取TDX历史数据 =====
    fpath = os.path.join(TDX_PATH, 'vipdoc', prefix, 'lday', f"{prefix}{code}.day")
    rec = read_day(fpath)
    if len(rec) < 60:
        print(f"\n  {code} {name}: 历史数据不足")
        continue

    n = len(rec)
    cp = code[:2]
    vr_list = get_vr(rec)
    limit_days = [i for i in range(1, n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]

    # 20日均量
    avg_vol_20 = sum(rec[j]['volume'] for j in range(n-20, n)) / 20 if n >= 20 else 1
    today_vr = vol * 100 / avg_vol_20 if avg_vol_20 > 0 else 1  # vol是手, 转成股

    # ===== T0-T3模式扫描 =====
    patterns = []
    for t0 in limit_days:
        t0_vr = vr_list[t0]
        if t0_vr < 0.5 or t0_vr > 5: continue
        t1 = t0 + 1
        if t1 >= n: continue
        if abs(vr_list[t1] - t0_vr) / max(t0_vr, 0.01) > 0.30: continue
        for t3 in range(t1 + 3, min(n, t0 + 45)):
            if abs(vr_list[t3] - t0_vr) / max(t0_vr, 0.01) > 0.30: continue
            mid = vr_list[t1+1:t3]
            if not mid or min(mid) >= t0_vr * 0.80: continue
            patterns.append({
                't0': t0, 't3': t3, 't0_vr': t0_vr, 't3_vr': vr_list[t3],
                'min_mid': min(mid),
                't3_yang': rec[t3]['close'] > rec[t3]['open'],
                'limit_after_5d': len([d for d in limit_days if d > t3 and d <= t3 + 5]),
                'close_t0': rec[t0]['close'], 'close_t3': rec[t3]['close'],
                'close_t3plus5': rec[min(t3+5, n-1)]['close'] if t3+5 < n else None,
            })
            break

    total_pat = len(patterns)
    yang_pats = [p for p in patterns if p['t3_yang']]
    yin_pats = [p for p in patterns if not p['t3_yang']]

    # 历史胜率
    yang_win = sum(1 for p in yang_pats if p['limit_after_5d'] > 0)
    yin_win = sum(1 for p in yin_pats if p['limit_after_5d'] > 0)
    yang_rate = round(yang_win/len(yang_pats)*100, 1) if yang_pats else 0
    yin_rate = round(yin_win/len(yin_pats)*100, 1) if yin_pats else 0
    total_win = sum(1 for p in patterns if p['limit_after_5d'] > 0)
    total_rate = round(total_win/total_pat*100, 1) if total_pat else 0

    # 今日是否接近T3信号
    # 检查最近一次涨停是否在15天内，今日量比是否匹配
    recent_limit = [i for i in limit_days if n - 1 - i <= 15]
    near_signal = False
    signal_note = ''
    if recent_limit:
        last_t0 = recent_limit[-1]
        t0_vr_today = vr_list[last_t0] if last_t0 < len(vr_list) else 0
        if t0_vr_today > 0:
            dev = abs(today_vr - t0_vr_today) / max(t0_vr_today, 0.01) * 100
            if dev <= 30:
                near_signal = True
                signal_note = f"今日量比({today_vr:.2f}x)匹配近期涨停量比({t0_vr_today:.2f}x)"

    # 推荐评级
    ref_rate = yin_rate if is_yin else yang_rate
    rating = ''
    if total_pat >= 5:
        if ref_rate >= 60: rating = '★★★★★'
        elif ref_rate >= 45: rating = '★★★★'
        elif ref_rate >= 30: rating = '★★★'
        else: rating = '★★'
    else:
        rating = '★(数据少)'

    # 输出
    print(f"\n{'─'*75}")
    print(f"  {code} {name}  现价{price:.2f}  {pct:+.2f}%  换手{s.get('turnover',0):.1f}%")
    print(f"{'─'*75}")
    print(f"  今日K线: {candle} 开{op:.2f} 高{hi:.2f} 低{lo:.2f} 收{price:.2f}")
    print(f"  今日量比: {today_vr:.2f}x (20日均量{avg_vol_20:.0f}股)")
    print(f"  历史涨停: {len(limit_days)}次 | T0-T3模式: {total_pat}次")

    if total_pat > 0:
        print(f"  历史胜率:")
        print(f"    阳线T3: {yang_win}/{len(yang_pats)}={yang_rate}%  |  阴线T3: {yin_win}/{len(yin_pats)}={yin_rate}%  |  总体: {total_win}/{total_pat}={total_rate}%")
        hy = yang_rate if is_yang else yin_rate
        print(f"    今日形态({candle})匹配历史: {ref_rate}%  {rating}")
    else:
        print(f"  历史胜率: 无T0-T3模式数据")

    if near_signal:
        print(f"  ⚡ {signal_note}")
    elif recent_limit:
        print(f"  近期有涨停(15天内)，但量比不匹配")

    # 最新一次T3详情
    if patterns:
        last = patterns[-1]
        last_days = n - 1 - last['t3']
        last_label = '阳线' if last['t3_yang'] else '阴线'
        print(f"  最近T3: {rec[last['t3']]['date']} ({last_days}天前) {last_label} 量比{last['t3_vr']:.2f}x")
        print(f"    量比变化: T0={last['t0_vr']:.2f}x -> 缩量{last['min_mid']:.2f}x -> T3={last['t3_vr']:.2f}x")
        print(f"    T3后5天涨停: {last['limit_after_5d']}次")

print(f"\n{'='*75}")
print(f"  复盘完成 {today.isoformat()} {now.strftime('%H:%M')}")
print(f"{'='*75}")
