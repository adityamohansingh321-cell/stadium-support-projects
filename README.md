# Stadium Ticket Customer Support Analytics

**Tech stack:** Python (Pandas, NumPy) for data cleaning/analysis + Power BI for the dashboard. No other tools.

**Question this project answers:**
> What problems are stadium customers facing, how efficiently are they being resolved, and which events or areas need improvement?

---

## 1. Project Structure

```
stadium_support_analytics/
├── data/
│   ├── raw_support_tickets.csv          <- simulated raw helpdesk export (messy, on purpose)
│   └── cleaned_support_tickets.csv      <- cleaned fact table (main Power BI source)
├── scripts/
│   ├── 01_generate_data.py              <- builds the realistic sample dataset
│   └── 02_clean_and_analyze.py          <- cleaning + full analysis pipeline
└── outputs/
    ├── Stadium_Support_Analytics_PowerBI_Data.xlsx   <- everything in one workbook
    └── powerbi_data/                    <- same tables as individual CSVs
        ├── kpi_summary.csv
        ├── complaints_by_category.csv
        ├── complaints_by_category_and_channel.csv
        ├── complaints_by_event.csv
        ├── complaints_by_stadium.csv
        ├── complaints_by_gate.csv
        ├── complaints_by_ticket_type.csv
        ├── refund_by_category.csv
        ├── satisfaction_by_category.csv
        ├── satisfaction_by_stadium.csv
        ├── satisfaction_trend_weekly.csv
        ├── complaint_trend_daily.csv
        ├── spike_breakdown.csv
        ├── resolution_by_channel.csv
        └── ticket_status_breakdown.csv
```

You only *need* `cleaned_support_tickets.csv` in Power BI — it's the full fact table and every
KPI/chart in the dashboard section below can be built from it directly with measures. The other
CSVs are pre-aggregated convenience tables (useful if you want to skip writing DAX for a first pass,
or want to sanity-check Python's numbers against Power BI's).

---

## 2. Data Model (16 raw columns → cleaned fact table)

| Column | Notes after cleaning |
|---|---|
| Ticket ID | Unique key, duplicates removed |
| Customer ID | — |
| Event/Match | — |
| Stadium | — |
| Ticket Type | General Stand / Premium Stand / VIP Box / Corporate Box / Season Pass |
| Seat/Gate | Raw text; `Gate` column extracted from it (e.g. "Gate 9") |
| Issue Category | Casing/whitespace standardized ("refund request" → "Refund Request") |
| Issue Description | Whitespace stripped |
| Booking Date | Parsed from mixed formats into a single datetime |
| Complaint Date | Parsed from mixed formats into a single datetime |
| Resolution Date | Parsed; blank if ticket still open |
| Resolution Time (Hours) | **Recomputed** from `Resolution Date − Complaint Date`, not trusted from raw export |
| Ticket Status | Resolved / Open / In Progress / Escalated / Closed (No Action) |
| Refund Amount | Missing → 0 (no refund issued); negative values clipped |
| Customer Rating | 1–5, kept blank if never rated (not imputed — imputing ratings would bias satisfaction analysis) |
| Support Channel | Email / Phone / Live Chat / Social Media / Helpdesk Counter |

**Engineered columns added:** `Booking-to-Complaint Lag (Days)`, `Is Resolved`, `Has Refund`,
`Complaint Week`, `Complaint Month`, `Gate`.

### Cleaning steps applied (Pandas)
1. Drop fully-blank export-glitch rows.
2. Drop duplicate `Ticket ID`s (keep first).
3. Strip whitespace + title-case `Issue Category` to collapse casing variants.
4. Parse `Booking Date` / `Complaint Date` / `Resolution Date` across multiple raw formats
   (`YYYY-MM-DD HH:MM`, `DD/MM/YYYY HH:MM`, `DD-Mon-YYYY HH:MM`, `MM/DD/YYYY HH:MM`).
5. Recalculate `Resolution Time (Hours)` directly from the parsed dates (fixes negative/garbage
   values in the raw export instead of trusting a precomputed column).
6. Refund Amount: missing → 0; negatives clipped to 0.
7. Customer Rating: coerced to numeric, anything outside 1–5 set to missing (not fabricated).
8. Drop rows still missing an essential key (`Ticket ID`, `Customer ID`, `Complaint Date`).

