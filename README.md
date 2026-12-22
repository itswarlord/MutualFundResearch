# Indian Equity Mutual Funds Research Repository 🇮🇳

An automated, data pipeline and quantitative research repository tracking all SEBI-registered **Equity Mutual Funds** in India across **all major equity categories**.

This project automatically fetches official daily NAVs from AMFI, Total Expense Ratios (TER), historical NAV time-series from MFAPI, computes rolling returns (1M, 3M, 6M, 1Y, 2Y, 3Y, 5Y CAGR), calculates risk and CAPM benchmark metrics (**Standard Deviation, Sharpe Ratio, Sortino Ratio, Beta, R-Squared, Jensen's Alpha, Upside Capture Ratio, Downside Capture Ratio, Overall Capture Ratio** against the Nifty 500 benchmark), ingests **multi-agency ratings (Morningstar, Value Research, CRISIL, 1 Finance, Advisorkhoj)**, and ranks schemes from **"BEST" (top) to "WORST" (bottom)**.

---

## 📁 Generated Datasets & Files

All data files are stored in the [data/](file:///home/gotham/Projects/MututalFundResearch/data) directory:

### 1. Master Multi-Sheet Excel Workbook
* **[Indian_Equity_Mutual_Funds_Master.xlsx](file:///home/gotham/Projects/MututalFundResearch/data/Indian_Equity_Mutual_Funds_Master.xlsx)**: A single comprehensive OpenXML Excel workbook containing 11 sheets/tabs:
  1. `All Equity Funds` (Master Sheet of all categories)
  2. `Large Cap`
  3. `Mid Cap`
  4. `Small Cap`
  5. `Flexi Cap`
  6. `Multi Cap`
  7. `Large & Mid Cap`
  8. `ELSS` (Tax Saver)
  9. `Focused Fund`
  10. `Value & Contra`
  11. `Dividend Yield`

### 2. Category-Specific CSV Sheets
Each category is also exported as an individual, clean CSV file, sorted with **"BEST" (Rank 1)** at the top:
* **[all_equity_summary.csv](file:///home/gotham/Projects/MututalFundResearch/data/all_equity_summary.csv)** (Complete Master CSV)
* **[large_cap_summary.csv](file:///home/gotham/Projects/MututalFundResearch/data/large_cap_summary.csv)** (34 Large Cap Funds)
* **[mid_cap_summary.csv](file:///home/gotham/Projects/MututalFundResearch/data/mid_cap_summary.csv)** (33 Mid Cap Funds)
* **[small_cap_summary.csv](file:///home/gotham/Projects/MututalFundResearch/data/small_cap_summary.csv)** (36 Small Cap Funds)
* **[flexi_cap_summary.csv](file:///home/gotham/Projects/MututalFundResearch/data/flexi_cap_summary.csv)** (46 Flexi Cap Funds)
* **[multi_cap_summary.csv](file:///home/gotham/Projects/MututalFundResearch/data/multi_cap_summary.csv)** (32 Multi Cap Funds)
* **[large_mid_cap_summary.csv](file:///home/gotham/Projects/MututalFundResearch/data/large_mid_cap_summary.csv)** (36 Large & Mid Cap Funds)
* **[elss_summary.csv](file:///home/gotham/Projects/MututalFundResearch/data/elss_summary.csv)** (38 ELSS Tax Saver Funds)
* **[focused_fund_summary.csv](file:///home/gotham/Projects/MututalFundResearch/data/focused_fund_summary.csv)** (28 Focused Funds)
* **[value_contra_summary.csv](file:///home/gotham/Projects/MututalFundResearch/data/value_contra_summary.csv)** (28 Value & Contra Funds)
* **[dividend_yield_summary.csv](file:///home/gotham/Projects/MututalFundResearch/data/dividend_yield_summary.csv)** (12 Dividend Yield Funds)

### 3. Relational Database
* **[mutual_funds.db](file:///home/gotham/Projects/MututalFundResearch/data/mutual_funds.db)**: SQLite database containing indexed scheme metadata, processed metrics, ratings, and daily historical NAV series.

---

## 🏆 Category Leaderboard Snapshots (BEST to WORST)
*Synthesized using multi-agency ratings including official **Value Research Scoreboard (Pages 71–95 in Jan 2027 reference PDF)**, **CRISIL Mutual Fund Rankings (CMFR)** live from CRISIL Research Intelligence (`intelligence.crisil.com`), Morningstar, 1 Finance, and Advisorkhoj.*

### 1. Flexi Cap Funds (Top 5)
| Rank | Scheme Name | Tier & Score | 3Y CAGR | Std Dev | Sharpe | Beta | Alpha | Capture Ratio | VR Rating | Live AUM (₹ Cr) |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **01** | **HDFC Flexi Cap Fund** | **BEST (88.0/100)** | 15.23% | 12.26% | **0.67** | 0.81 | **+6.91%** | **1.43** | **5★ (Low Risk)** | **₹124,983 Cr** |
| **02** | **Bank of India Flexi Cap Fund** | **BEST (82.0/100)** | 14.50% | 17.64% | 0.43 | 1.12 | **+5.67%** | **1.29** | **5★ (+Avg Risk)** | ₹3,598 Cr |
| **03** | **Parag Parikh Flexi Cap Fund** | **BEST (81.6/100)** | 11.40% | **10.03%** | 0.44 | **0.61** | **+3.35%** | **1.39** | **4★ (Low Risk)** | **₹161,562 Cr** |
| **04** | **Aditya Birla Sun Life Flexi Cap Fund**| **BEST (81.0/100)** | 13.71% | 13.46% | 0.50 | 0.91 | **+5.22%** | **1.27** | **4★ (-Avg Risk)** | **₹27,982 Cr** |
| **05** | **ITI Flexi Cap Fund** | **BEST (78.2/100)** | **17.03%** | 16.48% | 0.61 | 1.08 | **+8.27%** | **1.43** | **5★ (Avg Risk)** | ₹1,884 Cr |

### 2. Large Cap Funds (Top 5)
| Rank | Scheme Name | Tier & Score | 3Y CAGR | Std Dev | Sharpe | Beta | Alpha | Capture Ratio | VR Rating | Live AUM (₹ Cr) |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **01** | **Bajaj Finserv Large Cap Fund** | **BEST (84.7/100)** | N/A | 12.97% | N/A | 0.93 | **+1.56%** | **1.12** | NR | ₹1,762 Cr |
| **02** | **Invesco India Large Cap Fund** | **BEST (82.2/100)** | **13.51%** | 14.65% | **0.44** | 1.01 | **+5.55%** | **1.28** | **5★ (+Avg Risk)** | ₹2,355 Cr |
| **03** | **Nippon India Large Cap Fund** | **BEST (78.8/100)** | 10.85% | 13.84% | 0.28 | 0.97 | **+2.92%** | **1.15** | **5★ (Low Risk)** | **₹52,109 Cr** |
| **04** | **Baroda BNP Paribas Large Cap Fund** | **BEST (77.8/100)** | 11.06% | 13.40% | 0.30 | 0.94 | **+3.17%** | **1.15** | **4★ (-Avg Risk)** | ₹2,487 Cr |
| **05** | **ICICI Prudential Large Cap (Bluechip)** | **BEST (77.7/100)** | 9.78% | **12.94%** | 0.21 | **0.91** | **+1.91%** | **1.09** | **4★ (Low Risk)** | **₹76,895 Cr** |

### 3. Mid Cap Funds (Top 5)
| Rank | Scheme Name | Tier & Score | 3Y CAGR | Std Dev | Sharpe | Beta | Alpha | Capture Ratio | VR Rating | Live AUM (₹ Cr) |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **01** | **WhiteOak Capital Mid Cap Fund** | **BEST (88.5/100)** | 18.15% | 15.97% | 0.70 | 0.90 | **+7.54%** | **1.32** | **5★ (Low Risk)** | ₹8,760 Cr |
| **02** | **Invesco India Mid Cap Fund** | **BEST (82.0/100)** | **23.06%** | 17.44% | **0.92** | 0.95 | **+12.23%** | **1.50** | **5★ (Avg Risk)** | ₹15,831 Cr |
| **03** | **Edelweiss Mid Cap Fund** | **BEST (81.6/100)** | 16.08% | 16.69% | 0.54 | 0.95 | **+5.28%** | **1.22** | **5★ (-Avg Risk)** | **₹18,725 Cr** |
| **04** | **Bank of India Mid Cap Fund** | **BEST (80.8/100)** | N/A | **14.63%** | N/A | **0.88** | +0.42% | 0.93 | NR | ₹781 Cr |
| **05** | **HSBC Midcap Fund** | **BEST (80.7/100)** | 20.11% | 19.02% | 0.69 | 1.04 | **+8.92%** | **1.38** | **5★ (Avg Risk)** | **₹16,772 Cr** |

### 4. Small Cap Funds (Top 5)
| Rank | Scheme Name | Tier & Score | 3Y CAGR | Std Dev | Sharpe | Beta | Alpha | Capture Ratio | VR Rating | Live AUM (₹ Cr) |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **01** | **BANDHAN Small Cap Fund** | **BEST (83.2/100)** | 17.81% | 17.37% | 0.62 | **0.89** | **+8.58%** | **1.32** | **5★ (Avg Risk)** | **₹38,708 Cr** |
| **02** | **Bajaj Finserv Small Cap Fund** | **BEST (82.9/100)** | N/A | **15.75%** | N/A | 0.90 | **+8.23%** | **1.33** | NR | ₹2,966 Cr |
| **03** | **ITI Small Cap Fund** | **BEST (80.3/100)** | 19.15% | 19.39% | 0.63 | 0.98 | **+9.69%** | **1.41** | **5★ (Low Risk)** | ₹3,936 Cr |
| **04** | **Invesco India Small Cap Fund** | **BEST (77.9/100)** | **20.90%** | 18.04% | **0.77** | 0.90 | **+11.65%** | **1.47** | **5★ (-Avg Risk)** | **₹19,298 Cr** |
| **05** | **Bank of India Small Cap Fund** | **Tier 2 (73.6/100)** | 16.44% | 19.08% | 0.49 | 0.95 | **+7.05%** | **1.27** | **4★ (Avg Risk)** | ₹4,062 Cr |

---

## 🎯 Category-Specific Benchmarks (SEBI Mandated Tier 1)

In compliance with SEBI's circular on *Benchmarking of Scheme's Performance* (SEBI/HO/IMD/DF3/CIR/P/2021/652), every mutual fund category is benchmarked against its designated Tier 1 index rather than a generic index:

| Mutual Fund Category | SEBI Mandated Benchmark | Proxy Index Fund on AMFI / MFAPI | Scheme Code | History Window |
| :--- | :--- | :--- | :---: | :---: |
| **Large Cap** | **NIFTY 100 TRI** | Axis Nifty 100 Index Fund (Direct Growth) | `147666` | 1,736 daily NAVs (2019-2026) |
| **Mid Cap** | **NIFTY Midcap 150 TRI** | Motilal Oswal Nifty Midcap 150 Index Fund (Direct Growth) | `147622` | 1,755 daily NAVs (2019-2026) |
| **Small Cap** | **NIFTY Smallcap 250 TRI** | Motilal Oswal Nifty Smallcap 250 Index Fund (Direct Growth) | `147623` | 1,755 daily NAVs (2019-2026) |
| **Flexi Cap** | **NIFTY 500 TRI** | Motilal Oswal Nifty 500 Index Fund (Direct Growth) | `147625` | 1,755 daily NAVs (2019-2026) |
| **Multi Cap** | **NIFTY 500 Multicap 50:25:25 TRI** | Navi Nifty 500 Multicap 50:25:25 Index Fund (Direct Growth) | `152751` | 550 daily NAVs (fallback: Nifty 500) |
| **Large & Mid Cap** | **NIFTY LargeMidcap 250 TRI** | Edelweiss NIFTY Large Midcap 250 Index Fund (Direct Growth) | `149343` | 1,206 daily NAVs (2021-2026) |
| **ELSS (Tax Saver)** | **NIFTY 500 TRI** | Motilal Oswal Nifty 500 Index Fund (Direct Growth) | `147625` | 1,755 daily NAVs (2019-2026) |
| **Focused Fund** | **NIFTY 500 TRI** | Motilal Oswal Nifty 500 Index Fund (Direct Growth) | `147625` | 1,755 daily NAVs (2019-2026) |
| **Value & Contra** | **NIFTY 500 TRI** | Motilal Oswal Nifty 500 Index Fund (Direct Growth) | `147625` | 1,755 daily NAVs (2019-2026) |
| **Dividend Yield** | **NIFTY 500 TRI** | Motilal Oswal Nifty 500 Index Fund (Direct Growth) | `147625` | 1,755 daily NAVs (2019-2026) |

---

## 📐 Quantitative Formulas & CAPM Analytics

All CAPM sensitivity metrics and capture ratios are evaluated **against each category's specific benchmark** ($R_b$):

1. **Beta ($\beta$)**: Sensitivity of fund daily returns relative to its category benchmark:
   $$\beta = \frac{\text{Covariance}(R_f, R_b)}{\text{Variance}(R_b)}$$
2. **R-Squared ($R^2$)**: Percentage of fund variance explained by the category benchmark:
   $$R^2 = \text{Correlation}(R_f, R_b)^2$$
3. **Jensen's Alpha ($\alpha$)**: Annualized excess return generated over CAPM expectations ($R_f = 7.0\%$):
   $$\alpha = \text{CAGR}_f - [R_f + \beta \times (\text{CAGR}_b - R_f)]$$
4. **Capture Ratios (Monthly Morningstar Method)**:
   - **Upside Capture Ratio (%)**: Annualized return of the fund during months when the category benchmark is positive, divided by benchmark return $\times 100$.
   - **Downside Capture Ratio (%)**: Annualized return of the fund during months when the category benchmark is negative, divided by benchmark return $\times 100$.
   - **Capture Ratio**: Upside Capture / Downside Capture. (> 1.0 indicates favorable upside/downside asymmetry).
5. **Standard Deviation ($\sigma$)**: 3-Year Annualized daily volatility ($\sigma_{\text{daily}} \times \sqrt{252} \times 100$).
6. **Sharpe Ratio**: $(\text{CAGR}_{3Y} - R_f) / \sigma$.
7. **Sortino Ratio**: $(\text{CAGR}_{3Y} - R_f) / \sigma_{\text{downside}}$.

---

## 🚀 How to Run the Pipeline

### 1. Run Complete Sync Across All Equity Categories
```bash
python3 src/main.py --sync
```
This command concurrently ingests all 320+ schemes, computes rolling returns and risk/CAPM metrics against each category's designated SEBI benchmark, ingests Value Research PDF scoreboard ratings and multi-agency scores, and updates all category CSVs and the master Excel file.

### 2. Incorporate / Refresh Ratings from PDF (Zero Network Calls, Fast)
```bash
python3 src/main.py --update-ratings
```
Parses the official Value Research *Mutual Fund Insight* Scoreboard from `reference/` (Pages 71–95 in the Jan 2027 edition), matches funds to the database with AMC-strict verification, re-computes composite scores, and regenerates all CSV, Excel, and Web files.

### 3. Run for a Specific Category
```bash
python3 src/main.py --sync --category "Small Cap"
```

### 4. Display Leaderboard in Terminal
```bash
python3 src/main.py --report --category "Mid Cap"
```

### 4. Run Local Web Research Platform
```bash
python3 web/server.py
```
Open **`http://localhost:8000`** in any web browser.

---

## ⏰ Automated Daily Updates

AMFI publishes daily closing NAVs on Indian market trading days between **21:00 and 23:00 IST**. You can automate daily updates using either of the following methods:

### Method A: GitHub Actions (Recommended — Cloud Automation, 100% Free)
A ready-to-use GitHub Actions workflow is located at [`.github/workflows/daily_update.yml`](file://.github/workflows/daily_update.yml):
* **Trigger Schedule**: Runs automatically every weekday (Monday through Friday) at **18:00 UTC (23:30 IST)**.
* **Workflow Tasks**:
  1. Checks out the repository.
  2. Runs `python3 src/main.py --sync` to ingest new AMFI NAVs and calculate rolling metrics against SEBI benchmarks.
  3. Updates all CSV files, the Master Excel workbook, and `web/data/funds.json`.
  4. Commits and pushes the updated data back to the repository.
  5. Automatically redeploys the web dashboard if GitHub Pages or Cloudflare Pages is connected.

### Method B: Linux Cron Job (Local Machine / VPS)
To run the sync automatically every night on your local machine or server:
1. Open your crontab editor:
   ```bash
   crontab -e
   ```
2. Add the following cron entry (runs weekdays at 23:30 IST / 18:00 UTC):
   ```cron
   30 23 * * 1-5 /home/gotham/Projects/MututalFundResearch/scripts/daily_update.sh
   ```
   *(Or if your system timezone is UTC, use `0 18 * * 1-5`).*
