# -*- coding: utf-8 -*-
"""
量比重复特质股票池 - 每日扫描
在 vol_repeat_pool.blk 范围内，检测当前符合条件的买入信号
信号条件：L2-1阴线 + 量比重复 + 近10天出现
"""
import os, struct, sys, json, urllib.request, urllib.parse
from datetime import datetime, date

SEND_KEY = "SCT345585TT8MyPBwj7FymtqfjUlPF7rZJ"  # 微信推送（Server酱）

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

TDX_PATH = r"C:\new_tdx"
POOL_FILE = os.path.join(TDX_PATH, "T0002", "blocknew", "涨停前日量_阴线买入.blk")
POOL_JSON = r"C:\Users\Administrator\vol_repeat_pool_data.json"
RESULT_JSON = r"C:\Users\Administrator\vol_repeat_daily_result.json"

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

def is_limit_up(close, prev_close, cp):
    if close <= 0 or prev_close <= 0: return False
    pct = (close - prev_close) / prev_close * 100
    return pct >= (18.5 if cp in ('30','68') else 9.3)

def get_vr(rec):
    n = len(rec)
    vr = []
    for i in range(n):
        if i >= 20:
            a20 = sum(rec[j]['volume'] for j in range(i-20, i)) / 20
            vr.append(rec[i]['volume'] / a20 if a20 > 0 else 1.0)
        else:
            vr.append(1.0)
    return vr

def spot_from_tencent(code_prefix_list):
    if not code_prefix_list: return {}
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
                'turnover': float(fields[38]) if len(fields) > 38 and fields[38] else 0,
                'open': float(fields[5]) if fields[5] else 0,
                'high': float(fields[33]) if len(fields) > 33 and fields[33] else 0,
                'low': float(fields[34]) if len(fields) > 34 and fields[34] else 0,
            }
    except Exception as e:
        print(f"  ⚠ 实时行情获取失败: {e}")
    return result

def read_pool():
    """读取vol_repeat_pool.blk，返回(代码, 前缀)列表"""
    if not os.path.exists(POOL_FILE):
        print(f"  ⚠ 股票池文件不存在: {POOL_FILE}")
        return []
    stocks = []
    with open(POOL_FILE, 'r', encoding='gbk') as f:
        for line in f:
            line = line.strip()
            if len(line) < 7: continue
            mkt = line[0]
            code = line[1:7]
            prefix = 'sh' if mkt == '1' else 'sz' if mkt == '0' else 'bj'
            stocks.append((code, prefix))
    return stocks

def load_pool_data():
    """加载存量统计数据"""
    if os.path.exists(POOL_JSON):
        try:
            return json.load(open(POOL_JSON, 'r', encoding='utf-8'))
        except:
            pass
    return []

