# -*- coding: utf-8 -*-
"""
全A回测建池 (手动执行, 按需运行)
=============================================
池1 → build_pool1()  → ZTQRYXM.blk + pool_yin.json  → 涨停前日阴线买
    条件: 量比重复+L2-1阴线→L2+1涨>8% 胜率100%

池2 → build_pool23()(yin) → ZTLYXMR.blk + pool_yin2.json → 涨停量阴线买
    条件: 同量回调+T3阴线→T3后涨幅>8% 胜率100%

池3 → build_pool23()(yang) → ZTLYKXMR.blk + pool_yang3.json → 涨停量阳K线买
    条件: 同量回调+T3阳线→T3后涨幅>8% 胜率100%
=============================================
每日信号扫描: daily_pool_signal.py (定时任务自动)
"""
import os, struct, sys, json
from datetime import date

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

TDX_PATH = r"C:\new_tdx"
TOL_YANG = 0.10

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

def vol_match(v, v0):
    return abs(v-v0)/max(v0,1) <= TOL_YANG

# 池1
def build_pool1(tdx_dirs):
    pool = []; scanned = 0
    for prefix, lday_dir in tdx_dirs.items():
        if not os.path.exists(lday_dir): continue
        for fname in os.listdir(lday_dir):
            if not fname.endswith('.day'): continue
            code = fname.replace('.day','').replace(prefix,'')
            if len(code)!=6 or not code.isdigit(): continue
            if code.startswith('688'): continue
            if prefix=='sh' and code[:3] not in ('600','601','603','605'): continue
            if prefix=='sz' and code[:3] not in ('000','001','002','003','300'): continue
            fpath = os.path.join(lday_dir, fname)
            rec = read_day(fpath)
            if len(rec) < 120: continue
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
                    if abs(l2p-l1p)/max(l1p,0.01) > 0.10: continue
                    if rec[l2-1]['close'] >= rec[l2-1]['open']: continue
                    cl2p1 = rec[l2+1]['close'] if l2+1<n else None
                    ret = (cl2p1-rec[l2-1]['close'])/rec[l2-1]['close']*100 if cl2p1 and rec[l2-1]['close']>0 else None
                    yin_pats.append({'l2_idx':l2, 'ret':ret, 'hit': ret is not None and ret>8})
            if len(yin_pats) < 5: continue  # 最少5次信号
            last = yin_pats[-1]
            da = n-1-last['l2_idx']
            if da>90: continue
            valid = [p for p in yin_pats if p['ret'] is not None]
            if not valid: continue
            hit = sum(1 for p in valid if p['hit'])
            if hit/len(valid)*100 < 100: continue
            rets = [p['ret'] for p in valid if p['ret'] is not None]
            r30 = sum(1 for p in yin_pats if n-1-p['l2_idx']<=30)
            pool.append({'code':code, 'prefix':prefix, 'total':len(yin_pats),
                'avg_ret':round(sum(rets)/len(rets),1) if rets else 0,
                'min_ret':round(min(rets),1) if rets else 0,
                'days_ago':da, 'recent_30':r30})
            scanned+=1
            if scanned%500==0: print(f"  池1进度: {scanned}只 | 入池:{len(pool)}只")
    for s in pool:
        sc = min(30,s['total']*5) + min(30,s['avg_ret']*2) + min(20,max(0,s['min_ret']-8)*5)
        if s['recent_30']>0: sc+=10
        if s['days_ago']<=10: sc+=10
        s['score']=round(sc,1)
    pool.sort(key=lambda x:x['score'], reverse=True)
    print(f"  池1完成: {len(pool)}只")
    return pool

