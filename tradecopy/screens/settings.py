import streamlit as st

from .. import account
from ..theme import money, panel


@st.dialog("Reset the paper account?")
def confirm_reset():
    st.write("This clears your positions, orders and copied portfolios, and returns cash to "
             + money(account.START_CASH).replace("$", "\\$") + ". It cannot be undone.")
    if st.button("Reset account", type="primary", use_container_width=True):
        account.reset()
        st.rerun()


def render():
    prefs = st.session_state.prefs
    left, right = st.columns(2)
    with left, panel("prefs"), st.form("prefs_form", border=False):
        st.markdown("### Risk limits and profile")
        name = st.text_input("Display name", prefs["name"])
        risk = st.slider("Risk per trade (% of account)", 0.25, 5.0, prefs["risk_per_trade"], 0.25, format="%.2f%%")
        size = st.slider("Largest position (% of account)", 1.0, 50.0, prefs["max_position"], 1.0, format="%.1f%%")
        loss = st.slider("Daily loss limit (% of account)", 0.5, 10.0, prefs["loss_limit"], 0.5, format="%.1f%%")
        if st.form_submit_button("Save", type="primary"):
            prefs.update(name=name.strip(), risk_per_trade=risk, max_position=size, loss_limit=loss)
            st.toast("Settings saved")
    with right:
        with panel("reset"):
            st.markdown("### Paper account")
            st.caption("Everything here is virtual. Your account lasts until you close or reload the page.")
            if st.button("Reset paper account"):
                confirm_reset()
        with panel("about"):
            st.markdown("### About the data")
            st.caption("Prices come from Yahoo Finance, are refreshed at most once a minute, and may be delayed by "
                       "15 minutes or more. Sample portfolios are illustrative. Nothing here is investment advice.")
