# -*- coding: utf-8 -*-
"""清理cfg重复条目，只保留一份干净映射"""
import os

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

# 8个板块，按正确顺序
pairs = [
    ('4.24平台',     '4.24PL'),
    ('涨停潜力1',    'ZTQF1'),
    ('涨停优选2',    'ZTYX2'),
    ('重合前日',     'JFHQR'),
    ('重合回',       'JFH'),
    ('涨停前日阴线买', 'ZTQRYXM'),
    ('涨停量阴线买',   'ZTLYXMR'),
    ('涨停量阳K线买',  'ZTLYKXMR'),
]

entries = bytearray()
for display, fn in pairs:
    e = bytearray(60)
    d = display.encode('gbk')
    f = fn.encode('ascii')
    e[0:len(d)] = d
    e[50:50+len(f)] = f
    entries.extend(e)

cfg_path = os.path.join(BLOCKNEW, 'blocknew.cfg')
if os.path.exists(cfg_path):
    os.remove(cfg_path)
with open(cfg_path, 'wb') as f:
    f.write(bytes(entries))

print(f"写入blocknew.cfg: {len(entries)}字节, {len(pairs)}个板块")

# 验证
raw = open(cfg_path, 'rb').read()
for i in range(len(raw)//60):
    entry = raw[i*60:(i+1)*60]
    name = entry[:50].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[50:60].rstrip(b'\x00').decode('ascii', errors='replace')
    print(f"  [{i}] [{name}] -> [{fn}].blk")

# 删除缓存
clr = os.path.join(BLOCKNEW, 'blocknew.clr')
if os.path.exists(clr):
    os.remove(clr)
    print("\n已删除缓存")

print("\n完成！重启通达信查看。")
