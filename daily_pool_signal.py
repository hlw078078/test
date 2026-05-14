# -*- coding: utf-8 -*-
"""
每日14:40信号扫描 (定时任务: 股票池信号1440)
=============================================
池1 → scan_pool1()  → pool_yin.json  → 涨停前日阴线买 (量比重复+今日收阴)
池2 → scan_pool23() → pool_yin2.json → 涨停量阴线买   (今日量≈T1量±10%+收阴)
池3 → scan_pool23() → pool_yang3.json→ 涨停量阳K线买  (今日量≈T1量±10%+收阳)
=============================================
建池回测: _rebuild_pools.py (手动执行)
"""
import os, struct, sys, json
from datetime import date, datetime

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

TDX_PATH = r"C:\new_tdx"
HISTORY_FILE = r'C:\Users\Administrator\signal_history.json'

def load_history():
    """读取历史推荐记录, 返回已推荐过的股票代码set"""
    if not os.path.exists(HISTORY_FILE): return set()
    try:
        data = json.load(open(HISTORY_FILE, encoding='utf-8'))
        return set(data.get('codes', []))
    except: return set()

def save_history(codes):
    """追加今日推荐到历史记录"""
    old = set()
    if os.path.exists(HISTORY_FILE):
        try:
            data = json.load(open(HISTORY_FILE, encoding='utf-8'))
            old = set(data.get('codes', []))
        except: pass
    old.update(codes)
    json.dump({'codes': sorted(old), 'updated': date.today().isoformat()},
              open(HISTORY_FILE, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

JSON_FILES = {
    '涨停前日阴线买': r'C:\Users\Administrator\pool_yin.json',
    '涨停量阴线买':   r'C:\Users\Administrator\pool_yin2.json',
    '涨停量阳K线买':  r'C:\Users\Administrator\pool_yang3.json',
}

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

def scan_pool1(stocks):
    """涨停前日阴线买: 今日量比≈涨停前量比(±25%) + 今日收阴"""
    signals = []
    for code, prefix in stocks:
        fpath = os.path.join(TDX_PATH, 'vipdoc', prefix, 'lday', f'{prefix}{code}.day')
        if not os.path.exists(fpath): continue
        rec = read_day(fpath); vr = get_vr(rec)
        if len(rec) < 120: continue
        n = len(rec); cp = code[:2]
        ld = [i for i in range(1,n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]
        if not ld: continue
        ll = ld[-1]; ds = n-1-ll
        if ds > 15: continue
        lv = vr[ll-1] if ll>=1 else None
        if lv is None: continue
        tv = vr[-1]; td = rec[-1]
        if td['close'] >= td['open']: continue  # 今日收阴才信号
        diff = abs(tv-lv)/max(lv,0.01)
        if diff <= 0.10:
            tgt = round(td['close']*1.1, 2)
            signals.append({'code':code,'price':td['close'],'vr':round(tv,2),
                'vr_target':round(lv,2),'diff':round(diff*100,1),'days':ds,'target':tgt})
    return signals

def scan_pool23(stocks):
    """涨停量阴线/阳K线买: 今日量≈近次涨停日量(±50%)"""
    signals = []
    for code, prefix in stocks:
        fpath = os.path.join(TDX_PATH, 'vipdoc', prefix, 'lday', f'{prefix}{code}.day')
        if not os.path.exists(fpath): continue
        rec = read_day(fpath)
        if len(rec) < 120: continue
        n = len(rec); cp = code[:2]
        ld = [i for i in range(1,n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]
        if not ld: continue
        lt = ld[-1]; ds = n-1-lt
        if ds > 20: continue
        v0 = rec[lt]['volume']
        if v0 <= 0: continue
        # T1 = 涨停后第一个交易日, 今日量对T1量(±8%)
        t1_idx = lt + 1
        if t1_idx >= n: continue
        v1 = rec[t1_idx]['volume']
        if v1 <= 0: continue
        tv = rec[-1]['volume']; tc = rec[-1]['close']
        vd = abs(tv-v1)/max(v1,1)
        if vd <= 0.10:
            tgt = round(tc*1.1, 2)
            signals.append({'code':code,'price':tc,'v_diff':round(vd*100,1),'days':ds,'target':tgt})
    return signals

def main():
    today = date.today(); now = datetime.now().strftime('%H:%M')
    print(f"{'='*70}")
    print(f"  三池每日扫描 - {today.isoformat()} {now}")
    print(f"{'='*70}")

    history = load_history()
    if history:
        print(f"  历史推荐股票: {len(history)}只 (已排除)")

    all_signals = []  # 统一汇总

    for pool_name, json_path in JSON_FILES.items():
        stocks = []
        if os.path.exists(json_path):
            data = json.load(open(json_path, encoding='utf-8'))
            stocks = [(s['code'], 'sh' if s['code'].startswith('6') else 'sz') for s in data]

        scan_fn = scan_pool1 if pool_name == '涨停前日阴线买' else scan_pool23
        sigs = scan_fn(stocks)

        # 给每个信号标记池名
        for s in sigs:
            s['pool'] = pool_name

        print(f"  【{pool_name}】({len(stocks)}只) → {len(sigs)}个信号")
        if sigs:
            sigs.sort(key=lambda x: x.get('diff', x.get('v_diff', 999)))
            for s in sigs:
                mkt = 'SH' if s['code'].startswith('6') else 'SZ'
                info = f"量比{s['vr']:.1f}x(偏{s['diff']:.0f}%)" if 'vr' in s else f"量偏{s['v_diff']:.0f}%"
                print(f"    {mkt}.{s['code']} {s['price']:.2f}  {info} 距{s['days']}天")
        all_signals.extend(sigs)

    # ─── 统一推荐汇总 ───
    print(f"\n{'='*70}")
    print(f"  ★ 今日推荐（每池最多1只）")
    print(f"{'='*70}")

    # 过滤历史已推荐过的股票
    new_signals = [s for s in all_signals if s['code'] not in history]
    filtered = len(all_signals) - len(new_signals)
    if filtered:
        print(f"  (已过滤{filtered}只历史推荐过的股票)")

    if not new_signals:
        print(f"\n  今日三个池子均无新信号。")
    else:
        # 每池最多选1只最优（偏差最小）
        pool_order = {'涨停前日阴线买': 1, '涨停量阴线买': 2, '涨停量阳K线买': 3}
        best_per_pool = {}
        for s in new_signals:
            p = s['pool']
            dev = s.get('diff', s.get('v_diff', 999))
            if p not in best_per_pool or dev < best_per_pool[p][0]:
                best_per_pool[p] = (dev, s)

        picks = [v[1] for v in best_per_pool.values()]
        picks.sort(key=lambda x: pool_order.get(x['pool'], 9))

        print(f"  精选{len(picks)}只:\n")
        for i, s in enumerate(picks, 1):
            mkt = 'SH' if s['code'].startswith('6') else 'SZ'
            pool_tag = s['pool']
            if 'vr' in s:
                detail = f"量比{s['vr']:.1f}x(偏{s['diff']:.0f}%)"
            else:
                detail = f"量偏{s['v_diff']:.0f}%"
            print(f"  {i:2d}. [{pool_tag}] {mkt}.{s['code']} {s['price']:.2f}  {detail} 距{s['days']}天 目标{s['target']:.2f}")

        # 保存今日推荐到历史记录（只记精选的）
        today_codes = [s['code'] for s in picks]
        save_history(today_codes)
        print(f"  (已记录{len(today_codes)}只到历史, 下次不再推荐)")

    print(f"\n{'='*70}")
    print(f"  扫描完成")
    print(f"{'='*70}")

if __name__ == '__main__':
    main()
