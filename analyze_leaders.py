# -*- coding: utf-8 -*-
"""
龙头股涨停前量价规律深度分析 + 个股脚本生成
基于TDX本地数据，跳过外部API依赖
"""
import os, struct, json
from datetime import date, datetime
from collections import defaultdict, Counter

TDX_PATH = r"C:\new_tdx"
OUTPUT_DIR = r"C:\Users\Administrator\sector_analysis"
STOCK_SCRIPTS_DIR = r"C:\Users\Administrator\stock_scripts"
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(STOCK_SCRIPTS_DIR, exist_ok=True)

# ===== 基础数据读取 =====
def read_day_file(filepath):
    records = []
    try:
        with open(filepath, 'rb') as f:
            while True:
                data = f.read(32)
                if len(data) < 32: break
                (dt, op, hi, lo, cl, amt, vol, _) = struct.unpack('iiiiifii', data)
                records.append({
                    'date': str(dt), 'open': op/100, 'high': hi/100,
                    'low': lo/100, 'close': cl/100, 'volume': int(vol)
                })
    except:
        pass
    return records

def is_valid_a_share(code):
    if code.startswith('6'):
        return code[:3] in ('600','601','603','605')
    elif code.startswith(('0','3')):
        return code[:3] in ('000','001','002','003','300')
    return False

# ===== 涨停分析 =====
def analyze_limit_ups(records, code_prefix):
    """分析涨停记录，返回详细每次涨停信息"""
    if len(records) < 60:
        return []
    limit_days = []
    for i in range(1, len(records)):
        pct = (records[i]['close'] - records[i-1]['close']) / records[i-1]['close'] * 100
        threshold = 18.5 if code_prefix in ('30','688','8') else 9.3
        if pct >= threshold:
            # 计算涨停前T-5到T-1的成交量规律
            vol_profile = []
            for offset in range(5, 0, -1):
                if i < offset + 20:
                    vol_profile.append(None)
                else:
                    day_vol = records[i-offset]['volume']
                    avg20 = sum(r['volume'] for r in records[i-offset-20:i-offset]) / 20
                    vol_profile.append(day_vol / avg20 if avg20 > 0 else None)

            limit_days.append({
                'index': i,
                'date': records[i]['date'],
                'close': records[i]['close'],
                'open': records[i]['open'],
                'low': records[i]['low'],
                'high': records[i]['high'],
                'volume': records[i]['volume'],
                'pct': round(pct, 2),
                'prev_close': records[i-1]['close'],
                'prev_vol': records[i-1]['volume'],
                'prev_chg': round((records[i-1]['close'] - records[i-2]['close']) / records[i-2]['close'] * 100, 2) if i >= 2 else 0,
                'vol_profile_t5_to_t1': vol_profile,  # [T-5, T-4, T-3, T-2, T-1]量比
            })
    return limit_days

def is_near_high(records, lookback=60):
    """是否接近N日新高"""
    if len(records) < 20:
        return False, 0, 0
    closes = [r['close'] for r in records]
    recent = closes[-min(lookback, len(closes)):]
    high = max(recent)
    low = min(recent)
    current = closes[-1]
    deviation = (current - high) / high * 100
    pct_from_low = (current - low) / low * 100
    return current >= high * 0.98, deviation, pct_from_low

# ===== 板块映射 =====
SECTOR_MAP = {
    '600769':'电力','600726':'电力','000767':'电力','000692':'电力',
    '600310':'电力','000037':'电力','000993':'电力','600719':'电力',
    '600505':'电力','600101':'电力','600644':'电力','000722':'电力',
    '603220':'AI算力','600105':'AI算力','600522':'AI算力',
    '600487':'AI算力','600498':'AI算力','002463':'AI算力',
    '000062':'半导体','600707':'半导体','600703':'半导体','603986':'半导体',
    '603177':'化工','002565':'化工','000822':'化工',
    '603353':'化工','600075':'化工','000731':'化工','000565':'化工',
    '000762':'有色','600259':'有色','002428':'有色','600961':'有色',
    '002460':'锂电','601208':'锂电','600152':'锂电',
    '002025':'军工','600760':'军工','600862':'军工',
    '603017':'工程机械','600815':'工程机械','001287':'工程机械',
    '002920':'汽配','600742':'汽配','603786':'汽配',
}

