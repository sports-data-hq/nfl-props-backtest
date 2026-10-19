"""Pull a season of NFL player prop history from EndzoneAPI into data/raw/.

    export ENDZONEAPI_API_KEY=...        # free key: https://endzoneapi.com/signup
    python python/fetch.py               # 5 players per position, about 480 credits
    python python/fetch.py --players 20  # bigger sample
    python python/fetch.py --dry-run     # print the credit cost and stop

Every response is cached as JSON, so a rerun only pays for what is missing.
Players are the season's leaders at each position (get_player_leaders, 5
credits a call); each player's game-by-game line, price and result is one
get_prop_history call (10 credits) per market.
"""
import argparse
import json
import pathlib

from endzoneapi import Client

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

# Which leaders list supplies the players for each market.
MARKETS = {
    "player_pass_yds": [("passing_yards", "QB")],
    "player_rush_yds": [("rushing_yards", "RB")],
    "player_reception_yds": [("receiving_yards", "WR"), ("receiving_yards", "TE")],
    "player_receptions": [("receptions", "WR"), ("receptions", "TE")],
    "player_anytime_td": [("rushing_yards", "RB"), ("receiving_yards", "WR"), ("receiving_yards", "TE")],
}


def cached(path, fetch):
    if path.exists():
        return json.loads(path.read_text())
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=2025, help="Season by the year it starts (2025 = 2025-26)")
    ap.add_argument("--players", type=int, default=5, help="Leaders per position and market")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    lists = sorted({pair for pairs in MARKETS.values() for pair in pairs})
    calls = sum(len(pairs) * a.players for pairs in MARKETS.values())
    print(f"{len(lists)} leaders calls (5 credits) + up to {calls} prop history calls (10 credits) = "
          f"up to {len(lists) * 5 + calls * 10} credits, less whatever is already cached")
    if a.dry_run:
        return

    client = Client()
    leaders = {}
    for stat, pos in lists:
        path = RAW / str(a.season) / f"leaders_{stat}_{pos}.json"
        res = cached(path, lambda: client.get_player_leaders(stat, season=a.season, position=pos, limit=a.players))
        leaders[(stat, pos)] = res["leaders"][: a.players]

    window = dict(from_date=f"{a.season}-09-01", to_date=f"{a.season + 1}-02-28")
    for market, pairs in MARKETS.items():
        for pair in pairs:
            for p in leaders[pair]:
                path = RAW / str(a.season) / market / f"{p['player_id']}.json"
                cached(path, lambda: client.get_prop_history(p["player_id"], market, limit=200, **window))
        print(f"{market}: done")
    print(f"Cached under {RAW / str(a.season)}. Next: python python/analyze.py --season {a.season}")


if __name__ == "__main__":
    main()
