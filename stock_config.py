# -*- coding: utf-8 -*-
"""
共享配置 - 所有选股/回测脚本共用
"""
import os

# ----- 路径 -----
TDX_PATH = r"C:\new_tdx"
TDX_BLOCK_DIR = os.path.join(TDX_PATH, "T0002", "blocknew")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STOCK_DIR = r"C:\stock"

# ----- 推送 -----
SEND_KEY = "SCT345585TT8MyPBwj7FymtqfjUlPF7rZJ"  # Server酱

# ----- AI分析 -----
DEEPSEEK_API_KEY = "sk-4c4529ba739a4f58b04d5240f69b90cf"

# ----- 个股基因文件 -----
GENE_FILE = os.path.join(BASE_DIR, "backtest_by_stock.json")
