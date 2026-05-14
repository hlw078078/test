# -*- coding: utf-8 -*-
"""12只100%达标股 — 每只逐次信号逐日收益明细"""
import sys, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daily_stock_pick import read_day_file

TDX_PATH = r"C:\new_tdx"
LOOKBACK_DAYS = 15
VOL_TOLERANCE = 0.05
START = "20240101"
END = "20260509"

STOCKS = [
    ("sh.600611", "sh", "600611", "大众交通"),
    ("sz.002104", "sz", "002104", "恒宝股份"),
    ("sz.300379", "sz", "300379", "东方通"),
    ("sh.600408", "sh", "600408", "安泰集团"),
    ("sz.000411", "sz", "000411", "英特集团"),
    ("sz.000592", "sz", "000592", "平潭发展"),
    ("sz.300175", "sz", "300175", "朗源股份"),
    ("sz.300311", "sz", "300311", "任子行"),
    ("sz.300469", "sz", "300469", "信息发展"),
    ("sz.300746", "sz", "300746", "汉嘉设计"),
    ("sz.301000", "sz", "301000", "肇民科技"),
    ("sz.301078", "sz", "301078", "孩子王"),
]


def is_zt(records, idx, code_6d):
    if idx < 1: return False
    prev = records[idx-1]['close']
    if prev <= 0: return False
    pct = (records[idx]['close'] - prev) / prev * 100
    limit = 19.5 if code_6d[:2] in ('30','68') else 9.3
    if pct < limit: return False
    if records[idx]['high'] > 0 and abs(records[idx]['close'] - records[idx]['high']) / records[idx]['high'] > 0.001:
        return False
    return True


def check_pool2(idx, records, code_6d):
    if records[idx]['close'] < records[idx]['open']: return False
    t3 = records[idx]['volume']
    if t3 <= 0: return False
    start = max(1, idx - LOOKBACK_DAYS)
    for t0 in range(idx-1, start-1, -1):
        if not is_zt(records, t0, code_6d): continue
        t0v = records[t0]['volume']
        if t0v <= 0: continue
        t1v = None
        for j in range(t0+1, idx):
            v = records[j]['volume']
            if v > 0 and 1-VOL_TOLERANCE <= v/t0v <= 1+VOL_TOLERANCE:
                t1v = v; break
        if t1v is None: continue
        if 1-VOL_TOLERANCE <= t3/t1v <= 1+VOL_TOLERANCE:
            return True
    return False


def main():
    DAYS = [1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20]

    for full_code, prefix, code_6d, name in STOCKS:
        fpath = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", f"{prefix}{code_6d}.day")
        if not os.path.exists(fpath): continue
        records = read_day_file(fpath)
        if len(records) < 60: continue
        n = len(records)

        signals = []
        for idx in range(1, n):
            ds = str(records[idx]['date'])
            if ds < START or ds > END: continue
            if is_zt(records, idx, code_6d): continue
            if not check_pool2(idx, records, code_6d): continue
            entry = records[idx]['close']
            if entry <= 0: continue

            daily_highs = []
            for d in range(1, 21):
                if idx + d < n:
                    h = records[idx+d]['high']
                    if h > 0:
                        daily_highs.append((d, round((h-entry)/entry*100, 2)))
            signals.append({'date': ds, 'entry': round(entry,2), 'daily': daily_highs})
            if len(signals) == 1:
                # Also compute pre-signal data for first signal only
                pass

        if not signals: continue

        print(f"\n{'='*80}")
        print(f"  {full_code} {name}  ({len(signals)}次T3信号)")
        print(f"{'='*80}")

        for si, sig in enumerate(signals):
            print(f"\n  [{si+1}] T3={sig['date']}  买入价={sig['entry']}")
            print(f"      日收益序列: ", end='')
            # Show daily returns compactly
            line_parts = []
            for d, ret in sig['daily']:
                marker = ''
                if ret >= 10: marker = '!'
                elif ret >= 5: marker = '*'
                elif ret < 0: marker = '-'
                line_parts.append(f"D{d}={ret:+.1f}%{marker}")
                if d % 5 == 0:
                    print('  '.join(line_parts))
                    line_parts = []
                    if d < 20:
                        print(f"      {'':>10}", end=' ')
            if line_parts:
                print('  '.join(line_parts))

            # Mark key milestones
            first_5 = None
            peak_d = 0
            peak_r = -999
            dip_after_peak = None
            second_peak_d = 0
            second_peak_r = -999

            for d, ret in sig['daily']:
                if first_5 is None and ret >= 5:
                    first_5 = d
                if ret > peak_r:
                    # Before updating peak, record the previous peak as potential first peak
                    if peak_r > 5 and dip_after_peak is not None and ret > peak_r:
                        if second_peak_r < ret:
                            second_peak_d = d
                            second_peak_r = ret
                    if ret > peak_r:
                        peak_d = d
                        peak_r = ret
                        dip_after_peak = None
                if peak_r > 0 and ret < peak_r - 3 and dip_after_peak is None:
                    dip_after_peak = d

            print(f"      > 首次≥+5%: {'D'+str(first_5) if first_5 else '无'}  "
                  f"最高峰: D{peak_d} +{peak_r:.1f}%  "
                  f"次高峰: {'D'+str(second_peak_d)+' +'+str(round(second_peak_r,1))+'%' if second_peak_r > 0 else '无'}")

        # 汇总
        print(f"\n  {'-'*70}")
        print(f"  {name} 汇总:")
        for si, sig in enumerate(signals):
            first_5 = None
            peak_d = 0
            peak_r = -999
            for d, ret in sig['daily']:
                if first_5 is None and ret >= 5: first_5 = d
                if ret > peak_r: peak_d, peak_r = d, ret

            # Find dip day after peak > 5%
            dip_d = '-'
            found_peak = False
            for d, ret in sig['daily']:
                if not found_peak and ret == peak_r:
                    found_peak = True
                    continue
                if found_peak and ret < peak_r - 5:
                    dip_d = str(d)
                    break

            print(f"  [{si+1}] {sig['date']} 买{sig['entry']}  "
                  f"首+5%:D{first_5 if first_5 else '-'}  "
                  f"峰:D{peak_d}+{peak_r:.1f}%  "
                  f"回调≥5%:D{dip_d}")

    print(f"\n{'='*80}")
    print("  分析完毕")


if __name__ == '__main__':
    main()