# ===== 全A扫描（跳过市值API） =====
def scan_strong_stocks():
    """扫描全A，找强势股（价格8~25, 60日新高附近, 涨停≥3次）"""
    results = []
    dirs = [
        (os.path.join(TDX_PATH, "vipdoc", "sh", "lday"), "sh"),
        (os.path.join(TDX_PATH, "vipdoc", "sz", "lday"), "sz"),
    ]

    total = 0
    for d, _ in dirs:
        if os.path.exists(d):
            total += len([f for f in os.listdir(d) if f.endswith('.day')])

    print(f"扫描全A股: {total}只...")
    processed = 0

    for lday_dir, prefix in dirs:
        if not os.path.exists(lday_dir):
            continue
        for fname in os.listdir(lday_dir):
            if not fname.endswith('.day'):
                continue
            code = fname.replace('.day', '').replace(prefix, '')
            if len(code) != 6 or not code.isdigit() or not is_valid_a_share(code):
                continue

            records = read_day_file(os.path.join(lday_dir, fname))
            if len(records) < 60:
                continue

            # 价格过滤（8~25元）
            price = records[-1]['close']
            if price < 8 or price > 25:
                continue

            # 接近60日新高
            near_high, dev, pct_from_low = is_near_high(records)
            if not near_high:
                continue

            # 涨停分析
            code_prefix = code[:2]
            limits = analyze_limit_ups(records, code_prefix)
            if len(limits) < 3:
                continue

            # 近60天涨停数
            recent60 = sum(1 for l in limits if l['index'] >= len(records) - 61)

            # 板块
            sector = SECTOR_MAP.get(code, '其他')

            # 综合评分
            score = len(limits) * 3 + recent60 * 5 + (10 if sector != '其他' else 0)

            results.append({
                'code': f"{prefix}.{code}",
                'code6d': code,
                'prefix': prefix,
                'price': round(price, 2),
                'limits': len(limits),
                'recent60': recent60,
                'near_high_dev': round(dev, 2),
                'pct_from_low': round(pct_from_low, 1),
                'sector': sector,
                'score': score,
                'records': records,
                'limit_days': limits,
            })

            processed += 1
            if processed % 200 == 0:
                print(f"  进度: {len(results)}只强势股 (扫描{processed}只)")

    print(f"  完成: 共{len(results)}只强势新高股")
    return results

