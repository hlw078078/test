# -*- coding: utf-8 -*-
"""最终验证"""
import os

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

print("=== blocknew.cfg ===")
raw = open(os.path.join(BLOCKNEW, 'blocknew.cfg'), 'rb').read()
print(f"大小: {len(raw)}字节 ({len(raw)//60}个条目)")
for i in range(len(raw)//60):
    entry = raw[i*60:(i+1)*60]
    name = entry[:50].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[50:60].rstrip(b'\x00').decode('ascii', errors='replace')
    if name.strip() or fn.strip():
        fn_len = len(entry[50:60].rstrip(b'\x00'))
        name_len = len(entry[:50].rstrip(b'\x00'))
        print(f"  [{i}] [{name}] ({name_len}B) -> [{fn}].blk ({fn_len}B)")

print("\n=== 三个新BLK文件 ===")
for fn in ['ZTQRYXM.blk', 'ZTLYXMR.blk', 'ZTLYKXMR.blk']:
    fp = os.path.join(BLOCKNEW, fn)
    raw = open(fp, 'rb').read()
    content = raw.decode('gbk', errors='replace')
    stocks = [l for l in content.strip().split('\r\n') if l]
    # 验证格式
    valid = all(len(s)==7 and s[0] in ('0','1') and s[1:].isdigit() for s in stocks)
    print(f"  {fn}: {len(raw)}B, {len(stocks)}只, 有前导CRLF={raw[:2]==b'\\r\\n'}, 格式{'正确' if valid else '有误'}")
    if stocks:
        print(f"    前3: {', '.join(stocks[:3])}")

print("\n=== 旧BLK文件(对照) ===")
for fn in ['4.24PL.blk', 'ZTQF1.blk']:
    fp = os.path.join(BLOCKNEW, fn)
    raw = open(fp, 'rb').read()
    content = raw.decode('gbk', errors='replace')
    stocks = [l for l in content.strip().split('\r\n') if l]
    print(f"  {fn}: {len(raw)}B, {len(stocks)}只, 有前导CRLF={raw[:2]==b'\\r\\n'}")

print("\n完成！")
