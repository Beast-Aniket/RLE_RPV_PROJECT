from html import escape

import pandas as pd
import streamlit as st


LIGHT_THEME = {
    "brand": "#12395b",
    "brand_strong": "#07233d",
    "accent": "#c88e28",
    "ink": "#101d2b",
    "muted": "#42576b",
    "bg": "radial-gradient(circle at top right, #d8e5f2 0%, #eef4fb 32%, #fbfdff 62%, #eef3f8 100%)",
    "panel": "rgba(255, 255, 255, 0.94)",
    "panel_strong": "#ffffff",
    "panel_soft": "rgba(245, 249, 253, 0.92)",
    "border": "#cfdae6",
    "surface": "#eef4fa",
    "sidebar_bg": "linear-gradient(180deg, #eef4fb 0%, #dde9f6 100%)",
    "sidebar_text": "#10233a",
    "sidebar_button_bg": "linear-gradient(180deg, #ffffff, #f3f7fc)",
    "sidebar_button_text": "#10233a",
    "input_bg": "#ffffff",
    "tab_bg": "rgba(255, 255, 255, 0.82)",
    "tab_active_bg": "#ffffff",
    "data_bg": "rgba(255, 255, 255, 0.96)",
    "shadow": "0 20px 45px rgba(20, 47, 77, 0.08)",
    "hero_bg": "linear-gradient(135deg, rgba(255, 255, 255, 0.98), rgba(241, 247, 253, 0.96))",
    "button_bg": "linear-gradient(180deg, #ffffff, #f4f8fc)",
    "button_text": "#07233d",
    "primary_bg": "linear-gradient(135deg, #12395b, #1d5a8f)",
    "link": "#0d518c",
    "color_scheme": "light",
}

DARK_THEME = {
    "brand": "#79aad5",
    "brand_strong": "#f4f8fd",
    "accent": "#e4b85c",
    "ink": "#eef4fb",
    "muted": "#b4c4d6",
    "bg": "radial-gradient(circle at top right, #18314d 0%, #0d1d2f 38%, #08131f 100%)",
    "panel": "rgba(15, 30, 48, 0.82)",
    "panel_strong": "rgba(12, 27, 43, 0.95)",
    "panel_soft": "rgba(19, 37, 58, 0.90)",
    "border": "rgba(136, 172, 208, 0.24)",
    "surface": "#0d1b2b",
    "sidebar_bg": "linear-gradient(180deg, #06101b 0%, #10263d 100%)",
    "sidebar_text": "#f7fbff",
    "sidebar_button_bg": "rgba(255, 255, 255, 0.08)",
    "sidebar_button_text": "#f7fbff",
    "input_bg": "rgba(12, 27, 43, 0.95)",
    "tab_bg": "rgba(255, 255, 255, 0.06)",
    "tab_active_bg": "rgba(121, 170, 213, 0.18)",
    "data_bg": "rgba(12, 27, 43, 0.92)",
    "shadow": "0 24px 55px rgba(0, 0, 0, 0.30)",
    "hero_bg": "linear-gradient(135deg, rgba(15, 30, 48, 0.96), rgba(20, 43, 69, 0.94))",
    "button_bg": "linear-gradient(180deg, rgba(255, 255, 255, 0.04), rgba(255, 255, 255, 0.01))",
    "button_text": "#eef4fb",
    "primary_bg": "linear-gradient(135deg, #2a6ea9, #17466e)",
    "link": "#8ec5ff",
    "color_scheme": "dark",
}


def theme_toggle_label(mode: str) -> str:
    return "Switch to Dark Mode" if mode == "light" else "Switch to Light Mode"


