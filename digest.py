"""Fetch live prices + all-time low/high, write data.json, optionally email a digest."""
import json, os, smtplib, ssl, datetime as dt
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import yfinance as yf

SYMS = {
  "in": {
    "nifty": ("Nifty 50", "^NSEI"), "sensex": ("Sensex", "^BSESN"), "banknifty": ("Bank Nifty", "^NSEBANK"),
    "reliance": ("Reliance", "RELIANCE.NS"), "tcs": ("TCS", "TCS.NS"), "hdfc": ("HDFC Bank", "HDFCBANK.NS"),
    "infy": ("Infosys", "INFY.NS"), "sbi": ("SBI", "SBIN.NS"), "itc": ("ITC", "ITC.NS"),
    "tatam": ("Tata Motors", "TATAMOTORS.NS"), "gold": ("Gold BeES (ETF)", "GOLDBEES.NS"), "usdinr": ("USD/INR", "INR=X"),
  },
  "world": {
    "spx": ("S&P 500", "^GSPC"), "ndx": ("Nasdaq 100", "^NDX"), "aapl": ("Apple", "AAPL"), "msft": ("Microsoft", "MSFT"),
    "nvda": ("Nvidia", "NVDA"), "googl": ("Alphabet", "GOOGL"), "amzn": ("Amazon", "AMZN"), "tsla": ("Tesla", "TSLA"),
    "meta": ("Meta", "META"), "gold": ("Gold $/oz", "GC=F"), "btc": ("Bitcoin", "BTC-USD"),
  },
}
CUR = {"in": "₹", "world": "$"}

def fetch(ticker):
    t = yf.Ticker(ticker)
    h = t.history(period="max", auto_adjust=False)
    if h.empty:
        raise ValueError("no history")
    low = float(h["Low"][h["Low"] > 0].min())
    high = float(h["High"].max())
    cur = float(h["Close"].iloc[-1])
    try:
        cur = float(t.fast_info["last_price"])
    except Exception:
        pass
    return [round(low, 2), round(cur, 2), round(max(high, cur), 2)]

def build_data():
    out = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%d %b %Y %H:%M UTC"), "in": {}, "world": {}}
    for m, items in SYMS.items():
        for id_, (name, tk) in items.items():
            try:
                out[m][id_] = [name] + fetch(tk)
            except Exception as e:  # one bad ticker must not kill the digest
                print(f"[warn] {m}/{id_} ({tk}): {e}")
    return out

def build_email(data, cfg):
    rows, text = "", f"Subah digest - {data['updated']}\n(current price, all-time low, all-time high)\n\n"
    for m, label in (("in", "India"), ("world", "World")):
        ids = [i for i in cfg["tickers"].get(m, []) if i in data[m]]
        if not ids:
            continue
        text += label.upper() + "\n"
        rows += f"<tr><td colspan=4><b>{label}</b></td></tr>"
        for i in ids:
            n, lo, cu, hi = data[m][i]; c = CUR[m]
            text += f"- {n}: {c}{cu:,} (low {c}{lo:,}, high {c}{hi:,})\n"
            rows += f"<tr><td>{n}</td><td>{c}{cu:,}</td><td>{c}{lo:,}</td><td>{c}{hi:,}</td></tr>"
        text += "\n"
    html = ("<table cellpadding=6 style='border-collapse:collapse;font-family:sans-serif'>"
            "<tr><th align=left>Name</th><th>Current</th><th>All-time low</th><th>All-time high</th></tr>"
            f"{rows}</table><p style='color:#888'>Updated {data['updated']}. Not investment advice.</p>")
    return text, html

def send(cfg, text, html):
    user, pw = os.environ["GMAIL_USER"], os.environ["GMAIL_APP_PASSWORD"]
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = "Your Subah daily digest", user, cfg["to"]
    msg.attach(MIMEText(text, "plain")); msg.attach(MIMEText(html, "html"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as s:
        s.login(user, pw); s.sendmail(user, [cfg["to"]], msg.as_string())

if __name__ == "__main__":
    cfg = json.load(open("config.json"))
    data = build_data()
    json.dump(data, open("data.json", "w"), indent=1, ensure_ascii=False)
    print("data.json written")
    if cfg.get("email_enabled"):
        send(cfg, *build_email(data, cfg)); print("Email sent to", cfg["to"])
    else:
        print("Email is OFF in config.json - nothing sent")
