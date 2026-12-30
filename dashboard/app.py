"""Threadline markdown dashboard. Shows what the API returns; no calculations of its own.

Start the API first, then run from the project root:  streamlit run dashboard/app.py
"""
import os

import pandas as pd
import requests
import streamlit as st

API = os.environ.get("API_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="Threadline markdown recommender", page_icon=":material/sell:", layout="wide")


@st.cache_data(ttl=60, max_entries=200)
def get(path: str, **params):
    r = requests.get(API + path, params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def short(plan: str) -> str:
    return plan.split(":")[0]


st.title("Threadline markdown recommender")
st.caption("Simulated data. Compared with the current rule: 30% off in week 18, 50% off in week 23.")

try:
    groups = {g["product_group"]: g["elasticity"] for g in get("/groups")}
except requests.RequestException:
    st.error(f"The API is not reachable at {API}. Start it, then reload this page.", icon=":material/cloud_off:")
    st.stop()

with st.sidebar:
    group = st.selectbox("Product group", list(groups))
    stock_limit = st.slider("Extra leftover stock allowed (%)", 0, 120, 20, 5)
    recovery = st.slider("Value of an unsold item (% of its cost)", 0, 100, 100, 10)
    price = st.number_input("Regular price (₹)", min_value=1.0, value=1000.0, step=50.0)
    cost = st.number_input("Unit cost (₹)", min_value=1.0, value=450.0, step=50.0)

best = get("/recommend", group=group, max_extra_stock_pct=stock_limit, recovery_pct=recovery, regular_price=price)["recommended"]

st.subheader(f"Recommended plan: {short(best['plan'])}")
with st.container(horizontal=True):
    st.metric("Profit vs current rule", f"{best['profit_change_pct']:+.1f}%", border=True)
    st.metric("Units sold vs current rule", f"{best['units_change_pct']:+.1f}%", border=True)
    st.metric("Leftover stock vs current rule", f"{best['leftover_units_change_pct']:+.1f}%", border=True)
    st.metric("Price elasticity", f"{groups[group]:.2f}", border=True)

if best["schedule"]:
    st.table(pd.DataFrame([{"Weeks": f"{s['first_week']} to {s['last_week']}", "Discount": f"{s['discount']:.0%}",
                            "Price (₹)": f"{s['price']:,.0f}"} for s in best["schedule"]]).set_index("Weeks"))
else:
    st.write("No markdown: keep the regular price.")

st.subheader("Tested plans")
rows = get("/plans", group=group, recovery_pct=recovery)["plans"]
table = pd.DataFrame([{"Plan": short(p["plan"]), "Profit %": p["profit_change_pct"], "Units %": p["units_change_pct"],
                       "Leftover stock %": p["leftover_units_change_pct"],
                       "Within stock limit": p["worst_season_extra_stock_pct"] <= stock_limit} for p in rows])
top = pd.concat([table[table["Within stock limit"]].head(10), table[table["Plan"] == "current"]]).drop_duplicates("Plan")
st.caption(f"Chart: the 10 most profitable plans within the stock limit, and the current rule. Table: all {len(table)} plans.")
st.bar_chart(top, x="Plan", y=["Profit %", "Leftover stock %"], horizontal=True, stack=False, height=520,
             x_label="Plan", y_label="Change vs current rule (%)")
st.dataframe(table, hide_index=True)

st.subheader("What if I give a discount?")
discount = st.slider("Discount from regular price (%)", 0, 50, 10, 5)
w = get("/what-if/price", group=group, discount_pct=discount, regular_price=price, unit_cost=cost)
with st.container(horizontal=True):
    st.metric("New price", f"₹{w['price']:,.0f}", border=True)
    st.metric("Units sold", f"{w['units_change_pct']:+.1f}%", border=True)
    st.metric("Margin", "n/a" if w["margin_change_pct"] is None else f"{w['margin_change_pct']:+.1f}%", border=True)
st.caption(w["note"])

st.subheader("Ask a what-if question")
question = st.text_input("Question", placeholder="What if Topwear gets 30% off in week 20?", max_chars=300)
if len(question.strip()) >= 2:
    with st.container(border=True):
        st.text(get("/ask", q=question.strip())["answer"])
st.caption("Numbers come from the tested plans and price elasticities only. If an AI model is switched on, your question is sent to Groq to be read.")

with st.expander("Assumptions and limits"):
    st.markdown(
        "- Sales, prices, costs and stock are simulated, so this is not evidence about real customers.\n"
        "- Percentages cover weeks 16 to 26, averaged over the AW18 and SS19 back-tests.\n"
        f"- {len(table)} schedules were tested; the top ones are close, so small gaps between them mean little.\n"
        "- Plans are chosen near the stock limit and gain much less if the price effect is wrong.\n"
        "- Simulated leftover stock is too high; compare plans, not unit counts.\n"
        "- Customers waiting for sales or switching products are not modelled.")
