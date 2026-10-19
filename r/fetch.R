# Pull a season of NFL player prop history from EndzoneAPI into data/raw/.
#
#   Sys.setenv(ENDZONEAPI_API_KEY = "...")   # free key: https://endzoneapi.com/signup
#   Rscript r/fetch.R             # 5 players per position, about 480 credits
#   Rscript r/fetch.R 20          # bigger sample
#
# Same cache layout as python/fetch.py, so either language can analyse what
# the other fetched. Every response is cached; a rerun only pays for what is
# missing. Packages: httr2, jsonlite.

library(httr2)
library(jsonlite)

args <- commandArgs(trailingOnly = TRUE)
n_players <- if (length(args) >= 1) as.integer(args[1]) else 5L
season <- if (length(args) >= 2) as.integer(args[2]) else 2025L
key <- Sys.getenv("ENDZONEAPI_API_KEY")
if (key == "") stop("Set ENDZONEAPI_API_KEY (free key: https://endzoneapi.com/signup)")

raw <- file.path("data", "raw", season)

# One tool call: POST https://mcp.endzoneapi.com/v1/<tool> with the arguments as JSON.
call_tool <- function(tool, ...) {
  resp <- request(paste0("https://mcp.endzoneapi.com/v1/", tool)) |>
    req_headers(`x-api-key` = key) |>
    req_body_json(list(...), auto_unbox = TRUE) |>
    req_retry(max_tries = 3) |>
    req_perform()
  resp_body_json(resp, simplifyVector = FALSE)$data
}

cached <- function(path, fetch) {
  if (file.exists(path)) return(read_json(path, simplifyVector = FALSE))
  data <- fetch()
  dir.create(dirname(path), recursive = TRUE, showWarnings = FALSE)
  write_json(data, path, auto_unbox = TRUE, null = "null", digits = NA)
  data
}

# Which leaders list supplies the players for each market.
markets <- list(
  player_pass_yds      = list(c("passing_yards", "QB")),
  player_rush_yds      = list(c("rushing_yards", "RB")),
  player_reception_yds = list(c("receiving_yards", "WR"), c("receiving_yards", "TE")),
  player_receptions    = list(c("receptions", "WR"), c("receptions", "TE")),
  player_anytime_td    = list(c("rushing_yards", "RB"), c("receiving_yards", "WR"), c("receiving_yards", "TE"))
)

leaders <- list()
for (pair in unique(unlist(markets, recursive = FALSE))) {
  id <- paste(pair, collapse = "_")
  res <- cached(file.path(raw, paste0("leaders_", id, ".json")),
                function() call_tool("get_player_leaders", stat = pair[1], season = season, position = pair[2], limit = n_players))
  leaders[[id]] <- head(res$leaders, n_players)
}

for (market in names(markets)) {
  for (pair in markets[[market]]) {
    for (p in leaders[[paste(pair, collapse = "_")]]) {
      cached(file.path(raw, market, paste0(p$player_id, ".json")),
             function() call_tool("get_prop_history", player_id = p$player_id, market = market,
                                  from_date = sprintf("%d-09-01", season), to_date = sprintf("%d-02-28", season + 1), limit = 200))
    }
  }
  message(market, ": done")
}
message("Cached under ", raw, ". Next: Rscript r/analyze.R ", season)
