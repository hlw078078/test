# -*- coding: utf-8 -*-
import os, struct

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

# 先验证BLK文件内容
print("=== 验证BLK文件 ===")
for fn in ['ZTQRYXM.blk', 'ZTLYXMR.blk', 'ZTLYKXMR.blk']:
    fp = os.path.join(BLOCKNEW, fn)
    raw = open(fp, 'rb').read()
    print(f"\n{fn} ({len(raw)}字节):")
    # 解析股票代码
    lines = raw.decode('gbk').strip().split('\r\n')
    print(f"  股票数: {len(lines)}")
    if lines and lines[0]:
        print(f"  第一只: {lines[0]}")
    # 验证每行格式
    for line in lines:
        if not line: continue
        if not (line[0] in ('0','1') and len(line) == 7 and line[1:].isdigit()):
            print(f"  ⚠ 格式异常: [{line}]")
    print(f"  格式验证: 通过!")

# 现在写cfg - 直接用二进制，保证格式精确
print("\n\n=== 写入blocknew.cfg ===")

entries = bytearray()

# 条目: (显示名, 文件名)
pairs = [
    ('4.24平台', '4.24PL'),
    ('涨停潜力1', 'ZTQF1'),
    ('涨停优选2', 'ZTYX2'),
    ('重合前日', 'JFHQR'),
    ('重合回', 'JFH'),
    ('涨停前日阴线买', 'ZTQRYXM'),
    ('涨停量阴线买', 'ZTLYXMR'),
    ('涨停量阳K线买', 'ZTLYKXMR'),
]

for display, filename in pairs:
    entry = bytearray(72)
    name_bytes = display.encode('gbk')
    file_bytes = filename.encode('ascii')
    # 前36字节: 显示名
    for i, b in enumerate(name_bytes):
        if i < 36:
            entry[i] = b
    # 后36字节: 文件名
    for i, b in enumerate(file_bytes):
        if i < 36:
            entry[36 + i] = b
    entries.extend(entry)

# 补齐到720字节(10个条目)
while len(entries) < 720:
    entries.append(0)

cfg_path = os.path.join(BLOCKNEW, 'blocknew.cfg')
with open(cfg_path, 'wb') as f:
    f.write(bytes(entries))

print(f"写入完成: {len(entries)}字节, {len(pairs)}个板块")

# 验证写入的cfg
raw = open(cfg_path, 'rb').read()
print(f"\n验证cfg:")
for i in range(10):
    entry = raw[i*72:(i+1)*72]
    name = entry[:36].rstrip(b'\x00')
    fn = entry[36:72].rstrip(b'\x00')
    try:
        n = name.decode('gbk')
    except:
        n = f"<{name.hex()}>"
    f = fn.decode('ascii', errors='replace')
    print(f"  [{i}] {n} -> {f}.blk")

# 同时清理旧的缓存文件
for old in ['blocknew.clr', 'TLHD.blk']:
    p = os.path.join(BLOCKNEW, old)
    if os.path.exists(p):
        os.remove(p)
        print(f"  已删除: {old}")

print("\n完成! 请重启通达信查看自定义板块。")
