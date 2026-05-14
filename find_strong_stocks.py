# -*- coding: utf-8 -*-
"""
基于TDX本地数据：找创新高强势股 → 归板块 → 定龙头
只做10~20元、50~200亿市值、涨停基因好的强势股
"""
import os, struct, json, urllib.request
from datetime import date, datetime
from collections import defaultdict

TDX_PATH = r"C:\new_tdx"
OUTPUT_DIR = r"C:\Users\Administrator\sector_analysis"
os.makedirs(OUTPUT_DIR, exist_ok=True)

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
def analyze_limit_ups(records):
    """分析涨停记录，返回详细每次涨停信息"""
    if len(records) < 60:
        return []
    limit_days = []
    for i in range(1, len(records)):
        pct = (records[i]['close'] - records[i-1]['close']) / records[i-1]['close'] * 100
        is_cyb = records[i-1]['close'] > 0
        threshold = 18.5 if is_cyb and records[i-1]['close'] > 0 and False else 9.3
        # 用实际值判断
        code_pfix_check = ''  # can't get from records alone
        real_threshold = 9.3
        # 检查是否创业板/科创板（价格跳变超过18%）
        if pct >= 18.5:
            real_threshold = 18.5
        if pct >= real_threshold:
            limit_days.append({
                'index': i,
                'date': records[i]['date'],
                'close': records[i]['close'],
                'open': records[i]['open'],
                'low': records[i]['low'],
                'volume': records[i]['volume'],
                'amount': records[i].get('amount', 0),
                'pct': pct,
                'prev_vol': records[i-1]['volume'],
                'prev_close': records[i-1]['close'],
            })
    return limit_days

def is_near_high(closes, lookback=60):
    """是否接近60日新高（允许1%误差）"""
    if len(closes) < 20:
        return False, 0
    recent = closes[-min(lookback, len(closes)):]
    high = max(recent)
    current = closes[-1]
    deviation = (current - high) / high * 100
    return current >= high * 0.99, deviation

# ===== 板块映射（扩展版）=====
SECTOR_MAP = {
    # 电力
    '600769':'电力','600726':'电力','000767':'电力','000692':'电力',
    '600310':'电力','000037':'电力','000993':'电力','600719':'电力',
    '600505':'电力','600101':'电力','600644':'电力','000722':'电力',
    '000601':'电力','600163':'电力','600396':'电力','000899':'电力',
    '000531':'电力','600780':'电力','600979':'电力','600023':'电力',
    '600886':'电力','600900':'电力','600011':'电力','600025':'电力',
    # AI算力/通信
    '603220':'AI算力','600105':'AI算力','600522':'AI算力',
    '600487':'AI算力','600498':'AI算力','002463':'AI算力',
    '300308':'AI算力','300502':'AI算力','300394':'AI算力',
    '300620':'AI算力','603083':'AI算力','688668':'AI算力',
    '300913':'AI算力','002281':'AI算力',
    # 半导体/芯片
    '000062':'半导体','600707':'半导体','600703':'半导体','603986':'半导体',
    '300661':'半导体','300604':'半导体','002371':'半导体',
    '300672':'半导体','600171':'半导体','300456':'半导体',
    '688012':'半导体','688981':'半导体',
    # 化工
    '603177':'化工','002565':'化工','000822':'化工',
    '603353':'化工','600075':'化工','000731':'化工','000565':'化工',
    '600746':'化工','600727':'化工','600618':'化工','600470':'化工',
    # 有色
    '000762':'有色','600259':'有色','002428':'有色','600961':'有色',
    '600489':'有色','600547':'有色','601899':'有色',
    # 锂电
    '002460':'锂电','601208':'锂电','600152':'锂电',
    '300054':'锂电','002256':'锂电','603906':'锂电','002706':'锂电',
    '300014':'锂电','300750':'锂电','002074':'锂电',
    # 军工
    '002025':'军工','600760':'军工','600862':'军工',
    '600391':'军工','600118':'军工','000733':'军工',
    # 工程机械
    '603017':'工程机械','600815':'工程机械','001287':'工程机械',
    # 汽车/汽配
    '002920':'汽配','600742':'汽配','603786':'汽配',
    '000625':'汽车','601127':'汽车',
    # 医药
    '000538':'医药','600276':'医药','300760':'医药',
    # 大消费
    '600519':'白酒','000858':'白酒','000568':'白酒',
    '600887':'食品','600882':'食品',
}
# 主题词扩展匹配
SECTOR_KEYWORDS = {
    'AI算力': ['算力','AI','人工智能','通信','5G','光模块','数据中心','CPO','CHATGPT','GPT','大模型'],
    '半导体': ['半导体','芯片','集成电路','光刻','封测','存储','算力芯片','碳化硅','CHIPLET'],
    '电力': ['电力','电网','能源','光伏','风电','绿电','特高压','碳中和','核电'],
    '军工': ['军工','航天','航空','国防','卫星','船舶','大飞机','无人机'],
    '有色': ['有色','稀土','黄金','锗','钨','钼','铜','铝','锂矿','小金属','贵金属'],
    '化工': ['化工','化学','化肥','农药','化纤','氟化工','磷化工'],
    '锂电': ['锂','电池','新能源车','钠离子','固态电池','充电桩','储能'],
    '汽配': ['汽车','汽配','零部件','特斯拉','华为汽车','自动驾驶','无人驾驶'],
}

def get_stock_sectors_from_map(code_6d):
    """从静态映射获取板块"""
    if code_6d in SECTOR_MAP:
        return [SECTOR_MAP[code_6d]]
    return []

