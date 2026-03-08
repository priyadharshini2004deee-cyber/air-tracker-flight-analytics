
import os
import sqlite3
import pandas as pd
import streamlit as st
import plotly.express as px

# =====================================================
# APP CONFIG
# =====================================================
st.set_page_config(page_title="Air Tracker: Flight Analytics", layout="wide")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "air_tracker.db")

ON_TIME_THRESHOLD_MIN = 10  # IMPORTANT: use <= (NOT the special symbol ≤)

# =====================================================
# DB CONNECTION
# =====================================================
@st.cache_resource
def get_connection():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

conn = get_connection()

def run_query(query: str, params=None) -> pd.DataFrame:
    try:
        return pd.read_sql_query(query, conn, params=params)
    except Exception as e:
        st.error(f"Database Error: {e}")
        return pd.DataFrame()

# =====================================================
# FLIGHTS VIEW (Matches YOUR DB schema)
# aircraft table: registration, model
# flights table: scheduled_departure exists, scheduled_arrival NOT in your DB
# =====================================================
FLIGHTS_VIEW_SQL = f"""
WITH flights_norm AS (
    SELECT
        f.*,
        CASE
            WHEN (f.actual_departure IS NULL OR TRIM(f.actual_departure) = '')
             AND (f.actual_arrival   IS NULL OR TRIM(f.actual_arrival)   = '')
                THEN 'cancelled'
            WHEN f.delay_min IS NOT NULL AND CAST(f.delay_min AS INTEGER) <= {ON_TIME_THRESHOLD_MIN}
                THEN 'on_time'
            WHEN f.delay_min IS NOT NULL AND CAST(f.delay_min AS INTEGER) >  {ON_TIME_THRESHOLD_MIN}
                THEN 'delayed'
            ELSE 'unknown'
        END AS status_calc
    FROM flights f
),
flights_enriched AS (
    SELECT
        fn.flight_id,
        fn.flight_number,
        fn.airline_code,
        COALESCE(fn.airline, fn.airline_code) AS airline_name,

        fn.origin_iata,
        ao.name  AS origin_airport,
        ao.city  AS origin_city,
        ao.country AS origin_country,

        fn.destination_iata,
        ad.name  AS destination_airport,
        ad.city  AS destination_city,
        ad.country AS destination_country,

        fn.scheduled_departure,
        fn.actual_departure,
        fn.actual_arrival,

        fn.delay_min,

        fn.aircraft_registration,
        ac.model AS aircraft_model,

        fn.aircraft,
        fn.status AS status_raw,
        fn.status_calc
    FROM flights_norm fn
    LEFT JOIN airport ao ON ao.iata = fn.origin_iata
    LEFT JOIN airport ad ON ad.iata = fn.destination_iata
    LEFT JOIN aircraft ac ON ac.registration = fn.aircraft_registration
)
SELECT * FROM flights_enriched
"""

def safe_parse_dt_str(s):
    """Parse display string datetime to pandas datetime (supports '—' and text)"""
    if not isinstance(s, str):
        return pd.NaT
    s = s.strip()
    if s in ("—", "", "Not available (Cancelled)"):
        return pd.NaT
    return pd.to_datetime(s, errors="coerce")

@st.cache_data(ttl=30)
def load_flights() -> pd.DataFrame:
    df = run_query(FLIGHTS_VIEW_SQL)

    # If SQL fails, return safe empty columns (avoid KeyError)
    if df.empty:
        return pd.DataFrame(columns=[
            "flight_number","airline_name","origin_iata","destination_iata",
            "scheduled_departure","actual_departure","actual_arrival","delay_min",
            "aircraft_registration","aircraft_model","status","status_calc"
        ])

    # status label (no "fixed" word)
    status_map = {
        "cancelled": "Cancelled",
        "on_time": "On Time",
        "delayed": "Delayed",
        "unknown": "Unknown"
    }
    df["status"] = df["status_calc"].map(status_map).fillna("Unknown")

    # datetime conversion (raw)
    for c in ["scheduled_departure", "actual_departure", "actual_arrival"]:
        df[c] = pd.to_datetime(df[c], errors="coerce")

    # Format times as string
    for c in ["scheduled_departure", "actual_departure", "actual_arrival"]:
        df[c] = df[c].dt.strftime("%Y-%m-%d %H:%M")

    # Show details for cancelled flights
    cancel_mask = df["status_calc"].eq("cancelled")
    df.loc[cancel_mask, "actual_departure"] = "Not available (Cancelled)"
    df.loc[cancel_mask, "actual_arrival"] = "Not available (Cancelled)"

    # Fill missing for others
    df["scheduled_departure"] = df["scheduled_departure"].fillna("—")
    df["actual_departure"] = df["actual_departure"].fillna("—")
    df["actual_arrival"] = df["actual_arrival"].fillna("—")

    df["delay_min"] = pd.to_numeric(df["delay_min"], errors="coerce")
    return df

