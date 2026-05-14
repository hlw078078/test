# -*- coding: utf-8 -*-
"""
通达信自选股 - 涨停预测分析
根据历史涨停规律、量价关系、技术形态综合评分
"""
import os
import struct
from collections import Counter

TDX_PATH = r"C:\new_tdx"

def parse_block_file(filepath):
    codes = []
    with open(filepath, 'rb') as f:
        data = f.read()
    text = data.decode('gbk', errors='ignore')
    for line in text.splitlines():
        line = line.strip()
        if len(line) >= 7:
            market = line[0]
            code = line[1:7]
            codes.append((market, code))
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
                    'amount': amount,
                    'volume': int(volume),
                })
    except Exception as e:
        return []
    return records

def market_to_prefix(m):
    return {'0': 'sz', '1': 'sh', '2': 'bj'}.get(m, 'sz')

def is_limit_up(close, prev_close, code_prefix):
    if close <= 0 or prev_close <= 0:
        return False, 0
    pct = (close - prev_close) / prev_close * 100
    if code_prefix in ('30', '688', '8'):
        return pct >= 18.5, pct
    return pct >= 9.3, pct

def ema(data, n):
    if len(data) < n:
        return None
    multiplier = 2 / (n + 1)
    result = data[-n]
    for i in range(-n + 1, 0):
        result = (data[i] - result) * multiplier + result
    return result