# ===== 涨停前量价规律深度分析 =====
def analyze_limit_pattern(limit_days, records):
    """
    深度分析涨停前量价规律:
    1. 每次涨停前T-5到T-1的量比趋势
    2. 第N次涨停前 vs 第N+1次涨停前的量比对比
    3. 连续涨停时T-1量比的变化规律
    4. 涨停当日量比特征
    """
    if len(limit_days) < 3:
        return None

    result = {
        'total_limits': len(limit_days),
        # 所有涨停前T-1量比
        'all_t1_ratios': [],
        'all_t2_ratios': [],
        'all_t3_ratios': [],
        'all_limit_vol_ratios': [],
        # 相邻涨停的T-1量比变化
        't1_ratio_changes': [],
        # 连续涨停特征
        'consecutive_analysis': [],
    }

    for ld in limit_days:
        idx = ld['index']
        # T-1量比
        if idx >= 22:
            prev_vol = ld['prev_vol']
            avg20 = sum(r['volume'] for r in records[idx-21:idx-1]) / 20
            t1_ratio = prev_vol / avg20 if avg20 > 0 else 0
            result['all_t1_ratios'].append(round(t1_ratio, 2))
        else:
            result['all_t1_ratios'].append(None)

        # T-2量比
        if idx >= 23:
            v2 = records[idx-2]['volume']
            avg20 = sum(r['volume'] for r in records[idx-22:idx-2]) / 20
            t2_ratio = v2 / avg20 if avg20 > 0 else 0
            result['all_t2_ratios'].append(round(t2_ratio, 2))
        else:
            result['all_t2_ratios'].append(None)

        # T-3量比
        if idx >= 24:
            v3 = records[idx-3]['volume']
            avg20 = sum(r['volume'] for r in records[idx-23:idx-3]) / 20
            t3_ratio = v3 / avg20 if avg20 > 0 else 0
            result['all_t3_ratios'].append(round(t3_ratio, 2))
        else:
            result['all_t3_ratios'].append(None)

        # 涨停当日量比
        if idx >= 20:
            v_lim = ld['volume']
            avg20 = sum(r['volume'] for r in records[idx-20:idx]) / 20
            lim_ratio = v_lim / avg20 if avg20 > 0 else 0
            result['all_limit_vol_ratios'].append(round(lim_ratio, 2))
        else:
            result['all_limit_vol_ratios'].append(None)

    # 相邻涨停的T-1量比变化
    valid_t1 = [r for r in result['all_t1_ratios'] if r is not None and r > 0]
    for i in range(1, len(valid_t1)):
        if valid_t1[i-1] > 0:
            change = (valid_t1[i] - valid_t1[i-1]) / valid_t1[i-1] * 100
            result['t1_ratio_changes'].append(round(change, 1))

    # 连续涨停分析（日期连续 = 连续涨停）
    dates = sorted([ld['date'] for ld in limit_days])
    consecutive_groups = []
    current_group = [dates[0]]
    for i in range(1, len(dates)):
        d1, d2 = int(dates[i-1]), int(dates[i])
        if d2 - d1 <= 3:  # 间隔不超过3天算连续
            current_group.append(dates[i])
        else:
            if len(current_group) >= 2:
                consecutive_groups.append(current_group)
            current_group = [dates[i]]
    if len(current_group) >= 2:
        consecutive_groups.append(current_group)

    result['consecutive_groups'] = consecutive_groups

    # 统计T-1量比范围分布
    t1_valid = [r for r in result['all_t1_ratios'] if r is not None]
    if t1_valid:
        result['t1_mean'] = round(sum(t1_valid) / len(t1_valid), 2)
        result['t1_min'] = min(t1_valid)
        result['t1_max'] = max(t1_valid)
        result['t1_median'] = sorted(t1_valid)[len(t1_valid)//2]
        result['t1_most_common_range'] = get_most_common_range(t1_valid)
    else:
        result['t1_mean'] = 0

    # 涨停当日量比统计
    lv_valid = [r for r in result['all_limit_vol_ratios'] if r is not None]
    if lv_valid:
        result['limit_vol_mean'] = round(sum(lv_valid) / len(lv_valid), 2)

    # 相邻T-1变化统计
    if result['t1_ratio_changes']:
        chg = result['t1_ratio_changes']
        result['t1_change_mean'] = round(sum(chg) / len(chg), 1)
        result['t1_change_trend'] = '递增' if sum(chg) > 0 else '递减'

    return result

def get_most_common_range(values, bins=5):
    """找出最密集的量比区间"""
    if not values:
        return ''
    min_v, max_v = min(values), max(values)
    if max_v - min_v < 0.5:
        return f'{min_v:.1f}~{max_v:.1f}'
    bin_w = (max_v - min_v) / bins
    ranges = Counter()
    for v in values:
        idx = min(int((v - min_v) / bin_w), bins - 1)
        label = f'{min_v + idx * bin_w:.1f}~{min_v + (idx+1) * bin_w:.1f}'
        ranges[label] += 1
    return ranges.most_common(1)[0][0]

# ===== 生成个股专属脚本 =====
def generate_stock_script(stock, pattern):
    """为每个股票生成独立的选股脚本"""
    code = stock['code']
    code6d = stock['code6d']
    price = stock['price']
    sector = stock['sector']
    limits = stock['limits']
    limit_days = stock['limit_days']
    records = stock['records']

    t1_mean = pattern['t1_mean'] if pattern and pattern.get('t1_mean') else 1.0
    limit_vol_mean = pattern.get('limit_vol_mean', 2.0) if pattern else 2.0
    t1_trend = pattern.get('t1_change_trend', '') if pattern else ''

    # 构建T-1量比阈值
    t1_low = max(0.5, t1_mean * 0.6)
    t1_high = t1_mean * 1.8

    # 用模板替换的方式生成脚本，避免f-string嵌套转义地狱
    tpl = '''# -*- coding: utf-8 -*-
"""
__CODE__ 专属选股脚本
板块: __SECTOR__ | 现价: __PRICE__元 | 历史涨停: __LIMITS__次
策略: 涨停前日买入 -> 等次日涨停

【核心规律】
- 历史涨停前T-1量比均值: __T1_MEAN__x (区间 __T1_LOW__x ~ __T1_HIGH__x)
- 涨停当日量比均值: __LIMIT_VOL_MEAN__x
- T-1量比变化趋势: __T1_TREND__
- 价格区间: 8~25元, 60日新高附近
"""
import os, struct
from datetime import date, datetime

TDX_PATH = r"C:\\new_tdx"
CODE = "__CODE__"
CODE_6D = "__CODE6D__"
PREFIX = "__PREFIX__"
SECTOR = "__SECTOR__"
T1_VOL_RATIO_MEAN = __T1_MEAN__
T1_LOW = __T1_LOW__
T1_HIGH = __T1_HIGH__

def read_records():
    fpath = os.path.join(TDX_PATH, "vipdoc", PREFIX, "lday", f"{PREFIX}{CODE_6D}.day")
    records = []
    try:
        with open(fpath, "rb") as f:
            while True:
                data = f.read(32)
                if len(data) < 32: break
                dt, op, hi, lo, cl, amt, vol, _ = struct.unpack("iiiiifii", data)
                records.append({
                    "date": str(dt), "close": cl/100, "volume": int(vol),
                    "high": hi/100, "low": lo/100, "open": op/100
                })
    except:
        pass
    return records

def check_signal():
    """检查是否出现买入信号"""
    records = read_records()
    if len(records) < 60:
        return {'signal': False, 'reason': '数据不足'}

    last = records[-1]
    prev = records[-2]

    # 价格区间检查
    if last['close'] < 8 or last['close'] > 25:
        return {'signal': False, 'reason': f"价格{last['close']:.2f}不在8~25区间"}

    # 是否接近60日新高
    closes = [r['close'] for r in records]
    recent60_high = max(closes[-60:])
    if last['close'] < recent60_high * 0.95:
        dev = (recent60_high / last['close'] - 1) * 100
        return {'signal': False, 'reason': f'距60日高{dev:.1f}%, 偏离过大'}

    # 当日涨幅
    chg = (last['close'] - prev['close']) / prev['close'] * 100

    # T-1量比 （今日量比昨日均量）
    t1_vol = last['volume']
    avg20 = sum(r['volume'] for r in records[-22:-2]) / 20
    vol_ratio = t1_vol / avg20 if avg20 > 0 else 0

    # 核心信号: 量比在历史T-1范围内 + 涨幅适中
    reasons = []
    score = 0

    if T1_LOW <= vol_ratio <= T1_HIGH:
        score += 40
        reasons.append(f'T-1量比{vol_ratio:.2f}x在历史区间[{T1_LOW:.1f}~{T1_HIGH:.1f}]')
    else:
        reasons.append(f'T-1量比{vol_ratio:.2f}x偏离历史区间')

    if 0 < chg <= 6:
        score += 30
        reasons.append(f'涨幅{chg:+.1f}%适中')
    elif chg > 7:
        score -= 20
        reasons.append(f'涨幅{chg:+.1f}%偏高危险')

    # 均线多头
    ma5 = sum(closes[-5:]) / 5
    ma10 = sum(closes[-10:]) / 10
    ma20 = sum(closes[-20:]) / 20
    if ma5 > ma10 > ma20:
        score += 20
        reasons.append('均线多头排列')
    elif last['close'] > ma5 > ma10:
        score += 10
        reasons.append('均线偏多')

    # 量比递增趋势
    if len(records) > 25:
        avg5 = sum(r['volume'] for r in records[-25:-5]) / 20
        r5 = records[-5]['volume'] / avg5 if avg5 > 0 else 0
        r1 = t1_vol / avg5 if avg5 > 0 else 0
        if r1 > r5:
            score += 10
            reasons.append('量比递增(量价配合)')

    return {
        'signal': score >= 60,
        'score': score,
        'price': last['close'],
        'change': round(chg, 2),
        'vol_ratio': round(vol_ratio, 2),
        'ma5': round(ma5, 2),
        'ma10': round(ma10, 2),
        'ma20': round(ma20, 2),
        'reasons': reasons,
        'target_zt': round(prev['close'] * 1.1 * 100) / 100,
        'stop_loss': round(ma20 - 0.2, 2),
    }

def main():
    print(f'=== {CODE} 专属选股信号 ===')
    print(f'板块: {SECTOR}')
    result = check_signal()
    if result['signal']:
        print(f'* 买入信号! 评分: {result["score"]}')
        for r in result['reasons']:
            print(f'  + {r}')
        print(f'  现价: {result["price"]:.2f}')
        print(f'  目标涨停: {result["target_zt"]:.2f} ({(result["target_zt"]/result["price"]-1)*100:.1f}%)')
        print(f'  止损: {result["stop_loss"]:.2f}')
    else:
        print(f'  无信号 (评分{result["score"]})')
        for r in result['reasons']:
            print(f'  - {r}')

if __name__ == "__main__":
    main()
'''
    replacements = {
        '__CODE__': str(code),
        '__CODE6D__': str(code6d),
        '__PREFIX__': str(stock['prefix']),
        '__PRICE__': str(price),
        '__SECTOR__': str(sector),
        '__LIMITS__': str(limits),
        '__T1_MEAN__': f'{t1_mean:.2f}',
        '__T1_LOW__': f'{t1_low:.1f}',
        '__T1_HIGH__': f'{t1_high:.1f}',
        '__LIMIT_VOL_MEAN__': f'{limit_vol_mean:.2f}',
        '__T1_TREND__': str(t1_trend) if t1_trend else '无明显规律',
    }
    for k, v in replacements.items():
        tpl = tpl.replace(k, v)
    return tpl

# ===== 主流程 =====
def main():
    print("=" * 80)
    print(f"  龙头股涨停前量价规律分析 - {date.today().isoformat()}")
    print("=" * 80)

    # 1) 扫描强势股
    strong_stocks = scan_strong_stocks()
    if not strong_stocks:
        print("未找到强势股")
        return

    # 2) 按板块分组
    sector_groups = defaultdict(list)
    for s in strong_stocks:
        sector_groups[s['sector']].append(s)

    # 3) 每个板块评出龙头
    all_leaders = []
    print(f"\n{'='*80}")
    print(f"  各板块龙头股")
    print(f"{'='*80}")

    # 板块中按评分排序，取前3
    for sector, stocks in sorted(sector_groups.items(), key=lambda x: len(x[1]), reverse=True):
        stocks.sort(key=lambda x: x['score'], reverse=True)
        leaders = stocks[:3]

        print(f"\n【{sector}】{len(stocks)}只创新高")
        for i, s in enumerate(leaders, 1):
            print(f"  #{i} {s['code']} 涨停{s['limits']}次(近60天{s['recent60']}次) "
                  f"评分{s['score']} 现价{s['price']}")
            all_leaders.append(s)

    print(f"\n龙头股总数: {len(all_leaders)}只")

    # 4) 对每只龙头股做涨停前量价规律深度分析
    print(f"\n{'='*80}")
    print(f"  涨停前量价规律深度分析")
    print(f"{'='*80}")

    leader_patterns = []
    for s in all_leaders:
        pattern = analyze_limit_pattern(s['limit_days'], s['records'])
        if not pattern:
            continue

        leader_patterns.append((s, pattern))

        t1_str = ', '.join([str(r) for r in (pattern['all_t1_ratios'][-5:] if len(pattern['all_t1_ratios']) > 5 else pattern['all_t1_ratios'])])
        print(f"\n{s['code']} [{s['sector']}] 涨停{s['limits']}次")
        print(f"  近5次T-1量比: {t1_str}")
        print(f"  T-1量比均值: {pattern.get('t1_mean', '?')}x | 范围: {pattern.get('t1_min', '?')}~{pattern.get('t1_max', '?')}x")
        print(f"  涨停日量比均值: {pattern.get('limit_vol_mean', '?')}x")
        if pattern.get('t1_change_trend'):
            print(f"  相邻T-1变化: {pattern['t1_change_trend']} (均值{pattern.get('t1_change_mean', '?')}%)")
        if pattern.get('consecutive_groups'):
            print(f"  连续涨停组: {len(pattern['consecutive_groups'])}次连板")
        print(f"  T-1量比密集区间: {pattern.get('t1_most_common_range', '?')}")

    # 5) 生成个股专属脚本
    print(f"\n{'='*80}")
    print(f"  生成个股专属选股脚本")
    print(f"{'='*80}")

    for s, pattern in leader_patterns:
        script = generate_stock_script(s, pattern)
        script_name = f"stock_{s['code6d']}.py"
        script_path = os.path.join(STOCK_SCRIPTS_DIR, script_name)
        with open(script_path, 'w', encoding='utf-8') as f:
            f.write(script)
        print(f"  生成: {script_name} ({s['code']} [{s['sector']}])")

    # 6) 保存分析报告
    report = {
        'date': date.today().isoformat(),
        'total_strong_stocks': len(strong_stocks),
        'total_leaders': len(all_leaders),
        'sectors': {sector: len(stocks) for sector, stocks in sector_groups.items()},
        'leaders': []
    }

    for s, pattern in leader_patterns:
        report['leaders'].append({
            'code': s['code'],
            'sector': s['sector'],
            'price': s['price'],
            'limits': s['limits'],
            'recent60': s['recent60'],
            't1_mean': pattern.get('t1_mean'),
            't1_range': f"{pattern.get('t1_min', '?')}~{pattern.get('t1_max', '?')}",
            't1_change_trend': pattern.get('t1_change_trend', ''),
            'limit_vol_mean': pattern.get('limit_vol_mean'),
            't1_most_common_range': pattern.get('t1_most_common_range', ''),
        })

    report_path = os.path.join(OUTPUT_DIR, 'leader_analysis.json')
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\n分析报告: {report_path}")

    # 7) 策略可行性评估
    print(f"\n{'='*80}")
    print(f"  策略可行性评估: T-1买入 → 次日涨停")
    print(f"{'='*80}")
    print(f"  分析股票: {len(leader_patterns)}只龙头股")
    print(f"  总涨停事件: {sum(p['total_limits'] for _, p in leader_patterns)}次")

    all_t1_ratios = []
    for _, p in leader_patterns:
        all_t1_ratios.extend([r for r in p['all_t1_ratios'] if r is not None])

    if all_t1_ratios:
        mean_t1 = sum(all_t1_ratios) / len(all_t1_ratios)
        median_t1 = sorted(all_t1_ratios)[len(all_t1_ratios)//2]

        # 分析T-1量比分布
        in_range = sum(1 for r in all_t1_ratios if 0.6 <= r <= 2.0)
        high_vol = sum(1 for r in all_t1_ratios if r > 2.0)
        low_vol = sum(1 for r in all_t1_ratios if r < 0.6)

        print(f"\n  【T-1成交量规律】")
        print(f"  平均量比: {mean_t1:.2f}x | 中位数: {median_t1:.2f}x")
        print(f"  分布: 缩量(<0.6x) {low_vol}次({low_vol/len(all_t1_ratios)*100:.0f}%)")
        print(f"        正常(0.6~2.0x) {in_range}次({in_range/len(all_t1_ratios)*100:.0f}%)")
        print(f"        放量(>2.0x) {high_vol}次({high_vol/len(all_t1_ratios)*100:.0f}%)")

        print(f"\n  【结论】")
        if mean_t1 > 1.0 and mean_t1 < 2.0:
            print(f"[OK] T-1量比均值{mean_t1:.2f}x, 在合理范围")
            print(f"[OK] 策略可行性: {'高' if in_range/len(all_t1_ratios) > 0.5 else '中'}")
        else:
            print(f"[!] T-1量比均值{mean_t1:.2f}x, 波动较大")

        # 检查是否有递增规律
        increasing_count = sum(1 for _, p in leader_patterns if p.get('t1_change_trend') == '递增')
        decreasing_count = sum(1 for _, p in leader_patterns if p.get('t1_change_trend') == '递减')
        print(f"  相邻涨停T-1量比: 递增{increasing_count}只 / 递减{decreasing_count}只")

        has_pattern = increasing_count + decreasing_count
        if has_pattern > 0:
            print(f"  {increasing_count}/{len(leader_patterns)}的龙头股呈现T-1量比递增规律")

    print(f"\n{'='*80}")
    print(f"  个股脚本已生成: {STOCK_SCRIPTS_DIR}")
    print(f"  运行方式: python stock_scripts\\stock_XXXXXX.py")
    print(f"{'='*80}")

if __name__ == "__main__":
    main()
