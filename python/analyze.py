"""Backtest a season of NFL player props from the cache fetch.py wrote.

    python python/analyze.py --season 2025

Writes CSV tables and charts to results/. Uses closing lines and prices
(the median across books) and what each player actually recorded.
"""
import argparse
import json
import math
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
LABELS = {
    "player_pass_yds": "Passing yards",
    "player_rush_yds": "Rushing yards",
    "player_reception_yds": "Receiving yards",
    "player_receptions": "Receptions",
    "player_anytime_td": "Anytime TD",
}


def implied(odds):
    """American odds to the probability they imply (the book's margin still in)."""
    if odds is None or (isinstance(odds, float) and math.isnan(odds)):
        return float("nan")
    return 100 / (odds + 100) if odds > 0 else -odds / (-odds + 100)


def profit(odds, result):
    """Profit on a 1-unit bet at American odds: win, push (0) or loss (-1)."""
    if result == "push":
        return 0.0
    if result != "win":
        return -1.0
    return odds / 100 if odds > 0 else 100 / -odds


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def load(season):
    rows = []
    for market in LABELS:
        for f in sorted((ROOT / "data" / "raw" / str(season) / market).glob("*.json")):
            d = json.loads(f.read_text())
            for g in d.get("games", []):
                if g.get("result") in ("over", "under", "push"):
                    rows.append({"market": market, "player": d["player_name"], **g})
    df = pd.DataFrame(rows)
    # A player who is a leader at two positions' lists appears once per market.
    return df.drop_duplicates(["market", "player", "game_id"])


def summary(df):
    out = []
    for m, g in df.groupby("market"):
        graded = g[g.result != "push"]
        k, n = int((graded.result == "over").sum()), len(graded)
        lo, hi = wilson(k, n)
        overs = pd.Series([profit(o, "win" if r == "over" else "loss") for o, r in zip(graded.over_odds, graded.result)])
        unders = pd.Series([profit(u, "win" if r == "under" else "loss") if pd.notna(u) else float("nan") for u, r in zip(graded.under_odds, graded.result)])
        out.append({
            "market": LABELS[m], "players": g.player.nunique(), "games": len(g), "overs": k, "over_rate": round(k / n, 3),
            "over_rate_95ci": f"{lo:.3f}-{hi:.3f}",
            "avg_line": round(g.line.mean(), 1) if g.line.notna().any() else None,
            "avg_actual": round(g.actual.mean(), 1),
            "median_actual": round(g.actual.median(), 1),
            "roi_always_over": round(overs.mean(), 3), # Books rarely post a "no" price on anytime TD, so always-under is not a bet you could make.
            "roi_always_under": None if m == "player_anytime_td" else round(unders.mean(), 3),
        })
    return pd.DataFrame(out).sort_values("games", ascending=False)


def calibration(df):
    """Over/under markets: the books' no-margin chance of the over against how often it hit."""
    g = df[(df.market != "player_anytime_td") & (df.result != "push") & df.over_odds.notna() & df.under_odds.notna()].copy()
    po, pu = g.over_odds.map(implied), g.under_odds.map(implied)
    g["p_over"] = po / (po + pu)
    g["hit"] = (g.result == "over").astype(int)
    g["bucket"] = pd.cut(g.p_over, [0, 0.4, 0.45, 0.5, 0.55, 0.6, 1])
    t = g.groupby("bucket", observed=True).agg(bets=("hit", "size"), implied=("p_over", "mean"), actual=("hit", "mean")).reset_index()
    t["bucket"] = t.bucket.astype(str)
    return t.round(3)


def line_moves(df):
    g = df[(df.market != "player_anytime_td") & (df.result != "push") & df.open_line.notna()].copy()
    g["move"] = (g.line - g.open_line).map(lambda m: "line up" if m > 0 else "line down" if m < 0 else "no move")
    t = g.groupby("move").agg(bets=("result", "size"), overs=("result", lambda r: int((r == "over").sum()))).reset_index()
    t["over_rate"] = t.overs / t.bets
    t["over_rate_95ci"] = [("%.3f-%.3f" % wilson(k, n)) for k, n in zip(t.overs, t.bets)]
    return t.round(3)


