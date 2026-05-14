# -*- coding: utf-8 -*-
"""用TDX本地数据检查11只股最近一个交易日是否有T3信号"""
import sys, os
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daily_stock_pick import read_day_file
from trading_day import is_trading_day

TDX_PATH = r"C:\new_tdx"
LOOKBACK_DAYS = 15
VOL_TOLERANCE = 0.05

STOCKS = [
    ("sh.600611", "sh", "600611"),
    ("sz.002104", "sz", "002104"),
    ("sz.300379", "sz", "300379"),
    ("sh.600408", "sh", "600408"),
    ("sz.000411", "sz", "000411"),
    ("sz.000592", "sz", "000592"),
    ("sz.300311", "sz", "300311"),
    ("sz.300469", "sz", "300469"),
    ("sz.300746", "sz", "300746"),
    ("sz.301000", "sz", "301000"),
    ("sz.301078", "sz", "301078"),
]


def is_zt(records, idx, code_6d):
    if idx < 1: return False
    prev = records[idx-1]['close']
    if prev <= 0: return False
    pct = (records[idx]['close'] - prev) / prev * 100
    limit = 19.5 if code_6d[:2] in ('30','68') else 9.3
    if pct < limit: return False
    if records[idx]['high'] > 0 and abs(records[idx]['close'] - records[idx]['high']) / records[idx]['high'] > 0.001:
        return False
    return True


def check_last_day(code_6d, prefix, records):
    """检查最近一天(records[-1])是否有T3信号"""
    idx = len(records) - 1
    if is_zt(records, idx, code_6d):
        return None  # 涨停日本身不算

    # 必须是阳线
    if records[idx]['close'] < records[idx]['open']:
        return None

    t3_vol = records[idx]['volume']
    if t3_vol <= 0:
        return None

    # MA5检查
    cl = [r['close'] for r in records]
    ma5 = sum(cl[-5:]) / 5
    if records[idx]['close'] <= ma5:
        return None

    # 找T0→T1→T3
    for t0_i in range(max(1, idx - LOOKBACK_DAYS), idx):
        if not is_zt(records, t0_i, code_6d):
            continue
        t0_vol = records[t0_i]['volume']
        if t0_vol <= 0: continue

        t1_vol = None
        t1_i = None
        for j in range(t0_i+1, idx):
            v = records[j]['volume']
            if v > 0 and 1-VOL_TOLERANCE <= v/t0_vol <= 1+VOL_TOLERANCE:
                t1_vol = v; t1_i = j; break
        if t1_vol is None: continue

        if 1-VOL_TOLERANCE <= t3_vol/t1_vol <= 1+VOL_TOLERANCE:
            return {
                'date': records[idx]['date'],
                't0_date': records[t0_i]['date'], 't0_vol': t0_vol,
                't1_date': records[t1_i]['date'], 't1_vol': t1_vol,
                't3_vol': t3_vol, 'vol_ratio': round(t3_vol/t1_vol, 2),
                'price': records[idx]['close'],
                'entry': records[idx]['close'],
            }
    return None


print("=" * 60)
print("  11只股 - TDX最近交易日T3信号检查")
print("=" * 60)

today = date.today()
print(f"  今天: {today}  交易日: {'是' if is_trading_day() else '否'}")
print()

found = 0
for full_code, prefix, code_6d in STOCKS:
    fpath = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code_6d}.day")
    if not os.path.exists(fpath):
        print(f"  {full_code}: 无数据")
        continue
    records = read_day_file(fpath)
    if len(records) < 20:
        continue

    last = records[-1]
    result = check_last_day(code_6d, prefix, records)

    if result:
        found += 1
        print(f"\n  *** {full_code} 最近交易日出T3! ***")
        print(f"  日期:{result['date']}  收盘:{result['price']}")
        print(f"  T0:{result['t0_date']} T0量:{result['t0_vol']}")
        print(f"  T1:{result['t1_date']} T1量:{result['t1_vol']}")
        print(f"  T3量:{result['t3_vol']}  量比:{result['vol_ratio']}")
    else:
        last_yl = '阳' if last['close'] >= last['open'] else '阴'
        print(f"  {full_code}: 最近{last['date']} {last['close']} {last_yl} 无信号")

print(f"\n{'='*60}")
print(f"结果: {found}/11 只最近出T3信号")
