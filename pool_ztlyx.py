# -*- coding: utf-8 -*-
"""
池1: 涨停十字星买入
策略逻辑（T0→T1→T3链式）：
  T0 = 涨停日成交量 → T1 = 之后某天量≈T0±5% → T3 = 今天量≈T1±5%
  今天收十字星(实体≤0.3%+上下影线) + 收盘价在MA5上方 → 评分排序推荐
"""
import sys, os, struct, json, urllib.request, urllib.parse
from datetime import datetime, date, timedelta
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

try:
    import akshare as ak
    _HAVE_AK = True
except ImportError:
    _HAVE_AK = False

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from daily_stock_pick import (
    read_day_file, fetch_market_cap_fast,
    fetch_hot_sectors, map_sector_to_theme,
    fetch_longhubang_data, get_seat_detail, calc_longhubang_score,
    STOCK_GENE, SECTOR_MAP, TDX_PATH, SEND_KEY,
)

POOL_NAME = "涨停十字星买入"
VOL_TOLERANCE = 0.05  # 成交量允许偏差 ±5% (T0→T1→T3链式)
LOOKBACK_DAYS = 15    # 往前找涨停的天数（近15日内）


def read_pool_blk():
    """从本池子板块文件读取股票列表（只读本池~100只，不扫全市场5000只）"""
    blk_dir = os.path.join(TDX_PATH, "T0002", "blocknew")
    candidates = []
    for fn in ('涨停十字星买入.blk', 'ZTLYXMR.blk'):
        path = os.path.join(blk_dir, fn)
        if not os.path.exists(path):
            continue
        try:
            with open(path, 'r', encoding='gbk') as f:
                for line in f:
                    line = line.strip()
                    if len(line) >= 7:
                        market = line[0]
                        code_6d = line[1:7]
                        prefix = 'sh' if market == '1' else ('sz' if market == '0' else 'bj')
                        candidates.append((f"{prefix}.{code_6d}", prefix, code_6d))
            if candidates:
                print(f"  板块文件 {fn}: {len(candidates)}只")
                break
        except Exception:
            continue
    return candidates


def calc_rsi(prices, n=14):
    if len(prices) < n + 1:
        return None
    g = l = 0
    for i in range(-n, 0):
        d = prices[i] - prices[i-1]
        if d > 0: g += d
        else: l -= d
    ag, al = g / n, l / n
    return 100 if al == 0 else 100 - 100 / (1 + ag / al)