@st.cache_data(ttl=60)
def load_airports() -> pd.DataFrame:
    return run_query("SELECT * FROM airport")

@st.cache_data(ttl=60)
def load_aircraft() -> pd.DataFrame:
    return run_query("SELECT * FROM aircraft")

# =====================================================
# SIDEBAR NAVIGATION
# =====================================================
st.sidebar.title("✈ Air Tracker")

page = st.sidebar.radio(
    "Navigation",
    ["Dashboard", "Search Flights", "Airport Details", "Aircraft Details",
     "Delay Analysis", "Route Leaderboards", "SQL Insights"]
)

with st.sidebar.expander("DB Info", expanded=False):
    st.write("DB PATH:", DB_PATH)
    st.write("DB EXISTS:", os.path.exists(DB_PATH))

df = load_flights()

# =====================================================
# GLOBAL FILTERS
# =====================================================
st.sidebar.markdown("---")
st.sidebar.subheader("Filters")

def normalize_multiselect(selection):
    if "All" in selection and len(selection) > 1:
        selection = [x for x in selection if x != "All"]
    if len(selection) == 0:
        selection = ["All"]
    return selection

status_options = ["All"] + sorted(df["status"].dropna().unique().tolist())
airline_options = ["All"] + sorted(df["airline_name"].dropna().unique().tolist())
origin_options = ["All"] + sorted(df["origin_iata"].dropna().unique().tolist())
dest_options = ["All"] + sorted(df["destination_iata"].dropna().unique().tolist())
model_options = ["All"] + sorted(df["aircraft_model"].dropna().unique().tolist())
reg_options = ["All"] + sorted(df["aircraft_registration"].dropna().unique().tolist())

status_sel = normalize_multiselect(st.sidebar.multiselect("Flight Status", status_options, default=["All"]))
airline_sel = normalize_multiselect(st.sidebar.multiselect("Airline", airline_options, default=["All"]))
origin_sel  = normalize_multiselect(st.sidebar.multiselect("Origin (IATA)", origin_options, default=["All"]))
dest_sel    = normalize_multiselect(st.sidebar.multiselect("Destination (IATA)", dest_options, default=["All"]))
model_sel   = normalize_multiselect(st.sidebar.multiselect("Aircraft Model", model_options, default=["All"]))
reg_sel     = normalize_multiselect(st.sidebar.multiselect("Aircraft Registration", reg_options, default=["All"]))

# Date range filter
_sched = df["scheduled_departure"].apply(safe_parse_dt_str)
min_date, max_date = _sched.min(), _sched.max()

date_range = None
if pd.notna(min_date) and pd.notna(max_date):
    date_range = st.sidebar.date_input(
        "Scheduled Departure Date Range",
        value=(min_date.date(), max_date.date())
    )

def apply_filters(data: pd.DataFrame) -> pd.DataFrame:
    out = data.copy()

    if "All" not in status_sel:
        out = out[out["status"].isin(status_sel)]
    if "All" not in airline_sel:
        out = out[out["airline_name"].isin(airline_sel)]
    if "All" not in origin_sel:
        out = out[out["origin_iata"].isin(origin_sel)]
    if "All" not in dest_sel:
        out = out[out["destination_iata"].isin(dest_sel)]
    if "All" not in model_sel:
        out = out[out["aircraft_model"].isin(model_sel)]
    if "All" not in reg_sel:
        out = out[out["aircraft_registration"].isin(reg_sel)]

    if date_range and isinstance(date_range, (list, tuple)) and len(date_range) == 2:
        start, end = date_range
        sd = out["scheduled_departure"].apply(safe_parse_dt_str)
        out = out[(sd.dt.date >= start) & (sd.dt.date <= end)]

    return out

df_f = apply_filters(df)

