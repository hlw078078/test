# -*- coding: utf-8 -*-
import os

cfg_path = r"C:\new_tdx\T0002\blocknew\blocknew.cfg"
data = bytearray(open(cfg_path, 'rb').read())

idx = data.find(b'10RNZT')
if idx == -1:
    print("not found 10RNZT")
    exit(1)

entry_start = idx - 50
# GBK bytes for: "十日内涨停"
zhu_name = b'\xca\xae\xc8\xd5\xc4\xda\xd5\xc7\xcd\xa3'
for i in range(48):
    data[entry_start + i] = 0
for i, b in enumerate(zhu_name):
    data[entry_start + i] = b

short = b'10RNZT'
for i in range(14):
    data[entry_start + 50 + i] = 0
for i, b in enumerate(short):
    data[entry_start + 50 + i] = b

open(cfg_path, 'wb').write(data)
print("done - cfg fixed")
