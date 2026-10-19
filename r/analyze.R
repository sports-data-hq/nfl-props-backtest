# Backtest a season of NFL player props from the cache fetch.R (or fetch.py) wrote.
#
#   Rscript r/analyze.R 2025
#
# Same tables as python/analyze.py, written to results/r/ with ggplot2 charts.
# Packages: jsonlite, dplyr, purrr, ggplot2, readr.

suppressPackageStartupMessages({ library(jsonlite); library(dplyr); library(purrr); library(ggplot2); library(readr) })

args <- commandArgs(trailingOnly = TRUE)
season <- if (length(args) >= 1) as.integer(args[1]) else 2025L
out <- file.path("results", "r")
dir.create(out, recursive = TRUE, showWarnings = FALSE)

labels <- c(player_pass_yds = "Passing yards", player_rush_yds = "Rushing yards", player_reception_yds = "Receiving yards",
            player_receptions = "Receptions", player_anytime_td = "Anytime TD")

# American odds to the probability they imply (the book's margin still in).
implied <- function(odds) ifelse(is.na(odds), NA_real_, ifelse(odds > 0, 100 / (odds + 100), -odds / (-odds + 100)))
# Profit on a 1-unit bet: a win pays at the odds, a loss costs 1.
profit <- function(odds, won) ifelse(is.na(odds), NA_real_, ifelse(won, ifelse(odds > 0, odds / 100, 100 / -odds), -1))
wilson <- function(k, n, z = 1.96) {
  p <- k / n; d <- 1 + z^2 / n; c <- (p + z^2 / (2 * n)) / d
  h <- z * sqrt(p * (1 - p) / n + z^2 / (4 * n^2)) / d
  sprintf("%.3f-%.3f", c - h, c + h)
}
num <- function(x) if (is.null(x)) NA_real_ else as.numeric(x)

games <- map_dfr(names(labels), function(m) {
  files <- list.files(file.path("data", "raw", season, m), pattern = "\\.json$", full.names = TRUE)
  map_dfr(files, function(f) {
    d <- read_json(f, simplifyVector = FALSE)
    map_dfr(d$games, function(g) tibble(
      market = m, player = d$player_name, game_id = g$game_id, line = num(g$line), open_line = num(g$open_line),
      over_odds = num(g$over_odds), under_odds = num(g$under_odds), actual = num(g$actual), result = if (is.null(g$result)) NA_character_ else g$result))
  })
}) |> filter(result %in% c("over", "under", "push")) |> distinct(market, player, game_id, .keep_all = TRUE)
if (nrow(games) == 0) stop("No cached data: run r/fetch.R first.")

summary_tbl <- games |> group_by(market) |> summarise(
  players = n_distinct(player), games = n(), overs = sum(result == "over"), graded = sum(result != "push"),
  avg_line = round(mean(line, na.rm = TRUE), 1), avg_actual = round(mean(actual), 1), median_actual = median(actual),
  roi_always_over = round(mean(profit(over_odds[result != "push"], result[result != "push"] == "over")), 3),
  roi_always_under = round(mean(profit(under_odds[result != "push"], result[result != "push"] == "under"), na.rm = TRUE), 3)) |>
  # Books rarely post a "no" price on anytime TD, so always-under is not a bet you could make.
  mutate(roi_always_under = ifelse(market == "player_anytime_td", NA_real_, roi_always_under),
         over_rate = round(overs / graded, 3), over_rate_95ci = wilson(overs, graded), market = labels[market]) |>
  arrange(desc(games))

ou <- games |> filter(market != "player_anytime_td", result != "push")
calibration <- ou |> filter(!is.na(over_odds), !is.na(under_odds)) |>
  mutate(p_over = implied(over_odds) / (implied(over_odds) + implied(under_odds)),
         bucket = cut(p_over, c(0, 0.4, 0.45, 0.5, 0.55, 0.6, 1))) |>
  group_by(bucket) |> summarise(bets = n(), implied = round(mean(p_over), 3), actual = round(mean(result == "over"), 3))

line_moves <- ou |> filter(!is.na(open_line)) |>
  mutate(move = case_when(line > open_line ~ "line up", line < open_line ~ "line down", TRUE ~ "no move")) |>
  group_by(move) |> summarise(bets = n(), overs = sum(result == "over")) |>
  mutate(over_rate = round(overs / bets, 3), over_rate_95ci = wilson(overs, bets))

anytime_td <- games |> filter(market == "player_anytime_td", !is.na(over_odds)) |>
  mutate(scored = result == "over",
         price = cut(over_odds, c(-1000, -150, 100, 200, 400, 5000),
                     labels = c("-150 or shorter", "-149 to +100", "+101 to +200", "+201 to +400", "longer than +400"))) |>
  group_by(price) |> summarise(bets = n(), implied = round(mean(implied(over_odds)), 3), hits = sum(scored),
                               roi = round(mean(profit(over_odds, scored)), 3)) |>
  mutate(scored = round(hits / bets, 3), scored_95ci = wilson(hits, bets))

tables <- list(summary = summary_tbl, calibration = calibration, line_moves = line_moves, anytime_td = anytime_td)
for (name in names(tables)) {
  write_csv(tables[[name]], file.path(out, paste0(name, ".csv")))
  cat("\n##", name, "\n"); print(as.data.frame(tables[[name]]), row.names = FALSE)
}

green <- "#1f6f43"
p1 <- ggplot(calibration, aes(implied, actual)) +
  geom_abline(slope = 1, intercept = 0, linetype = "dashed", colour = "grey60") +
  geom_point(aes(size = bets), colour = green, alpha = 0.8) +
  coord_equal(xlim = c(0.3, 0.7), ylim = c(0.3, 0.7)) +
  labs(x = "Books' chance of the over (margin removed)", y = "How often the over hit", title = "Are NFL player props priced right?") +
  theme_minimal()
ggsave(file.path(out, "calibration.png"), p1, width = 5.5, height = 5, dpi = 150)

p2 <- ggplot(anytime_td |> tidyr::pivot_longer(c(implied, scored)), aes(price, value, fill = name)) +
  geom_col(position = "dodge") + scale_fill_manual(values = c(implied = "#9bb8a6", scored = green), labels = c("price implied (margin in)", "actually scored")) +
  labs(x = NULL, y = "Share of games", fill = NULL, title = "Anytime TD: price against result") + theme_minimal()
ggsave(file.path(out, "anytime_td.png"), p2, width = 7, height = 3.6, dpi = 150)
cat("\n", nrow(games), "player-games,", n_distinct(games$player), "players. Tables and charts in", out, "\n")
