"""Nabd Ajman Streamlit app — Government portal + Investor portal (owner: Agent B).

Run:  streamlit run app/main.py        (mocks by default)
      RASED_USE_MOCKS=0 streamlit run app/main.py   (real engine, per-function mock fallback)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = Path(__file__).resolve().parent
for p in (str(ROOT), str(APP)):
    if p not in sys.path:
        sys.path.insert(0, p)


def _load_env():
    # .env.txt too: Windows Notepad often saves ".env" with a hidden .txt extension
    for env in (ROOT / ".env", ROOT / ".env.txt"):
        if not env.exists():
            continue
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()

import streamlit as st  # noqa: E402

st.set_page_config(page_title="Nabd Ajman | نبض عجمان", layout="wide", initial_sidebar_state="collapsed")

import backend as be  # noqa: E402
import ui  # noqa: E402
import views_gov  # noqa: E402
import views_inv  # noqa: E402
from i18n import count, tr  # noqa: E402
from labels import L  # noqa: E402

ui.inject_css()
be.ensure_data()  # first start on a fresh copy builds the data snapshot; no-op afterwards

# Government pages sit in 4 tabs; a tab with several pages shows a small switch at its top.
GOV_GROUPS = {"g_overview": ["overview", "alerts"], "g_outlook": ["outlook", "sectors", "drivers"],
              "g_actions": ["actions", "responses", "impact"], "g_data": ["export"]}
INV_PAGES = ["opportunities", "watchouts", "advisor"]

# --- state: language and portal are toggled by buttons in the top bar (no sidebar) ---
st.session_state.setdefault("lang", "EN")      # "EN" or "ع"
st.session_state.setdefault("portal", "gov")   # "gov" or "inv"


def _toggle_lang():
    st.session_state.lang = "ع" if st.session_state.lang == "EN" else "EN"


def _toggle_portal():
    st.session_state.portal = "inv" if st.session_state.portal == "gov" else "gov"


def _sign_out():
    st.session_state.gov_ok = False


lang = "ar" if st.session_state.lang == "ع" else "en"
portal = st.session_state.portal
t = L[lang]
if lang == "ar":  # right-to-left text in the main area; charts keep left-to-right axes
    st.markdown("<style>.block-container{direction:rtl;text-align:right}"
                ".block-container .js-plotly-plot,.block-container .stPlotlyChart{direction:ltr}"
                # each text block takes its direction from its own first letter, so English
                # sentences and numbers like +7.1% keep their punctuation in place inside RTL
                ".block-container p,.block-container li,.r-k-value,.r-k-delta,.r-k-note,.r-k-label,"
                ".r-alert-title,.r-alert-body,.r-meta,.page-q{unicode-bidi:plaintext}"
                ".r-fresh{unicode-bidi:plaintext}.r-ds-dot{margin-right:0;margin-left:8px}.r-portal{text-align:right}"
                ".r-tag{margin-left:0;margin-right:14px}.r-title .r-ar{margin-left:0;margin-right:8px}"
                # Streamlit sets text-align:left on markdown; 'start' follows each block's direction instead
                ".block-container [data-testid='stMarkdownContainer'],.block-container [data-testid='stMarkdownContainer'] *,"
                "[data-testid='stCaptionContainer']{text-align:start}"
                # figures have no letters to take a direction from, so they are set right-aligned explicitly
                ".block-container .r-k,.block-container .r-k *,.block-container [data-testid='stMetric'],"
                ".block-container [data-testid='stMetric'] *{text-align:right}"
                "</style>",
                unsafe_allow_html=True)

# --- top bar: title, then icon buttons on the right ---
signed_in = portal == "gov" and st.session_state.get("gov_ok")
topbar = st.container(key="topbar")  # keyed so the phone layout can keep its buttons on one row
cols = topbar.columns([8, 0.6, 0.6, 2, 0.6, 0.6] if signed_in else [8, 0.6, 0.6, 2], vertical_alignment="center")
with cols[0]:
    ui.header(t["gov"] if portal == "gov" else t["inv"], t["tagline"], rule=False)
cols[1].button("ع" if lang == "en" else "EN", key="lang_toggle", on_click=_toggle_lang,
               help="العربية" if lang == "en" else "English", width="stretch")
status_slot = cols[2].empty()  # data-status icon, filled once the sync state is known (after any Sync now)
other = "inv" if portal == "gov" else "gov"
cols[3].button(t[other], key="portal_toggle", on_click=_toggle_portal, width="stretch",
               icon=":material/storefront:" if other == "inv" else ":material/account_balance:",
               help=tr(f"Switch to the {t[other]}", f"الانتقال إلى {t[other]}"))
if signed_in:
    # icon-only buttons; their names show on hover
    if cols[4].button(":material/sync:", key="sync_btn", help=t["sync_now"], width="stretch"):
        res = be.run_sync(force=True)
        st.session_state.last_sync = res
        n_ch, n_new = len(res.get("changed", [])), res.get("new_alerts", 0)
        st.toast(tr(f"{n_ch} dataset(s) changed · {n_new} new alert(s)", f"تغيّرت {count(n_ch, 'مجموعة بيانات', 'مجموعات بيانات')} · {count(n_new, "إنذار جديد", "إنذارات جديدة", "إنذاراً جديداً", "إنذاران جديدان")}"))
    cols[5].button(":material/logout:", key="signout_btn", help=t["logout"], width="stretch", on_click=_sign_out)

# data status lives behind a small icon instead of two lines under the title
update = None
if signed_in:
    changes = be.get_changes()
    if changes:
        last = changes[0]
        n_al = last.get("new_alerts", 0)
        if lang == "ar":
            update = (f"آخر تحديث {ui.ago(last['time'])}: أضافت {ui._NICE_AR.get(last['dataset'], last['dataset'])} "
                      f"{count(last['rows_added'], 'صف', 'صفوف', 'صفاً')}" + (f"، و{count(n_al, "إنذار جديد", "إنذارات جديدة", "إنذاراً جديداً", "إنذاران جديدان")}" if n_al else ""))
        else:
            update = (f"Updated {ui.ago(last['time'])}: {ui._NICE.get(last['dataset'], last['dataset'])} "
                      f"added {last['rows_added']:,} rows"
                      + (f", {n_al} new alert{'s' if n_al != 1 else ''}" if n_al else ""))
official = None if be.use_mocks() else be.official_check()  # live check against the official portal, cached 6 h
with status_slot.container():
    with st.popover(":material/database:", help=tr("Data status", "حالة البيانات"), use_container_width=True):
        ui.data_status(be.sync_status(), update, official)
ui.rule()
ui.freshness_line(official, be.get_catalog())

# --- government login -------------------------------------------------------------
if portal == "gov" and not st.session_state.get("gov_ok"):
    st.markdown("### " + t["login_title"])
    pw_required = os.environ.get("GOV_PASSWORD")
    c1, _ = st.columns([1, 2])
    with c1:
        if pw_required:
            pw = st.text_input(t["password"], type="password")
            if st.button(t["login"], type="primary"):
                if pw == pw_required:
                    st.session_state.gov_ok = True
                    st.rerun()
                else:
                    st.error(t["wrong_pw"])
        else:
            st.caption(t["demo_login"])
            if st.button(t["login"], type="primary"):
                st.session_state.gov_ok = True
                st.rerun()
    st.stop()

groups = GOV_GROUPS if portal == "gov" else {p: [p] for p in INV_PAGES}

# Pages as tabs across the top. Each page is a fragment: moving a slider or picking a filter reruns only
# that page, not every tab. Engine reads are cached in backend.
views = views_gov if portal == "gov" else views_inv


@st.fragment
def _page(group: str):
    subs = groups[group]
    page = subs[0]
    if len(subs) > 1:
        page = st.segmented_control(t["p_" + group], subs, format_func=lambda p: t["p_" + p], default=subs[0],
                                    key=f"sub_{group}", label_visibility="collapsed") or subs[0]
    views.render(page, lang)


for tab, group in zip(st.tabs([t["p_" + k] for k in groups]), groups):
    with tab:
        _page(group)

st.caption(tr("Licence data is a signal, not GDP or FDI.",  # footer
              "بيانات الرخص مؤشر، وليست الناتج المحلي ولا الاستثمار الأجنبي المباشر."))
