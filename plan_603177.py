# -*- coding: utf-8 -*-
"""
603177 德创环保 - 详细操盘计划分析
"""
import os
import struct
from datetime import datetime

TDX_PATH = r"C:\new_tdx"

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
                    'amount': amount,
                    'volume': int(volume),
                })
    except:
        pass
    return records

def is_limit_up(close, prev_close):
    if close <= 0 or prev_close <= 0:
        return False
    return (close - prev_close) / prev_close * 100 >= 9.3

def main():
    filepath = r"C:\new_tdx\vipdoc\sh\lday\sh603177.day"
    records = read_day_file(filepath)

    if not records:
        print("无法读取数据")
        return

    closes = [r['close'] for r in records]
    highs = [r['high'] for r in records]
    lows = [r['low'] for r in records]
    opens = [r['open'] for r in records]
    volumes = [r['volume'] for r in records]
    amounts = [r['amount'] for r in records]

    print("=" * 80)
    print("  603177 德创环保 - 完整技术画像")
    print("=" * 80)

    # ===== 1. 基本信息 =====
    last = records[-1]
    prev = records[-2]

    today_change = (last['close'] - prev['close']) / prev['close'] * 100
    today_range = (last['high'] - last['low']) / prev['close'] * 100
    today_vol_ratio = volumes[-1] / (sum(volumes[-21:-1]) / 20)

    print(f"\n  最新价: {last['close']:.2f}")
    print(f"  日期: {last['date']}")
    print(f"  今日涨幅: {today_change:+.2f}%")
    print(f"  振幅: {today_range:.2f}%")
    print(f"  量比(20日均量): {today_vol_ratio:.2f}x")
    print(f"  成交额: {last['amount']/10000:.0f}万元")
    print(f"  成交量: {volumes[-1]:,}股")

    # ===== 2. 均线系统 =====
    ma5 = sum(closes[-5:]) / 5
    ma10 = sum(closes[-10:]) / 10
    ma20 = sum(closes[-20:]) / 20
    ma60 = sum(closes[-60:]) / 60 if len(closes) >= 60 else None
    ma120 = sum(closes[-120:]) / 120 if len(closes) >= 120 else None
    ma250 = sum(closes[-250:]) / 250 if len(closes) >= 250 else None

    print(f"\n  {'='*40}")
    print(f"  均线系统")
    print(f"  {'='*40}")
    print(f"  MA5:   {ma5:.3f}  | 股价偏离: {(last['close']-ma5)/ma5*100:+.2f}%")
    print(f"  MA10:  {ma10:.3f}  | 股价偏离: {(last['close']-ma10)/ma10*100:+.2f}%")
    print(f"  MA20:  {ma20:.3f}  | 股价偏离: {(last['close']-ma20)/ma20*100:+.2f}%")
    if ma60: print(f"  MA60:  {ma60:.3f}  | 股价偏离: {(last['close']-ma60)/ma60*100:+.2f}%")
    if ma120: print(f"  MA120: {ma120:.3f}  | 股价偏离: {(last['close']-ma120)/ma120*100:+.2f}%")
    if ma250: print(f"  MA250: {ma250:.3f}  | 股价偏离: {(last['close']-ma250)/ma250*100:+.2f}%")

    # 均线排列
    print(f"  均线排列: ", end="")
    if ma5 > ma10 > ma20:
        print("多头排列(MA5>MA10>MA20)")
    elif ma5 < ma10 < ma20:
        print("空头排列")
    elif ma5 > ma10:
        print("短期偏多")
    else:
        print("震荡整理")

    # ===== 3. 历史涨停记录 =====
    print(f"\n  {'='*40}")
    print(f"  历史涨停记录分析")
    print(f"  {'='*40}")

    limit_days = []
    for i in range(1, len(records)):
        if is_limit_up(records[i]['close'], records[i-1]['close']):
            limit_days.append(i)

    print(f"  总计涨停: {len(limit_days)}次")

    # 近60天、120天
    recent60 = sum(1 for i in limit_days if i >= len(records) - 61)
    recent120 = sum(1 for i in limit_days if i >= len(records) - 121)
    print(f"  近60天涨停: {recent60}次")
    print(f"  近120天涨停: {recent120}次")

    # 最近5次涨停详情
    print(f"\n  最近5次涨停:")
    print(f"  {'日期':<10} {'开盘':<7} {'收盘':<7} {'最高':<7} {'最低':<7} {'涨幅':<7} {'T-1量比':<9} {'T量比':<9} {'涨停类型'}")
    print(f"  {'-'*65}")

    for idx in limit_days[-5:]:
        r = records[idx]
        prev_r = records[idx-1] if idx > 0 else r
        pct = (r['close'] - prev_r['close']) / prev_r['close'] * 100

        # T-1量比
        if idx >= 21:
            t1_vol = records[idx-1]['volume']
            avg20 = sum(rr['volume'] for rr in records[idx-21:idx-1]) / 20
            t1_ratio = t1_vol / avg20 if avg20 > 0 else 0
        else:
            t1_ratio = 0

        # T日量比(涨停当日)
        if idx >= 21:
            avg20_t = sum(rr['volume'] for rr in records[idx-20:idx]) / 20
            t_ratio = r['volume'] / avg20_t if avg20_t > 0 else 0
        else:
            t_ratio = 0

        # 涨停类型
        if r['open'] >= prev_r['close'] * 1.09:
            limit_type = "一字板"
        elif r['close'] == r['high'] and r['open'] < r['close']:
            limit_type = "T字板(换手)"
        elif r['open'] >= prev_r['close'] * 1.05:
            limit_type = "高开涨停"
        elif r['low'] <= prev_r['close']:
            limit_type = "低开换手板"
        else:
            limit_type = "换手涨停"

        print(f"  {r['date']:<10} {r['open']:<7.2f} {r['close']:<7.2f} {r['high']:<7.2f} {r['low']:<7.2f} {pct:<+6.1f}% {t1_ratio:<8.2f}x {t_ratio:<8.2f}x {limit_type}")

    # ===== 4. 涨停前日成交量规律 =====
    print(f"\n  {'='*40}")
    print(f"  涨停前成交量规律 (T-5 到 T-1)")
    print(f"  {'='*40}")

    vol_by_offset = {i: [] for i in range(5, 0, -1)}
    for idx in limit_days:
        if idx < 6:
            continue
        for offset in range(1, 6):
            day_vol = records[idx - offset]['volume']
            avg20 = sum(rr['volume'] for rr in records[idx-offset-20:idx-offset]) / 20
            if avg20 > 0:
                vol_by_offset[offset].append(day_vol / avg20)

    print(f"  T-5 -> T-4 -> T-3 -> T-2 -> T-1")
    avg_profile = []
    for offset in range(5, 0, -1):
        vals = vol_by_offset[offset]
        avg = sum(vals) / len(vals) if vals else 0
        avg_profile.append(avg)

    print(f"  {avg_profile[0]:.2f} -> {avg_profile[1]:.2f} -> {avg_profile[2]:.2f} -> {avg_profile[3]:.2f} -> {avg_profile[4]:.2f}")

    # 趋势判断
    if avg_profile[4] > avg_profile[0] * 1.2:
        print(f"  趋势: 放量递增型(涨停前资金逐步介入)")
    elif avg_profile[4] < avg_profile[0] * 0.8:
        print(f"  趋势: 缩量递减型(涨停前惜售)")
    else:
        print(f"  趋势: 温和稳定型(规律不明显)")

    # ===== 5. 当前量价对比 =====
    print(f"\n  {'='*40}")
    print(f"  当前量价 VS 历史涨停前模式")
    print(f"  {'='*40}")

    current_profile = []
    for offset in range(5, 0, -1):
        if len(volumes) > offset:
            day_vol = volumes[-offset]
            avg20 = sum(volumes[-offset-20:-offset]) / 20
            current_profile.append(day_vol / avg20 if avg20 > 0 else 0)
        else:
            current_profile.append(0)

    print(f"  历史T-5->T-1: {avg_profile[0]:.2f} -> {avg_profile[1]:.2f} -> {avg_profile[2]:.2f} -> {avg_profile[3]:.2f} -> {avg_profile[4]:.2f}")
    print(f"  当前T-5->T-1: {current_profile[0]:.2f} -> {current_profile[1]:.2f} -> {current_profile[2]:.2f} -> {current_profile[3]:.2f} -> {current_profile[4]:.2f}")

    # T-1匹配度
    hist_t1 = avg_profile[4]
    curr_t1 = current_profile[4]
    if hist_t1 > 0:
        match_ratio = curr_t1 / hist_t1 if curr_t1 > hist_t1 else hist_t1 / curr_t1
        print(f"  T-1量比匹配度: {match_ratio:.2f}x {'★高度吻合' if match_ratio < 1.2 else '☆较为接近' if match_ratio < 1.5 else '偏差较大'}")

    # ===== 6. 量价关系判断 =====
    print(f"\n  {'='*40}")
    print(f"  技术指标")
    print(f"  {'='*40}")

    # RSI
    def calc_rsi(prices, n=14):
        if len(prices) < n + 1:
            return None
        gains, losses = 0, 0
        for i in range(-n, 0):
            diff = prices[i] - prices[i-1]
            if diff > 0:
                gains += diff
            else:
                losses -= diff
        avg_g = gains / n
        avg_l = losses / n
        if avg_l == 0:
            return 100.0
        return 100 - (100 / (1 + avg_g / avg_l))
    rsi = calc_rsi(closes)
    print(f"  RSI(14): {rsi:.1f}")

    # MACD
    def ema(data, n):
        if len(data) < n:
            return None
        multiplier = 2 / (n + 1)
        result = data[-n]
        for i in range(-n+1, 0):
            result = (data[i] - result) * multiplier + result
        return result
    e12 = ema(closes, 12)
    e26 = ema(closes, 26)
    if e12 and e26:
        dif = e12 - e26
        dea = ema(closes[-9:], 9) if len(closes) >= 9 else None
        macd_val = 2 * (dif - (dea if dea else dif))
        print(f"  MACD DIF: {dif:.4f} | MACD: {macd_val:.4f}")
        print(f"  MACD: {'零轴上方向好' if dif > 0 else '零轴下方偏弱'}")

    # 布林带
    def bollinger(data, n=20, k=2):
        if len(data) < n:
            return None, None, None
        ma = sum(data[-n:]) / n
        variance = sum((x - ma)**2 for x in data[-n:]) / n
        std = variance ** 0.5
        return ma, ma + k * std, ma - k * std

    boll_mid, boll_up, boll_down = bollinger(closes)
    if boll_mid:
        print(f"  BOLL中轨: {boll_mid:.3f} | 上轨: {boll_up:.3f} | 下轨: {boll_down:.3f}")
        print(f"  股价位置: 中轨{'上' if last['close'] > boll_mid else '下'}方{(abs(last['close']-boll_mid)/boll_mid*100):.1f}%")

    # KDJ
    if len(closes) >= 9:
        recent_h = max(highs[-9:])
        recent_l = min(lows[-9:])
        c = closes[-1]
        if recent_h > recent_l:
            rsv = (c - recent_l) / (recent_h - recent_l) * 100
            k_val = rsv * 1/3 + 50 * 2/3
            d_val = k_val
            j_val = 3 * k_val - 2 * d_val
            print(f"  KDJ K:{k_val:.1f} D:{d_val:.1f} J:{j_val:.1f}")

    # ===== 7. 支撑阻力位 =====
    print(f"\n  {'='*40}")
    print(f"  关键价位")
    print(f"  {'='*40}")

    # 近期高点和低点
    recent_high = max(highs[-20:])
    recent_low = min(lows[-20:])
    prev_close = records[-2]['close']

    print(f"  MA5: {ma5:.2f}")
    print(f"  MA10: {ma10:.2f}")
    print(f"  MA20: {ma20:.2f}")
    if ma60: print(f"  MA60: {ma60:.2f}")
    print(f"  近20日最高: {recent_high:.2f}")
    print(f"  近20日最低: {recent_low:.2f}")
    print(f"  昨收: {prev_close:.2f}")
    print(f"  涨停价: {prev_close*1.1:.2f}")
    print(f"  跌停价: {prev_close*0.9:.2f}")

    # 关键压力/支撑
    print(f"\n  【关键压力】")
    # 取均线和前高
    pressures = []
    for level in [ma5, ma10, ma20, ma60, recent_high]:
        if level and level > last['close']:
            pressures.append(level)
    pressures = sorted(set(round(p, 2) for p in pressures))
    for i, p in enumerate(pressures[:5]):
        print(f"    阻力{i+1}: {p:.2f} (距现价{(p/last['close']-1)*100:+.1f}%)")

    print(f"\n  【关键支撑】")
    supports = []
    for level in [ma5, ma10, ma20, ma60, recent_low]:
        if level and level < last['close']:
            supports.append(level)
    supports = sorted(set(round(s, 2) for s in supports), reverse=True)
    for i, s in enumerate(supports[:5]):
        print(f"    支撑{i+1}: {s:.2f} (距现价{(s/last['close']-1)*100:+.1f}%)")

    # ===== 8. 近40个交易日量价全景 =====
    print(f"\n  {'='*40}")
    print(f"  近20个交易日量价走势")
    print(f"  {'='*40}")
    print(f"  {'日期':<10} {'开盘':<7} {'收盘':<7} {'最高':<7} {'最低':<7} {'涨跌幅':<8} {'量比':<6} {'成交额(万)'}")
    print(f"  {'-'*60}")

    for i in range(-20, 0):
        r = records[i]
        prev_r = records[i-1] if i > len(records)*-1 else r
        chg = (r['close'] - prev_r['close']) / prev_r['close'] * 100

        avg20 = sum(rr['volume'] for rr in records[i-20:i]) / 20 if i - 20 >= 0 else 1
        vr = r['volume'] / avg20 if avg20 > 0 else 0

        print(f"  {r['date']:<10} {r['open']:<7.2f} {r['close']:<7.2f} {r['high']:<7.2f} {r['low']:<7.2f} {chg:<+7.2f}% {vr:<5.1f}x {r['amount']/10000:<8.0f}")


if __name__ == "__main__":
    main()
