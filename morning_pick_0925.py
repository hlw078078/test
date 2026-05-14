# -*- coding: utf-8 -*-
"""
每日09:25集合竞价后选股
1. 获取热门概念板块
2. 筛选涨幅>=5%的A股
3. TDX历史数据评分（涨停基因+量价+技术）
4. 热门板块加权 + 龙虎榜加分
5. 精选TOP2推送微信 + 桌面保存
"""
import os, struct, json, urllib.request, urllib.parse, sys
from datetime import datetime, date, timedelta
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from trading_day import is_trading_day
if not is_trading_day():
    sys.exit(0)

from stock_config import TDX_PATH, SEND_KEY

try:
    import akshare as ak
    _AK = True
except ImportError:
    _AK = False

# 个股基因成功率
STOCK_GENE = {}
_gf = r'C:\Users\Administrator\backtest_by_stock.json'
if os.path.exists(_gf):
    try:
        for item in json.load(open(_gf, 'r', encoding='utf-8')):
            if len(item) >= 5:
                STOCK_GENE[item[0]] = {'win_rate': item[3], 'total': item[1]}
    except Exception:
        pass

# ==================== TDX数据读取 ====================
def read_day(fpath):
    r = []
    try:
        with open(fpath, 'rb') as f:
            while True:
                d = f.read(32)
                if len(d) < 32: break
                (dt, op, hi, lo, cl, amt, vol, _) = struct.unpack('iiiiifii', d)
                r.append({'date': str(dt), 'open': op/100, 'high': hi/100,
                          'low': lo/100, 'close': cl/100, 'volume': int(vol)})
    except:
        pass
    return r

def calc_rsi(p, n=14):
    if len(p) < n+1: return None
    g = l = 0
    for i in range(-n, 0):
        d = p[i] - p[i-1]
        if d > 0: g += d
        else: l -= d
    ag, al = g/n, l/n
    return 100 if al == 0 else 100 - 100/(1+ag/al)

# ==================== 龙虎榜 ====================
YOUZI_KW = ['拉萨','东方财富','拉萨团结','拉萨东环路',
    '国泰君安','上海分公司','杭州','绍兴','宁波',
    '华泰证券','深圳益田','深圳前海','南京','广州',
    '中信证券','上海溧阳','杭州延安','北京呼家楼',
    '招商证券','北京安外','深圳蛇口',
    '中国银河','北京阜成','杭州凤起',
    '海通证券','上海建国西','杭州解放']
JIGOU = '机构专用'
BEIXIANG = ['深股通专用','沪股通专用']

def get_lhb(days=5):
    if not _AK: return {}
    res = {}
    for i in range(days):
        d = (date.today() - timedelta(days=i)).strftime('%Y%m%d')
        try:
            df = ak.stock_lhb_detail_em(start_date=d, end_date=d)
            if df is None or len(df) == 0: continue
            for _, row in df.iterrows():
                c = str(row.get('代码', ''))
                if not c or len(c) != 6 or c in res: continue
                res[c] = {
                    'code': c, 'name': str(row.get('名称', '') or ''),
                    'date': d, 'net_buy': float(row.get('龙虎榜净买额', 0) or 0),
                    'reason': str(row.get('上榜原因', '') or ''),
                    'days_ago': i,
                }
        except:
            continue
    return res

def get_seat(code, dt):
    s = {'jigou_net': 0, 'youzi_net': 0, 'beixiang_net': 0}
    try:
        for flag in ['买入', '卖出']:
            df = ak.stock_lhb_stock_detail_em(symbol=code, date=dt, flag=flag)
            if df is None: continue
            mul = 1 if flag == '买入' else -1
            for _, row in df.iterrows():
                nm = str(row.get('交易营业部名称', ''))
                amt = float(row.get('买入金额' if flag=='买入' else '卖出金额', 0) or 0) * mul
                if JIGOU in nm: s['jigou_net'] += amt
                elif any(b in nm for b in BEIXIANG): s['beixiang_net'] += amt
                elif any(y in nm for y in YOUZI_KW): s['youzi_net'] += amt
    except:
        pass
    return s

