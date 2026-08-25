"""
02_clean_and_analyze.py
------------------------
Stadium Ticket Customer Support Analytics — Python/Pandas pipeline.

Steps:
  1. Load raw export
  2. Clean: drop blank rows, remove duplicates, standardize text/categories,
     parse mixed date formats, fix impossible values
  3. Feature engineering: recalculate Resolution Time (Hours) from dates
     (source of truth, not the raw column), derive booking->complaint lag,
     date parts for trending
  4. Analysis:
       - Common issues (overall + by channel)
       - Complaints by event, stadium, gate, ticket type
       - Refund patterns
       - Customer satisfaction (avg rating, by category/stadium)
       - Complaint trend over time + spike detection (rolling z-score)
  5. Export a cleaned master table + a set of aggregated tables to
     outputs/powerbi_data/ ready to be loaded straight into Power BI.

Run: python3 02_clean_and_analyze.py
"""

import numpy as np
import pandas as pd
from pathlib import Path
import re

pd.set_option("display.width", 140)
pd.set_option("display.max_columns", 20)

BASE = Path(__file__).resolve().parents[1]
RAW_PATH = BASE / "data" / "raw_support_tickets.csv"
CLEAN_PATH = BASE / "data" / "cleaned_support_tickets.csv"
PBI_DIR = BASE / "powerbi_data"
PBI_DIR.mkdir(parents=True, exist_ok=True)

DATE_COLS = ["Booking Date", "Complaint Date", "Resolution Date"]
SEASON_START = pd.Timestamp("2025-03-20")
SEASON_END = pd.Timestamp("2025-06-30")


def parse_export_datetime(value):
    if pd.isna(value) or not str(value).strip():
        return pd.NaT

    text = str(value).strip()
    if re.match(r"^\d{4}-\d{1,2}-\d{1,2}", text):
        return pd.to_datetime(text, errors="coerce")
    if re.search(r"[A-Za-z]{3}", text):
        return pd.to_datetime(text, errors="coerce", dayfirst=True)

    match = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})(.*)$", text)
    if not match:
        return pd.to_datetime(text, errors="coerce")

    first, second, year, time_part = match.groups()
    candidates = [
        pd.to_datetime(f"{year}-{first}-{second}{time_part}", errors="coerce"),
        pd.to_datetime(f"{year}-{second}-{first}{time_part}", errors="coerce"),
    ]
    valid = [candidate for candidate in candidates
             if pd.notna(candidate) and SEASON_START <= candidate <= SEASON_END]
    return valid[0] if len(valid) == 1 else candidates[0]

df = pd.read_csv(RAW_PATH)
n_raw = len(df)
print(f"[LOAD] raw rows: {n_raw}")

key_fields = ["Ticket ID", "Customer ID", "Event/Match"]
df = df.dropna(subset=key_fields, how="all").copy()
print(f"[CLEAN] dropped fully-blank rows -> {len(df)} remain")

before = len(df)
df = df.drop_duplicates(subset=["Ticket ID"], keep="first")
print(f"[CLEAN] removed {before - len(df)} duplicate Ticket IDs -> {len(df)} remain")

text_cols = ["Event/Match", "Stadium", "Ticket Type", "Seat/Gate",
             "Issue Category", "Issue Description", "Ticket Status", "Support Channel"]
for col in text_cols:
    df[col] = df[col].astype(str).str.strip()
    df.loc[df[col].isin(["nan", "None", ""]), col] = np.nan

df["Issue Category"] = df["Issue Category"].str.strip().str.title()

for col in DATE_COLS:
    df[col] = df[col].map(parse_export_datetime)

valid_res = df["Resolution Date"].notna() & df["Complaint Date"].notna()
df["Resolution Time (Hours)"] = np.nan
df.loc[valid_res, "Resolution Time (Hours)"] = (
    (df.loc[valid_res, "Resolution Date"] - df.loc[valid_res, "Complaint Date"])
    .dt.total_seconds() / 3600.0
).round(1)