def main():
    today = date.today()
    today_str = today.isoformat()
    print("=" * 60)
    print("  池1: %s - %s" % (POOL_NAME, today_str))
    print("=" * 60)

    if not _HAVE_AK:
        print("  akshare 未安装")
        return

    # ── 1. 获取全市场实时行情（今天的量和涨跌）──
    print("\n[1/5] 获取实时行情...")
    _USE_SINA = False
    spot = None
    try:
        spot = ak.stock_zh_a_spot_em()
    except Exception as e:
        print("  东方EM接口失败: %s，尝试新浪接口..." % e)
        try:
            spot = ak.stock_zh_a_spot()
            _USE_SINA = True
        except Exception as e2:
            print("  新浪接口也失败: %s" % e2)
            return
    # 转dict方便查询: {6位代码: {price, volume, change, ...}}
    spot_map = {}
    for _, row in spot.iterrows():
        raw_code = str(row.get('代码', ''))
        if not raw_code:
            continue
        # 处理不同API的代码格式: EM返回"600519", 新浪返回"sh600519"
        if _USE_SINA:
            if raw_code.startswith('bj'):
                continue  # 过滤北交所
            if len(raw_code) >= 6:
                code_6d = raw_code[-6:]
            else:
                continue
        else:
            code_6d = raw_code
            if len(code_6d) != 6:
                continue
        nm = str(row.get('名称', ''))
        if 'ST' in nm or '*ST' in nm:
            continue
        price = float(row.get('最新价', 0) or 0)
        if price < 5:
            continue
        chg = float(row.get('涨跌幅', 0) or 0)
        high = float(row.get('最高', 0) or 0)
        low = float(row.get('最低', 0) or 0)
        if _USE_SINA:
            open_p = float(row.get('今开', 0) or 0)
        else:
            open_p = float(row.get('开盘', 0) or 0)
        volume = float(row.get('成交量', 0) or 0)  # 手
        if _USE_SINA:
            # 新浪无流通市值字段，跳过市值过滤
            mv = 0
        else:
            mv = float(row.get('流通市值', 0) or 0)
            if 0 < mv < 5_000_000_000 or mv > 20_000_000_000:
                continue  # 50~200亿
        # 判断今日阴阳: 有开盘价时 close vs open
        is_yang = None
        if open_p > 0 and price > 0:
            is_yang = price >= open_p  # 阳线(含平盘)
        spot_map[code_6d] = {
            'price': price, 'change': chg, 'volume': volume,
            'high': high, 'low': low, 'open': open_p,
            'is_yang': is_yang, 'mv': mv / 1e8, 'name': nm,
        }
    mv_tag = "新浪源无市值过滤" if _USE_SINA else "市值50~200亿"
    print("  候选: %d只 (排除ST/低价/%s)" % (len(spot_map), mv_tag))

    # ── 2. 读取本池子板块文件（不扫全市场）──
    print("\n[2/5] 读取池子股票列表...")
    pool_codes = read_pool_blk()
    if not pool_codes:
        print("  池内无股票，跳过扫描")
        return
    print("  共 %d只" % len(pool_codes))

    # ── 3. 逐只检查 ──
    print("\n[3/5] 扫描涨停十字星买入条件...")
    matches = []
    total = len(pool_codes)
    last_report = 0

    for i, (full_code, prefix, code_6d) in enumerate(pool_codes, 1):
        # 检查实时行情中是否有这只股
        spot_info = spot_map.get(code_6d)
        if not spot_info:
            continue
        # 今天必须是十字星(实体≤0.3% + 上下影线)
        if spot_info['open'] <= 0 or spot_info['price'] <= 0:
            continue
        body = abs(spot_info['price'] - spot_info['open']) / spot_info['open']
        if body > 0.003:  # 实体>0.3%不是十字星
            continue
        if spot_info['high'] <= max(spot_info['open'], spot_info['price']):  # 无上影线
            continue
        if spot_info['low'] >= min(spot_info['open'], spot_info['price']):  # 无下影线
            continue

        # 读取TDX历史数据
        if prefix == 'sh':
            fpath = os.path.join(TDX_PATH, "vipdoc", "sh", "lday", "sh%s.day" % code_6d)
        elif prefix == 'sz':
            fpath = os.path.join(TDX_PATH, "vipdoc", "sz", "lday", "sz%s.day" % code_6d)
        else:
            continue
        if not os.path.exists(fpath):
            continue

        records = read_day_file(fpath)
        if len(records) < 20:
            continue

        # MA5上方检查
        cl_prices = [r['close'] for r in records]
        ma5_chk = sum(cl_prices[-5:]) / 5
        if spot_info['price'] <= ma5_chk:
            continue

        # 检查最近一条日期的成交量是否是今天的
        # TDX .day文件可能最新到昨天，用实时数据代替今天的量
        today_vol = spot_info['volume']  # 今天实时成交量(手)

        # 在历史数据中找涨停日(T0)
        for idx in range(max(1, len(records) - LOOKBACK_DAYS), len(records)):
            prev_close = records[idx - 1]['close']
            if prev_close <= 0:
                continue
            pct = (records[idx]['close'] - prev_close) / prev_close * 100
            code_prefix = code_6d[:2]
            is_cyb = code_prefix in ('30', '68')
            limit_pct = 19.5 if is_cyb else 9.3
            if pct < limit_pct:
                continue
            # 封死涨停检查
            if records[idx]['high'] > 0 and abs(records[idx]['close'] - records[idx]['high']) / records[idx]['high'] > 0.001:
                continue

            t0_vol = records[idx]['volume']  # T0成交量(手)
            if t0_vol <= 0:
                continue

            # Step 1: 找T1 — T0之后某天成交量≈T0成交量±5%
            t1_vol = None
            t1_idx = None
            for j in range(idx + 1, len(records)):
                v = records[j]['volume']
                if v > 0 and 1 - VOL_TOLERANCE <= v / t0_vol <= 1 + VOL_TOLERANCE:
                    t1_vol = v
                    t1_idx = j
                    break

            if t1_vol is None:
                continue  # 没找到T1，此T0不成立

            # Step 2: T3=今天，今天成交量 ≈ T1成交量 ±5%
            vol_ratio = today_vol / t1_vol
            if 1 - VOL_TOLERANCE <= vol_ratio <= 1 + VOL_TOLERANCE:
                # 命中!
                cl = [r['close'] for r in records]
                ma5 = sum(cl[-5:]) / 5
                ma10 = sum(cl[-10:]) / 10
                ma20 = sum(cl[-20:]) / 20
                rsi = calc_rsi(cl)
                ma_score = 2 if (ma5 > ma10 > ma20 and cl[-1] > ma5) else (1 if ma5 > ma10 else 0)

                matches.append({
                    'code': full_code,
                    'name': code_6d,
                    'name_cn': spot_info['name'],
                    'price': spot_info['price'],
                    'change': spot_info['change'],
                    'today_vol': today_vol,
                    't0_vol': t0_vol,
                    't1_vol': t1_vol,
                    'vol_ratio': vol_ratio,
                    't0_date': records[idx]['date'],
                    't1_date': records[t1_idx]['date'],
                    'ma5': round(ma5, 2),
                    'ma10': round(ma10, 2),
                    'ma20': round(ma20, 2),
                    'ma_score': ma_score,
                    'rsi': round(rsi) if rsi else 0,
                    'mv': spot_info['mv'],
                    'zt_price': round(spot_info['price'] * 1.1 * 100) / 100,
                })
                break  # 这只股票已匹配，不再找其他T0

        if i - last_report >= 200:
            print("  进度: %d/%d  已匹配%d只" % (i, total, len(matches)))
            last_report = i

    print("  匹配结果: %d只" % len(matches))

    if not matches:
        print("\n  无符合条件股票")
        return

    # ── 4. 评分排序 ──
    print("\n[4/5] 评分排序...")
    for r in matches:
        score = 0
        # 均线多头加分
        if r['ma_score'] == 2:
            score += 15
        elif r['ma_score'] == 1:
            score += 8
        # RSI适中加分
        if r['rsi'] and 35 <= r['rsi'] <= 65:
            score += 8
        # 今日涨幅适中
        if 0 < r['change'] <= 5:
            score += 10
        elif r['change'] > 7:
            score -= 5
        # 个人基因
        gene = STOCK_GENE.get(r['code'], {})
        gt = gene.get('total', 0)
        wr = gene.get('win_rate', 0)
        if gt >= 10:
            if wr >= 50: score += 12
            elif wr >= 40: score += 8
            elif wr >= 30: score += 5
        # 市值适中
        if 60 <= r['mv'] <= 150:
            score += 5
        r['score'] = score

    matches.sort(key=lambda x: x['score'], reverse=True)
    best = matches[0]

    # ── 5. 龙虎榜 ──
    lhb_data = fetch_longhubang_data(lookback_days=5)
    if lhb_data and best['name'] in lhb_data:
        ci = lhb_data[best['name']]
        seats = None
        if ci['days_ago'] <= 1:
            try:
                seats = get_seat_detail(best['name'], ci['date'])
            except:
                pass
        ls, lf = calc_longhubang_score(ci, seats)
        best['score'] += ls
        best['lhb_flags'] = lf

    # ── 6. 输出结果 ──
    print("\n" + "=" * 60)
    print("  >> 推荐: %s %s (评分:%d)" % (best['code'], best.get('name_cn', ''), best['score']))
    print("    策略条件: 十字星 + T0→T1→T3链式 量比(%.2f倍) ±%d%%" % (best['vol_ratio'], VOL_TOLERANCE * 100))
    print("    现价:%.2f  今日涨幅:%+.1f%%" % (best['price'], best['change']))
    print("    今日量(T3):%d  T1量:%d  T0量:%d" % (best['today_vol'], best['t1_vol'], best['t0_vol']))
    print("    T0日期:%s  T1日期:%s  市值:%.1f亿" % (best['t0_date'], best.get('t1_date', '?'), best['mv']))
    print("    均线:MA5/%.2f MA10/%.2f MA20/%.2f" % (best['ma5'], best['ma10'], best['ma20']))
    print("    RSI:%d" % best['rsi'])
    lhb_str = ' '.join(best.get('lhb_flags', []))
    if lhb_str:
        print("    龙虎榜: %s" % lhb_str)
    gene = STOCK_GENE.get(best['code'], {})
    wr = gene.get('win_rate', 0)
    gt = gene.get('total', 0)
    if gt >= 5:
        print("    个人模式胜率: %.0f%% (%d次)" % (wr, gt))

    # ── 7. 微信推送 ──
    try:
        title = "[池1] %s 推荐 %s" % (POOL_NAME, today_str)
        msg = "%s\n\n" % POOL_NAME
        gene_str = " [基因%.0f%%/%d次]" % (wr, gt) if gt >= 5 else ""
        dragon = ""
        if best.get('lhb_flags'):
            dragon = " [Dragon]%s" % ' '.join(best['lhb_flags'])
        msg += "  %s %s 评分%d 现价%.2f 涨%+.1f%%%s%s\n" % (
            best['code'], best.get('name_cn', ''), best['score'],
            best['price'], best['change'], gene_str, dragon)
        msg += "  条件:十字星 T0→T1→T3链式 量比%.2f(±%d%%)" % (best['vol_ratio'], VOL_TOLERANCE * 100)
        msg += "  目标%.2f" % best['zt_price']
        data = urllib.parse.urlencode({'title': title, 'desp': msg}).encode()
        req = urllib.request.Request(
            "https://sctapi.ftqq.com/%s.send" % SEND_KEY,
            data=data, headers={'Content-Type': 'application/x-www-form-urlencoded'})
        urllib.request.urlopen(req, timeout=10)
        print("  [OK] 微信推送成功")
    except Exception as e:
        print("  [X] 微信推送失败: %s" % e)

    # ── 8. 写入通达信板块 ──
    try:
        blk_dir = os.path.join(TDX_PATH, "T0002", "blocknew")
        lines = []
        for r in matches:
            mk = '1' if r['name'].startswith('6') else '0'
            lines.append("%s%s" % (mk, r['name']))
        content = '\r\n'.join(lines)
        for fn in ('ZTLYXMR.blk', '涨停十字星买入.blk'):
            with open(os.path.join(blk_dir, fn), 'w', encoding='gbk') as f:
                f.write(content)
        print("  [TDX] 涨停十字星买入.blk / ZTLYXMR.blk 已更新 (%d只)" % len(matches))
    except Exception as e:
        print("  [TDX] 写入失败: %s" % e)

    print("=" * 60)


if __name__ == '__main__':
    main()
