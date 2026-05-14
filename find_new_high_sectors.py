# -*- coding: utf-8 -*-
"""
找出创新高的概念板块及其龙头股 - 使用东财直连API+重试
"""
import pandas as pd
import numpy as np
from datetime import datetime, date, timedelta
import os, json, urllib.request, time, struct

TDX_PATH = r"C:\new_tdx"
OUTPUT_DIR = r"C:\Users\Administrator\sector_analysis"
os.makedirs(OUTPUT_DIR, exist_ok=True)

def api_get(url, max_retries=3, timeout=15):
    """带重试的API GET请求"""
    for i in range(max_retries):
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Referer': 'http://quote.eastmoney.com/'
            })
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except Exception as e:
            if i < max_retries - 1:
                time.sleep(1)
            else:
                raise e
    return None

def get_all_concept_boards():
    """获取所有概念板块列表（东财直连）"""
    url = "http://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=500&po=1&np=1&fs=m:90+t:3&fields=f12,f14,f3,f20,f4"
    data = api_get(url)
    items = []
    if data and 'data' in data and 'diff' in data['data']:
        for item in data['data']['diff']:
            items.append({
                'code': str(item.get('f12', '')),
                'name': str(item.get('f14', '')),
                'change': float(item.get('f3', 0) or 0),
                'index': item.get('f4', 0) or 0,
                'total_mv': float(item.get('f20', 0) or 0),
            })
    # 按涨幅倒序
    items.sort(key=lambda x: x['change'], reverse=True)
    print(f"  获取概念板块: {len(items)}个")
    return items

def get_board_kline(bk_code):
    """获取板块K线数据（东财）"""
    # 先获取日K线数据
    url = f"http://push2.eastmoney.com/api/qt/stock/kline/get?secid=90.{bk_code}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=1&beg=20251001&end={date.today().strftime('%Y%m%d')}"
    try:
        data = api_get(url)
        if data and 'data' in data and 'klines' in data['data']:
            lines = []
            for line_str in data['data']['klines']:
                parts = line_str.split(',')
                if len(parts) >= 6:
                    lines.append({
                        'date': parts[0],
                        'open': float(parts[1]),
                        'close': float(parts[2]),
                        'high': float(parts[3]),
                        'low': float(parts[4]),
                        'volume': float(parts[5]),
                    })
            return lines
    except:
        pass
    # fallback: 用更早的开始日期
    try:
        url2 = f"http://push2.eastmoney.com/api/qt/stock/kline/get?secid=90.{bk_code}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=1&beg=20260101&end={date.today().strftime('%Y%m%d')}"
        data = api_get(url2)
        if data and 'data' in data and 'klines' in data['data']:
            lines = []
            for line_str in data['data']['klines']:
                parts = line_str.split(',')
                if len(parts) >= 6:
                    lines.append({
                        'date': parts[0],
                        'open': float(parts[1]),
                        'close': float(parts[2]),
                        'high': float(parts[3]),
                        'low': float(parts[4]),
                        'volume': float(parts[5]),
                    })
            return lines
    except:
        pass
    return []

def is_at_new_high(kline_data, lookback=60):
    """判断板块是否处于近期新高"""
    if len(kline_data) < 20:
        return False, 0, 0
    closes = [k['close'] for k in kline_data]
    latest = closes[-1]
    recent = closes[-min(lookback, len(closes)):]
    high_since = max(recent)
    deviation = (latest - high_since) / high_since * 100
    is_new_high = latest >= high_since * 0.995
    return is_new_high, deviation, high_since

def get_board_constituents(bk_code):
    """获取板块成分股"""
    url = f"http://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=500&po=0&np=1&fs=b:{bk_code}+f:!50&fields=f12,f14,f3,f20"
    try:
        data = api_get(url)
        stocks = []
        if data and 'data' in data and 'diff' in data['data']:
            for item in data['data']['diff']:
                code = str(item.get('f12', ''))
                name = str(item.get('f14', ''))
                chg = float(item.get('f3', 0) or 0)
                mv = float(item.get('f20', 0) or 0)
                if code and len(code) == 6:
                    stocks.append({
                        'code': code,
                        'name': name,
                        'change': chg,
                        'market_cap': mv / 1e8 if mv > 1e8 else mv,
                    })
        return stocks
    except:
        pass
    return []