bad_res_time = df["Resolution Time (Hours)"] < 0
print(f"[CLEAN] fixing {bad_res_time.sum()} negative resolution-time rows -> set to NaN")
df.loc[bad_res_time, "Resolution Time (Hours)"] = np.nan

df["Refund Amount"] = pd.to_numeric(df["Refund Amount"], errors="coerce").fillna(0.0)
df["Refund Amount"] = df["Refund Amount"].clip(lower=0)  # no negative refunds

df["Customer Rating"] = pd.to_numeric(df["Customer Rating"], errors="coerce")
df.loc[~df["Customer Rating"].between(1, 5), "Customer Rating"] = np.nan

before = len(df)
df = df.dropna(subset=["Ticket ID", "Customer ID", "Complaint Date"])
print(f"[CLEAN] dropped {before - len(df)} rows missing essential keys -> {len(df)} remain")

df["Ticket Status"] = df["Ticket Status"].replace({
    "Closed - No Action": "Closed (No Action)"
})

print(f"[CLEAN] final cleaned row count: {len(df)}  (removed {n_raw - len(df)} rows total, "
      f"{(n_raw - len(df)) / n_raw:.1%} of raw export)")

df["Booking-to-Complaint Lag (Days)"] = (
    (df["Complaint Date"] - df["Booking Date"]).dt.total_seconds() / 86400
).round(1)

df["Is Resolved"] = df["Ticket Status"].isin(["Resolved", "Closed (No Action)"])
df["Has Refund"] = df["Refund Amount"] > 0
df["Complaint Week"] = df["Complaint Date"].dt.to_period("W").apply(lambda p: p.start_time)
df["Complaint Date Only"] = df["Complaint Date"].dt.date
df["Complaint Month"] = df["Complaint Date"].dt.to_period("M").astype(str)
df["Gate"] = df["Seat/Gate"].str.extract(r"(Gate \d+)")

df.to_csv(CLEAN_PATH, index=False)
print(f"[SAVE] cleaned master table -> {CLEAN_PATH}")

def pct(part, whole):
    return round(100 * part / whole, 1) if whole else 0.0

print("\n" + "=" * 70)
print("SUMMARY KPIs")
print("=" * 70)
total_tickets = len(df)
resolved = df["Is Resolved"].sum()
open_tickets = total_tickets - resolved
avg_resolution_hours = df["Resolution Time (Hours)"].mean()
avg_rating = df["Customer Rating"].mean()
total_refund = df["Refund Amount"].sum()

print(f"Total Tickets:            {total_tickets}")
print(f"Resolved/Closed:          {resolved} ({pct(resolved, total_tickets)}%)")
print(f"Open/In Progress/Escalated: {open_tickets} ({pct(open_tickets, total_tickets)}%)")
print(f"Avg Resolution Time (hrs): {avg_resolution_hours:.1f}")
print(f"Avg Customer Rating:      {avg_rating:.2f} / 5")
print(f"Total Refund Amount:      Rs. {total_refund:,.0f}")

kpi_summary = pd.DataFrame([{
    "Total Tickets": total_tickets,
    "Resolved Tickets": int(resolved),
    "Open Tickets": int(open_tickets),
    "Resolved %": pct(resolved, total_tickets),
    "Avg Resolution Time (Hours)": round(avg_resolution_hours, 1),
    "Avg Customer Rating": round(avg_rating, 2),
    "Total Refund Amount": round(total_refund, 2),
    "Tickets With Refund": int(df["Has Refund"].sum()),
    "Avg Booking-to-Complaint Lag (Days)": round(df["Booking-to-Complaint Lag (Days)"].mean(), 1),
}])
kpi_summary.to_csv(PBI_DIR / "kpi_summary.csv", index=False)

print("\n--- Top Issue Categories ---")
issue_counts = (
    df["Issue Category"].value_counts()
    .rename_axis("Issue Category")
    .reset_index(name="Ticket Count")
)
issue_counts["% of Total"] = round(100 * issue_counts["Ticket Count"] / total_tickets, 1)
print(issue_counts.to_string(index=False))
issue_counts.to_csv(PBI_DIR / "complaints_by_category.csv", index=False)

