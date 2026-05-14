# -*- coding: utf-8 -*-
"""分析备份cfg文件确定真正的条目大小"""
import os, glob

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

# 收集所有cfg备份文件
backups = sorted([f for f in os.listdir(BLOCKNEW) if f.endswith('.cfg') and f != 'blocknew.cfg'])

print("=== 备份cfg文件大小分析 ===")
for fn in backups:
    fp = os.path.join(BLOCKNEW, fn)
    sz = os.path.getsize(fp)
    print(f"  {fn}: {sz}字节 (可整除60={sz%60==0}, 72={sz%72==0})")

# 分析一个早期备份(120字节) - 当时只有2个板块
print("\n=== 120字节备份(20260419) - 应该只有2个板块 ===")
raw = open(os.path.join(BLOCKNEW, '20260419_blocknew.cfg'), 'rb').read()
print(f"大小: {len(raw)}字节")
# 按60字节分析
print("\n按60字节/条目:")
for i in range(len(raw)//60):
    entry = raw[i*60:(i+1)*60]
    name = entry[:30].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[30:60].rstrip(b'\x00').decode('ascii', errors='replace')
    print(f"  [{i}] name=[{name}] -> [{fn}].blk")

print("\n按72字节/条目:")
for i in range(len(raw)//72):
    entry = raw[i*72:(i+1)*72]
    name = entry[:36].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[36:72].rstrip(b'\x00').decode('ascii', errors='replace')
    print(f"  [{i}] name=[{name}] -> [{fn}].blk")

# 分析600字节备份(20260506) - 应该有很多板块
print("\n\n=== 600字节备份(20260506) - 较多板块 ===")
raw = open(os.path.join(BLOCKNEW, '20260506_blocknew.cfg'), 'rb').read()
print(f"大小: {len(raw)}字节 (60*{len(raw)//60})")
# 按60字节分析
for i in range(len(raw)//60):
    entry = raw[i*60:(i+1)*60]
    name = entry[:30].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[30:60].rstrip(b'\x00').decode('ascii', errors='replace')
    if name.strip() or fn.strip():
        print(f"  [{i}] name=[{name}] -> [{fn}].blk")
