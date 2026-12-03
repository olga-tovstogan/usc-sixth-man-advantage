"""Dashboard entry point: the Bench trust page, the one judges and coaches see.

Main file on Streamlit Community Cloud (branch work-combined, Python 3.12+).
app.py opens the same page.
"""

import streamlit as st

st.navigation([st.Page("pages/1_Bench_trust.py", title="Bench trust", icon=":material/sports_basketball:", default=True)],
              position="hidden").run()