def lhb_score(info, seats):
    sc, fl = 0, []
    if not info: return sc, fl
    nb = info.get('net_buy', 0)
    if nb > 0:
        if nb > 1e8: sc += 12; fl.append('净买>1亿')
        elif nb > 5e7: sc += 10; fl.append('净买>5000万')
        elif nb > 1e7: sc += 8; fl.append('净买>1000万')
        else: sc += 5; fl.append('净买+')
    elif nb < -1e7: sc -= 8; fl.append('⚠️净卖出')
    if seats:
        if seats['jigou_net'] > 5e6: sc += 6; fl.append('机构买入')
        elif seats['jigou_net'] > 0: sc += 3; fl.append('机构小幅买入')
        if seats['beixiang_net'] > 5e6: sc += 4; fl.append('北向买入')
        if seats['youzi_net'] > 0: sc += 2; fl.append('游资参与')
        if seats['jigou_net'] < -1e7: sc -= 6; fl.append('⚠️机构卖出')
    return sc, fl

# ==================== 热门板块 ====================
def get_hot_sectors():
    """获取东方财富概念板块涨幅排名，返回涨幅靠前的热门板块"""
    try:
        url = "http://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=500&po=0&np=1&fs=m:90+t:3&fields=f12,f14"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        d = json.loads(urllib.request.urlopen(req, timeout=10).read().decode('utf-8'))
        bids = [s['f12'] for s in d.get('data', {}).get('diff', []) if s.get('f12')]
        hot = []
        for i in range(0, len(bids), 100):
            chk = bids[i:i+100]
            sid = ','.join(f"90.{b}" for b in chk)
            q = f"http://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&fields=f3,f12,f14&secids={sid}"
            qd = json.loads(urllib.request.urlopen(
                urllib.request.Request(q, headers={'User-Agent': 'Mozilla/5.0'}), timeout=10).read().decode('utf-8'))
            for item in qd.get('data', {}).get('diff', []):
                nm, ch = item.get('f14', ''), item.get('f3', 0)
                if nm and ch is not None:
                    hot.append({'name': nm, 'change': ch})
        hot.sort(key=lambda x: x['change'], reverse=True)
        return hot[:20]
    except Exception as e:
        print(f"  [板块] 获取失败: {e}")
        return []

