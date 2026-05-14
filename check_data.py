# -*- coding: utf-8 -*-
import json

fpath = r'C:\Users\Administrator\sector_analysis\sector_leaders.json'
try:
    with open(fpath, encoding='utf-8') as f:
        d = json.load(f)
    print(f'已有数据: {len(d)}个板块')
    for sector, info in d.items():
        cnt = info.get('stock_count', 0)
        leaders = info.get('leaders', [])
        print(f'  {sector}: {cnt}只股票')
        for l in leaders:
            code = l.get('code', '?')
            limits = l.get('total_limits', 0)
            mv = l.get('market_cap', 0)
            price = l.get('price', 0)
            print(f'    {code} 涨停{limits}次 市值{mv:.0f}亿 现价{price:.2f}')
except Exception as e:
    print(f'无已有数据: {e}')
