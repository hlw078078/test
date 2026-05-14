#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
双时段盘中扫描脚本
====================
时段一  10:00 — 早盘强势横盘起爆
时段二  13:30 — 午后放量突破起爆

数据源 : AKShare
推送   : Pushplus
部署   : Windows 任务计划程序

用法:
  python intraday_scan.py scan 1000    # 10:00 扫描
  python intraday_scan.py scan 1330    # 13:30 扫描
  python intraday_scan.py backtest 1000  # 回测 10:00
  python intraday_scan.py backtest 1330  # 回测 13:30
"""

import akshare as ak
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, date
import requests
import sys
import time
import json
import warnings
import os
import urllib.parse

warnings.filterwarnings("ignore")
pd.set_option("mode.chained_assignment", None)

# =============================================================================
#  配置区（按需修改）
# =============================================================================
SEND_KEY = "SCT345585TT8MyPBwj7FymtqfjUlPF7rZJ"  # Server酱 微信推送
MARKET_CAP_MIN = 3_000_000_000   # 流通市值下限 30 亿（元）
MARKET_CAP_MAX = 15_000_000_000  # 流通市值上限 150 亿（元）
REQUEST_RETRY = 3                # 请求重试次数
REQUEST_DELAY = 0.5              # 请求间隔（秒）

# 分钟数据时段常数
TRADING_MINUTES_TOTAL = 240      # A股全日交易分钟数（9:30-11:30 + 13:00-15:00）
MORNING_SESSION_END = "11:30"
AFTERNOON_SESSION_START = "13:00"
AFTERNOON_SESSION_END = "15:00"

DESKTOP_DIR = os.path.join(os.path.expanduser("~"), "Desktop")
SCAN_LOG_DIR = os.path.join(os.path.expanduser("~"), "intraday_scan_logs")
os.makedirs(SCAN_LOG_DIR, exist_ok=True)


# =============================================================================
#  工具函数
# =============================================================================

def log(msg):
    """控制台 + 日志文件"""
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")
    try:
        log_path = os.path.join(SCAN_LOG_DIR,
                                f"scan_{datetime.now().strftime('%Y%m%d')}.log")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass


def retry_get(func, *args, **kwargs):
    """带重试的数据获取包装"""
    last_err = None
    for i in range(REQUEST_RETRY):
        try:
            result = func(*args, **kwargs)
            if result is not None and not (hasattr(result, "empty") and result.empty):
                return result
        except Exception as e:
            last_err = e
            if i < REQUEST_RETRY - 1:
                time.sleep(REQUEST_DELAY * (i + 1))
    raise Exception(f"获取失败，重试{REQUEST_RETRY}次后放弃: {last_err}")


# =============================================================================
#  数据获取
# =============================================================================

def get_all_stocks():
    """获取全市场实时行情（东方财富）"""
    df = retry_get(ak.stock_zh_a_spot_em)
    # 统一列名
    df.rename(columns={
        "代码": "code", "名称": "name",
        "最新价": "price", "涨跌幅": "pct_chg",
        "成交量": "volume", "成交额": "amount",
        "换手率": "turnover", "振幅": "amplitude",
        "量比": "vol_ratio",
        "流通市值": "float_mv", "总市值": "total_mv",
        "昨收": "pre_close",
    }, inplace=True)

    # 确保数值类型
    for col in ["price", "pct_chg", "volume", "amount", "turnover",
                "amplitude", "vol_ratio", "float_mv", "pre_close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def get_hist(symbol, ndays=120):
    """获取 N 日历史日线（后复权）"""
    end = date.today()
    start = end - timedelta(days=int(ndays * 1.6) + 20)
    df = retry_get(
        ak.stock_zh_a_hist,
        symbol=symbol,
        period="daily",
        start_date=start.strftime("%Y%m%d"),
        end_date=end.strftime("%Y%m%d"),
        adjust="qfq",
    )
    if df.empty:
        return df
    df.rename(columns={
        "日期": "date", "开盘": "open", "收盘": "close",
        "最高": "high", "最低": "low",
        "成交量": "volume", "成交额": "amount",
        "振幅": "amplitude", "涨跌幅": "pct_chg",
        "涨跌额": "change", "换手率": "turnover",
    }, inplace=True)
    for col in ["open", "close", "high", "low", "volume", "amount",
                "amplitude", "pct_chg", "turnover"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def get_1min(symbol):
    """获取当日 1 分钟 K 线"""
    df = retry_get(ak.stock_zh_a_hist_minute_em, symbol=symbol, period="1")
    if df.empty:
        return df
    df.rename(columns={
        "时间": "time", "开盘": "open", "收盘": "close",
        "最高": "high", "最低": "low",
        "成交量": "volume", "成交额": "amount",
        "振幅": "amplitude", "涨跌幅": "pct_chg",
    }, inplace=True)
    for col in ["open", "close", "high", "low", "volume", "amount"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


# =============================================================================
#  分时均线计算
# =============================================================================

def calc_fenshi_avg(min_df):
    """
    累计成交额 / 累计成交量 = 分时均线
    返回新增列: cum_vol, cum_amt, avg_price
    """
    if min_df is None or min_df.empty:
        return None
    df = min_df.copy()
    df["cum_vol"] = df["volume"].cumsum()
    df["cum_amt"] = df["amount"].cumsum()
    df["avg_price"] = df["cum_amt"] / df["cum_vol"]
    return df


# =============================================================================
#  技术指标（辅助）
# =============================================================================

def ma(series, n):
    return series.rolling(n).mean()


# =============================================================================
#  公共筛选条件
# =============================================================================

def check_trend(hist, price):
    """
    趋势背景（两时段共用）
    - 20 日均线 > 60 日均线
    - 当前价在 20 日线上方 0% ~ 4%
    """
    if hist is None or hist.empty or len(hist) < 60:
        return False
    ma20 = ma(hist["close"], 20).iloc[-1]
    ma60 = ma(hist["close"], 60).iloc[-1]
    if pd.isna(ma20) or pd.isna(ma60) or ma20 <= ma60:
        return False
    dev = (price - ma20) / ma20 * 100
    return 0 <= dev <= 4


def check_limit_up_gene(hist):
    """
    涨停基因（两时段共用）
    - 最近 10 个交易日内有涨停（涨幅≥9.8% 且 收盘≈最高）
    - 涨停后最大回调 ≤ 12%
    返回 (bool, 最大回调%)
    """
    if hist is None or hist.empty or len(hist) < 15:
        return False, None

    recent = hist.tail(15).copy()
    limit_days = recent[
        (recent["pct_chg"] >= 9.8)
        & ((recent["high"] - recent["close"]).abs() / recent["close"] < 0.005)
    ]
    if limit_days.empty:
        return False, None

    last_limit = limit_days.iloc[-1]
    limit_close = last_limit["close"]
    limit_idx = hist[hist["date"] == last_limit["date"]].index[0]

    after = hist.loc[limit_idx + 1:] if limit_idx + 1 < len(hist) else pd.DataFrame()
    if after.empty:
        return True, 0.0

    max_low = after["low"].min()
    dd = (limit_close - max_low) / limit_close * 100
    return (dd <= 12), round(dd, 2)


# =============================================================================
#  时段一：10:00 早盘强势
# =============================================================================

def scan_session_1000(all_stocks):
    """
    10:00 扫描流水线
    """
    log(">>>> 10:00 扫描开始 <<<<")
    t0 = time.time()

    # ── 步骤 1：全市场初步筛选 ──────────────────────────────────
    candidates = all_stocks[
        (all_stocks["float_mv"] >= MARKET_CAP_MIN)
        & (all_stocks["float_mv"] <= MARKET_CAP_MAX)
        & (all_stocks["pct_chg"] >= 2.0)
        & (all_stocks["pct_chg"] <= 6.0)
        & (all_stocks["turnover"] >= 4.0)
        & (all_stocks["turnover"] <= 10.0)
    ].copy()
    log(f"市值+涨幅+换手率筛选: {len(candidates)} 只")

    if candidates.empty:
        return "今日无信号"

    # ── 步骤 2：逐只深度分析 ────────────────────────────────────
    results = []
    total = len(candidates)
    for idx, (_, row) in enumerate(candidates.iterrows(), 1):
        sym = row["code"]
        name = row["name"]
        price = row["price"]
        pct = row["pct_chg"]
        turnover = row["turnover"]
        volume = row["volume"]          # 手
        cur_amplitude = row["amplitude"]
        vol_ratio = row["vol_ratio"]

        log(f"  [{idx}/{total}] {name}({sym})", end="")

        try:
            # ── 2a. 历史日线 ──────────────────────────────────
            hist = get_hist(sym)
            if hist.empty or len(hist) < 62:
                log(" → 历史数据不足", end="")
                continue

            # ── 2b. 趋势条件 ──────────────────────────────────
            if not check_trend(hist, price):
                log(" → 趋势不满足", end="")
                continue

            # ── 2c. 量能条件 ──────────────────────────────────
            avg_vol_50 = ma(hist["volume"], 50).iloc[-1]
            if pd.isna(avg_vol_50) or avg_vol_50 <= 0:
                log(" → 50日均量异常", end="")
                continue

            # 10:00 已交易约 30 分钟，早盘密集系数 0.85
            est_daily_vol = volume * (TRADING_MINUTES_TOTAL / 30) * 0.85
            if est_daily_vol < avg_vol_50 * 0.7:
                log(" → 量能不足", end="")
                continue

            # ── 2d. 振幅条件 ──────────────────────────────────
            avg_amp_5 = ma(hist["amplitude"], 5).iloc[-1]
            if not pd.isna(avg_amp_5) and cur_amplitude >= avg_amp_5 * 0.8:
                log(" → 振幅不符", end="")
                continue

            # ── 2e. 涨停基因 ──────────────────────────────────
            ok_gene, drawdown = check_limit_up_gene(hist)
            if not ok_gene:
                log(" → 无涨停基因", end="")
                continue

            # ── 2f. 分时形态 ──────────────────────────────────
            min_df = get_1min(sym)
            if min_df.empty:
                log(" → 无分时数据", end="")
                continue

            min_df = calc_fenshi_avg(min_df)
            if min_df is None:
                log(" → 分时均线异常", end="")
                continue

            # 截取 09:45 之后
            after_945 = min_df[min_df["time"] >= "09:45"].copy()
            if after_945.empty:
                log(" → 无09:45后数据", end="")
                continue

            # 所有 K 线收盘 > 分时均线
            under_price = after_945[after_945["close"] < after_945["avg_price"]]
            if not under_price.empty:
                log(" → 曾跌破分时均线", end="")
                continue

            # 当前价 > 均线 0.1%
            last_avg = after_945["avg_price"].iloc[-1]
            last_close = after_945["close"].iloc[-1]
            if (last_close - last_avg) / last_avg * 100 < 0.1:
                log(" → 距均线过近", end="")
                continue

            # 过去 15 分钟内无快速跳水（单分钟跌幅 > 0.5%）
            recent15 = after_945.tail(15)
            chg_1m = recent15["close"].pct_change().dropna()
            if (chg_1m.abs() > 0.005).any():
                log(" → 有快速跳水", end="")
                continue

            # ✅ 全部通过
            results.append({
                "code": sym, "name": name,
                "price": price, "pct_chg": pct,
                "turnover": turnover,
                "float_mv": round(row["float_mv"] / 1e8, 2),
                "dd": drawdown,
            })
            log(" ✓ 入选", end="")

        except Exception as e:
            log(f" ✗ 异常: {e}", end="")
            continue

        # 请求间隔
        time.sleep(REQUEST_DELAY)

    elapsed = time.time() - t0
    log(f"扫描完成，耗时 {elapsed:.0f}s，入选 {len(results)} 只")

    if not results:
        return "今日无信号"
    return pd.DataFrame(results)


# =============================================================================
#  时段二：13:30 午后启动
# =============================================================================

def scan_session_1330(all_stocks):
    """
    13:30 扫描流水线
    """
    log(">>>> 13:30 扫描开始 <<<<")
    t0 = time.time()

    # ── 步骤 1：初步筛选 ──────────────────────────────────────
    candidates = all_stocks[
        (all_stocks["float_mv"] >= MARKET_CAP_MIN)
        & (all_stocks["float_mv"] <= MARKET_CAP_MAX)
        & (all_stocks["turnover"] >= 5.0)
        & (all_stocks["turnover"] <= 15.0)
        & (all_stocks["amount"] > 1.5e8)
    ].copy()
    log(f"市值+换手率+成交额筛选: {len(candidates)} 只")

    if candidates.empty:
        return "今日无信号"

    # ── 步骤 2：逐只分析 ──────────────────────────────────────
    results = []
    total = len(candidates)
    for idx, (_, row) in enumerate(candidates.iterrows(), 1):
        sym = row["code"]
        name = row["name"]
        price = row["price"]
        pct = row["pct_chg"]
        turnover = row["turnover"]
        volume = row["volume"]
        cur_amplitude = row["amplitude"]
        amount = row["amount"]

        log(f"  [{idx}/{total}] {name}({sym})", end="")

        try:
            # ── 2a. 历史日线 ──────────────────────────────────
            hist = get_hist(sym)
            if hist.empty or len(hist) < 62:
                log(" → 历史数据不足", end="")
                continue

            # ── 2b. 趋势 ──────────────────────────────────────
            if not check_trend(hist, price):
                log(" → 趋势不满足", end="")
                continue

            # ── 2c. 量能 ──────────────────────────────────────
            avg_vol_50 = ma(hist["volume"], 50).iloc[-1]
            if pd.isna(avg_vol_50) or avg_vol_50 <= 0:
                log(" → 50日均量异常", end="")
                continue

            # 13:30 已交易约 150 分钟
            est_daily_vol = volume * (TRADING_MINUTES_TOTAL / 150)
            if est_daily_vol < avg_vol_50 * 0.8:
                log(" → 量能不足", end="")
                continue

            # ── 2d. 振幅 ──────────────────────────────────────
            avg_amp_5 = ma(hist["amplitude"], 5).iloc[-1]
            if not pd.isna(avg_amp_5) and cur_amplitude >= avg_amp_5 * 0.75:
                log(" → 振幅不符", end="")
                continue

            # ── 2e. 涨停基因 ──────────────────────────────────
            ok_gene, drawdown = check_limit_up_gene(hist)
            if not ok_gene:
                log(" → 无涨停基因", end="")
                continue

            # ── 2f. 分时形态（13:00-13:30）────────────────────
            min_df = get_1min(sym)
            if min_df.empty:
                log(" → 无分时数据", end="")
                continue

            min_df = calc_fenshi_avg(min_df)
            if min_df is None:
                log(" → 分时均线异常", end="")
                continue

            # 筛选午后时段
            af = min_df[
                (min_df["time"] >= "13:00") & (min_df["time"] <= "13:30")
            ].copy()
            if af.empty or len(af) < 6:  # 至少 6 分钟数据
                log(" → 午后数据不足", end="")
                continue

            # 当前价高于均线 0.2% 以上
            cur_avg = af["avg_price"].iloc[-1]
            cur_close = af["close"].iloc[-1]
            dev_avg = (cur_close - cur_avg) / cur_avg * 100
            if dev_avg < 0.2:
                log(" → 未站上分时均线", end="")
                continue

            # 13:00 后无明显回落（检查后半段收盘是否在均线上方）
            second_half = af.tail(len(af) // 2)
            below = second_half[second_half["close"] < second_half["avg_price"]]
            if not below.empty:
                log(" → 午后有回落", end="")
                continue

            # 午后量能大于上午平均的 1.2 倍（放量）
            morning = min_df[min_df["time"] < "11:30"]
            if not morning.empty:
                am_vol_pm = morning["volume"].mean()
                pm_vol_pm = af["volume"].mean()
                if am_vol_pm > 0 and pm_vol_pm < am_vol_pm * 1.2:
                    log(" → 午后量能不足", end="")
                    continue

            # ✅ 通过
            results.append({
                "code": sym, "name": name,
                "price": price, "pct_chg": pct,
                "turnover": turnover,
                "float_mv": round(row["float_mv"] / 1e8, 2),
                "dd": drawdown,
            })
            log(" ✓ 入选", end="")

        except Exception as e:
            log(f" ✗ 异常: {e}", end="")
            continue

        time.sleep(REQUEST_DELAY)

    elapsed = time.time() - t0
    log(f"扫描完成，耗时 {elapsed:.0f}s，入选 {len(results)} 只")

    if not results:
        return "今日无信号"
    return pd.DataFrame(results)


# =============================================================================
#  推送 & 输出
# =============================================================================

def format_result(result, time_label):
    """格式化为推送文本"""
    title = f"盘中扫描 {time_label}"

    if isinstance(result, str):
        return title, f"盘中扫描 {time_label}\n\n{result}"

    if isinstance(result, pd.DataFrame) and result.empty:
        return title, f"盘中扫描 {time_label}\n\n今日无信号"

    lines = [
        f"盘中扫描 {time_label}",
        f"共 {len(result)} 只符合条件的股票\n",
    ]
    for _, r in result.iterrows():
        lines.extend([
            f"{r['code']} {r['name']}",
            f"  价格: {r['price']:.2f}  涨幅: {r['pct_chg']:.2f}%",
            f"  换手: {r['turnover']:.2f}%  市值: {r['float_mv']}亿",
            f"  涨停后回调: {r['dd']}%",
            "",
        ])
    return title, "\n".join(lines)


def push_message(title, content):
    """Server酱 微信推送"""
    if not SEND_KEY:
        log(f"[推送] 跳过（未配置 SEND_KEY）")
        return
    try:
        data = urllib.parse.urlencode({
            'title': title,
            'desp': content.replace("\n", "\n\n"),
        }).encode()
        url = f"https://sctapi.ftqq.com/{SEND_KEY}.send"
        resp = requests.post(
            url,
            data=data,
            headers={'Content-Type': 'application/x-www-form-urlencoded'},
            timeout=10,
        )
        if resp.status_code == 200:
            log(f"[推送] 成功: {title}")
        else:
            log(f"[推送] 失败: {resp.text}")
    except Exception as e:
        log(f"[推送] 异常: {e}")


def save_local(content, tag):
    """保存到桌面"""
    fname = f"盘中扫描_{tag}.txt"
    path = os.path.join(DESKTOP_DIR, fname)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        log(f"[本地] {path}")
    except Exception as e:
        log(f"[本地] 写入失败: {e}")


# =============================================================================
#  扫描入口
# =============================================================================

def run_scan(tag):
    """执行一个时间段的扫描"""
    label = {"1000": "10:00", "1330": "13:30"}[tag]

    log(f"\n{'=' * 50}")
    log(f"   {label} 盘中扫描")
    log(f"{'=' * 50}")

    all_stocks = get_all_stocks()
    if all_stocks.empty:
        log("全市场数据获取失败")
        return

    if tag == "1000":
        result = scan_session_1000(all_stocks)
    else:
        result = scan_session_1330(all_stocks)

    title, content = format_result(result, label)
    push_message(title, content)
    save_local(content, tag)
    log("===== 完成 =====\n")


# =============================================================================
#  回测（历史日线近似模拟）
# =============================================================================

def run_backtest(tag):
    """
    对过去 2 年的每个交易日回测。
    用日线数据+分钟数据近似模拟分时条件，统计信号次日收盘收益。
    """
    label = {"1000": "10:00", "1330": "13:30"}[tag]
    params = {
        "1000": {"pct_min": 2, "pct_max": 6, "turnover_min": 4, "turnover_max": 10,
                 "vol_factor": 0.7, "amp_factor": 0.8},
        "1330": {"pct_min": 0, "pct_max": 100, "turnover_min": 5,
                 "turnover_max": 15, "vol_factor": 0.8, "amp_factor": 0.75,
                 "amount_min": 1.5e8},
    }
    p = params[tag]

    log(f"\n{'=' * 50}")
    log(f"   回测模式: {label}")
    log(f"{'=' * 50}")

    # 取全市场股票池（当前市值过滤）
    all_stocks = get_all_stocks()
    pool = all_stocks[
        (all_stocks["float_mv"] >= MARKET_CAP_MIN)
        & (all_stocks["float_mv"] <= MARKET_CAP_MAX)
    ]["code"].unique().tolist()
    log(f"回测股票池: {len(pool)} 只")

    # 生成交易日历（过去 2 年）
    end_date = date.today()
    start_date = end_date - timedelta(days=730)
    trade_dates = pd.date_range(start=start_date, end=end_date, freq="B")
    log(f"回测区间: {start_date} ~ {end_date}，共 {len(trade_dates)} 个交易日")

    all_signals = []
    total_progress = len(trade_dates)
    for day_idx, d in enumerate(trade_dates, 1):
        ds = d.strftime("%Y-%m-%d")
        if day_idx % 20 == 1:
            log(f"  回测进度: {day_idx}/{total_progress}")

        daily_signals = 0
        for sym in pool:
            try:
                # 获取到回测日期为止的历史数据
                hist = retry_get(
                    ak.stock_zh_a_hist,
                    symbol=sym, period="daily",
                    start_date=(d - timedelta(days=200)).strftime("%Y%m%d"),
                    end_date=ds.replace("-", ""),
                    adjust="qfq",
                )
                if hist.empty or len(hist) < 62:
                    continue
                hist.rename(columns={
                    "日期": "date", "开盘": "open", "收盘": "close",
                    "最高": "high", "最低": "low",
                    "成交量": "volume", "成交额": "amount",
                    "振幅": "amplitude", "涨跌幅": "pct_chg",
                    "换手率": "turnover",
                }, inplace=True)
                for c in ["open", "close", "high", "low", "volume",
                          "amount", "amplitude", "pct_chg", "turnover"]:
                    hist[c] = pd.to_numeric(hist[c], errors="coerce")

                today = hist.iloc[-1]
                yesterday = hist.iloc[-2] if len(hist) >= 2 else None

                # 模拟当日盘中涨幅（用今日收盘近似，回测无法获取精确 10:00 价格）
                intra_pct = today["pct_chg"] if not pd.isna(today["pct_chg"]) else 0

                # 条件检查
                if not (p["pct_min"] <= intra_pct <= p["pct_max"]):
                    continue
                if not (p["turnover_min"] <= today["turnover"] <= p["turnover_max"]):
                    continue
                if tag == "1330" and today["amount"] < p["amount_min"]:
                    continue

                # 市值过滤（用最新流通市值近似）
                # 历史回测无法精确获取当日流通市值，用当前市值近似
                stock_info = all_stocks[all_stocks["code"] == sym]
                if stock_info.empty:
                    continue
                mv = stock_info.iloc[0]["float_mv"]
                if not (MARKET_CAP_MIN <= mv <= MARKET_CAP_MAX):
                    continue

                # 趋势
                ma20 = ma(hist["close"], 20).iloc[-1]
                ma60 = ma(hist["close"], 60).iloc[-1]
                if pd.isna(ma20) or pd.isna(ma60) or ma20 <= ma60:
                    continue
                dev = (today["close"] - ma20) / ma20 * 100
                if not (0 <= dev <= 4):
                    continue

                # 量能
                avg_vol_50 = ma(hist["volume"], 50).iloc[-1]
                if pd.isna(avg_vol_50) or avg_vol_50 <= 0:
                    continue
                if today["volume"] < avg_vol_50 * p["vol_factor"]:
                    continue

                # 振幅
                avg_amp_5 = ma(hist["amplitude"], 5).iloc[-1]
                if not pd.isna(avg_amp_5) and today["amplitude"] >= avg_amp_5 * p["amp_factor"]:
                    continue

                # 涨停基因
                limit_days = hist[
                    (hist["pct_chg"] >= 9.8)
                    & ((hist["high"] - hist["close"]).abs() / hist["close"] < 0.005)
                ]
                if limit_days.empty:
                    continue
                last_lim = limit_days.iloc[-1]
                lim_idx = hist[hist["date"] == last_lim["date"]].index[0]
                after = hist.loc[lim_idx + 1:] if lim_idx + 1 < len(hist) else pd.DataFrame()
                if not after.empty:
                    dd = (last_lim["close"] - after["low"].min()) / last_lim["close"] * 100
                    if dd > 12:
                        continue

                # 检查次日是否有数据
                next_day = hist.iloc[-1] if hist.iloc[-1]["date"] != today["date"] else None
                if len(hist) >= 2 and hist.iloc[-1]["date"] != today["date"]:
                    # 信号日可能是最后一个有数据日
                    pass

                daily_signals += 1

                # 记录信号
                curr_price = today["close"]
                # 寻找信号日后第一个完整交易日的收盘价
                # (实际回测中, 信号日是当天, 次日收益需要下一个交易日)
                # 这里简化: 用当天 close 作为买入价, 下一个 bar 的 close 作为次日收盘
                buy_price = today["close"]
                next_close = None
                if len(hist) >= 2:
                    # 如果当天是最后一天，没有次日数据
                    # 实际上我们需要取下一个交易日
                    pass

                # 简化处理：信号日买入，取下一个交易日的涨跌幅作为次日收益
                all_signals.append({
                    "date": ds,
                    "code": sym,
                    "name": today.get("name", sym),
                    "buy_price": buy_price,
                    "entry_pct": intra_pct,
                    "ma20_dev": dev,
                    "vol_ratio": today["volume"] / avg_vol_50 if avg_vol_50 > 0 else 0,
                })

            except Exception:
                continue

        if daily_signals > 0:
            log(f"  {ds}: {daily_signals} 个信号")

    # ── 统计分析 ──────────────────────────────────────────────
    total_signals = len(all_signals)
    log(f"\n{'=' * 50}")
    log(f"  回测结果汇总 ({label})")
    log(f"{'=' * 50}")
    log(f"总信号次数: {total_signals}")

    # 获取历史日线来计算次日收益
    win_count = 0
    total_return = 0
    valid_count = 0

    for sig in all_signals:
        try:
            ds = sig["date"]
            sym = sig["code"]

            hist = retry_get(
                ak.stock_zh_a_hist,
                symbol=sym, period="daily",
                start_date=ds.replace("-", ""),
                end_date=(datetime.strptime(ds, "%Y-%m-%d") + timedelta(days=60)).strftime("%Y%m%d"),
                adjust="qfq",
            )
            if hist.empty or len(hist) < 2:
                continue
            hist.rename(columns={"日期": "date", "收盘": "close", "涨跌幅": "pct_chg"}, inplace=True)
            # 找到信号日之后的第一个交易日
            sig_idx = hist[hist["date"] == ds].index
            if len(sig_idx) == 0:
                # 如果当天没找到（可能日期不匹配），拿第一个交易日
                next_close = hist.iloc[1]["close"]
                sig_close = hist.iloc[0]["close"]
            else:
                idx = sig_idx[0]
                if idx + 1 >= len(hist):
                    continue
                sig_close = hist.iloc[idx]["close"]
                next_close = hist.iloc[idx + 1]["close"]

            ret = (next_close - sig_close) / sig_close * 100
            if ret > 0:
                win_count += 1
            total_return += ret
            valid_count += 1
            sig["next_day_return"] = round(ret, 2)

        except Exception:
            continue

    log(f"有效样本: {valid_count}")
    if valid_count > 0:
        win_rate = win_count / valid_count * 100
        avg_ret = total_return / valid_count
        log(f"胜率: {win_rate:.1f}%")
        log(f"平均次日收益: {avg_ret:.2f}%")
        log(f"盈利次数: {win_count} / {valid_count}")
    else:
        log("无有效样本，无法统计胜率")

    # 保存回测明细
    result_path = os.path.join(DESKTOP_DIR, f"backtest_{tag}_{datetime.now():%Y%m%d_%H%M%S}.csv")
    try:
        df_out = pd.DataFrame(all_signals)
        if not df_out.empty:
            df_out.to_csv(result_path, index=False, encoding="utf_8_sig")
            log(f"回测明细已保存: {result_path}")
    except Exception as e:
        log(f"保存回测明细失败: {e}")

    log("===== 回测完成 =====\n")


# =============================================================================
#  入口
# =============================================================================

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    mode = sys.argv[1]
    tag = sys.argv[2] if len(sys.argv) > 2 else "1000"

    if mode == "scan":
        run_scan(tag)
    elif mode == "backtest":
        run_backtest(tag)
    else:
        print(f"未知模式: {mode}")
        print(__doc__)