# 池2&3
def build_pool23(tdx_dirs):
    pool_yin = []; pool_yang = []; scanned = 0
    for prefix, lday_dir in tdx_dirs.items():
        if not os.path.exists(lday_dir): continue
        for fname in os.listdir(lday_dir):
            if not fname.endswith('.day'): continue
            code = fname.replace('.day','').replace(prefix,'')
            if len(code)!=6 or not code.isdigit(): continue
            if code.startswith('688'): continue
            if prefix=='sh' and code[:3] not in ('600','601','603','605'): continue
            if prefix=='sz' and code[:3] not in ('000','001','002','003','300'): continue
            fpath = os.path.join(lday_dir, fname)
            rec = read_day(fpath)
            if len(rec) < 120: continue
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
                        if not vol_match(v3,v1): continue
                        c3=rec[t3]['close']
                        if c3>=c1: continue
                        # T3后10天内涨幅>8%
                        best_ret = None
                        for k in range(t3+1, min(t3+10,n)):
                            gain = (rec[k]['close']-c3)/c3*100
                            if gain > 8:
                                best_ret = gain
                                break
                        if best_ret is None: continue
                        t3_yin = rec[t3]['close'] < rec[t3]['open']
                        if best is None or best_ret>best['ret']:
                            best={'t3':t3, 'ret':best_ret, 'yin':t3_yin}
                if best: t0_events[t0]=best

            if len(t0_events) < 3: continue
            lt = max(t0_events.keys())
            da = n-1-lt
            if da>90: continue

            def stat(events_filter):
                evts = {k:v for k,v in t0_events.items() if events_filter(v)}
                if len(evts) < 3: return None
                lt2 = max(evts.keys())
                if n-1-lt2>90: return None
                ret_list = [e['ret'] for e in evts.values()]
                r30 = sum(1 for t in evts if n-1-t<=30)
                return {'total':len(evts), 'avg_ret':round(sum(ret_list)/len(ret_list),1),
                    'min_ret':round(min(ret_list),1), 'days_ago':n-1-lt2, 'recent_30':r30}

            yin_s = stat(lambda e: e['yin'])
            yang_s = stat(lambda e: not e['yin'])

            if yin_s:
                yin_s.update({'code':code, 'prefix':prefix})
                pool_yin.append(yin_s)
            if yang_s:
                yang_s.update({'code':code, 'prefix':prefix})
                pool_yang.append(yang_s)

            scanned+=1
            if scanned%500==0: print(f"  池23进度: {scanned}只 | 阴:{len(pool_yin)} 阳:{len(pool_yang)}")

    def score_and_sort(p):
        for s in p:
            sc = min(30,s['total']*4) + min(40,s['avg_ret']*2)
            if s['days_ago']<=10: sc+=10
            if s['recent_30']>0: sc+=15
            s['score']=round(sc,1)
        p.sort(key=lambda x:x['score'], reverse=True)
        return p

    print(f"  池2(阴线): {len(pool_yin)}只 | 池3(阳线): {len(pool_yang)}只")
    return score_and_sort(pool_yin), score_and_sort(pool_yang)

def write_blk(fn, stocks, blk_dir):
    """TDX格式: 前导CRLF + 股票分隔CRLF + 最后无CRLF"""
    lines = [f"{'1' if s['prefix']=='sh' else '0'}{s['code']}" for s in stocks]
    content = ('\r\n' + '\r\n'.join(lines)).encode('gbk')
    fp = os.path.join(blk_dir, fn)
    with open(fp, 'wb') as f:
        f.write(content)
    print(f"  写入 {fn}: {len(lines)}只 ({len(content)}B)")

def main():
    today = date.today()
    print(f"{'='*70}")
    print(f"  三池全A回测 - {today.isoformat()}")
    print(f"{'='*70}")

    tdx_dirs = {
        'sh': os.path.join(TDX_PATH, 'vipdoc', 'sh', 'lday'),
        'sz': os.path.join(TDX_PATH, 'vipdoc', 'sz', 'lday'),
    }
    blk_dir = os.path.join(TDX_PATH, "T0002", "blocknew")

    # 池1
    print(f"\n--- 池1: 涨停前日阴线买 ---")
    p1 = build_pool1(tdx_dirs)

    # 池2&3
    print(f"\n--- 池2/3: 涨停量阴线买 / 涨停量阳K线买 ---")
    p2, p3 = build_pool23(tdx_dirs)

    # 写入BLK (不写cfg!)
    print(f"\n--- 写BLK文件 ---")
    write_blk('ZTQRYXM.blk', p1, blk_dir)
    write_blk('ZTLYXMR.blk', p2, blk_dir)
    write_blk('ZTLYKXMR.blk', p3, blk_dir)
    write_blk('ZTLYKXM.blk', p3, blk_dir)   # TDX截断版

    # 保存JSON
    json.dump(p1, open(r'C:\Users\Administrator\pool_yin.json','w',encoding='utf-8'), ensure_ascii=False, indent=2)
    json.dump(p2, open(r'C:\Users\Administrator\pool_yin2.json','w',encoding='utf-8'), ensure_ascii=False, indent=2)
    json.dump(p3, open(r'C:\Users\Administrator\pool_yang3.json','w',encoding='utf-8'), ensure_ascii=False, indent=2)

    print(f"\n{'='*70}")
    print(f"  三池回测完成")
    print(f"  ① 涨停前日阴线买: {len(p1)}只")
    print(f"  ② 涨停量阴线买:   {len(p2)}只")
    print(f"  ③ 涨停量阳K线买:  {len(p3)}只")
    print(f"{'='*70}")

if __name__ == '__main__':
    main()
