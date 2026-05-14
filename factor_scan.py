#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
基本面因子选股扫描
====================
多因子打分：ROE、E/P、PB + 行业中性化
行业分类缓存到本地，后续秒出

用法:
  python factor_scan.py              # 选前30只，推送微信
  python factor_scan.py --top 20     # 选前20只
  python factor_scan.py --save       # 只存桌面不推送
  python factor_scan.py --refresh    # 强制刷新行业缓存
"""

import akshare as ak
import pandas as pd
import numpy as np
import requests
import json
import os, sys
import warnings
import urllib.parse
from datetime import datetime
from obsidian_logger import write_obsidian
from trading_day import is_trading_day
if not is_trading_day():
    sys.exit(0)

warnings.filterwarnings("ignore")
pd.set_option("mode.chained_assignment", None)

# ============================================================
#  配置
# ============================================================
SEND_KEY = "SCT345585TT8MyPBwj7FymtqfjUlPF7rZJ"  # Server酱 微信推送
TOP_N = 10
MARKET_CAP_MIN = 3_000_000_000
MARKET_CAP_MAX = 15_000_000_000
OUTPUT_DIR = os.path.join(os.path.expanduser("~"), "Desktop")
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".factor_scan_cache")
CACHE_FILE = os.path.join(CACHE_DIR, "all_stocks_industry.json")
os.makedirs(CACHE_DIR, exist_ok=True)


# ============================================================
#  因子处理
# ============================================================

def winsorize(s, limits=(0.01, 0.99)):
    if s.dropna().empty:
        return s
    lo, hi = s.quantile(limits[0]), s.quantile(limits[1])
    return s.clip(lo, hi)


def neutralize(signal, groups):
    out = signal.copy()
    for g in groups.unique():
        if pd.isna(g):
            continue
        mask = groups == g
        out[mask] = out[mask] - out[mask].mean()
    return out


def zscore(s):
    return (s - s.mean()) / s.std() if not s.dropna().empty else s


# ============================================================
#  行业缓存（用个股接口，仅过滤后股票，首次1~2分钟）
# ============================================================

def build_industry_cache(codes):
    """
    对指定股票列表获取行业信息，存缓存
    使用 stock_individual_info_em 逐只获取
    """
    print("[缓存] 获取行业分类...")
    ind_map = {}
    total = len(codes)
    for i, sym in enumerate(codes, 1):
        try:
            info = ak.stock_individual_info_em(symbol=sym)
            row = info[info["item"] == "行业"]
            if not row.empty:
                ind_map[sym] = str(row["value"].iloc[0])
        except Exception:
            pass
        if i % 100 == 0 or i == total:
            print(f"  进度: {i}/{total}", end="\r")

    print(f"\n[缓存] {len(ind_map)} 只有行业数据")
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump({"updated": datetime.now().isoformat(), "mapping": ind_map}, f)
    return ind_map


def load_industry_cache(codes, force=False):
    """加载缓存，不存在或过期则重建"""
    needs_rebuild = force or not os.path.exists(CACHE_FILE)
    if not needs_rebuild:
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                cached = json.load(f)
            updated = datetime.fromisoformat(cached["updated"])
            if (datetime.now() - updated).days > 30:
                needs_rebuild = True
        except Exception:
            needs_rebuild = True

    if needs_rebuild:
        return build_industry_cache(codes)

    with open(CACHE_FILE, "r", encoding="utf-8") as f:
        cached = json.load(f)
    print(f"[缓存] 行业数据已加载 ({len(cached['mapping'])}条)")
    return cached["mapping"]


# ============================================================
#  主流程
# ============================================================

def run_factor_scan(top_n=TOP_N, save_only=False, refresh_cache=False):
    t0 = datetime.now()
    print(f"\n{'='*50}")
    print(f"  因子选股  {t0:%Y-%m-%d %H:%M}")
    print(f"{'='*50}")

    # ── 1. 实时行情 ────────────────────────────────────────
    print("\n[1/3] 实时行情...", end=" ")
    spot = ak.stock_zh_a_spot_em()
    spot.rename(columns={
        "代码": "code", "名称": "name",
        "最新价": "price", "涨跌幅": "pct_chg",
        "换手率": "turnover", "成交量": "volume",
        "成交额": "amount", "振幅": "amplitude",
        "量比": "vol_ratio",
        "总市值": "total_mv", "流通市值": "float_mv",
        "市盈率-动态": "pe", "市净率": "pb",
    }, inplace=True)
    for c in ["price", "pct_chg", "turnover", "pe", "pb",
              "float_mv", "total_mv"]:
        spot[c] = pd.to_numeric(spot[c], errors="coerce")
    # 剔除ST、科创板、北交所
    before = len(spot)
    spot = spot[~spot["name"].str.contains("ST", na=False)]
    spot = spot[~spot["code"].astype(str).str.startswith("688")]
    spot = spot[~spot["code"].astype(str).str.startswith("92")]
    removed = before - len(spot)
    print(f"{before} 只（剔除ST/科创/北交所{removed}只）→ {len(spot)} 只")

    # ── 2. ROE ────────────────────────────────────────────
    print("[2/3] ROE...", end=" ")
    try:
        yjbb = ak.stock_yjbb_em()
        yjbb.rename(columns={"代码": "code", "净资产收益率": "roe"}, inplace=True)
        yjbb["code"] = yjbb["code"].astype(str).str.zfill(6)
        yjbb["roe"] = pd.to_numeric(yjbb["roe"], errors="coerce")
        n = yjbb["roe"].notna().sum()
    except Exception as e:
        print(f"失败: {e}")
        yjbb = pd.DataFrame(columns=["code", "roe"])
        n = 0
    print(f"{n} 条")

    # ── 3. 合并 + 市值过滤 + 行业 ───────────────────────────
    df = spot.merge(yjbb[["code", "roe"]], on="code", how="left")
    df = df[
        (df["float_mv"] >= MARKET_CAP_MIN) &
        (df["float_mv"] <= MARKET_CAP_MAX)
    ].copy()
    print(f"[3/3] 市值过滤: {len(df)} 只")

    if df.empty:
        print("\n无股票通过市值过滤")
        return

    # 行业：对过滤后的股票获取行业信息
    codes = df["code"].tolist()
    ind_map = load_industry_cache(codes, force=refresh_cache)
    df["industry"] = df["code"].map(ind_map)

    # ── 4. 因子计算 ────────────────────────────────────────
    cols = ["code", "name", "price", "pct_chg", "float_mv",
            "pe", "pb", "roe", "turnover", "industry"]
    factors = df[[c for c in cols if c in df.columns]].copy()

    # 去极值
    factors["roe_w"] = winsorize(factors["roe"])
    factors["ep"] = 1.0 / factors["pe"].replace(0, np.nan)
    factors["ep_w"] = winsorize(factors["ep"])
    factors["pb_w"] = winsorize(factors["pb"])

    # 行业中性化
    has_ind = factors["industry"].notna()
    if has_ind.any():
        factors["roe_neu"] = neutralize(factors["roe_w"].copy(), factors["industry"])
        factors["ep_neu"] = neutralize(factors["ep_w"].copy(), factors["industry"])
        factors["pb_neu"] = neutralize(factors["pb_w"].copy(), factors["industry"])
    else:
        factors["roe_neu"] = factors["roe_w"]
        factors["ep_neu"] = factors["ep_w"]
        factors["pb_neu"] = factors["pb_w"]

    # 标准化
    factors["roe_z"] = zscore(factors["roe_neu"])
    factors["ep_z"] = zscore(factors["ep_neu"])
    factors["pb_z"] = -zscore(factors["pb_neu"])  # PB 负向

    # 综合得分
    factors["score"] = (factors["roe_z"] * 0.40 +
                        factors["ep_z"] * 0.35 +
                        factors["pb_z"] * 0.25)

    factors = factors.sort_values("score", ascending=False).reset_index(drop=True)
    factors["rank"] = range(1, len(factors) + 1)
    top = factors.head(top_n).copy()

    # ── 5. 输出 ────────────────────────────────────────────
    lines = [
        f"因子选股 TOP{top_n}  {datetime.now():%Y-%m-%d %H:%M}",
        f"{'='*55}",
        f"{'#':>3}  {'代码':>6}  {'名称':<6}  {'得分':>5}  "
        f"{'ROE':>5}  {'PE':>5}  {'PB':>5}  {'涨幅':>5}",
        "-" * 55,
    ]

    print(f"\n  TOP {top_n}\n")
    for _, r in top.iterrows():
        roe_s = f"{r['roe']:.1f}" if not pd.isna(r["roe"]) else "N/A"
        pe_s = f"{r['pe']:.1f}" if not pd.isna(r["pe"]) else "N/A"
        pb_s = f"{r['pb']:.2f}" if not pd.isna(r["pb"]) else "N/A"
        pct_s = f"{r['pct_chg']:.1f}%" if not pd.isna(r["pct_chg"]) else "N/A"
        lines.append(
            f"{r['rank']:>3}  {r['code']:>6}  {r['name']:<6}  "
            f"{r['score']:>5.2f}  {roe_s:>5}  {pe_s:>5}  {pb_s:>5}  {pct_s:>5}")
        print(f"  #{r['rank']:>2}  {r['code']}  {r['name']:<5}  "
              f"{r['score']:.2f}  ROE={roe_s}  PE={pe_s}  PB={pb_s}")

    content = "\n".join(lines)

    # 保存桌面
    fpath = os.path.join(OUTPUT_DIR, f"factor_scan_{datetime.now():%Y%m%d}.txt")
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"\n  ✅ 桌面: {fpath}")

    # 推送（Server酱）
    if not save_only and SEND_KEY:
        try:
            data = urllib.parse.urlencode({
                'title': f"因子选股 TOP{top_n}",
                'desp': content.replace("\n", "\n\n"),
            }).encode()
            url = f"https://sctapi.ftqq.com/{SEND_KEY}.send"
            resp = requests.post(
                url, data=data,
                headers={'Content-Type': 'application/x-www-form-urlencoded'},
                timeout=10,
            )
            print(f"  ✅ 微信: {'成功' if resp.status_code == 200 else '失败'}")
        except Exception as e:
            print(f"  ⚠️ 推送: {e}")
    elif not SEND_KEY:
        print("  ⚠️ 未配置 SEND_KEY，跳过推送")

    print(f"\n  耗时: {(datetime.now()-t0).total_seconds():.0f} 秒")

    # 行业分布
    if "industry" in top.columns and top["industry"].notna().any():
        print(f"\n  行业分布（前8）:")
        for ind, cnt in top["industry"].value_counts().head(8).items():
            print(f"    {ind}: {cnt}")

    # 写入通达信自定义板块
    tdx_block_dir = r"C:\new_tdx\T0002\blocknew"
    tdx_lines = []
    for _, r in top.iterrows():
        code = str(r["code"])
        if code.startswith("6"):
            tdx_lines.append(f"1{code}")
        elif code.startswith(("0", "3")):
            tdx_lines.append(f"0{code}")
        elif code.startswith("8"):
            tdx_lines.append(f"2{code}")
    if tdx_lines:
        try:
            blk_path = os.path.join(tdx_block_dir, "因子选股.blk")
            with open(blk_path, "w", encoding="gbk") as f:
                f.write("\n".join(tdx_lines))
            print(f"\n  [TDX] 因子选股.blk: {len(tdx_lines)} 只")
        except Exception as e:
            print(f"\n  [TDX] 写入失败: {e}")

    # 写入 Obsidian
    obs_headers = ["代码", "名称", "得分", "ROE", "PE", "PB", "涨幅", "行业"]
    obs_rows = []
    for _, r in top.iterrows():
        roe_s = f"{r['roe']:.1f}%" if not pd.isna(r.get('roe')) else "N/A"
        pe_s = f"{r['pe']:.1f}" if not pd.isna(r.get('pe')) else "N/A"
        pb_s = f"{r['pb']:.2f}" if not pd.isna(r.get('pb')) else "N/A"
        pct_s = f"{r['pct_chg']:.1f}%" if not pd.isna(r.get('pct_chg')) else "N/A"
        ind_s = str(r.get('industry', '')) if not pd.isna(r.get('industry', '')) else ""
        obs_rows.append([
            str(r['code']), str(r['name']), f"{r['score']:.2f}",
            roe_s, pe_s, pb_s, pct_s, ind_s,
        ])
    conds = f"ROE/EP/PB多因子打分+行业中性化, 市值{int(MARKET_CAP_MIN/1e9)}~{int(MARKET_CAP_MAX/1e9)}亿, 剔除ST/科创板/北交所"
    write_obsidian("因子选股", conds + f" > TOP{top_n}", obs_headers, obs_rows)

    # 写入信号档案
    from signal_archive import save_signals
    sig_list = []
    for _, r in top.iterrows():
        ind_s = str(r.get('industry', '')) if not pd.isna(r.get('industry', '')) else ''
        pct_s = f"{r.get('pct_chg', 0):.2f}" if not pd.isna(r.get('pct_chg', None)) else ''
        sig_list.append({
            'code': str(r['code']),
            'price': pct_s,
            'sector': ind_s,
            'score': f"{r['score']:.2f}",
            'extra': str(r['name']),
        })
    save_signals("因子选股", sig_list)


# ============================================================
#  入口
# ============================================================

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="因子选股")
    parser.add_argument("--top", type=int, default=TOP_N)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--refresh", action="store_true",
                        help="强制刷新行业缓存")
    args = parser.parse_args()
    run_factor_scan(top_n=args.top, save_only=args.save,
                    refresh_cache=args.refresh)
