"""
Research Funding Dashboard (Higher Education)
Federal obligations to higher-education recipients
FY2020–FY2026 · summed by RECIPIENT LOCATION · Source: USAspending.gov

Standalone page (Higher Ed). Kept structurally identical to the FFRDC and
Small-Business pages so the three can be merged into one multipage app with
shared helpers. Higher Ed is the only page that keeps the per-capita toggle.
The recipient-type values are confirmed-good, so no negotiation is needed —
the full higher-ed list is passed directly.
"""

import requests
import pandas as pd
import streamlit as st
import plotly.express as px

BASE = "https://api.usaspending.gov/api/v2"

# Display label -> official USAspending toptier agency NAME.
# The geography endpoint matches agencies by name, not by code.
AGENCIES = {
    "Department of Defense": "Department of Defense",
    "Department of Energy": "Department of Energy",
    "Department of Health and Human Services": "Department of Health and Human Services",
    "Department of Homeland Security": "Department of Homeland Security",
    "National Science Foundation": "National Science Foundation",
    "NASA": "National Aeronautics and Space Administration",
}
ALL_AGENCIES = "All agencies"

FY_RANGE = list(range(2020, 2027))  # FY2020 .. FY2026

# Higher-ed recipient types (OR'd together inside the recipient_type_names filter).
HE_RECIPIENT_TYPES = [
    "public_institution_of_higher_education",
    "private_institution_of_higher_education",
    "minority_serving_institution_of_higher_education",
    "school_of_forestry",
    "veterinary_college",
    "higher_education"
]

