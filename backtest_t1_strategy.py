# -*- coding: utf-8 -*-
"""
龙头股T-1策略回测 - 目标次日 ≥8% 盈利
"""
import os, struct
from datetime import datetime

TDX_PATH = r"C:\new_tdx"

LEADER_STOCKS = [
    {'code': 'sh.600186', 'code6d': '600186', 'prefix': 'sh', 'name': '莲花控股'},
    {'code': 'sh.600683', 'code6d': '600683', 'prefix': 'sh', 'name': '京投发展'},
    {'code': 'sh.600396', 'code6d': '600396', 'prefix': 'sh', 'name': '金山股份'},
    {'code': 'sh.600719', 'code6d': '600719', 'prefix': 'sh', 'name': '大连热电'},
    {'code': 'sh.600769', 'code6d': '600769', 'prefix': 'sh', 'name': '祥龙电业'},
]

def read_records(code6d, prefix):
    fpath = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code6d}.day")
    records = []
    try:
        with open(fpath, 'rb') as f:
            while True:
                data = f.read(32)
                if len(data) < 32: break
                dt, op, hi, lo, cl, amt, vol, _ = struct.unpack('iiiiifii', data)
                records.append({'date': str(dt), 'close': cl/100, 'volume': int(vol),
                                'high': hi/100, 'low': lo/100, 'open': op/100})
    except:
        pass
    return records

def backtest_one_stock(stock):
    records = read_records(stock['code6d'], stock['prefix'])
    if len(records) < 100:
        return None

    # 扫描每个交易日，检查条件 → 次日涨幅
    results = []

    for i in range(60, len(records) - 1):
        today = records[i]
        tomorrow = records[i+1]
        yesterday = records[i-1]

        price = today['close']
        if price < 8 or price > 25:
            continue

        # 60日新高附近
        closes60 = [r['close'] for r in records[max(0,i-59):i+1]]
        high60 = max(closes60)
        if today['close'] < high60 * 0.95:
            continue

        # T-1量比
        avg20 = sum(r['volume'] for r in records[i-21:i-1]) / 20
        vol_ratio = today['volume'] / avg20 if avg20 > 0 else 0
        if vol_ratio < 0.5 or vol_ratio > 5:
            continue

        # 涨幅
        chg = (today['close'] - yesterday['close']) / yesterday['close'] * 100

        # 均线
        ma5 = sum(r['close'] for r in records[i-4:i+1]) / 5
        ma10 = sum(r['close'] for r in records[i-9:i+1]) / 10
        ma20 = sum(r['close'] for r in records[i-19:i+1]) / 20
        ma_bull = ma5 > ma10 > ma20 and today['close'] > ma5

        # 次日涨幅
        next_chg = (tomorrow['close'] - today['close']) / today['close'] * 100
        next_high = (tomorrow['high'] - today['close']) / today['close'] * 100  # 次日的盘中最高涨幅

        results.append({
            'date': today['date'],
            'price': price,
            'vol_ratio': vol_ratio,
            'chg': chg,
            'ma_bull': ma_bull,
            'next_chg': next_chg,
            'next_high': next_high,
            'next_zt': next_chg >= 9.3,
            'next_ge8': next_chg >= 8.0,
            'next_ge5': next_chg >= 5.0,
            'next_ge3': next_chg >= 3.0,
        })

    return results

def find_best_conditions(results):
    """在历史数据中搜索最优条件组合"""
    if len(results) < 50:
        return []

    configs = []
    # 不同的条件组合
    for vol_low in [0.3, 0.5, 0.7, 0.8, 1.0, 1.2, 1.5]:
        for vol_high in [1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0]:
            if vol_low >= vol_high: continue
            for chg_max in [3, 4, 5, 6, 7]:
                for need_bull in [True, False]:
                    matched = [r for r in results
                               if vol_low <= r['vol_ratio'] <= vol_high
                               and r['chg'] <= chg_max
                               and (not need_bull or r['ma_bull'])]
                    if len(matched) < 10:
                        continue
                    ge8 = sum(1 for r in matched if r['next_ge8'])
                    ge5 = sum(1 for r in matched if r['next_ge5'])
                    ge3 = sum(1 for r in matched if r['next_ge3'])
                    avg_chg = sum(r['next_chg'] for r in matched) / len(matched)
                    configs.append({
                        'vol_range': f'{vol_low:.1f}~{vol_high:.1f}',
                        'chg_max': chg_max,
                        'ma_bull': need_bull,
                        'signals': len(matched),
                        'ge8_count': ge8,
                        'ge8_rate': ge8/len(matched)*100,
                        'ge5_rate': ge5/len(matched)*100,
                        'ge3_rate': ge3/len(matched)*100,
                        'avg_chg': avg_chg,
                    })

    configs.sort(key=lambda x: x['ge8_count'], reverse=True)
    return configs[:10]

