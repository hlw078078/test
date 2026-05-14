# -*- coding: utf-8 -*-
"""
每日14:40选股分析 - 在现有自选股范围内评分，输出前6名操盘方案
"""
import os, sys, struct, json, urllib.request, urllib.parse, smtplib, subprocess
from datetime import datetime, date, timedelta
from email.mime.text import MIMEText
from trading_day import is_trading_day
if not is_trading_day():
    sys.exit(0)

# ----- 龙虎榜分析（akshare）-----
try:
    import akshare as ak
    _HAS_AKSHARE = True
except ImportError:
    _HAS_AKSHARE = False

from stock_config import TDX_PATH, SEND_KEY, DEEPSEEK_API_KEY

# ----- 个股基因成功率（回测数据）-----
# 策略：15天内有涨停 → 回调不破涨停日开盘价 → 波动率增大 → 次日涨停
# 格式: {code: {'win_rate': float, 'total_signals': int, 'avg_return': float}}
STOCK_GENE = {}
_gene_file = r'C:\Users\Administrator\backtest_by_stock.json'
if os.path.exists(_gene_file):
    try:
        for item in json.load(open(_gene_file, 'r', encoding='utf-8')):
            if len(item) >= 5:
                STOCK_GENE[item[0]] = {
                    'win_rate': item[3],
                    'total': item[1],
                    'success': item[2],
                    'avg_return': item[4],
                }
        print(f"  加载个股基因数据: {len(STOCK_GENE)}只股票")
    except:
        print("  个股基因数据加载失败")

# ----- 数据读取 -----
def read_day_file(filepath):
    records = []
    try:
        with open(filepath, 'rb') as f:
            while True:
                data = f.read(32)
                if len(data) < 32: break
                (dt, op, hi, lo, cl, amt, vol, _) = struct.unpack('iiiiifii', data)
                records.append({'date': str(dt), 'open': op/100, 'high': hi/100,
                                'low': lo/100, 'close': cl/100, 'volume': int(vol)})
    except:
        pass
    return records

def get_self_select_stocks():
    fpath = os.path.join(TDX_PATH, "T0002", "blocknew", "zxg.blk")
    codes = []
    with open(fpath, 'rb') as f:
        text = f.read().decode('gbk', errors='ignore')
    for line in text.splitlines():
        line = line.strip()
        if len(line) >= 7:
            market = line[0]
            code = line[1:7]
            prefix = 'sh' if market == '1' else ('sz' if market == '0' else 'bj')
            codes.append((f"{prefix}.{code}", prefix, code))
    return codes

# ----- 龙虎榜数据获取 -----
LONGHUBANG_CACHE = {}  # {code: {...}, ...}

# 知名游资营业部关键词
YOUZI_KEYWORDS = [
    '拉萨', '东方财富', '拉萨团结', '拉萨东环路',
    '国泰君安', '上海分公司', '杭州', '绍兴', '宁波',
    '华泰证券', '深圳益田', '深圳前海', '南京', '广州',
    '中信证券', '上海溧阳', '杭州延安', '北京呼家楼',
    '招商证券', '北京安外', '深圳蛇口',
    '中国银河', '北京阜成', '杭州凤起',
    '海通证券', '上海建国西', '杭州解放',
]
JIGOU_KEY = '机构专用'
BEIXIANG_KEYS = ['深股通专用', '沪股通专用']


def fetch_longhubang_data(lookback_days=5):
    """获取近N日龙虎榜数据，返回 {code: info_dict}"""
    if not _HAS_AKSHARE:
        print("  [龙虎榜] akshare未安装，跳过")
        return {}

    result = {}
    end_date = date.today()

    for i in range(lookback_days):
        d = end_date - timedelta(days=i)
        ds = d.strftime('%Y%m%d')
        try:
            df = ak.stock_lhb_detail_em(start_date=ds, end_date=ds)
            if df is None or len(df) == 0:
                continue
            for _, row in df.iterrows():
                code = str(row.get('代码', ''))
                if not code or len(code) != 6:
                    continue
                net_buy = row.get('龙虎榜净买额', 0) or 0
                buy_amt = row.get('龙虎榜买入额', 0) or 0
                sell_amt = row.get('龙虎榜卖出额', 0) or 0
                reason = row.get('上榜原因', '') or ''
                chg_pct = row.get('涨跌幅', 0) or 0
                turnover = row.get('换手率', 0) or 0
                d1_chg = row.get('上榜后1日', None)

                if code not in result:
                    result[code] = {
                        'code': code,
                        'name': str(row.get('名称', '') or ''),
                        'date': ds,
                        'net_buy': float(net_buy),
                        'buy_amt': float(buy_amt),
                        'sell_amt': float(sell_amt),
                        'reason': reason,
                        'chg_pct': float(chg_pct),
                        'turnover': float(turnover),
                        'd1_chg': float(d1_chg) if d1_chg else None,
                        'days_ago': i,
                    }
        except Exception:
            continue

    print(f"  [龙虎榜] 获取{len(result)}只股票数据（近{lookback_days}天）")
    return result


