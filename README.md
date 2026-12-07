# NFL player props backtest (Python and R)

How did NFL player props do against what actually happened in the 2025 season? This repo pulls each player's closing line, price and stat line game by game from [EndzoneAPI](https://endzoneapi.com), then asks four questions:

1. Are the closing prices calibrated: does a 55% over actually hit 55% of the time?
2. How often does each market go over, and how has every over line and every under line resolved against the result?
3. When the line moves between open and close, does the result follow the move?
4. On anytime touchdown props, do favourites and longshots score as often as their price says?

The same analysis is written twice, in [Python](python/) and [R](r/), on one shared cache, and both produce the same numbers.

## What 2025 showed

The run below covers 4,353 player-games, 126 players (the season's leaders at each position, 30 per list) and five markets. Lines and prices are the median closing line across books.

![Calibration](results/calibration.png)

**The closing prices were well calibrated.** For 2,869 over/under bets, we took the books' chance of the over with the margin removed and grouped the bets by it. In every group with a real sample, the over hit within one or two points of that chance.

| Books' chance of the over | Bets | Implied | Hit |
|---|---:|---:|---:|
| 40% to 45% | 225 | 43.2% | 44.0% |
| 45% to 50% | 1,223 | 49.2% | 48.9% |
| 50% to 55% | 1,202 | 51.1% | 51.1% |
| 55% to 60% | 192 | 56.8% | 58.3% |

**Overs and unders split about evenly, so every over line and every under line resolved close to even against the result.**

| Market | Games | Over rate (95% CI) | Avg line | Avg actual | Median actual | Always over | Always under |
|---|---:|---:|---:|---:|---:|---:|---:|
| Passing yards | 446 | 52.2% (47.6 to 56.8) | 227.6 | 230.7 | 234.5 | -2.1% | -10.2% |
| Rushing yards | 504 | 49.6% (45.3 to 54.0) | 58.9 | 65.1 | 58.5 | -7.2% | -5.0% |
| Receiving yards | 950 | 49.9% (46.7 to 53.1) | 49.1 | 54.5 | 46.0 | -6.6% | -5.4% |
| Receptions | 969 | 49.4% (46.3 to 52.6) | 4.4 | 4.5 | 4.0 | -6.4% | -5.7% |

"Always over" and "always under" are the return per 1-unit bet at the closing prices.

**Averages beat the lines but medians didn't.** Receiving yards averaged 54.5 against a 49.1 line, yet only 49.9% went over. Yardage is skewed: a few big games pull the average up while the typical game sits under the line. A model that projects a player's average yards and compares it with the line will lean over for exactly this reason.

**Results leaned with the line move, a little.** When the line rose from open to close, the over hit 53.8% of 442 bets (49.2% to 58.4%). When it fell, the over hit 47.5% of 362 (42.4% to 52.7%). That is consistent with the closing line being the sharper one. It is not an edge at closing prices, because you only see the move after it has happened.

![Anytime TD](results/anytime_td.png)

**On anytime touchdowns, short favourites scored less often than their price implied.** Players at -150 or shorter scored in 57.9% of 126 games against 65.3% implied. Longshots past +400 scored in 24.1% of 79 games against 15.2% implied. That is 19 touchdowns, with an interval of 16% to 35%: far too few to bet on, and a good example of why the intervals are printed.

### Read this before trusting any of it

- **One season, picked with hindsight.** The players are the season's leaders, chosen after the season ended, so the sample leans toward players who had good years. Pick players the way you would have before the games.
- **The closing line is the median across books.** Shopping for the best price would change every return figure here. Pass `bookmaker` to `get_prop_history` to test one book.
- **This is a description, not a strategy.** Nothing here was tested out of sample.

## Run it

You need a free EndzoneAPI key ([sign up](https://endzoneapi.com/signup); 500 free credits a month). The default fetch uses 5 players per list and stays inside the free credits: about 480. Responses are cached under `data/` (ignored by git), so a rerun only pays for what is missing.

**Python** (3.9+)

```bash
pip install -r python/requirements.txt
export ENDZONEAPI_API_KEY=sk_live_...
python python/fetch.py --dry-run      # prints the credit cost
python python/fetch.py                # --players 30 for the sample above
python python/analyze.py              # tables to stdout, CSVs and charts to results/
```

**R** (4.1+; packages httr2, jsonlite, dplyr, purrr, ggplot2, readr, tidyr)

```r
Sys.setenv(ENDZONEAPI_API_KEY = "sk_live_...")
```

```bash
Rscript r/fetch.R          # Rscript r/fetch.R 30 for the sample above
Rscript r/analyze.R        # results/r/
```

Either language can analyse a cache the other fetched.

## How the data is fetched

Two EndzoneAPI tools do all of it:

- `get_player_leaders` picks the players: passing yards for QBs, rushing yards for RBs, receiving yards and receptions for WRs and TEs. Each call costs 5 credits.
- `get_prop_history` returns one player's season in one market: each game's opening and closing line, the over and under prices, what he recorded, and whether it went over, under or pushed. Each call costs 10 credits for up to 200 games.

The markets used here are passing yards, rushing yards, receiving yards, receptions and anytime touchdown. The API also has passing touchdowns, completions, attempts, interceptions and carries, from the 2023 season. Add them to `MARKETS` in either fetch script.

Only aggregate results are committed. The raw lines and prices stay in your local cache.

## License

Code: MIT. Player statistics in EndzoneAPI's data come from nflverse (github.com/nflverse), licensed CC BY 4.0.
