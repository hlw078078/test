# -*- coding: utf-8 -*-
import os

d = r'C:\new_tdx\T0002\blocknew'

files = ['涨停量阴线买入.blk', '涨停量阳K线买入.blk', '涨停前日量阴买入.blk']

for f in files:
    fp = os.path.join(d, f)
    with open(fp, 'rb') as fh:
        data = fh.read()
    print('%s:' % f)
    print('  Bytes: %d' % len(data))
    print('  Hex first 30: %s' % data[:30].hex())
    print('  Hex last 20: %s' % data[-20:].hex())
    print('  Lines: %d' % len(data.split(b'\n')))
    print('  Ends with \\n: %s' % (data[-1:] == b'\n'))
    print('  Has BOM: %s' % (data[:3] == b'\xef\xbb\xbf'))
    print()
