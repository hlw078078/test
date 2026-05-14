# -*- coding: utf-8 -*-
"""回测603496 恒为科技 T0-T3维科模式"""
import os, struct, sys
from datetime import datetime

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

TDX_PATH = r"C:\new_tdx"
CODE, PREFIX, NAME = '603496', 'sh', '恒为科技'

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
    pct = (close - prev_close) / prev_close * 100
    return pct >= (18.5 if cp in ('30','68') else 9.3)

fpath = os.path.join(TDX_PATH, 'vipdoc', PREFIX, 'lday', f"{PREFIX}{CODE}.day")
rec = read_day(fpath)
n = len(rec)
if n < 90:
    print(f"数据不足 {n}天")
    exit()

cp = CODE[:2]

# 量比
vr = []
for i in range(n):
    if i >= 20:
        a20 = sum(rec[j]['volume'] for j in range(i-20,i)) / 20
        vr.append(rec[i]['volume']/a20 if a20>0 else 1.0)
    else:
        vr.append(1.0)

limit_days = [i for i in range(1,n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]
total_limit = len(limit_days)

# T0-T3模式
patterns = []
for t0 in limit_days:
    t0_vr = vr[t0]
    if t0_vr<0.5 or t0_vr>5: continue
    t1=t0+1
    if t1>=n: continue
    if abs(vr[t1]-t0_vr)/max(t0_vr,0.01)>0.30: continue
    for t3 in range(t1+3, min(n, t0+45)):
        if abs(vr[t3]-t0_vr)/max(t0_vr,0.01)>0.30: continue
        mid=vr[t1+1:t3]
        if not mid or min(mid)>=t0_vr*0.80: continue
        patterns.append({
            't0':t0,'t3':t3,'t0_vr':t0_vr,'t3_vr':vr[t3],
            'min_mid':min(mid),'t0_date':rec[t0]['date'],'t3_date':rec[t3]['date'],
            't3_yang':rec[t3]['close']>rec[t3]['open'],
            'limit_after_5d':len([d for d in limit_days if d>t3 and d<=t3+5]),
            'limit_after_10d':len([d for d in limit_days if d>t3 and d<=t3+10]),
            'close_t3':rec[t3]['close'],
            'close_t3plus5':rec[min(t3+5,n-1)]['close'] if t3+5<n else None,
            'close_t3plus10':rec[min(t3+10,n-1)]['close'] if t3+10<n else None,
            't3plus1_close':rec[t3+1]['close'] if t3+1<n else None,
            't3plus1_open':rec[t3+1]['open'] if t3+1<n else None,
            't3_open':rec[t3]['open'],
        })
        break

if not patterns:
    print(f"\n{CODE} {NAME}: 无T0-T3模式")
    exit()

total = len(patterns)
yang = [p for p in patterns if p['t3_yang']]
yin = [p for p in patterns if not p['t3_yang']]

print(f"\n{'='*66}")
print(f"  {CODE} {NAME}  涨停{total_limit}次 | T0-T3模式{total}次")
print(f"{'='*66}")

# 整体
win_5d = sum(1 for p in patterns if p['limit_after_5d']>0)
multi_5d = sum(1 for p in patterns if p['limit_after_5d']>=2)
win_10d = sum(1 for p in patterns if p['limit_after_10d']>0)
print(f"\n整体: 5天涨停{win_5d}次({win_5d/total*100:.1f}%) 连板{multi_5d}次({multi_5d/total*100:.1f}%) 10天涨停{win_10d}次({win_10d/total*100:.1f}%)")

# 阳线/阴线
for label, grp in [('阳线T3', yang), ('阴线T3', yin)]:
    if not grp: continue
    gw = sum(1 for p in grp if p['limit_after_5d']>0)
    gm = sum(1 for p in grp if p['limit_after_5d']>=2)
    ret5 = [(p['close_t3plus5']-p['close_t3'])/p['close_t3']*100 for p in grp if p['close_t3plus5']]
    ret10 = [(p['close_t3plus10']-p['close_t3'])/p['close_t3']*100 for p in grp if p['close_t3plus10']]
    avg5 = sum(ret5)/len(ret5) if ret5 else 0
    avg10 = sum(ret10)/len(ret10) if ret10 else 0
    win_t = sum(1 for r in ret5 if r>0)
    print(f"\n{label}: {len(grp)}次")
    print(f"  涨停{gw}次({gw/len(grp)*100:.1f}%) 连板{gm}次({gm/len(grp)*100:.1f}%)")
    print(f"  T3+5日: 平均{avg5:.2f}% 胜率{win_t}/{len(ret5)}={win_t/len(ret5)*100:.1f}% | T3+10日: 平均{avg10:.2f}%")

    # 次日
    up = sum(1 for p in grp if p['t3plus1_close'] and p['t3plus1_close']>p['close_t3'])
    dn = sum(1 for p in grp if p['t3plus1_close'] and p['t3plus1_close']<p['close_t3'])
    print(f"  T3+1日: 上涨{up}次({up/len(grp)*100:.1f}%) 下跌{dn}次({dn/len(grp)*100:.1f}%)")

    # 开盘买入 vs 收盘买入
    cr = [(p['close_t3plus5']-p['close_t3'])/p['close_t3']*100 for p in grp if p['close_t3plus5']]
    avg_cr = sum(cr)/len(cr) if cr else 0
    cw = sum(1 for r in cr if r>0)
    print(f"  T3收盘买入+5日: 平均{avg_cr:.2f}% 胜率{cw}/{len(cr)}={cw/len(cr)*100:.1f}%")

    or_ = [(p['close_t3plus5']-p['t3plus1_open'])/p['t3plus1_open']*100 for p in grp if p['t3plus1_open'] and p['close_t3plus5'] and p['t3plus1_open']>0]
    if or_:
        avg_or = sum(or_)/len(or_)
        ow = sum(1 for r in or_ if r>0)
        print(f"  次日开盘买入+5日: 平均{avg_or:.2f}% 胜率{ow}/{len(or_)}={ow/len(or_)*100:.1f}%")

# 近年趋势
print(f"\n近年趋势:")
years = {}
for p in patterns:
    y = rec[p['t3']]['date'][:4]
    if y not in years: years[y] = []
    years[y].append(p)
for y in sorted(years):
    yr = years[y]; yw = sum(1 for p in yr if p['limit_after_5d']>0)
    print(f"  {y}年: {len(yr)}次 涨停{yw}次({yw/len(yr)*100:.0f}%)")

# 详细列表
print(f"\n详细模式列表:")
print(f"{'T0日期':<12} {'T3日期':<12} {'间隔':>4} {'形态':>4} {'+5d板':>6} {'+10d板':>7} {'收+5%':>8}")
print("-"*55)
for p in patterns[::-1][:30]:
    label = '阳线' if p['t3_yang'] else '阴线'
    r5 = (p['close_t3plus5']-p['close_t3'])/p['close_t3']*100 if p['close_t3plus5'] else None
    r5s = f"{r5:+.1f}%" if r5 else 'N/A'
    print(f"{p['t0_date']:<12} {p['t3_date']:<12} {p['t3']-p['t0']:>4} {label:>4} {p['limit_after_5d']:>6} {p['limit_after_10d']:>7} {r5s:>8}")
