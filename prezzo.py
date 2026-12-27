import json, time, urllib.request

with open("docs/data.json") as f:
    data = json.load(f)

for r in data["rows"]:
    r["verdict"], r["why"] = "Dati insufficienti", "Storico dei prezzi non disponibile."
    try:
        time.sleep(1)
        url = f'https://query1.finance.yahoo.com/v8/finance/chart/{r["ticker"]}?range=1y&interval=1wk'
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as res:
            c = json.load(res)["chart"]["result"][0]
        hist = [round(x, 2) for x in c["indicators"]["quote"][0]["close"] if x]
        price = c["meta"]["regularMarketPrice"]
        r.update(price=price, currency=c["meta"]["currency"], history=hist)
        if len(hist) < 40:
            continue
        avg = sum(hist[-40:]) / 40
        gap = (price / avg - 1) * 100
        trend = f"Il prezzo è {abs(gap):.0f}% {'sopra' if gap > 0 else 'sotto'} la media di 40 settimane."
        if any(x.startswith("ATTENZIONE") for x in r["bad"]):
            r["verdict"], r["why"] = "Aspettare", "I bilanci non sono confrontabili. " + trend
        elif r["score"] > 0 and 0 < gap <= 30:
            r["verdict"], r["why"] = "Comprare", "Conti in miglioramento e prezzo in salita senza eccessi. " + trend
        elif r["score"] < 0 and gap < 0:
            r["verdict"], r["why"] = "Vendere", "Conti in peggioramento e prezzo in calo. " + trend
        else:
            r["verdict"], r["why"] = "Aspettare", "Conti e prezzo non danno un segnale netto. " + trend
    except Exception as e:
        print(r["ticker"], e)

with open("docs/data.json", "w") as f:
    json.dump(data, f, ensure_ascii=False)
