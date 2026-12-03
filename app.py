"""Dashboard entry point: opens the Bench trust page (pages/1_Bench_trust.py).

Same page as streamlit_app.py, which is the main file on Streamlit Community Cloud.
The older detailed coach tool still runs locally with `streamlit run coach_tool.py`.
"""

import streamlit as st

st.navigation([st.Page("pages/1_Bench_trust.py", title="Bench trust", icon=":material/sports_basketball:", default=True)],
              position="hidden").run()
