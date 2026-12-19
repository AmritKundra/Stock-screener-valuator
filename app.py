import pandas as pd
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="Fundamental Screener & Scenario Valuator", layout="wide")
st.title("Fundamental Stock Screener & Scenario Valuator")
st.caption("Built for quantitative screening, multi-scenario valuation, and transparent assumption testing.")

st.sidebar.header("1. Company Universe")
default_tickers = "AAPL, MSFT, GOOGL, AMZN, JPM, V, COST, UNH"
ticker_input = st.sidebar.text_area("Tickers (comma-separated)", value=default_tickers, height=80)
tickers = [t.strip().upper() for t in ticker_input.split(",") if t.strip()]

st.sidebar.header("2. Screening Criteria")
max_pe = st.sidebar.slider("Max Trailing P/E", min_value=5.0, max_value=80.0, value=35.0, step=1.0)
max_de = st.sidebar.slider("Max Debt-to-Equity (%)", min_value=0.0, max_value=300.0, value=150.0, step=10.0)
min_rev_growth = st.sidebar.slider("Min Revenue Growth (%)", min_value=-20.0, max_value=50.0, value=5.0, step=1.0)

st.sidebar.header("3. Scenario Multipliers (Base P/E)")
base_pe = st.sidebar.slider("Base Target P/E Multiple", min_value=8.0, max_value=45.0, value=22.0, step=1.0)
bear_discount = st.sidebar.slider("Bear Multiple Discount (%)", min_value=10, max_value=50, value=25, step=5)
bull_premium = st.sidebar.slider("Bull Multiple Premium (%)", min_value=10, max_value=50, value=25, step=5)
growth_horizon_yrs = st.sidebar.slider("Projection Horizon (Years)", min_value=1, max_value=5, value=3, step=1)


@st.cache_data(ttl=3600)
def fetch_metrics(symbol_list: list[str]) -> pd.DataFrame:
    rows = []
    for sym in symbol_list:
        try:
            info = yf.Ticker(sym).info or {}
            price = info.get("currentPrice") or info.get("regularMarketPrice")
            eps = info.get("trailingEps")
            pe = info.get("trailingPE")
            de = info.get("debtToEquity")
            rev_growth = info.get("revenueGrowth")
            sector = info.get("sector", "N/A")
            name = info.get("shortName", sym)

            rows.append({
                "Ticker": sym,
                "Company": name,
                "Sector": sector,
                "Price ($)": round(float(price), 2) if price is not None else None,
                "Trailing EPS ($)": round(float(eps), 2) if eps is not None else None,
                "Trailing P/E": round(float(pe), 1) if pe is not None else None,
                "Debt / Equity (%)": round(float(de), 1) if de is not None else None,
                "Rev Growth (%)": round(float(rev_growth) * 100, 1) if rev_growth is not None else None,
            })
        except Exception as exc:
            rows.append({"Ticker": sym, "Company": f"Error: {exc}", "Sector": "N/A"})
    return pd.DataFrame(rows)


if not tickers:
    st.warning("Enter at least one stock ticker in the sidebar.")
    st.stop()

raw_df = fetch_metrics(tickers)
st.dataframe(raw_df, use_container_width=True, hide_index=True)
filtered_df = raw_df.dropna(subset=["Price ($)", "Trailing EPS ($)", "Trailing P/E", "Debt / Equity (%)", "Rev Growth (%)"]).copy()
filtered_df = filtered_df[
    (filtered_df["Trailing P/E"] <= max_pe)
    & (filtered_df["Debt / Equity (%)"] <= max_de)
    & (filtered_df["Rev Growth (%)"] >= min_rev_growth)
]

scenarios = []
for _, row in filtered_df.iterrows():
    eps_0 = row["Trailing EPS ($)"]
    price_0 = row["Price ($)"]
    g = max(-0.10, min(row["Rev Growth (%)"] / 100.0, 0.25))

    if eps_0 > 0 and price_0 > 0:
        proj_eps_bear = eps_0 * ((1 + g * 0.6) ** growth_horizon_yrs)
        proj_eps_base = eps_0 * ((1 + g) ** growth_horizon_yrs)
        proj_eps_bull = eps_0 * ((1 + min(g * 1.25, 0.30)) ** growth_horizon_yrs)

        bear_val = proj_eps_bear * (base_pe * (1 - bear_discount / 100.0))
        base_val = proj_eps_base * base_pe
        bull_val = proj_eps_bull * (base_pe * (1 + bull_premium / 100.0))
        upside_base = ((base_val - price_0) / price_0) * 100
    else:
        bear_val = base_val = bull_val = upside_base = None

    scenarios.append({
        "Ticker": row["Ticker"],
        "Current ($)": price_0,
        f"Bear Target (${growth_horizon_yrs}Y)": round(bear_val, 2) if bear_val is not None else None,
        f"Base Target (${growth_horizon_yrs}Y)": round(base_val, 2) if base_val is not None else None,
        f"Bull Target (${growth_horizon_yrs}Y)": round(bull_val, 2) if bull_val is not None else None,
        "Base Upside (%)": round(upside_base, 1) if upside_base is not None else None,
    })

scenario_df = pd.DataFrame(scenarios)
tab1, tab2, tab3 = st.tabs(["Screened Universe", "Scenario Valuation Table", "Assumptions & Methodology Note"])

with tab1:
    st.subheader(f"Matching Companies ({len(filtered_df)} of {len(raw_df)})")
    st.dataframe(filtered_df, use_container_width=True, hide_index=True)

with tab2:
    st.subheader(f"{growth_horizon_yrs}-Year Bear / Base / Bull Price Scenarios")
    st.dataframe(scenario_df, use_container_width=True, hide_index=True)

with tab3:
    st.subheader("Why These Assumptions Make Sense — And Where They Break")
    st.markdown("""
    - **Why filter by P/E, Debt-to-Equity, and Revenue Growth together?** Looking at a low P/E alone can trap you in a shrinking business ("value trap"), while high growth paired with heavy leverage creates fragility when rates or demand shift.
    - **Why use a multi-year EPS-and-multiple scenario table instead of a single "intrinsic value" number?** Point estimates create false precision. Showing Bear, Base, and Bull cases highlights how sensitive implied value is to multiple compression or slower growth.
    - **Why cap projected growth in code?** Extrapolating high recent revenue growth straight-line over several years often overstates sustainable expansion.
    - **Key limitations to note:** `yfinance` pulls snapshot fundamentals that can lag filings or vary across sectors. Pair this screener with a company's 10-K, cash flow statement, and peer group.
    """)
Manage 8 of 8 companies")
