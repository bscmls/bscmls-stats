# BSCMLS Market Stats

Public market reports for bscmls.com. The nightly job (`.github/workflows/update-stats.yml`) pulls listing data from Trestle,
works out the statistics inside the job, and commits **summary files only** to `stats/`.

- No listing-level data (individual prices, dates, addresses, parcel numbers) is ever written to this repo.
- Sale figures (prices, days on market, % of list price, $/sq ft) are withheld when fewer than 3 sales are behind them.
