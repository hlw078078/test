# -*- coding: utf-8 -*-
"""
盘中盯盘 - 每5分钟检查持仓股，触价自动微信提醒
"""
import urllib.request, json, time, os

SEND_KEY = "SCT345585TT8MyPBwj7FymtqfjUlPF7rZJ"

# 当前持仓监控
WATCH = {
    "sh603177": {"name": "德创环保", "cost": 11.82, "target": 12.90, "stop": 11.50},
    "sh605365": {"name": "立达信",   "cost": 30.65, "target": 32.00, "stop": 28.50},
}

LOG_FILE = r"C:\Users\Administrator\monitor_log.txt"

def log(msg):
    with open(LOG_FILE, "a") as f:
        f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")

def send_alert(title, msg):
    try:
        data = urllib.parse.urlencode({"title": title, "desp": msg}).encode()
        req = urllib.request.Request(
            f"https://sctapi.ftqq.com/{SEND_KEY}.send",
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        urllib.request.urlopen(req, timeout=10)
        log(f"推送成功: {title}")
    except Exception as e:
        log(f"推送失败: {e}")

def fetch_prices(codes):
    """批量获取实时价，输入 ['sh603177','sh605365']"""
    ids = ",".join([f"1.{c}" for c in codes])
    url = f"http://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&fields=f2,f3,f4&secids={ids}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        res = urllib.request.urlopen(req, timeout=10).read()
        data = json.loads(res.decode("utf-8"))
        result = {}
        for item in data.get("data", {}).get("diff", []):
            code = item.get("code", "")
            result[code] = {
                "price": item.get("f2", 0),
                "change": item.get("f3", 0),
            }
        return result
    except Exception as e:
        log(f"获取行情失败: {e}")
        return {}

def main():
    log("=== 开始盯盘 ===")

    # 已经触发的警报（避免重复推送）
    alerted_file = r"C:\Users\Administrator\.monitor_alerted.json"
    alerted = {}
    if os.path.exists(alerted_file):
        try:
            alerted = json.load(open(alerted_file))
        except:
            alerted = {}

    prices = fetch_prices(list(WATCH.keys()))
    if not prices:
        return

    for code, info in WATCH.items():
        name = info["name"]
        cost = info["cost"]
        target = info["target"]
        stop = info["stop"]

        if code not in prices or not prices[code]["price"]:
            continue

        p = prices[code]["price"]
        chg = prices[code]["change"]
        profit = (p / cost - 1) * 100

        # 触价检查
        if p >= target and not alerted.get(f"{code}_target"):
            send_alert(f"{name} 触达止盈!",
                       f"{name}({code[2:]})\n现价: {p:.2f} (+{profit:.1f}%)\n目标: {target:.2f}\n建议: 卖出")
            alerted[f"{code}_target"] = 1

        if p <= stop and not alerted.get(f"{code}_stop"):
            send_alert(f"{name} 触达止损!",
                       f"{name}({code[2:]})\n现价: {p:.2f} ({profit:.1f}%)\n止损: {stop:.2f}\n建议: 立即卖出")
            alerted[f"{code}_stop"] = 1

        log(f"{name} {p:.2f} {chg:+.1f}% 盈亏{profit:+.1f}%")

    json.dump(alerted, open(alerted_file, "w"))

if __name__ == "__main__":
    main()
