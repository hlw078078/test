# -*- coding: utf-8 -*-
import urllib.request, json, sys

urls = [
    # 老版东财API
    "http://nufm.dfcfw.com/EM_Finance2014NumericApplication/JS.aspx?type=CT&cmd=C._BKGN&sty=DCRRBK&st=(ChangePercent)&sr=-1&p=1&ps=500&token=7bc05d0d4c3c22ef9fca8c2a912d779c",
    # 新浪行业板块
    "http://vip.stock.finance.sina.com.cn/q/go.php/vIndustryRank/kind/sshy.phtml",
    # 腾讯行业
    "http://qt.gtimg.cn/q=rank_hy_000001",
    # 东财另一个接口
    "http://datacenter.eastmoney.com/api/v1/get?reportName=RPT_BOARD_INDUSTRY_DAILY&type=1&pageNumber=1&pageSize=20",
    # 试试东财移动版
    "http://m.quote.eastmoney.com/api/quote/v1/get?SecurityList=1.000001&Type=secid",
]

for u in urls:
    try:
        req = urllib.request.Request(u, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        })
        resp = urllib.request.urlopen(req, timeout=10)
        d = resp.read()[:500]
        print(f"OK: {u[:60]} -> {resp.status}")
        print(f"  data: {d[:200]}")
    except Exception as e:
        err = str(e)[:80].replace('\n', ' ')
        print(f"FAIL: {u[:60]} -> {type(e).__name__}: {err}")
    sys.stdout.flush()
    print()