def apply_app_chrome(mode: str = "light"):
    palette = DARK_THEME if mode == "dark" else LIGHT_THEME
    css = """
        <style>
            :root {{
                --brand: {brand};
                --brand-strong: {brand_strong};
                --accent: {accent};
                --ink: {ink};
                --muted: {muted};
                --bg: {bg};
                --panel: {panel};
                --panel-strong: {panel_strong};
                --panel-soft: {panel_soft};
                --border: {border};
                --surface: {surface};
                --sidebar-bg: {sidebar_bg};
                --sidebar-text: {sidebar_text};
                --sidebar-button-bg: {sidebar_button_bg};
                --sidebar-button-text: {sidebar_button_text};
                --input-bg: {input_bg};
                --tab-bg: {tab_bg};
                --tab-active-bg: {tab_active_bg};
                --data-bg: {data_bg};
                --shadow: {shadow};
                --hero-bg: {hero_bg};
                --button-bg: {button_bg};
                --button-text: {button_text};
                --primary-bg: {primary_bg};
                --link: {link};
                --color-scheme: {color_scheme};
            }}

            html,
            body,
            [data-testid="stAppViewContainer"],
            [data-testid="stAppViewBlockContainer"],
            .stApp {{
                color-scheme: var(--color-scheme);
            }}

            .stApp {{
                background: var(--bg);
            }}

            .block-container {{
                padding-top: 1.25rem;
                padding-right: 1.05rem;
                padding-bottom: 2rem;
                padding-left: 1.05rem;
            }}

            .stApp,
            .stApp p,
            .stApp span,
            .stApp label,
            .stApp small,
            .stApp strong,
            .stApp h1,
            .stApp h2,
            .stApp h3,
            .stApp h4,
            .stApp h5,
            .stApp h6,
            .stApp div[data-testid="stMarkdownContainer"],
            .stApp div[data-testid="stCaptionContainer"],
            .stApp div[data-testid="stNotificationContent"],
            .stApp div[data-testid="stMetricLabel"],
            .stApp div[data-testid="stMetricValue"] {{
                color: var(--ink) !important;
            }}

            .stApp a {{
                color: var(--link) !important;
            }}

            [data-testid="stSidebar"] {{
                background: var(--sidebar-bg);
                border-right: 1px solid var(--border);
            }}

            [data-testid="stSidebar"] * {{
                color: var(--sidebar-text) !important;
            }}

            [data-testid="stSidebar"] hr {{
                border-color: var(--border) !important;
            }}

            [data-testid="stSidebar"] .stButton button,
            [data-testid="stSidebar"] .stDownloadButton button {{
                background: var(--sidebar-button-bg) !important;
                color: var(--sidebar-button-text) !important;
                border-color: var(--border) !important;
            }}

            .page-hero {{
                display: flex;
                justify-content: space-between;
                gap: 1rem;
                align-items: center;
                padding: 1.35rem 1.5rem;
                margin-bottom: 1rem;
                border: 1px solid var(--border);
                border-radius: 24px;
                background: var(--hero-bg);
                box-shadow: var(--shadow);
                animation: fadeSlide 0.35s ease-out both;
            }}

            .page-eyebrow {{
                text-transform: uppercase;
                letter-spacing: 0.12em;
                font-size: 0.72rem;
                font-weight: 700;
                color: var(--accent) !important;
                margin-bottom: 0.35rem;
            }}

            .page-title {{
                margin: 0;
                font-size: 2rem;
                line-height: 1.1;
                color: var(--brand-strong) !important;
            }}

            .page-subtitle {{
                margin: 0.45rem 0 0;
                color: var(--muted) !important;
                font-size: 0.98rem;
                max-width: 52rem;
            }}

            .page-badge {{
                padding: 0.75rem 1rem;
                border-radius: 999px;
                background: var(--panel-soft);
                border: 1px solid var(--border);
                color: var(--brand-strong) !important;
                font-weight: 700;
                white-space: nowrap;
            }}

            .metric-card {{
                border: 1px solid var(--border);
                border-radius: 18px;
                padding: 1rem 1.05rem;
                background: var(--panel-strong);
                box-shadow: var(--shadow);
                min-height: 120px;
                animation: fadeSlide 0.35s ease-out both;
            }}

            .metric-label {{
                color: var(--muted) !important;
                font-size: 0.84rem;
                margin-bottom: 0.4rem;
            }}

            .metric-value {{
                font-size: 1.82rem;
                font-weight: 700;
                color: var(--brand-strong) !important;
                line-height: 1.1;
            }}

            .metric-note {{
                color: var(--muted) !important;
                font-size: 0.82rem;
                margin-top: 0.48rem;
            }}

            .panel-note {{
                padding: 0.95rem 1rem;
                border-radius: 16px;
                border: 1px solid var(--border);
                background: var(--panel);
                color: var(--ink) !important;
                margin-bottom: 1rem;
            }}

            div[data-baseweb="input"] > div,
            div[data-baseweb="select"] > div,
            div[data-baseweb="popover"],
            div[data-baseweb="menu"],
            div[role="listbox"],
            .stDateInput > div > div,
            .stTextArea textarea,
            .stTextInput input,
            .stNumberInput input {{
                border-radius: 14px !important;
                border-color: var(--border) !important;
                background: var(--input-bg) !important;
                color: var(--ink) !important;
                caret-color: var(--ink) !important;
            }}

            div[data-baseweb="select"] *,
            div[data-baseweb="popover"] *,
            div[data-baseweb="menu"] *,
            div[role="listbox"] *,
            .stTextInput input,
            .stNumberInput input,
            .stTextArea textarea,
            .stTextInput input::placeholder,
            .stNumberInput input::placeholder,
            .stTextArea textarea::placeholder,
            [data-testid="stRadio"] *,
            [data-testid="stCheckbox"] *,
            [data-testid="stExpander"] * {{
                color: var(--ink) !important;
            }}

            .stButton button,
            .stDownloadButton button {{
                border-radius: 14px;
                border: 1px solid var(--border);
                background: var(--button-bg);
                color: var(--button-text) !important;
                font-weight: 600;
                min-height: 2.75rem;
            }}

            .stButton button p,
            .stButton button span,
            .stDownloadButton button p,
            .stDownloadButton button span {{
                color: inherit !important;
            }}

            .stButton button[kind="primary"],
            .stFormSubmitButton button[kind="primary"] {{
                background: var(--primary-bg) !important;
                color: #ffffff !important;
                border-color: transparent !important;
            }}

            .stTabs [data-baseweb="tab-list"] {{
                gap: 0.4rem;
                flex-wrap: wrap;
            }}

            .stTabs [data-baseweb="tab"] {{
                border-radius: 999px;
                padding-left: 1rem;
                padding-right: 1rem;
                background: var(--tab-bg);
                color: var(--muted) !important;
                border: 1px solid transparent;
            }}

            .stTabs [aria-selected="true"] {{
                background: var(--tab-active-bg) !important;
                color: var(--ink) !important;
                border-color: var(--border) !important;
            }}

            [data-testid="stDataFrame"],
            [data-testid="stDataEditor"],
            [data-testid="stTable"] {{
                background: var(--data-bg);
                border-radius: 18px;
                border: 1px solid var(--border);
                overflow: hidden;
            }}

            [data-testid="stDataFrame"] *,
            [data-testid="stDataEditor"] *,
            [data-testid="stTable"] *,
            [data-testid="stDataFrame"] thead tr th,
            [data-testid="stDataEditor"] thead tr th {{
                color: var(--ink) !important;
            }}

            [data-testid="stMetric"] {{
                background: var(--panel-strong);
                border: 1px solid var(--border);
                border-radius: 18px;
                padding: 0.85rem 1rem;
            }}

            [data-testid="stAlert"] {{
                border-radius: 16px;
                border: 1px solid var(--border);
            }}

            @keyframes fadeSlide {{
                from {{
                    opacity: 0;
                    transform: translateY(8px);
                }}
                to {{
                    opacity: 1;
                    transform: translateY(0);
                }}
            }}

            @media (max-width: 1024px) {{
                .page-hero {{
                    padding: 1.15rem 1.2rem;
                }}

                .metric-card {{
                    min-height: auto;
                }}
            }}

            @media (max-width: 820px) {{
                .block-container {{
                    padding-right: 0.85rem;
                    padding-left: 0.85rem;
                }}

                .page-hero {{
                    flex-direction: column;
                    align-items: flex-start;
                }}

                .page-badge {{
                    width: 100%;
                    text-align: center;
                }}

                .page-title {{
                    font-size: 1.7rem;
                }}
            }}

            @media (max-width: 540px) {{
                .block-container {{
                    padding-right: 0.7rem;
                    padding-left: 0.7rem;
                }}

                .page-title {{
                    font-size: 1.45rem;
                }}

                .page-subtitle {{
                    font-size: 0.92rem;
                }}

                .metric-card {{
                    padding: 0.9rem;
                    border-radius: 16px;
                }}

                .stTabs [data-baseweb="tab"] {{
                    padding-left: 0.8rem;
                    padding-right: 0.8rem;
                    font-size: 0.92rem;
                }}
            }}
        </style>
        """.format(**palette)
    st.markdown(css, unsafe_allow_html=True)


