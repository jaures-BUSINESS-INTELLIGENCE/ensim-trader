import csv, json, os, time
import statistics as st
import requests

MARKET_URL = "https://raw.githubusercontent.com/exofri/ensim-trade-center/refs/heads/main/docs/data/market.json"
HOLDINGS_URL = "https://raw.githubusercontent.com/exofri/ensim-trade-center/refs/heads/main/traders/franck/holdings.json"

MIN_MONEY_RESERVE = 50  # on ne depense jamais sous cette reserve

# Reglages choisis par backtest (voir scripts/backtest.py et scripts/grid.py)
# n = taille de la fenetre, k = sensibilite (petit k = signal plus fort),
# bias = petit signal d'achat ajoute en permanence
PARAMS = {
    "A": {"n": 50, "k": 1.0, "bias": 0.0},
    "B": {"n": 75, "k": 3.0, "bias": 0.1},
    "C": {"n": 25, "k": 1.0, "bias": 0.0},
}

# Journal des decisions (lu plus tard par le tableau de bord)
LOG_PATH = "docs/data/decision_log.csv"
LOG_FIELDS = ["run_at", "market_t", "product", "price", "z", "raw_signal",
              "decision", "reason", "money", "units", "total_value"]

def fetch_json(url):
    resp = requests.get(url, timeout=(10, 20))
    resp.raise_for_status()
    return resp.json()

def clip(x):
    return max(-1.0, min(1.0, x))

def z_score(prices, n):
    window = prices[-n:]
    std = st.pstdev(window)
    if std == 0:
        return 0.0
    return (prices[-1] - st.mean(window)) / std

def compute_signal(prices, product):
    p = PARAMS[product]
    if len(prices) < p["n"]:
        return 0.0                     # pas assez d'historique : on ne fait rien
    z = z_score(prices, p["n"])
    return clip(-z / p["k"] + p["bias"])

def apply_budget_guard(raw_signal, money, price, reserve=MIN_MONEY_RESERVE):
    if raw_signal <= 0:
        return raw_signal
    if money <= reserve:
        return 0.0
    max_affordable_units = (money - reserve) / price
    desired_units = 100 * raw_signal
    if desired_units <= max_affordable_units:
        return raw_signal
    return round(max_affordable_units / 100, 3)

def build_reason(product, prices, raw, final):
    n = PARAMS[product]["n"]
    if len(prices) < n:
        return "historique insuffisant : aucun ordre"
    z = z_score(prices, n)
    position = "au-dessus de" if z > 0 else "sous"
    action = "vente" if final < 0 else ("achat" if final > 0 else "aucun ordre")
    note = " (limite par le garde-fou)" if abs(final - round(raw, 3)) > 1e-9 else ""
    return f"z={z:+.2f} sur {n} pas : prix {position} sa moyenne -> {action}{note}"

def last_logged_t(path):
    """Dernier market_t deja note dans le journal (None si le journal n'existe pas)."""
    if not os.path.exists(path):
        return None
    last = None
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            last = row["market_t"]
    return last

def append_log(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new_file = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerows(rows)

def main():
    market = fetch_json(MARKET_URL)
    holdings = fetch_json(HOLDINGS_URL)
    products = market["products"]
    history = market["history"]
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    market_t = str(history[-1]["t"]) if history else ""

    total_value = holdings["money"] + sum(
        holdings["products"][p] * history[-1][p] for p in products) if history else holdings["money"]

    decision = {}
    log_rows = []
    for p in products:
        prices = [row[p] for row in history]
        raw = compute_signal(prices, p)
        # on ne vend pas plus d'unites qu'on n'en possede
        units_held = holdings["products"][p]
        raw = max(raw, -units_held / 100)
        current_price = prices[-1] if prices else 0
        final = round(apply_budget_guard(raw, holdings["money"], current_price), 3)
        decision[p] = final
        n = PARAMS[p]["n"]
        z = z_score(prices, n) if len(prices) >= n else 0.0
        log_rows.append({
            "run_at": now, "market_t": market_t, "product": p,
            "price": current_price, "z": round(z, 3), "raw_signal": round(raw, 3),
            "decision": final, "reason": build_reason(p, prices, raw, final),
            "money": round(holdings["money"], 2), "units": units_held,
            "total_value": round(total_value, 2),
        })

    decision["updated_at"] = now
    with open("decision.json", "w") as f:
        json.dump(decision, f, indent=2)
    print(f"Wrote decision.json: {decision}")

    # un seul enregistrement par tick du marche (le workflow tourne plus souvent)
    if last_logged_t(LOG_PATH) != market_t:
        append_log(LOG_PATH, log_rows)
        print(f"Journal : {len(log_rows)} lignes ajoutees pour le pas {market_t}")
    else:
        print(f"Journal : pas {market_t} deja note, rien ajoute")

if __name__ == "__main__":
    main()
