# -*- coding: utf-8 -*-
"""
自定义板块分析 - 对zxg.blk及所有自定义板块逐个评分，多源实时行情
"""
import os, struct, json, sys, urllib.request
from datetime import datetime, date, timedelta

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

TDX_PATH = r"C:\new_tdx"
ZXG_FILE = os.path.join(TDX_PATH, r"T0002\blocknew\zxg.blk")

try:
    import akshare as ak
    _AK = True
except ImportError:
    _AK = False

# ----- 加载个股基因成功率 -----
STOCK_GENE = {}
_gene_file = r'C:\Users\Administrator\backtest_by_stock.json'
if os.path.exists(_gene_file):
    try:
        for item in json.load(open(_gene_file, 'r', encoding='utf-8')):
            if len(item) >= 5:
                STOCK_GENE[item[0]] = {
                    'win_rate': item[3], 'total': item[1],
                    'success': item[2], 'avg_return': item[4],
                }
        print(f"  加载个股基因数据: {len(STOCK_GENE)}只")
    except Exception as e:
        print(f"  个股基因加载失败: {e}")

# ----- 加载个股特性档案 -----
STOCK_PROFILES_FILE = r'C:\Users\Administrator\stock_profiles.json'
STOCK_PROFILES = {}
if os.path.exists(STOCK_PROFILES_FILE):
    try:
        STOCK_PROFILES = json.load(open(STOCK_PROFILES_FILE, 'r', encoding='utf-8'))
        print(f"  加载个股特性档案: {len(STOCK_PROFILES)}只")
    except:
        pass

# ----- 读取日线 -----
def read_day(fpath):
    r = []
    try:
        with open(fpath, 'rb') as f:
            while True:
                d = f.read(32)
                if len(d) < 32: break
                (dt, op, hi, lo, cl, amt, vol, _) = struct.unpack('iiiiifii', d)
                r.append({'close': cl/100, 'open': op/100, 'high': hi/100,
                          'low': lo/100, 'volume': int(vol), 'date': str(dt)})
    except:
        pass
    return r

# ----- 读自选股 -----
def read_zxg():
    codes = []
    with open(ZXG_FILE, 'rb') as f:
        text = f.read().decode('gbk', errors='ignore')
    for line in text.splitlines():
        line = line.strip()
        if len(line) >= 7:
            mkt = line[0]
            code = line[1:7]
            if mkt == '1': prefix = 'sh'
            elif mkt == '0': prefix = 'sz'
            else: continue
            codes.append({'code': code, 'prefix': prefix})
    return codes

# ----- 读自定义板块 -----
def read_custom_blocks():
    blk_dir = os.path.join(TDX_PATH, "T0002", "blocknew")
    stocks = []
    for fname in sorted(os.listdir(blk_dir)):
        if not fname.endswith('.blk') or fname in ('zxg.blk',):
            continue
        fpath = os.path.join(blk_dir, fname)
        with open(fpath, 'rb') as f:
            text = f.read().decode('gbk', errors='ignore')
        bname = fname.replace('.blk', '')
        for line in text.splitlines():
            line = line.strip()
            if len(line) >= 7:
                mkt = line[0]
                code = line[1:7]
                if mkt == '1': prefix = 'sh'
                elif mkt == '0': prefix = 'sz'
                else: continue
                stocks.append({'code': code, 'prefix': prefix, 'block': bname})
    return stocks

# ----- 多源实时行情 -----
def spot_from_tencent(code_prefix_list):
    """腾讯证券实时行情API（最稳定）"""
    if not code_prefix_list:
        return {}
    ids = ','.join(f"{pfx}{c}" for c, pfx in code_prefix_list)
    url = f"http://qt.gtimg.cn/q={ids}"
    result = {}
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode('gbk')
        for line in raw.split(';'):
            if '="' not in line:
                continue
            fields = line.split('=')[1].strip('"').split('~')
            if len(fields) < 46:
                continue
            code = fields[2]
            price = float(fields[3]) if fields[3] else 0
            prev = float(fields[4]) if fields[4] else 0
            change = (price - prev) / prev * 100 if prev > 0 else 0
            result[code] = {
                'name': fields[1],
                'price': round(price, 2),
                'change': round(change, 2),
                'volume': float(fields[6]) if fields[6] else 0,
                'turnover': float(fields[38]) if len(fields) > 38 and fields[38] else 0,
                'mv': float(fields[45]) / 1e4 if len(fields) > 45 and fields[45] else 0,
            }
    except Exception as e:
        sys.stderr.write(f"  [WARN] 腾讯行情: {e}\n")
    return result


