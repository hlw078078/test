# -*- coding: utf-8 -*-
"""
逐股回测三池，仅保留100%胜率的股票
"""
import os, struct, sys, json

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

def is_limit_up(c, pc, cp):
    if c <= 0 or pc <= 0: return False
    return (c-pc)/pc*100 >= (18.5 if cp[:2] in ('30','68') else 9.3)

def get_vr(rec):
    n = len(rec); vr = []
    for i in range(n):
        if i >= 20:
            a20 = sum(rec[j]['volume'] for j in range(i-20,i)) / 20
            vr.append(rec[i]['volume']/a20 if a20>0 else 1.0)
        else: vr.append(1.0)
    return vr

def vol_match(v, v0, tol=0.50):
    return abs(v-v0)/max(v0,1) <= tol

# ─── 池1回测: 量比重复+阴线模式 ───
def check_pool1(code, prefix):
    fpath = os.path.join(TDX_PATH, 'vipdoc', prefix, 'lday', f'{prefix}{code}.day')
    if not os.path.exists(fpath): return None, "no data"
    rec = read_day(fpath)
    if len(rec) < 120: return None, "insufficient data"
    cp = code[:2]; vr = get_vr(rec); n = len(rec)
    limit_days = [i for i in range(1,n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]
    yin_pats = []
    for li in range(len(limit_days)):
        l1 = limit_days[li]
        if l1 < 1: continue
        l1p = vr[l1-1]
        for lj in range(li+1, len(limit_days)):
            l2 = limit_days[lj]
            if l2-l1 > 15: break
            if l2<1: continue
            l2p = vr[l2-1]
            if abs(l2p-l1p)/max(l1p,0.01) > 0.25: continue
            if rec[l2-1]['close'] >= rec[l2-1]['open']: continue
            cl2p1 = rec[l2+1]['close'] if l2+1<n else None
            ret = (cl2p1-rec[l2-1]['close'])/rec[l2-1]['close']*100 if cl2p1 and rec[l2-1]['close']>0 else None
            yin_pats.append({'l2_idx':l2, 'ret':ret, 'hit': ret is not None and ret>8})
    if len(yin_pats) < 3:
        return None, f"only {len(yin_pats)} patterns"
    last = yin_pats[-1]
    da = n-1-last['l2_idx']
    if da > 90:
        return None, f"last pattern too old ({da}d)"
    valid = [p for p in yin_pats if p['ret'] is not None]
    if not valid:
        return None, "no valid returns"
    hit = sum(1 for p in valid if p['hit'])
    win_rate = hit/len(valid)*100
    if win_rate < 100:
        return None, f"win rate {win_rate:.0f}%"
    rets = [p['ret'] for p in valid if p['ret'] is not None]
    r30 = sum(1 for p in yin_pats if n-1-p['l2_idx']<=30)
    return {
        'code':code, 'prefix':prefix, 'total':len(yin_pats),
        'avg_ret':round(sum(rets)/len(rets),1) if rets else 0,
        'min_ret':round(min(rets),1) if rets else 0,
        'days_ago':da, 'recent_30':r30
    }, "PASS"

# ─── 池2/3回测: 同量回调连板 ───
def check_pool23(code, prefix):
    fpath = os.path.join(TDX_PATH, 'vipdoc', prefix, 'lday', f'{prefix}{code}.day')
    if not os.path.exists(fpath): return None, None, "no data"
    rec = read_day(fpath)
    if len(rec) < 120: return None, None, "insufficient data"
    cp = code[:2]; n = len(rec)
    limit_days = [i for i in range(1,n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]
    t0_events = {}
    for t0 in limit_days:
        v0 = rec[t0]['volume']; best = None
        for t1 in range(t0+1, min(t0+8,n-2)):
            v1 = rec[t1]['volume']
            if not vol_match(v1,v0): continue
            c1 = rec[t1]['close']
            for t3 in range(t1+2, min(t1+6,n)):
                v3 = rec[t3]['volume']
                if not vol_match(v3,v0): continue
                if v3>=v1*1.03: continue
                c3=rec[t3]['close']
                if c3>=c1: continue
                mc=0;cc=0;fk=None
                for k in range(t3+1, min(t3+10,n)):
                    if is_limit_up(rec[k]['close'], rec[k-1]['close'], cp):
                        if fk is None: fk=k
                        cc+=1; mc=max(mc,cc)
                    else: cc=0
                if mc>=2 and fk is not None:
                    ret=(rec[fk]['close']-c3)/c3*100
                    t3_yin = rec[t3]['close'] < rec[t3]['open']
                    if best is None or mc>best['mc']:
                        best={'t3':t3, 'mc':mc, 'ret':ret, 'yin':t3_yin}
        if best: t0_events[t0]=best

    if len(t0_events) < 3:
        return None, None, f"only {len(t0_events)} events"

    def stat(events_filter, label):
        evts = {k:v for k,v in t0_events.items() if events_filter(v)}
        if len(evts) < 2: return None, f"{label}: only {len(evts)} events"
        lt2 = max(evts.keys())
        if n-1-lt2 > 90: return None, f"{label}: too old"
        mc_list = [e['mc'] for e in evts.values()]
        ret_list = [e['ret'] for e in evts.values()]
        r30 = sum(1 for t in evts if n-1-t<=30)
        return {
            'code':code, 'prefix':prefix, 'total':len(evts),
            'avg_cons':round(sum(mc_list)/len(mc_list),1),
            'max_cons':max(mc_list), 'avg_ret':round(sum(ret_list)/len(ret_list),1),
            'min_ret':round(min(ret_list),1), 'days_ago':n-1-lt2, 'recent_30':r30
        }, "PASS"

    yin_s, yin_msg = stat(lambda e: e['yin'], "yin")
    yang_s, yang_msg = stat(lambda e: not e['yin'], "yang")
    return yin_s, yang_s, (yin_msg, yang_msg)

# ─── 主流程 ───
print("=" * 70)
print("  逐股回测验证 — 仅保留100%胜率股票")
print("=" * 70)

pools = [
    ("池1 涨停前日阴线买", r'C:\Users\Administrator\pool_yin.json', check_pool1),
    ("池2 涨停量阴线买",   r'C:\Users\Administrator\pool_yin2.json', check_pool23),
    ("池3 涨停量阳K线买",  r'C:\Users\Administrator\pool_yang3.json', check_pool23),
]

results = {}
for pool_name, json_path, check_fn in pools:
    print(f"\n--- {pool_name} ---")
    stocks = json.load(open(json_path, 'r', encoding='utf-8'))
    print(f"  原池: {len(stocks)}只")

    passed = []
    failed = []
    for s in stocks:
        code = s['code']; prefix = s['prefix']
        if pool_name.startswith("池1"):
            result, msg = check_fn(code, prefix)
            if result:
                passed.append(result)
            else:
                failed.append((code, msg))
        else:
            yin_r, yang_r, msgs = check_fn(code, prefix)
            if pool_name == "池2 涨停量阴线买":
                if yin_r:
                    passed.append(yin_r)
                else:
                    failed.append((code, msgs[0]))
            else:  # 池3
                if yang_r:
                    passed.append(yang_r)
                else:
                    failed.append((code, msgs[1]))

    # 打分排序
    def score_pool1(s):
        sc = min(30,s['total']*5) + min(30,s['avg_ret']*2) + min(20,max(0,s['min_ret']-8)*5)
        if s['recent_30']>0: sc+=10
        if s['days_ago']<=10: sc+=10
        s['score']=round(sc,1)
        return s

    def score_pool23(s):
        sc = min(30,s['total']*4) + min(25,s['avg_cons']*5) + min(20,s['avg_ret'])
        if s['days_ago']<=10: sc+=10
        if s['recent_30']>0: sc+=15
        s['score']=round(sc,1)
        return s

    if pool_name.startswith("池1"):
        passed = [score_pool1(s) for s in passed]
        passed.sort(key=lambda x: x['score'], reverse=True)
    else:
        passed = [score_pool23(s) for s in passed]
        passed.sort(key=lambda x: x['score'], reverse=True)

    print(f"  通过: {len(passed)}只 | 淘汰: {len(failed)}只")
    if failed:
        print(f"  淘汰名单:")
        for code, reason in failed:
            print(f"    {code}: {reason}")
    results[pool_name] = (passed, failed)

# 写入更新
print(f"\n{'='*70}")
print(f"  更新数据文件")
print(f"{'='*70}")

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

json_paths = {
    "池1 涨停前日阴线买": (r'C:\Users\Administrator\pool_yin.json', 'ZTQRYXM.blk'),
    "池2 涨停量阴线买":   (r'C:\Users\Administrator\pool_yin2.json', 'ZTLYXMR.blk'),
    "池3 涨停量阳K线买":  (r'C:\Users\Administrator\pool_yang3.json', 'ZTLYKXMR.blk'),
}

for pool_name, (jpath, blk_fn) in json_paths.items():
    passed, failed = results[pool_name]
    # JSON
    json.dump(passed, open(jpath, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    # BLK
    lines = [f"{'1' if s['prefix']=='sh' else '0'}{s['code']}" for s in passed]
    content = ('\r\n' + '\r\n'.join(lines)).encode('gbk')
    with open(os.path.join(BLOCKNEW, blk_fn), 'wb') as f:
        f.write(content)
    print(f"  {pool_name}: {len(passed)}只 -> {blk_fn} + JSON")

# 也更新临时条件股（放最新池1的）
if results["池1 涨停前日阴线买"][0]:
    p1 = results["池1 涨停前日阴线买"][0]
    lines = [f"{'1' if s['prefix']=='sh' else '0'}{s['code']}" for s in p1]
    content = ('\r\n' + '\r\n'.join(lines)).encode('gbk')
    with open(os.path.join(BLOCKNEW, 'tjg.blk'), 'wb') as f:
        f.write(content)
    print(f"  临时条件股(tjg.blk): {len(p1)}只 (涨停前日阴线买)")

# 删缓存
clr = os.path.join(BLOCKNEW, 'blocknew.clr')
if os.path.exists(clr):
    os.remove(clr)

print(f"\n{'='*70}")
for pool_name, (passed, failed) in results.items():
    print(f"  {pool_name}: {len(passed)}只 ✓ ({len(failed)}只淘汰)")
print(f"{'='*70}")
print("完成！请重启通达信查看。")
