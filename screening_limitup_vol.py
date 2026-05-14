# -*- coding: utf-8 -*-
"""
十日内有涨停+放量 -> 未破涨停日开盘价 -> 现缩量至涨停日一半
"""
import os, sys, struct
from datetime import datetime, date, timedelta

TDX_PATH = r"C:\new_tdx"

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

def is_valid_a_share(prefix, code):
    if prefix == 'sh':
        return code[:3] in ('600','601','603','605','688','689')
    elif prefix == 'sz':
        return code[:3] in ('000','001','002','003','300','301')
    elif prefix == 'bj':
        return code[0] == '8' and code[1] not in ('8','9')
    return False

def get_all_stock_codes():
    base_dirs = [
        (os.path.join(TDX_PATH, "vipdoc", "sh", "lday"), "sh"),
        (os.path.join(TDX_PATH, "vipdoc", "sz", "lday"), "sz"),
        (os.path.join(TDX_PATH, "vipdoc", "bj", "lday"), "bj"),
    ]
    all_codes = []
    for lday_dir, prefix in base_dirs:
        if not os.path.exists(lday_dir): continue
        for fname in os.listdir(lday_dir):
            if not fname.endswith('.day'): continue
            code = fname.replace('.day', '').replace(prefix, '')
            if len(code) == 6 and code.isdigit() and is_valid_a_share(prefix, code):
                all_codes.append((f"{prefix}.{code}", prefix, code))
    return all_codes

def generate_html(results):
    html = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>涨停放量缩量回调筛选</title>
