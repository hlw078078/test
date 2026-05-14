# -*- coding: utf-8 -*-
"""
每日14:40 龙头股专属信号监测
每只股票按各自历史涨停前T-1量价规律独立评分
"""
import os, struct, sys
from datetime import date, datetime

TDX_PATH = r"C:\new_tdx"

# ===== 配置：所有龙头股及其专属参数 =====
LEADER_STOCKS = [
    {
        'code': 'sh.600186', 'code6d': '600186', 'prefix': 'sh',
        'name': '莲花控股', 'sector': '其他',
        't1_mean': 1.63, 't1_low': 1.0, 't1_high': 2.9,
        'limits': 96, 'desc': '高频涨停龙头',
    },
    {
        'code': 'sh.600683', 'code6d': '600683', 'prefix': 'sh',
        'name': '京投发展', 'sector': '其他',
        't1_mean': 2.01, 't1_low': 1.2, 't1_high': 3.6,
        'limits': 54, 'desc': '涨停基因强',
    },
    {
        'code': 'sh.600396', 'code6d': '600396', 'prefix': 'sh',
        'name': '金山股份', 'sector': '其他',
        't1_mean': 1.84, 't1_low': 1.1, 't1_high': 3.3,
        'limits': 48, 'desc': '均线多头常客',
    },
    {
        'code': 'sh.600719', 'code6d': '600719', 'prefix': 'sh',
        'name': '大连热电', 'sector': '电力',
        't1_mean': 1.31, 't1_low': 0.8, 't1_high': 2.4,
        'limits': 29, 'desc': '电力板块龙头',
    },
    {
        'code': 'sh.600769', 'code6d': '600769', 'prefix': 'sh',
        'name': '祥龙电业', 'sector': '电力',
        't1_mean': 1.22, 't1_low': 0.7, 't1_high': 2.2,
        'limits': 23, 'desc': '电力活跃股',
    },
]

def read_records(code6d, prefix):
    """读取TDX日线数据"""
    fpath = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code6d}.day")
    records = []
    try:
        with open(fpath, 'rb') as f:
            while True:
                data = f.read(32)
                if len(data) < 32: break
                dt, op, hi, lo, cl, amt, vol, _ = struct.unpack('iiiiifii', data)
                records.append({
                    'date': str(dt), 'close': cl/100, 'volume': int(vol),
                    'high': hi/100, 'low': lo/100, 'open': op/100
                })
    except:
        pass
    return records

