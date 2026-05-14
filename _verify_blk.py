# -*- coding: utf-8 -*-
"""验证三个BLK文件格式"""
import os

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

for fn in ['ZTQRYXM.blk', 'ZTLYXMR.blk', 'ZTLYKXMR.blk']:
    fp = os.path.join(BLOCKNEW, fn)
    if not os.path.exists(fp):
        print(f"{fn}: 不存在!")
        continue
    raw = open(fp, 'rb').read()
    # 尝试GBK解码
    try:
        content = raw.decode('gbk')
    except:
        print(f"{fn}: GBK解码失败")
        continue
    lines = content.strip().split('\r\n')
    # 过滤空行
    stocks = [l for l in lines if l.strip()]
    # 验证格式: 每行是 市场前缀(0/1) + 6位数字
    valid = True
    for s in stocks:
        if not (len(s) == 7 and s[0] in ('0','1') and s[1:].isdigit()):
            print(f"  {fn}: 格式错误 [{s}]")
            valid = False
    print(f"{fn}: {len(raw)}字节, {len(stocks)}只股票, 格式{'正确' if valid else '有误'}")
    if stocks:
        print(f"  前5只: {', '.join(stocks[:5])}")
