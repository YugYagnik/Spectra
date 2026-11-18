"""
Spectra — Explore planetary worlds through images and spectra.
Entry point: page configuration, navigation, shared footer. No business logic.
"""

from src.ui.layout import configure_page, render_brand, render_footer
from src.ui.navigation import run_navigation

# Must be the first Streamlit call in the script.
configure_page()

render_brand()      # sidebar brand; clicking it returns to Home
run_navigation()
render_footer()