def check_signal(stock):
    """按个股专属参数检测信号"""
    records = read_records(stock['code6d'], stock['prefix'])
    if len(records) < 60:
        return {'signal': False, 'reason': '数据不足', 'score': 0}

    last = records[-1]
    prev = records[-2]
    closes = [r['close'] for r in records]

    # 价格区间
    price = last['close']
    if price < 8 or price > 25:
        return {'signal': False, 'reason': f'价格{price:.2f}不在8~25区间', 'score': 0}

    # 60日新高
    recent60_high = max(closes[-60:])
    new_high_pct = (price / recent60_high - 1) * 100

    # 当日涨幅
    chg = (price - prev['close']) / prev['close'] * 100

    # T-1量比
    t1_vol = last['volume']
    avg20 = sum(r['volume'] for r in records[-22:-2]) / 20
    vol_ratio = t1_vol / avg20 if avg20 > 0 else 0

    # 均线
    ma5 = sum(closes[-5:]) / 5
    ma10 = sum(closes[-10:]) / 10
    ma20 = sum(closes[-20:]) / 20

    # ===== 评分系统（个股专属阈值） =====
    reasons = []
    score = 0

    t1_low = stock['t1_low']
    t1_high = stock['t1_high']

    # 1) 量比匹配（核心, 40分）
    if t1_low <= vol_ratio <= t1_high:
        score += 40
        reasons.append(f'量比{vol_ratio:.2f}x在历史区间[{t1_low:.1f}~{t1_high:.1f}]')
    elif vol_ratio < t1_low * 0.5:
        reasons.append(f'量比{vol_ratio:.2f}x过低(缩量)')
    elif vol_ratio > t1_high * 1.5:
        reasons.append(f'量比{vol_ratio:.2f}x过高(异常放量)')
        score -= 10
    else:
        reasons.append(f'量比{vol_ratio:.2f}x偏离最佳区间')

    # 2) 涨幅（30分）
    if 0 < chg <= 5:
        score += 30
        reasons.append(f'涨幅{chg:+.1f}%温和')
    elif -2 <= chg <= 0:
        score += 20
        reasons.append(f'微跌{chg:+.1f}%(回调买点)')
    elif 5 < chg <= 7:
        score += 15
        reasons.append(f'涨幅{chg:+.1f}%偏高但可控')
    elif chg > 7:
        score -= 15
        reasons.append(f'涨幅{chg:+.1f}%过高(追高风险)')
    elif chg < -3:
        score -= 10
        reasons.append(f'跌幅{chg:+.1f}%过大')

    # 3) 均线（20分）
    if ma5 > ma10 > ma20 and price > ma5:
        score += 20
        reasons.append('均线多头排列')
    elif price > ma5 > ma10:
        score += 10
        reasons.append('均线偏多')
    elif price < ma20:
        score -= 10
        reasons.append('跌破MA20')
    else:
        reasons.append('均线整理')

    # 4) 量比递增趋势（10分）
    if len(records) > 25:
        avg_20 = sum(r['volume'] for r in records[-25:-5]) / 20
        r5 = records[-5]['volume'] / avg_20 if avg_20 > 0 else 0
        r1 = t1_vol / avg_20 if avg_20 > 0 else 0
        if r1 > r5:
            score += 10
            reasons.append('量比较5日前递增')

    # 5) 新高加分（10分）
    if new_high_pct >= -1:
        score += 10
        reasons.append(f'接近60日新高({new_high_pct:+.1f}%)')

    profit_pct = (round(prev['close'] * 1.1 * 100) / 100 / price - 1) * 100

    return {
        'signal': score >= 60,
        'score': score,
        'price': price,
        'change': chg,
        'vol_ratio': vol_ratio,
        'ma5': ma5, 'ma10': ma10, 'ma20': ma20,
        'target_zt': round(prev['close'] * 1.1 * 100) / 100,
        'profit_pct': profit_pct,
        'stop_loss': ma20 - 0.2,
        'new_high_pct': new_high_pct,
        'reasons': reasons,
    }

def main():
    today_str = date.today().strftime('%m/%d')
    now_str = datetime.now().strftime('%H:%M')

    print('=' * 80)
    print(f'  龙头股信号监测 - {today_str} {now_str}')
    print('=' * 80)

    signals = [check_signal(s) for s in LEADER_STOCKS]

    # 按分数排序
    ranked = sorted(zip(LEADER_STOCKS, signals), key=lambda x: x[1]['score'], reverse=True)

    # 输出
    has_buy = False
    print(f'\n{"信号":>4} {"代码":<12} {"名称":<10} {"板块":<6} {"评分":<5} {"现价":<7} {"涨幅":<7} {"量比":<7} {"目标涨停":<10}')
    print('-' * 80)

    for stock, result in ranked:
        signal_mark = '★买入' if result['signal'] else '  -  '
        if result['signal']:
            has_buy = True
        print(f'{signal_mark:>4} {stock["code"]:<12} {stock["name"]:<10} {stock["sector"]:<6} '
              f'{result["score"]:<5} {result["price"]:<7.2f} {result["change"]:<+7.1f}% '
              f'{result["vol_ratio"]:<7.2f}x {result["target_zt"]:<8.2f}(+{result["profit_pct"]:.1f}%)')
        for r in result['reasons']:
            print(f'       -> {r}')
        print()

    # 买入建议汇总
    print('=' * 80)
    if has_buy:
        print(f'  操作建议 (14:40 收盘前买入)')
        print('-' * 40)
        for stock, result in ranked:
            if result['signal']:
                print(f'  [买入] {stock["code"]} {stock["name"]}')
                print(f'    价格: {result["price"]:.2f}')
                print(f'    目标: {result["target_zt"]:.2f} (+{result["profit_pct"]:.1f}%)')
                print(f'    止损: {result["stop_loss"]:.2f}')
                print(f'    评分理由: {" | ".join(result["reasons"][:3])}')
                print()
        print(f'  策略: T日14:40买入, T+1日冲涨停或到目标位卖出')
        print(f'  风险: 不破MA20持有, 破位止损')
    else:
        print(f'  今日无买入信号，继续等待')
        best = ranked[0]
        print(f'  最高分: {best[0]["code"]} {best[0]["name"]} 评分{best[1]["score"]} (需>=60分)')

    print('=' * 80)

if __name__ == '__main__':
    main()