def analyze_stock(code, market, records):
    if len(records) < 40:
        return None, "数据不足"

    closes = [r['close'] for r in records]
    highs = [r['high'] for r in records]
    lows = [r['low'] for r in records]
    opens = [r['open'] for r in records]
    volumes = [r['volume'] for r in records]
    dates = [r['date'] for r in records]

    code_prefix = code[:2]
    limit_threshold = 18.0 if code_prefix in ('30', '688') else 9.3
    is_cyb = code_prefix in ('30', '688')

    last = records[-1]
    prev = records[-2]

    today_change = (last['close'] - prev['close']) / prev['close'] * 100
    today_vol = volumes[-1]
    today_vol_ratio = today_vol / (sum(volumes[-21:-1]) / 20) if len(volumes) > 21 else 1.0
    today_range = (last['high'] - last['low']) / prev['close'] * 100 if prev['close'] > 0 else 0

    # ===== 1. 历史涨停基因分析 =====
    limit_up_days = []
    limit_types = []
    for i in range(1, len(records)):
        is_lim, pct = is_limit_up(records[i]['close'], records[i-1]['close'], code_prefix)
        if is_lim:
            limit_up_days.append({
                'index': i,
                'date': records[i]['date'],
                'close': records[i]['close'],
                'open': records[i]['open'],
                'high': records[i]['high'],
                'low': records[i]['low'],
                'volume': records[i]['volume'],
                'pct': pct,
                'prev_vol': records[i-1]['volume'] if i > 0 else 0,
            })
            # 判断涨停类型
            o, c, h, low = records[i]['open'], records[i]['close'], records[i]['high'], records[i]['low']
            pc = records[i-1]['close']
            if o >= pc * (1 + limit_threshold/100 * 0.98):
                limit_types.append('一字板')
            elif h == c and o < c:
                limit_types.append('T字板(开盘非涨停)')
            elif o >= pc * 1.07 and c >= pc * (1 + limit_threshold/100):
                limit_types.append('高开涨停')
            else:
                limit_types.append('换手涨停')

    total_limit = len(limit_up_days)
    recent_60 = sum(1 for lu in limit_up_days if lu['index'] >= len(records) - 61)
    recent_120 = sum(1 for lu in limit_up_days if lu['index'] >= len(records) - 121)

    # ===== 2. 涨停前日成交量特征 =====
    pre_vol_ratios = []
    for lu in limit_up_days:
        i = lu['index']
        if i >= 21:
            avg_20 = sum(r['volume'] for r in records[i-20:i]) / 20
            pre_vol = lu['prev_vol']
            if avg_20 > 0:
                pre_vol_ratios.append(pre_vol / avg_20)

    avg_pre_vol_ratio = sum(pre_vol_ratios) / len(pre_vol_ratios) if pre_vol_ratios else 0
    pre_vol_consistency = 0
    if pre_vol_ratios:
        # 标准差越小，模式越稳定
        mean_r = sum(pre_vol_ratios) / len(pre_vol_ratios)
        var_r = sum((r - mean_r)**2 for r in pre_vol_ratios) / len(pre_vol_ratios)
        pre_vol_consistency = max(0, 10 - var_r * 2)

    # ===== 3. 涨停日成交量特征 =====
    limit_vol_ratios = []
    for lu in limit_up_days:
        i = lu['index']
        if i >= 21:
            avg_20 = sum(r['volume'] for r in records[i-20:i]) / 20
            if avg_20 > 0:
                limit_vol_ratios.append(lu['volume'] / avg_20)

    avg_limit_vol_ratio = sum(limit_vol_ratios) / len(limit_vol_ratios) if limit_vol_ratios else 0

    # ===== 4. 涨停后连板概率(该股的涨停持续性) =====
    consecutive_limits = 0
    total_limit_for_consec = 0
    for j in range(len(limit_up_days) - 1):
        if limit_up_days[j+1]['index'] == limit_up_days[j]['index'] + 1:
            consecutive_limits += 1
            total_limit_for_consec += 1
    consec_rate = consecutive_limits / (len(limit_up_days) - 1) if len(limit_up_days) > 1 else 0

    # ===== 5. 当前技术指标 =====
    # MA
    ma5 = sum(closes[-5:]) / 5
    ma10 = sum(closes[-10:]) / 10
    ma20 = sum(closes[-20:]) / 20
    ma60 = sum(closes[-60:]) / 60 if len(closes) >= 60 else None

    # 均线斜率
    ma5_slope = (ma5 - sum(closes[-10:-5]) / 5) / (sum(closes[-10:-5]) / 5) * 100 if len(closes) >= 10 else 0

    # 均线排列
    ma_alignment = 0
    if ma5 and ma10 and ma20:
        if closes[-1] > ma5 > ma10 > ma20:
            ma_alignment = 2  # 多头完美
        elif closes[-1] > ma5 > ma10:
            ma_alignment = 1
        elif ma5 < ma10 < ma20 and closes[-1] < ma5:
            ma_alignment = -1  # 空头
        elif ma5 > ma10 > ma20:
            ma_alignment = 1

    # 偏离5日线
    dev_ma5 = (closes[-1] - ma5) / ma5 * 100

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

    # KDJ
    def calc_kdj():
        if len(closes) < 9:
            return None, None, None
        recent_h = max(highs[-9:])
        recent_l = min(lows[-9:])
        c = closes[-1]
        if recent_h == recent_l:
            return 50, 50, 50
        rsv = (c - recent_l) / (recent_h - recent_l) * 100
        k_val = rsv * 1/3 + 50 * 2/3
        d_val = k_val
        j_val = 3 * k_val - 2 * d_val
        return k_val, d_val, j_val

    k_val, d_val, j_val = calc_kdj()

    # MACD
    ema12 = ema(closes, 12)
    ema26 = ema(closes, 26)
    macd_dif = (ema12 - ema26) / ema26 * 100 if ema12 and ema26 else None

    # 成交量趋势
    vol_ma5 = sum(volumes[-5:]) / 5
    vol_ma20 = sum(volumes[-20:]) / 20
    vol_ma_ratio = vol_ma5 / vol_ma20 if vol_ma20 > 0 else 1.0

    # ===== 6. 寻找近期启动信号 =====
    # 近3天的量价模式
    patterns = []
    for i in range(-5, 0):
        c = records[i]['close']
        p = records[i-1]['close']
        if c > p:
            patterns.append('+')
        else:
            patterns.append('-')

    consec_up = 0
    for p in reversed(patterns):
        if p == '+':
            consec_up += 1
        else:
            break

    # 放量突破
    break_signal = False
    if len(closes) >= 20:
        high_20 = max(closes[-20:-1])
        if closes[-1] > high_20 * 0.99 and today_vol_ratio > 1.2:
            break_signal = True

    # ===== 综合评分 =====
    score = 30  # 基础分（降低基数，让差异更明显）
    signals = []
    warnings = []

    # 1) 涨停基因 (权重12分)
    if recent_60 >= 5:
        score += 8
        signals.append(f"近60天涨停{recent_60}次(活跃)")
    elif recent_60 >= 3:
        score += 5
        signals.append(f"近60天涨停{recent_60}次")
    elif recent_60 >= 1:
        score += 2

    if total_limit >= 30:
        score += 4
        signals.append(f"历史涨停{total_limit}次(非常活跃)")
    elif total_limit >= 15:
        score += 2

    # 连板率
    if consec_rate > 0.25:
        score += 3
        signals.append(f"连板率{consec_rate:.0%}")

    # 涨停类型(换手涨停占比高说明真实)
    huan_shou = limit_types.count('换手涨停')
    if total_limit > 0 and huan_shou / total_limit > 0.6:
        score += 3
        signals.append("换手涨停为主(真实资金)")

    # 2) 量价关系 (权重20分)
    if today_vol_ratio > 1.5 and today_change > 2:
        score += 8
        signals.append(f"今日放量上涨(量比{today_vol_ratio:.1f})")
    elif today_vol_ratio > 1.2 and today_change > 0:
        score += 4
        signals.append("量价配合良好")

    if vol_ma_ratio > 1.3:
        score += 5
        signals.append(f"近5日持续放量({vol_ma_ratio:.1f}倍)")
    elif vol_ma_ratio > 1.1:
        score += 2

    if 0.6 <= avg_pre_vol_ratio <= 1.4:
        score += 4
        signals.append("涨停前放量稳定(模式可靠)")

    if len(volumes) >= 10:
        vol_trend = (sum(volumes[-3:]) / 3) / (sum(volumes[-10:-7]) / 3) if sum(volumes[-10:-7]) > 0 else 1.0
        if vol_trend > 1.3:
            score += 3
            signals.append("成交量阶梯放大")

    # 3) 技术形态 (权重20分)
    if ma_alignment == 2:
        score += 8
        signals.append("均线多头排列")
    elif ma_alignment == 1:
        score += 3
        signals.append("短期均线向上")

    if -3 <= dev_ma5 <= 1:
        score += 7
        signals.append(f"回踩5日线(偏离{dev_ma5:.1f}%)")
    elif dev_ma5 > 5 and today_change > 0:
        score -= 3

    if break_signal:
        score += 8
        signals.append("★放量突破近期高点")

    if rsi is not None:
        if 35 <= rsi <= 55:
            score += 5
            signals.append(f"RSI适中({rsi:.0f},有空间)")
        elif 55 < rsi <= 70:
            score += 2
        elif rsi > 78:
            score -= 6
            warnings.append(f"RSI超买({rsi:.0f})")
        elif rsi < 25:
            score += 4
            signals.append(f"RSI超卖({rsi:.0f})反弹机会")

    if k_val is not None and j_val is not None:
        if j_val < 20:
            score += 4
            signals.append(f"KDJ超卖(J={j_val:.0f})")
        elif j_val > 100:
            score -= 4

    if macd_dif is not None and macd_dif > 0 and macd_dif < 2:
        score += 3
        signals.append("MACD零轴上方")

    # 4) 今日表现 (权重10分)
    if 0 < today_change <= 4:
        score += 6
        signals.append(f"今日温和上涨{today_change:.1f}%")
    elif today_change > 7:
        score -= 5
        warnings.append(f"今日涨幅已大{today_change:.1f}%")
    elif today_change < -5:
        score -= 5
        warnings.append(f"今日大跌{today_change:.1f}%")

    if today_range < 4 and today_change > 0:
        score += 4
        signals.append("窄幅上涨抛压轻")

    # 5) 涨停间隔模式 (权重8分)
    if len(limit_up_days) >= 2:
        last_limit_idx = limit_up_days[-1]['index']
        days_since = len(records) - 1 - last_limit_idx
        if 5 <= days_since <= 15:
            score += 5
            signals.append(f"上次涨停后调整{days_since}天(蓄势)")
        elif 3 <= days_since <= 4:
            score += 3
        elif 1 <= days_since <= 2:
            score -= 4
            warnings.append(f"刚涨停{days_since}天前需消化")
        elif days_since > 60:
            score -= 2

        # 接近历史间隔周期
        if len(limit_up_days) >= 3:
            intervals = []
            for j in range(1, len(limit_up_days)):
                intervals.append(limit_up_days[j]['index'] - limit_up_days[j-1]['index'])
            if intervals:
                avg_interval = sum(intervals) / len(intervals)
                if avg_interval * 0.8 <= days_since <= avg_interval * 1.2:
                    score += 3
                    signals.append(f"接近历史涨停间隔(平均{avg_interval:.0f}天)")

    # 连涨天数
    if consec_up >= 3:
        score += 3

    # 6) 综合判断 (根据实际分布动态调整)
    if score >= 70:
        level = "★★★★★ 极高概率"
    elif score >= 60:
        level = "★★★★☆ 高概率"
    elif score >= 50:
        level = "★★★☆☆ 较大概率"
    elif score >= 40:
        level = "★★☆☆☆ 中等"
    else:
        level = "★☆☆☆☆ 一般"

    # 涨停预测模式总结
    best_pattern = ""
    if avg_pre_vol_ratio > 0:
        if avg_limit_vol_ratio > 2:
            best_pattern = "放量涨停型"
        elif avg_limit_vol_ratio <= 1.5:
            best_pattern = "缩量涨停型(强)"
        else:
            best_pattern = "温和放量型"

    result = {
        'code': code,
        'market': market,
        'full_code': f"{market_to_prefix(market)}.{code}",
        'score': score,
        'level': level,
        'signals': signals[:4],
        'warnings': warnings[:3],
        'price': last['close'],
        'change': today_change,
        'volume_ratio': today_vol_ratio,
        'total_limit': total_limit,
        'recent_limit': recent_60,
        'ma_alignment': ma_alignment,
        'rsi': rsi,
        'dev_ma5': dev_ma5,
        'best_pattern': best_pattern,
        'date': last['date'],
        'consec_rate': consec_rate,
        'break_signal': break_signal,
    }
    return result, None


