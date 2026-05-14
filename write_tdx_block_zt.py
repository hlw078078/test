# -*- coding: utf-8 -*-
"""
将122只筛选结果写入通达信自定义板块 10RNZT（已注册）
同时写入26只现量≈T-1量的到新板块
"""
import os, struct

TDX_PATH = r"C:\new_tdx"
BLOCK_DIR = os.path.join(TDX_PATH, "T0002", "blocknew")

def read_day_file(filepath):
    records = []
    try:
        with open(filepath, 'rb') as f:
            while True:
                data = f.read(32)
                if len(data) < 32: break
                (dt, op, hi, lo, cl, amt, vol, _) = struct.unpack('iiiiifii', data)
                records.append({'date': str(dt), 'open': op/100, 'high': hi/100,
                                'low': lo/100, 'close': cl/100, 'volume': int(vol)})
    except: pass
    return records

def is_valid_a_share(prefix, code):
    if prefix == 'sh':
        return code[:3] in ('600','601','603','605','688','689')
    elif prefix == 'sz':
        return code[:3] in ('000','001','002','003','300','301')
    elif prefix == 'bj':
        return code[0] == '8' and code[1] not in ('8','9')
    return False

def get_all_stock_codes():
    base_dirs = [
        (os.path.join(TDX_PATH, "vipdoc", "sh", "lday"), "sh"),
        (os.path.join(TDX_PATH, "vipdoc", "sz", "lday"), "sz"),
        (os.path.join(TDX_PATH, "vipdoc", "bj", "lday"), "bj"),
    ]
    all_codes = []
    for lday_dir, prefix in base_dirs:
        if not os.path.exists(lday_dir): continue
        for fname in os.listdir(lday_dir):
            if not fname.endswith('.day'): continue
            code = fname.replace('.day', '').replace(prefix, '')
            if len(code) == 6 and code.isdigit() and is_valid_a_share(prefix, code):
                all_codes.append((f"{prefix}.{code}", prefix, code))
    return all_codes

def scan_all():
    all_codes = get_all_stock_codes()
    all_results = []
    for full_code, prefix, code in all_codes:
        fpath = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code}.day")
        records = read_day_file(fpath)
        if len(records) < 30: continue
        is_cyb = code[:2] in ('30','68')
        zt_th = 19.0 if is_cyb else 9.3
        limit_idx = []
        for j in range(max(1, len(records)-10), len(records)):
            pct = (records[j]['close']-records[j-1]['close'])/records[j-1]['close']*100
            if pct >= zt_th: limit_idx.append(j)
        if not limit_idx: continue
        zt_i = limit_idx[-1]
        if len(records)-1-zt_i >= 10: continue
        zt_day = records[zt_i]
        zt_vol = zt_day['volume']
        avg20 = sum(r['volume'] for r in records[max(0,zt_i-21):zt_i])/20
        if avg20 <= 0 or zt_vol/avg20 < 1.5: continue
        last = records[-1]
        if last['close'] < zt_day['open'] * 0.995: continue
        cur_vol = last['volume']
        if cur_vol > zt_vol * 0.55:
            if len(records) >= 2 and records[-2]['volume'] > zt_vol * 0.55: continue
        prev_vol = records[zt_i-1]['volume'] if zt_i >= 1 else 0
        vp = cur_vol / prev_vol if prev_vol > 0 else 0
        market = '1' if prefix == 'sh' else ('0' if prefix == 'sz' else '2')
        all_results.append((full_code, market, code, 0.8 <= vp <= 1.2))
    all_122 = [(c, m, cd) for c, m, cd, _ in all_results]
    matched_26 = [(c, m, cd) for c, m, cd, v in all_results if v]
    return all_122, matched_26

def write_block(filename, stock_list):
    filepath = os.path.join(BLOCK_DIR, filename)
    with open(filepath, 'wb') as f:
        for _, market, code in stock_list:
            f.write(f"{market}{code}\r\n".encode('ascii'))
    print(f"写入: {filename} ({len(stock_list)}只)")

if __name__ == "__main__":
    all_122, matched_26 = scan_all()

    # 26只现量≈T-1的排最前面，其余96只跟在后面
    matched_set = set((m, c) for _, m, c in matched_26)
    rest = [(fc, m, c) for fc, m, c in all_122 if (m, c) not in matched_set]
    ordered = matched_26 + rest
    print(f"排序: 前{len(matched_26)}只(现量≈T-1) + 后{len(rest)}只")

    write_block("10RNZT.blk", ordered)

    # 删除未注册的旧文件（避免混淆）
    for f in ['十日内涨停.blk', '十日涨停.blk']:
        fp = os.path.join(BLOCK_DIR, f)
        if os.path.exists(fp):
            os.remove(fp)
            print(f"删除: {f}")

    print(f"\n完成！请在通达信查看 '10RNZT' 板块（含{len(all_122)}只）")
    print(f"同时 {len(matched_26)} 只现量≈T-1的股票也在其中")
