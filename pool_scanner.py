# -*- coding: utf-8 -*-
"""
三个股票池专用选股 - 每天14:40自动执行
每个池子独立扫描，各推荐1只最优
"""
import sys, os, json, struct, urllib.request, urllib.parse
from datetime import date, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from daily_stock_pick import (
    read_day_file, get_self_select_stocks, scan_all_a_shares,
    fetch_hot_sectors, map_sector_to_theme, fetch_market_cap,
    fetch_longhubang_data, get_seat_detail, calc_longhubang_score,
    STOCK_GENE, SECTOR_MAP, TDX_PATH
)

POOLS = {
    "涨停量阴线买入": "ZTLYXMR.blk",
    "涨停量阳K线买入": "ZTLYKXMR.blk",
    "涨停前日量阴线买入": "ZTQRYXM.blk",
}

def read_pool_stocks(blk_filename):
    fpath = os.path.join(TDX_PATH, "T0002", "blocknew", blk_filename)
    if not os.path.exists(fpath):
        for name in POOLS.values():
            if name != blk_filename:
                fp = os.path.join(TDX_PATH, "T0002", "blocknew", name)
                if os.path.exists(fp):
                    fpath = fp
                    break
    codes = []
    try:
        with open(fpath, 'rb') as f:
            text = f.read().decode('gbk', errors='ignore')
        for line in text.splitlines():
            line = line.strip()
            if len(line) >= 7:
                market = line[0]
                code = line[1:7]
                prefix = 'sh' if market == '1' else ('sz' if market == '0' else 'bj')
                codes.append(f"{prefix}.{code}")
    except:
        pass
    return codes