def page_header(title: str, subtitle: str, badge: str = ""):
    badge_html = f'<div class="page-badge">{escape(badge)}</div>' if badge else ""
    st.markdown(
        f"""
        <div class="page-hero">
            <div>
                <div class="page-eyebrow">University RLE / RPV</div>
                <h1 class="page-title">{escape(title)}</h1>
                <p class="page-subtitle">{escape(subtitle)}</p>
            </div>
            {badge_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def metric_cards(items):
    if not items:
        return
    cols = st.columns(len(items))
    for col, item in zip(cols, items):
        label = item.get("label", "")
        value = item.get("value", "")
        note = item.get("note", "")
        col.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">{escape(str(label))}</div>
                <div class="metric-value">{escape(str(value))}</div>
                <div class="metric-note">{escape(str(note))}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def clean_text(value) -> str:
    text = "" if value is None else str(value)
    return " ".join(text.strip().split())


def require_faculty(user):
    faculty = clean_text(user.get("faculty"))
    if user.get("role") != "CCF" and not faculty:
        st.error("This account is not linked to any faculty yet. Ask the CCF user to assign a faculty first.")
        return None
    return faculty


def faculty_match(column: str) -> str:
    return f"LOWER(TRIM(COALESCE({column}, ''))) = LOWER(TRIM(?))"


def selectable_editor(df: pd.DataFrame, key: str, label: str = "Select") -> pd.DataFrame:
    if df.empty:
        st.dataframe(df, use_container_width=True, hide_index=True)
        return df

    editor_df = df.copy()
    editor_df.insert(0, label, False)
    edited = st.data_editor(
        editor_df,
        key=key,
        hide_index=True,
        use_container_width=True,
        disabled=[column for column in editor_df.columns if column != label],
        column_config={
            label: st.column_config.CheckboxColumn(
                label,
                help="Click to select rows for review or actions.",
            )
        },
    )
    return edited[edited[label]].drop(columns=[label]).reset_index(drop=True)
