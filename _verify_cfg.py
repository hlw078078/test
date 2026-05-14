# -*- coding: utf-8 -*-
"""验证blocknew.cfg二进制格式"""
raw = open(r'C:\new_tdx\T0002\blocknew\blocknew.cfg', 'rb').read()
print(f"文件大小: {len(raw)}字节 (应为720)")
assert len(raw) == 720, f"大小不对!"

for i in range(10):
    entry = raw[i*72:(i+1)*72]
    name_b = entry[:36]
    fn_b = entry[36:72]

    # 验证显示名GBK编码是否有效
    name_valid = False
    try:
        name = name_b.rstrip(b'\x00').decode('gbk')
        name_valid = True
    except:
        name = name_b.hex()

    fn = fn_b.rstrip(b'\x00').decode('ascii', errors='replace')
    padded = all(b == 0 for b in fn_b[len(fn_b.rstrip(b'\x00')):])

    if name.strip() or fn.strip():
        print(f"[{i}] 显示名=[{name}] ({len(name_b.rstrip(b'\x00'))}B) "
              f"-> {fn}.blk ({len(fn)}B) "
              f"{'GBK_OK' if name_valid else 'GBK_BAD'} "
              f"{'PADDED_OK' if padded else 'PADDED_BAD'}")
    else:
        print(f"[{i}] (空)")
