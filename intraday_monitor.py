# -*- coding: utf-8 -*-
"""
盘中监控 - 扫描全A股
条件1: 一阳穿三线（今日阳线同时突破MA5/MA20/MA60）
条件2: MA5与MA20粘合（收敛<1%，均线多头排列）
"""
import os, struct, json, urllib.request
from datetime import datetime, date

TDX_PATH = r"C:\new_tdx"

try:
    import akshare as ak
    _AK = True
except ImportError:
    _AK = False

# ----- 个股基因成功率（回测数据）-----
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
        print(f"  加载个股基因数据: {len(STOCK_GENE)}只股票")
    except:
        print("  个股基因数据加载失败")

# ----- 个股特性档案（持久化记录，避免每次重复拉API）-----
STOCK_PROFILES_FILE = r'C:\Users\Administrator\stock_profiles.json'
STOCK_PROFILES = {}
if os.path.exists(STOCK_PROFILES_FILE):
    try:
        STOCK_PROFILES = json.load(open(STOCK_PROFILES_FILE, 'r', encoding='utf-8'))
        print(f"  加载个股特性档案: {len(STOCK_PROFILES)}只股票")
    except:
        print("  个股特性档案加载失败")

# ----- 板块龙头股配置（每天重点扫描）-----
SECTOR_LEADERS_FILE = r'C:\Users\Administrator\sector_leaders.json'
SECTOR_LEADERS = {}
if os.path.exists(SECTOR_LEADERS_FILE):
    try:
        SECTOR_LEADERS = json.load(open(SECTOR_LEADERS_FILE, 'r', encoding='utf-8'))
        leader_count = sum(len(v['stocks']) for v in SECTOR_LEADERS.values())
        print(f"  加载板块龙头配置: {len(SECTOR_LEADERS)}个板块 {leader_count}只龙头股")
    except:
        print("  板块龙头配置加载失败")

