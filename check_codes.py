# -*- coding: utf-8 -*-
import os

path = r'C:\new_tdx\T0002\blocknew\涨停前日量阴线买入.blk'
with open(path, 'rb') as f:
    data = f.read()

lines = data.split(b'\r\n')
print('All codes in 池3:')
for i, l in enumerate(lines):
    l = l.strip()
    if len(l) == 7:
        market = 'sh' if l[0:1] == b'1' else 'sz'
        code = l[1:].decode()
        print(f'  {i+1}. {market}.{code}')
    elif l:
        print(f'  {i+1}. INVALID: {l}')
