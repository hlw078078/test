# -*- coding: utf-8 -*-
"""
回测600152 维科技术 - 今日成交量在历史中的胜率
今日量比匹配历史T3信号时，后续涨停概率
"""
import os, struct, sys, urllib.request
from datetime import datetime

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

TDX_PATH = r"C:\new_tdx"
CODE, PREFIX = '600152', 'sh'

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

# ===== 读取历史数据 =====
fpath = os.path.join(TDX_PATH, 'vipdoc', PREFIX, 'lday', f"{PREFIX}{CODE}.day")
rec = read_day(fpath)
n = len(rec)
cp = CODE[:2]

# 量比
vr = []
for i in range(n):
    if i >= 20:
        a20 = sum(rec[j]['volume'] for j in range(i-20,i)) / 20
        vr.append(rec[i]['volume']/a20 if a20>0 else 1.0)
    else:
        vr.append(1.0)

avg_vol_20 = sum(rec[j]['volume'] for j in range(n-20, n)) / 20

limit_days = [i for i in range(1, n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]
total_limit = len(limit_days)

# ===== 获取今日实时行情 =====
import urllib.request
url = "http://qt.gtimg.cn/q=sh600152"
try:
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw = resp.read().decode('gbk')
    fields = raw.split('=')[1].strip('"').split('~')
    price = float(fields[3]) if fields[3] else 0
    prev = float(fields[4]) if fields[4] else 0
    op = float(fields[5]) if fields[5] else 0
    hi = float(fields[33]) if len(fields)>33 and fields[33] else 0
    lo = float(fields[34]) if len(fields)>34 and fields[34] else 0
    vol_hand = float(fields[6]) if fields[6] else 0  # 手
    amt = float(fields[37]) if len(fields)>37 and fields[37] else 0
    chg = (price - prev) / prev * 100 if prev > 0 else 0
    name = fields[1]
    today_vol = vol_hand * 100  # 转成股
    today_vr = today_vol / avg_vol_20 if avg_vol_20 > 0 else 1
    is_yang = price > op
    is_yin = price < op
    candle = '阳线' if is_yang else '阴线' if is_yin else '十字星'
except Exception as e:
    print(f"获取实时行情失败: {e}")
    exit()

print(f"{'='*70}")
print(f"  600152 维科技术 - 今日成交量回测")
print(f"  日期: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
print(f"{'='*70}")
print(f"\n今日行情: 收{price:.2f} 开{op:.2f} 高{hi:.2f} 低{lo:.2f}")
print(f"          涨幅{chg:+.2f}% K线{candle}")
print(f"          成交量{today_vol:.0f}股 量比{today_vr:.2f}x (20日均量{avg_vol_20:.0f}股)")

# ===== T0-T3模式扫描 =====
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
            't0_vr': t0_vr, 't3_vr': vr[t3],
            'min_mid': min(mid),
            't3_yang': rec[t3]['close'] > rec[t3]['open'],
            'limit_after_5d': len([d for d in limit_days if d > t3 and d <= t3 + 5]),
            'limit_after_10d': len([d for d in limit_days if d > t3 and d <= t3 + 10]),
            'close_t3': rec[t3]['close'],
            'close_t3plus5': rec[min(t3+5, n-1)]['close'] if t3+5 < n else None,
            'close_t3plus10': rec[min(t3+10, n-1)]['close'] if t3+10 < n else None,
            'close_t0': rec[t0]['close'],
            't3_date': rec[t3]['date'],
            't0_date': rec[t0]['date'],
        })
        break

total_pat = len(patterns)

# ===== 核心分析: 今日量比在历史T3中的匹配度 =====
# 1) 今日量比匹配历史中哪些T3的量比
print(f"\n{'='*70}")
print(f"  一、今日量比{today_vr:.2f}x 在历史T3中的位置")
print(f"{'='*70}")