issue_by_channel = (
    df.groupby(["Support Channel", "Issue Category"]).size()
    .reset_index(name="Ticket Count")
)
issue_by_channel.to_csv(PBI_DIR / "complaints_by_category_and_channel.csv", index=False)

by_event = (
    df.groupby(["Event/Match", "Stadium"])
    .agg(Ticket_Count=("Ticket ID", "count"),
         Avg_Resolution_Hours=("Resolution Time (Hours)", "mean"),
         Avg_Rating=("Customer Rating", "mean"),
         Total_Refund=("Refund Amount", "sum"))
    .reset_index()
    .sort_values("Ticket_Count", ascending=False)
)
by_event.columns = ["Event/Match", "Stadium", "Ticket Count", "Avg Resolution (Hrs)",
                     "Avg Rating", "Total Refund"]
by_event = by_event.round(2)
print("\n--- Complaints by Event ---")
print(by_event.to_string(index=False))
by_event.to_csv(PBI_DIR / "complaints_by_event.csv", index=False)

by_stadium = (
    df.groupby("Stadium")
    .agg(Ticket_Count=("Ticket ID", "count"),
         Avg_Resolution_Hours=("Resolution Time (Hours)", "mean"),
         Avg_Rating=("Customer Rating", "mean"),
         Total_Refund=("Refund Amount", "sum"))
    .reset_index()
    .sort_values("Ticket_Count", ascending=False)
    .round(2)
)
by_stadium.to_csv(PBI_DIR / "complaints_by_stadium.csv", index=False)

by_gate = (
    df.dropna(subset=["Gate"])
    .groupby(["Stadium", "Gate"])
    .agg(Ticket_Count=("Ticket ID", "count"),
         Avg_Rating=("Customer Rating", "mean"))
    .reset_index()
    .sort_values("Ticket_Count", ascending=False)
    .round(2)
)
print("\n--- Top 10 Gates by Complaint Volume ---")
print(by_gate.head(10).to_string(index=False))
by_gate.to_csv(PBI_DIR / "complaints_by_gate.csv", index=False)

by_ticket_type = (
    df.groupby("Ticket Type")
    .agg(Ticket_Count=("Ticket ID", "count"),
         Avg_Rating=("Customer Rating", "mean"),
         Total_Refund=("Refund Amount", "sum"))
    .reset_index()
    .sort_values("Ticket_Count", ascending=False)
    .round(2)
)
print("\n--- Complaints by Ticket Type ---")
print(by_ticket_type.to_string(index=False))
by_ticket_type.to_csv(PBI_DIR / "complaints_by_ticket_type.csv", index=False)

refund_by_category = (
    df.groupby("Issue Category")
    .agg(Tickets_With_Refund=("Has Refund", "sum"),
         Total_Refund=("Refund Amount", "sum"),
         Avg_Refund_When_Given=("Refund Amount", lambda s: s[s > 0].mean()))
    .reset_index()
    .sort_values("Total_Refund", ascending=False)
    .round(2)
)
print("\n--- Refund Patterns by Category ---")
print(refund_by_category.to_string(index=False))
refund_by_category.to_csv(PBI_DIR / "refund_by_category.csv", index=False)

refund_rate_overall = pct(df["Has Refund"].sum(), total_tickets)
print(f"\nOverall refund rate: {refund_rate_overall}% of tickets resulted in a refund")

satisfaction_by_category = (
    df.dropna(subset=["Customer Rating"])
    .groupby("Issue Category")["Customer Rating"]
    .agg(Avg_Rating="mean", Ratings_Count="count")
    .reset_index()
    .sort_values("Avg_Rating")
    .round(2)
)
print("\n--- Lowest-Rated Issue Categories (need attention) ---")
print(satisfaction_by_category.head(5).to_string(index=False))
satisfaction_by_category.to_csv(PBI_DIR / "satisfaction_by_category.csv", index=False)

