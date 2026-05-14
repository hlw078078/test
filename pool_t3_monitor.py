#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
新核心股票池 T3信号监控（8只）
每天14:45扫描，发现T3信号写入Obsidian并推送微信
"""
import akshare as ak
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import warnings, os, sys, json, requests
import trading_day

warnings.filterwarnings('ignore')

OBSIDIAN_DIR = r'C:\Users\Administrator\Desktop\炒股笔记\克劳德日志'
PUSH_KEY = 'SCT345585TT8MyPBwj7FymtqfjUlPF7rZJ'
PUSH_URL = f'https://sctapi.ftqq.com/{PUSH_KEY}.send'

STOCK_POOL = [
    ('688039', '当虹科技', 'sh688039', '计算机'),
    ('002436', '兴森科技', 'sz002436', '电子'),
    ('000762', '西藏矿业', 'sz000762', '有色金属'),
    ('000536', '华映科技', 'sz000536', '电子'),
    ('002418', '康盛股份', 'sz002418', '机械设备'),
    ('000722', '湖南发展', 'sz000722', '公用事业'),
    ('301486', '致尚科技', 'sz301486', '电子'),
    ('600650', '锦江在线', 'sh600650', '商贸零售'),
]

T1_MIN_GAP, T1_MAX_GAP = 5, 15
T3_MIN_GAP, T3_MAX_GAP = 5, 15
MIN_MARKET_CAP, MAX_MARKET_CAP = 30, 150
MIN_TURNOVER, MAX_TURNOVER = 8, 20
MAIN_LIMIT, GEM_SCI_LIMIT = 9.8, 19.5
VOL_MULTIPLE = 1.5
VOL_TOLERANCE = 0.05

CACHE_DIR = os.path.join(os.path.expanduser('~'), '.stock_cache_sina')
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(OBSIDIAN_DIR, exist_ok=True)


def board_from_code(code):
    if code.startswith(('688','689')): return 'sci'
    if code.startswith(('300','301')): return 'gem'
    return 'main'


def get_daily(symbol, days=365):
    cache = os.path.join(CACHE_DIR, f"{symbol}.pkl")
    if os.path.exists(cache):
        try:
            df = pd.read_pickle(cache)
            if len(df) > 60:
                return df
        except:
            pass
    try:
        end = datetime.now().strftime('%Y-%m-%d')
        start = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
        df = ak.stock_zh_a_daily(symbol=symbol, start_date=start,
                                  end_date=end, adjust='qfq')
        if df is None or df.empty:
            return None
        df = df.sort_values('date').reset_index(drop=True)
        closes = df['close'].values
        pct = np.zeros(len(df))
        for i in range(1, len(df)):
            if closes[i-1] > 0:
                pct[i] = (closes[i] - closes[i-1]) / closes[i-1] * 100
        df['涨跌幅'] = pct
        df.to_pickle(cache)
        return df
    except:
        return None


def check_t3_signal(df, code, board_type):
    """检测最近2个交易日内是否出现新的T3信号"""
    limit = GEM_SCI_LIMIT if board_type in ('gem','sci') else MAIN_LIMIT
    n = len(df)
    if n < 60:
        return False, None

    check_start = max(0, n - 80)
    for i0 in range(check_start, n):
        row = df.iloc[i0]
        pct = row['涨跌幅']
        if pd.isna(pct) or pct < limit:
            continue
        if row['high'] > 0 and abs(row['close']-row['high'])/row['high'] > 0.001:
            continue
        if i0 < 1:
            continue
        prev = df.iloc[i0-1]
        if prev['volume'] <= 0 or row['volume'] < prev['volume'] * VOL_MULTIPLE:
            continue
        tr = row['turnover']
        if pd.isna(tr) or tr <= 0:
            continue
        if tr * 100 < MIN_TURNOVER or tr * 100 > MAX_TURNOVER:
            continue
        mc = row['close'] * row['outstanding_share'] / 1e8
        if mc < MIN_MARKET_CAP or mc > MAX_MARKET_CAP:
            continue

        t0_vol = float(row['volume'])
        t0_close = float(row['close'])
        t0_date = row['date']

        for i1 in range(i0+T1_MIN_GAP, min(i0+T1_MAX_GAP+1, n)):
            r1 = df.iloc[i1]
            if r1['volume'] <= 0 or abs(r1['volume']/t0_vol-1) > VOL_TOLERANCE:
                continue
            body = abs(r1['close']-r1['open'])
            if r1['high'] != r1['low']:
                body_ratio = body/(r1['high']-r1['low'])
            else:
                body_ratio = 1.0 if body > 0 else 0.0
            is_yang = r1['close'] > r1['open']
            is_doji = body_ratio < 0.12
            if not (is_yang or is_doji):
                continue
            if i1 < 20:
                continue
            s = df['close'].values
            ma5 = s[i1-4:i1+1].mean()
            ma10 = s[i1-9:i1+1].mean()
            ma20 = s[i1-19:i1+1].mean()
            if not (ma5 > ma10 > ma20):
                continue

            t1_vol = float(r1['volume'])
            t1_date = r1['date']

            for i3 in range(i1+T3_MIN_GAP, min(i1+T3_MAX_GAP+1, n)):
                r3 = df.iloc[i3]
                days_from_now = (datetime.now() - pd.Timestamp(r3['date']).to_pydatetime()).days
                if days_from_now > 3:
                    continue
                if r3['volume'] <= 0 or abs(r3['volume']/t1_vol-1) > VOL_TOLERANCE:
                    continue
                if i3+1 >= n:
                    continue
                is_yang3 = r3['close'] > r3['open']
                is_yin3 = r3['close'] < r3['open']
                if not (is_yang3 or is_yin3):
                    continue
                r4 = df.iloc[i3+1]
                ret = (r4['close']-r3['close'])/r3['close']*100

                return True, {
                    'code': code,
                    't0_date': str(t0_date)[:10],
                    't0_close': t0_close,
                    't0_pct': round(pct,2),
                    't1_date': str(t1_date)[:10],
                    't3_date': str(r3['date'])[:10],
                    't3_open': round(float(r3['open']),2),
                    't3_close': round(float(r3['close']),2),
                    't3_is_yang': is_yang3,
                    'strategy': '阳线买(B)' if is_yang3 else '阴线买(A)',
                    'latest_close': round(float(r4['close']),2),
                    'expected_ret': round(ret,2)
                }
    return False, None


def push_notification(title, content):
    try:
        resp = requests.post(PUSH_URL, data={'title': title, 'desp': content}, timeout=10)
        result = resp.json()
        if result.get('code') == 0:
            print(f"  推送成功")
            return True
        else:
            print(f"  推送失败: {result}")
            return False
    except Exception as e:
        print(f"  推送异常: {e}")
        return False


def main():
    if not trading_day.is_trading_day():
        print("非交易日，自动退出")
        return

    today_str = datetime.now().strftime('%Y-%m-%d %H:%M')
    today_date = datetime.now().strftime('%Y-%m-%d')
    print(f"T3信号扫描 - {today_str}")

    signals = []
    for code, name, symbol, industry in STOCK_POOL:
        print(f"  扫描: {name} ({code})")
        df = get_daily(symbol)
        if df is None:
            print(f"    数据获取失败")
            continue
        board = board_from_code(code)
        found, detail = check_t3_signal(df, code, board)
        if found:
            detail['name'] = name
            detail['industry'] = industry
            signals.append(detail)
            print(f"  → T3信号! {detail['strategy']} T3日:{detail['t3_date']}")

    pool_label = '核心股票池（8只T3监控池）'

    # 写入 Obsidian 每日信号监控.md
    lines = [f'# 每日信号监控\n']
    lines.append(f'**检测时间：** {today_str}\n')
    lines.append(f'**信号来源：** {pool_label}\n')
    lines.append(f'**监控股票：** 当虹科技、兴森科技、西藏矿业、华映科技、康盛股份、湖南发展、致尚科技、锦江在线\n')
    lines.append('---\n')

    if signals:
        lines.append(f'## 发现 {len(signals)} 个T3信号（来源：{pool_label}）\n')
        for s in signals:
            lines.append(f'### {s["code"]} {s["name"]}（{s["industry"]}）\n')
            lines.append(f'- **信号来源：** {pool_label}')
            lines.append(f'- **子策略：** {s["strategy"]}')
            lines.append(f'- **T0（涨停日）：** {s["t0_date"]}，涨幅 {s["t0_pct"]}%，收盘 {s["t0_close"]}')
            lines.append(f'- **T1：** {s["t1_date"]}')
            lines.append(f'- **T3（买入日）：** {s["t3_date"]}，开盘 {s["t3_open"]}，收盘 {s["t3_close"]}')
            lines.append(f'- **最新收盘价：** {s["latest_close"]}')
            lines.append(f'- **预期次日收益：** {s["expected_ret"]:+.2f}%')
            lines.append('')
    else:
        lines.append(f'**当前无T3信号（{pool_label}）**\n')
    lines.append('---\n')
    lines.append(f'*来源：{pool_label}，数据：新浪*')

    fp = os.path.join(OBSIDIAN_DIR, '每日信号监控.md')
    with open(fp, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print(f"  已写入: {fp}")

    # 推送微信
    if signals:
        stock_names = '、'.join([f'{s["name"]}({s["code"]})' for s in signals])
        title = f'【核心股票池】{stock_names} T3信号 {today_date}'
        content_lines = [f'来源：{pool_label}']
        for s in signals:
            content_lines.append(f'')
            content_lines.append(f'{s["code"]} {s["name"]}（{s["strategy"]}）')
            content_lines.append(f'T3日：{s["t3_date"]}  开盘：{s["t3_open"]}  收盘：{s["t3_close"]}')
            content_lines.append(f'预期收益：{s["expected_ret"]:+.2f}%')
        push_notification(title, '\n'.join(content_lines))
    else:
        print("  无T3信号，不推送")

    print("扫描完成")


if __name__ == '__main__':
    main()