Run order:
```bash
python3 scripts/01_generate_data.py        # only needed if you want to regenerate sample data
python3 scripts/02_clean_and_analyze.py    # clean + analyze + export Power BI tables
```

---

## 3. Python Analysis — What It Covers

Run `scripts/02_clean_and_analyze.py` to print and export all of the following:

- **KPIs:** total tickets, resolved vs open %, avg resolution time, avg rating, total refund amount.
- **Common issues:** ticket counts and % share by `Issue Category`, broken down further by `Support Channel`.
- **Complaints by event / stadium / gate / ticket type:** volume, avg resolution time, avg rating, total refund per group.
- **Refund patterns:** refund rate overall, refund total & average-when-given by issue category — refunds concentrate heavily in *Refund Request*, *Event Cancelled/Rescheduled*, *Payment Failed But Charged*, and *Duplicate Booking*.
- **Customer satisfaction:** avg rating by category and stadium; a weekly satisfaction trend; lowest-rated categories flagged (in this sample: *Staff Behaviour Complaint*, *Overcrowding At Gate*, *Entry Denied* — all rate below 2/5, well below the ~3.3 overall average).
- **Complaint trend & spike detection:** daily ticket volume with a 7-day rolling mean/std and a z-score flag (`Is Spike` = z-score > 2). This automatically surfaces the injected spike around the "IND vs AUS Final" event, and a breakdown table (`spike_breakdown.csv`) shows which issue categories drove it.
- **Resolution performance by channel:** avg resolution time and resolved % per support channel (Email, Phone, Live Chat, Social Media, Helpdesk Counter).

Swap in your own real export at any time — just point `RAW_PATH` in `02_clean_and_analyze.py`
at your file and make sure the 16 source columns match the names in the table above (or adjust
the column list at the top of the script).

---

## 4. Power BI Dashboard — Build Guide

### Step 1 — Load data
`Get Data → Text/CSV` (or `Excel Workbook` for the combined file) →
load `cleaned_support_tickets.csv` as the main table (`Fact_Tickets`).
Optionally also load the pre-aggregated CSVs if you'd rather not write DAX for the first pass.

### Step 2 — Fix data types in Power Query
- `Booking Date`, `Complaint Date`, `Resolution Date` → Date/Time
- `Resolution Time (Hours)`, `Refund Amount`, `Customer Rating` → Decimal Number
- `Is Resolved`, `Has Refund` → True/False

### Step 3 — Create a Date table (for the date filter/slicer + trend charts)
`Modeling → New Table`:
```DAX
DateTable =
CALENDAR ( MIN ( Fact_Tickets[Complaint Date] ), MAX ( Fact_Tickets[Complaint Date] ) )
```
Add columns: `Year = YEAR(DateTable[Date])`, `Month = FORMAT(DateTable[Date], "MMM YYYY")`,
`Week Start = ...`. Mark it as a **Date Table** and relate `DateTable[Date] → Fact_Tickets[Complaint Date]` (1-to-many).

### Step 4 — Core DAX measures
```DAX
Total Tickets            = COUNTROWS ( Fact_Tickets )
Resolved Tickets         = CALCULATE ( [Total Tickets], Fact_Tickets[Is Resolved] = TRUE )
Open Tickets             = [Total Tickets] - [Resolved Tickets]
Resolved %               = DIVIDE ( [Resolved Tickets], [Total Tickets] )
Avg Resolution Time (Hrs)= AVERAGE ( Fact_Tickets[Resolution Time (Hours)] )
Avg Customer Rating      = AVERAGE ( Fact_Tickets[Customer Rating] )
Total Refund Amount      = SUM ( Fact_Tickets[Refund Amount] )
Tickets With Refund      = CALCULATE ( [Total Tickets], Fact_Tickets[Has Refund] = TRUE )
Refund Rate              = DIVIDE ( [Tickets With Refund], [Total Tickets] )
Rated Tickets             = CALCULATE ( [Total Tickets], NOT ISBLANK ( Fact_Tickets[Customer Rating] ) )
```

