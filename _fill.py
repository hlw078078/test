# -*- coding: utf-8 -*-
"""填充三个池子的股票到BLK文件"""
import os, json

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

# 读取三个池子的股票数据
pool1 = json.load(open(r'C:\Users\Administrator\pool_yin.json', 'r', encoding='utf-8'))    # 涨停前日阴线买 32只
pool2 = json.load(open(r'C:\Users\Administrator\pool_yin2.json', 'r', encoding='utf-8'))   # 涨停量阴线买 58只
pool3 = json.load(open(r'C:\Users\Administrator\pool_yang3.json', 'r', encoding='utf-8'))  # 涨停量阳K线买 24只

def write_blk(fn, stocks):
    """写BLK文件，TDX格式：前导CRLF + 每行前缀+代码 + 结尾CRLF"""
    lines = [f"{'1' if s['prefix']=='sh' else '0'}{s['code']}" for s in stocks]
    content = ('\r\n' + '\r\n'.join(lines) + '\r\n').encode('gbk')
    path = os.path.join(BLOCKNEW, fn)
    with open(path, 'wb') as f:
        f.write(content)
    print(f"  {fn}: {len(lines)}只 ({len(content)}字节)")

# ZTQRYXM.blk — TDX清空了的，重新填入池1(涨停前日阴线买)
print("池1: 涨停前日阴线买 (32只)")
write_blk('ZTQRYXM.blk', pool1)

# ZTLYXMR.blk — 已有数据，覆盖写入确保最新
print("池2: 涨停量阴线买 (58只)")
write_blk('ZTLYXMR.blk', pool2)

# ZTLYKXMR.blk — 原有24只
# ZTLYKXM.blk — TDX新生成的(文件名被截断)
# 两个都写入，确保覆盖
print("池3: 涨停量阳K线买 (24只)")
write_blk('ZTLYKXMR.blk', pool3)
write_blk('ZTLYKXM.blk', pool3)

# 删除缓存
clr = os.path.join(BLOCKNEW, 'blocknew.clr')
if os.path.exists(clr):
    os.remove(clr)
    print("\n已删除blocknew.clr缓存")

print("\n完成！请重启通达信查看。")
