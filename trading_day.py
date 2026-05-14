"""A股交易日判断工具 — 缓存新浪交易日历，非交易日自动退出"""
import os, json, sys
from datetime import date, datetime
from pathlib import Path

_CACHE_FILE = Path(__file__).parent / ".trading_days_cache.json"
_CACHE_MAX_AGE = 86400 * 7  # 缓存有效期7天


def is_trading_day(today: date = None) -> bool:
    """检查今天是否为A股交易日"""
    # 环境变量 FORCE_TRADING_DAY=1 时跳过检查（用于手动执行）
    if os.environ.get("FORCE_TRADING_DAY") == "1":
        return True

    if today is None:
        today = date.today()

    # 周末快速排除
    if today.weekday() >= 5:
        return False

    # 尝试从缓存读取
    trading_days = _load_cache()
    if trading_days is not None:
        return today.isoformat() in trading_days

    # 缓存缺失/过期 → 在线获取
    try:
        trading_days = _fetch_trading_days()
        if trading_days is not None:
            _save_cache(trading_days)
            return today.isoformat() in trading_days
    except Exception:
        pass

    # 接口异常时放行（不阻塞正常交易）
    return True


def _load_cache():
    if _CACHE_FILE.exists():
        try:
            data = json.loads(_CACHE_FILE.read_text(encoding="utf-8"))
            if datetime.now().timestamp() - data["ts"] < _CACHE_MAX_AGE:
                return set(data["days"])
        except Exception:
            pass
    return None


def _save_cache(days: set):
    try:
        _CACHE_FILE.write_text(
            json.dumps({"ts": datetime.now().timestamp(), "days": list(days)}, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass


def _fetch_trading_days():
    """用 AKShare 获取交易日历（含解密），结果缓存到本地"""
    import akshare as ak
    df = ak.tool_trade_date_hist_sina()
    return set(df["trade_date"].astype(str).tolist())


if __name__ == "__main__":
    if is_trading_day():
        print("[OK] Today is a trading day")
    else:
        print("[SKIP] Today is NOT a trading day -- exit")
