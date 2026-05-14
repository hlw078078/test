# -*- coding: utf-8 -*-
import json, os

# JSON
data = json.load(open(r'C:\Users\Administrator\pool_yin2.json', encoding='utf-8'))
codes = [s['code'] for s in data]
print(f"池2 JSON: {len(data)}只股票")
print(f"600152在JSON中: {'600152' in codes}")

if '600152' in codes:
    for s in data:
        if s['code'] == '600152':
            print(f"  数据: {s}")

# BLK
BLOCKNEW = r'C:\new_tdx\T0002\blocknew'
raw = open(os.path.join(BLOCKNEW, 'ZTLYXMR.blk'), 'rb').read()
content = raw.decode('gbk', errors='replace')
lines = [l for l in content.split('\r\n') if l]
print(f"\nZTLYXMR.blk: {len(lines)}只")
print(f"包含600152: {any('600152' in l for l in lines)}")
if lines:
    print(f"前10只: {lines[:10]}")

# 查cfg里池2指向哪个BLK
raw_cfg = open(os.path.join(BLOCKNEW, 'blocknew.cfg'), 'rb').read()
print(f"\ncfg条目:")
for i in range(len(raw_cfg)//60):
    entry = raw_cfg[i*60:(i+1)*60]
    name = entry[:50].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[50:60].rstrip(b'\x00').decode('ascii', errors='replace')
    if '量阴线' in name or 'LYX' in fn or 'ZTLYX' in fn:
        print(f"  [{i}] [{name}] -> [{fn}].blk")
