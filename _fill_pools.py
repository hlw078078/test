# -*- coding: utf-8 -*-
"""
根据用户命名的板块，填入正确的股票
"""
import os, json

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'

# JSON数据 -> 池对应关系
POOLS = {
    'ZTQRYXM': r'C:\Users\Administrator\pool_yin.json',     # 涨停前日阴线买 32只
    'ZTLYXMR': r'C:\Users\Administrator\pool_yin2.json',    # 涨停量阴线买 58只
    'ZTLYKXMR': r'C:\Users\Administrator\pool_yang3.json',  # 涨停量阳K线买 24只
}

# 1. 先看当前cfg，确认通达信里注册的板块
print("=== 当前通达信板块列表 ===")
raw = open(os.path.join(BLOCKNEW, 'blocknew.cfg'), 'rb').read()
print(f"{len(raw)}字节, {len(raw)//60}个条目\n")

entries = []
for i in range(len(raw)//60):
    entry = raw[i*60:(i+1)*60]
    name = entry[:50].rstrip(b'\x00').decode('gbk', errors='replace')
    fn = entry[50:60].rstrip(b'\x00').decode('ascii', errors='replace')
    entries.append((name, fn))
    if name.strip() or fn.strip():
        print(f"  [{i}] [{name}] -> [{fn}].blk")

# 2. 找出需要填充的BLK文件
# 看cfg里注册了哪些BLK文件 -> 从JSON读数据 -> 写入
print("\n=== 填充股票 ===")
for cfg_name, cfg_fn in entries:
    if not cfg_fn.strip():
        continue
    json_key = cfg_fn  # 文件名
    if json_key in POOLS:
        json_path = POOLS[json_key]
        stocks = json.load(open(json_path, 'r', encoding='utf-8'))
        lines = []
        for s in stocks:
            prefix = '1' if s['prefix'] == 'sh' else '0'
            lines.append(f"{prefix}{s['code']}")

        blk_path = os.path.join(BLOCKNEW, f"{cfg_fn}.blk")
        # TDX格式: 前导CRLF + 每行代码 + 结尾CRLF
        content = ('\r\n' + '\r\n'.join(lines) + '\r\n').encode('gbk')
        with open(blk_path, 'wb') as f:
            f.write(content)
        print(f"  [{cfg_name}] -> {cfg_fn}.blk: 写入{len(lines)}只股票 ({len(content)}字节)")
    else:
        print(f"  [{cfg_name}] -> {cfg_fn}.blk: (跳过，无对应数据)")

# 3. 删除缓存
clr_path = os.path.join(BLOCKNEW, 'blocknew.clr')
if os.path.exists(clr_path):
    os.remove(clr_path)
    print(f"\n已删除缓存 blocknew.clr")

print(f"\n完成！请重启通达信查看自定义板块。")
