# -*- coding: utf-8 -*-
import os, json
BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

pool1 = json.load(open(r'C:\Users\Administrator\pool_yin.json', encoding='utf-8'))
pool2 = json.load(open(r'C:\Users\Administrator\pool_yin2.json', encoding='utf-8'))
pool3 = json.load(open(r'C:\Users\Administrator\pool_yang3.json', encoding='utf-8'))

def write_blk(fn, stocks):
    lines = [f"{'1' if s['prefix']=='sh' else '0'}{s['code']}" for s in stocks]
    content = ('\r\n' + '\r\n'.join(lines)).encode('gbk')
    with open(os.path.join(BLOCKNEW, fn), 'wb') as f:
        f.write(content)
    print(f"{fn}: {len(stocks)}只, {len(content)}B")

write_blk('ZTQRYXM.blk', pool1)
write_blk('ZTLYXMR.blk', pool2)
write_blk('ZTLYKXMR.blk', pool3)
write_blk('tjg.blk', pool3)  # 临时条件股

clr = os.path.join(BLOCKNEW, 'blocknew.clr')
if os.path.exists(clr):
    os.remove(clr)
print("完成")