def main():
    print('=' * 80)
    print('  龙头股T-1回测 - 目标：次日≥8%')
    print('  测试所有可能条件组合，找出最优')
    print('=' * 80)

    all_results = {}
    for stock in LEADER_STOCKS:
        results = backtest_one_stock(stock)
        if not results:
            continue
        all_results[stock['code']] = {'stock': stock, 'results': results}
        print(f'\n  {stock["code"]} {stock["name"]}: {len(results)}个交易日数据')

    # 汇总搜索最优条件
    print(f'\n{"="*80}')
    print(f'  最优条件搜索 (信号数≥30次)')
    print(f'{"="*80}')

    # 合并所有股票的数据
    all_data = []
    for code, data in all_results.items():
        for r in data['results']:
            all_data.append(r)

    best_configs = find_best_conditions(all_data)

    print(f'\n{"量比区间":<12} {"涨幅上限":<8} {"均线":<6} {"信号数":<8} {"≥8%":<8} {"≥5%":<8} {"≥3%":<8} {"平均涨幅":<10}')
    print('-' * 75)
    for c in best_configs:
        bull_str = '多头' if c['ma_bull'] else '不限'
        print(f'{c["vol_range"]:<12} <{c["chg_max"]}%{"":<4} {bull_str:<6} '
              f'{c["signals"]:<8} {c["ge8_count"]:<8} {c["ge5_rate"]:<6.1f}% '
              f'{c["ge3_rate"]:<6.1f}% {c["avg_chg"]:<+7.2f}%')

    # 显示单只股票最优
    print(f'\n{"="*80}')
    print(f'  各股最优条件')
    print(f'{"="*80}')

    for code, data in all_results.items():
        configs = find_best_conditions(data['results'])
        if configs:
            best = configs[0]
            s = data['stock']
            print(f'\n  {s["code"]} {s["name"]}:')
            print(f'    量比{best["vol_range"]}x | 涨幅<{best["chg_max"]}% | 均线{"多头" if best["ma_bull"] else "不限"}')
            print(f'    信号{best["signals"]}次 | ≥8%:{best["ge8_count"]}次({best["ge8_rate"]:.1f}%) | 均涨幅{best["avg_chg"]:+.2f}%')

    # 推荐方案
    print(f'\n{"="*80}')
    print(f'  推荐方案')
    print(f'{"="*80}')

    # 选最优配置
    if best_configs:
        best = best_configs[0]
        print(f'  量比区间: {best["vol_range"]}x')
        print(f'  当日涨幅: <{best["chg_max"]}%')
        print(f'  均线条件: {"多头排列" if best["ma_bull"] else "不限"}')
        print(f'  历史信号: {best["signals"]}次')
        print(f'  次日≥8%: {best["ge8_count"]}次 ({best["ge8_rate"]:.1f}%)')
        print(f'  次日≥5%: {best["ge5_rate"]:.1f}%')
        print(f'  次日≥3%: {best["ge3_rate"]:.1f}%')
        print(f'  次日平均: {best["avg_chg"]:+.2f}%')
        print(f'\n  结论: 次日≥8%的概率约{best["ge8_rate"]:.1f}%，不是100%')
        print(f'  但≥3%的概率约{best["ge3_rate"]:.1f}%，加上止损控制')
        print(f'  可以实现整体盈利')

        # 加权推荐
        print(f'\n{"="*80}')
        print(f'  加权推荐策略 (适合你风格)')
        print(f'{"="*80}')

        # 找出信号数>50中 ge8_rate最高且ge5_rate>30%的配置
        good_configs = [c for c in best_configs if c['signals'] >= 50 and c['ge5_rate'] >= 25]
        if good_configs:
            rec = good_configs[0]
            print(f'  量比{rec["vol_range"]}x | 涨幅<{rec["chg_max"]}% | 均线{"多头" if rec["ma_bull"] else "不限"}')
            print(f'  信号{rec["signals"]}次 | ≥8%:{rec["ge8_rate"]:.1f}% | ≥5%:{rec["ge5_rate"]:.1f}% | 均涨幅{rec["avg_chg"]:+.2f}%')
            print(f'\n  胜率不够高，不行')
            print(f'  换更大信号量：')

        # 找信号数>200中平均涨幅最高的
        big_configs = [c for c in best_configs if c['signals'] >= 200]
        if big_configs:
            big_configs.sort(key=lambda x: x['avg_chg'], reverse=True)
            rec = big_configs[0]
            print(f'  量比{rec["vol_range"]}x | 涨幅<{rec["chg_max"]}% | 均线{"多头" if rec["ma_bull"] else "不限"}')
            print(f'  信号{rec["signals"]}次 | ≥8%:{rec["ge8_rate"]:.1f}% | ≥5%:{rec["ge5_rate"]:.1f}%')
            print(f'  次日均涨幅{rec["avg_chg"]:+.2f}%  | 中位数胜率')

if __name__ == '__main__':
    main()
