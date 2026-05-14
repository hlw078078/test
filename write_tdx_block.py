# -*- coding: utf-8 -*-
"""
将股票代码写入通达信自定义板块文件
用法:
  python write_tdx_block.py 今日精选 sh.600158 sz.000001 ...
"""
import sys, os

TDX_BLOCK_DIR = r"C:\new_tdx\T0002\blocknew"
MARKET_MAP = {'sh': '1', 'sz': '0', 'bj': '2'}


def write_block(block_name, stock_codes):
    """
    stock_codes: ['sh.600158', 'sz.002463', ...]
    写入 TDX_BLOCK_DIR/{block_name}.blk
    """
    os.makedirs(TDX_BLOCK_DIR, exist_ok=True)
    lines = []
    for fc in stock_codes:
        parts = fc.split('.')
        if len(parts) != 2:
            continue
        pfx, code = parts
        mkt = MARKET_MAP.get(pfx)
        if mkt and len(code) == 6 and code.isdigit():
            lines.append(f"{mkt}{code}")

    if not lines:
        return

    fpath = os.path.join(TDX_BLOCK_DIR, f"{block_name}.blk")
    with open(fpath, 'w', encoding='gbk') as f:
        f.write('\n'.join(lines))
    print(f"  [TDX] 已写入 {fpath} ({len(lines)}只)")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python write_tdx_block.py 板块名 代码1 代码2 ...")
        sys.exit(1)
    write_block(sys.argv[1], sys.argv[2:])