def get_seat_detail(code, target_date):
    """获取个股龙虎榜席位明细（买入+卖出两侧）"""
    seats = {'buy': [], 'sell': [], 'jigou_net': 0, 'youzi_net': 0, 'beixiang_net': 0}
    try:
        # 查询买入侧
        df_buy = ak.stock_lhb_stock_detail_em(symbol=code, date=target_date, flag="买入")
        if df_buy is not None and len(df_buy) > 0:
            for _, row in df_buy.iterrows():
                name = str(row.get('交易营业部名称', ''))
                amt = float(row.get('买入金额', 0) or 0)
                seat_type = 'other'
                if JIGOU_KEY in name:
                    seat_type = '机构'
                    seats['jigou_net'] += amt
                elif any(bk in name for bk in BEIXIANG_KEYS):
                    seat_type = '北向'
                    seats['beixiang_net'] += amt
                elif any(yz in name for yz in YOUZI_KEYWORDS):
                    seat_type = '游资'
                    seats['youzi_net'] += amt
                seats['buy'].append({'name': name, 'amt': amt, 'type': seat_type})

        # 查询卖出侧
        df_sell = ak.stock_lhb_stock_detail_em(symbol=code, date=target_date, flag="卖出")
        if df_sell is not None and len(df_sell) > 0:
            for _, row in df_sell.iterrows():
                name = str(row.get('交易营业部名称', ''))
                amt = float(row.get('卖出金额', 0) or 0)
                seat_type = 'other'
                if JIGOU_KEY in name:
                    seat_type = '机构'
                    seats['jigou_net'] -= amt
                elif any(bk in name for bk in BEIXIANG_KEYS):
                    seat_type = '北向'
                    seats['beixiang_net'] -= amt
                elif any(yz in name for yz in YOUZI_KEYWORDS):
                    seat_type = '游资'
                    seats['youzi_net'] -= amt
                seats['sell'].append({'name': name, 'amt': amt, 'type': seat_type})

        seats['buy'].sort(key=lambda x: x['amt'], reverse=True)
        seats['sell'].sort(key=lambda x: x['amt'], reverse=True)
        return seats
    except Exception:
        return None


def calc_longhubang_score(code_data, seats):
    """计算龙虎榜评分加成（0~20分）"""
    score = 0
    flags = []

    if not code_data:
        return 0, flags

    net_buy = code_data.get('net_buy', 0)

    if net_buy > 0:
        if net_buy > 100_000_000:
            score += 12
            flags.append('龙虎榜净买入>1亿')
        elif net_buy > 50_000_000:
            score += 10
            flags.append('龙虎榜净买入>5000万')
        elif net_buy > 10_000_000:
            score += 8
            flags.append('龙虎榜净买入>1000万')
        else:
            score += 5
            flags.append('龙虎榜净买入+')
    elif net_buy < -10_000_000:
        score -= 8
        flags.append('[危险]龙虎榜净卖出')

    if seats:
        if seats['jigou_net'] > 5_000_000:
            score += 6
            flags.append('机构席位买入')
        elif seats['jigou_net'] > 0:
            score += 3
            flags.append('机构席位小幅买入')

        if seats['beixiang_net'] > 5_000_000:
            score += 4
            flags.append('北向资金买入')

        if seats['youzi_net'] > 0:
            score += 2
            flags.append('游资参与')

        if seats['jigou_net'] < -10_000_000:
            score -= 6
            flags.append('[危险]机构席位卖出')

    return score, flags


# ----- 技术指标 -----
def ema(data, n):
    if len(data) < n: return None
    m = 2/(n+1)
    r = data[-n]
    for i in range(-n+1, 0): r = (data[i]-r)*m + r
    return r

def calc_rsi(prices, n=14):
    if len(prices) < n+1: return None
    g = l = 0
    for i in range(-n, 0):
        d = prices[i]-prices[i-1]
        if d > 0: g += d
        else: l -= d
    ag, al = g/n, l/n
    return 100 if al == 0 else 100 - 100/(1+ag/al)

