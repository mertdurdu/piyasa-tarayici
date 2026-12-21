# Piyasa Tarayıcı: a personal, rule-based savings and portfolio tracker (Türkiye)

🇹🇷 Full documentation in Turkish: [README.md](README.md)

A local-first Python project that I use to plan, track and evaluate my own long-term savings in Turkish lira. It started as a trading-signal experiment. The backtests showed that the signal rules did not beat buy-and-hold over the long run, so the project became a **rule-based, annually rebalanced portfolio** plus the tooling to record real transactions, value them correctly and review them on a read-only dashboard.

> Not investment advice. All numbers on screenshots, demos and tests are synthetic. Personal financial data never leaves my machine and is never committed.

## What it does

| Area | What is in the repo |
|---|---|
| **Research** | Fixed-rule signal backtests (trend, momentum) and fixed-weight portfolio backtests (P0–P10) in TRY, 2006–2026, nominal and **inflation-adjusted (real)**. Robustness checks: two sub-periods, double transaction costs, BIST 100 total-return index, month-end vs daily drawdowns. |
| **Real-world costs** | The chosen portfolio is re-run with fund fees, gold bid/ask spread, BSMV, withholding taxes (FIFO, inflation indexation) using official Turkish tax rules with sources. |
| **Transaction ledger** | SQLite ledger (`islem_ekle.py`) for buys, sells, deposits, withdrawals, profit share, transfers, term deposits and prices. Amounts are stored as integers (kuruş / 10⁻⁸ units), never floats. Database triggers make records append-only (cancel instead of edit). |
| **Monthly routine** | A guided wizard (`aylik.py`) walks through the month-end steps: income, reconciliation, price import, status report, encrypted backup. |
| **Backups** | AES-256-GCM encrypted backups with a scrypt-derived key; every written file is read back and verified; restore can compare against the live database first. |
| **Dashboard** | Local, **read-only** FastAPI + React dashboard on `127.0.0.1` only: overview (total value, period change split into new money vs. price effect, allocation vs. target, data freshness) and holdings (value, share, cost → today). |

## The one rule I care most about: real returns without look-ahead

Turkish CPI for a month is published in the following month. A naive real-return calculation silently divides by last month's index and treats the current month's inflation as zero. `tufe.py` implements a single rule used everywhere (dashboard and all backtests):

- every date is matched to **its own month's CPI**, but only if that CPI was already published on the calculation date (month end + publication day);
- if it was not published, **no real figure is shown**: the value is marked "pending" instead of being approximated;
- backtests use the run's own calendar end as the calculation date, so the same data gives the same result on any day.

Property-based tests (Hypothesis) check that deleting or changing CPI rows published after the calculation date never changes a result.

## Architecture

```mermaid
flowchart LR
    subgraph Research["Research (local data/, not in git)"]
        Y[Historical prices<br/>Yahoo, frozen] --> T[TRY conversion]
        E[TCMB EVDS<br/>CPI, deposit rates, BIST TR] --> T
        T --> B[Portfolio backtests<br/>nominal + real]
        B --> C[Cost and tax model]
    end
    subgraph Live["Live system"]
        CLI[islem_ekle.py / aylik.py<br/>validated writes] --> DB[(SQLite ledger<br/>append-only triggers)]
        F[Manually downloaded<br/>TEFAS CSV] --> P[fiyat_yukle.py] --> DB
        DB --> BK[Encrypted backup]
        DB -->|read-only connection| API[FastAPI, GET only<br/>127.0.0.1]
        API --> UI[React + TypeScript]
    end
    CPI[tufe.py<br/>single CPI rule] --- B
    CPI --- API
```

All financial calculations happen in Python. The frontend only formats numbers it receives as decimal strings.

## Tech stack

Python 3.12+ (developed on 3.14), pandas, numpy, SQLite, cryptography, FastAPI · React 19, TypeScript (strict), Vite, Tailwind, Recharts · pytest, Hypothesis, Vitest, Playwright · GitHub Actions.

## Engineering practices

- **Tests:** ~700 pytest tests including property-based tests (FIFO against a reference implementation, new-money allocation invariants, `INSERT OR REPLACE` rejection, number parsing) and a 542-check database validation script with hand-calculated expected values. Vitest component tests and Playwright end-to-end tests run on synthetic demo data only.
- **No network in tests:** a socket guard blocks every non-local connection during the test session and fails the test even if the error was swallowed.
- **CI (GitHub Actions):** gitleaks over the full history, ruff, pytest on Linux and Windows, pip-audit, npm audit + type check + Vitest + build, Playwright. Third-party actions are pinned to commit SHAs; the workflow has `contents: read` only and uses no secrets.
- **Supply chain:** every Python package (including transitive ones) is pinned in a lock file; new versions must be at least 14 days old; npm install scripts are disabled.
- **Dashboard security:** read-only DB connection (`PRAGMA query_only`), GET/HEAD only, Host header allow-list against DNS rebinding, strict CSP without `unsafe-inline`, no CDN or analytics, docs pages disabled.
- **Data sources:** robots.txt and terms of use are respected. That is why fund prices come from a manually downloaded file and no site is scraped.

## Quick start (demo data)

Windows PowerShell; Node.js 24 is needed for the dashboard UI.

```powershell
git clone https://github.com/mertdurdu/piyasa-tarayici
cd piyasa-tarayici
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-kilit.txt
cd arayuz; npm ci; npm run build; cd ..
python baslat.py --demo                  # opens http://127.0.0.1:8765 with synthetic data
python baslat.py --demo --senaryo kisa   # short-history demo (first weeks of real use)
```

Run the checks:

```powershell
ruff check .
pytest
python veritabani_dogrulama.py           # temporary database, synthetic numbers
```

The research pipeline (`python calistir.py --indirmeden`) needs the local `data/` folder, which is not part of the repository.

## Selected backtest results (indices, 2006–2026, TRY)

The chosen portfolio **P10** is 25% gram gold, 25% S&P 500, 25% BIST 100 and 25% TRY deposits, rebalanced once a year.

| | Nominal CAGR | Real CAGR* | Max drawdown, month-end (nominal / real) |
|---|---|---|---|
| P10, price indices | 25.66% | 5.68% | −13.99% / −27.67% |
| P10, BIST total-return index | 26.41% | 6.31% | −13.87% / −27.04% |

\* Real period ends on 30.10.2026, the last month with published CPI.

P10 had the **lowest** real return of the three finalists. It was chosen on purpose for its smaller drawdowns. Known limitations, stated in the Turkish README: P10 was defined after the other portfolios' results were known, so it is not an independent out-of-sample test; the main backtests use price indices (no dividends); deposit rates use a single withholding rate; costs and taxes reduce the result further (see "Gerçek araçlar").

## Status

Done: research and robustness checks, transaction ledger, encrypted backup, CI, TEFAS price import, monthly wizard, dashboard overview and holdings screens.
Next: a performance screen (money-weighted return / XIRR and a same-cash-flow comparison against the target portfolio), then a rebalancing helper.

## Repository layout

Scripts live in the repository root (no package structure); `arayuz/` is the frontend; `tests/` holds the test suite. Personal data folders (`data/`, `veritabani/`, `yedekler/`, `raporlar/`, `.env`, `config_yerel.py`) are git-ignored and checked to be absent in CI. A full file table is in the Turkish README ("Dosyalar").

## License

No license file is included. All rights reserved by default. The code is shared for reading and reference.
