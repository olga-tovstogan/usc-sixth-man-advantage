"""Hosted dashboard entry point (Streamlit Community Cloud main file: app.py, branch olga-dashboard).

Opens the Bench trust page, with the Game replay tab first. Same page as streamlit_app.py.
The older detailed coach tool still runs locally with `streamlit run coach_tool.py`.
"""

import streamlit as st

st.navigation([st.Page("pages/1_Bench_trust.py", title="Bench trust", icon=":material/sports_basketball:", default=True)],
              position="hidden").run()
