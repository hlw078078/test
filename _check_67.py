# -*- coding: utf-8 -*-
"""检查条目6和7的精确hex"""
raw = open(r'C:\new_tdx\T0002\blocknew\blocknew.cfg', 'rb').read()
print(f"文件大小: {len(raw)}字节\n")

# 条目6 (360-419)
print("=== 条目6 (bytes 360-419) ===")
e6 = raw[360:420]
print(' '.join(f'{b:02x}' for b in e6[:40]))
print(' '.join(f'{b:02x}' for b in e6[40:60]))
name6 = e6[:50].rstrip(b'\x00')
fn6 = e6[50:60].rstrip(b'\x00')
print(f"  显示名: [{name6.decode('gbk')}] ({len(name6)}B)")
print(f"  文件名: [{fn6.decode('ascii')}] ({len(fn6)}B)")

# 条目7 (420-479)
print("\n=== 条目7 (bytes 420-479) ===")
e7 = raw[420:480]
print(' '.join(f'{b:02x}' for b in e7[:40]))
print(' '.join(f'{b:02x}' for b in e7[40:60]))
name7 = e7[:50].rstrip(b'\x00')
fn7 = e7[50:60].rstrip(b'\x00')
print(f"  显示名: [{name7.decode('gbk')}] ({len(name7)}B)")
print(f"  文件名: [{fn7.decode('ascii')}] ({len(fn7)}B)")

# 检查BLK文件是否存在
import os
for fn in ['ZTLYXMR.blk', 'ZTLYKXMR.blk']:
    fp = os.path.join(r'C:\new_tdx\T0002\blocknew', fn)
    exists = os.path.exists(fp)
    size = os.path.getsize(fp) if exists else 0
    print(f"\n{fn}: 存在={exists}, {size}字节")
