"""Dashboard entry point: the Bench trust page, the one judges and coaches see.

Deploy this file (Streamlit Community Cloud "Main file path": streamlit_app.py, Python 3.12+).
app.py still runs the older coach's detailed tool locally, from data/processed.
"""

import streamlit as st

st.navigation([st.Page("pages/1_Bench_trust.py", title="Bench trust", icon=":material/sports_basketball:", default=True)],
              position="hidden").run()