def main():
    today = date.today().isoformat()
    print("=" * 70)
    print("  三个股票池专用选股 - %s 14:40" % today)
    print("=" * 70)

    print("\n  --- 热点板块 ---")
    hot_sectors_data = fetch_hot_sectors()
    hot_themes = {}
    if hot_sectors_data:
        for s in hot_sectors_data:
            theme = map_sector_to_theme(s['name'])
            if theme:
                hot_themes[theme] = hot_themes.get(theme, 0) + 1
                print("    %s: %+.1f%% -> %s" % (s['name'], s['change'], theme))
    else:
        print("    (热点获取失败)")

    print("\n  --- 龙虎榜数据 ---")
    lhb_data = fetch_longhubang_data(lookback_days=5)
    if lhb_data:
        print("    获取到%d只龙虎榜股票" % len(lhb_data))
    else:
        print("    (龙虎榜获取失败)")

    all_pool_results = {}
    all_scored = scan_all_a_shares()
    if not all_scored:
        print("全市场扫描失败")
        return

    for pool_name, blk_file in POOLS.items():
        print("\n%s" % ('='*70))
        print("  == 池: %s ==" % pool_name)
        print("%s" % ('='*70))

        pool_codes = read_pool_stocks(blk_file)
        print("  股票数量: %d只" % len(pool_codes))

        if not pool_codes:
            print("  池子为空，跳过")
            continue

        code6_set = set(c.split('.')[1] for c in pool_codes)
        pool_stocks = [s for s in all_scored if s['name'] in code6_set]
        if not pool_stocks:
            print("  池内无匹配股票")
            continue

        print("  匹配到 %d只" % len(pool_stocks))

        for r in pool_stocks:
            raw = r['name'][:6]
            if raw in SECTOR_MAP:
                r['sector'] = SECTOR_MAP[raw]
                r['total_score'] += 5
            else:
                r['sector'] = ''
            if r['sector'] in hot_themes:
                r['total_score'] += 4
                r['sector'] = "[热]%s" % r['sector']

        if lhb_data:
            for r in pool_stocks:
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
                    r['lhb_flags'] = lhb_flags

        mv_map = fetch_market_cap(pool_stocks, max_candidates=100)
        filtered = []
        for r in pool_stocks:
            code_6d = r['name']
            mv = mv_map.get(code_6d, 0)
            if mv == 0:
                continue
            if mv < 50 or mv > 200:
                continue
            r['market_cap'] = round(mv, 1)
            filtered.append(r)

        if not filtered:
            print("  市值过滤后为空，使用原池股票")
            filtered = pool_stocks[:10]

        filtered.sort(key=lambda x: x['total_score'], reverse=True)
        best = filtered[0] if filtered else None

        if best:
            lhb_str = ' '.join(best.get('lhb_flags', []))
            print("\n  >> 推荐: %s (评分:%d)" % (best['code'], best['total_score']))
            print("    现价:%.2f  涨幅:%+.1f%%" % (best['price'], best['change']))
            print("    涨停目标:%.2f  MA20:%.2f" % (best['zt_price'], best['ma20']))
            if lhb_str:
                print("    龙虎榜: %s" % lhb_str)

            gene = STOCK_GENE.get(best['code'], {})
            wr = gene.get('win_rate', 0)
            gt = gene.get('total', 0)
            if gt >= 5:
                print("    个人模式胜率: %.0f%% (%d次)" % (wr, gt))

            all_pool_results[pool_name] = best

    print("\n%s" % ('='*70))
    print("  今日三个池子推荐汇总")
    print("%s" % ('='*70))
    for pool_name, r in all_pool_results.items():
        gene = STOCK_GENE.get(r['code'], {})
        wr = gene.get('win_rate', 0)
        gt = gene.get('total', 0)
        gene_str = " [基因%.0f%%/%d次]" % (wr, gt) if gt >= 5 else ""
        lhb_str = ' '.join(r.get('lhb_flags', []))
        dragon = " [Dragon]%s" % lhb_str if lhb_str else ""
        print("  [%s] %s 评分%d 现价%.2f%s%s" % (pool_name, r['code'], r['total_score'], r['price'], gene_str, dragon))

    for r in all_scored:
        if r['name'] == '603177':
            profit = (r['price'] / 11.82 - 1) * 100
            print("\n  [hold] 603177 德创环保 现价%.2f 涨幅%+.1f%%" % (r['price'], r['change']))
            print("         成本11.82, 浮盈%+.1f%%" % profit)
            break

    # HTML输出
    html_lines = []
    html_lines.append("""<!DOCTYPE html><html lang="zh-CN"><head>
<meta charset="UTF-8"><title>三个股票池推荐 %s</title>
<style>
body { font-family: system-ui, sans-serif; background: #0a0e1a; color: #c8d6e5; padding: 20px; }
h1 { color: #48dbfb; font-size: 18px; margin-bottom: 20px; }
.pool { background: #141a2b; border-radius: 12px; padding: 16px; margin-bottom: 16px; border: 1px solid #1e2740; }
.pool-title { color: #ff9ff3; font-size: 15px; font-weight: bold; margin-bottom: 10px; }
.rec { background: #0f1524; border-radius: 8px; padding: 12px; }
.code { color: #ff6b6b; font-size: 18px; font-weight: bold; }
.price { color: #48dbfb; }
.up { color: #ff6b6b; }
.down { color: #48dbfb; }
.score { color: #feca57; }
.gene { color: #a29bfe; }
.tag { display: inline-block; background: #1e2740; padding: 2px 8px; border-radius: 4px; font-size: 12px; margin-top: 4px; }
.footer { margin-top: 20px; font-size: 12px; color: #576574; text-align: center; }
</style></head><body>
<h1>[stock] 三个股票池推荐 (%s 14:40)</h1>""" % (today, today))

    for pool_name, r in all_pool_results.items():
        gene = STOCK_GENE.get(r['code'], {})
        wr = gene.get('win_rate', 0)
        gt = gene.get('total', 0)
        gene_str = " [基因 %.0f%% %d次]" % (wr, gt) if gt >= 5 else ""
        lhb_flags = r.get('lhb_flags', [])
        lhb_str = ' '.join(lhb_flags)
        lhb_html = "<div class='tag' style='color:#feca57;'>[Dragon] %s</div>" % lhb_str if lhb_str else ""
        up_target = (r['zt_price'] / r['price'] - 1) * 100
        html_lines.append("""
<div class="pool">
  <div class="pool-title">[chart] %s</div>
  <div class="rec">
    <div><span class="code">%s</span> <span class="score">评分 %d</span>%s</div>
    <div style="margin-top:6px;font-size:14px;">
      现价 <span class="price">%.2f</span>
      涨幅 <span class="%s">%+.1f%%%%</span>
      涨停目标 <span class="up">%.2f (+%.1f%%%%)</span>
    </div>
    <div style="font-size:12px;color:#576574;margin-top:4px;">MA20支撑 %.2f | 量比 %.1fx</div>
    %s
  </div>
</div>""" % (pool_name, r['code'], r['total_score'], gene_str,
            r['price'], 'up' if r['change']>0 else 'down', r['change'],
            r['zt_price'], up_target, r['ma20'], r['vol_ratio'], lhb_html))

    # 德创环保
    for r in all_scored:
        if r['name'] == '603177':
            profit = (r['price'] / 11.82 - 1) * 100
            html_lines.append("""
<div class="pool" style="border-color:#ff6b6b;">
  <div class="pool-title">[briefcase] 持仓监控 603177 德创环保</div>
  <div>现价 %.2f | 成本 11.82 | 浮盈 <span class="%s">%+.1f%%%%</span> | 涨幅 %+.1f%%%%</div>
</div>""" % (r['price'], 'up' if profit>0 else 'down', profit, r['change']))
            break

    html_lines.append("""<div class="footer">[warning] 不构成投资建议 股市有风险</div>
</body></html>""")

    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    html_path = os.path.join(desktop, "选股方案_三个池_%s.html" % date.today().strftime('%m%d'))
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(html_lines))
    print("\n  [OK] HTML报告已生成: %s" % html_path)

    # 微信推送
    try:
        send_key = "SCT345585TT8MyPBwj7FymtqfjUlPF7rZJ"
        title = "三个股票池推荐 %s" % today
        lines = ["三个股票池推荐 (%s)" % today, ""]
        for pool_name, r in all_pool_results.items():
            gene = STOCK_GENE.get(r['code'], {})
            wr = gene.get('win_rate', 0)
            gt = gene.get('total', 0)
            gene_str = " [基因%.0f%%/%d次]" % (wr, gt) if gt >= 5 else ""
            dragon = ""
            lhb_flags = r.get('lhb_flags', [])
            if lhb_flags:
                dragon = " [Dragon]%s" % ' '.join(lhb_flags)
            lines.append("")
            lines.append("[chart] %s" % pool_name)
            lines.append("  %s 评分%d 现价%.2f 涨%+.1f%%%s%s" % (r['code'], r['total_score'], r['price'], r['change'], gene_str, dragon))
            lines.append("  目标%.2f 止损%.3f" % (r['zt_price'], r['ma20']-0.2))
        for r in all_scored:
            if r['name'] == '603177':
                profit = (r['price'] / 11.82 - 1) * 100
                lines.append("")
                lines.append("[hold] 德创环保: %.2f 浮盈%+.1f%%" % (r['price'], profit))
                break
        msg = '\n'.join(lines)
        url = "https://sctapi.ftqq.com/%s.send" % send_key
        data = urllib.parse.urlencode({'title': title, 'desp': msg}).encode()
        req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/x-www-form-urlencoded'})
        urllib.request.urlopen(req, timeout=10)
        print("  [OK] 微信推送成功")
    except Exception as e:
        print("  [X] 微信推送失败: %s" % e)

    if all_pool_results:
        print("\n  [OK] 任务完成！请在桌面查看选股方案_三个池_*.html")

if __name__ == '__main__':
    main()

