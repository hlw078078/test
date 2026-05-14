# -*- coding: utf-8 -*-
"""
每日09:25 热门板块+热门股扫描
找出今日热门概念板块和对应的热门股票
"""
import sys, os, urllib.request, urllib.parse
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from daily_stock_pick import (
    scan_all_a_shares, fetch_hot_sectors, map_sector_to_theme,
    fetch_market_cap, STOCK_GENE, SECTOR_MAP
)

today = date.today().isoformat()
print("=" * 60)
print("  早盘热门扫描 - %s 09:25" % today)
print("=" * 60)

# 1. 热门板块
print("\n  --- 热门概念板块 Top 10 ---")
hot_sectors_data = fetch_hot_sectors()
hot_themes = {}
if hot_sectors_data:
    hot_sectors_data = hot_sectors_data[:10]
    for i, s in enumerate(hot_sectors_data, 1):
        theme = map_sector_to_theme(s['name'])
        if theme:
            hot_themes[theme] = hot_themes.get(theme, 0) + 1
        print("  %d. %s %+.1f%%" % (i, s['name'], s['change']))
else:
    print("  (热门板块获取失败)")

# 2. 全市场扫描
print("\n  --- 全市场扫描 ---")
all_scored = scan_all_a_shares()
if not all_scored:
    print("  扫描失败")
    sys.exit(1)

print("  扫描完成: %d只" % len(all_scored))

# 3. 标记板块加分
for r in all_scored:
    raw = r['name'][:6]
    if raw in SECTOR_MAP:
        r['sector'] = SECTOR_MAP[raw]
    else:
        r['sector'] = ''
    if r['sector'] in hot_themes:
        r['total_score'] += 5

# 4. 排序取热门股
all_scored.sort(key=lambda x: x['total_score'], reverse=True)
top_stocks = all_scored[:15]

print("\n  --- 热门股 Top 15 ---")
for i, r in enumerate(top_stocks, 1):
    theme_flag = "[热]" if r['sector'] in hot_themes else " "
    print("  %2d. %s %s 评分%2d  %.2f %+.1f%%" % (i, r['code'], theme_flag, r['total_score'], r['price'], r['change']))

# 5. 微信推送
try:
    msg_lines = ["早盘热门板块+热门股 (%s)" % today, ""]
    msg_lines.append("[热] 热门板块 Top 5:")
    if hot_sectors_data:
        for i, s in enumerate(hot_sectors_data[:5], 1):
            msg_lines.append("  %d. %s %+.1f%%" % (i, s['name'], s['change']))
    else:
        msg_lines.append("  (获取失败)")
    msg_lines.append("")
    msg_lines.append("[star] 热门股 Top 5:")
    for i, r in enumerate(top_stocks[:5], 1):
        theme_flag = " [热]" if r['sector'] in hot_themes else ""
        msg_lines.append("  %d. %s 评分%d  %.2f %+.1f%%%s" % (i, r['code'], r['total_score'], r['price'], r['change'], theme_flag))
    msg = '\n'.join(msg_lines)
    send_key = "SCT345585TT8MyPBwj7FymtqfjUlPF7rZJ"
    url = "https://sctapi.ftqq.com/%s.send" % send_key
    data = urllib.parse.urlencode({'title': "早盘热门扫描 %s" % today, 'desp': msg}).encode()
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/x-www-form-urlencoded'})
    urllib.request.urlopen(req, timeout=10)
    print("\n  [OK] 微信推送成功")
except Exception as e:
    print("\n  [X] 微信推送失败: %s" % e)

print("\n  [OK] 早盘扫描完毕")