# ==================== 实时行情筛选（按板块）====================
def get_stocks_by_sectors(hot_sectors, min_chg=5.0):
    """先确定热门板块，再获取这些板块内涨幅>=min_chg%的个股"""
    if not _AK:
        print("  [行情] akshare未安装!")
        return []
    try:
        # 第一步：获取所有概念板块的成分股映射
        # 取涨幅前2的概念板块
        top_sectors = [s['name'] for s in hot_sectors[:2]]
        print(f"  热门板块TOP2: {', '.join(top_sectors)}")

        # 第二步：获取所有实时行情
        df = ak.stock_zh_a_spot_em()
        if df is None or len(df) == 0: return []

        # 第三步：获取每个板块的成分股（通过东方财富板块成分股API）
        sector_stocks = {}  # {板块名: [(fc, code, name)]}

        # 先拉板块成分股列表
        # 获取概念板块分类
        try:
            board_df = ak.stock_board_concept_name_em()
            if board_df is not None and len(board_df) > 0:
                for s_name in top_sectors:
                    match = board_df[board_df['板块名称'] == s_name]
                    if len(match) > 0:
                        bk_code = match.iloc[0]['板块代码']
                        try:
                            cons_df = ak.stock_board_concept_cons_em(symbol=bk_code)
                            if cons_df is not None and len(cons_df) > 0:
                                codes = set(str(c).zfill(6) for c in cons_df['代码'].tolist())
                                sector_stocks[s_name] = codes
                                print(f"    {s_name}: {len(codes)}只成分股")
                        except:
                            print(f"    {s_name}: 获取成分股失败")
        except Exception as e:
            print(f"  板块成分股获取失败: {e}")
            return []

        if not sector_stocks:
            print("  无法获取板块成分股数据")
            return []

        # 第四步：在这些板块的成分股中筛选涨幅>=5%的
        res = []
        for _, row in df.iterrows():
            c = str(row.get('代码', ''))
            ch = row.get('涨跌幅', 0)
            nm = str(row.get('名称', ''))
            pr = float(row.get('最新价', 0) or 0)
            mv = float(row.get('流通市值', 0) or 0)

            if ch is None or float(ch) < min_chg: continue
            if len(c) != 6: continue
            if 'ST' in nm or '*ST' in nm: continue
            if pr < 5: continue
            if c.startswith(('688','300')): continue
            if mv < 5_000_000_000 or mv > 15_000_000_000: continue

            # 检查是否属于任意热门板块
            matched_sectors = [s for s, codes in sector_stocks.items() if c in codes]
            if not matched_sectors:
                continue  # 不在热门板块内的跳过

            if c.startswith(('600','601','603','605')): pfx = 'sh'
            elif c.startswith(('000','001','002','003')): pfx = 'sz'
            elif c.startswith('8') and not c.startswith(('88','89')): pfx = 'bj'
            else: continue

            res.append({
                'fc': f"{pfx}.{c}", 'pfx': pfx, 'code': c,
                'name': nm, 'price': pr, 'change': float(ch),
                'sectors': matched_sectors,
            })

        # 去重（同一只股票可能出现在多个板块）
        seen = set()
        deduped = []
        for r in res:
            if r['code'] not in seen:
                seen.add(r['code'])
                deduped.append(r)

        print(f"  [行情] 热门板块内涨幅>={min_chg}%: {len(deduped)}只 (排除ST/创业板/科创板/低价)")
        return deduped
    except Exception as e:
        print(f"  [行情] 获取失败: {e}")
        return []

def map_sector(code, matched_sectors):
    """返回主要板块名称"""
    if matched_sectors:
        return matched_sectors[0]
    return ''

