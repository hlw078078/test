# -*- coding: utf-8 -*-
"""
11只高胜率股 T3信号监控 - 每日14:40扫描
池2逻辑: 阳线 + T0→T1→T3链式 (T0=涨停日量)
只扫描精选的11只100%达标率股票
"""
import sys, os, urllib.request, urllib.parse
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daily_stock_pick import read_day_file, SEND_KEY, TDX_PATH

POOL_NAME = "11只高胜率T3监控"
VOL_TOLERANCE = 0.05
LOOKBACK_DAYS = 15

# 精选11只（100%历史达标率，已剔除朗源股份）
TARGET_STOCKS = [
    ("sh.600611", "sh", "600611"),
    ("sz.002104", "sz", "002104"),
    ("sz.300379", "sz", "300379"),
    ("sh.600408", "sh", "600408"),
    ("sz.000411", "sz", "000411"),
    ("sz.000592", "sz", "000592"),
    ("sz.300311", "sz", "300311"),
    ("sz.300469", "sz", "300469"),
    ("sz.300746", "sz", "300746"),
    ("sz.301000", "sz", "301000"),
    ("sz.301078", "sz", "301078"),
]


def main():
    today = date.today()
    today_str = today.isoformat()
    print("=" * 60)
    print("  %s - %s" % (POOL_NAME, today_str))
    print("=" * 60)

    # 获取实时行情
    print("\n[1/3] 获取实时行情...")
    try:
        import akshare as ak
    except ImportError:
        print("  akshare未安装")
        return

    spot_map = {}
    try:
        spot = ak.stock_zh_a_spot_em()
    except:
        try:
            spot = ak.stock_zh_a_spot()
        except:
            print("  行情获取失败")
            return

    for _, row in spot.iterrows():
        raw = str(row.get('代码', ''))
        if len(raw) < 6: continue
        code = raw[-6:]
        if len(code) != 6: continue
        nm = str(row.get('名称', ''))
        if 'ST' in nm: continue
        price = float(row.get('最新价', 0) or 0)
        if price <= 0: continue
        op = float(row.get('开盘', 0) or 0) or float(row.get('今开', 0) or 0)
        spot_map[code] = {
            'price': price,
            'open': op,
            'volume': float(row.get('成交量', 0) or 0),
            'change': float(row.get('涨跌幅', 0) or 0),
            'name': nm,
        }

    print("  实时行情: %d只" % len(spot_map))

    # 扫描11只
    print("\n[2/3] 扫描11只目标股 T0->T1->T3...")
    matches = []

    for full_code, prefix, code_6d in TARGET_STOCKS:
        si = spot_map.get(code_6d)
        if not si:
            print("  %s: 无行情" % full_code)
            continue
        # 必须是阳线
        if si['open'] <= 0 or si['price'] < si['open']:
            print("  %s: %s %.2f 阴线" % (full_code, si['name'], si['price']))
            continue

        # 读TDX数据
        fpath = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code_6d}.day")
        if not os.path.exists(fpath):
            print("  %s: 无TDX数据" % full_code)
            continue
        records = read_day_file(fpath)
        if len(records) < 20:
            continue

        # MA5
        cl = [r['close'] for r in records]
        ma5 = sum(cl[-5:]) / 5
        if si['price'] <= ma5:
            print("  %s: %s %.2f 低于MA5(%.2f)" % (full_code, si['name'], si['price'], ma5))
            continue

        today_vol = si['volume']

        # 找T0->T1->T3
        t3_hit = None
        for idx in range(max(1, len(records)-LOOKBACK_DAYS), len(records)):
            prev = records[idx-1]['close']
            if prev <= 0: continue
            pct = (records[idx]['close'] - prev) / prev * 100
            limit = 19.5 if code_6d[:2] in ('30','68') else 9.3
            if pct < limit: continue
            if records[idx]['high'] > 0 and abs(records[idx]['close'] - records[idx]['high']) / records[idx]['high'] > 0.001:
                continue

            t0_vol = records[idx]['volume']
            if t0_vol <= 0: continue

            t1_vol = None
            t1_idx = None
            for j in range(idx+1, len(records)):
                v = records[j]['volume']
                if v > 0 and 1-VOL_TOLERANCE <= v/t0_vol <= 1+VOL_TOLERANCE:
                    t1_vol = v; t1_idx = j; break
            if t1_vol is None: continue

            if 1-VOL_TOLERANCE <= today_vol/t1_vol <= 1+VOL_TOLERANCE:
                t3_hit = {
                    'code': full_code, 'name': code_6d, 'name_cn': si['name'],
                    'price': si['price'], 'change': si['change'],
                    't0_date': records[idx]['date'], 't0_vol': t0_vol,
                    't1_date': records[t1_idx]['date'], 't1_vol': t1_vol,
                    't3_vol': today_vol,
                    'vol_ratio': round(today_vol/t1_vol, 2),
                }
                break

        if t3_hit:
            matches.append(t3_hit)
            print("  >>> %s %s T3命中! 量比:%.2f" % (full_code, si['name'], t3_hit['vol_ratio']))
        else:
            print("  %s: %s %.2f 阳线 无T3" % (full_code, si['name'], si['price']))

    # 输出
    print("\n[3/3] 结果...")
    print("=" * 60)

    if not matches:
        msg = "%s\n今天11只目标股无T3信号" % today_str
        print("  " + msg)
        try:
            data = urllib.parse.urlencode({
                'title': '[T3监控] %s 无信号' % today_str,
                'desp': msg
            }).encode()
            urllib.request.urlopen(urllib.request.Request(
                "https://sctapi.ftqq.com/%s.send" % SEND_KEY,
                data=data, headers={'Content-Type': 'application/x-www-form-urlencoded'}),
                timeout=10)
            print("  [OK] 微信推送(无信号)")
        except Exception as e:
            print("  [X] 推送失败: %s" % e)
        return

    # 有信号 - 逐只推送
    for m in matches:
        print("  >> %s %s 现价%.2f 涨%+.1f%%" % (m['code'], m['name_cn'], m['price'], m['change']))
        print("     T0:%s 量:%d  T1:%s 量:%d  T3量:%d 量比:%.2f" % (
            m['t0_date'], m['t0_vol'], m['t1_date'], m['t1_vol'], m['t3_vol'], m['vol_ratio']))

        msg = "11只高胜率T3监控\n\n"
        for m2 in matches:
            msg += "  %s %s 现价%.2f 涨%+.1f%%\n" % (m2['code'], m2['name_cn'], m2['price'], m2['change'])
            msg += "  T0:%s(%d) T1:%s(%d) T3:%d 量比%.2f\n" % (
                m2['t0_date'], m2['t0_vol'], m2['t1_date'], m2['t1_vol'], m2['t3_vol'], m2['vol_ratio'])
            msg += "  目标:%.2f\n" % round(m2['price'] * 1.1, 2)

        try:
            data = urllib.parse.urlencode({
                'title': '[T3信号!] %s %s' % (m['code'], m['name_cn']),
                'desp': msg
            }).encode()
            urllib.request.urlopen(urllib.request.Request(
                "https://sctapi.ftqq.com/%s.send" % SEND_KEY,
                data=data, headers={'Content-Type': 'application/x-www-form-urlencoded'}),
                timeout=10)
            print("  [OK] 微信推送")
        except Exception as e:
            print("  [X] 推送失败: %s" % e)
        break  # 只推一次，消息里包含全部

    # 写TDX板块
    try:
        blk_dir = os.path.join(TDX_PATH, "T0002", "blocknew")
        lines = []
        for m in matches:
            mk = '1' if m['name'].startswith('6') else '0'
            lines.append("%s%s" % (mk, m['name']))
        with open(os.path.join(blk_dir, "T3信号监控.blk"), 'w', encoding='gbk') as f:
            f.write('\n'.join(lines))
        print("  [TDX] T3信号监控.blk 已更新 (%d只)" % len(matches))
    except Exception as e:
        print("  [X] TDX写入失败: %s" % e)

    print("=" * 60)


if __name__ == '__main__':
    main()
