# -*- coding: utf-8 -*-
"""
三个股票池回测
读取各池BLK文件中的股票，拉TDX历史日线数据，
检查每只股票是否真的符合该池的模式特征，不符合的踢出去。
"""
import os, sys
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from daily_stock_pick import read_day_file, is_valid_a_share, TDX_PATH

POOLS = [
    ("涨停量阴线买入",   "ZTLYXMR.blk"),
    ("涨停量阳K线买入",  "ZTLYKXMR.blk"),
    ("涨停前日量阴线买入", "ZTQRYXM"),
]

def read_pool_codes(blk_filename):
    fpath = os.path.join(TDX_PATH, "T0002", "blocknew", blk_filename)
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
                codes.append((prefix, code, "%s.%s" % (prefix, code)))
    except Exception as e:
        print("  读取失败: %s" % e)
    return codes

def get_limit_ups(records):
    """找出最近60天的所有涨停日，分析量能特征"""
    limits = []
    if len(records) < 60:
        return []

    # 计算20日均量
    avg20_vol = sum(r['volume'] for r in records[-21:-1]) / 20 if len(records) > 21 else 0

    for i in range(1, len(records)):
        prev_close = records[i-1]['close']
        if prev_close <= 0:
            continue
        pct = (records[i]['close'] - prev_close) / prev_close * 100

        # 判断是否为涨停 (创业板/科创板+20%, 主板+10%)
        price = records[i]['close']
        is_cyb = price > 30  # 粗略判断
        limit_pct = 18.0 if is_cyb else 9.3
        if pct < limit_pct:
            continue

        vol_today = records[i]['volume']
        vol_yest = records[i-1]['volume'] if i >= 1 else 0

        # 量阴/阳判断 (通达信: 当日量 < 前日量 = 阴量, >= 前日量 = 阳量)
        is_yin_vol = vol_today < vol_yest
        is_yang_vol = vol_today >= vol_yest

        # 涨停前日量阴判断
        vol_2ago = records[i-2]['volume'] if i >= 2 else 0
        prev_is_yin = records[i-1]['volume'] < vol_2ago if vol_2ago > 0 else False

        # 相对于20日均量的缩放
        vol_vs_avg = vol_today / avg20_vol if avg20_vol > 0 else 1

        limits.append({
            'date': records[i]['date'],
            'pct': round(pct, 1),
            'price': price,
            'is_yin_vol': is_yin_vol,
            'is_yang_vol': is_yang_vol,
            'prev_is_yin': prev_is_yin,
            'vol_ratio_day': round(vol_today / vol_yest, 2) if vol_yest > 0 else 999,
            'vol_vs_avg': round(vol_vs_avg, 2),
        })
    return limits[-5:]

def main():
    today = date.today().isoformat()
    print("=" * 70)
    print("  三个股票池回测 - %s" % today)
    print("  模式说明:")
    print("    涨停量阴线买入 = 涨停日成交量 < 前日 (缩量涨停)")
    print("    涨停量阳K线买入 = 涨停日成交量 >= 前日 (放量涨停)")
    print("    涨停前日量阴线买入 = 涨停前日成交量 < 再前日")
    print("=" * 70)

    all_mismatches = {}

    for pool_name, blk_file in POOLS:
        print("\n" + "=" * 70)
        print("  [%s]" % pool_name)
        print("  BLK: %s" % blk_file)
        print("=" * 70)

        pool_codes = read_pool_codes(blk_file)
        print("  池中股票: %d只" % len(pool_codes))
        if not pool_codes:
            continue

        match_count = 0
        mismatch_count = 0
        no_data_count = 0
        pool_mismatches = []

        for prefix, code, full_code in pool_codes:
            if not is_valid_a_share(prefix, code):
                continue

            fpath = os.path.join(TDX_PATH, "vipdoc", prefix, "lday", "%s%s.day" % (prefix, code))
            if not os.path.exists(fpath):
                no_data_count += 1
                continue

            records = read_day_file(fpath)
            if len(records) < 60:
                no_data_count += 1
                continue

            limits = get_limit_ups(records)
            if not limits:
                mismatch_count += 1
                pool_mismatches.append((full_code, "最近60天无涨停"))
                continue

            recent = limits[-3:]
            avg20_vol = sum(r['volume'] for r in records[-21:-1]) / 20

            # 模式判断
            yin_cnt = sum(1 for l in recent if l['is_yin_vol'])
            yang_cnt = sum(1 for l in recent if l['is_yang_vol'])
            prev_yin_cnt = sum(1 for l in recent if l['prev_is_yin'])

            is_pattern1 = yin_cnt >= 2  # 涨停量阴线: 多数涨停缩量
            is_pattern2 = yang_cnt >= 2  # 涨停量阳K线: 多数涨停放量
            is_pattern3 = prev_yin_cnt >= 2  # 涨停前日量阴线: 多数前日缩量

            if pool_name == "涨停量阴线买入":
                is_ok = is_pattern1
                tag = "缩量涨停" if is_ok else "[X]非缩量"
            elif pool_name == "涨停量阳K线买入":
                is_ok = is_pattern2
                tag = "放量涨停" if is_ok else "[X]非放量"
            elif pool_name == "涨停前日量阴线买入":
                is_ok = is_pattern3
                tag = "前日阴量" if is_ok else "[X]非前日阴量"
            else:
                is_ok = True
                tag = ""

            # 最近涨停明细
            detail_parts = []
            for l in recent:
                dd = str(l['date'])[4:8]
                vol_tag = "缩" if l['is_yin_vol'] else "放"
                pv_tag = "+前阴" if l['prev_is_yin'] else ""
                detail_parts.append("%s(%s%s)" % (dd, vol_tag, pv_tag))
            detail = " ".join(detail_parts)

            if is_ok:
                match_count += 1
                print("  %-10s %s  %s" % (full_code, tag, detail))
            else:
                mismatch_count += 1
                print("  %-10s %s  %s" % (full_code, tag, detail))
                pool_mismatches.append((full_code, tag, detail))

        print("  ---")
        print("  符合: %d只  不符合: %d只  数据不足: %d只" % (match_count, mismatch_count, no_data_count))

        if pool_mismatches:
            all_mismatches[pool_name] = pool_mismatches

    # 汇总
    print("\n" + "=" * 70)
    print("  回测汇总 - 建议剔除的股票")
    print("=" * 70)
    total_out = 0
    for pool_name, mismatches in all_mismatches.items():
        if mismatches:
            print("\n  [%s] %d只:" % (pool_name, len(mismatches)))
            for m in mismatches:
                code = m[0]
                reason = m[1]
                print("    %s" % code)
            total_out += len(mismatches)

    if total_out == 0:
        print("\n  全部股票符合对应模式，无需剔除")
    else:
        print("\n  [!] 共 %d 只建议从池中移除" % total_out)

    print("\n" + "=" * 70)
    print("  回测完毕")
    print("=" * 70)

if __name__ == '__main__':
    main()