# ==================== 评分 ====================
def score_stock(fc, pfx, code, rec, chg_pct):
    if len(rec) < 60: return None
    cl = [r['close'] for r in rec]
    vo = [r['volume'] for r in rec]
    last, prev = rec[-1], rec[-2]

    cur_vol = vo[-1]
    a20v = sum(vo[-21:-1]) / 20
    vr = cur_vol / a20v if a20v > 0 else 1

    # 涨停历史
    ld = []
    for i in range(1, len(rec)):
        pct = (rec[i]['close'] - rec[i-1]['close']) / rec[i-1]['close'] * 100
        if pct >= 9.3: ld.append(i)
    total_z = len(ld)
    r60 = sum(1 for i in ld if i >= len(rec)-61)
    if total_z < 2: return None

    # 量价模式
    vp = []
    for off in range(5, 0, -1):
        vals = [rec[idx-off]['volume'] / max(sum(r['volume'] for r in rec[idx-off-20:idx-off])/20, 1)
                for idx in ld if idx >= off+20]
        vp.append(sum(vals)/len(vals) if vals else 0)

    cp = []
    for off in range(5, 0, -1):
        dv = vo[-off]
        a20 = sum(vo[-off-20:-off])/20
        cp.append(dv/a20 if a20 > 0 else 0)

    t1m = 0
    if vp[3] > 0 and cp[3] > 0:
        r2 = max(cp[3]/vp[3], vp[3]/cp[3])
        t1m = 10 if r2 < 1.2 else (5 if r2 < 1.5 else 0)

    # 均线
    ma5 = sum(cl[-5:])/5
    ma10 = sum(cl[-10:])/10
    ma20 = sum(cl[-20:])/20
    ma_sc = 2 if (ma5 > ma10 > ma20 and cl[-1] > ma5) else (1 if ma5 > ma10 else 0)
    dev = (cl[-1] - ma5) / ma5 * 100
    rsi = calc_rsi(cl)

    # 基因分
    gs = min(10, r60*3) + min(8, total_z//3)
    # 量价分
    vs = t1m
    if vr > 1.2 and chg_pct > 0: vs += 5
    if vr > 1.5 and chg_pct > 2: vs += 3
    # 技术分
    ts = 10 if ma_sc == 2 else (5 if ma_sc == 1 else 0)
    if -3 <= dev <= 1: ts += 6
    if rsi:
        if 35 <= rsi <= 65: ts += 5
        elif rsi > 75: ts -= 5
    # 基因成功率
    gd = STOCK_GENE.get(fc, {})
    ps = 0
    if gd.get('total', 0) >= 10:
        wr = gd['win_rate']
        if wr >= 50: ps = 12
        elif wr >= 40: ps = 9
        elif wr >= 30: ps = 6
        elif wr >= 20: ps = 3

    total = gs + vs + ts + ps
    return {
        'code': fc, 'name': code, 'name_cn': '',
        'price': last['close'], 'change': chg_pct,
        'vol_ratio': round(vr, 2),
        'total_limit': total_z, 'recent60': r60,
        'ma5': round(ma5,2), 'ma10': round(ma10,2), 'ma20': round(ma20,2),
        'ma_score': ma_sc, 'rsi': round(rsi) if rsi else 0,
        't1_match': t1m,
        'gene_score': gs, 'vol_score': vs, 'tech_score': ts, 'pattern_score': ps,
        'total_score': total,
        'zt_price': round(prev['close'] * 1.1 * 100) / 100,
        'sector': '',
    }

# ==================== 微信推送 ====================
def push_wechat(top, hot_names, today_str):
    if not SEND_KEY:
        print("  [微信] 未配置SEND_KEY，跳过推送")
        return
    lines = []
    lines.append(f"【{today_str} 09:25】集合竞价精选 TOP2")
    if hot_names:
        lines.append("⢜ ".join(hot_names[:5]))
    lines.append("")
    for i, r in enumerate(top[:2], 1):
        tag = f"[{r.get('sector','')}]" if r.get('sector') else ""
        gd = STOCK_GENE.get(r['code'], {})
        gs = f" | 基因{gd['win_rate']:.0f}%" if gd.get('total',0) >= 10 else ""
        lhb = ' '.join(r.get('lhb_flags', []))
        lhbs = f" | {lhb}" if lhb else ""
        lines.append(f"── #{i} {r['code']} {r.get('name_cn','')} {tag}──")
        lines.append(f"  涨幅{r['change']:+.1f}% | 评分{r['total_score']}{gs}{lhbs}")
        lines.append(f"  现价{r['price']:.2f} | 涨停目标{r['zt_price']:.2f}")
        lines.append(f"  MA5/10/20: {r['ma5']}/{r['ma10']}/{r['ma20']}")
        lines.append("")
    lines.append("不构成投资建议 | 股市有风险")
    msg = '\n'.join(lines)
    try:
        data = urllib.parse.urlencode({
            'title': f'{today_str} 集合竞价精选 TOP2',
            'desp': msg
        }).encode()
        urllib.request.urlopen(
            urllib.request.Request(f"https://sctapi.ftqq.com/{SEND_KEY}.send",
                data=data, headers={'Content-Type': 'application/x-www-form-urlencoded'}),
            timeout=10)
        print("  [微信] 已推送到手机")
    except Exception as e:
        print(f"  [微信] 推送失败: {e}")

# ==================== 主程序 ====================
def main():
    today = date.today()
    today_str = today.strftime('%m%d')
    weekday = today.weekday()

    print(f"{'='*60}")
    print(f"  集合竞价精选 - {today.isoformat()} 09:25")
    print(f"{'='*60}")

    # 周末跳过
    if weekday >= 5:
        print("  今日周末，无交易")
        return

    # 1) 热门板块
    print(f"\n─── 热门板块 TOP10 ───")
    hot = get_hot_sectors()
    hot_names = []
    if hot:
        for s in hot[:10]:
            print(f"  {s['name']:<18} ({s['change']:+.1f}%)")
        hot_names = [s['name'] for s in hot[:5]]
    else:
        print("  (获取热门板块失败)")
        from obsidian_logger import write_obsidian
        write_obsidian("集合竞价精选", "获取热门板块失败", [], [])
        return

    # 2) 在热门板块中筛选涨幅>=5%的股票
    print(f"\n─── 热门板块内选股 (涨幅>=5%) ───")
    risers = get_stocks_by_sectors(hot, 5.0)
    if not risers:
        print("  ❌ 今日热门板块内无符合条件的股票")
        from obsidian_logger import write_obsidian
        write_obsidian("集合竞价精选", f"热门板块内涨幅>=5%筛选 ({','.join(hot_names[:5])})", [], [])
        return

    # 3) TDX历史评分 + 实时行情覆盖
    print(f"\n─── TDX历史数据评分（叠加实时行情）───")
    tdx_dirs = {
        'sh': os.path.join(TDX_PATH, 'vipdoc', 'sh', 'lday'),
        'sz': os.path.join(TDX_PATH, 'vipdoc', 'sz', 'lday'),
        'bj': os.path.join(TDX_PATH, 'vipdoc', 'bj', 'lday'),
    }
    today_str = date.today().strftime('%Y%m%d')
    scored = []
    for s in risers:
        dp = os.path.join(tdx_dirs.get(s['pfx'], ''), f"{s['pfx']}{s['code']}.day")
        if not os.path.exists(dp): continue
        rec = read_day(dp)
        # 追加今日实时行情合成记录（所有计算用实时价格替代昨日收盘价）
        rec.append({
            'date': today_str,
            'open': s['price'],
            'high': s['price'],
            'low': s['price'],
            'close': s['price'],
            'volume': 0,
        })
        r = score_stock(s['fc'], s['pfx'], s['code'], rec, s['change'])
        if r:
            r['name_cn'] = s['name']
            r['sector'] = s.get('sectors', [''])[0] if s.get('sectors') else ''
            scored.append(r)
    print(f"  评分通过: {len(scored)}/{len(risers)}只 (要求最少2次封停历史)")

    if not scored:
        print("  无候选股！")
        from obsidian_logger import write_obsidian
        write_obsidian("集合竞价精选", f"热门板块内涨幅>=5% + TDX评分 ({','.join(hot_names[:5])})", [], [])
        return

    # 4) 板块标记（股票自带板块信息，直接标记）
    for r in scored:
        if r.get('sector'):
            r['sector'] = f"[热]{r['sector']}"
    scored.sort(key=lambda x: x['total_score'], reverse=True)

    # 5) 龙虎榜
    print(f"\n─── 龙虎榜 ───")
    lhb = get_lhb(5)
    lhb_hit = 0
    for r in scored:
        if r['name'] in lhb:
            ci = lhb[r['name']]
            seats = get_seat(r['name'], ci['date']) if ci['days_ago'] <= 1 else None
            ls, lf = lhb_score(ci, seats)
            r['total_score'] += ls
            r['lhb_flags'] = lf
            r['lhb_score'] = ls
            if lf:
                lhb_hit += 1
                print(f"  {r['code']} {r['name_cn']}: +{ls}分 ({' '.join(lf)})")
    print(f"  命中: {lhb_hit}/{len(scored)}只")

    scored.sort(key=lambda x: x['total_score'], reverse=True)

    # 6) 精选输出（只选热门板块内的）
    print(f"\n{'='*60}")
    print(f"  ★ 集合竞价精选 TOP5")
    print(f"{'='*60}")

    # 所有候选股都在热门板块内（前面已过滤），按评分排序
    final_top = scored[:5]

    for i, r in enumerate(final_top[:5], 1):
        tag = f"[{r['sector']}]" if r['sector'] else ""
        mt = "多头" if r['ma_score'] == 2 else ("偏多" if r['ma_score'] == 1 else "整理")
        gd = STOCK_GENE.get(r['code'], {})
        gs = f" 基因{gd['win_rate']:.0f}%" if gd.get('total',0) >= 10 else ""
        vt = "高度吻合!" if r['t1_match'] == 10 else ("接近" if r['t1_match'] == 5 else "偏差")
        lhb = ' '.join(r.get('lhb_flags', []))
        lhbs = f" 龙虎榜: {lhb}" if lhb else ""

        print(f"\n  #{i} {r['code']} {r['name_cn']} {tag}  评分:{r['total_score']}{gs}")
        print(f"      开盘涨幅:{r['change']:+.1f}% | 现价:{r['price']:.2f}")
        print(f"      均线:[{mt}] MA5/{r['ma5']} MA10/{r['ma10']} MA20/{r['ma20']} | RSI:{r['rsi']}")
        print(f"      量价匹配:{vt} | 量比:{r['vol_ratio']}x")
        print(f"      封停:{r['total_limit']}次(近60天{r['recent60']}次) | 目标:{r['zt_price']:.2f}")
        if lhb: print(f"      {lhbs}")

    # 7) 微信推送（已关闭）
    push_top = scored[:2]
    # push_wechat(push_top, hot_names, today_str)  # 不推送微信

    # 8) 保存结果到桌面
    desktop = r"C:\Users\Administrator\Desktop"
    lines = [f"集合竞价精选 {today_str} 09:25", "="*60, ""]
    if hot:
        lines.append("【热门板块TOP5】")
        lines.extend(f"  {s['name']} ({s['change']:+.1f}%)" for s in hot[:5])
        lines.append("")
    lines.append("【精选TOP2】")
    for i, r in enumerate(push_top, 1):
        tag = f"[{r.get('sector','')}]" if r.get('sector') else ""
        gd = STOCK_GENE.get(r['code'], {})
        gs = f" 基因{gd['win_rate']:.0f}%" if gd.get('total',0) >= 10 else ""
        lines.append(f"{i}. {r['code']} {r['name_cn']} {tag} 评分{r['total_score']}{gs}")
        lines.append(f"   涨幅:{r['change']:+.1f}% 现价:{r['price']:.2f} 目标:{r['zt_price']:.2f}")
        lines.append(f"   MA5/10/20: {r['ma5']}/{r['ma10']}/{r['ma20']}")
        if r.get('lhb_flags'): lines.append(f"   龙虎榜: {' '.join(r['lhb_flags'])}")
        lines.append("")
    lines.append("不构成投资建议 | 股市有风险")
    fp = os.path.join(desktop, f"集合竞价精选_{today_str}.txt")
    with open(fp, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print(f"\n  结果已保存: {fp}")

    # 9) 写入 Obsidian
    from obsidian_logger import write_obsidian
    obs_headers = ["代码", "名称", "价格", "涨跌幅", "评分", "板块", "量比", "备注"]
    obs_rows = []
    for r in push_top:
        mt = "多头" if r['ma_score'] == 2 else ("偏多" if r['ma_score'] == 1 else "整理")
        lhb = ' '.join(r.get('lhb_flags', []))
        note = f"均线{mt}"
        if lhb:
            note += f" | 龙虎榜:{lhb}"
        obs_rows.append([
            r['code'], r['name_cn'],
            f"{r['price']:.2f}", f"{r['change']:+.1f}%",
            str(r['total_score']), r.get('sector', ''),
            f"{r['vol_ratio']:.2f}", note,
        ])
    conds = "先确定热门板块TOP10 → 在热门板块内筛选涨幅>=5%个股 → TDX评分(涨停基因+量价+技术) + 龙虎榜加分"
    write_obsidian("集合竞价精选", conds, obs_headers, obs_rows)

    # 写入信号档案
    from signal_archive import save_signals
    sig_list = [{
        'code': r['code'],
        'price': f"{r['price']:.2f}",
        'sector': r.get('sector', ''),
        'score': str(r['total_score']),
        'lhb_flags': ' '.join(r.get('lhb_flags', [])),
        'extra': r['name_cn'],
    } for r in push_top]
    save_signals("集合竞价精选", sig_list)

    print(f"{'='*60}")

if __name__ == '__main__':
    main()
