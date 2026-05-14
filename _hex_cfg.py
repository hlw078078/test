# -*- coding: utf-8 -*-
"""详细hex检查cfg和BLK文件"""
import os

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

# 1. cfg文件精确hex
print("=== blocknew.cfg 每72字节条目 ===")
raw = open(os.path.join(BLOCKNEW, 'blocknew.cfg'), 'rb').read()
for i in range(min(8, len(raw)//72)):
    entry = raw[i*72:(i+1)*72]
    name_b = entry[:36]
    file_b = entry[36:72]
    print(f"\n条目[{i}]:")
    print(f"  显示名 hex: {' '.join(f'{b:02x}' for b in name_b[:20])}")
    print(f"  文件名 hex: {' '.join(f'{b:02x}' for b in file_b[:12])}")
    name_str = name_b.rstrip(b'\x00').decode('gbk', errors='replace')
    file_str = file_b.rstrip(b'\x00').decode('ascii', errors='replace')
    print(f"  显示名: [{name_str}] ({len(name_b.rstrip(b'\x00'))}B)")
    print(f"  文件名: [{file_str}]")

# 2. 比较新旧BLK文件格式
print("\n=== 新旧BLK文件比较 ===")
new_blks = ['ZTQRYXM.blk', 'ZTLYXMR.blk', 'ZTLYKXMR.blk']
old_blks = ['4.24PL.blk', 'ZTQF1.blk', 'ZTYX2.blk', 'JFHQR.blk', 'JFH.blk']

for fn in old_blks + new_blks:
    fp = os.path.join(BLOCKNEW, fn)
    if not os.path.exists(fp): continue
    raw = open(fp, 'rb').read()
    print(f"\n{fn} ({len(raw)}字节):")
    # 显示原始hex
    print(f"  Hex: {' '.join(f'{b:02x}' for b in raw[:40])}")
    # 检查结尾
    print(f"  结尾: {' '.join(f'{b:02x}' for b in raw[-20:])}")
    # GBK解码
    try:
        content = raw.decode('gbk')
        lines = [l for l in content.strip().split('\r\n') if l]
        print(f"  股票数: {len(lines)}")
        if lines:
            print(f"  第一只: {lines[0]}")
            print(f"  最后一只: {lines[-1]}")
    except:
        print(f"  GBK解码失败")

# 3. 检查zxg.blk格式作为参考
print("\n=== zxg.blk (参考-官方格式) ===")
fp = os.path.join(BLOCKNEW, 'zxg.blk')
if os.path.exists(fp):
    raw = open(fp, 'rb').read()
    print(f"大小: {len(raw)}字节")
    print(f"开头: {' '.join(f'{b:02x}' for b in raw[:30])}")
    print(f"结尾: {' '.join(f'{b:02x}' for b in raw[-20:])}")
    content = raw.decode('gbk', errors='replace')
    lines = [l for l in content.strip().split('\r\n') if l]
    print(f"股票数: {len(lines)}")
    print(f"第一只: {lines[0] if lines else '无'}")
    # 检查每行格式
    for l in lines[:3]:
        print(f"  行: [{l}] ({len(l)}字)")

# 4. 检查是否有其他配置控制板块显示
print("\n=== 搜索其他板块配置文件 ===")
for root, dirs, files in os.walk(r'C:\new_tdx\T0002'):
    for f in files:
        if any(kw in f.lower() for kw in ['block', 'custom', 'user', 'scheme', 'tdxline']):
            fp = os.path.join(root, f)
            sz = os.path.getsize(fp)
            print(f"  {f} ({sz}字节)")
