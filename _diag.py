# -*- coding: utf-8 -*-
import os, re

# 1. Dump clr file
print("=== blocknew.clr ===")
raw = open(r'C:\new_tdx\T0002\blocknew\blocknew.clr', 'rb').read()
print(f"Size: {len(raw)} bytes")
for i in range(0, len(raw), 32):
    hexstr = ' '.join(f'{b:02x}' for b in raw[i:i+32])
    ascii = ''.join(chr(b) if 32<=b<127 else '.' for b in raw[i:i+32])
    print(f'{i:04x}: {hexstr}  {ascii}')

# 2. Check scheme.dat
print("\n=== scheme.dat (blk references) ===")
raw2 = open(r'C:\new_tdx\T0002\scheme.dat', 'rb').read()
print(f"Size: {len(raw2)} bytes")
for m in re.finditer(b'.{0,20}(blk|BLK).{0,20}', raw2):
    print(f'  {m.start():04x}: {m.group()[:60]}')

# 3. Check user.ini for block sections
print("\n=== user.ini ===")
with open(r'C:\new_tdx\T0002\user.ini', 'rb') as f:
    content = f.read()
print(content[:2000].decode('gbk', errors='replace'))

# 4. Check other ini files
for fn in ['usercomm.ini', 'syscomm.ini', 'user_def.ini']:
    fp = os.path.join(r'C:\new_tdx\T0002', fn)
    if os.path.exists(fp):
        c = open(fp, 'rb').read()
        print(f"\n=== {fn} ({len(c)} bytes) ===")
        # Search for block related entries
        for line in c.decode('gbk', errors='replace').split('\n'):
            if any(kw in line.lower() for kw in ['block', 'blk', '自定义', '板块']):
                print(f'  {line.strip()[:100]}')