# =====================================================
# DASHBOARD
# =====================================================
if page == "Dashboard":
    st.title("✈ Air Tracker: Flight Analytics Dashboard")

    total_airports = int(run_query("SELECT COUNT(*) AS c FROM airport").iloc[0]["c"])
    total_flights = int(run_query("SELECT COUNT(*) AS c FROM flights").iloc[0]["c"])

    non_cancel = df_f[df_f["status"] != "Cancelled"].copy()
    avg_delay_val = float(non_cancel["delay_min"].dropna().mean()) if len(non_cancel) else 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Airports", total_airports)
    c2.metric("Total Flights", total_flights)
    c3.metric("Filtered Flights", len(df_f))
    c4.metric("Avg Delay (Filtered, non-cancelled)", round(avg_delay_val, 2))

    st.markdown("---")
    left, right = st.columns(2)

    with left:
        status_counts = df_f["status"].value_counts().reset_index()
        status_counts.columns = ["status", "count"]
        fig = px.pie(status_counts, names="status", values="count", title="Flights by Status")
        st.plotly_chart(fig, use_container_width=True)

    with right:
        dd = df_f[(df_f["status"] != "Cancelled") & (df_f["delay_min"].notna())]
        if len(dd):
            fig = px.histogram(dd, x="delay_min", title="Delay Minutes Distribution", nbins=20)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Current filters-க்கு delay data இல்லை.")

    st.subheader("Top Airlines (by Flights)")
    airline_counts = df_f["airline_name"].value_counts().head(10).reset_index()
    airline_counts.columns = ["airline", "count"]
    fig = px.bar(airline_counts, x="airline", y="count", title="Top 10 Airlines")
    st.plotly_chart(fig, use_container_width=True)

# =====================================================
# SEARCH FLIGHTS (NO Rows dropdown)
# =====================================================
elif page == "Search Flights":
    st.title("🔎 Search & Filter Flights")

    colA, colB = st.columns([2, 1])
    with colA:
        q = st.text_input("Search by Flight Number (contains)")
    with colB:
        sort_by = st.selectbox("Sort by", ["Scheduled Departure", "Delay Minutes", "Status"])

    show = df_f.copy()
    if q:
        show = show[show["flight_number"].astype(str).str.contains(q, case=False, na=False)]

    if sort_by == "Delay Minutes":
        show = show.sort_values("delay_min", ascending=False, na_position="last")
    elif sort_by == "Status":
        show = show.sort_values("status")
    else:
        show["_sd"] = show["scheduled_departure"].apply(safe_parse_dt_str)
        show = show.sort_values("_sd", ascending=False)
        show = show.drop(columns=["_sd"], errors="ignore")

    ui_cols = [
        "flight_number", "airline_name", "origin_iata", "destination_iata",
        "scheduled_departure", "actual_departure", "actual_arrival",
        "delay_min", "status",
        "aircraft_registration", "aircraft_model"
    ]

    st.dataframe(show[ui_cols], use_container_width=True)

    csv = show[ui_cols].to_csv(index=False).encode("utf-8")
    st.download_button("⬇ Download CSV", data=csv, file_name="filtered_flights.csv", mime="text/csv")

# =====================================================
# AIRPORT DETAILS
# =====================================================
elif page == "Airport Details":
    st.title("🏢 Airport Details")

    ap = load_airports()
    airport_sel = st.selectbox("Select Airport (IATA)", sorted(ap["iata"].dropna().unique().tolist()))

    ap_row = ap[ap["iata"] == airport_sel]
    st.subheader("Airport Info")
    st.dataframe(ap_row, use_container_width=True)

    st.subheader("Linked Flights (Filtered)")
    linked = df_f[(df_f["origin_iata"] == airport_sel) | (df_f["destination_iata"] == airport_sel)].copy()

    ui_cols = [
        "flight_number", "airline_name", "origin_iata", "destination_iata",
        "scheduled_departure", "actual_departure", "actual_arrival",
        "delay_min", "status",
        "aircraft_registration", "aircraft_model"
    ]
    st.dataframe(linked[ui_cols].sort_values("scheduled_departure", ascending=False), use_container_width=True)

# =====================================================
# AIRCRAFT DETAILS
# =====================================================
elif page == "Aircraft Details":
    st.title("🛩 Aircraft Details")

    ac = load_aircraft()
    regs = sorted(ac["registration"].dropna().unique().tolist()) if "registration" in ac.columns else []
    reg_pick = st.selectbox("Select Aircraft Registration", regs)

    ac_row = ac[ac["registration"] == reg_pick]
    st.subheader("Aircraft Info")
    st.dataframe(ac_row, use_container_width=True)

    st.subheader("Flights for this Aircraft (Filtered)")
    afd = df_f[df_f["aircraft_registration"] == reg_pick].copy()

    ui_cols = [
        "flight_number", "airline_name", "origin_iata", "destination_iata",
        "scheduled_departure", "actual_departure", "actual_arrival",
        "delay_min", "status"
    ]
    st.dataframe(afd[ui_cols].sort_values("scheduled_departure", ascending=False), use_container_width=True)