<style>
body{font-family:"Microsoft YaHei",sans-serif;background:#1a1a2e;color:#fff;padding:15px;margin:0;}
h1{text-align:center;color:#ff6b6b;font-size:20px;}
.sub{text-align:center;color:#aaa;font-size:13px;margin-bottom:15px;}
table{width:100%;border-collapse:collapse;font-size:13px;}
th{background:#0f3460;color:#ff6b6b;padding:8px 6px;position:sticky;top:0;z-index:1;}
td{padding:6px;text-align:center;border-bottom:1px solid #16213e;}
tr:nth-child(even){background:#16213e;}
tr:hover{background:#1a3a5e;}
.price{color:#fff;font-weight:bold;}
.up{color:#ff6b6b;}
.down{color:#6ab04c;}
.ok{color:#6ab04c;font-weight:bold;}
.warn{color:#f9ca24;}
.shrink{color:#ff6b6b;font-weight:bold;}
.vol-high{color:#f9ca24;}
.footer{text-align:center;color:#555;font-size:11px;margin-top:15px;}
</style></head><body>
<h1>涨停放量 -> 缩量回调 -> 未破开盘价</h1>
<p class="sub">""" + str(len(results)) + """只符合条件 | 按缩量程度排序</p>
<table><thead><tr>
<th>#</th><th>代码</th><th>现价</th><th>涨停日</th><th>天数</th><th>涨停开盘</th><th>涨停收盘</th>
<th>涨停量(手)</th><th>放量倍</th><th>T-1量(手)</th><th>现量(手)</th><th>缩量至</th><th>现/T-1</th><th>涨跌幅</th><th>状态</th>
</tr></thead><tbody>
"""
    for i, r in enumerate(results, 1):
        flag = "<span class='ok'>OK</span>" if r['price'] >= r['zt_open'] else "<span class='warn'>跌破开盘</span>"
        color = "up" if r['chg_since_limit'] >= 0 else "down"
        html += f"<tr><td>{i}</td><td>{r['code']}</td>"
        html += f"<td class='price'>{r['price']:.2f}</td>"
        html += f"<td>{r['zt_date'][:4]}-{r['zt_date'][4:6]}-{r['zt_date'][6:8]}</td>"
        html += f"<td>{r['days_since']}</td>"
        html += f"<td>{r['zt_open']:.2f}</td><td>{r['zt_close']:.2f}</td>"
        html += f"<td>{r['zt_vol']//100:,}</td>"
        html += f"<td class='vol-high'>{r['avg20_vol_ratio']:.1f}x</td>"
        html += f"<td>{r['zt_prev_vol']//100:,}</td>"
        html += f"<td>{r['cur_vol']//100:,}</td>"
        html += f"<td class='shrink'>{r['vol_shrink']*100:.1f}%</td>"
        # 现量/T-1量比，接近1.0标红
        vp = r['vol_vs_prev']
        vp_str = f"{vp:.2f}"
        if 0.8 <= vp <= 1.2:
            vp_str = f"<b style='color:#ff6b6b'>{vp:.2f}</b>"
        html += f"<td>{vp_str}</td>"
        html += f"<td class='{color}'>{r['chg_since_limit']:+.1f}%</td>"
        html += f"<td>{flag}</td></tr>\n"

    html += """</tbody></table>
<div class="footer">数据来源：通达信本地数据</div>
</body></html>"""
    return html

def main():
    all_codes = get_all_stock_codes()
    print(f"全市场: {len(all_codes)}只股票")

    results = []
    total = len(all_codes)

    for i, (full_code, prefix, code) in enumerate(all_codes, 1):
        if prefix == 'sh':
            fpath = os.path.join(TDX_PATH, "vipdoc", "sh", "lday", f"sh{code}.day")
        elif prefix == 'sz':
            fpath = os.path.join(TDX_PATH, "vipdoc", "sz", "lday", f"sz{code}.day")
        else:
            fpath = os.path.join(TDX_PATH, "vipdoc", "bj", "lday", f"bj{code}.day")

        records = read_day_file(fpath)
        if len(records) < 30:
            continue

        is_cyb = code[:2] in ('30', '68')
        zt_threshold = 19.0 if is_cyb else 9.3

        limit_up_indices = []
        for j in range(max(1, len(records)-10), len(records)):
            pct = (records[j]['close'] - records[j-1]['close']) / records[j-1]['close'] * 100
            if pct >= zt_threshold:
                limit_up_indices.append(j)

        if not limit_up_indices:
            continue

        zt_idx = limit_up_indices[-1]
        if len(records) - 1 - zt_idx >= 10:
            continue

        zt_day = records[zt_idx]
        zt_vol = zt_day['volume']
        zt_open = zt_day['open']
        zt_date = zt_day['date']
        # 涨停前一日(T-1)成交量
        zt_prev_vol = records[zt_idx-1]['volume'] if zt_idx >= 1 else 0

        # 涨停日放量 >= 1.5倍20日均量
        avg20_vol = sum(r['volume'] for r in records[max(0, zt_idx-21):zt_idx]) / 20
        if avg20_vol <= 0 or zt_vol / avg20_vol < 1.5:
            continue

        # 未跌破涨停日开盘价 (允许0.5%穿透)
        last = records[-1]
        cur_price = last['close']
        if cur_price < zt_open * 0.995:
            continue

        # 现量 <= 涨停日一半 (检查当日+前一日)
        cur_vol = last['volume']
        if cur_vol > zt_vol * 0.55:
            if len(records) >= 2:
                prev_vol = records[-2]['volume']
                if prev_vol > zt_vol * 0.55:
                    continue

        vol_shrink_ratio = cur_vol / zt_vol if zt_vol > 0 else 1
        days_since_limit = len(records) - 1 - zt_idx
        chg_since_limit = (cur_price - zt_day['close']) / zt_day['close'] * 100

        # 现量与涨停前一日量比
        vol_vs_prev = cur_vol / zt_prev_vol if zt_prev_vol > 0 else 0

        results.append({
            'code': full_code,
            'name': code,
            'price': cur_price,
            'zt_date': zt_date,
            'zt_open': zt_open,
            'zt_close': zt_day['close'],
            'zt_vol': zt_vol,
            'zt_prev_vol': zt_prev_vol,
            'cur_vol': cur_vol,
            'vol_shrink': vol_shrink_ratio,
            'vol_vs_prev': vol_vs_prev,
            'avg20_vol_ratio': zt_vol / avg20_vol if avg20_vol > 0 else 0,
            'days_since': days_since_limit,
            'chg_since_limit': chg_since_limit,
            'zt_pct': (zt_day['close'] - records[zt_idx-1]['close']) / records[zt_idx-1]['close'] * 100,
        })

        if i % 500 == 0:
            print(f"  进度: {i}/{total}  已找到{len(results)}只")

    results.sort(key=lambda x: x['vol_shrink'])

    # 生成HTML
    html = generate_html(results)
    desktop = r"C:\Users\Administrator\Desktop"
    filepath = os.path.join(desktop, "涨停缩量回调.html")
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"\nHTML文件已生成: {filepath}")
    print(f"共 {len(results)} 只符合条件")

    # 额外输出：现量与涨停前一日成交量相同的股票(0.8~1.2倍)
    print(f"\n{'='*80}")
    print(f"  现量 ≈ 涨停前一日(T-1)量 (0.8~1.2倍)")
    print(f"{'='*80}")
    matched = [r for r in results if 0.8 <= r['vol_vs_prev'] <= 1.2]
    if matched:
        for r in matched:
            vp = r['vol_vs_prev']
            print(f"  {r['code']}  现价:{r['price']:.2f}  现量/T-1量:{vp:.2f}  涨停日:{r['zt_date']}  缩量至涨停日{r['vol_shrink']*100:.1f}%")
        print(f"\n  共 {len(matched)} 只")
    else:
        print("  无")

if __name__ == "__main__":
    main()
