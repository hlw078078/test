# -*- coding: utf-8 -*-
"""
深入分析：各股涨停前成交量规律 + 当前量价匹配度
"""
import os
import struct
import statistics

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
                    'volume': int(volume),
                })
    except:
        pass
    return records

def market_to_prefix(m):
    return {'0': 'sz', '1': 'sh', '2': 'bj'}.get(m, 'sz')

def is_limit_up(close, prev_close, code_prefix):
    if close <= 0 or prev_close <= 0:
        return False
    pct = (close - prev_close) / prev_close * 100
    if code_prefix in ('30', '688', '8'):
        return pct >= 18.5
    return pct >= 9.3

def main():
    block_file = os.path.join(TDX_PATH, "T0002", "blocknew", "zxg.blk")
    codes = parse_block_file(block_file)
    print(f"自选股总数: {len(codes)}\n")

    # ===== 第一步：对每只股票分析历史涨停前成交量规律 =====
    stock_volume_patterns = []

    for market, code in codes:
        prefix = market_to_prefix(market)
        day_path = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code}.day")
        records = read_day_file(day_path)

        if len(records) < 60:
            continue

        code_prefix = code[:2]
        closes = [r['close'] for r in records]
        volumes = [r['volume'] for r in records]

        last = records[-1]
        prev = records[-2]
        today_change = (last['close'] - prev['close']) / prev['close'] * 100
        today_vol = volumes[-1]
        today_vol_ratio = today_vol / (sum(volumes[-21:-1]) / 20) if len(volumes) > 21 else 1.0

        # 找出所有涨停日
        limit_indices = []
        for i in range(1, len(records)):
            if is_limit_up(records[i]['close'], records[i-1]['close'], code_prefix):
                limit_indices.append(i)

        if len(limit_indices) < 2:
            continue  # 至少需要2次涨停才能找规律

        # ===== 分析涨停前日的成交量规律 =====
        t_minus_days = [5, 4, 3, 2, 1]  # T-5到T-1
        vol_ratios_by_offset = {d: [] for d in t_minus_days}

        for idx in limit_indices:
            if idx < 6:
                continue
            for offset in t_minus_days:
                day_vol = records[idx - offset]['volume']
                avg_20_before = sum(r['volume'] for r in records[idx-offset-20:idx-offset]) / 20
                if avg_20_before > 0:
                    vol_ratios_by_offset[offset].append(day_vol / avg_20_before)

        # 计算每个offset的平均值
        avg_vol_profile = {}
        for offset, ratios in vol_ratios_by_offset.items():
            if ratios:
                avg_vol_profile[offset] = sum(ratios) / len(ratios)
            else:
                avg_vol_profile[offset] = None

        # 涨停前成交量趋势：是递增(放量)还是递减(缩量)
        valid_ratios = [avg_vol_profile[o] for o in [5, 4, 3, 2, 1] if avg_vol_profile[o] is not None]
        vol_trend = "未知"
        if len(valid_ratios) >= 3:
            # 比较T-5到T-1的变化
            early_avg = sum(avg_vol_profile[o] for o in [5, 4] if avg_vol_profile[o] is not None)
            late_avg = sum(avg_vol_profile[o] for o in [2, 1] if avg_vol_profile[o] is not None)
            early_count = sum(1 for o in [5, 4] if avg_vol_profile[o] is not None)
            late_count = sum(1 for o in [2, 1] if avg_vol_profile[o] is not None)

            if early_count > 0 and late_count > 0:
                early_avg /= early_count
                late_avg /= late_count
                ratio_change = (late_avg - early_avg) / early_avg * 100 if early_avg > 0 else 0

                if late_avg > 1.5 and ratio_change > 20:
                    vol_trend = "放量递增型(抢筹)"
                elif late_avg < 0.8 and ratio_change < -10:
                    vol_trend = "缩量递减型(惜售)"
                elif 0.8 <= late_avg <= 1.5 and -15 <= ratio_change <= 15:
                    vol_trend = "温和稳定型"
                elif late_avg > 1.5 and ratio_change < 0:
                    vol_trend = "先放后缩型(洗盘)"
                elif late_avg > 1.2:
                    vol_trend = "温和放量型"
                else:
                    vol_trend = "无明显规律"

        # T-1 (涨停前一日) 的成交量特征
        t1_ratios = vol_ratios_by_offset[1]
        t1_mean = sum(t1_ratios) / len(t1_ratios) if t1_ratios else 0
        t1_std = statistics.stdev(t1_ratios) if len(t1_ratios) >= 2 else 0

        # T日(涨停当日)的量比
        limit_vol_ratios = []
        for idx in limit_indices:
            if idx >= 21:
                avg_20 = sum(r['volume'] for r in records[idx-20:idx]) / 20
                if avg_20 > 0:
                    limit_vol_ratios.append(records[idx]['volume'] / avg_20)
        limit_vol_mean = sum(limit_vol_ratios) / len(limit_vol_ratios) if limit_vol_ratios else 0

        # ===== 当前量价模式 VS 历史涨停前模式 =====
        current_t1_vol_ratio = volumes[-1] / (sum(volumes[-21:-1]) / 20) if len(volumes) > 21 else 1.0
        current_vol_profile = {}
        for offset in [5, 4, 3, 2, 1]:
            if len(volumes) > offset:
                day_vol = volumes[-offset]
                avg_20 = sum(volumes[-offset-20:-offset]) / 20 if len(volumes) > offset + 20 else sum(volumes[:]) / len(volumes)
                current_vol_profile[offset] = day_vol / avg_20 if avg_20 > 0 else 1.0
            else:
                current_vol_profile[offset] = None

        # 当前趋势是否和历史涨停前相似？
        pattern_match_score = 0
        match_detail = []
        if avg_vol_profile[1] is not None and avg_vol_profile[1] > 0:
            # 比较当前T-1量比和历史涨停前T-1量比的接近程度
            hist_t1 = avg_vol_profile[1]
            curr_t1 = current_vol_profile.get(1, 0)
            if curr_t1 and hist_t1 > 0:
                # 用比值来衡量接近程度，越接近1越匹配
                ratio = curr_t1 / hist_t1 if curr_t1 > hist_t1 else hist_t1 / curr_t1
                if ratio < 1.2:
                    pattern_match_score += 10
                    match_detail.append(f"当前T-1量比({curr_t1:.2f}x)接近历史规律({hist_t1:.2f}x)")
                elif ratio < 1.5:
                    pattern_match_score += 5
                    match_detail.append(f"当前量比({curr_t1:.2f}x)接近历史({hist_t1:.2f}x)")
                else:
                    pattern_match_score -= 3

            # 检查T-5到T-1的趋势是否匹配
            hist_trend_vals = [avg_vol_profile[o] for o in [5, 4, 3, 2, 1] if avg_vol_profile[o] is not None]
            curr_trend_vals = [current_vol_profile[o] for o in [5, 4, 3, 2, 1] if current_vol_profile[o] is not None]

            if len(hist_trend_vals) >= 4 and len(curr_trend_vals) >= 4:
                # 都转为上升/下降趋势判断
                hist_direction = "up" if hist_trend_vals[-1] > hist_trend_vals[0] else "down"
                curr_direction = "up" if curr_trend_vals[-1] > curr_trend_vals[0] else "down"
                if hist_direction == curr_direction:
                    pattern_match_score += 5
                    match_detail.append(f"量价趋势一致(均{hist_direction})")

        # 涨停前的价格特征
        pre_limit_price_changes = []
        for idx in limit_indices:
            if idx >= 2:
                change = (records[idx-1]['close'] - records[idx-2]['close']) / records[idx-2]['close'] * 100
                pre_limit_price_changes.append(change)
        avg_pre_change = sum(pre_limit_price_changes) / len(pre_limit_price_changes) if pre_limit_price_changes else 0

        stock_data = {
            'full_code': f"{prefix}.{code}",
            'total_limit': len(limit_indices),
            'vol_trend': vol_trend,
            't1_mean': t1_mean,
            't1_std': t1_std,
            'limit_vol_mean': limit_vol_mean,
            'avg_pre_change': avg_pre_change,
            'pattern_match_score': pattern_match_score,
            'match_detail': match_detail,
            'price': last['close'],
            'change': today_change,
            'vol_ratio': today_vol_ratio,
            'vol_profile': {str(k): round(v, 2) if v else None for k, v in avg_vol_profile.items()},
            'current_vol_profile': {str(k): round(v, 2) if v else None for k, v in current_vol_profile.items()},
        }
        stock_volume_patterns.append(stock_data)

        # ===== 综合评分（加强成交量权重） =====
        # ...后续综合

    # ===== 第二步：输出分析结果 =====
    print("=" * 100)
    print("一、各股历史涨停前成交量规律")
    print("=" * 100)
    print(f"{'代码':<10} {'次数':<4} {'涨停前量模式':<18} {'T-1均量比':<10} {'T均量比':<9} {'T-1标准差':<10} {'涨停前日涨跌':<12}")
    print("-" * 100)

    for s in sorted(stock_volume_patterns, key=lambda x: x['total_limit'], reverse=True)[:30]:
        vol_profile_str = f"{s['vol_profile'].get('5', '-')}->{s['vol_profile'].get('4', '-')}->{s['vol_profile'].get('3', '-')}->{s['vol_profile'].get('2', '-')}->{s['vol_profile'].get('1', '-')}"
        print(f"{s['full_code']:<10} {s['total_limit']:<4} {s['vol_trend']:<18} {s['t1_mean']:<10.2f} {s['limit_vol_mean']:<9.2f} {s['t1_std']:<10.2f} {s['avg_pre_change']:<+7.2f}%")

    # ===== 第三步：当前量价匹配度最高的股票 =====
    print(f"\n{'='*100}")
    print("二、当前量价模式 VS 历史涨停前模式 - 匹配度排名")
    print("="*100)
    print(f"{'代码':<10} {'匹配度':<6} {'历史涨停前量趋势':<20} {'当前量趋势':<20} {'匹配详情'}")
    print("-"*100)

    matched = sorted(stock_volume_patterns, key=lambda x: x['pattern_match_score'], reverse=True)
    for s in matched[:15]:
        hist = f"{s['vol_profile'].get('5','-')}->{s['vol_profile'].get('4','-')}->...->{s['vol_profile'].get('1','-')}"
        curr = f"{s['current_vol_profile'].get('5','-')}->{s['current_vol_profile'].get('4','-')}->...->{s['current_vol_profile'].get('1','-')}"
        detail = "; ".join(s['match_detail'][:2]) if s['match_detail'] else "-"
        print(f"{s['full_code']:<10} {s['pattern_match_score']:<6} {s['vol_trend']:<20} {hist:<20} {detail}")

    # ===== 第四步：综合推荐（涨停评分+量价匹配+热门板块）=====
    print(f"\n{'='*100}")
    print("三、综合推荐（历史规律匹配 + 热门板块 + 技术形态）")
    print("="*100)

    # 热门板块名单
    hot_sectors = {
        'sh.603220': 'AI算力', 'sh.600105': 'AI算力', 'sh.600522': 'AI算力',
        'sh.600487': 'AI算力', 'sh.600498': 'AI算力', 'sz.002463': 'AI算力',
        'sz.002460': '锂电', 'sh.601208': '锂电', 'sh.600769': '电力',
        'sh.600726': '电力', 'sz.000767': '电力', 'sz.000062': '半导体',
        'sz.002428': '有色', 'sh.603177': '化工',
        'sz.002025': '军工', 'sh.603017': '工程机械',
    }

    # 按模式匹配度+涨停基因综合排序
    final_picks = []
    for s in matched:
        if s['total_limit'] < 2:
            continue

        # 综合评分 = 匹配度(0-15) + 涨停次数分(0-10) + 趋势匹配分(0-10)
        vol_score = s['pattern_match_score']
        limit_score = min(10, s['total_limit'] // 3)
        trend_score = 5 if s['vol_trend'] in ('温和稳定型', '放量递增型(抢筹)') else (2 if '温和' in s['vol_trend'] or '缩量' in s['vol_trend'] else 0)
        hot_bonus = 5 if s['full_code'] in hot_sectors else 0
        total_score = vol_score + limit_score + trend_score + hot_bonus

        sector = hot_sectors.get(s['full_code'], '其他')
        final_picks.append((s, total_score, sector))

    final_picks.sort(key=lambda x: x[1], reverse=True)

    print(f"{'排名':<4} {'代码':<10} {'板块':<8} {'综分':<5} {'模分':<5} {'涨停':<6} {'规律模式':<20} {'当前量价特征'}")
    print("-"*100)

    for i, (s, ts, sector) in enumerate(final_picks[:15], 1):
        vol_detail = "; ".join(s['match_detail'][:1]) if s['match_detail'] else s['vol_trend']
        # 用当前T-1量比与历史T-1均值的对比
        hist_t1 = s['vol_profile'].get('1', 0)
        curr_vol_ratio = s['vol_ratio']
        vol_status = "量价完美匹配!" if s['pattern_match_score'] >= 13 else ("量价匹配" if s['pattern_match_score'] >= 8 else "量价偏差")
        print(f"{i:<4} {s['full_code']:<10} {sector:<8} {ts:<5} {s['pattern_match_score']:<5} {s['total_limit']:<6} {s['vol_trend']:<20} {vol_status}(curr:{s['vol_ratio']:.1f}x/hist_t1:{hist_t1:.2f}x)")

    # 详细推荐
    print(f"\n{'='*100}")
    print("四、重点推荐（详细分析）")
    print("="*100)

    for s, ts, sector in final_picks[:8]:
        conclusion = '高度吻合!' if s['pattern_match_score'] >= 13 else ('较为匹配' if s['pattern_match_score'] >= 8 else '匹配一般')
        print(f"\n  [{s['full_code']}] {sector} | 综合评分: {ts}")
        print(f"    涨停基因: {s['total_limit']}次 | 模式: {s['vol_trend']}")
        print(f"    历史T-1量比: {s['t1_mean']:.2f}x | T日量比: {s['limit_vol_mean']:.2f}x")
        print(f"    当前: {s['change']:+.1f}% | 量比{s['vol_ratio']:.1f}x")
        print(f"    历史T-5->T-1: {s['vol_profile'].get('5','-')} -> {s['vol_profile'].get('4','-')} -> {s['vol_profile'].get('3','-')} -> {s['vol_profile'].get('2','-')} -> {s['vol_profile'].get('1','-')}")
        print(f"    当前T-5->T-1: {s['current_vol_profile'].get('5','-')} -> {s['current_vol_profile'].get('4','-')} -> {s['current_vol_profile'].get('3','-')} -> {s['current_vol_profile'].get('2','-')} -> {s['current_vol_profile'].get('1','-')}")
        print(f"    => 结论: {conclusion}")


if __name__ == "__main__":
    main()
