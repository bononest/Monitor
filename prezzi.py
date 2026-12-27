import json, os, time, urllib.request

with open("docs/data.json") as f:
    data = json.load(f)

def fetch(url, agent):
    time.sleep(0.5)
    req = urllib.request.Request(url, headers={"User-Agent": agent})
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.load(res)

SEC = f'monitor-personale {os.environ["SEC_CONTACT"]}'

def frame(tag, unit, period):
    try:
        url = f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/{unit}/{period}.json"
        return {x["cik"]: x["val"] for x in fetch(url, SEC)["data"]}
    except Exception as e:
        print(tag, period, e)
        return {}

y, q = int(data["quarter"][2:6]), int(data["quarter"][-1])
year = frame("NetIncomeLoss", "USD", f"CY{y-1}")
new = [frame("NetIncomeLoss", "USD", f"CY{y}Q{i}") for i in range(1, q + 1)]
old = [frame("NetIncomeLoss", "USD", f"CY{y-1}Q{i}") for i in range(1, q + 1)]
shares = frame("WeightedAverageNumberOfDilutedSharesOutstanding", "shares", data["quarter"])
ciks = {}
try:
    for x in fetch("https://www.sec.gov/files/company_tickers.json", SEC).values():
        ciks[x["ticker"]] = x["cik_str"]
except Exception as e:
    print(e)

for r in data["rows"]:
    r["verdict"], r["why"] = "Dati insufficienti", "Storico dei prezzi non disponibile."
    try:
        url = f'https://query1.finance.yahoo.com/v8/finance/chart/{r["ticker"]}?range=1y&interval=1wk'
        c = fetch(url, "Mozilla/5.0")["chart"]["result"][0]
        hist = [round(x, 2) for x in c["indicators"]["quote"][0]["close"] if x]
        price = c["meta"]["regularMarketPrice"]
        r.update(price=price, currency=c["meta"]["currency"], history=hist)
        if len(hist) < 40:
            continue
        gap = (price / (sum(hist[-40:]) / 40) - 1) * 100
        trend = f"Il prezzo è {abs(gap):.0f}% {'sopra' if gap > 0 else 'sotto'} la media di 40 settimane."
        cik, pe = ciks.get(r["ticker"]), None
        if r["currency"] == "USD" and shares.get(cik) and all(cik in d for d in [year] + new + old):
            income = year[cik] + sum(d[cik] for d in new) - sum(d[cik] for d in old)
            pe = price / (income / shares[cik]) if income > 0 else -1
        if pe is None:
            value = " Prezzo/utili non disponibile."
        elif pe < 0:
            value = " In perdita negli ultimi 12 mesi."
        else:
            value = f" Prezzo/utili: {pe:.1f}."
        if any(x.startswith("ATTENZIONE") for x in r["bad"]):
            r["verdict"], why = "Aspettare", "I bilanci non sono confrontabili."
        elif r["score"] > 0 and 0 < gap <= 30 and pe and 0 < pe <= 25:
            r["verdict"], why = "Comprare", "Conti in miglioramento, prezzo sopra la media di non oltre il 30% e non caro rispetto agli utili."
        elif r["score"] < 0 and gap < 0:
            r["verdict"], why = "Vendere", "Conti in peggioramento e prezzo in calo."
        else:
            r["verdict"], why = "Aspettare", "Non tutte le condizioni sono soddisfatte."
        r["why"] = f"{why} {trend}{value}"
    except Exception as e:
        print(r["ticker"], e)

with open("docs/data.json", "w") as f:
    json.dump(data, f, ensure_ascii=False)
