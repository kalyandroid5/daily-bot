"""Fetch live prices + all-time low/high, write data.json, optionally email a digest."""
import json, os, smtplib, ssl, urllib.parse, urllib.request, xml.etree.ElementTree as ET, datetime as dt
from concurrent.futures import ThreadPoolExecutor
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

TOPICS = {
  "in": {"ipl": "IPL cricket", "india": "Team India cricket", "wpl": "WPL women's premier league", "ranji": "Ranji Trophy",
    "isl": "Indian Super League football", "kabaddi": "Pro Kabaddi", "nat": "India news", "state": "Andhra Pradesh Telangana news",
    "biz": "India business news", "pol": "India politics", "startup": "Indian startups funding", "tolly": "Tollywood",
    "bolly": "Bollywood", "kolly": "Kollywood", "molly": "Mollywood Malayalam cinema", "ott": "OTT releases India",
    "box": "box office collection India", "istart": "Indian startups", "govjobs": "government jobs exam notification India",
    "itjobs": "IT jobs hiring India", "ai": "AI news India", "wx": "", "monsoon": "monsoon IMD forecast",
    "fest": "Indian festivals Panchang", "train": "Indian Railways", "ipo": "IPO GMP India", "mf": "mutual funds SIP India",
    "rbi": "RBI Budget", "fuel": "petrol diesel price India"},
  "world": {"epl": "Premier League", "ucl": "Champions League", "nba": "NBA", "f1": "Formula 1", "tennis": "tennis ATP WTA",
    "us": "US news", "eu": "Europe news", "asia": "Asia news", "climate": "climate change news", "geo": "geopolitics",
    "holly": "Hollywood", "stream": "streaming Netflix new releases", "music": "music news", "kdrama": "K-drama",
    "wai": "AI LLM news", "bigtech": "Big Tech news", "space": "space news NASA", "cyber": "cybersecurity news",
    "wx": "", "travel": "travel advisory airline", "fed": "Federal Reserve interest rates", "oil": "crude oil prices"},
}
DEFAULT_CITY = {"name": "Hyderabad", "lat": 17.385, "lon": 78.487}

def _parse(raw):
    out = []
    for it in ET.fromstring(raw).iter("item"):
        t, src = (it.findtext("title") or "").strip(), (it.findtext("source") or "").strip()
        if not src:
            for ch in it:
                if ch.tag.lower().endswith("source") and ch.text:
                    src = ch.text.strip()
        if src and t.endswith(" - " + src):
            t = t[:-len(src) - 3]
        out.append({"t": t, "l": it.findtext("link") or "", "s": src})
        if len(out) == 3:
            break
    return out

def _get(url):
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Language": "en"}), timeout=20).read()

def feed(q, market):
    hl, gl, ceid, mkt = ("en-IN", "IN", "IN:en", "en-IN") if market == "in" else ("en-US", "US", "US:en", "en-US")
    google = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:3d") + f"&hl={hl}&gl={gl}&ceid={ceid}"
    bing = "https://www.bing.com/news/search?q=" + urllib.parse.quote(q) + f"&format=rss&setmkt={mkt}"
    err = None
    for u in (google, bing):  # Google first, Bing as backup
        try:
            r = _parse(_get(u))
            if r:
                return r
        except Exception as e:
            err = e
    raise ValueError(f"no headlines ({err})")

def weather(c):
    u = (f"https://api.open-meteo.com/v1/forecast?latitude={c['lat']}&longitude={c['lon']}&current=temperature_2m"
         "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=auto")
    j = json.load(urllib.request.urlopen(u, timeout=20)); d = j["daily"]
    t = (f"{c['name']}: {j['current']['temperature_2m']:.0f}°C now, high {d['temperature_2m_max'][0]:.0f}° / "
         f"low {d['temperature_2m_min'][0]:.0f}°, rain chance {d['precipitation_probability_max'][0]}%")
    return [{"t": t, "l": "", "s": "Open-Meteo"}]

def build_news(city):
    news, errs = {"in": {}, "world": {}}, []
    def run(j):
        m, i, q = j
        try:
            return m, i, (weather(city) if i == "wx" else feed(q, m))
        except Exception as e:
            print(f"[warn] news {m}/{i}: {e}"); errs.append(f"{m}/{i}: {e}"); return m, i, []
    jobs = [(m, i, q) for m, d in TOPICS.items() for i, q in d.items()]
    with ThreadPoolExecutor(8) as ex:
        for m, i, r in ex.map(run, jobs):
            if r:
                news[m][i] = r
    return news, errs[:4]

CITY = DEFAULT_CITY

def build_data():
    out = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%d %b %Y %H:%M UTC"), "in": {}, "world": {}}
    for m, items in SYMS.items():
        for id_, (name, tk) in items.items():
            try:
                out[m][id_] = [name] + fetch(tk)
            except Exception as e:  # one bad ticker must not kill the digest
                print(f"[warn] {m}/{id_} ({tk}): {e}")
    out["news"], out["news_errors"] = build_news(CITY)
    return out

def build_email(data, cfg):
    rows, heads = "", ""
    text = f"Subah digest - {data['updated']}\n(stocks: current price, all-time low, all-time high)\n\n"
    for m, label in (("in", "India"), ("world", "World")):
        ids = cfg["tickers"].get(m, [])
        st = [i for i in ids if i in data[m]]
        tp = [i for i in ids if i in data.get("news", {}).get(m, {})]
        if not st and not tp:
            continue
        text += label.upper() + "\n"
        if st:
            rows += f"<tr><td colspan=4><b>{label}</b></td></tr>"
        for i in st:
            n, lo, cu, hi = data[m][i]; c = CUR[m]
            text += f"- {n}: {c}{cu:,} (low {c}{lo:,}, high {c}{hi:,})\n"
            rows += f"<tr><td>{n}</td><td>{c}{cu:,}</td><td>{c}{lo:,}</td><td>{c}{hi:,}</td></tr>"
        for i in tp:
            heads += f"<h4>{label}: {i}</h4><ul>"
            text += f"[{i}]\n"
            for x in data["news"][m][i]:
                link = f"<a href='{x['l']}'>{x['t']}</a>" if x["l"] else x["t"]
                heads += f"<li>{link} <span style='color:#888'>{x['s']}</span></li>"
                text += f"  * {x['t']}\n"
            heads += "</ul>"
        text += "\n"
    table = ("<table cellpadding=6 style='border-collapse:collapse;font-family:sans-serif'>"
             "<tr><th align=left>Name</th><th>Current</th><th>All-time low</th><th>All-time high</th></tr>"
             f"{rows}</table>") if rows else ""
    html = f"<div style='font-family:sans-serif'>{table}{heads}<p style='color:#888'>Updated {data['updated']}. Not investment advice.</p></div>"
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
    CITY = cfg.get("city", DEFAULT_CITY)
    data = build_data()
    json.dump(data, open("data.json", "w"), indent=1, ensure_ascii=False)
    print("data.json written")
    if cfg.get("email_enabled"):
        send(cfg, *build_email(data, cfg)); print("Email sent to", cfg["to"])
    else:
        print("Email is OFF in config.json - nothing sent")