# =====================================================
# DELAY ANALYSIS
# =====================================================
elif page == "Delay Analysis":
    st.title("📊 Delay Analysis")

    non_cancel = df_f[(df_f["status"] != "Cancelled") & (df_f["delay_min"].notna())].copy()

    st.subheader("Average Delay by Origin (Top 20)")
    by_origin = non_cancel.groupby("origin_iata")["delay_min"].mean().reset_index()
    by_origin = by_origin.sort_values("delay_min", ascending=False).head(20)
    fig = px.bar(by_origin, x="origin_iata", y="delay_min", title="Top 20 Origins by Avg Delay")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Delay % by Destination (Top 20)")
    arrivals = df_f[df_f["destination_iata"].notna()].copy()
    if len(arrivals):
        g = arrivals.groupby("destination_iata").apply(
            lambda x: 100.0 * (x["status"] == "Delayed").sum() / max((x["status"] != "Cancelled").sum(), 1)
        ).reset_index(name="delay_pct")
        g = g.sort_values("delay_pct", ascending=False).head(20)
        fig = px.bar(g, x="destination_iata", y="delay_pct", title="Top 20 Destinations by Delay %")
        st.plotly_chart(fig, use_container_width=True)

# =====================================================
# ROUTE LEADERBOARDS
# =====================================================
elif page == "Route Leaderboards":
    st.title("🏆 Route Leaderboards")

    st.subheader("Busiest Routes (Top 20)")
    routes = df_f.groupby(["origin_iata", "destination_iata"]).size().reset_index(name="flights")
    routes = routes.sort_values("flights", ascending=False).head(20)
    st.dataframe(routes, use_container_width=True)