def read_tdx_day(prefix, code):
    """读取通达信日线数据"""
    fpath = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code}.day")
    if not os.path.exists(fpath):
        return []
    records = []
    try:
        with open(fpath, 'rb') as f:
            while True:
                data = f.read(32)
                if len(data) < 32: break
                (dt, op, hi, lo, cl, amt, vol, _) = struct.unpack('iiiiifii', data)
                records.append({
                    'date': str(dt), 'close': cl/100, 'volume': int(vol),
                    'high': hi/100, 'low': lo/100, 'open': op/100
                })
    except:
        pass
    return records

def count_limit_ups(records):
    """统计涨停记录，返回详细每次涨停信息"""
    limit_days = []
    for i in range(1, len(records)):
        pct = (records[i]['close'] - records[i-1]['close']) / records[i-1]['close'] * 100
        is_cyb = records[i-1]['close'] > 0 and records[i-1]['close'] < records[i]['close']
        threshold = 18.5 if records[i-1]['close'] > 0 else 9.3
        # 更准确的判断
        code_prefix_check = ''  # won't know from just records
        if pct >= 9.3:
            if pct >= 18.5:
                limit_days.append({'index': i, 'pct': pct})
            elif pct < 15:  # 排除300/688在10%的情况
                limit_days.append({'index': i, 'pct': pct})
    return limit_days

def is_valid_a_share(code):
    """仅A股正股"""
    if code.startswith('6'):
        return code[:3] in ('600','601','603','605')
    elif code.startswith(('0','3')):
        return code[:3] in ('000','001','002','003','300')
    return False

def get_recent_performance(records, n=20):
    if len(records) < n:
        return 0
    return (records[-1]['close'] - records[-n]['close']) / records[-n]['close'] * 100

