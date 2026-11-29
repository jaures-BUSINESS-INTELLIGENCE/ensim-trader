import csv, os, time
import requests

MARKET_URL = "https://raw.githubusercontent.com/exofri/ensim-trade-center/refs/heads/main/docs/data/market.json"
TRADERS_BASE = "https://raw.githubusercontent.com/exofri/ensim-trade-center/refs/heads/main/traders/"

# nom de base de chaque trader ; on essaie les ecritures avec "_" et avec "-"
TRADERS = ["franck", "random_trader", "random_buyer", "random_seller"]

LOG_PATH = "docs/data/baselines_log.csv"
LOG_FIELDS = ["run_at", "market_t", "trader", "money", "A", "B", "C", "total_value"]

def fetch_json(url):
    resp = requests.get(url, timeout=(10, 20))
    resp.raise_for_status()
    return resp.json()

def fetch_holdings(name):
    """Essaie le nom tel quel, puis avec _ remplace par - (et inversement)."""
    variants = [name, name.replace("_", "-"), name.replace("-", "_")]
    seen = []
    for v in variants:
        if v in seen:
            continue
        seen.append(v)
        try:
            return v, fetch_json(f"{TRADERS_BASE}{v}/holdings.json")
        except Exception:
            continue
    return None, None

def logged_keys(path):
    """Ensemble des (market_t, trader) deja notes."""
    keys = set()
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                keys.add((row["market_t"], row["trader"]))
    return keys

def main():
    market = fetch_json(MARKET_URL)
    last = market["history"][-1]
    market_t = str(last["t"])
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    done = logged_keys(LOG_PATH)

    rows = []
    for name in TRADERS:
        found, h = fetch_holdings(name)
        if h is None:
            print(f"ATTENTION : holdings introuvables pour {name}")
            continue
        label = name.replace("-", "_")
        if (market_t, label) in done:
            continue
        units = h["products"]
        total = h["money"] + sum(units[p] * last[p] for p in ("A", "B", "C"))
        rows.append({"run_at": now, "market_t": market_t, "trader": label,
                     "money": round(h["money"], 2),
                     "A": round(units["A"], 2), "B": round(units["B"], 2), "C": round(units["C"], 2),
                     "total_value": round(total, 2)})
        print(f"{label} (dossier {found}) : valeur totale {total:.1f}")

    if rows:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        new_file = not os.path.exists(LOG_PATH)
        with open(LOG_PATH, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
            if new_file:
                w.writeheader()
            w.writerows(rows)
        print(f"{len(rows)} lignes ajoutees pour le pas {market_t}")
    else:
        print(f"Pas {market_t} deja note, rien ajoute")

if __name__ == "__main__":
    main()