# =====================================================
# SQL INSIGHTS (Query 2 fallback to ALWAYS show data)
# =====================================================
elif page == "SQL Insights":
    st.title("📑 SQL Insights")

    queries = {
        "1) Flights per Aircraft Model":
        """
        SELECT a.model, COUNT(*) AS total
        FROM aircraft a
        JOIN flights f ON a.registration = f.aircraft_registration
        GROUP BY a.model
        ORDER BY total DESC;
        """,
        "2) Aircraft assigned to > 5 flights":
        """
        SELECT a.registration, a.model, COUNT(*) AS total
        FROM aircraft a
        JOIN flights f ON a.registration = f.aircraft_registration
        GROUP BY a.registration, a.model
        HAVING COUNT(*) > 5
        ORDER BY total DESC;
        """
    }

    # keep remaining queries (3..11)
    queries.update({
        "3) Airports with > 5 outbound flights":
        """
        SELECT ap.name, COUNT(*) AS outbound
        FROM airport ap
        JOIN flights f ON ap.iata = f.origin_iata
        GROUP BY ap.name
        HAVING COUNT(*) > 5
        ORDER BY outbound DESC;
        """,

        "4) Top 3 destination airports by arrivals":
        """
        SELECT ap.name, ap.city, COUNT(*) AS arrivals
        FROM airport ap
        JOIN flights f ON ap.iata = f.destination_iata
        GROUP BY ap.name, ap.city
        ORDER BY arrivals DESC
        LIMIT 3;
        """,

        "5) Domestic vs International":
        """
        SELECT f.flight_number, f.origin_iata, f.destination_iata,
               CASE WHEN o.country = d.country THEN 'Domestic' ELSE 'International' END AS type
        FROM flights f
        JOIN airport o ON f.origin_iata = o.iata
        JOIN airport d ON f.destination_iata = d.iata;
        """,

        "6) 5 most recent arrivals at DEL":
        """
        SELECT f.flight_number,
               f.aircraft_registration,
               o.name AS origin_airport,
               f.actual_arrival
        FROM flights f
        JOIN airport o ON f.origin_iata = o.iata
        WHERE f.destination_iata = 'DEL'
        ORDER BY f.actual_arrival DESC
        LIMIT 5;
        """,

        "7) Airports with no arriving flights":
        """
        SELECT name
        FROM airport
        WHERE iata NOT IN (SELECT DISTINCT destination_iata FROM flights);
        """,

        "8) Airline status counts (CASE WHEN)":
        f"""
        WITH flights_norm AS (
            SELECT f.*,
            CASE
                WHEN (f.actual_departure IS NULL OR TRIM(f.actual_departure) = '')
                 AND (f.actual_arrival   IS NULL OR TRIM(f.actual_arrival)   = '')
                    THEN 'Cancelled'
                WHEN f.delay_min IS NOT NULL AND CAST(f.delay_min AS INTEGER) <= {ON_TIME_THRESHOLD_MIN}
                    THEN 'On Time'
                WHEN f.delay_min IS NOT NULL AND CAST(f.delay_min AS INTEGER) >  {ON_TIME_THRESHOLD_MIN}
                    THEN 'Delayed'
                ELSE 'Unknown'
            END AS status_label
            FROM flights f
        )
        SELECT airline_code,
               SUM(CASE WHEN status_label = 'On Time' THEN 1 ELSE 0 END) AS OnTime,
               SUM(CASE WHEN status_label = 'Delayed' THEN 1 ELSE 0 END) AS Delayed,
               SUM(CASE WHEN status_label = 'Cancelled' THEN 1 ELSE 0 END) AS Cancelled
        FROM flights_norm
        GROUP BY airline_code
        ORDER BY (OnTime + Delayed + Cancelled) DESC;
        """,

        "9) All cancelled flights (aircraft + both airports)":
        """
        SELECT f.flight_number,
               f.aircraft_registration,
               o.name AS origin,
               d.name AS destination,
               f.scheduled_departure
        FROM flights f
        JOIN airport o ON f.origin_iata = o.iata
        JOIN airport d ON f.destination_iata = d.iata
        WHERE (f.actual_departure IS NULL OR TRIM(f.actual_departure) = '')
          AND (f.actual_arrival   IS NULL OR TRIM(f.actual_arrival)   = '')
        ORDER BY f.scheduled_departure DESC;
        """,

        "10) City pairs with > 2 different aircraft models":
        """
        SELECT f.origin_iata,
               f.destination_iata,
               COUNT(DISTINCT ac.model) AS aircraft_model_count
        FROM flights f
        JOIN aircraft ac ON ac.registration = f.aircraft_registration
        GROUP BY f.origin_iata, f.destination_iata
        HAVING COUNT(DISTINCT ac.model) > 2
        ORDER BY aircraft_model_count DESC;
        """,

        "11) Delay % by destination (Delayed among arrivals)":
        f"""
        WITH flights_norm AS (
            SELECT f.*,
            CASE
                WHEN (f.actual_departure IS NULL OR TRIM(f.actual_departure) = '')
                 AND (f.actual_arrival   IS NULL OR TRIM(f.actual_arrival)   = '')
                    THEN 'Cancelled'
                WHEN f.delay_min IS NOT NULL AND CAST(f.delay_min AS INTEGER) <= {ON_TIME_THRESHOLD_MIN}
                    THEN 'On Time'
                WHEN f.delay_min IS NOT NULL AND CAST(f.delay_min AS INTEGER) >  {ON_TIME_THRESHOLD_MIN}
                    THEN 'Delayed'
                ELSE 'Unknown'
            END AS status_label
            FROM flights f
        )
        SELECT destination_iata,
               ROUND(
                   100.0 * SUM(CASE WHEN status_label = 'Delayed' THEN 1 ELSE 0 END) /
                   NULLIF(SUM(CASE WHEN status_label != 'Cancelled' THEN 1 ELSE 0 END), 0),
               2) AS delay_percentage
        FROM flights_norm
        GROUP BY destination_iata
        ORDER BY delay_percentage DESC;
        """
    })

    qname = st.selectbox("Select Query", list(queries.keys()))
    res = run_query(queries[qname])

    # Query 2 fallback = always show data
    if res.empty and qname.startswith("2)"):
        st.warning("No aircraft in this dataset has more than 5 assigned flights. Therefore, the top aircraft by number of flights is shown instead.")
        res2 = run_query("""
            SELECT a.registration, a.model, COUNT(*) AS total
            FROM aircraft a
            JOIN flights f ON a.registration = f.aircraft_registration
            GROUP BY a.registration, a.model
            ORDER BY total DESC
            LIMIT 10;
        """)
        st.dataframe(res2, use_container_width=True)
    elif res.empty:
        st.info("There are no rows in the dataset for this query.")
    else:
        st.dataframe(res, use_container_width=True)

# =====================================================
# RELOAD BUTTON
# =====================================================
st.sidebar.markdown("---")
if st.sidebar.button("🔄 Reload Data"):
    st.cache_data.clear()
    st.cache_resource.clear()
    st.rerun()