def get_spot_map(stocks):
    """多源获取实时行情：东方财富 -> 腾讯证券 -> 新浪"""
    code_list = [(s['code'], s['prefix']) for s in stocks]

    # 源1: akshare(东方财富)
    if _AK:
        try:
            df = ak.stock_zh_a_spot_em()
            if df is not None and len(df) > 0:
                m = {}
                for _, row in df.iterrows():
                    c = str(row.get('代码', ''))
                    if len(c) != 6: continue
                    m[c] = {
                        'name': str(row.get('名称', '')),
                        'price': float(row.get('最新价', 0) or 0),
                        'change': float(row.get('涨跌幅', 0) or 0),
                        'volume': float(row.get('成交量', 0) or 0),
                        'turnover': float(row.get('换手率', 0) or 0),
                        'amount': float(row.get('成交额', 0) or 0),
                        'mv': float(row.get('总市值', 0) or 0) / 1e8,
                    }
                if m:
                    print(f"  数据源: 东方财富")
                    return m
        except:
            pass

    # 源2: 腾讯证券
    print(f"  数据源: 腾讯证券...")
    m = spot_from_tencent(code_list)
    if len(m) > 0:
        return m

    print(f"  [WARN] 所有行情源均失败")
    return {}

# ----- 涨停判断 -----
def is_limit_up(close, prev_close, code_prefix):
    if close <= 0 or prev_close <= 0: return False
    pct = (close - prev_close) / prev_close * 100
    return pct >= (18.5 if code_prefix in ('30','68') else 9.3)

# ----- 涨停回调模式检测 -----
def detect_pullback(records, code_prefix, lookback=15):
    start = max(1, len(records) - 90)
    last_idx = None
    for i in range(start, len(records)):
        if is_limit_up(records[i]['close'], records[i-1]['close'], code_prefix):
            last_idx = i
    if last_idx is None:
        return False, {}
    days_since = len(records) - 1 - last_idx
    if days_since > lookback:
        return False, {}
    limit_open = records[last_idx]['open']
    closes_since = [r['close'] for r in records[last_idx:]]
    pullback_low = min(closes_since)
    held = pullback_low > limit_open * 0.995
    rising = False
    if len(closes_since) >= 4:
        rising = all(closes_since[-i] > closes_since[-i-1] for i in range(1, 4))
    elif len(closes_since) >= 2:
        rising = closes_since[-1] > closes_since[-2]
    return True, {'days_since': days_since, 'limit_open': round(limit_open,2),
                  'pullback_low': round(pullback_low,2), 'held': held, 'rising': rising}

