# -*- coding: utf-8 -*-
"""深度分析通达信cfg格式"""
import os

BAK = r'C:\new_tdx\T0002\gs_bak'
BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

# 1. 看20260415备份(26个板块，最丰富的样本)
print("=== 20260415_blocknew.cfg (1560字节) ===")
raw = open(os.path.join(BAK, '20260415_blocknew.cfg'), 'rb').read()

# 尝试不同条目大小，看哪个能完整解析
for entry_size in [40, 48, 52, 56, 60, 64, 72, 80, 120]:
    if len(raw) % entry_size == 0:
        n = len(raw) // entry_size
        print(f"\n按{entry_size}字节/条目 ({n}个):")
        for i in range(min(n, 8)):
            entry = raw[i*entry_size:(i+1)*entry_size]
            # 尝试不同的name/file分界
            for split in [entry_size-10, entry_size-12, entry_size-8, entry_size-6]:
                if split <= 0: continue
                name_part = entry[:split].rstrip(b'\x00')
                fn_part = entry[split:entry_size].rstrip(b'\x00')
                try:
                    name = name_part.decode('gbk')
                    fn = fn_part.decode('ascii')
                    if name and not name.startswith('\x00') and fn:
                        print(f"  [{i}] {split}+{entry_size-split}: [{name}] -> [{fn}].blk")
                        break
                except:
                    pass

# 2. 直接看20260415条目0的精确结构
print(f"\n\n=== 精确解析20260415条目0 ===")
entry0 = raw[:60]
print(f"全部60字节hex:")
for i in range(0, 60, 16):
    print(f"  {i:02d}: {' '.join(f'{b:02x}' for b in entry0[i:i+16])}")

# 找文件名开始位置 - 搜索ASCII字符
print("\n搜索ASCII文件名位置:")
for i in range(60):
    # 检查是否连续ASCII字母开始
    chunk = entry0[i:i+12]
    ascii_chars = ''.join(chr(b) for b in chunk if 65 <= b <= 90 or 97 <= b <= 122 or 48 <= b <= 57 or b == 46)
    if len(ascii_chars) >= 4:
        print(f"  位置{i}: 可能是文件名起点 [{''.join(chr(b) if 32<=b<127 else '.' for b in chunk)}]")

# 3. 看1560字节备份的全部条目(确保所有条目格式一致)
print(f"\n\n=== 20260415 全部条目 ===")
for i in range(len(raw)//60):
    entry = raw[i*60:(i+1)*60]
    name = entry[:50].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[50:60].rstrip(b'\x00').decode('ascii', errors='replace')
    if name.strip() or fn.strip():
        print(f"  [{i}] [{name}] -> [{fn}].blk")
