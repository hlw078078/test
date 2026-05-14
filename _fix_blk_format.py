# -*- coding: utf-8 -*-
"""修正BLK文件格式：前导CRLF + 每行7位代码+CRLF + 最后一行无CRLF"""
import os, json

BLOCKNEW = r'C:\new_tdx\T0002\blocknew'
POOLS = {
    'ZTQRYXM': (r'C:\Users\Administrator\pool_yin.json', '涨停前日阴线买'),
    'ZTLYXMR': (r'C:\Users\Administrator\pool_yin2.json', '涨停量阴线买'),
    'ZTLYKXMR': (r'C:\Users\Administrator\pool_yang3.json', '涨停量阳K线买'),
}

def write_blk_tdx(fn, stocks):
    """按通达信原版格式写BLK: \\r\\n + stock1\\r\\n + ... + stockN (最后无\\r\\n)"""
    lines = [f"{'1' if s['prefix']=='sh' else '0'}{s['code']}" for s in stocks]
    # 格式: \r\nstock1\r\nstock2\r\n...\r\nstockN  (结尾无\r\n)
    content = ('\r\n' + '\r\n'.join(lines)).encode('gbk')
    path = os.path.join(BLOCKNEW, fn)
    with open(path, 'wb') as f:
        f.write(content)
    print(f"  {fn}: {len(lines)}只 ({len(content)}字节)")
    # 验证: 对比旧版格式
    raw = open(path, 'rb').read()
    expect = 2 + len(lines) * 9  # 前导CRLF + 每行股票+CRLF, 最后一行无CRLF
    actual = len(raw)
    if 'ZTLYKXM' not in fn:  # 跳过截断文件
        print(f"    预期{expect}字节, 实际{actual}字节 {'✓' if expect==actual else f'✗(差{actual-expect})'}")

# 写三个文件
for blk_fn, (json_path, pool_name) in POOLS.items():
    print(f"\n{pool_name}:")
    stocks = json.load(open(json_path, 'r', encoding='utf-8'))
    write_blk_tdx(blk_fn, stocks)

# 同时也写截断版ZTLYKXM.blk（通达信自动生成的那个）
print("\nZTLYKXM.blk (截断文件名版):")
stocks = json.load(open(POOLS['ZTLYKXMR'][0], 'r', encoding='utf-8'))
write_blk_tdx('ZTLYKXM.blk', stocks)

# 验证所有文件
print("\n=== 最终验证 ===")
for fn in ['ZTQRYXM.blk', 'ZTLYXMR.blk', 'ZTLYKXMR.blk', '4.24PL.blk']:
    fp = os.path.join(BLOCKNEW, fn)
    if not os.path.exists(fp): continue
    raw = open(fp, 'rb').read()
    content = raw.decode('gbk', errors='replace')
    lines = [l for l in content.strip().split('\r\n') if l]
    last_line = lines[-1] if lines else '(空)'
    print(f"  {fn}: {len(raw)}B, {len(lines)}只, 尾字节={' '.join(f'{b:02x}' for b in raw[-4:])}, 最后=[{last_line}]")

# 删除缓存
clr = os.path.join(BLOCKNEW, 'blocknew.clr')
if os.path.exists(clr):
    os.remove(clr)
    print("\n已删除缓存")

print("\n完成！重启通达信查看。")