# ----- 评分维度 -----
def calc_limit_up_score(records, code_prefix):
    total = 0; recent60 = 0
    for i in range(1, len(records)):
        if is_limit_up(records[i]['close'], records[i-1]['close'], code_prefix):
            total += 1
            if i >= len(records) - 61: recent60 += 1
    return min(18, recent60 * 3 + total // 3), total, recent60

def calc_volume_match(records, code_prefix, vol_ratio):
    volumes = [r['volume'] for r in records]
    limit_indices = [i for i in range(1, len(records))
                     if is_limit_up(records[i]['close'], records[i-1]['close'], code_prefix)]
    if len(limit_indices) < 2:
        return 0, ""
    hist_ratios = []
    for idx in limit_indices:
        if idx >= 21:
            avg20 = sum(r['volume'] for r in records[idx-21:idx-1]) / 20
            pre_v = records[idx-1]['volume']
            if avg20 > 0: hist_ratios.append(pre_v / avg20)
    if not hist_ratios: return 0, ""
    avg_hist = sum(hist_ratios) / len(hist_ratios)
    cur_t1 = volumes[-2] / (sum(volumes[-22:-2]) / 20) if len(volumes) > 22 else 1.0
    score = 0; tags = []
    if avg_hist > 0:
        r = cur_t1 / avg_hist if cur_t1 > avg_hist else avg_hist / cur_t1
        if r < 1.2: score += 10; tags.append(f"T-1量~历史({avg_hist:.1f}x)")
        elif r < 1.5: score += 5; tags.append("T-1量接近历史")
    if vol_ratio > 1.2: score += 4
    if vol_ratio > 1.5: score += 3
    return min(18, score), ';'.join(tags[:2])

def calc_day_score(chg):
    if 0 < chg <= 5: return 8
    elif chg > 7: return -3
    return 4

def calc_tech_score(records, price, ma5, ma20, ma60):
    closes = [r['close'] for r in records]
    score = 0
    if (price - ma20) / ma20 * 100 < 3: score += 3
    if price > ma60: score += 3
    rsi_vals = closes[-15:]
    if len(rsi_vals) >= 14:
        gains = sum(max(0, rsi_vals[i]-rsi_vals[i-1]) for i in range(1, len(rsi_vals)))
        losses = sum(max(0, rsi_vals[i-1]-rsi_vals[i]) for i in range(1, len(rsi_vals)))
        if losses == 0: score += 4
        else:
            rs = gains / losses
            rsi = 100 - 100 / (1 + rs)
            if 35 <= rsi <= 65: score += 4
    return min(10, score)

def calc_turnover_score(tp, cur_tr):
    if not tp or tp['avg'] <= 0: return 0, ""
    score = 0; tags = []
    if cur_tr < tp['danger_th']:
        score += 4; tags.append(f"换手{cur_tr:.1f}%<危险{tp['danger_th']:.1f}%")
    else:
        score -= 4; tags.append(f"[WARN]换手{cur_tr:.1f}%>危险{tp['danger_th']:.1f}%")
    if tp['up_avg'] > 0:
        dev = abs(cur_tr - tp['up_avg']) / tp['up_avg']
        if dev < 0.3: score += 4; tags.append(f"近涨换手{tp['up_avg']:.1f}%")
        elif dev < 0.6: score += 2
    if tp['down_avg'] > 0 and cur_tr < tp['down_avg']: score += 2
    if tp['limit_avg'] and abs(cur_tr - tp['limit_avg']) / tp['limit_avg'] < 0.4:
        score += 2; tags.append(f"近涨停换手{tp['limit_avg']:.1f}%")
    return min(12, max(-6, score)), '; '.join(tags[:2])

def get_stock_profile(code):
    today_str = date.today().isoformat()
    cached = STOCK_PROFILES.get(code, {})
    if cached.get('updated') == today_str:
        return cached
    return None

# ----- 龙虎榜 -----
def fetch_longhubang(codes, lookback_days=5):
    if not _AK: return {}
    result = {}
    end_date = date.today()
    for i in range(lookback_days):
        d = end_date - timedelta(days=i)
        ds = d.strftime('%Y%m%d')
        try:
            df = ak.stock_lhb_detail_em(start_date=ds, end_date=ds)
            if df is None or len(df) == 0: continue
            for _, row in df.iterrows():
                code = str(row.get('代码', ''))
                if code not in codes: continue
                net_buy = float(row.get('龙虎榜净买额', 0) or 0)
                reason = str(row.get('上榜原因', '') or '')
                if code not in result or result[code]['days_ago'] > i:
                    result[code] = {
                        'net_buy': net_buy, 'reason': reason,
                        'date': ds, 'days_ago': i,
                    }
        except:
            continue
    return result

def main():
    today = date.today()
    now = datetime.now()
    print(f"{'='*70}")
    print(f"  自定义板块分析 - {today.isoformat()} {now.strftime('%H:%M')}")
    print(f"{'='*70}")

    # 读所有板块
    zxg_stocks = read_zxg()
    custom_stocks = read_custom_blocks()

    stock_map = {}
    for s in zxg_stocks:
        stock_map[s['code']] = {'prefix': s['prefix'], 'blocks': ['自选股']}
    for s in custom_stocks:
        if s['code'] in stock_map:
            if s['block'] not in stock_map[s['code']]['blocks']:
                stock_map[s['code']]['blocks'].append(s['block'])
        else:
            stock_map[s['code']] = {'prefix': s['prefix'], 'blocks': [s['block']]}

    all_stocks = [{'code': k, 'prefix': v['prefix'], 'blocks': v['blocks']}
                  for k, v in stock_map.items()]
    print(f"\n  自选股: {len(zxg_stocks)}只")
    print(f"  自定义板块: {len(custom_stocks)}条记录")
    print(f"  合并去重: {len(all_stocks)}只")

    # 实时行情（多源）
    spot_map = get_spot_map(all_stocks)
    print(f"  实时行情: {len(spot_map)}只")

    # 评分遍历
    tdx_dirs = {
        'sh': os.path.join(TDX_PATH, 'vipdoc', 'sh', 'lday'),
        'sz': os.path.join(TDX_PATH, 'vipdoc', 'sz', 'lday'),
    }
    results = []
    code_set = set(s['code'] for s in all_stocks)

    for s in all_stocks:
        code = s['code']
        spot = spot_map.get(code, {})
        name = spot.get('name', code)

        dp = os.path.join(tdx_dirs.get(s['prefix'], ''), f"{s['prefix']}{code}.day")
        if not os.path.exists(dp):
            results.append({'code': code, 'name': name, '_err': '无TDX数据', '_bad': True})
            continue
        rec = read_day(dp)
        if len(rec) < 60:
            results.append({'code': code, 'name': name, '_err': f'数据{len(rec)}天', '_bad': True})
            continue

        closes = [r['close'] for r in rec]
        vols = [r['volume'] for r in rec]
        price = spot.get('price', closes[-1])
        change = spot.get('change', 0)
        cur_tr = spot.get('turnover', 0)
        cur_vol = spot.get('volume', 0)
        avg20_vol = sum(vols[-21:-1]) / 20 if len(vols) > 21 else sum(vols[-20:]) / 20
        vol_ratio = (cur_vol * 100) / avg20_vol if avg20_vol > 0 else 0

        cp = code[:2]
        ma5 = sum(closes[-5:]) / 5
        ma20 = sum(closes[-20:]) / 20
        ma60 = sum(closes[-60:]) / 60

        gene_score, total_limit, recent_60 = calc_limit_up_score(rec, cp)
        vol_score, vol_tag = calc_volume_match(rec, cp, vol_ratio)
        day_score = calc_day_score(change)
        tech_supp = calc_tech_score(rec, price, ma5, ma20, ma60)

        gene_data = STOCK_GENE.get(code, {})
        gene_extra = 0
        if gene_data.get('total', 0) >= 10:
            wr = gene_data['win_rate']
            gene_extra = 12 if wr >= 50 else (9 if wr >= 40 else (6 if wr >= 30 else 3))

        profile = get_stock_profile(code)
        tr_score = 0; tr_tag = ""
        if profile and profile.get('turnover'):
            tr_score, tr_tag = calc_turnover_score(profile['turnover'], cur_tr)

        is_pb, pb_info = detect_pullback(rec, cp)
        pb_score = 0; pb_tag = ""
        if is_pb:
            pb_score = 10 if (pb_info['held'] and pb_info['rising']) else 6
            pb_tag = f"[回调{pb_info['days_since']}d]"
            if pb_info['held']: pb_tag += "稳守开盘"
            if pb_info['rising']: pb_tag += "企稳回升"
        else:
            pb_score = -6; pb_tag = "非回调模式"

        total = gene_score + vol_score + day_score + tech_supp + gene_extra + tr_score + pb_score

        prev_close = rec[-2]['close'] if len(rec) >= 2 else rec[-1]['close']
        zt_price = round(prev_close * 1.1 * 100) / 100
        dt_price = round(prev_close * 0.9 * 100) / 100
        profit_pct = (zt_price / price - 1) * 100

        results.append({
            'code': code, 'name': name, 'price': price,
            'change': change, 'mv': spot.get('mv', 0),
            'vol_ratio': round(vol_ratio, 1), 'turnover': cur_tr,
            'ma5': round(ma5,2), 'ma20': round(ma20,2), 'ma60': round(ma60,2),
            'gene_score': gene_score, 'vol_score': vol_score,
            'day_score': day_score, 'tech_supp': tech_supp,
            'gene_extra': gene_extra, 'tr_score': tr_score,
            'pb_score': pb_score, 'pb_tag': pb_tag,
            'total_score': total,
            'total_limit': total_limit, 'recent_60': recent_60,
            'zt_price': zt_price, 'dt_price': dt_price,
            'profit_pct': round(profit_pct, 1),
            'blocks': s['blocks'],
        })

    # 龙虎榜
    lhb_map = fetch_longhubang(code_set)
    for r in results:
        lh = lhb_map.get(r['code'])
        if lh:
            r['lhb_net'] = lh['net_buy']

    # 排序输出
    valid = [r for r in results if not r.get('_bad')]
    valid.sort(key=lambda x: x['total_score'], reverse=True)

    print(f"\n{'='*70}")
    print(f"  评分排名（总分>=35的标的）")
    print(f"{'='*70}")

    for i, r in enumerate(valid, 1):
        if r['total_score'] < 35 and i > 15:
            continue  # 只显示总分>=35的前排，和后面补一个分段

        tags = []
        if r['total_score'] >= 55: tags.append('++涨停潜质')
        elif r['total_score'] >= 45: tags.append('+关注')
        elif r['total_score'] >= 35: tags.append('一般')
        else: tags.append('偏弱')
        if r.get('pb_score', 0) > 0: tags.append('回调模式')
        if r.get('lhb_net', 0) > 0: tags.append('龙虎榜+')
        if r['total_limit'] >= 5: tags.append(f"涨停{r['total_limit']}次")
        tag_str = ' '.join(tags)

        print(f"\n  {'-'*66}")
        print(f"  #{i} {r['code']} {r['name']}  |  总分 {r['total_score']}  {tag_str}")
        print(f"  {'-'*66}")
        blk_str = ' | '.join(r.get('blocks', []))
        lhb_str = ""
        if r.get('lhb_net', 0) != 0:
            lhb_str = f" | 龙虎榜净买{r['lhb_net']/1e4:.0f}万"
        print(f"    现价{r['price']:.2f} | 涨幅{r['change']:+.1f}% | 市值{r.get('mv',0):.0f}亿{lhb_str}")
        print(f"    板块: [{blk_str}] | 量比{r['vol_ratio']:.1f}x | 换手{r.get('turnover',0):.1f}%")
        print(f"    MA5:{r['ma5']} MA20:{r['ma20']} MA60:{r['ma60']}")
        print(f"    评分分解: 基因{r['gene_score']}+量价{r['vol_score']}+当日{r['day_score']}+形态{r['tech_supp']}+基因库{r['gene_extra']}+换手{r['tr_score']}+回调{r['pb_score']}")
        print(f"    模式: {r['pb_tag']}")
        print(f"    明日: 目标{r['zt_price']:.2f}(+{r['profit_pct']:.1f}%) | 止损{r['dt_price']:.2f}")

    # TOP3 精选
    top3 = [r for r in valid if r['total_score'] >= 45 and (r.get('pb_score', 0) > 0 or r['total_score'] >= 50)]

    print(f"\n{'='*70}")
    print(f"  明日重点关注（高评分+回调模式优先）")
    print(f"{'='*70}")
    if top3:
        for i, r in enumerate(top3[:3], 1):
            blk_str = ' | '.join(r.get('blocks', []))
            print(f"\n  {i}. {r['code']} {r['name']}  总分{r['total_score']} [{blk_str}]")
            print(f"     现价{r['price']:.2f} | 目标{r['zt_price']:.2f}(+{r['profit_pct']:.1f}%) | 止损{r['dt_price']:.2f}")
            print(f"     涨幅{r['change']:+.1f}% | 量比{r['vol_ratio']:.1f}x | 换手{r.get('turnover',0):.1f}%")
            print(f"     MA5:{r['ma5']} MA20:{r['ma20']} | 模式:{r['pb_tag']}")
    else:
        print("\n  暂无高评分标的，建议关注盘中新信号。")

    # 错误提示
    errors = [r for r in results if r.get('_bad')]
    if errors:
        print(f"\n{'='*70}")
        print(f"  [WARN] 以下无数据:")
        for e in errors:
            print(f"    {e['code']} {e['name']} - {e.get('_err','?')}")

    print(f"\n{'='*70}")
    print(f"  完成 | 共{len(all_stocks)}只 | 有效{len(valid)}只 | 推荐{min(3,len(top3))}只")
    print(f"{'='*70}")

if __name__ == '__main__':
    main()