# ===== 市值获取（使用可用的API）=====
def get_market_cap_batch(codes_list, max_batch=400):
    """批量获取市值（亿）"""
    secid_map = {'6': '1.', '0': '0.', '3': '0.'}
    mv_map = {}
    # 只取前max_batch只
    codes_list = codes_list[:max_batch]
    url_template = "http://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&fields=f12,f20&secids={}"

    for i in range(0, len(codes_list), 100):
        batch = codes_list[i:i+100]
        secids = [f"{secid_map.get(c[0], '1.')}{c}" for c in batch]
        if not secids:
            continue
        try:
            url = url_template.format(','.join(secids))
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                if data and 'data' in data and 'diff' in data['data']:
                    for item in data['data']['diff']:
                        c = str(item.get('f12', ''))
                        mv = item.get('f20', 0)
                        if c and mv:
                            mv_map[c] = mv / 1e8 if mv > 1e8 else mv
        except:
            pass
    return mv_map

# ===== 全A扫描 =====
def scan_all_stocks():
    """扫描全A股，找出强势股"""
    results = []
    dirs = [
        (os.path.join(TDX_PATH, "vipdoc", "sh", "lday"), "sh"),
        (os.path.join(TDX_PATH, "vipdoc", "sz", "lday"), "sz"),
    ]

    total = 0
    for d, _ in dirs:
        if os.path.exists(d):
            total += len([f for f in os.listdir(d) if f.endswith('.day')])

    print(f"全A扫描: {total}只...")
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

            # 分析涨停
            limits = analyze_limit_ups(records)
            if len(limits) < 3:
                continue

            closes = [r['close'] for r in records]
            last = records[-1]
            price = last['close']

            # 用户要求价格10~20元
            if price < 8 or price > 25:
                continue

            # 检查是否接近60日新高
            near_high, deviation = is_near_high(closes)
            if not near_high:
                continue

            # 近60天涨停数
            recent60 = sum(1 for l in limits if l['index'] >= len(records) - 61)

            # 获取板块
            sectors = get_stock_sectors_from_map(code)
            sector_str = sectors[0] if sectors else '其他'

            results.append({
                'code': f"{prefix}.{code}",
                'code6d': code,
                'price': price,
                'limits': len(limits),
                'recent60': recent60,
                'near_high': True,
                'deviation': deviation,
                'sector': sector_str,
                'records': records,
                'limit_days': limits,
                'last_close': price,
            })

            processed += 1
            if processed % 500 == 0:
                print(f"  进度: 已扫描{processed}只, 筛选出{len(results)}只")

    print(f"  完成: 共扫描{processed}只, 强势新高股{len(results)}只")
    return results

# ===== 主流程 =====
def main():
    print("=" * 80)
    print(f"  龙头股挖掘 - {date.today().isoformat()} (价格8~25元, 60日新高, 涨停≥3次)")
    print("=" * 80)

    # 1) 扫描全A股
    strong_stocks = scan_all_stocks()

    if not strong_stocks:
        print("未找到符合条件的股票")
        return

    # 2) 获取市值
    codes_list = [s['code6d'] for s in strong_stocks]
    mv_map = get_market_cap_batch(codes_list)

    # 3) 过滤市值50~200亿
    filtered = []
    for s in strong_stocks:
        mv = mv_map.get(s['code6d'], 0)
        if mv < 50 or mv > 200:
            continue
        s['market_cap'] = mv
        filtered.append(s)

    print(f"市值过滤后: {len(filtered)}只 (50~200亿)")

    # 4) 按板块分组
    sector_stocks = defaultdict(list)
    for s in filtered:
        sector_stocks[s['sector']].append(s)

    # 5) 每个板块排序，找龙头
    print(f"\n{'='*80}")
    print(f"  创新高板块 & 龙头股")
    print(f"{'='*80}")

    sector_leaders = {}

    for sector, stocks in sorted(sector_stocks.items(), key=lambda x: len(x[1]), reverse=True):
        if len(stocks) < 2:  # 至少2只才算板块
            continue

        # 按涨停基因评分排序
        for s in stocks:
            recent60 = sum(1 for l in s['limit_days'] if l['index'] >= len(s['records']) - 61)
            s['score'] = len(s['limit_days']) * 3 + recent60 * 5

        stocks.sort(key=lambda x: x['score'], reverse=True)
        leaders = stocks[:3]

        sector_leaders[sector] = {
            'stock_count': len(stocks),
            'leaders': [{
                'code': l['code'],
                'price': l['price'],
                'total_limits': len(l['limit_days']),
                'recent60': sum(1 for ld in l['limit_days'] if ld['index'] >= len(l['records']) - 61),
                'market_cap': l.get('market_cap', 0),
                'score': l['score'],
                'records': l['records'],
                'limit_days': l['limit_days'],
            } for l in leaders]
        }

        print(f"\n【{sector}】{len(stocks)}只创新高")
        for i, l in enumerate(leaders, 1):
            recent60 = sum(1 for ld in l['limit_days'] if ld['index'] >= len(l['records']) - 61)
            print(f"  #{i} {l['code']} 涨停{len(l['limit_days'])}次(近60天{recent60}次) "
                  f"市值{l.get('market_cap',0):.0f}亿 评分{l['score']} 现价{l['price']:.2f}")

    # 6) 保存结果
    output = {}
    for sector, info in sector_leaders.items():
        output[sector] = {
            'stock_count': info['stock_count'],
            'leaders': [{
                'code': l['code'],
                'total_limits': l['total_limits'],
                'recent60': l['recent60'],
                'market_cap': l['market_cap'],
                'price': l['price'],
            } for l in info['leaders']]
        }

    out_path = os.path.join(OUTPUT_DIR, 'sector_leaders.json')
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"\n结果已保存: {out_path}")

    return sector_leaders

if __name__ == "__main__":
    sector_leaders = main()
    # 保存到全局变量供后续使用
    import builtins
    builtins._sector_leaders = sector_leaders