# ----- 分析函数 -----
def analyze_stock(full_code, prefix, code, records):
    if len(records) < 60: return None

    cl = [r['close'] for r in records]
    hi = [r['high'] for r in records]
    lo = [r['low'] for r in records]
    vo = [r['volume'] for r in records]
    cp = code[:2]
    is_cyb = cp in ('30','68')

    last, prev = records[-1], records[-2]
    chg_pct = (last['close']-prev['close'])/prev['close']*100
    cur_vol = vo[-1]
    avg20_vol = sum(vo[-21:-1])/20
    vol_ratio = cur_vol/avg20_vol if avg20_vol > 0 else 1

    # 涨停记录
    limit_days = []
    for i in range(1, len(records)):
        pct = (records[i]['close']-records[i-1]['close'])/records[i-1]['close']*100
        if pct >= (18.5 if is_cyb else 9.3):
            limit_days.append(i)

    total_limit = len(limit_days)
    recent60 = sum(1 for i in limit_days if i >= len(records)-61)

    if total_limit < 2: return None

    # 涨停前成交量规律 (T-5 ~ T-1)
    vol_profile = []
    for offset in range(5,0,-1):
        vals = []
        for idx in limit_days:
            if idx < offset+20: continue
            dv = records[idx-offset]['volume']
            a20 = sum(r['volume'] for r in records[idx-offset-20:idx-offset])/20
            if a20 > 0: vals.append(dv/a20)
        vol_profile.append(sum(vals)/len(vals) if vals else 0)

    # 当前量价趋势 (T-5 ~ T-1)
    cur_profile = []
    for offset in range(5,0,-1):
        dv = vo[-offset]
        a20 = sum(vo[-offset-20:-offset])/20
        cur_profile.append(dv/a20 if a20 > 0 else 0)

    # 当前T-1 vs 历史T-1 匹配度
    t1_match = 0
    if vol_profile[4] > 0 and cur_profile[4] > 0:
        r2 = cur_profile[4]/vol_profile[4] if cur_profile[4] > vol_profile[4] else vol_profile[4]/cur_profile[4]
        t1_match = 10 if r2 < 1.2 else (5 if r2 < 1.5 else 0)

    # 均线
    ma5 = sum(cl[-5:])/5
    ma10 = sum(cl[-10:])/10
    ma20 = sum(cl[-20:])/20

    ma_score = 0
    if ma5 > ma10 > ma20 and cl[-1] > ma5: ma_score = 2
    elif ma5 > ma10: ma_score = 1

    dev_ma5 = (cl[-1]-ma5)/ma5*100
    rsi = calc_rsi(cl)

    # 涨停基因评分
    gene_score = min(10, recent60*3) + min(8, total_limit//3)

    # 量价评分
    vol_score = t1_match
    if vol_ratio > 1.2 and chg_pct > 0: vol_score += 5
    if vol_ratio > 1.5 and chg_pct > 2: vol_score += 3

    # 技术评分
    tech_score = 0
    if ma_score == 2: tech_score += 10
    elif ma_score == 1: tech_score += 5
    if -3 <= dev_ma5 <= 1: tech_score += 6
    if rsi and 35 <= rsi <= 65: tech_score += 5
    elif rsi and rsi > 75: tech_score -= 5

    # 今日表现评分
    day_score = 0
    if 0 < chg_pct <= 5: day_score += 8
    elif chg_pct > 7: day_score -= 5

    # 个股基因成功率（回测策略胜率）
    gene_data = STOCK_GENE.get(full_code, {})
    gene_win_rate = gene_data.get('win_rate', 0)
    gene_total = gene_data.get('total', 0)
    pattern_score = 0
    if gene_total >= 10:
        if gene_win_rate >= 50: pattern_score = 12
        elif gene_win_rate >= 40: pattern_score = 9
        elif gene_win_rate >= 30: pattern_score = 6
        elif gene_win_rate >= 20: pattern_score = 3
        elif gene_win_rate >= 10: pattern_score = 1

    total = gene_score + vol_score + tech_score + day_score + pattern_score

    return {
        'code': full_code, 'name': code, 'price': last['close'],
        'change': chg_pct, 'vol_ratio': vol_ratio,
        'total_limit': total_limit, 'recent60': recent60,
        'ma5': round(ma5,2), 'ma10': round(ma10,2), 'ma20': round(ma20,2),
        'ma_score': ma_score, 'rsi': round(rsi) if rsi else 0,
        'vol_profile': [round(v,2) for v in vol_profile],
        'cur_profile': [round(v,2) for v in cur_profile],
        't1_match': t1_match,
        'gene_score': gene_score, 'vol_score': vol_score,
        'tech_score': tech_score, 'day_score': day_score, 'pattern_score': pattern_score,
        'total_score': total,
        'limit_dates': [records[i]['date'] for i in limit_days[-3:]],
        'prev_close': prev['close'],
        'zt_price': round(prev['close']*1.1*100)/100,
        'dt_price': round(prev['close']*0.9*100)/100,
    }

# ----- 板块映射 -----
SECTOR_MAP = {
    '603220':'AI算力','600105':'AI算力','600522':'AI算力',
    '600487':'AI算力','600498':'AI算力','002463':'AI算力',
    '002460':'锂电','601208':'锂电','600152':'锂电',
    '300054':'锂电','002256':'锂电','603906':'锂电','002706':'锂电',
    '600769':'电力','600726':'电力','000767':'电力','000692':'电力',
    '600310':'电力','000037':'电力','000993':'电力',
    '000762':'有色','600259':'有色','002428':'有色','600961':'有色',
    '603177':'化工','002565':'化工','000822':'化工',
    '603353':'化工','600075':'化工','000731':'化工','000565':'化工',
    '000062':'半导体','600707':'半导体','600703':'半导体','603986':'半导体',
    '002025':'军工','002428':'军工',
    '603017':'工程机械','600815':'工程机械','001287':'工程机械',
}

MARKET_MAP = {'sh': '1', 'sz': '0', 'bj': '2'}

# ----- 股票代码白名单（仅A股正股，排除指数/基金/债）-----
def is_valid_a_share(prefix, code):
    if prefix == 'sh':
        return code[:3] in ('600','601','603','605','688','689')
    elif prefix == 'sz':
        return code[:3] in ('000','001','002','003','300','301')
    elif prefix == 'bj':
        return code[0] == '8' and code[1] not in ('8','9')
    return False

# ----- 市值获取（东方财富 API）-----
# (市值获取已合并到 fetch_market_cap_fast)

# ----- 热点板块获取（东方财富概念板块）-----
def fetch_hot_sectors():
    """获取今日涨幅靠前的概念板块（东方财富）"""
    try:
        list_url = "http://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=500&po=0&np=1&fs=m:90+t:3&fields=f12,f14"
        req = urllib.request.Request(list_url, headers={'User-Agent': 'Mozilla/5.0'})
        resp = urllib.request.urlopen(req, timeout=10)
        data = json.loads(resp.read().decode('utf-8'))
        all_sectors = data.get('data', {}).get('diff', [])
        bk_ids = [s['f12'] for s in all_sectors if s.get('f12')]

        chunks = [bk_ids[i:i+100] for i in range(0, len(bk_ids), 100)]
        sectors_with_chg = []
        for chunk in chunks:
            secids = ','.join([f"90.{bk}" for bk in chunk])
            qurl = f"http://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&fields=f3,f12,f14&secids={secids}"
            qreq = urllib.request.Request(qurl, headers={'User-Agent': 'Mozilla/5.0'})
            qresp = urllib.request.urlopen(qreq, timeout=10)
            qdata = json.loads(qresp.read().decode('utf-8'))
            for item in qdata.get('data', {}).get('diff', []):
                name = item.get('f14', '')
                chg = item.get('f3', 0)
                if name and chg is not None:
                    sectors_with_chg.append({'name': name, 'change': chg})

        sectors_with_chg.sort(key=lambda x: x['change'], reverse=True)
        print(f"  获取概念板块: {len(bk_ids)}个, 有数据{len(sectors_with_chg)}个")
        return sectors_with_chg[:20]
    except Exception as e:
        print(f"  获取热点板块失败: {e}")
    return []

HOT_THEME_KEYWORDS = {
    'AI算力': ['算力','AI','人工智能','通信','5G','光模块','数据中心','CPO','算网','ChatGPT','机器人','机器','芯片','半导体','大模型'],
    '锂电': ['锂','电池','新能源车','钠离子','固态电池','充电桩','储能','充电','特斯拉'],
    '电力': ['电力','电网','能源','光伏','风电','绿电','特高压','碳中和','核电'],
    '半导体': ['半导体','芯片','集成电路','光刻','封测','存储','算力芯片','碳化硅'],
    '有色': ['有色','稀土','黄金','锗','钨','钼','铜','铝','锂矿','小金属','贵金属'],
    '化工': ['化工','化学','化肥','农药','化纤','氟化工','磷化工'],
    '军工': ['军工','航天','航空','国防','卫星','船舶','大飞机','无人机'],
    '工程机械': ['机械','工程机械','基建','重工','装备','挖掘机','工程'],
}

def map_sector_to_theme(sector_name):
    for theme, keywords in HOT_THEME_KEYWORDS.items():
        for kw in keywords:
            if kw in sector_name:
                return theme
    return None

# ----- 全A股扫描 -----
def get_all_stock_codes():
    """列出所有通达信股票代码（不读文件，只列清单）"""
    base_dirs = [
        (os.path.join(TDX_PATH, "vipdoc", "sh", "lday"), "sh"),
        (os.path.join(TDX_PATH, "vipdoc", "sz", "lday"), "sz"),
        (os.path.join(TDX_PATH, "vipdoc", "bj", "lday"), "bj"),
    ]
    all_codes = []
    for lday_dir, prefix in base_dirs:
        if not os.path.exists(lday_dir):
            continue
        for fname in os.listdir(lday_dir):
            if not fname.endswith('.day'):
                continue
            code = fname.replace('.day', '').replace(prefix, '')
            if len(code) == 6 and code.isdigit() and is_valid_a_share(prefix, code):
                all_codes.append((f"{prefix}.{code}", prefix, code))
    print(f"  通达信股票代码: {len(all_codes)}只")
    return all_codes


def fetch_market_cap_fast(code_tuples):
    """
    用AKShare实时行情接口一次性获取全市场市值（不走分批量调）
    返回 {6位代码: 市值(亿)}
    """
    print(f"  获取全市场市值: 调用实时行情...")
    mv_map = {}
    try:
        spot = ak.stock_zh_a_spot_em()
        if spot is not None and len(spot) > 0:
            for _, row in spot.iterrows():
                code_6d = str(row.get('代码', ''))
                mv = float(row.get('流通市值', 0) or 0)
                if code_6d and len(code_6d) == 6 and mv > 0:
                    mv_map[code_6d] = mv / 1e8  # 元 → 亿
    except Exception as e:
        print(f"  AKShare实时行情失败，回退分批API: {e}")
        return _fetch_market_cap_fallback(code_tuples)

    print(f"  市值数据完成: {len(mv_map)}只 (单次接口)")
    return mv_map


def _fetch_market_cap_fallback(code_tuples):
    """回退方案：分批调东方财富API"""
    secid_map = {'sh': '1.', 'sz': '0.', 'bj': '2.'}
    url_template = "http://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&fields=f12,f20&secids={}"
    mv_map = {}
    batch = []
    for full_code, prefix, code6 in code_tuples:
        sid = secid_map.get(prefix, '')
        if sid:
            batch.append(f"{sid}{code6}")
    total = len(batch)
    offset = 0
    while offset < total:
        chunk = batch[offset:offset+100]
        try:
            req = urllib.request.Request(url_template.format(','.join(chunk)),
                                         headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                if data and 'data' in data and 'diff' in data['data']:
                    for item in data['data']['diff']:
                        code_6d = str(item.get('f12', ''))
                        total_mv = item.get('f20', 0)
                        if code_6d and total_mv and total_mv > 0:
                            mv_map[code_6d] = total_mv / 1e8
        except Exception as e:
            print(f"  API失败(第{offset//100+1}批): {e}")
        offset += 100
    print(f"  市值数据完成: {len(mv_map)}只 (分批回退)")
    return mv_map


def scan_filtered_stocks(code_tuples, spot_map=None):
    """扫描指定股票列表（已按市值过滤），用实时行情覆盖今日数据"""
    all_results = []
    total = len(code_tuples)
    last_report = 0
    today_str = date.today().strftime('%Y%m%d')
    realtime_hit = 0
    print(f"\n扫描分析: {total}只...")

    for i, (full_code, prefix, code) in enumerate(code_tuples, 1):
        if prefix == 'sh':
            fpath = os.path.join(TDX_PATH, "vipdoc", "sh", "lday", f"sh{code}.day")
        elif prefix == 'sz':
            fpath = os.path.join(TDX_PATH, "vipdoc", "sz", "lday", f"sz{code}.day")
        else:
            fpath = os.path.join(TDX_PATH, "vipdoc", "bj", "lday", f"bj{code}.day")

        records = read_day_file(fpath)

        # 用实时行情覆盖今日数据
        if spot_map and code in spot_map:
            si = spot_map[code]
            if si['price'] > 0:
                records.append({
                    'date': today_str,
                    'open': si['open'],
                    'high': si['high'],
                    'low': si['low'],
                    'close': si['price'],
                    'volume': int(si['volume']),
                })
                realtime_hit += 1

        r = analyze_stock(full_code, prefix, code, records)
        if r:
            all_results.append(r)

        if i - last_report >= 200:
            print(f"  进度: {i}/{total}  已筛选{len(all_results)}只")
            last_report = i

    print(f"  分析完成: 共{total}只, 含实时行情{realtime_hit}只, 符合条件{len(all_results)}只")
    return all_results


# ----- 池子脚本兼容接口 -----
def scan_all_a_shares():
    """兼容接口：全A股扫描（按原pool脚本的预期返回）"""
    all_codes = get_all_stock_codes()
    mv_map = fetch_market_cap_fast(all_codes)
    filtered = [(fc, p, c) for fc, p, c in all_codes if 50 <= mv_map.get(c, 0) <= 200]
    if not filtered:
        print("  市值过滤后无候选股")
        return []
    return scan_filtered_stocks(filtered)


def fetch_market_cap(stock_dicts, max_candidates=100):
    """兼容接口：从扫描结果dict列表提取市值"""
    code_tuples = []
    for s in stock_dicts[:max_candidates]:
        full_code = s['name']
        parts = full_code.split('.')
        if len(parts) == 2:
            code_tuples.append((full_code, parts[0], parts[1]))
    if not code_tuples:
        return {}
    return fetch_market_cap_fast(code_tuples)


# ----- 微信推送（Server酱）-----
def send_wechat(top_stocks, today_str, ai_analysis=None):
    if not SEND_KEY:
        return
    lines = [f"===== {today_str} 明日关注 TOP2 ====="]
    for i, r in enumerate(top_stocks[:2], 1):
        tag = f"[{r['sector']}]" if r.get('sector') else ""
        profit = (r['zt_price']/r['price']-1)*100
        gene_data = STOCK_GENE.get(r['code'], {})
        wr = gene_data.get('win_rate', 0)
        gt = gene_data.get('total', 0)
        gene_str = f" 基因{wr:.0f}%" if gt >= 10 else ""
        lhb_str = ""
        lhb_flags = r.get('lhb_flags', [])
        if lhb_flags:
            lhb_str = " | " + ' '.join(lhb_flags)
        lines.append(f"── {i}. {r['code']} {tag} ──")
        lines.append(f"  评分{r['total_score']}{gene_str}{lhb_str} | 现价{r['price']:.2f} | 涨幅{r['change']:+.1f}%")
        lines.append(f"  目标{r['zt_price']:.2f}(+{profit:.1f}%) | 止损{r['ma20']-0.2:.2f}")
    if ai_analysis:
        lines.append("")
        lines.append(ai_analysis)
    lines.append("不构成投资建议 股市有风险")
    msg = "\n".join(lines)
    try:
        url = f"https://sctapi.ftqq.com/{SEND_KEY}.send"
        data = urllib.parse.urlencode({'title': f'{today_str} 明日关注 TOP2', 'desp': msg}).encode()
        req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/x-www-form-urlencoded'})
        urllib.request.urlopen(req, timeout=10)
        print(f"  微信推送: 已发送到手机")
    except Exception as e:
        print(f"  微信推送失败: {e}")


def get_ai_analysis(top_stocks, hot_sectors, today_str):
    """调用 DeepSeek API 对今日选股结果做 AI 分析"""
    if not DEEPSEEK_API_KEY:
        print("  [AI分析] 未配置API Key，跳过")
        return None

    prompt = f"今天是{today_str}，以下是今日选股结果：\n\n"
    if hot_sectors:
        prompt += "【热门板块 TOP8】\n"
        for s in hot_sectors[:8]:
            prompt += f"  {s['name']} ({s['change']:+.1f}%)\n"
        prompt += "\n"

    prompt += "【推荐股票 TOP6】\n"
    for i, r in enumerate(top_stocks[:6], 1):
        tag = f"[{r['sector']}]" if r.get('sector') else ""
        lhb = ' '.join(r.get('lhb_flags', []))
        lhb_str = f" 龙虎榜:{lhb}" if lhb else ""
        prompt += f"{i}. {r['code']} {tag} 评分{r['total_score']} 现价{r['price']:.2f} 涨幅{r['change']:+.1f}%{lhb_str}\n"

    prompt += ("\n请用中文给出简短分析（120字以内）："
               "1. 今日板块热点判断 2. 哪只最值得盯？为什么 3. 有什么风险需要注意")

    try:
        data = json.dumps({
            "model": "deepseek-chat",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 300,
            "temperature": 0.7,
        }).encode('utf-8')
        req = urllib.request.Request(
            "https://api.deepseek.com/v1/chat/completions",
            data=data,
            headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {DEEPSEEK_API_KEY}',
            }
        )
        resp = json.loads(urllib.request.urlopen(req, timeout=30).read().decode('utf-8'))
        content = resp['choices'][0]['message']['content'].strip()
        print(f"  [AI分析] 完成")
        return content
    except Exception as e:
        print(f"  [AI分析] 调用失败: {e}")
        return None

# ----- 主程序 -----
def main():
    print("=" * 80)
    print(f"  每日选股分析 - {date.today().isoformat()} 14:40")
    print("=" * 80)

    # 1) 列出所有股票代码（不读数据）
    all_codes = get_all_stock_codes()

    # 2) 获取实时行情（含价格、市值），用于过滤和今日数据覆盖
    print("\n--- 获取实时行情 ---")
    _USE_SINA = False
    spot_map = {}
    try:
        spot = ak.stock_zh_a_spot_em()
        if spot is not None and len(spot) > 0:
            for _, row in spot.iterrows():
                code = str(row.get('代码', ''))
                if len(code) != 6:
                    continue
                nm = str(row.get('名称', ''))
                if 'ST' in nm or '*ST' in nm:
                    continue
                spot_map[code] = {
                    'price': float(row.get('最新价', 0) or 0),
                    'change': float(row.get('涨跌幅', 0) or 0),
                    'volume': float(row.get('成交量', 0) or 0),
                    'open': float(row.get('开盘', 0) or 0),
                    'high': float(row.get('最高', 0) or 0),
                    'low': float(row.get('最低', 0) or 0),
                    'mv': float(row.get('流通市值', 0) or 0) / 1e8,
                    'name': nm,
                }
        print(f"  实时行情(EM): {len(spot_map)}只")
    except Exception as e:
        print(f"  东方EM接口失败: {e}，尝试新浪接口...")
        try:
            spot = ak.stock_zh_a_spot()
            _USE_SINA = True
            for _, row in spot.iterrows():
                raw_code = str(row.get('代码', ''))
                if not raw_code:
                    continue
                if raw_code.startswith('bj'):
                    continue
                if len(raw_code) >= 6:
                    code_6d = raw_code[-6:]
                else:
                    continue
                nm = str(row.get('名称', ''))
                if 'ST' in nm or '*ST' in nm:
                    continue
                price = float(row.get('最新价', 0) or 0)
                if price < 5:
                    continue
                spot_map[code_6d] = {
                    'price': price,
                    'change': float(row.get('涨跌幅', 0) or 0),
                    'volume': float(row.get('成交量', 0) or 0),
                    'open': float(row.get('今开', 0) or 0),
                    'high': float(row.get('最高', 0) or 0),
                    'low': float(row.get('最低', 0) or 0),
                    'mv': 0,
                    'name': nm,
                }
            print(f"  实时行情(新浪): {len(spot_map)}只 (无市值数据，跳过市值过滤)")
        except Exception as e2:
            print(f"  新浪接口也失败: {e2}")

    # 3) 按市值过滤出 50~200亿（新浪源无市值字段，跳过过滤）
    mv_map = {}
    filtered_codes = []
    if _USE_SINA:
        # 新浪源：无流通市值字段，跳过市值过滤，全量扫描
        filtered_codes = all_codes[:]
        print(f"  新浪源模式: 跳过市值过滤，全量分析{len(filtered_codes)}只")
    elif spot_map:
        for full_code, prefix, code6 in all_codes:
            si = spot_map.get(code6)
            if si and 50 <= si['mv'] <= 200:
                filtered_codes.append((full_code, prefix, code6))
                mv_map[code6] = si['mv']
        if filtered_codes:
            print(f"  市值过滤: 50~200亿范围保留{len(filtered_codes)}只 (淘汰{len(all_codes)-len(filtered_codes)}只)")
        else:
            print("市值过滤后无候选股！")
            return
    else:
        # 无实时行情时的回退：使用单独市值接口
        mv_map_fallback = fetch_market_cap_fast(all_codes)
        for fc2, p2, c2 in all_codes:
            mv = mv_map_fallback.get(c2, 0)
            if 50 <= mv <= 200:
                filtered_codes.append((fc2, p2, c2))
                mv_map[c2] = mv
        if filtered_codes:
            print(f"  市值过滤(分批API): 50~200亿范围保留{len(filtered_codes)}只")
        else:
            print("市值过滤后无候选股！")
            return

    # 4) 只扫描过滤后的股票（用实时行情覆盖今日数据）
    all_stocks = scan_filtered_stocks(filtered_codes, spot_map if spot_map else None)

    if not all_stocks:
        print("没有找到符合条件的股票！")
        return

    # 4) 获取今日热点板块
    print(f"\n  --- 今日热点板块 ---")
    hot_sectors_data = fetch_hot_sectors()
    hot_themes = {}
    if hot_sectors_data:
        for s in hot_sectors_data:
            theme = map_sector_to_theme(s['name'])
            if theme:
                hot_themes[theme] = hot_themes.get(theme, 0) + 1
                print(f"    {s['name']} ({s['change']:+.1f}%) -> {theme}")
        if not hot_themes:
            print("    (无匹配主题)")
    else:
        print("    (获取失败，使用静态板块映射)")

    # 5) 板块加分 + 热点加权
    for r in all_stocks:
        raw = r['name'][:6]
        if raw in SECTOR_MAP:
            r['sector'] = SECTOR_MAP[raw]
            r['total_score'] += 5
        else:
            r['sector'] = ''
        if r['sector'] in hot_themes:
            r['total_score'] += 4
            r['sector'] = f"[热]{r['sector']}"
    all_stocks.sort(key=lambda x: x['total_score'], reverse=True)

    # 低价排除
    filtered = [r for r in all_stocks if r['price'] >= 5]
    for r in filtered:
        code_6d = r['name']
        r['market_cap'] = round(mv_map.get(code_6d, 0), 1)
    print(f"  低价排除后: {len(filtered)}只 (价格<5元淘汰{len(all_stocks)-len(filtered)}只)")

    if not filtered:
        print("市值过滤后无候选股，放宽限制！")
        for r in all_stocks[:100]:
            code_6d = r['name']
            mv = mv_map.get(code_6d, 0)
            if mv >= 20 and mv <= 500 and r['price'] >= 3:
                r['market_cap'] = round(mv, 1)
                filtered.append(r)
        print(f"  放宽后: {len(filtered)}只")

    # 3.5) 龙虎榜评分加成
    print(f"\n  --- 龙虎榜分析 ---")
    lhb_data = fetch_longhubang_data(lookback_days=5)
    if lhb_data:
        lhb_hit = 0
        for r in filtered:
            code_6d = r['name']
            if code_6d in lhb_data:
                code_info = lhb_data[code_6d]
                seats = None
                if code_info['days_ago'] <= 1:
                    try:
                        seats = get_seat_detail(code_6d, code_info['date'])
                    except:
                        pass
                lhb_score, lhb_flags = calc_longhubang_score(code_info, seats)
                r['total_score'] += lhb_score
                r['lhb_score'] = lhb_score
                r['lhb_flags'] = lhb_flags
                r['lhb_net'] = code_info['net_buy']
                r['lhb_date'] = code_info['date']
                lhb_hit += 1
                flag_str = ' '.join(lhb_flags)
                print(f"    {r['code']}: +{lhb_score}分 ({flag_str})")
        print(f"  龙虎榜命中: {lhb_hit}/{len(filtered)}只")
    else:
        print(f"  (龙虎榜数据未获取到，跳过)")

    filtered.sort(key=lambda x: x['total_score'], reverse=True)

    # 4) 检查603177是否在50名内
    has_603177 = any(s['name'] == '603177' for s in filtered[:50])

    # 6) 输出前6名
    top = filtered[:6]
    html_items = []

    print(f"\n{'='*80}")
    print(f"  精选 TOP 6  (全A股评分排名)")
    print(f"{'='*80}")

    for i, r in enumerate(top, 1):
        sector_tag = f"[{r['sector']}]" if r['sector'] else ""
        ma_tag = "多头" if r['ma_score']==2 else ("偏多" if r['ma_score']==1 else "整理")
        vol_tag = "高度吻合!" if r['t1_match']==10 else ("接近" if r['t1_match']==5 else "偏差")
        hist_v = f"{r['vol_profile'][0]}->{r['vol_profile'][1]}->{r['vol_profile'][2]}->{r['vol_profile'][3]}->{r['vol_profile'][4]}"
        cur_v = f"{r['cur_profile'][0]}->{r['cur_profile'][1]}->{r['cur_profile'][2]}->{r['cur_profile'][3]}->{r['cur_profile'][4]}"

        print(f"\n  #{i} {r['code']} {sector_tag}  评分:{r['total_score']} (基因+{r.get('pattern_score',0)})  市值:{r.get('market_cap','?')}亿")
        print(f"    现价:{r['price']:.2f}  涨幅:{r['change']:+.1f}%  量比:{r['vol_ratio']:.1f}x")
        print(f"    均线:MA5/{r['ma5']} MA10/{r['ma10']} MA20/{r['ma20']} [{ma_tag}]")
        print(f"    涨停:{r['total_limit']}次 | 近60天:{r['recent60']}次 | RSI:{r['rsi']}")
        print(f"    量价: 历史T-5->T-1 {hist_v}")
        print(f"          当前T-5->T-1 {cur_v}")
        print(f"          匹配度: {vol_tag}")
        print(f"    关键: 涨停{r['zt_price']:.2f} | 支撑{r['ma20']:.2f} | 止损{r['ma20']-0.2:.2f}")
        print(f"    盈利: 目标1({r['zt_price']:.2f}) +{(r['zt_price']/r['price']-1)*100:.1f}%")

        # 个人基因成功率
        gene_data = STOCK_GENE.get(r['code'], {})
        wr = gene_data.get('win_rate', 0)
        gt = gene_data.get('total', 0)
        if gt >= 10 and wr >= 40:
            pattern_tag = f"基因{wr:.0f}% ({gt}次) ✅"
        elif gt >= 10 and wr >= 20:
            pattern_tag = f"基因{wr:.0f}% ({gt}次)"
        elif gt >= 5:
            pattern_tag = f"基因{wr:.0f}% ({gt}次)"
        else:
            pattern_tag = "基因数据不足"
        print(f"    个人模式: {pattern_tag}")

        # 龙虎榜信息
        lhb_flags = r.get('lhb_flags', [])
        if lhb_flags:
            lhb_net_yi = r.get('lhb_net', 0) / 1e8
            flag_str = ' '.join(lhb_flags)
            print(f"    龙虎榜: {flag_str} (净额{lhb_net_yi:+.2f}亿)")

        # 构建龙虎榜HTML横幅
        lhb_html = ""
        if lhb_flags:
            lhb_html = "<div class='lhb-banner'>" + ' '.join(lhb_flags) + "</div>"

        html_items.append(f"""
    <div class="card">
      <div class="card-title" style="color:#ff6b6b;border-color:#ff6b6b;">
        #{i} {r['code']} {sector_tag} 评分{r['total_score']}
      </div>
      <div class="grid-3">
        <div class="item"><div class="label">现价</div><div class="value" style="color:#fff;">{r['price']:.2f}</div></div>
        <div class="item"><div class="label">涨幅</div><div class="value {'up' if r['change']>0 else 'down'}">{r['change']:+.1f}%</div></div>
        <div class="item"><div class="label">量比</div><div class="value" style="color:#fff;">{r['vol_ratio']:.1f}x</div></div>
      </div>
      <div class="price-line"><span class="l">涨停目标</span><span class="r up">{r['zt_price']:.2f} (+{(r['zt_price']/r['price']-1)*100:.1f}%)</span></div>
      <div class="price-line"><span class="l">MA5/MA10/MA20</span><span class="r">{r['ma5']}/{r['ma10']}/{r['ma20']} [{ma_tag}]</span></div>
      <div class="price-line"><span class="l">量价匹配</span><span class="r">{vol_tag} (T-1: cur={r['cur_profile'][4]}x / hist={r['vol_profile'][4]}x)</span></div>
      <div class="price-line highlight"><span class="l">止损位</span><span class="r down">{r['ma20']-0.2:.2f} (破MA20走人)</span></div>
      <div class="price-line"><span class="l">涨停基因</span><span class="r">共{r['total_limit']}次涨停 | 近60天{r['recent60']}次</span></div>
      <div class="price-line"><span class="l">个人成功率</span><span class="r">{pattern_tag}</span></div>
      {lhb_html}
    </div>""")

    # 如果603177不在前6但仍在榜内，补充提示
    if not has_603177:
        for r in filtered[6:]:
            if r['name'] == '603177':
                print(f"\n  [持仓] 603177 德创环保 排名#{filtered.index(r)+1}, 评分{r['total_score']}, 市值{r.get('market_cap','?')}亿")
                print(f"         现价{r['price']:.2f}, 成本11.82, 浮盈{(r['price']/11.82-1)*100:+.1f}%")
                break

    # 6) 生成HTML文件
    today_str = date.today().strftime('%m%d')

    hot_part = ""
    if hot_sectors_data:
        items = []
        for s in hot_sectors_data[:8]:
            c = "up" if s['change'] > 0 else "down"
            items.append(f"{s['name']} <span class=\"{c}\">{s['change']:+.1f}%</span>")
        hot_part = '<div class="hot-bar">' + " | ".join(items) + '</div>'

    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>{today_str} 选股方案</title>
<style>
body{{font-family:"Microsoft YaHei",sans-serif;background:#1a1a2e;color:#fff;padding:15px;}}
h1{{text-align:center;color:#ff6b6b;font-size:18px;margin-bottom:4px;}}
.sub{{text-align:center;color:#aaa;font-size:12px;margin-bottom:12px;}}
.hot-bar{{background:#0f3460;border-radius:6px;padding:8px 12px;margin-bottom:12px;font-size:12px;text-align:center;line-height:1.8;}}
.card{{background:#16213e;border-radius:10px;padding:14px;margin-bottom:10px;}}
.card-title{{font-size:15px;font-weight:bold;margin-bottom:8px;padding-bottom:6px;border-bottom:2px solid;}}
.grid-3{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;}}
.item{{background:#0f3460;padding:8px;border-radius:6px;text-align:center;}}
.item .label{{font-size:10px;color:#aaa;}}
.item .value{{font-size:15px;font-weight:bold;margin-top:2px;}}
.price-line{{display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid #0f3460;font-size:13px;}}
.price-line:last-child{{border-bottom:none;}}
.price-line .l{{color:#aaa;}}
.price-line .r{{font-weight:bold;}}
.price-line.highlight{{background:#0f3460;padding:5px 8px;border-radius:4px;margin:3px 0;}}
.up{{color:#ff6b6b;}} .down{{color:#6ab04c;}} .neutral{{color:#f9ca24;}}
.footer{{text-align:center;color:#555;font-size:11px;margin-top:15px;}}
.lhb-banner{{background:#e74c3c;color:#fff;padding:4px 8px;border-radius:4px;margin-top:6px;font-size:11px;font-weight:bold;text-align:center;letter-spacing:1px;}}
</style></head><body>
<h1>{today_str} 选股方案</h1>
<p class="sub">每日14:40更新 | 全A股 TOP50 (50~200亿市值) | 结合当日热点</p>
{hot_part}
{''.join(html_items)}
<div class="footer">不构成投资建议 | 股市有风险 投资需谨慎</div>
</body></html>"""

    desktop = r"C:\Users\Administrator\Desktop"
    filename = f"选股方案_{today_str}.html"
    filepath = os.path.join(desktop, filename)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"\n{'='*80}")
    print(f"  方案已生成: 桌面\\{filename}")
    print(f"{'='*80}")

    # 6.5) 写入信号档案（用于策略回顾分析）
    from signal_archive import save_signals
    sig_list = [{
        'code': r['code'],
        'price': f"{r['price']:.2f}",
        'sector': r.get('sector', ''),
        'score': str(r['total_score']),
        'lhb_flags': ' '.join(r.get('lhb_flags', [])),
    } for r in top]
    save_signals("每日选股", sig_list)

    # 7) AI分析 + 微信推送（Server酱）
    ai_text = get_ai_analysis(top, hot_sectors_data, today_str)
    send_wechat(top, today_str, ai_analysis=ai_text)

    # 8) 写入通达信板块（每日精选）
    try:
        codes = [r['code'] for r in top[:6]]
        subprocess.run(
            [sys.executable, os.path.join(os.path.dirname(__file__), 'write_tdx_block.py'),
             '每日精选'] + codes,
            timeout=10, capture_output=True)
    except Exception as e:
        print(f"  [TDX] 写入板块失败: {e}")

    # 9) 写入 Obsidian
    from obsidian_logger import write_obsidian
    obs_headers = ["代码", "价格", "涨幅", "评分", "板块", "市值(亿)", "量比", "涨停目标", "止损"]
    obs_rows = []
    for r in top:
        ma_tag = "多头" if r['ma_score'] == 2 else ("偏多" if r['ma_score'] == 1 else "整理")
        lhb_flags = r.get('lhb_flags', [])
        lhb_str = ' '.join(lhb_flags) if lhb_flags else ''
        mv = r.get('market_cap', '')
        if isinstance(mv, (int, float)):
            mv_str = f"{mv:.1f}"
        else:
            mv_str = str(mv) if mv else ''
        obs_rows.append([
            r['code'], f"{r['price']:.2f}",
            f"{r['change']:+.1f}%", str(r['total_score']),
            r.get('sector', ''), mv_str,
            f"{r['vol_ratio']:.1f}x",
            f"{r['zt_price']:.2f}", f"{r['ma20']-0.2:.2f}",
        ])
    conds = "全A股扫描, 市值50~200亿, TDX历史评分(涨停基因+量价+技术+当日表现+个人基因成功率), 板块加权, 龙虎榜评分加成"
    write_obsidian("每日选股", conds, obs_headers, obs_rows)

if __name__ == "__main__":
    main()