satisfaction_by_stadium = (
    df.dropna(subset=["Customer Rating"])
    .groupby("Stadium")["Customer Rating"]
    .agg(Avg_Rating="mean", Ratings_Count="count")
    .reset_index()
    .sort_values("Avg_Rating")
    .round(2)
)
satisfaction_by_stadium.to_csv(PBI_DIR / "satisfaction_by_stadium.csv", index=False)

satisfaction_trend = (
    df.dropna(subset=["Customer Rating"])
    .groupby("Complaint Week")["Customer Rating"]
    .agg(Avg_Rating="mean", Ratings_Count="count")
    .reset_index()
    .sort_values("Complaint Week")
)
satisfaction_trend["Avg_Rating"] = satisfaction_trend["Avg_Rating"].round(2)
satisfaction_trend.to_csv(PBI_DIR / "satisfaction_trend_weekly.csv", index=False)

daily_trend = (
    df.groupby("Complaint Date Only")
    .size()
    .reset_index(name="Ticket Count")
    .sort_values("Complaint Date Only")
)
daily_trend["Complaint Date Only"] = pd.to_datetime(daily_trend["Complaint Date Only"])
daily_trend = daily_trend.set_index("Complaint Date Only").asfreq("D", fill_value=0).reset_index()

roll = daily_trend["Ticket Count"].rolling(window=7, min_periods=3)
daily_trend["Rolling Mean (7d)"] = roll.mean().round(2)
daily_trend["Rolling Std (7d)"] = roll.std().round(2)
daily_trend["Z-Score"] = (
    (daily_trend["Ticket Count"] - daily_trend["Rolling Mean (7d)"]) /
    daily_trend["Rolling Std (7d)"].replace(0, np.nan)
).round(2)
daily_trend["Is Spike"] = daily_trend["Z-Score"] > 2.0

spikes = daily_trend[daily_trend["Is Spike"]].copy()
print(f"\n--- Complaint Spikes Detected (Z-score > 2.0): {len(spikes)} day(s) ---")
if len(spikes):
    print(spikes[["Complaint Date Only", "Ticket Count", "Rolling Mean (7d)", "Z-Score"]]
          .to_string(index=False))

daily_trend.to_csv(PBI_DIR / "complaint_trend_daily.csv", index=False)

if len(spikes):
    spike_dates = spikes["Complaint Date Only"].dt.date.tolist()
    spike_detail = (
        df[df["Complaint Date"].dt.date.isin(spike_dates)]
        .groupby(["Event/Match", "Issue Category"])
        .size()
        .reset_index(name="Ticket Count")
        .sort_values("Ticket Count", ascending=False)
    )
    print("\n--- What drove the spike? ---")
    print(spike_detail.head(10).to_string(index=False))
    spike_detail.to_csv(PBI_DIR / "spike_breakdown.csv", index=False)

resolution_by_channel = (
    df.groupby("Support Channel")
    .agg(Ticket_Count=("Ticket ID", "count"),
         Avg_Resolution_Hours=("Resolution Time (Hours)", "mean"),
         Resolved_Pct=("Is Resolved", "mean"))
    .reset_index()
    .round(2)
)
resolution_by_channel["Resolved_Pct"] = (resolution_by_channel["Resolved_Pct"] * 100).round(1)
resolution_by_channel.to_csv(PBI_DIR / "resolution_by_channel.csv", index=False)
print("\n--- Resolution Performance by Support Channel ---")
print(resolution_by_channel.to_string(index=False))

status_breakdown = (
    df["Ticket Status"].value_counts()
    .rename_axis("Ticket Status")
    .reset_index(name="Ticket Count")
)
status_breakdown.to_csv(PBI_DIR / "ticket_status_breakdown.csv", index=False)

print("\n[DONE] All Power BI-ready CSVs written to:", PBI_DIR)
for f in sorted(PBI_DIR.glob("*.csv")):
    print("   -", f.name)