# 2023 Census estimates – per-capita normalisation (keys are 2-letter codes).
STATE_POP = {
    "AL": 5108468, "AK": 733406, "AZ": 7431344, "AR": 3067732, "CA": 38965193,
    "CO": 5877610, "CT": 3617176, "DE": 1031890, "FL": 22610726, "GA": 11029227,
    "HI": 1435138, "ID": 1964726, "IL": 12549689, "IN": 6862199, "IA": 3207004,
    "KS": 2940546, "KY": 4526154, "LA": 4573749, "ME": 1395722, "MD": 6180253,
    "MA": 7001399, "MI": 10037261, "MN": 5737915, "MS": 2939690, "MO": 6196156,
    "MT": 1132812, "NE": 1978379, "NV": 3194176, "NH": 1402054, "NJ": 9290841,
    "NM": 2114371, "NY": 19571216, "NC": 10835491, "ND": 783926, "OH": 11785935,
    "OK": 4053824, "OR": 4233358, "PA": 12961683, "RI": 1095962, "SC": 5373555,
    "SD": 919318, "TN": 7126489, "TX": 30503301, "UT": 3417734, "VT": 647464,
    "VA": 8642274, "WA": 7812880, "WV": 1770071, "WI": 5910955, "WY": 584057,
    "DC": 678972, "PR": 3205691, "GU": 153836, "VI": 87146, "AS": 43895,
    "MP": 47329,
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def fmt_money(v):
    if v is None or pd.isna(v):
        return "$0"
    if abs(v) >= 1e9:
        return f"${v / 1e9:.2f}B"
    if abs(v) >= 1e6:
        return f"${v / 1e6:.2f}M"
    if abs(v) >= 1e3:
        return f"${v / 1e3:.1f}K"
    return f"${v:,.0f}"


def fy_dates(fy):
    return {"start_date": f"{fy - 1}-10-01", "end_date": f"{fy}-09-30"}


def agency_filter(selection):
    """All six agencies (OR'd) when 'All agencies', else just the one."""
    names = (list(AGENCIES.values()) if selection == ALL_AGENCIES
             else [AGENCIES[selection]])
    return [{"type": "awarding", "tier": "toptier", "name": n} for n in names]


def build_filters(selection, fy, recipient_types, state_code=None):
    """Recipient-location-scoped filter block for a list of recipient types."""
    f = {
        "time_period": [fy_dates(fy)],
        "agencies": agency_filter(selection),
        "recipient_type_names": list(recipient_types),
    }
    if state_code:
        f["recipient_locations"] = [{"country": "USA", "state": state_code}]
    return f


# ---------------------------------------------------------------------------
# Cached API calls
# ---------------------------------------------------------------------------
@st.cache_data(ttl=3600, show_spinner=False)
def get_state_spending(selection, fy):
    payload = {
        "scope": "recipient_location",
        "geo_layer": "state",
        "filters": build_filters(selection, fy, HE_RECIPIENT_TYPES),
    }
    r = requests.post(f"{BASE}/search/spending_by_geography/", json=payload, timeout=60)
    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
    return pd.DataFrame(r.json().get("results", []))


@st.cache_data(ttl=3600, show_spinner=False)
def get_top_recipients(selection, fy, state_code=None, limit=15):
    payload = {
        "category": "recipient",
        "filters": build_filters(selection, fy, HE_RECIPIENT_TYPES, state_code=state_code),
        "limit": limit,
    }
    r = requests.post(f"{BASE}/search/spending_by_category/recipient",
                      json=payload, timeout=60)
    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
    return pd.DataFrame(r.json().get("results", []))


@st.cache_data(ttl=3600, show_spinner=False)
def get_yearly_totals(selection, fy_start, fy_end, state_code=None):
    rows = []
    for fy in range(fy_start, fy_end + 1):
        try:
            payload = {
                "scope": "recipient_location",
                "geo_layer": "state",
                "filters": build_filters(selection, fy, HE_RECIPIENT_TYPES,
                                         state_code=state_code),
            }
            resp = requests.post(f"{BASE}/search/spending_by_geography/",
                                 json=payload, timeout=60)
            if not resp.ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
            df = pd.DataFrame(resp.json().get("results", []))
            if not df.empty and "aggregated_amount" in df.columns:
                total = df["aggregated_amount"].fillna(0).sum()
                rows.append({"Fiscal Year": f"FY{fy}", "Total Obligations": total})
        except Exception as e:
            st.warning(f"FY{fy} failed: {e}")
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Research Funding Dashboard", layout="wide")
st.title("Research Funding Dashboard — Higher Education")
st.caption(
    "Federal obligations to higher-education recipients · FY2020–FY2026 · "
    "summed by recipient location · Source: USAspending.gov"
)

with st.sidebar:
    st.header("Filters")
    agency_selection = st.selectbox("Agency", [ALL_AGENCIES] + list(AGENCIES.keys()),
                                    index=0)
    fy = st.selectbox("Fiscal Year (snapshot)", FY_RANGE, index=len(FY_RANGE) - 2)
    per_capita = st.toggle("Per-capita obligations", value=False,
                           help="Color the map by obligations per resident "
                                "(state population, 2023 Census).")
    st.divider()
    st.caption("Summed by **recipient location** (recipient's HQ state).")

st.info(f"**View:** Higher-ed recipients · {agency_selection} · FY{fy} · recipient location")

# ----- Fetch state data -----
with st.spinner("Loading state-level data..."):
    try:
        state_df = get_state_spending(agency_selection, fy)
    except Exception as e:
        st.error(f"Failed to load state data: {e}")
        st.stop()

with st.expander("🔧 API debug", expanded=False):
    st.write("**Recipient types:**", ", ".join(HE_RECIPIENT_TYPES))
    st.write(f"**Rows returned:** {len(state_df)}")

if state_df.empty or "aggregated_amount" not in state_df.columns:
    st.warning("No data returned for this selection.")
    st.stop()

# ----- Top-line metrics -----
total_obs = state_df["aggregated_amount"].fillna(0).sum()
n_states = int((state_df["aggregated_amount"].fillna(0) > 0).sum())

c1, c2, c3 = st.columns(3)
c1.metric("Total obligations", fmt_money(total_obs))
c2.metric("States/territories with activity", n_states)
c3.metric("Mean per state", fmt_money(total_obs / max(n_states, 1)))

# ----- Choropleth (with optional per-capita coloring) -----
map_df = state_df.copy()
if "shape_code" in map_df.columns:
    map_df = map_df.rename(columns={"shape_code": "state"})
map_df["population"] = map_df["state"].map(STATE_POP)
map_df["per_capita"] = map_df["aggregated_amount"].fillna(0) / map_df["population"]

color_col = "per_capita" if per_capita else "aggregated_amount"
color_label = "Per-capita ($/person)" if per_capita else "Obligations ($)"

title_suffix = " · per capita" if per_capita else ""
st.subheader(f"Geographic distribution — recipient location (FY{fy}){title_suffix}")

fig_map = px.choropleth(
    map_df,
    locations="state",
    locationmode="USA-states",
    color=color_col,
    hover_name="display_name" if "display_name" in map_df.columns else "state",
    hover_data={"aggregated_amount": ":$,.0f", "per_capita": ":$,.2f", "state": False},
    color_continuous_scale="Viridis",
    scope="usa",
    labels={color_col: color_label},
)
fig_map.update_layout(margin=dict(l=0, r=0, t=10, b=0), height=480)
st.plotly_chart(fig_map, use_container_width=True)

st.caption(
    "ℹ️ US territories are included in totals but not drawn on the contiguous-US map. "
    "Per-capita uses 2023 Census state population."
)

# ----- State drill-down for recipients -----
st.subheader("Top higher-ed recipients")
states_with_activity = sorted(
    map_df[map_df["aggregated_amount"].fillna(0) > 0]["state"].dropna().unique()
)
state_pick = st.selectbox("Filter recipients by state",
                          ["(All states)"] + list(states_with_activity), index=0)
state_filter = None if state_pick == "(All states)" else state_pick

with st.spinner("Loading recipients..."):
    try:
        rec_df = get_top_recipients(agency_selection, fy, state_code=state_filter)
    except Exception as e:
        st.error(f"Failed to load recipients: {e}")
        rec_df = pd.DataFrame()

if rec_df.empty or "amount" not in rec_df.columns:
    st.info("No recipients match this selection.")
else:
    plot_df = rec_df.head(15).iloc[::-1]
    fig_rec = px.bar(
        plot_df, x="amount", y="name", orientation="h",
        labels={"amount": "Obligations ($)", "name": "Recipient"},
        text=plot_df["amount"].apply(fmt_money),
    )
    fig_rec.update_traces(textposition="outside")
    fig_rec.update_layout(margin=dict(l=0, r=0, t=10, b=0), height=520)
    st.plotly_chart(fig_rec, use_container_width=True)
    with st.expander("Show raw recipient table"):
        show = rec_df.copy()
        if "amount" in show.columns:
            show["amount_fmt"] = show["amount"].apply(fmt_money)
        st.dataframe(show, use_container_width=True)

# ----- Multi-year trend -----
st.subheader("Multi-year trend (FY2020–FY2026)")
trend_pick = st.selectbox("Trend scope", ["(National total)"] + list(states_with_activity),
                          index=0, key="trend_scope")
trend_filter = None if trend_pick == "(National total)" else trend_pick

with st.spinner("Loading yearly trend..."):
    trend_df = get_yearly_totals(agency_selection, FY_RANGE[0], FY_RANGE[-1],
                                 state_code=trend_filter)

if trend_df.empty:
    st.info("No trend data available.")
else:
    fig_trend = px.line(trend_df, x="Fiscal Year", y="Total Obligations",
                        markers=True, labels={"Total Obligations": "Obligations ($)"})
    fig_trend.update_layout(margin=dict(l=0, r=0, t=10, b=0), height=380)
    st.plotly_chart(fig_trend, use_container_width=True)

st.divider()
with st.expander("About this page"):
    st.markdown(
        "This page covers federal obligations to **higher-education** recipients — "
        "public and private institutions, minority-serving institutions, schools of "
        "forestry, and veterinary colleges. It's a separate recipient category from "
        "Small Business and FFRDC, so the three pages don't overlap.\n\n"
        "All figures are summed by **recipient location** (the institution's HQ state), "
        "never place of performance. 'All agencies' sums DoD, DOE, HHS, DHS, NSF, and "
        "NASA in a single query; you can also pick one agency at a time. The per-capita "
        "toggle re-colors the map by obligations per resident."
    )
