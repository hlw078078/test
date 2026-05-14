# -*- coding: utf-8 -*-
import os, json
BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

pool1 = json.load(open(r'C:\Users\Administrator\pool_yin.json', encoding='utf-8'))

def write_blk(fn, stocks):
    lines = [f"{'1' if s['prefix']=='sh' else '0'}{s['code']}" for s in stocks]
    content = ('\r\n' + '\r\n'.join(lines)).encode('gbk')
    with open(os.path.join(BLOCKNEW, fn), 'wb') as f:
        f.write(content)
    print(f"{fn}: {len(stocks)}只, {len(content)}B")

# 涨停前日阴线买 -> 临时条件股
write_blk('tjg.blk', pool1)

# 也写到对应BLK文件
write_blk('ZTQRYXM.blk', pool1)

clr = os.path.join(BLOCKNEW, 'blocknew.clr')
if os.path.exists(clr):
    os.remove(clr)
print("完成，重启通达信查看临时条件股")
