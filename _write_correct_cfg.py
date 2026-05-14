# -*- coding: utf-8 -*-
"""
正确的blocknew.cfg格式：60字节/条目
  bytes 0-49: 显示名(GBK, null-padded)
  bytes 50-59: 文件名(ASCII, 不含.blk, null-padded)
"""
import os

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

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
    entry = bytearray(60)
    name_enc = display.encode('gbk')
    file_enc = filename.encode('ascii')
    entry[0:len(name_enc)] = name_enc
    entry[50:50+len(file_enc)] = file_enc
    entries.extend(entry)
    print(f"  [{display}] ({len(name_enc)}B) -> [{filename}].blk ({len(file_enc)}B)")

print(f"\n总条目: {len(pairs)}个, 总大小: {len(entries)}字节")

cfg_path = os.path.join(BLOCKNEW, 'blocknew.cfg')
if os.path.exists(cfg_path):
    os.remove(cfg_path)
with open(cfg_path, 'wb') as f:
    f.write(bytes(entries))

# 验证
raw = open(cfg_path, 'rb').read()
print(f"\n验证 ({len(raw)}字节):")
for i in range(len(raw)//60):
    entry = raw[i*60:(i+1)*60]
    name = entry[:50].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[50:60].rstrip(b'\x00').decode('ascii', errors='replace')
    if name.strip() or fn.strip():
        print(f"  [{i}] [{name}] -> [{fn}].blk")

# 删除clr缓存
clr = os.path.join(BLOCKNEW, 'blocknew.clr')
if os.path.exists(clr):
    os.remove(clr)
    print(f"\n已删除blocknew.clr")

# 也检查BLK文件是否需要前导CRLF
print("\n=== BLK文件格式检查 ===")
for fn in ['ZTQRYXM.blk', 'ZTLYXMR.blk', 'ZTLYKXMR.blk']:
    fp = os.path.join(BLOCKNEW, fn)
    raw = open(fp, 'rb').read()
    # 检查是否需要前导CRLF (旧版BLK都以0d 0a开头)
    starts_with_crlf = raw[:2] == b'\r\n'
    print(f"  {fn}: {len(raw)}B, 前导CRLF={starts_with_crlf}")
    # 修复: 如果BLK文件不以CRLF开头且不以CRLF结尾，修复它
    if not raw.endswith(b'\r\n'):
        raw += b'\r\n'
        print(f"    修复: 添加尾部CRLF")
    if not starts_with_crlf:
        # 添加上前导CRLF (有些TDX版本需要)
        raw = b'\r\n' + raw
        print(f"    修复: 添加前导CRLF")
        with open(fp, 'wb') as f:
            f.write(raw)

print(f"\n完成！请重启通达信查看。")