t3_vrs = [p['t3_vr'] for p in patterns]
if t3_vrs:
    min_vr = min(t3_vrs)
    max_vr = max(t3_vrs)
    avg_vr = sum(t3_vrs) / len(t3_vrs)
    print(f"  历史T3量比范围: {min_vr:.2f}x ~ {max_vr:.2f}x  均值:{avg_vr:.2f}x")
    print(f"  今日量比{today_vr:.2f}x {'在历史范围之内' if min_vr <= today_vr <= max_vr else '超出历史范围'}")

# 2) 今日K线和量比匹配历史T3时的胜率
print(f"\n{'='*70}")
print(f"  二、K线+量比匹配回测")
print(f"{'='*70}")

# 找出所有量比接近今日的历史T3 (±30%偏差)
deviation = 0.30
matched = [p for p in patterns if abs(p['t3_vr'] - today_vr) / max(today_vr, 0.01) <= deviation]
same_candle = [p for p in matched if p['t3_yang'] == is_yang]
opp_candle = [p for p in matched if p['t3_yang'] != is_yang]

print(f"  量比±30%匹配模式: {len(matched)}次")
if matched:
    m_win = sum(1 for p in matched if p['limit_after_5d'] > 0)
    m_multi = sum(1 for p in matched if p['limit_after_5d'] >= 2)
    m_rets = [(p['close_t3plus5']-p['close_t3'])/p['close_t3']*100 for p in matched if p['close_t3plus5']]
    m_avg = sum(m_rets)/len(m_rets) if m_rets else 0
    print(f"  T3后5天涨停: {m_win}/{len(matched)}={m_win/len(matched)*100:.1f}%")
    print(f"  T3后5天连板: {m_multi}/{len(matched)}={m_multi/len(matched)*100:.1f}%")
    print(f"  T3+5日平均涨幅: {m_avg:.2f}%")

    # 今日K线形态对应胜率
    if same_candle:
        sw = sum(1 for p in same_candle if p['limit_after_5d'] > 0)
        srets = [(p['close_t3plus5']-p['close_t3'])/p['close_t3']*100 for p in same_candle if p['close_t3plus5']]
        savg = sum(srets)/len(srets) if srets else 0
        print(f"\n  >> 今日K线为{candle}，匹配历史{candle}T3: {len(same_candle)}次")
        print(f"     涨停{sw}/{len(same_candle)}={sw/len(same_candle)*100:.1f}% 平均+{savg:.2f}%")

    if opp_candle:
        ow = sum(1 for p in opp_candle if p['limit_after_5d'] > 0)
        orets = [(p['close_t3plus5']-p['close_t3'])/p['close_t3']*100 for p in opp_candle if p['close_t3plus5']]
        oavg = sum(orets)/len(orets) if orets else 0
        yin_label = '阴线' if is_yang else '阳线'
        print(f"\n  >> 反向K线({yin_label})T3: {len(opp_candle)}次")
        print(f"     涨停{ow}/{len(opp_candle)}={ow/len(opp_candle)*100:.1f}% 平均{oavg:.2f}%")

# 3) 逐次匹配明细
if matched:
    print(f"\n{'='*70}")
    print(f"  三、匹配明细 (量比±30%内)")
    print(f"{'='*70}")
    print(f"{'T0日期':<12} {'T3日期':<12} {'T0量比':>8} {'T3量比':>8} {'K线':>4} {'+5d板':>6} {'+5d涨幅':>8}")
    print("-"*60)
    for p in matched[::-1]:
        label = '阳线' if p['t3_yang'] else '阴线'
        r5 = (p['close_t3plus5']-p['close_t3'])/p['close_t3']*100 if p['close_t3plus5'] else None
        r5s = f"{r5:+.1f}%" if r5 else 'N/A'
        print(f"{p['t0_date']:<12} {p['t3_date']:<12} {p['t0_vr']:>8.2f}x {p['t3_vr']:>8.2f}x {label:>4} {p['limit_after_5d']:>6} {r5s:>8}")