Spike/trend flag (optional, if you want spike highlighting natively in Power BI rather than
importing `complaint_trend_daily.csv`):
```DAX
Daily Tickets       = CALCULATE ( [Total Tickets] )   -- used at Date granularity
Rolling Avg 7D      =
AVERAGEX (
    DATESINPERIOD ( DateTable[Date], MAX ( DateTable[Date] ), -7, DAY ),
    [Daily Tickets]
)
```

### Step 5 — Report pages & visuals

**Page 1 — Executive Overview**
| Visual | Fields |
|---|---|
| KPI cards (row of 5) | `Total Tickets`, `Resolved %`, `Avg Resolution Time (Hrs)`, `Avg Customer Rating`, `Total Refund Amount` |
| Donut — Open vs Resolved | `Ticket Status` (grouped) or `Is Resolved` vs `Total Tickets` |
| Bar — Complaints by Category | `Issue Category` (axis) × `Total Tickets` (value), sorted descending |
| Column — Complaints by Event/Match | `Event/Match` × `Total Tickets`, colored/grouped by `Stadium` |
| Line — Customer Satisfaction Trend | `DateTable[Week Start]` (axis) × `Avg Customer Rating` (value) |
| Slicers | Date range (`DateTable[Date]`), `Stadium`, `Event/Match`, `Ticket Type` |

**Page 2 — Resolution Performance**
| Visual | Fields |
|---|---|
| Bar — Avg Resolution Time by Channel | `Support Channel` × `Avg Resolution Time (Hrs)` |
| Stacked bar — Ticket Status by Stadium | `Stadium` × count, stacked by `Ticket Status` |
| Table — Complaints by Gate | `Stadium`, `Gate`, `Ticket Count`, `Avg Rating` — sort descending, conditional formatting on rating (red = low) |
| Line/area — Daily Complaint Trend + Spike markers | `Complaint Date` × `Total Tickets`; add a reference line for the 7-day rolling average; highlight spike days |

**Page 3 — Refunds & Satisfaction Deep Dive**
| Visual | Fields |
|---|---|
| Bar — Refund Amount by Category | `Issue Category` × `Total Refund Amount` |
| Scatter — Category rating vs refund | `Issue Category`, X = `Avg Customer Rating`, Y = `Total Refund Amount`, size = `Total Tickets` |
| Table — Lowest Rated Categories | `Issue Category`, `Avg Customer Rating`, `Ratings Count` — sorted ascending |
| Matrix — Ticket Type × Refund | `Ticket Type` (rows) × `Total Refund Amount`, `Avg Customer Rating` (values) |

### Step 6 — Filters
Add a slicer panel (top or left) with: date range, `Stadium`, `Event/Match`, `Ticket Type`,
`Support Channel`. Sync slicers across all 3 pages via `View → Sync Slicers`.

### Step 7 — Polish
- Conditional formatting: red/amber/green on `Avg Customer Rating` and `Resolved %` cards.
- Tooltips: add a tooltip page showing `Issue Description` samples when hovering a category bar.
- Bookmarks: one for "This Month", one for "Spike Event" (pre-filtered to the flagged event/date).

---

## 5. Key Findings From This Sample Run

- **68.7%** of tickets are resolved/closed; **31.3%** remain open, in progress, or escalated.
- **Refund Request** is the single largest issue category (18.4% of tickets), followed by
  **Seat Not As Described** (11.9%) and **Entry Denied** (10.8%).
- **29.0%** of all tickets result in a refund; refunds concentrate in Refund Request, Payment
  Failed But Charged, Event Cancelled/Rescheduled, and Duplicate Booking.
- **Staff Behaviour Complaint**, **Overcrowding At Gate**, and **Entry Denied** are rated far
  below average (~1.7/5 vs ~3.3/5 overall) — these are experience/operations problems, not
  refund problems, and need a different fix (staffing/training/crowd control) than a refund policy.
- The spike-detection logic (7-day rolling z-score) automatically flags a real anomaly: a surge
  of tickets tied to one event ("IND vs AUS Final"), driven mostly by Refund Request, Entry
  Denied, and Overcrowding — pointing at an operational failure on that specific match day
  rather than a general seasonal trend.
- Narendra Modi Stadium's Gate 9 has the highest single-gate complaint volume — worth a targeted
  ops review (signage, staffing, crowd flow).

Re-run the pipeline on your real data and these numbers/tables regenerate automatically.
