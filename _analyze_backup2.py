# -*- coding: utf-8 -*-
"""分析gs_bak中的备份cfg确定条目格式"""
import os

BAK = r'C:\new_tdx\T0002\gs_bak'

# 先看早期的 - 120字节应该只有2个板块
print("=== 20260419 (120字节) ===")
raw = open(os.path.join(BAK, '20260419_blocknew.cfg'), 'rb').read()
print(f"大小: {len(raw)}字节")
print("按60字节/条目:")
for i in range(len(raw)//60):
    entry = raw[i*60:(i+1)*60]
    name = entry[:30].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[30:60].rstrip(b'\x00').decode('ascii', errors='replace')
    print(f"  [{i}] [{name}] -> [{fn}].blk")

# 看480字节 - 8个板块
print("\n=== 20260430 (480字节) ===")
raw = open(os.path.join(BAK, '20260430_blocknew.cfg'), 'rb').read()
print(f"大小: {len(raw)}字节 (60*{len(raw)//60}, 72*{len(raw)//72})")
print("按60字节:")
for i in range(len(raw)//60):
    entry = raw[i*60:(i+1)*60]
    name = entry[:30].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[30:60].rstrip(b'\x00').decode('ascii', errors='replace')
    if name.strip() or fn.strip():
        print(f"  [{i}] [{name}] -> [{fn}].blk")

# 看600字节 - 10个板块
print("\n=== 20260506 (600字节) ===")
raw = open(os.path.join(BAK, '20260506_blocknew.cfg'), 'rb').read()
print(f"大小: {len(raw)}字节")
for i in range(len(raw)//60):
    entry = raw[i*60:(i+1)*60]
    name = entry[:30].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[30:60].rstrip(b'\x00').decode('ascii', errors='replace')
    if name.strip() or fn.strip():
        print(f"  [{i}] [{name}] -> [{fn}].blk")

# 看最大的 - 1560字节
print("\n=== 20260415 (1560字节) ===")
raw = open(os.path.join(BAK, '20260415_blocknew.cfg'), 'rb').read()
print(f"大小: {len(raw)}字节 (60*{len(raw)//60})")
for i in range(len(raw)//60):
    entry = raw[i*60:(i+1)*60]
    name = entry[:30].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[30:60].rstrip(b'\x00').decode('ascii', errors='replace')
    if name.strip() or fn.strip():
        print(f"  [{i}] [{name}] -> [{fn}].blk")