def main():
    print("=" * 90)
    print("  自选股涨停概率分析 (基于历史规律 + 量价关系 + 技术形态)")
    print(f"  分析日期: 2026-05-05 (基于{TDX_PATH}本地数据)")
    print("=" * 90)

    block_file = os.path.join(TDX_PATH, "T0002", "blocknew", "zxg.blk")
    if not os.path.exists(block_file):
        print(f"文件不存在: {block_file}")
        return

    codes = parse_block_file(block_file)
    print(f"\n自选股总数: {len(codes)}")

    results = []
    errors = 0
    total = len(codes)

    for idx, (market, code) in enumerate(codes):
        prefix = market_to_prefix(market)
        day_path = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code}.day")
        records = read_day_file(day_path)
        result, error = analyze_stock(code, market, records)

        if result:
            results.append(result)

        if (idx + 1) % 50 == 0:
            print(f"  进度: {idx+1}/{total}...")

    # 按评分排序
    results.sort(key=lambda x: x['score'], reverse=True)

    # 输出结果
    top_n = min(30, len(results))
    print(f"\n{'='*90}")
    print(f"  明日涨停潜力榜 TOP{top_n}")
    print(f"{'='*90}")
    print(f"{'代码':<10} {'评分':<6} {'最新':<7} {'涨幅':<7} {'量比':<6} {'涨停次数':<10} {'均线':<6} {'RSI':<5} {'信号'}")
    print("-" * 90)

    for r in results[:top_n]:
        code_str = r['full_code']
        score_str = f"{r['score']}"
        price_str = f"{r['price']:.2f}"
        change_str = f"{r['change']:+.1f}%"
        vr_str = f"{r['volume_ratio']:.1f}x"
        limit_str = f"总{r['total_limit']}/近{r['recent_limit']}"
        ma_str = "多头" if r['ma_alignment'] == 2 else ("偏多" if r['ma_alignment'] == 1 else ("偏空" if r['ma_alignment'] == -1 else "整理"))
        rsi_str = f"{r['rsi']:.0f}" if r['rsi'] else "-"
        signal_str = "; ".join(r['signals'][:2]) if r['signals'] else "-"

        print(f"{code_str:<10} {score_str:<6} {price_str:<7} {change_str:<7} {vr_str:<6} {limit_str:<10} {ma_str:<6} {rsi_str:<5} {signal_str}")

    # 详细推荐
    print(f"\n{'='*90}")
    print(f"  重点关注 (评分>=70)")
    print(f"{'='*90}")
    top_stocks = [r for r in results if r['score'] >= 55]
    if not top_stocks:
        top_stocks = results[:5]

    for r in top_stocks[:8]:
        print(f"\n  {r['full_code']} | 评分: {r['score']} | {r['level']}")
        print(f"  价格: {r['price']:.2f} | 涨幅: {r['change']:+.1f}% | 量比: {r['volume_ratio']:.1f}x")
        print(f"  涨停模式: {r['best_pattern']} | 涨停次数: {r['total_limit']} | 近60天: {r['recent_limit']}")
        print(f"  均线: {'多头排列' if r['ma_alignment']==2 else '短期向上' if r['ma_alignment']==1 else '整理' if r['ma_alignment']==0 else '空头排列'}")
        if r['signals']:
            print(f"  看好: {' | '.join(r['signals'][:3])}")
        if r['warnings']:
            print(f"  风险: {' | '.join(r['warnings'][:3])}")
        if r['break_signal']:
            print(f"  ★ 突破信号: 放量突破近期高点！")

    # 统计分布
    print(f"\n{'='*90}")
    print(f"  统计分布")
    print(f"{'='*90}")
    buckets = [(70, '★★★★★'), (60, '★★★★☆'), (50, '★★★☆☆'), (40, '★★☆☆☆'), (0, '★☆☆☆☆')]
    prev_threshold = 100
    for threshold, label in buckets:
        count = sum(1 for r in results if threshold <= r['score'] < prev_threshold)
        print(f"  {label} ({threshold}-{prev_threshold-1}): {count}只")
        prev_threshold = threshold

    print(f"\n  平均评分: {sum(r['score'] for r in results)/len(results):.1f}")
    print(f"  最高评分: {max(r['score'] for r in results)}")
    print(f"  最低评分: {min(r['score'] for r in results)}")

    # 假期效应提示
    print(f"\n{'='*90}")
    print(f"  重要提示")
    print(f"{'='*90}")
    print(f"  1. 5月6日(周三)为五一假期后首个交易日，需关注假期消息面")
    print(f"  2. 长假后首日容易跳空开盘，注意风险控制")
    print(f"  3. 评分仅供分析参考，不构成投资建议")
    print(f"  4. 实际涨停受大盘情绪、板块热点、突发消息等影响")
    print(f"  5. 建议结合假期期间的新闻和外围市场走势判断")


if __name__ == "__main__":
    main()
