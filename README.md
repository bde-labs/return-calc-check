# return-calc-check

Recompute the Sharpe, Sortino, CAGR, drawdown, TWR, Modified Dietz and XIRR figures on a made-up performance report and name the convention behind any number that does not match.

[![Checks](https://github.com/bde-labs/return-calc-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/return-calc-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/return-calc-check return-calc-check report.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/return-calc-check
return-calc-check report.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/return-calc-check.git && cd return-calc-check
python3 -B -m return_calc_check samples/fail.json
python3 -B -m return_calc_check samples/valid.json
bash check
```

Output of `python3 -B -m return_calc_check samples/fail.json` (exit code 1):

```text
samples/fail.json:BAD-1 ratio error: stated sharpe 0.412255 differs from recomputed 0.391100; matches: ddof 0, annualization 252, rf_mode annual_geometric; ddof 0, annualization 252, rf_mode per_period; ddof 0, annualization 252, rf_mode ignored
samples/fail.json:BAD-2 growth error: stated cagr 0.217763 differs from recomputed 0.244715; matches missing=count
samples/fail.json:BAD-2 growth error: annualized a sub-year series (GIPS 2020 2.A.12): 9 periods of 252 per year
samples/fail.json:BAD-3 drawdown error: stated max_drawdown -0.010000 differs from recomputed -0.050000
samples/fail.json:BAD-3 drawdown info: stated max_drawdown matches the variant: peak taken from the first return, not the starting 1.0
samples/fail.json:BAD-4 cashflow info: twr not recomputed: a flow has no value_before
samples/fail.json:BAD-4 cashflow warning: flow of 50000.000000 on 2025-11-11 is 50.00% of begin_value and has no value_before
samples/fail.json:BAD-4 cashflow error: approximation across a large cash flow: stated TWR 0.075000 equals the Modified Dietz figure
samples/fail.json:BAD-1 summary: sharpe=0.391100 sortino=0.531928 total_return=0.002809 cagr=0.073259 max_drawdown=-0.030000
samples/fail.json:BAD-2 summary: sharpe=0.928191 sortino=1.272792 total_return=0.007849 cagr=0.244715 max_drawdown=-0.030000
samples/fail.json:BAD-3 summary: sharpe=-0.240966 sortino=-0.339683 total_return=-0.011911 cagr=-0.035308 max_drawdown=-0.050000
samples/fail.json:BAD-4 summary: twr=n/a modified_dietz=0.075000 xirr=n/a
files: 1, reports: 4, errors: 5, warnings: 1
```

An offline recomputer for made-up investment performance reports. Each report states some figures (Sharpe, Sortino, total return, CAGR, maximum drawdown, time-weighted return, Modified Dietz return, XIRR) and the conventions it claims. The tool recomputes each stated figure from the committed synthetic data. When a figure does not match, it lists every other common convention that does match, for example "ddof 0, annualization 252". It only reads files, uses the Python standard library only, and downloads nothing.

This is an engineering demo on made-up numbers. It is not investment advice and not a GIPS compliance verification. Matching a convention says how a number was computed, not whether that convention is appropriate.

```
python3 -B -m return_calc_check [--json] FILE...
bash check
```

Each file is JSON `{"reports": [...]}`. A `series` report has `returns` (decimal strings or `null` for a missing row; each above -1 and at most 1), `periods_per_year`, `conventions` (`ddof` 0 or 1, `annualization`, `rf`, `rf_mode` `annual_geometric` or `per_period`, `missing` `skip` or `count`, `sortino` `target_downside` or `negatives_stdev`), optional `stated` and optional `annualized_cagr`. A `cashflow` report has `period_start`, `period_end`, `begin_value`, `end_value`, `flows` (`date`, `amount`, optional `value_before`), `large_flow_pct`, `day_weight` (`end_of_day` or `start_of_day`), `label` (`TWR` or `MWR`), optional `stated` and optional `dated_flows` for XIRR. Stated figures are compared to an absolute tolerance of 0.000001, so write them to 6 decimals. Exit 1 if any `error`, 0 otherwise, 2 for invalid JSON, a missing or unknown key, a bad number or convention, fewer than 2 non-missing returns, or a flow date outside the period.

## What it checks

1. **ratio**: Sharpe (mean excess return over its standard deviation with `ddof`, times the square root of `annualization`) and Sortino. On a mismatch it tries the closed grid ddof {0, 1} x annualization {252, 365, 12, 52} x rf mode {annual_geometric, per_period, ignored} x Sortino {target_downside, negatives_stdev} and prints every match, or "no listed convention matches". Missing rows are always left out of both ratios.
2. **growth**: total return, CAGR = (1 + total)^(annualization / n) - 1 with n the non-missing rows (`skip`) or all rows (`count`; a missing row is a period with no growth); a CAGR that matches the other `missing` choice names it. `annualized_cagr` over fewer than one year is an `error` ("annualized a sub-year series (GIPS 2020 2.A.12)"). A `warning` when Sharpe and CAGR have opposite signs.
3. **drawdown**: the lowest wealth divided by the running peak, minus 1, starting at 1.0. An `info` when the stated figure matches the variant whose peak starts at the first return.
4. **cashflow**: Modified Dietz with weight (D - D_i) / D (`end_of_day`) or (D - D_i + 1) / D (`start_of_day`), D being the calendar days in the period counted inclusively; true TWR linked at every flow (only when every flow has `value_before`, otherwise it is not recomputed and an `info` says so); XIRR by bisection with a 365-day exponent. A stated figure that differs is an `error`; a stated XIRR that matches a 360-day exponent says so. A flow of at least `large_flow_pct` of `begin_value` without `value_before` is a `warning`, and an `error` when the label is `TWR` and the stated TWR equals the Modified Dietz figure ("approximation across a large cash flow").

## Sources

- GIPS 2020 for Firms, provisions 2.A.12, 2.A.23, 2.A.24 and 2.A.29, and the GIPS Guidance Statement on Calculation Methodology (CFA Institute; cited, not bundled).
- Microsoft Excel XIRR documentation: the example flows give 0.373362535.
- The formulas were written from their definitions and checked against quantstats 0.0.86 and empyrical-reloaded 0.7.3 on 2026-11-26; no library code is copied.

## Limits

Only the tested cases are claimed. Out of scope: composite asset-weighting, fees and net-of-fee returns, benchmark-relative metrics, rolling windows, probabilistic Sharpe, detecting prices instead of returns, OHLC data quality and point-in-time leakage. The day count for a flow (the off-by-one in "days from the beginning of the period to the flow") is the `day_weight` input. pyfolio-reloaded's conventions were not read.


## Contributing

Bug reports and rule corrections are welcome. Open an issue at https://github.com/bde-labs/return-calc-check/issues, or start a
thread at https://github.com/bde-labs/return-calc-check/discussions. Run `bash check` before you send a change; it must exit 0.
