# -*- coding: utf-8 -*-
# 详细检查cfg格式
raw = open(r'C:\new_tdx\T0002\blocknew\blocknew.cfg', 'rb').read()
print(f"文件大小: {len(raw)}字节")
print(f"\n原始字节转储:")
for i in range(8):
    entry = raw[i*72:(i+1)*72]
    name_b = entry[:36]
    file_b = entry[36:72]
    print(f"\n[{i}] 显示名bytes: {' '.join(f'{b:02x}' for b in name_b if b != 0)}")
    print(f"    文件名bytes: {' '.join(f'{b:02x}' for b in file_b if b != 0)}")
    # 检查编码
    try:
        name = name_b.rstrip(b'\x00').decode('gbk')
    except:
        name = f"<解码失败: {name_b[:20].hex()}>"
    fn = file_b.rstrip(b'\x00').decode('ascii', errors='replace')
    print(f"    显示名: [{name}] 文件名: [{fn}]")
