import streamlit as st

import admin_page
import ccf_page
import clerk_page
import final_page
from auth import login_box, require_login
from db import init_db
from ui_utils import apply_app_chrome, theme_toggle_label


THEME_OPTIONS = {"light", "dark"}



def _load_theme_mode() -> str:
    theme_from_query = st.query_params.get("theme")
    if isinstance(theme_from_query, list):
        theme_from_query = theme_from_query[0] if theme_from_query else None

    if theme_from_query in THEME_OPTIONS:
        st.session_state["theme_mode"] = theme_from_query
    elif st.session_state.get("theme_mode") in THEME_OPTIONS:
        st.query_params["theme"] = st.session_state["theme_mode"]
    else:
        st.session_state["theme_mode"] = "light"
        st.query_params["theme"] = "light"

    return st.session_state["theme_mode"]



def _set_theme_mode(mode: str):
    st.session_state["theme_mode"] = mode
    st.query_params["theme"] = mode



def _reset_role_views():
    for key in list(st.session_state.keys()):
        if key.startswith(("ccf_", "clerk_", "admin_", "final_")):
            del st.session_state[key]


st.set_page_config(page_title="University RLE/RPV", layout="wide", initial_sidebar_state="expanded")
apply_app_chrome(_load_theme_mode())
init_db()

user = require_login()

with st.sidebar:
    st.subheader("Appearance")
    st.caption(f"Current theme: {st.session_state['theme_mode'].title()}")
    if st.button(theme_toggle_label(st.session_state["theme_mode"]), use_container_width=True):
        _set_theme_mode("dark" if st.session_state["theme_mode"] == "light" else "light")
        st.rerun()

    if user:
        st.divider()
        st.subheader("Control Panel")
        st.write(f"User: {user['username']}")
        st.write(f"Role: {user['role']}")
        st.write(f"Faculty: {user.get('faculty') or 'All faculties'}")
        if st.button("Home", use_container_width=True):
            _reset_role_views()
            st.rerun()
        if st.button("Logout", use_container_width=True):
            st.session_state.clear()
            st.rerun()

if not user:
    st.title("University RLE / RPV System")
    st.caption("Secure role-based workflow for CCF, clerk, admin, and final generator teams.")
    login_box()
    st.stop()

if user["role"] == "CCF":
    ccf_page.render(user)
elif user["role"] == "CLERK":
    clerk_page.render(user)
elif user["role"] == "ADMIN":
    admin_page.render(user)
elif user["role"] == "FINAL":
    final_page.render(user)
else:
    st.error("Unknown role")
