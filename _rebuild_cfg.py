# -*- coding: utf-8 -*-
"""
重建blocknew.cfg，使用精确格式。
通达信blocknew.cfg格式: 每个条目72字节
  bytes 0-35:  显示名(GBK, 不足补0)
  bytes 36-71: 文件名(ASCII, 不含.blk, 不足补0)
共计10个槽位 = 720字节
"""
import os

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

# 所有需要注册的板块: (显示名, 文件名)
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
for display, filename in pairs:
    name_enc = display.encode('gbk')
    file_enc = filename.encode('ascii')

    entry = bytearray(72)
    # 显示名(前36字节)
    entry[0:len(name_enc)] = name_enc
    # 文件名(36-71字节)
    entry[36:36+len(file_enc)] = file_enc

    entries.extend(entry)
    print(f"  条目: [{display}] ({len(name_enc)}bytes) -> [{filename}].blk")

# 补齐到720字节
entries += b'\x00' * (720 - len(entries))
print(f"\n总大小: {len(entries)}字节, {len(pairs)}个板块")

# 写入
cfg_path = os.path.join(BLOCKNEW, 'blocknew.cfg')
with open(cfg_path, 'wb') as f:
    f.write(bytes(entries))
print(f"已写入: {cfg_path}")

# 验证
raw = open(cfg_path, 'rb').read()
print(f"\n验证 ({len(raw)}字节):")
for i in range(10):
    entry = raw[i*72:(i+1)*72]
    name = entry[:36].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[36:72].rstrip(b'\x00').decode('ascii', errors='replace')
    has_data = bool(name.strip()) or bool(fn.strip())
    status = '' if has_data else '(空)'
    if name:
        print(f"  [{i}] {name} -> {fn}.blk {status}")

# 删除clr缓存
clr_path = os.path.join(BLOCKNEW, 'blocknew.clr')
if os.path.exists(clr_path):
    os.remove(clr_path)
    print(f"\n已删除: blocknew.clr (缓存)")

print("\n完成! 请重启通达信，在自定义板块中查看。")
print("提示: 如果还没有显示，打开 工具->用户板块设置 看能否找到。")
