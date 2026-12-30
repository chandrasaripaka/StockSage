"""Moving between screens and picking a symbol from any table."""
import streamlit as st

from . import theme

SCREENS = ["Markets", "Trade", "Copy trading", "Portfolio", "Day trading", "Strategies", "Community", "Settings"]


def go(screen, symbol=None):
    """Button callback: switch screen, optionally with a symbol loaded."""
    if symbol:
        st.session_state.symbol = symbol
    st.session_state.nav = screen


def tabs(label, options, key):
    """A one-of-many switch that always keeps a selection."""
    last = f"{key}_last"
    st.session_state.setdefault(last, options[0])
    if st.session_state.get(key) is None:
        st.session_state[key] = st.session_state[last]
    choice = st.segmented_control(label, options, key=key, label_visibility="collapsed")
    st.session_state[last] = choice or st.session_state[last]
    return st.session_state[last]


def symbol_table(frame, key, config=None, height=None, columns=None, colour=("Change %",), screen="Trade"):
    """A sortable table; selecting a row opens that symbol on the Trade screen."""
    version = st.session_state.setdefault("table_version", 0)
    widget = f"{key}_{version}"
    symbols = frame["Symbol"].tolist()

    def picked():
        chosen = st.session_state[widget].selection.rows
        if chosen:
            st.session_state.table_version += 1  # a fresh table next time, with nothing selected
            go(screen, symbols[chosen[0]])

    styled = frame.style.map(
        lambda v: f"color: {theme.UP if v > 0 else theme.DOWN if v < 0 else theme.MUTED}",
        subset=[c for c in colour if c in frame])
    st.dataframe(styled, key=widget, on_select=picked, selection_mode="single-row", hide_index=True,
                 use_container_width=True, column_config=config, column_order=columns,
                 **({"height": height} if height else {}))
