import os
import time
import requests
import yfinance as yf
from ta.momentum import RSIIndicator
from ta.trend import EMAIndicator, MACD

# ---- Config (set these as environment variables on Railway) ----
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

# Comma-separated Yahoo Finance forex tickers, e.g. EURUSD=X,GBPUSD=X,USDJPY=X
PAIRS = [p.strip() for p in os.environ.get("PAIRS", "EURUSD=X,GBPUSD=X,USDJPY=X").split(",")]

INTERVAL_MINUTES = int(os.environ.get("INTERVAL_MINUTES", "15"))   # how often the bot checks
CANDLE_INTERVAL = os.environ.get("CANDLE_INTERVAL", "15m")          # candle timeframe
LOOKBACK_PERIOD = os.environ.get("LOOKBACK_PERIOD", "5d")           # how much history to pull

# Keeps track of the last signal sent per pair, so we don't spam the same signal repeatedly
last_signal = {}


def send_telegram_message(text: str) -> None:
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML"}
    try:
        r = requests.post(url, data=payload, timeout=10)
        r.raise_for_status()
    except Exception as e:
        print(f"[telegram] send failed: {e}")


def fetch_data(pair: str):
    df = yf.download(pair, period=LOOKBACK_PERIOD, interval=CANDLE_INTERVAL, progress=False)
    if df is None or df.empty:
        return None
    df = df.dropna()
    return df


def compute_signal(df):
    """
    Simple, transparent rule set:
      BUY  -> EMA9 crosses above EMA21, RSI > 50, MACD line > MACD signal line
      SELL -> EMA9 crosses below EMA21, RSI < 50, MACD line < MACD signal line
      Otherwise -> no signal
    """
    if len(df) < 25:
        return None

    close = df["Close"].squeeze()

    ema9 = EMAIndicator(close, window=9).ema_indicator()
    ema21 = EMAIndicator(close, window=21).ema_indicator()
    rsi = RSIIndicator(close, window=14).rsi()
    macd_obj = MACD(close)
    macd_line = macd_obj.macd()
    macd_signal_line = macd_obj.macd_signal()

    prev_diff = ema9.iloc[-2] - ema21.iloc[-2]
    curr_diff = ema9.iloc[-1] - ema21.iloc[-1]

    crossed_up = prev_diff <= 0 and curr_diff > 0
    crossed_down = prev_diff >= 0 and curr_diff < 0

    latest_rsi = float(rsi.iloc[-1])
    latest_macd = float(macd_line.iloc[-1])
    latest_macd_signal = float(macd_signal_line.iloc[-1])
    latest_price = float(close.iloc[-1])

    if crossed_up and latest_rsi > 50 and latest_macd > latest_macd_signal:
        return "BUY", latest_rsi, latest_price
    elif crossed_down and latest_rsi < 50 and latest_macd < latest_macd_signal:
        return "SELL", latest_rsi, latest_price
    return None


def run_once():
    for pair in PAIRS:
        try:
            df = fetch_data(pair)
            if df is None:
                print(f"[{pair}] no data returned")
                continue

            result = compute_signal(df)
            if result:
                direction, rsi_val, price = result
                if last_signal.get(pair) != direction:
                    msg = (
                        f"\U0001F4CA <b>{pair}</b>\n"
                        f"Signal: <b>{direction}</b>\n"
                        f"Price: {price:.5f}\n"
                        f"RSI(14): {rsi_val:.1f}\n"
                        f"Timeframe: {CANDLE_INTERVAL}\n"
                        f"\u26A0\uFE0F Not financial advice \u2014 educational use only."
                    )
                    send_telegram_message(msg)
                    last_signal[pair] = direction
                    print(f"[{pair}] sent {direction} signal")
            else:
                print(f"[{pair}] no signal this check")
        except Exception as e:
            print(f"[{pair}] error: {e}")


if __name__ == "__main__":
    print("Forex signal bot starting...")
    send_telegram_message("\u2705 Forex signal bot is now running.")
    while True:
        run_once()
        time.sleep(INTERVAL_MINUTES * 60)
