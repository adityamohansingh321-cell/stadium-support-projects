"""
01_generate_data.py
--------------------
Generates a realistic, intentionally messy stadium customer-support ticket
dataset (as if exported from a helpdesk/CRM system).

Messiness injected on purpose (so the cleaning step in 02_clean_and_analyze.py
has real work to do, just like a real-world export would):
    - Missing values in Resolution Date, Resolution Time, Customer Rating, Refund Amount
    - Duplicate ticket rows
    - Inconsistent category casing / spacing ("refund", "Refund ", "REFUND")
    - Inconsistent date formats
    - Stray whitespace in text fields
    - A few negative / impossible resolution times (data entry errors)
    - An intentional complaint SPIKE around one event (to be caught by trend analysis)

Output: data/raw_support_tickets.csv
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path
import random

RNG_SEED = 42
random.seed(RNG_SEED)
np.random.seed(RNG_SEED)

N_TICKETS = 4200

STADIUMS = [
    "Wankhede Stadium", "Eden Gardens", "M. Chinnaswamy Stadium",
    "Narendra Modi Stadium", "Arun Jaitley Stadium", "MA Chidambaram Stadium",
]

EVENTS = [
    ("MI vs CSK",        "Wankhede Stadium"),
    ("MI vs RCB",        "Wankhede Stadium"),
    ("KKR vs SRH",       "Eden Gardens"),
    ("KKR vs GT",        "Eden Gardens"),
    ("RCB vs PBKS",      "M. Chinnaswamy Stadium"),
    ("RCB vs DC",        "M. Chinnaswamy Stadium"),
    ("GT vs LSG",        "Narendra Modi Stadium"),
    ("IND vs AUS Final", "Narendra Modi Stadium"),
    ("DC vs RR",         "Arun Jaitley Stadium"),
    ("DC vs MI",         "Arun Jaitley Stadium"),
    ("CSK vs KKR",       "MA Chidambaram Stadium"),
    ("CSK vs SRH",       "MA Chidambaram Stadium"),
]

TICKET_TYPES = ["General Stand", "Premium Stand", "VIP Box", "Corporate Box", "Season Pass"]

ISSUE_CATEGORIES = [
    "Refund Request", "Seat Not As Described", "Duplicate Booking",
    "Entry Denied", "Ticket Not Received", "Payment Failed But Charged",
    "Event Cancelled/Rescheduled", "Gate Confusion", "Wrong Ticket Type Issued",
    "App/Website Issue", "Overcrowding At Gate", "Staff Behaviour Complaint",
]

CATEGORY_VARIANTS = {
    "Refund Request": ["Refund Request", "refund request", "REFUND REQUEST", " Refund Request "],
    "Seat Not As Described": ["Seat Not As Described", "seat not as described "],
    "Entry Denied": ["Entry Denied", "entry denied", "ENTRY DENIED"],
    "Gate Confusion": ["Gate Confusion", "gate confusion "],
}

ISSUE_DESCRIPTIONS = {
    "Refund Request": [
        "Event was rescheduled, want refund for original tickets.",
        "Requesting refund as I could not attend due to travel issue.",
        "Ticket was cancelled by organizer, refund not processed yet.",
    ],
    "Seat Not As Described": [
        "Seat listed as premium but was in general stand.",
        "View was obstructed by pillar, not mentioned during booking.",
        "Seat number printed on ticket did not exist in the stand.",
    ],
    "Duplicate Booking": [
        "Charged twice for the same match, same seat number.",
        "Received two tickets for one booking, only paid once.",
    ],
    "Entry Denied": [
        "Was denied entry despite valid ticket and ID proof.",
        "Gate staff said ticket was already scanned, but I was entering first time.",
    ],
    "Ticket Not Received": [
        "Paid for ticket but e-ticket never arrived in email or app.",
        "Booking confirmation received but PDF ticket missing.",
    ],
    "Payment Failed But Charged": [
        "Payment showed failed on app but amount was deducted from bank.",
        "Got charged twice due to app crash during payment.",
    ],
    "Event Cancelled/Rescheduled": [
        "Match got postponed due to rain, no clear refund communication.",
        "Event cancelled last minute, no alternate date offered.",
    ],
    "Gate Confusion": [
        "Signage for Gate 4 and Gate 4A was unclear, missed first innings.",
        "Volunteers gave wrong directions to the stand.",
    ],
    "Wrong Ticket Type Issued": [
        "Booked VIP box but received general stand ticket.",
        "Season pass barcode linked to wrong ticket category.",
    ],
    "App/Website Issue": [
        "App crashed repeatedly while trying to download ticket.",
        "Website checkout page kept timing out during payment.",
    ],
    "Overcrowding At Gate": [
        "Extremely long queue at Gate 2, no crowd management visible.",
        "Overcrowding near entry gate caused safety concerns.",
    ],
    "Staff Behaviour Complaint": [
        "Security staff was rude while checking bags.",
        "Ushers were unhelpful when asked for seat directions.",
    ],
}

SUPPORT_CHANNELS = ["Email", "Phone", "Live Chat", "Social Media", "Helpdesk Counter"]
TICKET_STATUSES = ["Resolved", "Open", "In Progress", "Escalated", "Closed - No Action"]

def random_date(start, end):
    delta = end - start
    return start + timedelta(days=random.randint(0, delta.days),
                              hours=random.randint(0, 23),
                              minutes=random.randint(0, 59))

def messy_date_format(dt):
    """Return the date in one of several plausible export formats."""
    if pd.isna(dt):
        return np.nan
    fmt = random.choice([
        "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M", "%d-%b-%Y %H:%M",
        "%m/%d/%Y %H:%M",
    ])
    return dt.strftime(fmt)

SEASON_START = datetime(2025, 3, 20)
SEASON_END = datetime(2025, 6, 5)

rows = []
ticket_num = 100000

spike_event, spike_stadium = EVENTS[7]  # "IND vs AUS Final"
spike_window_start = SEASON_START + timedelta(days=55)
spike_window_end = spike_window_start + timedelta(days=2)

for i in range(N_TICKETS):
    ticket_num += 1
    ticket_id = f"TCKT-{ticket_num}"
    customer_id = f"CUST-{random.randint(10000, 25000)}"

    if random.random() < 0.07:
        event, stadium = spike_event, spike_stadium
        booking_date = random_date(SEASON_START, spike_window_start - timedelta(days=1))
        complaint_date = random_date(spike_window_start, spike_window_end)
    else:
        event, stadium = random.choice(EVENTS)
        booking_date = random_date(SEASON_START, SEASON_END - timedelta(days=3))
        complaint_date = booking_date + timedelta(days=random.randint(0, 10),
                                                    hours=random.randint(0, 12))

    ticket_type = random.choice(TICKET_TYPES)
    seat_gate = f"Gate {random.randint(1, 12)} - {random.choice(['A','B','C','D'])}{random.randint(1,40)}"

    category = random.choices(
        ISSUE_CATEGORIES,
        weights=[18, 12, 6, 10, 8, 7, 6, 9, 5, 7, 8, 4],
        k=1
    )[0]
    if category in CATEGORY_VARIANTS and random.random() < 0.35:
        category_raw = random.choice(CATEGORY_VARIANTS[category])
    else:
        category_raw = category

    description = random.choice(ISSUE_DESCRIPTIONS[category])
    if random.random() < 0.1:
        description = "  " + description + "   "

    status = random.choices(
        TICKET_STATUSES, weights=[55, 12, 10, 8, 15], k=1
    )[0]

    resolution_date = np.nan
    resolution_time_hours = np.nan
    if status in ("Resolved", "Closed - No Action"):
        res_delay_hours = max(1, np.random.gamma(shape=2.0, scale=18))  # right-skewed
        resolution_date = complaint_date + timedelta(hours=res_delay_hours)
        resolution_time_hours = round(res_delay_hours, 1)
        if random.random() < 0.01:
            resolution_time_hours = -abs(resolution_time_hours)
    elif status == "Escalated" and random.random() < 0.3:
        res_delay_hours = max(1, np.random.gamma(shape=3.0, scale=30))
        resolution_date = complaint_date + timedelta(hours=res_delay_hours)
        resolution_time_hours = round(res_delay_hours, 1)

    refund_amount = 0.0
    if category in ("Refund Request", "Event Cancelled/Rescheduled",
                     "Payment Failed But Charged", "Duplicate Booking"):
        base_price = {"General Stand": 800, "Premium Stand": 1800,
                      "VIP Box": 4500, "Corporate Box": 9000, "Season Pass": 15000}[ticket_type]
        if random.random() < 0.75:  # most such complaints get some refund
            refund_amount = round(base_price * random.uniform(0.5, 1.0), 2)
    elif random.random() < 0.03:
        refund_amount = round(random.uniform(200, 1000), 2)

    customer_rating = np.nan
    if status in ("Resolved", "Closed - No Action") and random.random() < 0.7:
        if category in ("Entry Denied", "Staff Behaviour Complaint", "Overcrowding At Gate"):
            customer_rating = np.random.choice([1, 2, 3], p=[0.5, 0.35, 0.15])
        else:
            customer_rating = np.random.choice([1, 2, 3, 4, 5], p=[0.05, 0.1, 0.2, 0.35, 0.3])

    channel = random.choice(SUPPORT_CHANNELS)

    rows.append({
        "Ticket ID": ticket_id,
        "Customer ID": customer_id,
        "Event/Match": event,
        "Stadium": stadium,
        "Ticket Type": ticket_type,
        "Seat/Gate": seat_gate,
        "Issue Category": category_raw,
        "Issue Description": description,
        "Booking Date": messy_date_format(booking_date),
        "Complaint Date": messy_date_format(complaint_date),
        "Resolution Date": messy_date_format(resolution_date) if not pd.isna(resolution_date) else np.nan,
        "Resolution Time (Hours)": resolution_time_hours,
        "Ticket Status": status,
        "Refund Amount": refund_amount if refund_amount != 0.0 else (np.nan if random.random() < 0.3 else 0.0),
        "Customer Rating": customer_rating,
        "Support Channel": channel,
    })

df = pd.DataFrame(rows)

dup_sample = df.sample(frac=0.015, random_state=RNG_SEED)
df = pd.concat([df, dup_sample], ignore_index=True)

for _ in range(5):
    df.loc[len(df)] = [np.nan] * len(df.columns)

df = df.sample(frac=1.0, random_state=RNG_SEED).reset_index(drop=True)

base_dir = Path(__file__).resolve().parents[1]
out_path = base_dir / "data" / "raw_support_tickets.csv"
out_path.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(out_path, index=False)
print(f"Generated {len(df)} rows -> {out_path}")
print(df.isna().sum())