def main():
    today = date.today()
    now = datetime.now()
    print(f"{'='*70}")
    print(f"  量比重复特质池 每日扫描 - {today.isoformat()} {now.strftime('%H:%M')}")
    print(f"{'='*70}")

    # 读取股票池
    pool_stocks = read_pool()
    if not pool_stocks:
        print("  股票池为空，请先运行 build_vol_repeat_pool.py")
        return

    pool_data = {s['code']: s for s in load_pool_data()}
    print(f"  股票池: {len(pool_stocks)}只")

    # 扫描每只股票的日线
    tdx_dirs = {
        'sh': os.path.join(TDX_PATH, 'vipdoc', 'sh', 'lday'),
        'sz': os.path.join(TDX_PATH, 'vipdoc', 'sz', 'lday'),
    }

    signals = []
    checked = 0

    for code, prefix in pool_stocks:
        lday_dir = tdx_dirs.get(prefix)
        if not lday_dir or not os.path.exists(lday_dir): continue
        fname = f"{prefix}{code}.day" if prefix in ('sh','sz') else f"{code}.day"
        fpath = os.path.join(lday_dir, fname)
        if not os.path.exists(fpath): continue

        rec = read_day(fpath)
        if len(rec) < 120: continue
        cp = code[:2]
        vr = get_vr(rec)
        n = len(rec)

        limit_days = [i for i in range(1, n) if is_limit_up(rec[i]['close'], rec[i-1]['close'], cp)]

        # 检测最近一次量比重复模式
        latest_pattern = None
        latest_l2_idx = -1

        for li in range(len(limit_days)):
            l1 = limit_days[li]
            if l1 < 1: continue
            l1_prev_vr = vr[l1 - 1]

            for lj in range(li + 1, len(limit_days)):
                l2 = limit_days[lj]
                gap = l2 - l1
                if gap > 15: break
                if l2 < 1: continue
                l2_prev_vr = vr[l2 - 1]

                if abs(l2_prev_vr - l1_prev_vr) / max(l1_prev_vr, 0.01) > 0.25:
                    continue

                if latest_l2_idx < 0 or l2 > latest_l2_idx:
                    latest_l2_idx = l2
                    is_yang = rec[l2-1]['close'] > rec[l2-1]['open']
                    is_yin = rec[l2-1]['close'] < rec[l2-1]['open']
                    l2_after = len([d for d in limit_days if d > l2 and d <= l2 + 5])

                    close_buy = rec[l2-1]['close']
                    close_l2 = rec[l2]['close']
                    close_l2plus5 = rec[min(l2+5, n-1)]['close'] if l2+5 < n else None
                    ret_l2 = (close_l2 - close_buy) / close_buy * 100 if close_buy > 0 else 0
                    ret_5d = (close_l2plus5 - close_buy) / close_buy * 100 if close_l2plus5 and close_buy > 0 else None

                    latest_pattern = {
                        'l2_idx': l2,
                        'gap': gap,
                        'yin': is_yin, 'yang': is_yang,
                        'l2_prev_vr': l2_prev_vr,
                        'days_ago': n - 1 - l2,
                        'ret_l2': round(ret_l2, 2),
                        'ret_5d': round(ret_5d, 2) if ret_5d is not None else None,
                        'l2_after_5d': l2_after,
                    }

        if latest_pattern and latest_pattern['days_ago'] <= 10:
            # 近10天内有信号
            signals.append({
                'code': code,
                'prefix': prefix,
                'pattern': latest_pattern,
                'stats': pool_data.get(code, {}),
            })

        checked += 1
        if checked % 200 == 0:
            print(f"  扫描: {checked}/{len(pool_stocks)} | 信号: {len(signals)}")

    # 输出结果
    print(f"\n  扫描完成: {checked}只 | 近期信号: {len(signals)}")

    if not signals:
        print(f"\n{'='*70}")
        print(f"  当前无符合条件的买入信号")
        print(f"{'='*70}")
        return

    # 排序：阴线优先 + 近3天优先
    def signal_score(s):
        p = s['pattern']
        st = s['stats']
        score = 0
        if p['yin']: score += 30  # 阴线信号加分
        if p['yang']: score += 15
        score += max(0, 10 - p['days_ago']) * 2  # 越近越好
        if st:
            score += min(20, st.get('yin_rate', 0) * 0.25)
            score += min(10, st.get('total', 0) * 0.3)
        return score

    signals.sort(key=signal_score, reverse=True)

    # 获取实时行情
    code_list = [(s['code'], s['prefix']) for s in signals[:30]]
    spot = spot_from_tencent(code_list) if code_list else {}

    # 输出
    print(f"\n{'='*70}")
    print(f"  量比重复信号推荐（按强度排序）")
    print(f"{'='*70}")

    valid_signals = []
    for i, s in enumerate(signals, 1):
        p = s['pattern']
        st = s['stats']
        sp = spot.get(s['code'], {})
        name = sp.get('name', '')
        price = sp.get('price', 0)
        chg = sp.get('change', 0)
        yin_tag = "阴线" if p['yin'] else "阳线" if p['yang'] else "平"
        l2_after_tag = f"连板{p['l2_after_5d']}次" if p['l2_after_5d'] > 0 else ""

        yin_rate = st.get('yin_rate', 0) if st else 0
        total_pat = st.get('total', 0) if st else 0

        star = ' ★' if yin_rate >= 80 and p['yin'] else ''
        print(f"\n  {'─'*66}")
        print(f"  #{i} {s['code']} {name}  现价{price:.2f} 今日{chg:+.1f}%{star}")
        print(f"     信号: L2-1{yin_tag} | L2距今{p['days_ago']}天 | 间隔{p['gap']}天 | L2后{l2_after_tag}")
        if st:
            print(f"     历史: 模式{total_pat}次 | 阴线{yin_rate}%均{st.get('yin_avg_ret','?')}% | 阳线{st.get('yang_rate','?')}%均{st.get('yang_avg_ret','?')}%")

        valid_signals.append({
            'code': s['code'], 'name': name,
            'price': price, 'change': chg,
            'signal_type': yin_tag,
            'days_ago': p['days_ago'], 'gap': p['gap'],
            'yin_rate': yin_rate,
            'total_patterns': total_pat,
        })

    # 保存结果
    result = {
        'date': today.isoformat(),
        'time': now.strftime('%H:%M'),
        'total_pool': len(pool_stocks),
        'total_signals': len(valid_signals),
        'signals': valid_signals,
    }
    json.dump(result, open(RESULT_JSON, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    # ===== 写入桌面HTML =====
    today_str = today.strftime('%m%d')
    html_items = []
    for i, s in enumerate(valid_signals[:10], 1):
        star = '★' if s.get('yin_rate', 0) >= 80 else ''
        signal_type = s['signal_type']
        color = '#e74c3c' if signal_type == '阴线' else '#f39c12' if signal_type == '阳线' else '#666'
        chg_color = '#e74c3c' if s.get('change', 0) > 0 else '#2ecc71' if s.get('change', 0) < 0 else '#666'
        html_items.append(f"""<div class="stock">
<span class="rank">#{i}</span>
<span class="code">{s['code']}</span>
<span class="name">{s.get('name','')}</span>
<span class="price">¥{s.get('price',0):.2f}</span>
<span class="change" style="color:{chg_color}">{s.get('change',0):+.1f}%</span>
<span class="signal" style="color:{color}">{signal_type}</span>
<span class="rate">{s.get('yin_rate',0):.0f}%</span>
<span class="meta">距今{s.get('days_ago','?')}天</span>
<span class="star">{star}</span>
</div>""")

    status_line = f"<p style='color:#e74c3c;font-size:14px'>当前信号 {len(valid_signals)} 只</p>" if valid_signals else "<p style='color:#666;font-size:14px'>当前无信号</p>"
    pool_count = len(pool_stocks)
    items_html = ''.join(html_items) if html_items else '<p style="color:#666;padding:20px">当前无符合条件的信号</p>'

    html = f"""<!DOCTYPE html>
<html><head><meta charset='utf-8'><title>涨停前日量·阴线买入 {today_str}</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:'Microsoft YaHei',sans-serif;background:#0d1117;color:#c9d1d9;padding:20px 30px}}
h1{{font-size:22px;color:#58a6ff;margin-bottom:5px}}
.sub{{font-size:13px;color:#8b949e;margin-bottom:20px}}
.stock{{display:flex;align-items:center;gap:12px;padding:10px 14px;border-bottom:1px solid #21262d;font-size:14px}}
.stock:hover{{background:#161b22}}
.rank{{color:#8b949e;min-width:30px;font-weight:bold}}
.code{{color:#58a6ff;font-weight:bold;min-width:80px}}
.name{{color:#c9d1d9;min-width:100px}}
.price{{color:#f0f6fc;min-width:70px;text-align:right}}
.change{{font-weight:bold;min-width:60px;text-align:right}}
.signal{{font-weight:bold;min-width:40px}}
.rate{{color:#f0883e;min-width:45px;text-align:right}}
.meta{{color:#8b949e;min-width:60px}}
.star{{color:#f1c40f;min-width:20px}}
.header{{display:flex;align-items:center;gap:12px;padding:8px 14px;border-bottom:2px solid #30363d;font-size:12px;color:#8b949e;font-weight:bold}}
.footer{{margin-top:20px;font-size:12px;color:#484f58;text-align:center}}
</style></head><body>
<h1>涨停前日量 · 阴线买入</h1>
<p class="sub">{today_str} 14:40更新 | 池子{pool_count}只 | {status_line}</p>
<div class="header">
<span class="rank">#</span><span class="code">代码</span><span class="name">名称</span>
<span class="price">现价</span><span class="change">涨幅</span>
<span class="signal">信号</span><span class="rate">阴率</span>
<span class="meta">距今</span><span class="star"></span>
</div>
{items_html}
<div class="footer">不构成投资建议 | 股市有风险 投资需谨慎</div>
</body></html>"""

    desktop = r"C:\Users\Administrator\Desktop"
    html_path = os.path.join(desktop, f"涨停前日量阴线买入_{today_str}.html")
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"  桌面HTML: {html_path}")

    # ===== 微信推送 =====
    top_send = valid_signals[:5] if valid_signals else []
    if top_send and SEND_KEY:
        lines = [f"===== {today.isoformat()} 涨停前日量·阴线买入 ====="]
        if not valid_signals:
            lines.append("当前无信号")
        else:
            lines.append(f"池子{len(pool_stocks)}只 | 信号{len(valid_signals)}只")
            for i, s in enumerate(top_send, 1):
                star = '★' if s.get('yin_rate', 0) >= 80 else ''
                chg = s.get('change', 0)
                arrow = '📈' if chg > 3 else ''
                lines.append(f"── {i}. {s['code']} {s.get('name','')} {star} ──")
                lines.append(f"  现价{s.get('price',0):.2f} {chg:+.1f}% {arrow} | {s['signal_type']} | 阴线胜率{s.get('yin_rate',0):.0f}% | 距今{s.get('days_ago','?')}天")
        lines.append("不构成投资建议 股市有风险")
        msg = '\n'.join(lines)
        try:
            url = f"https://sctapi.ftqq.com/{SEND_KEY}.send"
            data = urllib.parse.urlencode({'title': f'{today.isoformat()} 涨停前日量·阴线买入 TOP{len(top_send)}', 'desp': msg}).encode()
            req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/x-www-form-urlencoded'})
            urllib.request.urlopen(req, timeout=10)
            print(f"  微信推送: 已发送到手机")
        except Exception as e:
            print(f"  微信推送失败: {e}")
    else:
        print(f"  无信号，跳过推送")

    print(f"{'='*70}")


if __name__ == '__main__':
    main()
