import os
import struct
from datetime import datetime

TDX_PATH = r"C:\new_tdx"

def parse_block_file(filepath):
    codes = []
    with open(filepath, 'rb') as f:
        data = f.read()
    text = data.decode('gbk', errors='ignore')
    for line in text.splitlines():
        line = line.strip()
        if len(line) >= 7:
            codes.append((line[0], line[1:7]))
    return codes

def read_day_file(filepath):
    records = []
    try:
        with open(filepath, 'rb') as f:
            while True:
                data = f.read(32)
                if len(data) < 32:
                    break
                (date, open_, high, low, close, amount, volume, _) = struct.unpack('iiiiifii', data)
                records.append({
                    'date': str(date),
                    'open': open_ / 100,
                    'high': high / 100,
                    'low': low / 100,
                    'close': close / 100,
                    'volume': int(volume),
                })
    except:
        pass
    return records

def market_to_prefix(m):
    return {'0': 'sz', '1': 'sh', '2': 'bj'}.get(m, 'sz')

def code_to_full(code, market):
    prefix = market_to_prefix(market)
    return f"{prefix}.{code}"

def main():
    block_file = os.path.join(TDX_PATH, "T0002", "blocknew", "zxg.blk")
    if not os.path.exists(block_file):
        print(f"?? 自选股文件不存在: {block_file}")
        return

    codes = parse_block_file(block_file)
    print(f"? 自选股共 {len(codes)} 只\n")
    print(f"{'代码':<12} {'最新价':<8} {'涨跌幅':<9} {'5日涨跌':<9} {'最高':<8} {'最低':<8} {'成交量':<12} {'名称'}")
    print("-" * 75)

    # 简单的股票名称映射（仅展示常用名称）
    names = {}
    name_file = os.path.join(TDX_PATH, "T0002", "hq_cache", "stock_names.dat")
    # 如果名称文件不存在，用代码代替

    stocks_data = []
    for market, code in codes:
        prefix = market_to_prefix(market)
        day_path = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code}.day")
        records = read_day_file(day_path)
        full_code = code_to_full(code, market)

        if len(records) >= 2:
            last = records[-1]
            prev = records[-2]
            change_pct = (last['close'] - prev['close']) / prev['close'] * 100

            # 5日涨跌幅
            if len(records) >= 6:
                d5 = (last['close'] - records[-6]['close']) / records[-6]['close'] * 100
            else:
                d5 = (last['close'] - records[0]['close']) / records[0]['close'] * 100

            stocks_data.append((full_code, last['close'], change_pct, d5, last['high'], last['low'], last['volume'], records))
        else:
            stocks_data.append((full_code, 0, 0, 0, 0, 0, 0, records))

    # 按涨跌幅排序
    stocks_data.sort(key=lambda x: x[2], reverse=True)

    for full_code, close, change, d5, high, low, vol, records in stocks_data:
        if close == 0:
            continue
        latest_date = records[-1]['date'] if records else ''
        change_str = f"{change:+.2f}%"
        d5_str = f"{d5:+.2f}%"

        # 标记颜色（仅箭头显示）
        up_flag = "?" if change > 0 else ("?" if change < 0 else "?")
        d5_flag = "?" if d5 > 0 else ("?" if d5 < 0 else "?")

        print(f"{full_code:<12} {close:<8.2f} {up_flag}{change_str:<7} {d5_flag}{d5_str:<7} {high:<8.2f} {low:<8.2f} {vol:<12,} {latest_date}")

    # 汇总统计
    print(f"\n--- 统计 ---")
    up_count = sum(1 for s in stocks_data if s[2] > 0)
    down_count = sum(1 for s in stocks_data if s[2] < 0)
    flat_count = sum(1 for s in stocks_data if s[2] == 0)
    print(f"上涨: {up_count}  下跌: {down_count}  平盘: {flat_count}")
    print(f"数据日期: {latest_date}")

if __name__ == "__main__":
    main()
