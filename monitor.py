"""Confronta l'ultimo trimestre di tutte le società nei dati XBRL della SEC con un anno prima."""
import datetime as dt, json, os, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

CONTACT = os.environ.get("SEC_CONTACT") or exit("Manca il secret SEC_CONTACT (la tua email)")
MIN_REVENUE = 100e6

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": f"monitor-personale {CONTACT}"})
    for attempt in range(3):
        try:
            time.sleep(0.3)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:
            print("errore", url, e)
            time.sleep(3 * (attempt + 1))
    return None

def frame(tag, period):
    raw = get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/{period}.json")
    return {x["cik"]: x["val"] for x in json.loads(raw)["data"]} if raw else {}

def quarter():
    d = dt.date.today() - dt.timedelta(days=75)
    y, q = d.year, (d.month - 1) // 3
    if q == 0: y, q = y - 1, 4
    if q == 4: q = 3  # il quarto trimestre sta nei bilanci annuali
    return y, q

y, q = quarter()
now, old = f"CY{y}Q{q}", f"CY{y-1}Q{q}"

def revenue(p):
    return {**frame("Revenues", p), **frame("RevenueFromContractWithCustomerExcludingAssessedTax", p)}

rev, rev0 = revenue(now), revenue(old)
inc, inc0 = frame("NetIncomeLoss", now), frame("NetIncomeLoss", old)
debt, debt0 = frame("LongTermDebtNoncurrent", now + "I"), frame("LongTermDebtNoncurrent", old + "I")
raw = get("https://www.sec.gov/files/company_tickers.json")
if not (rev and rev0 and raw):
    exit("Dati SEC non disponibili: tengo i risultati precedenti")

names = {}
for x in json.loads(raw).values():
    names.setdefault(x["cik_str"], (x["ticker"], x["title"]))

rows = []
for cik, r in rev.items():
    r0 = rev0.get(cik, 0)
    if cik not in names or r0 < MIN_REVENUE:
        continue
    growth = (r / r0 - 1) * 100
    good, bad = [], []
    if growth >= 30: good.append(f"ricavi +{growth:.0f}%")
    if growth <= -20: bad.append(f"ricavi {growth:.0f}%")
    if cik in inc and cik in inc0:
        a, b = inc0[cik], inc[cik]
        if a < 0 < b: good.append("torna in utile")
        elif b < 0 < a: bad.append("passa in perdita")
        elif a > 0 and b / a >= 1.5: good.append(f"utile +{(b/a-1)*100:.0f}%")
    if debt0.get(cik, 0) > 0 and debt.get(cik, 0) / debt0[cik] >= 1.5:
        bad.append(f"debito a lungo termine +{(debt[cik]/debt0[cik]-1)*100:.0f}%")
    score = len(good) - len(bad)
    if abs(score) >= 2 or growth >= 60 or growth <= -35:
        t, n = names[cik]
        rows.append(dict(ticker=t, name=n, revenue=r, growth=round(growth, 1),
                         good=good, bad=bad, score=score, news=[]))

rows.sort(key=lambda x: (abs(x["score"]), x["revenue"]), reverse=True)
rows = rows[:40]

for row in rows:
    cik = next(c for c, v in names.items() if v[0] == row["ticker"])
    sub = get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    if sub:
        rec = json.loads(sub)["filings"]["recent"]
        since = (dt.date.today() - dt.timedelta(days=450)).isoformat()
        if any(f == "8-K" and "2.01" in i and d >= since
               for f, i, d in zip(rec["form"], rec["items"], rec["filingDate"])):
            row["bad"].append("ATTENZIONE: acquisizione o cessione recente, confronto forse falsato")
    query = urllib.parse.quote(f'"{row["name"]}" stock when:7d')
    feed = get(f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en")
    if feed:
        try:
            row["news"] = [{"title": i.findtext("title"), "url": i.findtext("link")}
                           for i in ET.fromstring(feed).findall(".//item")[:3]]
        except ET.ParseError:
            pass

try:
    with open("docs/data.json") as f:
        seen = {x["ticker"] for x in json.load(f)["rows"]}
except (OSError, ValueError, KeyError):
    seen = set()

with open("docs/data.json", "w") as f:
    json.dump({"updated": dt.datetime.now(dt.timezone.utc).isoformat(), "quarter": now,
               "checked": len(rev), "rows": rows}, f, ensure_ascii=False)

topic = os.environ.get("NTFY_TOPIC")
new = [x for x in rows if x["ticker"] not in seen]
if topic and new:
    text = "\n".join(f'{x["ticker"]}: {", ".join(x["good"] + x["bad"])}' for x in new[:8])
    try:
        urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{topic}", data=text.encode()), timeout=30)
    except Exception as e:
        print("notifica non inviata", e)
print(len(rev), "controllate,", len(rows), "rilevanti")