def get_stock_profile(code):
    """获取个股特性档案，缓存不存在或超过1天则重新拉取分析"""
    today_str = date.today().isoformat()
    cached = STOCK_PROFILES.get(code, {})
    # 缓存有效且是今天的，直接返回
    if cached.get('updated') == today_str:
        return cached
    # 需要重新拉取分析
    profile = build_stock_profile(code)
    if profile:
        profile['updated'] = today_str
        STOCK_PROFILES[code] = profile
        # 增量保存
        try:
            json.dump(STOCK_PROFILES, open(STOCK_PROFILES_FILE, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        except:
            pass
    return profile

def build_stock_profile(code):
    """构建/更新个股特性档案（换手率+波动率+量趋势）"""
    if not _AK:
        return None
    try:
        today_str = date.today().strftime('%Y%m%d')
        df = ak.stock_zh_a_hist(symbol=code, period="daily",
                                start_date="20250701", end_date=today_str)
        if df is None or len(df) < 30:
            return None

        chg = df['涨跌幅'].tolist()
        tr = df['换手率'].tolist()
        amp = df.get('振幅', [0]*len(chg)).tolist() if '振幅' in df.columns else chg
        close_vals = df['收盘'].tolist()
        vol_vals = df['成交量'].tolist()

        avg_tr = sum(tr) / len(tr)
        up_tr = [tr[i] for i in range(len(tr)) if chg[i] > 0]
        down_tr = [tr[i] for i in range(len(tr)) if chg[i] <= 0]
        limit_tr = [tr[i] for i in range(len(tr)) if chg[i] >= 9.3]
        danger_tr = [tr[i] for i in range(len(tr)) if chg[i] < -3 and tr[i] > avg_tr * 1.5]
        safe_tr = [tr[i] for i in range(len(tr)) if chg[i] > 2 and tr[i] < avg_tr * 1.5]

        turnover = {
            'avg': round(avg_tr, 2),
            'up_avg': round(sum(up_tr) / len(up_tr), 2) if up_tr else 0,
            'down_avg': round(sum(down_tr) / len(down_tr), 2) if down_tr else 0,
            'limit_avg': round(sum(limit_tr) / len(limit_tr), 2) if limit_tr else None,
            'danger_th': round(sum(danger_tr) / len(danger_tr), 2) if danger_tr else round(avg_tr * 2.5, 2),
            'safe_avg': round(sum(safe_tr) / len(safe_tr), 2) if safe_tr else (round(sum(up_tr) / len(up_tr), 2) if up_tr else 0),
        }

        # 波动率特征（个股脾气——急涨急跌还是慢牛）
        recent20 = chg[-20:] if len(chg) >= 20 else chg
        mean_chg = sum(recent20) / len(recent20)
        variance = sum((x - mean_chg) ** 2 for x in recent20) / len(recent20)
        amp20 = amp[-20:] if len(amp) >= 20 else amp
        avg_amp20 = sum(amp20) / len(amp20) if amp20 else 0

        # 量趋势：20日均量 / 60日均量
        vol20 = sum(vol_vals[-20:]) / 20 if len(vol_vals) >= 20 else sum(vol_vals) / len(vol_vals)
        vol60 = sum(vol_vals[-60:]) / 60 if len(vol_vals) >= 60 else vol20

        # 60日高低位
        if len(close_vals) >= 60:
            hi60 = max(close_vals[-60:])
            lo60 = min(close_vals[-60:])
            pos = (close_vals[-1] - lo60) / (hi60 - lo60) * 100 if hi60 > lo60 else 50
        else:
            hi60 = max(close_vals)
            lo60 = min(close_vals)
            pos = 50

        volatility = {
            'avg_amplitude_20': round(avg_amp20, 2),
            'std_change_20': round(variance ** 0.5, 2),
            'avg_change_20': round(mean_chg, 2),
            'vol_ma20_ratio': round(vol20 / vol60, 2) if vol60 > 0 else 1.0,
            'high_60d': round(hi60, 2),
            'low_60d': round(lo60, 2),
            'position_60d': round(pos, 1),
        }

        # 涨停前量分析（核心——相同量比再次出现时次日的涨跌概率）
        limit_volume = None
        if len(chg) >= 60:
            limit_volume = analyze_limit_volume(chg, vol_vals)

        return {'turnover': turnover, 'volatility': volatility, 'limit_volume': limit_volume}
    except Exception as e:
        return None


def analyze_limit_volume(chg, vol_vals):
    """分析涨停前交易量特征：
       1) 涨停前日（T-1）量比特征
       2) 相同量比再次出现时次日涨跌概率（量价匹配度）
       3) 连板间的量变化规律
    """
    n = len(chg)
    # 计算每日量比（vs 20日均量）
    vol_ratios = []
    for i in range(n):
        if i >= 20:
            a20 = sum(vol_vals[i-20:i]) / 20
            vol_ratios.append(round(vol_vals[i] / a20, 2) if a20 > 0 else 1.0)
        else:
            vol_ratios.append(1.0)

    # 找涨停日
    limit_idx = []
    for i in range(1, n):
        if chg[i] >= (18.5 if chg[i] > 18 else 9.3):
            limit_idx.append(i)

    result = {}

    # ── 1) 涨停前日（T-1）量比特征 ──
    pre_vols = []
    for idx in limit_idx:
        if idx >= 21:
            pre_vols.append(vol_ratios[idx - 1])
    if pre_vols:
        result['pre_limit_avg'] = round(sum(pre_vols) / len(pre_vols), 2)
        result['pre_limit_vols'] = pre_vols[-15:]  # 最近15次
    else:
        result['pre_limit_avg'] = 0
        result['pre_limit_vols'] = []

    # ── 2) 涨停日（T日）量比特征 ──
    limit_vols = [vol_ratios[i] for i in limit_idx]
    if limit_vols:
        result['limit_day_avg'] = round(sum(limit_vols) / len(limit_vols), 2)

    # ── 3) 量比分区：每个量比区间出现后，次日涨跌概率 ──
    buckets = {}
    for i in range(20, n):
        vr = vol_ratios[i - 1]  # 昨日量比
        b = round(vr * 2) / 2  # 归入0.5区间
        if b < 0.5:
            b = 0.5
        key = str(b)
        if key not in buckets:
            buckets[key] = {'cnt': 0, 'up': 0, 'dn': 0, 'sum_chg': 0.0}
        buckets[key]['cnt'] += 1
        buckets[key]['sum_chg'] += chg[i]
        if chg[i] > 0:
            buckets[key]['up'] += 1
        else:
            buckets[key]['dn'] += 1

    vol_dist = {}
    for k, v in sorted(buckets.items(), key=lambda x: float(x[0])):
        vol_dist[k] = {
            'cnt': v['cnt'],
            'up_rate': round(v['up'] / v['cnt'] * 100, 1),
            'avg_chg': round(v['sum_chg'] / v['cnt'], 2),
        }
    result['vol_dist'] = vol_dist

    # ── 4) 连板量变化：前一次涨停量比 → 下一次涨停前日量比 ──
    progression = []
    for j in range(len(limit_idx) - 1):
        gap = limit_idx[j + 1] - limit_idx[j]
        if gap <= 30:
            lv = vol_ratios[limit_idx[j]]
            pv = vol_ratios[limit_idx[j + 1] - 1]
            progression.append({
                'gap': gap, 'limit_vol': round(lv, 2),
                'next_pre_vol': round(pv, 2), 'change': round(pv - lv, 2),
            })
    if progression:
        avg_ch = sum(p['change'] for p in progression) / len(progression)
        result['limit_progression'] = {
            'data': progression[-8:],
            'avg_change': round(avg_ch, 2),
            'pattern': '缩量连板(强)' if avg_ch < -0.3 else ('放量连板(博弈)' if avg_ch > 0.3 else '量稳连板'),
        }

    return result

# ----- 选股评分系统 -----
def is_limit_up_record(close, prev_close, code_prefix):
    if close <= 0 or prev_close <= 0:
        return False
    pct = (close - prev_close) / prev_close * 100
    return pct >= (18.5 if code_prefix[:2] in ('30', '68') else 9.3)


def detect_limitup_pullback(records, code_prefix, lookback=15):
    """检测涨停回调模式——这是本系统核心选股前提：
       近lookback天内有涨停 → 回调不破涨停日开盘价 → 现准备再次启动
       返回 (is_match, info_dict)
    """
    # 找最近一次涨停（限最近90天）
    start = max(1, len(records) - 90)
    last_limit_idx = None
    for i in range(start, len(records)):
        if is_limit_up_record(records[i]['close'], records[i-1]['close'], code_prefix):
            last_limit_idx = i

    if last_limit_idx is None:
        return False, {}

    days_since = len(records) - 1 - last_limit_idx
    if days_since > lookback:
        return False, {}  # 涨停太久远，不算回调模式

    limit_close = records[last_limit_idx]['close']
    limit_open = records[last_limit_idx]['open']  # 涨停日开盘价（回调参照基准）
    # 涨停日起至今的价格序列
    closes_since = [r['close'] for r in records[last_limit_idx:]]
    current_price = closes_since[-1]
    pullback_low = min(closes_since)
    pullback_pct = (pullback_low - limit_close) / limit_close * 100  # 负值=回调

    # 核心条件：回调不破涨停日开盘价（允许跌破0.5%以内算误差）
    held = pullback_low > limit_open * 0.995

    # 近期3日是否企稳回升（连续3日收盘走高则为确认启动）
    rising = False
    if len(closes_since) >= 4:
        rising = all(closes_since[-i] > closes_since[-i-1] for i in range(1, 4))
    elif len(closes_since) >= 2:
        rising = closes_since[-1] > closes_since[-2]

    info = {
        'days_since': days_since,
        'limit_close': round(limit_close, 2),
        'limit_open': round(limit_open, 2),
        'pullback_low': round(pullback_low, 2),
        'pullback_pct': round(pullback_pct, 1),
        'held': held,
        'rising': rising,
        'current_vs_limit': round((current_price - limit_close) / limit_close * 100, 1),
    }
    return True, info


def calc_limit_up_score(records, code_prefix):
    """涨停基因评分 0-18分"""
    total_limit = 0
    recent_60 = 0
    for i in range(1, len(records)):
        if is_limit_up_record(records[i]['close'], records[i-1]['close'], code_prefix):
            total_limit += 1
            if i >= len(records) - 61:
                recent_60 += 1
    score = min(18, recent_60 * 3 + total_limit // 3)
    return score, total_limit, recent_60

def calc_volume_match_score(records, code_prefix, today_vol_ratio):
    """量价匹配评分 0-18分"""
    volumes = [r['volume'] for r in records]
    limit_indices = []
    for i in range(1, len(records)):
        if is_limit_up_record(records[i]['close'], records[i-1]['close'], code_prefix):
            limit_indices.append(i)
    if len(limit_indices) < 2:
        return 0, "涨停数据不足"

    hist_t1_ratios = []
    for idx in limit_indices:
        if idx >= 21:
            avg_20 = sum(r['volume'] for r in records[idx-21:idx-1]) / 20
            pre_vol = records[idx-1]['volume']
            if avg_20 > 0:
                hist_t1_ratios.append(pre_vol / avg_20)
    if not hist_t1_ratios:
        return 0, "历史数据不足"

    avg_hist_t1 = sum(hist_t1_ratios) / len(hist_t1_ratios)
    cur_t1 = volumes[-2] / (sum(volumes[-22:-2]) / 20) if len(volumes) > 22 else 1.0

    score = 0
    tags = []
    if avg_hist_t1 > 0:
        ratio = cur_t1 / avg_hist_t1 if cur_t1 > avg_hist_t1 else avg_hist_t1 / cur_t1
        if ratio < 1.2:
            score += 10
            tags.append(f"T-1量比~历史({avg_hist_t1:.1f}x)")
        elif ratio < 1.5:
            score += 5
            tags.append(f"T-1量比接近历史")
    if today_vol_ratio > 1.2:
        score += 4
    if today_vol_ratio > 1.5:
        score += 3
    return min(18, score), ';'.join(tags[:2]) if tags else ""

def calc_intraday_score(chg_pct):
    """当日表现评分 0-8分"""
    if 0 < chg_pct <= 5:
        return 8
    elif chg_pct > 7:
        return -3
    return 4

def detach_tech_score(records, price, ma5, ma20, ma60):
    """技术形态补充评分 0-10分"""
    closes = [r['close'] for r in records]
    score = 0
    dev_ma20 = (price - ma20) / ma20 * 100
    if dev_ma20 < 3:
        score += 3
    if price > ma60:
        score += 3
    rsi_vals = closes[-15:]
    if len(rsi_vals) >= 14:
        gains = sum(max(0, rsi_vals[i]-rsi_vals[i-1]) for i in range(1, len(rsi_vals)))
        losses = sum(max(0, rsi_vals[i-1]-rsi_vals[i]) for i in range(1, len(rsi_vals)))
        if losses == 0:
            score += 4
        else:
            rs = gains / losses
            rsi = 100 - 100 / (1 + rs)
            if 35 <= rsi <= 65:
                score += 4
    return min(10, score)


def calc_turnover_score(tp, cur_tr):
    """换手率评分：对比个股自身历史换手规律，0-12分"""
    if not tp or tp['avg'] <= 0:
        return 0, ""

    score = 0
    tags = []

    # 1. 是否低于危险换手率阈值（最重要的安全线）
    if cur_tr < tp['danger_th']:
        safe_pct = (1 - cur_tr / tp['danger_th']) * 100
        score += 4
        tags.append(f"换手{cur_tr:.1f}%<危险{tp['danger_th']:.1f}%")
    else:
        score -= 4
        tags.append(f"⚠换手{cur_tr:.1f}%>危险{tp['danger_th']:.1f}%")

    # 2. 对比上涨换手率（越接近越有可能继续涨）
    if tp['up_avg'] > 0:
        up_dev = abs(cur_tr - tp['up_avg']) / tp['up_avg']
        if up_dev < 0.3:
            score += 4
            tags.append(f"近上涨换手{tp['up_avg']:.1f}%")
        elif up_dev < 0.6:
            score += 2

    # 3. 对比下跌换手率（远离下跌换手为佳）
    if tp['down_avg'] > 0:
        if cur_tr < tp['down_avg']:
            score += 2

    # 4. 是否接近涨停换手（连续涨停潜力）
    if tp['limit_avg'] and abs(cur_tr - tp['limit_avg']) / tp['limit_avg'] < 0.4:
        score += 2
        tags.append(f"近涨停换手{tp['limit_avg']:.1f}%")

    return min(12, max(-6, score)), '; '.join(tags[:2])


def calc_pre_limit_vol_score(lv, cur_vr):
    """涨停前量分析评分：当前量比匹配历史哪一档？该档次日涨跌概率如何？
       结合analyze_limit_volume的vol_dist分区历史。
    """
    if not lv or not lv.get('vol_dist'):
        return 0, ""
    b = round(cur_vr * 2) / 2
    if b < 0.5: b = 0.5
    key = str(b)
    dist = lv['vol_dist']
    score = 0
    tags = []

    if key in dist:
        info = dist[key]
        if info['cnt'] >= 3:
            if info['up_rate'] >= 60:
                score += 5
                tags.append(f"量比{key}档历史次日涨{info['up_rate']}%({info['cnt']}次)")
            elif info['up_rate'] >= 50:
                score += 3
            elif info['up_rate'] < 40:
                score -= 3
                tags.append(f"量比{key}档历史跌率{100-info['up_rate']}%")

    pre_avg = lv.get('pre_limit_avg', 0)
    if pre_avg > 0:
        r = cur_vr / pre_avg if cur_vr > pre_avg else pre_avg / cur_vr
        if r < 1.2:
            score += 4
            tags.append(f"量比~涨停前均值{pre_avg}x")
        elif r < 1.5:
            score += 2

    return min(10, max(-4, score)), '; '.join(tags[:2])


def read_day(fpath):
    """读取TDX日线数据"""
    r = []
    try:
        with open(fpath, 'rb') as f:
            while True:
                d = f.read(32)
                if len(d) < 32: break
                (dt, op, hi, lo, cl, amt, vol, _) = struct.unpack('iiiiifii', d)
                r.append({'close': cl/100, 'open': op/100, 'volume': int(vol)})
    except:
        pass
    return r


# ----- 腾讯证券实时行情API（多源备选）-----
def spot_from_tencent(code_prefix_list):
    """批量查询腾讯实时行情"""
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
            if '="' not in line: continue
            fields = line.split('=')[1].strip('"').split('~')
            if len(fields) < 46: continue
            code = fields[2]
            price = float(fields[3]) if fields[3] else 0
            prev = float(fields[4]) if fields[4] else 0
            change = (price - prev) / prev * 100 if prev > 0 else 0
            result[code] = {
                'name': fields[1], 'price': round(price, 2),
                'change': round(change, 2),
                'open': float(fields[5]) if fields[5] else 0,
                'high': float(fields[32]) if len(fields) > 32 and fields[32] else 0,
                'low': float(fields[33]) if len(fields) > 33 and fields[33] else 0,
                'volume': float(fields[6]) if fields[6] else 0,
                'turnover': float(fields[38]) if len(fields) > 38 and fields[38] else 0,
                'amount': float(fields[37]) if len(fields) > 37 and fields[37] else 0,
                'mv': float(fields[45]) / 1e4 if len(fields) > 45 and fields[45] else 0,
            }
    except:
        pass
    return result


def get_spot_all():
    """获取全A股实时行情（多源：akshare东方财富 -> 腾讯证券）"""
    # 源1: akshare 东方财富（全量扫描最方便）
    if _AK:
        try:
            df = ak.stock_zh_a_spot_em()
            if df is not None and len(df) > 0:
                res = []
                for _, row in df.iterrows():
                    c = str(row.get('代码', ''))
                    nm = str(row.get('名称', ''))
                    if len(c) != 6: continue
                    if 'ST' in nm or '*ST' in nm: continue
                    if c.startswith('688'): continue
                    if c.startswith(('600','601','603','605')): pfx = 'sh'
                    elif c.startswith(('000','001','002','003','300')): pfx = 'sz'
                    else: continue
                    pr = float(row.get('最新价', 0) or 0)
                    op = float(row.get('今开', 0) or 0)
                    hi = float(row.get('最高', 0) or 0)
                    lo = float(row.get('最低', 0) or 0)
                    ch = float(row.get('涨跌幅', 0) or 0)
                    vol = float(row.get('成交量', 0) or 0)
                    amt = float(row.get('成交额', 0) or 0)
                    tr = float(row.get('换手率', 0) or 0)
                    mv = float(row.get('总市值', 0) or 0) / 1e8
                    if pr <= 0 or mv <= 0: continue
                    if mv < 50 or mv > 200: continue
                    res.append({
                        'fc': f"{pfx}.{c}", 'code': c, 'pfx': pfx, 'name': nm,
                        'price': pr, 'open': op, 'high': hi, 'low': lo,
                        'change': ch, 'volume': vol, 'amount': amt,
                        'turnover': tr, 'mv': round(mv, 1),
                    })
                if res:
                    print(f"  数据源: 东方财富(akshare)  {len(res)}只")
                    return res
        except:
            pass

    # 源2: 腾讯证券（从TDX文件列表构建全量查询）
    print(f"  数据源: 腾讯证券...")
    tdx_dirs = [
        (os.path.join(TDX_PATH, 'vipdoc', 'sh', 'lday'), 'sh'),
        (os.path.join(TDX_PATH, 'vipdoc', 'sz', 'lday'), 'sz'),
    ]
    batch_all = []
    for lday_dir, pfx in tdx_dirs:
        if not os.path.exists(lday_dir): continue
        for fname in os.listdir(lday_dir):
            if not fname.endswith('.day'): continue
            code = fname.replace('.day', '').replace(pfx, '')
            if len(code) != 6: continue
            if code.startswith('688'): continue
            batch_all.append((code, pfx))

    res = []
    for i in range(0, len(batch_all), 100):
        batch = batch_all[i:i+100]
        m = spot_from_tencent(batch)
        for code, pfx in batch:
            s = m.get(code)
            if not s: continue
            # 同花顺name是股票名
            nm = s.get('name', code)
            if 'ST' in nm or '*ST' in nm: continue
            pr = s['price']
            mv = s.get('mv', 0)
            if pr <= 0 or mv <= 0: continue
            if mv < 50 or mv > 200: continue
            op = s.get('open', 0)
            hi = s.get('high', 0)
            lo = s.get('low', 0)
            ch = s.get('change', 0)
            vol = s.get('volume', 0)
            amt = s.get('amount', 0)
            tr = s.get('turnover', 0)
            fc = f"{pfx}.{code}"
            res.append({
                'fc': fc, 'code': code, 'pfx': pfx, 'name': nm,
                'price': pr, 'open': op, 'high': hi, 'low': lo,
                'change': ch, 'volume': vol, 'amount': amt,
                'turnover': tr, 'mv': round(mv, 1),
            })
    if res:
        print(f"  腾讯证券: {len(res)}只")
        return res

    print("  [WARN] 所有行情源均失败")
    return []


def is_trade_day(d):
    """用akshare交易日历判断是否交易日"""
    if d.weekday() >= 5:
        return False
    if not _AK:
        return True  # 没有akshare就只靠周末判断
    try:
        df = ak.tool_trade_date_hist_sina()
        return d.isoformat() in set(df['trade_date'].astype(str).values)
    except:
        return True  # 接口异常时放行，不阻塞

def scan_leaders(spots, tdx_dirs):
    """扫描各板块龙头股当日状态"""
    results = []
    code_map = {s['code']: s for s in spots}

    for sector, info in SECTOR_LEADERS.items():
        for code in info['stocks']:
            s = code_map.get(code)
            if not s:
                continue

            dp = os.path.join(tdx_dirs.get(s['pfx'], ''), f"{s['pfx']}{code}.day")
            if not os.path.exists(dp):
                continue
            rec = read_day(dp)
            if len(rec) < 30:
                continue

            closes = [r['close'] for r in rec]
            vols = [r['volume'] for r in rec]
            ma5 = sum(closes[-5:]) / 5
            ma10 = sum(closes[-10:]) / 10
            ma20 = sum(closes[-20:]) / 20
            avg_vol = sum(vols[-21:-1]) / 20 if len(vols) > 21 else 1
            # akshare成交量(手)*100转为股, 与TDX单位(股)统一
            vol_ratio = (s['volume'] * 100) / avg_vol if avg_vol > 0 else 0

            # 均线状态
            if s['price'] > ma5 > ma10 > ma20:
                ma_status = '多头√'
            elif ma5 > ma10 and s['price'] > ma5:
                ma_status = '偏多'
            elif s['price'] < ma5 and ma5 < ma10:
                ma_status = '偏空'
            else:
                ma_status = '整理'

            results.append({
                'code': code, 'name': s['name'], 'sector': sector,
                'price': s['price'], 'change': s['change'],
                'vol_ratio': round(vol_ratio, 1), 'turnover': s['turnover'],
                'mv': s['mv'], 'ma_status': ma_status,
                'ma5': round(ma5, 2), 'ma10': round(ma10, 2), 'ma20': round(ma20, 2),
            })
    return results

def main():
    now = datetime.now()
    today = date.today()
    today_str = today.isoformat()
    if not is_trade_day(today):
        print(f"{today.isoformat()} 非交易日，跳过")
        return

    print(f"{'='*60}")
    print(f"  盘中监控 - {today.isoformat()} {now.strftime('%H:%M')}")
    print(f"{'='*60}")

    # 1) 获取实时行情
    print(f"\n─── 获取实时行情 ───")
    spots = get_spot_all()
    if not spots:
        print("  ❌ 无数据")
        return
    print(f"  全A股(50~200亿市值/排除ST/科创板/含创业板): {len(spots)}只")

    # 2) 扫描
    print(f"\n─── 扫描条件 ───")
    tdx_dirs = {
        'sh': os.path.join(TDX_PATH, 'vipdoc', 'sh', 'lday'),
        'sz': os.path.join(TDX_PATH, 'vipdoc', 'sz', 'lday'),
    }
    missing_tdx = 0
    too_short = 0

    yang_chuan_san = []   # 一阳穿三线
    nianhe = []            # 5/20粘合

    for s in spots:
        dp = os.path.join(tdx_dirs.get(s['pfx'], ''), f"{s['pfx']}{s['code']}.day")
        if not os.path.exists(dp):
            missing_tdx += 1
            continue

        rec = read_day(dp)
        if len(rec) < 60:
            too_short += 1
            continue

        closes = [r['close'] for r in rec]
        vols = [r['volume'] for r in rec]

        # 计算均线
        ma5 = sum(closes[-5:]) / 5
        ma20 = sum(closes[-20:]) / 20
        ma60 = sum(closes[-60:]) / 60

        # 昨日成交量均值(20日)
        avg_vol = sum(vols[-21:-1]) / 20 if len(vols) > 21 else sum(vols[-20:]) / 20
        # akshare成交量单位是手(1手=100股)，TDX单位是股，需统一口径
        vol_ratio = (s['volume'] * 100) / avg_vol if avg_vol > 0 else 0

        # ─── 条件1: 一阳穿三线 ───
        price = s['price']
        open_ = s['open']

        if (price > ma5 > ma20 > ma60       # 价格站上所有均线
                and open_ < ma5             # 开盘在MA5之下
                and s['change'] > 0         # 阳线
                and vol_ratio > 1.2):       # 放量

            # 计算穿透深度
            if open_ <= ma20:               # 开盘在MA20以下，穿过至少2条
                body_pct = (price - open_) / open_ * 100

                # ─── 选股评分集成 ───
                cp = s['code'][:2]
                gene_score, total_limit, recent_60 = calc_limit_up_score(rec, cp)
                vol_score, vol_tag = calc_volume_match_score(rec, cp, vol_ratio)
                day_score = calc_intraday_score(s['change'])
                tech_supp = detach_tech_score(rec, price, ma5, ma20, ma60)

                # 个股基因成功率
                gene_data = STOCK_GENE.get(s['code'], {})
                gene_extra = 0
                if gene_data.get('total', 0) >= 10:
                    wr = gene_data['win_rate']
                    gene_extra = 12 if wr >= 50 else (9 if wr >= 40 else (6 if wr >= 30 else 3))

                # 换手率规律分析（个股特性档案，缓存持久化）
                profile = get_stock_profile(s['code'])
                tr_score = 0
                tr_tag = ""
                cur_tr = s.get('turnover', 0)
                if profile and profile.get('turnover'):
                    tr_score, tr_tag = calc_turnover_score(profile['turnover'], cur_tr)

                # 涨停前量分析评分（当前量比匹配历史哪一档？该档次日涨跌概率）
                lv_score = 0
                lv_tag = ""
                if profile and profile.get('limit_volume'):
                    lv_score, lv_tag = calc_pre_limit_vol_score(profile['limit_volume'], vol_ratio)

                # 涨停回调模式检测——核心选股前提条件（近30天有涨停+回调不破开盘+企稳）
                is_pb, pb_info = detect_limitup_pullback(rec, cp)
                pb_score = 0
                pb_tag = ""
                if is_pb:
                    pb_score = 10 if (pb_info['held'] and pb_info['rising']) else 6
                    pb_tag = (f"[涨停回调{pb_info['days_since']}d前"
                              f"{pb_info['limit_close']}元")
                    if pb_info['held']:
                        pb_tag += "稳守开盘"
                    if pb_info['rising']:
                        pb_tag += "企稳回升"
                else:
                    pb_score = -6
                    pb_tag = "非涨停回调模式"

                total_score = gene_score + vol_score + day_score + tech_supp + gene_extra + tr_score + lv_score + pb_score

                # ─── 更新个股特性档案 ───
                if profile:
                    profile['gene'] = {'total_limit': total_limit, 'recent_60': recent_60,
                                       'last_updated': today_str}
                    # 保留检测历史（近20次），跟踪"上次出现时发生了什么"
                    detections = profile.get('detections', [])
                    detections.append({
                        'date': today_str, 'time': now.strftime('%H:%M'),
                        'signal': '一阳穿三线', 'score': total_score,
                        'price': round(price, 2), 'change': round(s['change'], 2),
                        'vol_ratio': round(vol_ratio, 1), 'turnover': round(cur_tr, 2),
                        'mv': round(s.get('mv', 0), 1),
                    })
                    profile['detections'] = detections[-20:]  # 只保留最近20次

                yang_chuan_san.append({
                    **s, 'ma5': round(ma5,2), 'ma20': round(ma20,2), 'ma60': round(ma60,2),
                    'body_pct': round(body_pct, 1), 'vol_ratio': round(vol_ratio, 1),
                    'gene_score': gene_score, 'vol_score': vol_score, 'day_score': day_score,
                    'tech_supp': tech_supp, 'gene_extra': gene_extra,
                    'lv_score': lv_score, 'lv_tag': lv_tag,
                    'pb_score': pb_score, 'pb_tag': pb_tag,
                    'total_score': total_score, 'total_limit': total_limit, 'recent_60': recent_60,
                    'vol_tag': vol_tag,
                    'tr_score': tr_score, 'tr_tag': tr_tag, 'tr_profile': profile,
                })

        # ─── 条件2: 5/20粘合 ───
        converge = abs(ma5 - ma20) / ma20 * 100
        if converge < 1.0 and ma5 > ma20 > ma60 and price > ma5:
            nianhe.append({
                **s, 'ma5': round(ma5,2), 'ma20': round(ma20,2), 'ma60': round(ma60,2),
                'converge': round(converge, 2), 'vol_ratio': round(vol_ratio, 1),
            })

    # ─── 输出结果 ───
    print(f"  TDX数据: {len(spots)-missing_tdx-too_short}只加载 | {missing_tdx}只无文件 | {too_short}只数据不足60天")

    print(f"\n{'='*60}")
    print(f"  ** 一阳穿三线 (MA5/20/60) 找: {len(yang_chuan_san)}只")
    print(f"{'='*60}")
    if yang_chuan_san:
        yang_chuan_san.sort(key=lambda x: x['total_score'], reverse=True)
        for i, s in enumerate(yang_chuan_san[:10], 1):
            zt_tag = '*强势穿三线' if s['open'] <= s['ma60'] else '穿二线'
            star = ' ***涨停潜质' if s['total_score'] >= 55 else (' **关注' if s['total_score'] >= 40 else '')
            print(f"\n  #{i} {s['fc']} {s['name']}{star}")
            pb_star = '[+]' if s.get('pb_score',0) > 0 else '[-]'
            print(f"     总分{s['total_score']} | {pb_star}回调{s.get('pb_score',0)}+基因{s['gene_score']}+量价{s['vol_score']}+日{s['day_score']}+形态{s['tech_supp']}+基因库{s['gene_extra']}+换手{s['tr_score']}+涨停量{s.get('lv_score',0)}")
            print(f"     涨幅{s['change']:+.1f}% | 现价{s['price']:.2f} | 市值{s.get('mv','?'):.0f}亿 | 量比{s['vol_ratio']:.1f}x | 换手{s.get('turnover',0):.1f}% | 涨停{s['total_limit']}次(近60d:{s['recent_60']}次)")
            print(f"     开{s['open']:.2f} → 现{s['price']:.2f} | MA5:{s['ma5']} MA20:{s['ma20']} MA60:{s['ma60']} | {zt_tag}")
            if s['vol_tag']:
                print(f"     量价: {s['vol_tag']}")
            if s['tr_profile'] and s['tr_profile'].get('turnover'):
                tp = s['tr_profile']['turnover']
                print(f"     换手: {tp['up_avg']}%涨/{tp['down_avg']}%跌/{tp['limit_avg'] or '-'}%涨停 | 危险>{tp['danger_th']}% | {s['tr_tag']}")
            if s.get('lv_tag'):
                print(f"     涨停量: {s['lv_tag']}")
            print(f"     模式: {s.get('pb_tag','?')}")
            # 波动率特征（个股脾气）
            vola = s['tr_profile'].get('volatility') if s['tr_profile'] else None
            if vola:
                trend = '量增' if vola['vol_ma20_ratio'] > 1.15 else ('量缩' if vola['vol_ma20_ratio'] < 0.85 else '量平')
                print(f"     脾气: 振幅{vola['avg_amplitude_20']}% | 波动率{vola['std_change_20']}% | {trend} | 60日位{vola['position_60d']}%")

    else:
        print("  无符合条件的股票")

    print(f"\n{'='*60}")
    print(f"  ** 5/20线粘合 (MA5~MA20<1%) 找: {len(nianhe)}只")
    print(f"{'='*60}")
    if nianhe:
        nianhe.sort(key=lambda x: x['converge'])
        for i, s in enumerate(nianhe[:10], 1):
            print(f"\n  #{i} {s['fc']} {s['name']}")
            print(f"     粘合度:{s['converge']}% | 现价{s['price']:.2f} | 涨幅{s['change']:+.1f}%")
            print(f"     MA5:{s['ma5']} MA20:{s['ma20']} MA60:{s['ma60']}")
            print(f"     量比:{s['vol_ratio']:.1f}x | 金额:{s['amount']/1e4:.0f}万")
    else:
        print("  无符合条件的股票")

    # ─── 板块龙头股扫描 ───
    print(f"\n{'='*60}")
    print(f"  ** 板块龙头股监测（50~200亿市值范围内）")
    print(f"{'='*60}")
    leader_results = scan_leaders(spots, tdx_dirs)

    # 龙头股每日检查记录（写入特性档案）
    for r in leader_results:
        p = get_stock_profile(r['code'])
        if p:
            det = p.get('detections', [])
            # 当天同一signal不重复记录
            already = any(d['date'] == today_str and d['signal'] == '龙头扫描' for d in det)
            if not already:
                det.append({
                    'date': today_str, 'time': now.strftime('%H:%M'),
                    'signal': '龙头扫描', 'score': 0,
                    'price': r['price'], 'change': round(r['change'], 2),
                    'vol_ratio': r['vol_ratio'], 'turnover': r['turnover'],
                    'mv': r['mv'],
                })
                p['detections'] = det[-20:]

    if leader_results:
        cur_sector = ""
        for r in leader_results:
            if r['sector'] != cur_sector:
                cur_sector = r['sector']
                print(f"\n  【{cur_sector}】{SECTOR_LEADERS.get(cur_sector,{}).get('reason','')}")
            arrow = '↑' if r['change'] > 0 else ('↓' if r['change'] < 0 else '→')
            vol_tag = '放量' if r['vol_ratio'] > 1.5 else ('缩量' if r['vol_ratio'] < 0.7 else '正常')
            print(f"    {r['code']} {r['name']}  {arrow} {r['change']:+.1f}% | 价{r['price']:.2f} | 量{r['vol_ratio']:.1f}x({vol_tag}) | 换{r['turnover']:.1f}% | {r['ma_status']} | {r['mv']:.0f}亿")
    else:
        print("   (范围内无龙头股数据)")

    # ─── 保存个股特性档案 ───
    if STOCK_PROFILES:
        try:
            json.dump(STOCK_PROFILES, open(STOCK_PROFILES_FILE, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        except:
            pass

    # ─── 保存结果 ───
    desktop = r"C:\Users\Administrator\Desktop"
    ts = now.strftime('%H%M')
    lines = [f"盘中监控 {today.strftime('%m%d')} {now.strftime('%H:%M')}", "="*60, ""]

    if yang_chuan_san:
        lines.append(f"【一阳穿三线 MA5/20/60】{len(yang_chuan_san)}只 (按涨停潜质评分排序)")
        for i, s in enumerate(yang_chuan_san[:8], 1):
            star = '* ' if s['total_score'] >= 55 else ''
            tp = s['tr_profile']
            tr_line = ""
            if tp and tp.get('turnover'):
                tu = tp['turnover']
                tr_line = f" | 换手{s.get('turnover',0):.1f}% (涨{tu['up_avg']}%/跌{tu['down_avg']}%/危险>{tu['danger_th']}%)"
            lines.append(f"{i}. {star}{s['fc']} {s['name']} 总分{s['total_score']} 涨{s['change']:+.1f}% 价{s['price']:.2f}")
            pb_mark = '*' if s.get('pb_score',0) > 0 else '^'
            lines.append(f"   {pb_mark}回调{s.get('pb_score',0)}+基因{s['gene_score']}+量价{s['vol_score']}+日{s['day_score']}+形态{s['tech_supp']}+基因库{s['gene_extra']}+换手{s['tr_score']}+涨停量{s.get('lv_score',0)} | {s.get('mv','?'):.0f}亿 | 涨停{s['total_limit']}次 | 量比{s['vol_ratio']:.1f}x{tr_line}")
            vola = s['tr_profile'].get('volatility') if s['tr_profile'] else None
            vola_line = ""
            if vola:
                trend = '量增' if vola['vol_ma20_ratio'] > 1.15 else ('量缩' if vola['vol_ma20_ratio'] < 0.85 else '量平')
                vola_line = f" | 振幅{vola['avg_amplitude_20']}% {trend} 60日位{vola['position_60d']}%"
            lv_display = s.get('lv_tag', '') if s.get('lv_tag') else '-'
            lines.append(f"   MA5:{s['ma5']} MA20:{s['ma20']} MA60:{s['ma60']} | {s.get('pb_tag','?')} | 量价:{s['vol_tag'] if s['vol_tag'] else '-'} | 换手:{s['tr_tag'] if s['tr_tag'] else '-'} | 涨停量:{lv_display}{vola_line}")
    else:
        lines.append("【一阳穿三线】无")
    lines.append("")

    if nianhe:
        lines.append(f"【MA5/20粘合】{len(nianhe)}只")
        for i, s in enumerate(nianhe[:8], 1):
            lines.append(f"{i}. {s['fc']} {s['name']} 粘合{s['converge']}% 价{s['price']:.2f} 涨{s['change']:+.1f}%")
            lines.append(f"   MA5:{s['ma5']} MA20:{s['ma20']} MA60:{s['ma60']} 量比{s['vol_ratio']:.1f}x")
    else:
        lines.append("【MA5/20粘合】无")
    lines.append("")

    # 龙头股监测
    if leader_results:
        lines.append("【板块龙头股监测】")
        cur_sector = ""
        for r in leader_results:
            if r['sector'] != cur_sector:
                cur_sector = r['sector']
                lines.append(f"  {cur_sector}:")
            arrow = '↑' if r['change'] > 0 else ('↓' if r['change'] < 0 else '→')
            vtag = '放量' if r['vol_ratio'] > 1.5 else ('缩量' if r['vol_ratio'] < 0.7 else '正常')
            lines.append(f"    {r['code']} {r['name']} {arrow}{r['change']:+.1f}% 价{r['price']:.2f} 量{r['vol_ratio']:.1f}x({vtag}) 换{r['turnover']:.1f}% {r['ma_status']}")
        lines.append("")
    lines.append("不构成投资建议")

    fp = os.path.join(desktop, f"盘中监控_{today.strftime('%m%d')}_{ts}.txt")
    with open(fp, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print(f"\n  已保存: {fp}")
    print(f"{'='*60}")


if __name__ == '__main__':
    main()
