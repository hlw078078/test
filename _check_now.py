# -*- coding: utf-8 -*-
import os

# 1. 检查blocknew.cfg
raw = open(r'C:\new_tdx\T0002\blocknew\blocknew.cfg', 'rb').read()
print(f"blocknew.cfg 大小: {len(raw)}字节\n")
n = len(raw) // 72
for i in range(n):
    entry = raw[i*72:(i+1)*72]
    name = entry[:36].rstrip(b'\x00').decode('gbk', errors='replace').strip().replace('\x00','')
    fn = entry[36:72].rstrip(b'\x00').decode('ascii', errors='replace').strip().replace('\x00','')
    print(f"  [{i}] 显示名: [{name}]  文件名: [{fn}].blk")

# 2. 检查三个BLK文件
print("\n三个目标BLK文件:")
for fn in ['ZTQRYXM.blk', 'ZTLYXMR.blk', 'ZTLYKXMR.blk']:
    fp = os.path.join(r'C:\new_tdx\T0002\blocknew', fn)
    if os.path.exists(fp):
        size = os.path.getsize(fp)
        content = open(fp, 'rb').read()
        lines = content.decode('gbk', errors='replace').strip().split('\r\n')
        lines = [l for l in lines if l]
        print(f"  {fn} 存在({size}字节) {len(lines)}只股票")
        if lines:
            print(f"    前3只: {', '.join(lines[:3])}")
    else:
        print(f"  {fn} 不存在!")