def anytime(df):
    g = df[(df.market == "player_anytime_td") & df.over_odds.notna()].copy()
    g["implied"] = g.over_odds.map(implied)
    g["scored"] = (g.result == "over").astype(int)
    g["profit"] = [profit(o, "win" if s else "loss") for o, s in zip(g.over_odds, g.scored)]
    g["price"] = pd.cut(g.over_odds, [-1000, -150, 100, 200, 400, 5000], labels=["-150 or shorter", "-149 to +100", "+101 to +200", "+201 to +400", "longer than +400"])
    t = g.groupby("price", observed=True).agg(bets=("scored", "size"), implied=("implied", "mean"), scored=("scored", "mean"), roi=("profit", "mean")).reset_index()
    t["scored_95ci"] = [("%.3f-%.3f" % wilson(round(r * n), n)) for r, n in zip(t.scored, t.bets)]
    t["price"] = t.price.astype(str)
    return t.round(3)


def charts(cal, s, td, out):
    fig, ax = plt.subplots(figsize=(5.5, 5))
    ax.plot([0.3, 0.7], [0.3, 0.7], color="#999", lw=1, ls="--", label="perfectly priced")
    ax.scatter(cal.implied, cal.actual, s=cal.bets / cal.bets.max() * 400 + 20, color="#1f6f43", alpha=0.8)
    for _, r in cal.iterrows():
        ax.annotate(f"n={r.bets}", (r.implied, r.actual), textcoords="offset points", xytext=(6, -10), fontsize=8)
    ax.set(xlabel="Books' chance of the over (margin removed)", ylabel="How often the over hit", title="Are NFL player props priced right?")
    ax.legend(loc="upper left", frameon=False)
    fig.tight_layout()
    fig.savefig(out / "calibration.png", dpi=150)

    s = s[s.market != LABELS["player_anytime_td"]]
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    ax.barh(s.market, s.over_rate, color="#1f6f43")
    ax.axvline(0.5, color="#999", ls="--", lw=1)
    for i, r in enumerate(s.itertuples()):
        ax.text(r.over_rate + 0.005, i, f"{r.over_rate:.1%} of {r.games}", va="center", fontsize=8)
    ax.set(xlim=(0.3, 0.7), xlabel="Share of games that went over the closing line", title="Over rate by market")
    fig.tight_layout()
    fig.savefig(out / "over_rate.png", dpi=150)

    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    x = range(len(td))
    ax.bar([i - 0.2 for i in x], td.implied, width=0.4, color="#9bb8a6", label="price implied (margin in)")
    ax.bar([i + 0.2 for i in x], td.scored, width=0.4, color="#1f6f43", label="actually scored")
    for i, r in enumerate(td.itertuples()):
        ax.text(i + 0.2, r.scored + 0.01, f"n={r.bets}", ha="center", fontsize=8)
    ax.set_xticks(list(x), td.price, fontsize=8)
    ax.set(ylabel="Share of games", title="Anytime TD: price against result")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "anytime_td.png", dpi=150)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=2025)
    a = ap.parse_args()
    df = load(a.season)
    if df.empty:
        raise SystemExit("No cached data: run python/fetch.py first.")
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    tables = {"summary": summary(df), "calibration": calibration(df), "line_moves": line_moves(df), "anytime_td": anytime(df)}
    for name, t in tables.items():
        t.to_csv(out / f"{name}.csv", index=False)
        print(f"\n## {name}\n")
        print(t.to_string(index=False))
    charts(tables["calibration"], tables["summary"], tables["anytime_td"], out)
    print(f"\n{len(df)} player-games, {df.player.nunique()} players. Tables and charts in {out}")


if __name__ == "__main__":
    main()
