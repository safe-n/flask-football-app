"""Badanie LIVE: relacje ESPN minionych meczów -> zwarte zdarzenia (minuta, strona, typ). Uruchamiane tylko w Actions na gałęzi badanie-live."""
import gzip, json, re, sys, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd, requests
sys.path.insert(0, ".")
from fbpred import live
LG = ["E0", "D1", "SP1", "I1", "F1", "N1", "P1"]; START, END, LIMIT = sys.argv[1], sys.argv[2], int(sys.argv[3])
STAT = Counter(); S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 fbpred"
KIND = [("var", r"overturned|goal disallowed|no goal"), ("goal", r"^goal!"), ("own", r"^own goal"), ("saved", r"^attempt saved"), ("wood", r"hits the (bar|post|left post|right post)"),
        ("pen", r"^penalty (saved|missed)"), ("miss", r"^attempt missed"), ("block", r"^attempt blocked"), ("corner", r"^corner,"), ("red", r"second yellow|red card"),
        ("yellow", r"yellow card"), ("fkatt", r"wins a free kick in the attacking half"), ("fkwing", r"wins a free kick on the (left|right) wing"), ("offside", r"^offside,"), ("end1", r"^first half ends")]
KIND = [(k, re.compile(r, re.I)) for k, r in KIND]
def get(url, **p):
    for i in range(3):
        try:
            r = S.get(url, params=p, timeout=15)
            if r.status_code == 200: return r.json()
            if 400 <= r.status_code < 500 and r.status_code != 429: return {"_http": r.status_code}
        except Exception: pass
        time.sleep(2 * (i + 1))
    return {"_http": 0}
def events(lg):
    d = pd.concat([pd.read_csv(f, usecols=["date"]) for f in Path("history").glob(f"{lg}_20*.csv")]).date.astype(str).str[:10].unique()
    days = sorted(x.replace("-", "") for x in d if START <= x <= END)
    if LIMIT: days = days[:: max(1, len(days) // LIMIT)][:LIMIT]
    def day(x):
        j = get(live.URL.format(slug=live.SLUGS[lg]), dates=x); STAT[j.get("_http", 200)] += 1; o = {}
        for e in j.get("events") or []:
            c = (e.get("competitions") or [{}])[0]
            if (((c.get("status") or e.get("status") or {}).get("type")) or {}).get("completed"): o[str(e["id"])] = e["date"]
        return o
    with ThreadPoolExecutor(5) as ex: return {k: v for o in ex.map(day, days) for k, v in o.items()}
def one(a):
    lg, i, date = a; time.sleep(.2)
    j = get(live.SUMMARY.format(slug=live.SLUGS[lg]), event=i)
    if "_http" in j: return {"lg": lg, "id": i, "err": j["_http"]}
    comp = (((j.get("header") or {}).get("competitions")) or [{}])[0]; nm, row = {}, {"lg": lg, "id": i, "date": date}
    for c in comp.get("competitors") or []:
        s = c.get("homeAway"); t = c.get("team") or {}
        nm[s] = [str(t[x]) for x in ("displayName", "shortDisplayName", "name", "location", "nickname") if t.get(x)]
        row[s] = nm[s]; row[s + "_g"] = c.get("score"); row[s + "_l"] = [x.get("displayValue") for x in c.get("linescores") or []]
    ev, un = [], 0
    com = sorted(j.get("commentary") or [], key=lambda x: x.get("sequence") or 0)
    for c in com:
        tx = str(c.get("text") or "").strip(); k = next((k for k, r in KIND if r.search(tx)), None)
        if not k: continue
        t = str((c.get("time") or {}).get("displayValue") or "")
        q = re.search(r"^(?:corner|offside),\s*(.+?)\.\s", tx + " ", re.I) or re.search(r"^own goal by [^,]+,\s*(.+?)\.\s", tx + " ", re.I)
        ns = [q.group(1)] if q else re.findall(r"\(([^()]+)\)", tx)
        sd = next((s[0] for x in ns for s in ("home", "away") if x.strip() in nm.get(s, [])), "")
        if not sd: sd = "?" + "|".join(ns)[:80] if ns else ""
        if (not sd or sd[0] == "?") and k not in ("end1", "var"): un += 1
        ev.append([t, sd, k])
    row.update(ev=ev, un=un, n=len(com)); return row
if __name__ == "__main__":
    todo = []
    for lg in LG:
        e = sorted(events(lg).items(), key=lambda x: x[1]); print(lg, "meczów", len(e), flush=True)
        if LIMIT: e = e[:: max(1, len(e) // LIMIT)][:LIMIT]
        todo += [(lg, i, d) for i, d in e]
    print("dni", dict(STAT), "do pobrania", len(todo), flush=True); t0 = time.time()
    with ThreadPoolExecutor(5) as ex: res = list(ex.map(one, todo))
    print("czas", round(time.time() - t0), "s", flush=True)
    Path("badanie/dane.json.gz").write_bytes(gzip.compress(json.dumps(res, ensure_ascii=False).encode()))
    ok = [r for r in res if "err" not in r]; print("pobrane", len(ok), "błędy", Counter(r.get("err") for r in res if "err" in r))
    print("z relacją", sum(r["n"] > 20 for r in ok), "zdarzenia bez drużyny", sum(r["un"] for r in ok), "z", sum(len(r["ev"]) for r in ok))
