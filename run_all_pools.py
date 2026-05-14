# -*- coding: utf-8 -*-
"""
每日14:40 - 三个股票池依次扫描
分别调用池1/池2/池3的独立脚本，各推荐1只最优
"""
import os, sys, subprocess
from datetime import date
from trading_day import is_trading_day
if not is_trading_day():
    sys.exit(0)

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

BASE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = r"C:\Users\Administrator\Desktop"
SCRIPTS = [
    ("池2 涨停量阳K线买入", "pool_ztlykx.py"),
    ("池3 涨停前日量阴买入", "pool_ztqryx.py"),
]

today = date.today().isoformat()
today_md = today[5:7] + today[8:10]

print("=" * 70)
print("  三个股票池独立扫描 - %s 14:40" % today)
print("=" * 70)

all_output = []
all_output.append("=" * 60)
all_output.append("  三池独立扫描 %s 14:40" % today)
all_output.append("=" * 60)
all_output.append("")

pool_codes = []  # 收集三池推荐股票代码

for name, script in SCRIPTS:
    print("\n")
    path = os.path.join(BASE, script)
    print("  >> 运行 %s ..." % name)
    try:
        result = subprocess.run(
            [sys.executable, path],
            cwd=BASE,
            capture_output=True, text=True, timeout=120,
            encoding='utf-8', errors='replace'
        )
        out = (result.stdout or "") + (result.stderr or "")
        print(out)
        if result.returncode != 0:
            print("  [X] %s 异常退出 (code %d)" % (name, result.returncode))
        all_output.append("-" * 40)
        all_output.append("  [%s]" % name)
        all_output.append("-" * 40)
        for line in out.splitlines():
            stripped = line.strip()
            if stripped and ('推荐' in stripped or '>>' in stripped or '评分' in stripped
                             or '龙虎榜' in stripped or '基因' in stripped
                             or '无符合' in stripped or '为空' in stripped
                             or '目标' in stripped or '止损' in stripped):
                all_output.append("  " + stripped)
            # 提取推荐股票代码
            if '>> 推荐:' in stripped or '>> 推荐 :' in stripped:
                try:
                    code_part = stripped.split('推荐')[1].split(':')[1].strip().split()[0]
                    if code_part not in pool_codes:
                        pool_codes.append(code_part)
                except:
                    pass
        all_output.append("")
    except subprocess.TimeoutExpired:
        all_output.append("  [X] %s 超时" % name)
        print("  [X] %s 超时" % name)
    except Exception as e:
        all_output.append("  [X] %s 异常: %s" % (name, e))
        print("  [X] %s 异常: %s" % (name, e))

all_output.append("=" * 60)
all_output.append("  扫描完毕")
all_output.append("=" * 60)

# 保存到桌面
desk_file = os.path.join(DESKTOP, "三池扫描_%s.txt" % today_md)
try:
    with open(desk_file, 'w', encoding='utf-8') as f:
        f.write('\n'.join(all_output))
    print("\n  [OK] 已保存桌面: %s" % desk_file)
except Exception as e:
    print("\n  [X] 桌面保存失败: %s" % e)

print("\n" + "=" * 70)
print("  三个池扫描完毕（各池已微信推送）")
print("=" * 70)

# 写入通达信板块
TDX_BLOCK_DIR = r"C:\new_tdx\T0002\blocknew"
MARKET_MAP = {'sh': '1', 'sz': '0', 'bj': '2'}

def write_blk(block_name, codes):
    if not codes:
        return
    lines = []
    for fc in codes:
        parts = fc.split('.')
        if len(parts) != 2:
            continue
        pfx, code = parts
        mkt = MARKET_MAP.get(pfx)
        if mkt and len(code) == 6 and code.isdigit():
            lines.append(f"{mkt}{code}")
    if lines:
        fpath = os.path.join(TDX_BLOCK_DIR, f"{block_name}.blk")
        with open(fpath, 'w', encoding='gbk') as f:
            f.write('\n'.join(lines))
        print(f"  [TDX] {block_name}: {len(lines)}只")

# 写三池扫描板块
write_blk("三池扫描", pool_codes)

# 合并每日精选 + 三池扫描 → 今日精选
all_today = []
# 读每日精选
rx_path = os.path.join(TDX_BLOCK_DIR, "每日精选.blk")
if os.path.exists(rx_path):
    with open(rx_path, 'r', encoding='gbk') as f:
        for line in f:
            line = line.strip()
            if line and line not in all_today:
                all_today.append(line)
# 加三池的
for fc in pool_codes:
    parts = fc.split('.')
    if len(parts) == 2:
        mkt = MARKET_MAP.get(parts[0])
        if mkt:
            blk_line = f"{mkt}{parts[1]}"
            if blk_line not in all_today:
                all_today.append(blk_line)

if all_today:
    fpath = os.path.join(TDX_BLOCK_DIR, "今日精选.blk")
    with open(fpath, 'w', encoding='gbk') as f:
        f.write('\n'.join(all_today))
    # 同时写入 JRJX.blk（通达信自定义板块）
    fpath2 = os.path.join(TDX_BLOCK_DIR, "JRJX.blk")
    with open(fpath2, 'w', encoding='gbk') as f:
        f.write('\n'.join(all_today))
    print(f"  [TDX] 今日精选: {len(all_today)}只 (每日精选+三池扫描)")

# 写入 Obsidian
from obsidian_logger import write_obsidian
obs_headers = ["股票代码", "来源池"]
obs_rows = [[c, "三池独立扫描"] for c in pool_codes] if pool_codes else []
conds = "池1(涨停量阴线买入)+池2(涨停量阳K线买入)+池3(涨停前日量阴线买入) 三池独立扫描"
extra = "各池子明细见: 三池扫描_%s.txt" % today_md if pool_codes else None
write_obsidian("三池独立扫描", conds, obs_headers, obs_rows, extra_md=extra)

# 写入信号档案
if pool_codes:
    from signal_archive import save_signals
    sig_list = [{'code': c, 'sector': '', 'extra': '三池独立扫描'} for c in pool_codes]
    save_signals("三池扫描", sig_list)
