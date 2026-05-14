# -*- coding: utf-8 -*-
"""精确分析备份cfg确定条目格式"""
import os

BAK = r'C:\new_tdx\T0002\gs_bak'

raw = open(os.path.join(BAK, '20260506_blocknew.cfg'), 'rb').read()
print(f"600字节备份, 条目数: {len(raw)//60} (按60B)")

# 查看条目0的精确hex
entry0 = raw[:60]
print(f"\n条目0 (60字节) hex:")
print(' '.join(f'{b:02x}' for b in entry0[:40]))
print(' '.join(f'{b:02x}' for b in entry0[40:60]))

# 看显示名部分截止到哪儿
print("\n条目0分界测试:")
for split in [30, 32, 36, 40]:
    disp = entry0[:split].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry0[split:60].rstrip(b'\x00').decode('ascii', errors='replace')
    print(f"  {split}+{60-split}: name=[{disp}] ({len(entry0[:split].rstrip(b'\x00'))}B) -> [{fn}].blk ({len(entry0[split:60].rstrip(b'\x00'))}B)")

# 查看条目2(应该是"涨停潜力1"的完整条目)
entry2 = raw[120:180]
print(f"\n条目2 (120-180) hex:")
print(' '.join(f'{b:02x}' for b in entry2[:40]))
print(' '.join(f'{b:02x}' for b in entry2[40:60]))

print("\n条目2分界测试:")
for split in [30, 32, 36, 40]:
    disp = entry2[:split].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry2[split:60].rstrip(b'\x00').decode('ascii', errors='replace')
    print(f"  {split}+{60-split}: name=[{disp}] ({len(entry2[:split].rstrip(b'\x00'))}B) -> [{fn}].blk ({len(entry2[split:60].rstrip(b'\x00'))}B)")

# 查看条目4(应该是"涨停优选2")
entry4 = raw[240:300]
print(f"\n条目4 (240-300) hex:")
print(' '.join(f'{b:02x}' for b in entry4[:40]))
print("\n条目4分界:")
for split in [30, 32, 36, 40]:
    disp = entry4[:split].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry4[split:60].rstrip(b'\x00').decode('ascii', errors='replace')
    print(f"  {split}+{60-split}: name=[{disp}] -> [{fn}].blk")