# ===== 主流程 =====
def main():
    print("=" * 80)
    print(f"  创新高板块扫描 - {date.today().isoformat()}")
    print("=" * 80)

    # 1) 获取所有概念板块
    boards = get_all_concept_boards()
    if not boards:
        print("  无法获取板块数据，退出")
        return {}, {}, []

    # 2) 筛选涨幅排序前80个，逐个检查是否创新高
    top_boards = boards[:80]
    print(f"\n分析前{len(top_boards)}个概念板块的历史新高情况...")

    new_high_sectors = []
    for i, b in enumerate(top_boards):
        kline = get_board_kline(b['code'])
        if not kline or len(kline) < 30:
            print(f"  [{i+1}/{len(top_boards)}] {b['name']} - 数据不足({len(kline)}天)")
            continue

        is_new_high, dev, high_px = is_at_new_high(kline, lookback=60)
        status = "✓创新高" if is_new_high else ""
        print(f"  [{i+1}/{len(top_boards)}] {b['name']} 涨幅{b['change']:+.1f}% {status}")

        if is_new_high:
            cons = get_board_constituents(b['code'])
            new_high_sectors.append({
                'bk_code': b['code'],
                'bk_name': b['name'],
                'change': b['change'],
                'deviation': dev,
                'close': kline[-1]['close'],
                'hist_len': len(kline),
                'constituents': cons
            })

        time.sleep(0.3)  # 避免请求过快

    # 按涨幅排序
    new_high_sectors.sort(key=lambda x: x['change'], reverse=True)

    print(f"\n{'='*80}")
    print(f"  创新高板块: {len(new_high_sectors)}个 (60日新高)")
    print(f"{'='*80}")
    for s in new_high_sectors:
        cons_count = len(s['constituents']) if s['constituents'] else 0
        print(f"  {s['bk_name']:<16} {s['bk_code']:<8} {s['change']:<+8.2f}% 距前高{s['deviation']:<+7.2f}% 成分股{cons_count}只")

    # 3) 对每个创新高板块，找出龙头股
    print(f"\n{'='*80}")
    print(f"  龙头股识别 (涨停基因+市值30-500亿)")
    print(f"{'='*80}")

    sector_leaders = {}

    for s in new_high_sectors[:10]:
        cons = s.get('constituents', [])
        if not cons:
            continue

        stock_codes = [c['code'] for c in cons if is_valid_a_share(c['code'])]

        # 分析涨停基因
        candidates = []
        for code in stock_codes:
            prefix = 'sh' if code.startswith('6') else 'sz'
            records = read_tdx_day(prefix, code)
            if len(records) < 60:
                continue

            limit_indices = []
            for i in range(1, len(records)):
                pct = (records[i]['close'] - records[i-1]['close']) / records[i-1]['close'] * 100
                threshold = 18.5 if code[:2] in ('30','688') else 9.3
                if pct >= threshold:
                    limit_indices.append(i)

            if len(limit_indices) < 3:
                continue

            # 找对应的市值信息
            mv = 0
            for c in cons:
                if c['code'] == code:
                    mv = c['market_cap']
                    break

            if mv < 20 or mv > 500:
                continue

            recent_chg = get_recent_performance(records, 20)
            recent60 = sum(1 for idx in limit_indices if idx >= len(records) - 61)

            # 综合评分
            gene_score = min(50, len(limit_indices) * 2 + recent60 * 3)
            perf_score = min(30, max(0, recent_chg * 2))
            mv_score = 20 if 30 <= mv <= 200 else (10 if 20 <= mv <= 500 else 0)
            total_score = gene_score + perf_score + mv_score

            candidates.append({
                'code': f"{prefix}.{code}",
                'name': code,
                'total_limits': len(limit_indices),
                'recent60': recent60,
                'market_cap': mv,
                'recent_chg': recent_chg,
                'last_close': records[-1]['close'],
                'score': total_score
            })

        candidates.sort(key=lambda x: x['score'], reverse=True)
        top = candidates[:3]

        if top:
            sector_leaders[s['bk_name']] = {
                'bk_code': s['bk_code'],
                'bk_change': s['change'],
                'leaders': top
            }

            print(f"\n【{s['bk_name']}】{s['change']:+.1f}%")
            for i, c in enumerate(top, 1):
                print(f"  #{i} {c['code']} 评分{c['score']} 涨停{c['total_limits']}次(近60天{c['recent60']}次) 市值{c['market_cap']:.0f}亿 近期{c['recent_chg']:+.1f}%")

    # 4) 保存结果
    result = {
        'scan_date': date.today().isoformat(),
        'new_high_sectors': [{
            'name': s['bk_name'],
            'code': s['bk_code'],
            'change': s['change']
        } for s in new_high_sectors],
        'sector_leaders': {
            sector: {
                'bk_code': info['bk_code'],
                'bk_change': info['bk_change'],
                'leaders': info['leaders']
            }
            for sector, info in sector_leaders.items()
        }
    }

    out_path = os.path.join(OUTPUT_DIR, 'new_high_sectors.json')
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"\n结果已保存: {out_path}")

    # 5) 汇总所有龙头股
    all_leaders = {}
    for sector, info in sector_leaders.items():
        for c in info['leaders']:
            code = c['code']
            if code not in all_leaders:
                all_leaders[code] = {
                    'code': code,
                    'sectors': [],
                    'total_limits': c['total_limits'],
                    'market_cap': c['market_cap'],
                    'last_close': c['last_close']
                }
            all_leaders[code]['sectors'].append(sector)

    print(f"\n{'='*80}")
    print(f"  龙头股汇总 (去重后共{len(all_leaders)}只)")
    print(f"{'='*80}")
    for code, info in sorted(all_leaders.items(), key=lambda x: x[1]['total_limits'], reverse=True):
        sec_str = '/'.join(info['sectors'])
        print(f"  {code} 涨停{info['total_limits']}次 市值{info['market_cap']:.0f}亿 [{sec_str}]")

    return all_leaders, sector_leaders, new_high_sectors

if __name__ == "__main__":
    all_leaders, sector_leaders, new_high_sectors = main()