# 4) 今日如果是T3，近期是否有对应T0
print(f"\n{'='*70}")
print(f"  四、近期涨停检查 (今日是否可能为T3)")
print(f"{'='*70}")
recent_limits = [i for i in limit_days if n - 1 - i <= 20]
if recent_limits:
    print(f"  近20天有{len(recent_limits)}次涨停:")
    for li in recent_limits[-5:]:
        days = n - 1 - li
        t0_vr_val = vr[li]
        dev = abs(today_vr - t0_vr_val) / max(t0_vr_val, 0.01) * 100
        match = '✓ 量比匹配' if dev <= 30 else f'量比偏差{dev:.0f}%'
        print(f"    {rec[li]['date']} ({days}天前) 涨停量比{t0_vr_val:.2f}x -> 今日量比偏差{dev:.0f}% {'匹配' if dev<=30 else '不匹配'}")
else:
    print(f"  近20天无涨停")

# 5) 今日如果收盘是涨停或接近涨停
print(f"\n{'='*70}")
print(f"  五、今日量比{today_vr:.2f}x 对照全部T3量比分布")
print(f"{'='*70}")
bins = [(0, 0.5, '<0.5x'), (0.5, 0.8, '0.5~0.8x'), (0.8, 1.2, '0.8~1.2x'), (1.2, 2.0, '1.2~2.0x'), (2.0, 10, '>2.0x')]
for lo, hi, label in bins:
    subset = [p for p in patterns if lo < p['t3_vr'] <= hi]
    if not subset: continue
    win = sum(1 for p in subset if p['limit_after_5d'] > 0)
    multi = sum(1 for p in subset if p['limit_after_5d'] >= 2)
    rets = [(p['close_t3plus5']-p['close_t3'])/p['close_t3']*100 for p in subset if p['close_t3plus5']]
    avg_r = sum(rets)/len(rets) if rets else 0
    in_band = '← 今日在此区间' if lo < today_vr <= hi else ''
    print(f"  量比{label}: {len(subset)}次 涨停{win}次({win/len(subset)*100:.1f}%) 连板{multi}次({multi/len(subset)*100:.1f}%) 均+{avg_r:.2f}% {in_band}")

# 统计总结
print(f"\n{'='*70}")
print(f"  总结")
print(f"{'='*70}")
if matched:
    m_win = sum(1 for p in matched if p['limit_after_5d'] > 0)
    m_multi = sum(1 for p in matched if p['limit_after_5d'] >= 2)
    print(f"  历史涨停{total_limit}次 | T0-T3模式{total_pat}次")
    print(f"  今日量比{today_vr:.2f}x + {candle}")
    print(f"  → 匹配历史T3信号{len(matched)}次")
    print(f"  → T3后5天涨停概率: {m_win}/{len(matched)} = {m_win/len(matched)*100:.1f}%")
    print(f"  → 连板概率: {m_multi}/{len(matched)} = {m_multi/len(matched)*100:.1f}%")
    if same_candle:
        print(f"  → 同形态({candle})胜率: {sum(1 for p in same_candle if p['limit_after_5d']>0)}/{len(same_candle)} = {sum(1 for p in same_candle if p['limit_after_5d']>0)/len(same_candle)*100:.1f}%")
    # 综合评级
    score = m_win / len(matched) * 100 if matched else 0
    if score >= 50: rating = '★★★★★ 高胜率'
    elif score >= 35: rating = '★★★★ 中高胜率'
    elif score >= 20: rating = '★★★ 中等'
    else: rating = '★★ 偏低'
    print(f"  → 综合评级: {rating}")
else:
    print(f"  今日量比{today_vr:.2f}x 未匹配历史T3信号")
    print(f"  说明今日成交量特征与历史T3模式不同，参考价值有限")
