#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
全市场A股 T0→T1→T3 回测脚本
策略定义：
  T0: 涨停日（涨幅达标+收盘=最高+放量+换手率+流通市值）
  T1: T0后5-15天（缩量±5%+阳线或十字星+均线多头）
  T3: T1后5-15天（缩量±5%+子策略A阴线/子策略B阳线）
买入：T3收盘价，卖出：次日最高价
数据源：新浪 (ak.stock_zh_a_daily) - 顺序处理避免限流
"""

import akshare as ak
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import warnings
import time
import os
import json
import sys

warnings.filterwarnings('ignore')

START_DATE = '2020-01-01'
END_DATE = '2026-05-01'
T1_MIN_GAP, T1_MAX_GAP = 5, 15
T3_MIN_GAP, T3_MAX_GAP = 5, 15
MIN_MARKET_CAP, MAX_MARKET_CAP = 30, 150
MIN_TURNOVER, MAX_TURNOVER = 8, 20
MAIN_LIMIT, GEM_SCI_LIMIT = 9.8, 19.5
VOL_MULTIPLE = 1.5
VOL_TOLERANCE = 0.05

CACHE_DIR = os.path.join(os.path.expanduser('~'), '.stock_cache_sina')
os.makedirs(CACHE_DIR, exist_ok=True)

PROGRESS_FILE = os.path.join(CACHE_DIR, '_progress.json')
SIGNALS_FILE = os.path.join(CACHE_DIR, '_signals.json')

def log(msg):
    print(msg, flush=True)

def board_from_code(code):
    if code.startswith('bj'): return 'bj'
    raw = code.replace('sh','').replace('sz','')
    if raw.startswith(('688','689')): return 'sci'
    if raw.startswith(('300','301')): return 'gem'
    return 'main'

def is_st_name(name):
    if not isinstance(name, str): return True
    return name.startswith('*ST') or name.startswith('ST') or '退' in name

def get_stock_list():
    log("获取全市场股票列表（新浪源）...")
    df = ak.stock_zh_a_spot()
    stocks = []
    for _, r in df.iterrows():
        code = str(r['代码']).strip()
        name = str(r['名称'])
        if is_st_name(name): continue
        b = board_from_code(code)
        if b == 'bj': continue
        stocks.append({'code': code, 'name': name, 'board': b})
    log(f"候选股票: {len(stocks)} 只")
    return stocks

def get_daily(stock):
    code = stock['code']
    cache = os.path.join(CACHE_DIR, f"{code}.pkl")
    if os.path.exists(cache):
        try:
            df = pd.read_pickle(cache)
            if len(df) > 200: return df
        except: pass
    for attempt in range(3):
        try:
            df = ak.stock_zh_a_daily(symbol=code, start_date=START_DATE,
                                      end_date=END_DATE, adjust='qfq')
            if df is None or df.empty: return None
            df = df.sort_values('date').reset_index(drop=True)
            closes = df['close'].values
            pct = np.zeros(len(df))
            for i in range(1, len(df)):
                if closes[i-1] > 0: pct[i] = (closes[i]-closes[i-1])/closes[i-1]*100
            df['涨跌幅'] = pct
            df.to_pickle(cache)
            return df
        except Exception as e:
            if attempt < 2: time.sleep(1)
    return None

def check_ma(closes, idx):
    if idx < 20: return False
    return closes[idx-4:idx+1].mean() > closes[idx-9:idx+1].mean() > closes[idx-19:idx+1].mean()

def process_stock(stock):
    code = stock['code']; name = stock['name']
    board_type = stock['board']
    limit = GEM_SCI_LIMIT if board_type in ('gem','sci') else MAIN_LIMIT
    df = get_daily(stock)
    if df is None or len(df) < 60: return []
    n = len(df); results = []
    for i0 in range(1, n):
        row = df.iloc[i0]
        pct = row['涨跌幅']
        if pd.isna(pct) or pct < limit: continue
        if row['high'] > 0 and abs(row['close']-row['high'])/row['high'] > 0.001: continue
        prev = df.iloc[i0-1]
        if prev['volume'] <= 0 or row['volume'] < prev['volume'] * VOL_MULTIPLE: continue
        tr = row['turnover']
        if pd.isna(tr) or tr <= 0: continue
        tr_pct = tr * 100
        if tr_pct < MIN_TURNOVER or tr_pct > MAX_TURNOVER: continue
        mc = row['close'] * row['outstanding_share'] / 1e8
        if mc < MIN_MARKET_CAP or mc > MAX_MARKET_CAP: continue
        t0_vol = float(row['volume']); t0_close = float(row['close'])
        t0_date = str(row['date'])[:10]
        for i1 in range(i0+T1_MIN_GAP, min(i0+T1_MAX_GAP+1, n)):
            r1 = df.iloc[i1]
            if r1['volume'] <= 0 or abs(r1['volume']/t0_vol-1) > VOL_TOLERANCE: continue
            body = abs(r1['close']-r1['open'])
            if r1['high'] != r1['low']: body_ratio = body/(r1['high']-r1['low'])
            else: body_ratio = 1.0 if body > 0 else 0.0
            is_yang = r1['close'] > r1['open']; is_doji = body_ratio < 0.12
            if not (is_yang or is_doji): continue
            if not check_ma(df['close'].values, i1): continue
            t1_vol = float(r1['volume'])
            t1_date = str(r1['date'])[:10]
            for i3 in range(i1+T3_MIN_GAP, min(i1+T3_MAX_GAP+1, n)):
                r3 = df.iloc[i3]
                if r3['volume'] <= 0 or abs(r3['volume']/t1_vol-1) > VOL_TOLERANCE: continue
                if i3+1 >= n: continue
                is_yang3 = r3['close'] > r3['open']
                if not (is_yang3 or r3['close'] < r3['open']): continue
                r4 = df.iloc[i3+1]
                ret = (r4['high']-r3['close'])/r3['close']*100
                results.append({
                    'code': code, 'name': name, 'board': board_type,
                    't0_date': t0_date, 't0_close': round(t0_close,2),
                    't0_pct': round(pct,2),
                    't1_date': t1_date, 't1_close': round(float(r1['close']),2),
                    't3_date': str(r3['date'])[:10],
                    't3_open': round(float(r3['open']),2),
                    't3_close': round(float(r3['close']),2),
                    't3_is_yang': is_yang3,
                    'next_high': round(float(r4['high']),2),
                    'ret': round(ret,4)
                })
    return results

def fmt_stats(label, df):
    c = len(df)
    if c == 0: return f"| {label:<10} | {0:<9} | {'N/A':<7} | {'N/A':<13} | {'N/A':<10} | {'N/A':<10} |"
    wins = (df['ret']>0).sum()
    return f"| {label:<10} | {c:<9} | {wins/c*100:<7.2f} | {df['ret'].mean():<13.4f} | {df['ret'].max():<10.4f} | {df['ret'].min():<10.4f} |"

def write_obsidian(df, stats):
    obs_dir = r'C:\Users\Administrator\Desktop\炒股笔记\克劳德日志'
    os.makedirs(obs_dir, exist_ok=True)
    today = datetime.now().strftime('%Y-%m-%d')
    fp = os.path.join(obs_dir, f'{today}_T3回测报告.md')
    recent = df.sort_values('t3_date', ascending=False).head(5)
    lines = [
        '# T0→T1→T3 回测报告\n',
        f'**回测时间范围：** {START_DATE} 至 {END_DATE}\n',
        f'**报告生成时间：** {today}\n',
        f'**总信号数：** {len(df)}\n\n',
        '---\n',
        '## 一、回测结果汇总\n',
        '| 子策略 | 总信号数 | 胜率(%) | 平均收益率(%) | 最大盈利(%) | 最大亏损(%) |',
        '|--------|---------|--------|-------------|------------|------------|',
        stats[0], stats[1], '',
        '---\n',
        '## 二、最近5个信号详情\n'
    ]
    for _, s in recent.iterrows():
        st = '阳线买(B)' if s['t3_is_yang'] else '阴线买(A)'
        raw_code = s['code'].replace('sh','').replace('sz','')
        lines.extend([
            f'### {raw_code} {s["name"]} - {st}\n',
            f'- **T0(涨停日):** {s["t0_date"]}, 涨幅 {s["t0_pct"]}%, 收盘 {s["t0_close"]}',
            f'- **T1:** {s["t1_date"]}, 收盘 {s["t1_close"]}',
            f'- **T3(买入日):** {s["t3_date"]}, 开盘 {s["t3_open"]}, 收盘 {s["t3_close"]}',
            f'- **次日收益:** {s["ret"]:.2f}%\n'
        ])
    lines.extend([
        '---\n', '## 三、策略定义\n',
        '### T0（涨停日）',
        '- 涨幅 ≥ 9.8%（主板）或 ≥ 19.5%（创/科）',
        '- 收盘价 = 最高价（封死涨停）',
        '- 成交量 ≥ 前一日 × 1.5',
        '- 换手率 8%–20%（新浪日均线值）',
        '- 流通市值 30–150 亿\n',
        '### T1（T0后5-15天）',
        '- 成交量 = T0 × (1±5%)', '- 收阳线或十字星',
        '- 5/10/20日均线多头排列（5>10>20）\n',
        '### T3（T1后5-15天）',
        '- 成交量 = T1 × (1±5%)',
        '- **子策略A**：T3收阴线买入',
        '- **子策略B**：T3收阳线买入',
        '- **卖出：** 次日盘中冲高卖出（取次日最高价，非收盘价）\n',
        '### 注意事项',
        '- **分时均线条件已忽略**：本回测基于日线数据，无法获取14:00分时均线，已在日线回测中忽略该条件',
        '- **流通市值计算**：使用新浪数据outstanding_share×close，精确计算',
        '- **数据来源**：AKShare（新浪），前复权日线',
        '- **剔除规则**：ST、北交所、上市不足60天、停牌'
    ])
    with open(fp, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    return fp

def main():
    log('='*60)
    log('全市场A股 T0→T1→T3 回测')
    log(f'时间范围: {START_DATE} ~ {END_DATE}')
    log(f'参数: 市值{MIN_MARKET_CAP}~{MAX_MARKET_CAP}亿, 换手{MIN_TURNOVER}~{MAX_TURNOVER}%, 量比≥{VOL_MULTIPLE}')
    log(f'      T1/T3容差±{VOL_TOLERANCE*100}%, 间隔{T1_MIN_GAP}~{T1_MAX_GAP}天')
    log(f'      数据源: 新浪, 顺序处理, 支持断点续跑')
    log('='*60)

    stocks = get_stock_list()
    if not stocks: log("无候选股票，退出！"); return
    total = len(stocks)

    # 恢复进度
    all_signals = []
    processed = 0
    if os.path.exists(PROGRESS_FILE):
        try:
            with open(PROGRESS_FILE, 'r') as f:
                data = json.load(f)
                processed = data.get('processed', 0)
            if os.path.exists(SIGNALS_FILE):
                df_tmp = pd.read_json(SIGNALS_FILE)
                all_signals = df_tmp.to_dict('records')
            log(f"恢复进度: 已处理{processed}/{total}, 已有{len(all_signals)}信号")
        except: pass

    log(f"\n开始顺序回测...")
    t_start = time.time()
    batch_save_interval = 50  # 每50只存一次

    for i in range(processed, total):
        stock = stocks[i]
        try:
            signals = process_stock(stock)
            if signals: all_signals.extend(signals)
        except Exception:
            pass
        processed = i + 1

        # 每50只存进度+打印
        if (i + 1) % batch_save_interval == 0 or i == total - 1:
            elapsed = time.time() - t_start
            rate = processed / elapsed * 3600 if elapsed > 0 else 0
            eta = (total - processed) / rate * 60 if rate > 0 else 0
            log(f"  进度: {processed}/{total} ({processed/total*100:.1f}%), "
                f"发现{len(all_signals)}信号, 已用{elapsed:.0f}s, "
                f"预计剩余{eta:.0f}min, 速率{rate:.0f}只/小时")
            # 保存进度
            with open(PROGRESS_FILE, 'w') as f:
                json.dump({'processed': processed, 'total': total}, f)
            if all_signals:
                pd.DataFrame(all_signals).to_json(SIGNALS_FILE, orient='records', force_ascii=False)

    log(f"\n回测完成! 总耗时: {time.time()-t_start:.0f}s")

    if not all_signals:
        log('未发现任何信号!')
        return

    df = pd.DataFrame(all_signals)
    strat_a = df[~df['t3_is_yang']].copy()
    strat_b = df[df['t3_is_yang']].copy()
    sa = fmt_stats('阴线买(A)', strat_a)
    sb = fmt_stats('阳线买(B)', strat_b)

    log('\n' + '='*80)
    log('回测结果汇总')
    log('='*80)
    header = f"| {'子策略':<10} | {'总信号数':<9} | {'胜率(%)':<7} | {'平均收益率(%)':<13} | {'最大盈利(%)':<10} | {'最大亏损(%)':<10} |"
    sep = '|'+'-'*12+'|'+'-'*11+'|'+'-'*9+'|'+'-'*15+'|'+'-'*12+'|'+'-'*12+'|'
    log(header); log(sep); log(sa); log(sb); log('='*80)

    wins = (df['ret']>0).sum()
    log(f'\n整体: 信号{len(df)}个, 胜率{wins/len(df)*100:.2f}%, '
        f'均收益{df["ret"].mean():.4f}%')
    log(f'      最大盈利{df["ret"].max():.2f}%, 最大亏损{df["ret"].min():.2f}%')

    fp = write_obsidian(df, [sa, sb])
    log(f'\n报告已写入: {fp}')

    log('\n--- 最近5个信号 ---')
    recent = df.sort_values('t3_date', ascending=False).head(5)
    for _, s in recent.iterrows():
        st = '阳线买' if s['t3_is_yang'] else '阴线买'
        rc = s['code'].replace('sh','').replace('sz','')
        log(f"  {rc} {s['name']} | T0:{s['t0_date']} T1:{s['t1_date']} "
            f"T3:{s['t3_date']} | {st} | 次日收益:{s['ret']:.2f}%")

if __name__ == '__main__':
    main()
