# -*- coding: utf-8 -*-
import os

blk_dir = r'C:\new_tdx\T0002\blocknew'
files = ['涨停前日量阴线买入.blk', '涨停量阴线买入.blk', '涨停量阳K线买入.blk']

for fn in files:
    path = os.path.join(blk_dir, fn)
    with open(path, 'rb') as f:
        data = f.read()

    lines = data.split(b'\r\n')
    valid = 0
    for l in lines:
        l = l.strip()
        if len(l) == 7 and l[0:1] in (b'0', b'1') and l[1:].isdigit():
            valid += 1
        elif l:
            print(f'{fn}: INVALID LINE: {l}')

    print(f'{fn}: {valid} valid codes, {len(data)} bytes')
    print(f'  First 20 bytes: {data[:20].hex()}')
    print(f'  Last 10 bytes:  {data[-10:].hex()}')
    print(f'  Has CRLF start: {data[:2] == b"\\r\\n"}')
    print(f'  Ends with CRLF: {data[-2:] == b"\\r\\n"}')
    print()
