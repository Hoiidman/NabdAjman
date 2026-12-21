"""Government portal pages (owner: Agent B).

Text is bilingual through i18n.tr(en, ar); data names (areas, activities, licence types) keep their English values
for lookups and are translated only for display, through i18n.name().
"""
from __future__ import annotations

import os

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import backend as be
import charts as ch
import ui
from core import ai
from core.responses import ACTIONS, GROUP_TYPES, MIN_POST, VERDICTS
from core.settings import DataUnavailable
from i18n import count, is_ar, sig, lang as cur_lang, month, name, name_ar, tr
from labels import TITLES, TITLES_AR

PC = ch.CHART_CONFIG
SEV_AR = {"All": "الكل", "high": "مرتفع", "medium": "متوسط", "low": "منخفض"}


def _title(page):
    t, q = (TITLES_AR if is_ar() else TITLES)[page]
    ui.page_title(t, q)


def _plot(fig, key=None):
    st.plotly_chart(fig, width="stretch", config=ch.chart_config(), key=key)


# ------------------------------------------------------------------ Overview
def _start_here():
    """A short guide for first-time visitors, closed with one click and not shown again this session."""
    if st.session_state.get("hide_start"):
        return
    with st.container(border=True, key="start_here"):
        c1, c2 = st.columns([12, 1], vertical_alignment="top")
        c1.markdown(tr(
            "**Start here.** Nabd Ajman reads DED's licence data every month and flags what looks unusual.  \n"
            "1. **Overview**: what changed, and the early warnings with what DED could do.  \n"
            "2. **Outlook**: what may happen next, which sectors and areas differ, and possible causes.  \n"
            "3. **Actions**: options for DED, whether past responses worked, and how the benefit is measured.  \n"
            "4. **Data**: download the figures or connect them to DED systems.",
            "**ابدأ من هنا.** يقرأ نبض عجمان بيانات رخص الدائرة كل شهر وينبّه إلى ما يبدو غير معتاد.  \n"
            "1. **نظرة عامة**: ما الذي تغيّر، والإنذارات المبكرة مع ما يمكن للدائرة فعله.  \n"
            "2. **التوقعات**: ما قد يحدث لاحقاً، وأي القطاعات والمناطق تختلف، والأسباب المحتملة.  \n"
            "3. **الإجراءات**: خيارات الدائرة، وهل نجحت الاستجابات السابقة، وكيف تُقاس الفائدة.  \n"
            "4. **البيانات**: تنزيل الأرقام أو ربطها بأنظمة الدائرة."))
        if c2.button(":material/close:", key="close_start", help=tr("Hide this guide", "إخفاء هذا الدليل")):
            st.session_state.hide_start = True
            st.rerun()


def overview(lang):
    _start_here()
    _title("overview")
    k = be.get_kpis()
    cols = st.columns(5)
    with cols[0]:
        ui.kpi(tr("Active licences", "الرخص السارية"), f"{k['active_licences']['value']:,}",
               k["active_licences"].get("change_pct"),
               f"{k['active_licences']['period']} · " + tr("DED", "دائرة التنمية الاقتصادية"))
    with cols[1]:
        ui.kpi(tr("Renewal rate", "معدل التجديد"), f"{k['renewal_rate']['value']}%", k["renewal_rate"].get("change_pct"),
               tr("2025 · +1 pt ≈ +370 businesses", "2025 · كل نقطة إضافية ≈ 370 منشأة"),
               delta_suffix=tr(" pts", " نقطة"))
    with cols[2]:
        nb = k["new_businesses"]
        ui.kpi(tr(f"New businesses {nb['period']}", f"المنشآت الجديدة {nb['period']}"), f"{int(nb['value']):,}",
               nb.get("change_pct"), tr("DED licences, outside free zones", "رخص الدائرة، خارج المناطق الحرة"))
    with cols[3]:
        ui.kpi(tr("Activity signal", "مؤشر النشاط"), f"+{k['activity_signal']['value']}%", None,
               tr("Licence-implied · a signal, not GDP", "مستمد من الرخص · مؤشر وليس الناتج المحلي"))
    with cols[4]:
        oa = k["open_alerts"]
        sev = oa.get("by_severity", {})
        h, m, lo = sev.get("high", 0), sev.get("medium", 0), sev.get("low", 0)
        ui.kpi(tr("Open early warnings", "الإنذارات المفتوحة"), f"{oa['value']}", None,
               tr(f"{h} high · {m} medium · {lo} low", f"مرتفع: {h} · متوسط: {m} · منخفض: {lo}"))
    st.write("")
    left, right = st.columns([2, 1], gap="large")
    with left:
        df = be.get_series(["new_reg_total"], group_type="licence_type", start="2024-01")
        df = df[df["group"] != "Other"]  # a handful a month: too small to read as a line
        chg, last = _h1_change()
        if chg is None:
            title = tr("New registrations by licence type", "التسجيلات الجديدة حسب نوع الرخصة")
        elif chg < 0:
            title = tr(f"New registrations fell {abs(chg):.0f}% in the first half of 2026",
                       f"تراجعت التسجيلات الجديدة {abs(chg):.0f}% في النصف الأول من 2026")
        else:
            title = tr(f"New registrations rose {chg:.0f}% in the first half of 2026",
                       f"ارتفعت التسجيلات الجديدة {chg:.0f}% في النصف الأول من 2026")
        _plot(ch.registrations_chart(
            df, title, tr(f"New registrations per month by licence type, DED licences to {month(last)}",
                          f"التسجيلات الجديدة شهرياً حسب نوع الرخصة، رخص الدائرة حتى {month(last)}"), height=430))
        _episode_card()
    with right:
        ui.section(tr("Early warnings", "الإنذارات المبكرة"))
        for a in sorted(be.get_alerts(), key=lambda a: not a.get("new", False))[:5]:
            ui.alert_card(a)
        st.caption(tr("Factors and suggested actions: Overview, then Early warnings.",
                      "العوامل والإجراءات المقترحة: نظرة عامة، ثم الإنذارات المبكرة."))


def _h1_change():
    """All new registrations, H1 2026 vs H1 2025 (%), and the last complete month."""
    tot = be.get_series(["new_reg_total"], start="2025-01")
    tot = tot[~tot["is_partial"]]
    h25 = tot[tot["period"].between("2025-01", "2025-06")]["value"].sum()
    h26 = tot[tot["period"].between("2026-01", "2026-06")]["value"].sum()
    return ((h26 / h25 - 1) * 100 if h25 else None), tot["period"].max()


def _episode_label(m: dict) -> str:
    ev = m.get("event_ar") if is_ar() else m.get("event")
    span = f"{month(m['start'])} – {month(m['end'])}"
    return f"{ev} ({span})" if ev else span


def _episode_card():
    """Overview summary of the closest past stretch (feature: past-episode matching)."""
    ep = be.get_episodes()
    if not ep:
        return
    m = ep["matches"][0]
    nxt = m["next12_change_pct"]
    ui.section(tr("Has Ajman seen this before?", "هل مرّت عجمان بمثل هذا من قبل؟"))
    st.markdown(tr(
        f"The last six months look most like **{_episode_label(m)}**, closer than {m['closer_than_pct']:.0f}% of the "
        f"{ep['compared']} past stretches compared. In the 12 months after it, registrations changed **{nxt:+.0f}%**. "
        "The other close matches and what they imply are on the Outlook tab.",
        f"تشبه الأشهر الستة الأخيرة أكثر ما تشبه **{_episode_label(m)}**، فهي أقرب من {m['closer_than_pct']:.0f}% من "
        f"{count(ep['compared'], 'فترة سابقة', 'فترات سابقة')} جرت مقارنتها. وفي الأشهر الاثني عشر التالية لها تغيرت "
        f"التسجيلات بنسبة **{sig(f'{nxt:+.0f}%')}**. المطابقات القريبة الأخرى وما تعنيه في تبويب التوقعات."))


# ------------------------------------------------------------------ Alerts
def _alert_fig(a):
    """Best-effort mini chart for an alert; None if the series isn't available. Cached per data version,
    device and language, so the 25 alert charts are built once, not on every click on the page."""
    return _alert_fig_cached(be.data_version(), a["indicator"], a["group"], a.get("group_type"), a["period"],
                             a["severity"], ch.is_mobile(), cur_lang())


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def _alert_fig_cached(v, indicator, group, group_type, period, severity, mobile=False, lang="en"):
    a = {"indicator": indicator, "group": group, "group_type": group_type, "period": period, "severity": severity}
    try:
        ind, grp = a["indicator"], a["group"]
        start = None if ind == "renewal_rate" else "2025-01"
        s = None
        # find the alert's own group in whichever breakdown holds it (activity, area, licence type, ...)
        for gt in ([a["group_type"]] if a.get("group_type") else []) + [
                "activity", "area", "licence_type"]:
            cand = be.get_series([ind], group_type=gt, start=start)
            cand = cand[cand["group"] == grp]
            if not cand.empty:
                s = cand
                break
        if s is None:  # totals only when the alert really is about the total
            tot = be.get_series([ind], start=start)
            if not tot.empty and grp in set(tot["group"]) | {"Ajman", "Total"}:
                s = tot
        if s is None or s.empty:
            return None
        col = ui.SEV.get(a["severity"], (ch.MUTED, ""))[0]
        return ch.alert_chart(s, a["period"], col, "%" if ind == "renewal_rate" else "")
    except Exception:  # noqa: BLE001 - a missing chart must never break the alert list
        return None


def _updates_feed():
    """What changed in recent data syncs, and which alerts each sync raised."""
    changes = be.get_changes()[:4]
    if not changes:
        return
    ui.section(tr("Latest data updates", "آخر تحديثات البيانات"))
    rows = []
    for c in changes:
        n = c.get("new_alerts", 0)
        inds = ", ".join(c.get("indicators", []))
        ds = ui._NICE_AR.get(c["dataset"], c["dataset"]) if is_ar() else c["dataset"]
        if is_ar():
            row = (f"<b>{ui.ago(c['time'])}</b>: أضافت {ds} {count(c['rows_added'], 'صف', 'صفوف', 'صفاً')} "
                   f"({count(len(c.get('indicators', [])), 'مؤشر', 'مؤشرات', 'مؤشراً')})"
                   + (f". <b style='color:{ch.RED_TXT}'>{count(n, "إنذار جديد", "إنذارات جديدة", "إنذاراً جديداً", "إنذاران جديدان")}</b>" if n else ". لا إنذارات جديدة."))
        else:
            row = (f"<b>{ui.ago(c['time'])}</b>: {ds} added {c['rows_added']:,} rows ({inds})"
                   + (f". <b style='color:{ch.RED_TXT}'>{n} new alert{'s' if n != 1 else ''}</b>" if n else
                      ". No new alerts."))
        rows.append(row)
    st.markdown("<div class='r-meta'>" + "<br>".join(rows) + "</div>", unsafe_allow_html=True)


CONTEXT_AR = {  # the fixed event and wider-economy labels from core/context.py
    "Ramadan": "رمضان", "Eid al-Fitr": "عيد الفطر", "Eid al-Adha": "عيد الأضحى", "Summer slowdown": "تباطؤ الصيف",
    "Corporate tax first filing deadline for many firms": "أول موعد نهائي لإقرارات ضريبة الشركات لكثير من المنشآت",
    "Regional disruption begins": "بداية الاضطراب الإقليمي",
    "DED fee and fine waivers": "إعفاءات الدائرة من الرسوم والغرامات",
    "UAE real GDP growth": "نمو الناتج المحلي الحقيقي للإمارات",
    "UAE consumer price inflation": "تضخم أسعار المستهلك في الإمارات",
    "UAE GDP growth": "نمو الناتج المحلي للإمارات", "UAE inflation": "التضخم في الإمارات",
}


def _ctx(text) -> str:
    """Event and wider-economy labels in the current language."""
    text = str(text or "")
    if not is_ar():
        return text
    return CONTEXT_AR.get(text, text).replace("World Bank", "البنك الدولي").replace("(sample value)", "(قيمة نموذجية)")


def _context_block(a):
    """News, events and wider-economy figures around the alert month. Context, not causes."""
    sector = a.get("sector") or a["group"].split(" · ")[0]
    try:
        ctx = be.get_context(a["period"], sector)
    except Exception:  # noqa: BLE001 - context is optional
        return
    st.markdown(tr(f"**What was happening around {month(a['period'], short=False)}**",
                   f"**ما الذي كان يحدث في {month(a['period'])}**") + "  \n<span class='muted'>"
                + tr("News, events and the wider economy at the time. These are possible influences for an analyst "
                     "to check, not proven causes.",
                     "أخبار وأحداث ووضع الاقتصاد الأوسع في تلك الفترة. هذه مؤثرات محتملة يتحقق منها المحلل، "
                     "وليست أسباباً مثبتة.") + "</span>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1.4, 1, 0.8], gap="large")
    with c1:
        ui.section(tr("In the news", "في الأخبار"))
        news = ctx.get("news") or []
        for n in news:
            title = f"[{n['title']}]({n['url']})" if n.get("url") else n["title"]
            st.markdown(f"{title}  \n<span class='muted'>{n.get('source', '')}, {n.get('date', '')}</span>",
                        unsafe_allow_html=True)
        if not news:
            st.caption(tr("No related headlines found for this period.", "لا توجد عناوين ذات صلة بهذه الفترة."))
        if ctx.get("news_live") and news:
            src = ctx.get("news_source") or "news search"
            st.caption(tr(f"Live headlines via {src}, filtered to business news.",
                          f"عناوين مباشرة عبر {src}، مقتصرة على أخبار الأعمال."))
        elif news:
            st.caption(tr("Sample headlines: the live news search could not be reached.",
                          "عناوين نموذجية: تعذّر الوصول إلى البحث المباشر في الأخبار."))
    with c2:
        ui.section(tr("Events", "الأحداث"))
        for e in ctx.get("events") or []:
            end = e.get("end")
            start = sig(e["start"])  # dates stay left to right inside Arabic text
            if end == e["start"]:
                when = start
            else:
                when = start + (tr(f" to {end}", f" إلى {sig(end or '')}") if end else tr(" onwards", " وما بعده"))
            st.markdown(f"{_ctx(e['name'])}  \n<span class='muted'>{when}</span>", unsafe_allow_html=True)
    with c3:
        ui.section(tr("Wider economy", "الاقتصاد الأوسع"))
        for m in ctx.get("macro") or []:
            st.markdown(f"{_ctx(m['indicator'])}: **{m['value']}{m.get('unit', '')}**  \n"
                        f"<span class='muted'>{m.get('period', '')}{tr(', ', '، ')}{_ctx(m.get('source', ''))}</span>",
                        unsafe_allow_html=True)


@st.cache_resource
def _playbook_ar() -> dict:
    """Arabic text of the suggested actions (config/playbook_ar.yaml), by alert rule."""
    from core.settings import config
    try:
        return config("playbook_ar") or {}
    except (OSError, ValueError):
        return {}


def alerts(lang):
    _title("alerts")
    _updates_feed()
    sev = st.segmented_control(tr("Severity", "درجة الخطورة"), ["All", "high", "medium", "low"], default="All",
                               format_func=lambda x: SEV_AR[x] if is_ar() else x)
    items = be.get_alerts(None if sev in (None, "All") else sev)
    items = sorted(items, key=lambda a: not a.get("new", False))  # alerts from the latest sync first
    be.prefetch_context([(a["period"], a.get("sector") or a["group"].split(" · ")[0]) for a in items])
    if not items:
        st.success(tr("No alerts at this severity.", "لا توجد إنذارات بهذه الدرجة."))
    for a in items:
        ui.alert_card(a, compact=False)
        hy = _half_year_note(a)
        if hy:
            st.caption(hy)
        with st.expander(tr(f"Details: {a['group']}", f"التفاصيل: {name(a['group'])}"),
                         expanded=a["id"] == items[0]["id"]):
            fig = _alert_fig(a)
            if fig is not None:
                _plot(fig, key=f"alert_chart_{a['id']}")
            _context_block(a)
            c1, c2 = st.columns(2, gap="large")
            with c1:
                st.markdown(tr("**Possible contributing factors**", "**عوامل محتملة**") + "  \n<span class='muted'>"
                            + tr("Context only. An analyst should confirm before acting.",
                                 "للسياق فقط. ينبغي أن يتحقق محلل منها قبل اتخاذ أي إجراء.") + "</span>",
                            unsafe_allow_html=True)
                for f in a["possible_factors"]:
                    st.markdown(f"- {f['text']}  \n  <span class='muted'>{f['source']} · {f['date']}</span>",
                                unsafe_allow_html=True)
            with c2:
                st.markdown(tr("**Suggested DED actions**", "**إجراءات مقترحة للدائرة**"))
                acts = (_playbook_ar().get(a["rule"]) or a["actions"]) if is_ar() else a["actions"]
                for i, act in enumerate(acts, 1):
                    st.markdown(f"{i}. {act}")
            if a.get("status") != "acknowledged":
                if st.button(tr("Acknowledge and assign", "تأكيد الاستلام والإسناد"), key=f"ack_{a['id']}"):
                    be.acknowledge(a["id"], "gov_user")
                    st.toast(tr(f"{a['id']} acknowledged and logged to the audit trail",
                                f"تم تأكيد {a['id']} وتسجيله في سجل التدقيق"))
                    st.rerun()
            _alert_response(a)
            rule = a["rule"].replace("_", " ")
            st.caption(tr(f"Rule: {rule} · indicator: {a['indicator']} · id {a['id']}",
                          f"القاعدة: {rule} · المؤشر: {a['indicator']} · المعرّف {a['id']}"))


def _half_year_note(a: dict) -> str | None:
    """Puts a one-month warning next to the same group's half-year change, which can point the other way."""
    if a["indicator"] != "new_reg_total" or a.get("group_type") not in ("activity", "area", "licence_type"):
        return None
    t = be.group_differences(a["group_type"])["table"]
    row = t[t["group"] == a["group"]]
    if row.empty:
        return None
    rank, n, chg = int(row.index[0]) + 1, len(t), float(row["change_pct"].iloc[0])
    return tr(f"For context: over January to June 2026 this group changed {chg:+.1f}% against a year earlier "
              f"(rank {rank} of {n}). This warning is about {month(a['period'])} alone.",
              f"للسياق: تغيرت هذه الفئة بنسبة {sig(f'{chg:+.1f}%')} من يناير إلى يونيو 2026 مقارنة بالعام السابق "
              f"(المرتبة {rank} من {n}). هذا الإنذار يخص {month(a['period'])} وحده.")


# ------------------------------------------------------------------ Response ledger (feature: did it work?)
VERDICT_COL = {"worked": ch.GREEN_TXT, "no_clear": ch.MUTED, "worse": ch.RED_TXT, "too_early": ch.GOLD_DARK}
GT_NAMES = {"activity": ("Activity", "النشاط"), "area": ("Area", "المنطقة"),
            "licence_type": ("Licence type", "نوع الرخصة"), "total": ("All of Ajman", "عجمان كلها")}


def _act(k: str) -> str:
    return ACTIONS.get(k, (k, k))[1 if is_ar() else 0]


def _months(first: str = "2024-01", ahead: int = 6) -> list[str]:
    today = pd.Timestamp.now().to_period("M")
    return [str(p) for p in pd.period_range(first, today + ahead, freq="M")]


def _response_form(key: str, group_type: str, group: str | None, alert: dict | None = None):
    """Record what DED did. From an alert the group is fixed; on the ledger page it is picked here."""
    months = _months()
    default = str(pd.Period(alert["period"], "M") + 1) if alert and len(alert["period"]) == 7 else months[-7]
    with st.form(key, border=True):
        c1, c2 = st.columns(2)
        if group is None:
            opts = ["Ajman"] if group_type == "total" else sorted(
                set(be.get_series(["new_reg_total"], group_type=group_type)["group"]) - {"Other", "Unknown"}, key=name)
            group = c1.selectbox(tr("Group", "الفئة"), opts, format_func=name)
        else:
            c1.text_input(tr("Group", "الفئة"), name(group), disabled=True)
        action = c2.selectbox(tr("What DED did", "ما الذي فعلته الدائرة"), list(ACTIONS), format_func=_act)
        c3, c4, c5 = st.columns(3)
        start = c3.selectbox(tr("Started", "بدأ في"), months, index=months.index(default) if default in months else 0,
                             format_func=month)
        end = c4.selectbox(tr("Ended", "انتهى في"), [None] + months, format_func=lambda m: tr("Still running", "مستمر")
                           if m is None else month(m))
        owner = c5.text_input(tr("Owner (team)", "المسؤول (الفريق)"), max_chars=80)
        note = st.text_input(tr("Note (optional)", "ملاحظة (اختياري)"), max_chars=300)
        if st.form_submit_button(tr("Record response", "تسجيل الاستجابة"), type="primary"):
            try:
                be.record_response(action=action, group_type=group_type, group=group, start=start, end=end,
                                   owner=owner, user="gov_user", alert_id=alert["id"] if alert else None, note=note)
            except (ValueError, DataUnavailable) as e:
                st.error(tr("Could not record it: ", "تعذّر التسجيل: ") + str(e))
                return
            st.toast(tr("Response recorded and logged to the audit trail. Its baseline is now frozen.",
                        "سُجّلت الاستجابة في سجل التدقيق، وثُبّت خط الأساس الخاص بها."))
            st.rerun()


def _verdict_line(r: dict) -> str:
    res = r["result"]
    v = res["verdict"]
    lab = VERDICTS[v][1 if is_ar() else 0]
    head = f"<b style='color:{VERDICT_COL[v]}'>{lab}</b>"
    if v == "too_early":
        n = res.get("months") or 0
        return head + tr(f" · {n} of {MIN_POST} months of data so far",
                         f" · {n} من {MIN_POST} أشهر من البيانات حتى الآن")
    lo, hi = res["range"]
    if is_ar():
        return (head + f" · {sig(f'{res['effect']:+,}')} تسجيلاً ({sig(f'{res['effect_pct']:+.0f}%')}) خلال "
                f"{count(res['months'], 'شهر', 'أشهر', 'شهراً', 'شهرين')} مقارنة بالمتوقع، "
                f"والنطاق المرجح {sig(f'{lo:+,}')} إلى {sig(f'{hi:+,}')}")
    return (head + f" · {res['effect']:+,} registrations ({res['effect_pct']:+.0f}%) over {res['months']} months "
            f"against the expected level; likely range {lo:+,} to {hi:+,}")


def _alert_response(a: dict):
    """On each alert: responses already recorded, and a form to record one."""
    measurable = a["indicator"] == "new_reg_total" and a.get("group_type") in GROUP_TYPES
    items, _ = be.response_ledger()
    mine = [r for r in items if r.get("alert_id") == a["id"]]
    for r in mine:
        st.markdown(f"**{_act(r['action'])}** · {tr('since', 'منذ')} {month(r['start'])} · {r['owner']}  \n"
                    + _verdict_line(r), unsafe_allow_html=True)
    if not measurable:
        st.caption(tr("Effects can be measured for monthly registration alerts only.",
                      "يمكن قياس الأثر لإنذارات التسجيلات الشهرية فقط."))
        return
    if st.toggle(tr("Record DED response", "تسجيل استجابة الدائرة"), key=f"resp_tg_{a['id']}"):
        _response_form(f"resp_form_{a['id']}", a["group_type"], a["group"], a)


def _response_card(r: dict):
    res = r["result"]
    with st.container(border=True):
        grp = name(r["group"])
        st.markdown(f"**{_act(r['action'])}**: {grp} · {tr('since', 'منذ')} {month(r['start'])}"
                    + (f" {tr('to', 'إلى')} {month(r['end'])}" if r.get("end") else "")
                    + f" · {r['owner']}  \n" + _verdict_line(r), unsafe_allow_html=True)
        notes = []
        if r["baseline"]["method"] == "trend":
            notes.append(tr("Ajman total: the baseline is last year's months times the trend before the action, so "
                            "it cannot separate this action from other shocks in the same months.",
                            "إجمالي عجمان: خط الأساس هو أشهر العام الماضي مضروبة في الاتجاه قبل الإجراء، لذا لا يفصل "
                            "هذا الإجراء عن الصدمات الأخرى في الأشهر نفسها."))
        if res.get("weak_fit"):
            notes.append(tr("Weak comparison: the baseline tracked the months before the action only loosely, so "
                            "the range is wide.", "مقارنة ضعيفة: لم يطابق خط الأساس الأشهر السابقة للإجراء إلا تقريبياً، "
                            "لذا النطاق واسع."))
        if r.get("backdated"):
            notes.append(tr("Recorded after it started (back-dated).", "سُجّل بعد بدايته (بأثر رجعي)."))
        if r.get("overlaps"):
            notes.append(tr(f"Overlaps with {', '.join(r['overlaps'])} on the same group: their effects cannot be "
                            "told apart.", f"يتداخل مع {', '.join(r['overlaps'])} على الفئة نفسها، فلا يمكن الفصل بين "
                            "أثريهما."))
        if notes:
            st.caption(" ".join(notes))
        if res.get("series") is not None:
            _plot(ch.response_chart(res["series"], r["start"], r.get("end")), key=f"resp_chart_{r['id']}")
        with st.expander(tr("How this was measured", "كيف قيس الأثر")):
            b = r["baseline"]
            if b["method"] == "synthetic":
                st.markdown(tr(
                    f"Compared with a weighted mix of similar groups that had no recorded action, fitted on "
                    f"{month(b['pre_start'])} to {month(b['pre_end'])}. Fit error before the action: "
                    f"{b['pre_rmse'] * 100:.0f}% of a typical month.",
                    f"مقارنة بمزيج مرجّح من فئات مماثلة لم يُسجّل لها إجراء، مُعايَر على الفترة من {month(b['pre_start'])} "
                    f"إلى {month(b['pre_end'])}. خطأ المطابقة قبل الإجراء: {b['pre_rmse'] * 100:.0f}% من شهر معتاد."))
                st.dataframe(pd.DataFrame({tr("Comparison group", "فئة المقارنة"): [name(d) for d in b["weights"]],
                                           tr("Weight", "الوزن"): [f"{w * 100:.0f}%" for w in b["weights"].values()]}),
                             hide_index=True, width="stretch")
            else:
                st.markdown(tr(f"Expected level: the same month last year x {b['growth']:.2f}, the growth in the six "
                               "months before the action.",
                               f"المستوى المتوقع: الشهر نفسه من العام الماضي × {b['growth']:.2f}، وهو النمو في الأشهر "
                               "الستة السابقة للإجراء."))
            st.caption(tr(f"Id {r['id']} · recorded {r['recorded'][:10]} by {r['recorded_by']}"
                          + (f" · alert {r['alert_id']}" if r.get("alert_id") else "")
                          + (f" · note: {r['note']}" if r.get("note") else ""),
                          f"المعرّف {r['id']} · سُجّل {r['recorded'][:10]} بواسطة {r['recorded_by']}"
                          + (f" · الإنذار {r['alert_id']}" if r.get("alert_id") else "")
                          + (f" · ملاحظة: {r['note']}" if r.get("note") else "")))
            with st.form(f"withdraw_{r['id']}", border=False):
                reason = st.text_input(tr("Withdraw this record (reason)", "سحب هذا السجل (السبب)"), max_chars=200)
                if st.form_submit_button(tr("Withdraw", "سحب")):
                    try:
                        be.withdraw_response(r["id"], "gov_user", reason)
                    except ValueError as e:
                        st.error(str(e))
                    else:
                        st.rerun()


def responses(lang):
    _title("responses")
    items, summ = be.response_ledger()
    st.caption(tr("Each response DED records is measured against a baseline frozen on the day it was recorded: a mix "
                  "of similar groups with no action. A result is called a success only when the whole likely range "
                  "is above zero.",
                  "تُقاس كل استجابة تسجلها الدائرة مقابل خط أساس يُثبَّت يوم تسجيلها: مزيج من فئات مماثلة دون إجراء. "
                  "ولا تُعد النتيجة نجاحاً إلا إذا كان النطاق المرجح كله فوق الصفر."))
    verdicts = [r["result"]["verdict"] for r in items]
    cols = st.columns(4)
    with cols[0]:
        ui.kpi(tr("Responses recorded", "الاستجابات المسجلة"), f"{len(items)}")
    with cols[1]:
        ui.kpi(tr("Worked", "نجحت"), f"{verdicts.count('worked')}")
    with cols[2]:
        ui.kpi(tr("No clear effect or worse", "لا أثر واضح أو أثر سلبي"),
               f"{verdicts.count('no_clear') + verdicts.count('worse')}")
    with cols[3]:
        ui.kpi(tr("Too early to judge", "من المبكر الحكم"), f"{verdicts.count('too_early')}")
    st.write("")
    if not summ.empty:
        ui.section(tr("What has worked in Ajman so far", "ما الذي نجح في عجمان حتى الآن"))
        st.dataframe(pd.DataFrame({
            tr("Action", "الإجراء"): [_act(a) for a in summ["action"]],
            tr("Times judged", "مرات الحكم"): summ["uses"].astype(int),
            tr("Worked", "نجح"): summ["worked"].astype(int),
            tr("Average effect %", "متوسط الأثر %"): summ["avg_effect_pct"].round(1)}), hide_index=True, width="stretch")
    with st.expander(tr("Record a response", "تسجيل استجابة"), expanded=not items):
        gt = st.segmented_control(tr("Target", "الهدف"), list(GT_NAMES), default="activity", key="resp_gt",
                                  format_func=lambda g: GT_NAMES[g][1 if is_ar() else 0]) or "activity"
        _response_form("resp_form_page", gt, None)
    ui.section(tr("Recorded responses", "الاستجابات المسجلة"))
    if not items:
        st.info(tr("No responses recorded yet. Record one here or from an alert under Overview, Early warnings.",
                   "لا توجد استجابات مسجلة بعد. سجّل واحدة هنا أو من إنذار في نظرة عامة، الإنذارات المبكرة."))
    for r in items:
        _response_card(r)
    st.caption(tr("Stored with the audit trail. Totals only; no licence or company details.",
                  "محفوظة مع سجل التدقيق. مجاميع فقط، دون تفاصيل رخص أو شركات."))


# ------------------------------------------------------------------ Outlook
PRESET_AR = {"No disruption": "بلا اضطراب", "Fast recovery": "تعافٍ سريع", "Central": "المسار الأوسط",
             "Slow recovery": "تعافٍ بطيء", "Stress test": "اختبار ضغط"}


def _outlook_presets() -> dict:
    """Slider presets: (recovery starts in, recovery takes, shock depth %, meaning in English, in Arabic).
    A, B and C come from config/assumptions.yaml, so they always match the scenario lines on the chart."""
    from core.settings import config
    try:
        sc = config("assumptions")["scenarios"]
    except Exception:  # noqa: BLE001 - mock mode or missing config: the documented defaults
        sc = {"A": [9, 12, 100], "B": [5, 6, 100], "C": [2, 3, 100]}
    return {
        "No disruption": (0, 1, 0, "the March 2026 shock removed, to see where registrations would be without it",
                          "بدون صدمة مارس 2026، لمعرفة مستوى التسجيلات لو لم تحدث"),
        "Fast recovery": (*sc["C"][:3], "scenario C: the shock fades quickly, for example after a short-lived crisis",
                          "السيناريو ج: تتلاشى الصدمة سريعاً، كما بعد أزمة قصيرة"),
        "Central": (*sc["B"][:3], "scenario B: the most likely path if conditions keep improving",
                    "السيناريو ب: المسار الأرجح إذا واصلت الأوضاع التحسن"),
        "Slow recovery": (*sc["A"][:3], "scenario A: recovery waits most of a year, for example if instability lasts",
                          "السيناريو أ: يتأخر التعافي معظم العام، كما لو استمر عدم الاستقرار"),
        "Stress test": (12, 18, 150, "a deeper and longer crisis than today, to test how bad it could get",
                        "أزمة أعمق وأطول من الحالية، لاختبار أسوأ الاحتمالات"),
    }


def _apply_preset(presets):
    pick = st.session_state.get("ol_preset")
    if pick in presets:
        st.session_state.ol_rs, st.session_state.ol_rl, st.session_state.ol_dp = presets[pick][:3]


def _clear_preset():
    st.session_state.ol_preset = None


def outlook(lang):
    _title("outlook")
    c1, c2, c3 = st.columns(3)
    ind = "new_reg_total"
    presets = _outlook_presets()
    for k, v in zip(("ol_rs", "ol_rl", "ol_dp"), (6, 6, 100)):
        st.session_state.setdefault(k, v)
    st.segmented_control(tr("Presets", "إعدادات جاهزة"), list(presets), key="ol_preset", on_change=_apply_preset,
                         args=(presets,), format_func=lambda p: PRESET_AR[p] if is_ar() else p,
                         help=tr("Sets the three sliders. Moving a slider afterwards makes it your own scenario.",
                                 "يضبط أشرطة التحكم الثلاثة. تحريك أي شريط بعدها يجعله سيناريوك الخاص."))
    rs = c1.slider(tr("Recovery starts in (months)", "يبدأ التعافي بعد (أشهر)"), 0, 12, key="ol_rs",
                   on_change=_clear_preset)
    rl = c2.slider(tr("Recovery takes (months)", "مدة التعافي (أشهر)"), 1, 18, key="ol_rl", on_change=_clear_preset)
    dp = c3.slider(tr("Shock depth (% of current)", "عمق الصدمة (% من الحالية)"), 0, 150, step=10, key="ol_dp",
                   on_change=_clear_preset)
    chosen = st.session_state.get("ol_preset")
    if chosen:
        st.caption(f"{PRESET_AR[chosen]}: {presets[chosen][4]}" if is_ar() else f"{chosen}: {presets[chosen][3]}")
    fc_all = be.get_forecast(ind, rs, rl, dp)
    hist_all = be.get_series([ind])
    full_all = hist_all[~hist_all["is_partial"]]

    # Date window: any range from the first month of history to the end of the forecast
    months = sorted(set(full_all["period"]) | set(fc_all["period"]))
    default_start = "2024-01" if "2024-01" in months else months[0]
    w0, w1 = st.select_slider(tr("Dates shown", "الفترة المعروضة"), options=months,
                              value=(default_start, months[-1]), format_func=month, key="outlook_window")
    full = full_all[full_all["period"].between(w0, w1)]
    fc = fc_all[fc_all["period"].between(w0, w1)]

    fig = go.Figure()
    if not full.empty:
        fig.add_trace(go.Scatter(x=ch.dt(full["period"]), y=full["value"], name=tr("Actual", "الفعلي"), mode="lines",
                                 line=dict(color=ch.BLACK, width=3, shape="spline", smoothing=0.5),
                                 hovertemplate="%{y:,.0f}"))
    cust = fc[fc["scenario"] == "custom"]
    if not cust.empty:
        x = ch.dt(cust["period"])
        fig.add_trace(go.Scatter(x=pd.concat([x, x[::-1]]), y=pd.concat([cust["hi"], cust["lo"][::-1]]),
                                 fill="toself", fillcolor="rgba(35,37,40,0.08)", line=dict(width=0),
                                 name=tr("80% band (your scenario)", "نطاق 80% (سيناريوك)"), hoverinfo="skip"))
    # join each forecast line to the last actual month when both are in the window
    join = (not full.empty and not fc.empty and full["period"].max() == full_all["period"].max())
    for s in ["A", "B", "C", "custom"]:
        d = fc[fc["scenario"] == s]
        if d.empty:
            continue
        xs, ys = ch.dt(d["period"]), d["mean"]
        if join:
            xs = pd.concat([pd.Series([ch.dt(full["period"]).iloc[-1]]), xs])
            ys = pd.concat([pd.Series([full["value"].iloc[-1]]), ys])
        fig.add_trace(go.Scatter(
            x=xs, y=ys, name=ch.scen_name(s), mode="lines",
            line=dict(color=ch.SCEN_COL[s], width=3 if s == "custom" else 2, dash="solid" if s == "custom" else "dash",
                      shape="spline", smoothing=0.5),
            hovertemplate="%{y:,.0f}"))
    ep = be.get_episodes()
    if ep:  # evidence-based path from the closest past stretches, next to the model's scenarios
        pth = ep["path"][ep["path"]["period"].between(w0, w1)]
        if not pth.empty:
            xs, ys = ch.dt(pth["period"]), pth["mean"]
            if join:
                xs = pd.concat([pd.Series([ch.dt(full["period"]).iloc[-1]]), xs])
                ys = pd.concat([pd.Series([full["value"].iloc[-1]]), ys])
            fig.add_trace(go.Scatter(x=xs, y=ys, name=tr("Past-episode path", "مسار الفترات المشابهة"), mode="lines",
                                     line=dict(color=ch.GOLD_DARK, width=2.5, dash="dot", shape="spline", smoothing=0.5),
                                     hovertemplate="%{y:,.0f}"))
    if not full.empty and full["period"].max() >= ch.SHOCK_START:
        ch.add_shock(fig, end=full["period"].max())
    ch.add_unpublished(fig, full_all["period"].max())
    ch.style(fig, tr("Three recovery paths, plus the one set by your sliders",
                     "ثلاثة مسارات للتعافي، إضافة إلى المسار الذي تحدده أشرطة التحكم"),
             tr(f"Monthly registrations, {month(w0)} to {month(w1)}",
                f"التسجيلات الشهرية، من {month(w0)} إلى {month(w1)}"), 480)
    fig.update_yaxes(tickformat=",")
    # seven legend entries wrap to two rows on narrower screens: keep them clear of the date labels
    fig.update_layout(legend=dict(y=-0.16, yanchor="top"), margin=dict(b=90))
    _plot(fig)

    full, fc = full_all, fc_all  # the yearly totals below always use the full series

    actual_26 = full[full["period"].str.startswith("2026")]["value"].sum()
    last = month(full["period"].max())
    col_s = tr("Scenario", "السيناريو")
    col_26 = tr(f"2026 total (actual to {last} + forecast)", f"إجمالي 2026 (فعلي حتى {last} + توقع)")
    col_27 = tr("2027 total", "إجمالي 2027")
    col_w = tr(f"Forecast, {month(w0)} to {month(w1)}", f"التوقع، من {month(w0)} إلى {month(w1)}")
    rows = []
    for s in ["A", "B", "C", "custom"]:
        d = fc[fc["scenario"] == s]
        in_win = d[d["period"].between(w0, w1)]
        rows.append({col_s: ch.scen_name(s),
                     col_26: int(actual_26 + d[d["period"].str.startswith("2026")]["mean"].sum()),
                     col_27: int(d[d["period"].str.startswith("2027")]["mean"].sum()),
                     col_w: int(in_win["mean"].sum())})
    c1, c2 = st.columns([1.4, 1], gap="large")
    with c1:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     column_config={k: st.column_config.NumberColumn(format="localized") for k in rows[0] if k != col_s})
    with c2:
        ui.section(tr("Assumptions", "الافتراضات"))
        st.markdown(tr(
            "- Model: SARIMAX on logs, with Ramadan/Eid effects and a disruption dial\n"
            "- Back-test error about 10% a year in normal years. DED licences only, outside free zones.\n"
            "- Partial months are left out of the models\n"
            "- A: recovery starts after 9 months and takes 12. B: 5 and 6. C: 2 and 3.",
            "- النموذج: SARIMAX على اللوغاريتمات، مع أثر رمضان والعيدين ومؤشر للاضطراب\n"
            "- خطأ الاختبار الرجعي نحو 10% سنوياً في السنوات العادية. رخص الدائرة فقط، خارج المناطق الحرة.\n"
            "- تُستبعد الأشهر غير المكتملة من النماذج\n"
            "- أ: يبدأ التعافي بعد 9 أشهر ويستغرق 12. ب: 5 و6. ج: 2 و3."))
    _episodes_section(ep, fc_all)


def _episodes_section(ep, fc):
    """Has Ajman seen this before? The three closest past stretches and what followed them."""
    ui.section(tr("Has Ajman seen this before?", "هل مرّت عجمان بمثل هذا من قبل؟"))
    if not ep:
        st.caption(tr("Past-episode matching is unavailable: it needs a clean six-month window of monthly data.",
                      "مطابقة الفترات السابقة غير متاحة: تحتاج إلى ستة أشهر متصلة من البيانات الشهرية."))
        return
    labels = [_episode_label(m) for m in ep["matches"]]
    close = be.closest_scenario(ep, fc)
    strength = {"strong": tr("strong", "قوية"), "moderate": tr("moderate", "متوسطة"), "weak": tr("weak", "ضعيفة")}
    c1, c2 = st.columns([1.35, 1], gap="large")
    with c1:
        _plot(ch.episodes_chart(ep, labels,
                                tr("Then and now: year-on-year change in new registrations",
                                   "آنذاك والآن: التغير السنوي في التسجيلات الجديدة"),
                                tr("The last six months (black) against the three closest past stretches, and the "
                                   "12 months that followed each",
                                   "الأشهر الستة الأخيرة (بالأسود) مقابل أقرب ثلاث فترات سابقة، والأشهر الاثنا عشر "
                                   "التي تلت كلاً منها")))
    with c2:
        rows = [{tr("Past stretch", "الفترة السابقة"): lab,
                 tr("Closer than", "أقرب من"): f"{m['closer_than_pct']:.0f}%",
                 tr("Next 12 mo.", "بعد 12 شهراً"): f"{m['next12_change_pct']:+.0f}%"}
                for lab, m in zip(labels, ep["matches"])]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        sc = close.get("scenario")
        if sc:
            st.markdown(tr(
                f"Match strength: **{strength[ep['strength']]}**. Applied to last year's months, what followed these "
                f"stretches gives about **{close['path_total']:,}** registrations over the forecast months shown, "
                f"closest to **{ch.scen_name(sc)}** ({close['totals'][sc]:,}).",
                f"قوة المطابقة: **{strength[ep['strength']]}**. بتطبيق ما تلا هذه الفترات على أشهر العام الماضي، "
                f"ينتج نحو **{close['path_total']:,}** تسجيلاً خلال أشهر التوقع المعروضة، وهو الأقرب إلى "
                f"**{ch.scen_name(sc)}** ({close['totals'][sc]:,})."))
        outcomes = [m["next12_change_pct"] for m in ep["matches"]]
        if max(outcomes) - min(outcomes) > 30:
            st.caption(tr("The matches went different ways afterwards, so treat the path as one view among several.",
                          "سلكت الفترات المشابهة اتجاهات مختلفة بعد ذلك، فتعامل مع المسار كأحد الاحتمالات."))
    st.caption(tr(ep["method"] + " " + ep["caveat"] + " Event names only label a stretch; they are not causes.",
                  "بصمة من ستة أشهر للتغير السنوي في التسجيلات الجديدة (مجاميع ثلاثة أشهر) وحصة الرخص المهنية، "
                  f"مقارنة بـ{count(ep['compared'], 'فترة سابقة', 'فترات سابقة')} معروفة نتائجها لاثني عشر شهراً. "
                  "قبل 2023 تأتي الأرقام من لقطة السجل (الرخص التي ما زالت مسجلة) وبعدها من سجلات الإصدار، ولا تخلط "
                  "المقارنة بين المصدرين. أسماء الأحداث تسمّي الفترة فقط ولا تعني أنها السبب."))


# ------------------------------------------------------------------ Actions
def actions(lang):
    _title("actions")
    c1, c2 = st.columns([1, 1.3], gap="large")
    with c1:
        ui.section(tr("Policy simulator", "محاكي السياسات"))
        delta = st.slider(tr("Raise renewal rate by (points)", "رفع معدل التجديد بمقدار (نقاط)"), 0.0, 3.0, 1.0, 0.1)
        sim = be.simulate_renewal(delta)
        m1, m2, m3 = st.columns(3)
        m1.metric(tr("Businesses retained", "منشآت محتفظ بها"), f"+{sim['businesses_retained']:,}")
        m2.metric(tr("Active licences", "الرخص السارية"), f"{sim['active_licences']:,}")
        m3.metric(tr("Activity signal", "مؤشر النشاط"), f"{sim['activity_signal_pct']:+.1f}%")
        camp = st.slider(tr("New-licence campaign uplift (%)", "زيادة الرخص الجديدة بحملة ترويجية (%)"), 0, 20, 5)
        new_base = int(be.get_kpis()["new_businesses"]["value"])
        extra = round(new_base * camp / 100)
        st.metric(tr("Extra new businesses / year", "منشآت جديدة إضافية سنوياً"), f"+{extra:,}")
        with st.expander(tr("Assumptions", "الافتراضات")):
            for a in sim.get("assumptions", []):
                st.markdown(f"- {a}")
    with c2:
        base = sim["active_licences"] - sim["businesses_retained"]
        total = base + sim["businesses_retained"] + extra
        fig = go.Figure(go.Waterfall(
            orientation="v", measure=["absolute", "relative", "relative", "total"],
            x=[tr("Active licences today", "الرخص السارية اليوم"),
               tr(f"Renewal +{delta:.1f} pts", f"التجديد +{delta:.1f} نقطة"),
               tr(f"Campaign +{camp}%", f"الحملة +{camp}%"), tr("With DED actions", "مع إجراءات الدائرة")],
            y=[base, sim["businesses_retained"], extra, 0],
            text=[f"{base:,}", f"+{sim['businesses_retained']:,}", f"+{extra:,}", f"{total:,}"],
            textposition="outside", connector=dict(line=dict(color="#CCCCCC")),
            increasing=dict(marker=dict(color=ch.GREEN)), totals=dict(marker=dict(color=ch.GOLD)),
            decreasing=dict(marker=dict(color=ch.RED))))
        gain = sim["businesses_retained"] + extra
        ch.style(fig, tr(f"+{gain:,} businesses from two policy levers", count(gain, 'منشأة', 'منشآت').replace(f"{gain:,}", sig(f"+{gain:,}"), 1) + " من أداتين للسياسات"),
                 tr("Active licences: today vs with renewal and campaign actions",
                    "الرخص السارية: اليوم مقارنة بما بعد إجراءات التجديد والحملة"), 420, legend=False)
        fig.update_yaxes(range=[base * 0.9, total * 1.03], tickformat=",")
        fig.update_layout(hovermode="closest")
        _plot(fig)
    items, summ = be.response_ledger()
    ui.section(tr("What has worked in Ajman so far", "ما الذي نجح في عجمان حتى الآن"))
    if summ.empty:
        st.caption(tr("No DED response has been judged yet. Record responses from Overview, Early warnings; their "
                      "measured effects appear here and under Did it work?",
                      "لم يُحكم على أي استجابة للدائرة بعد. سجّل الاستجابات من نظرة عامة، الإنذارات المبكرة، وستظهر آثارها "
                      "المقاسة هنا وفي هل نجح الإجراء؟"))
    else:
        st.dataframe(pd.DataFrame({
            tr("Action", "الإجراء"): [_act(a) for a in summ["action"]],
            tr("Times judged", "مرات الحكم"): summ["uses"].astype(int), tr("Worked", "نجح"): summ["worked"].astype(int),
            tr("Average effect %", "متوسط الأثر %"): summ["avg_effect_pct"].round(1)}), hide_index=True, width="stretch")
    ui.section(tr("Recommended actions", "الإجراءات الموصى بها"))
    k = be.get_kpis()
    act_t = be.group_differences("activity")["table"]
    chg, _ = _h1_change()
    facts = {"renewal_rate": k["renewal_rate"]["value"], "retained_per_pt": be.simulate_renewal(1)["businesses_retained"],
             "active_licences": k["active_licences"]["value"],
             "registrations_change_pct": round(chg, 1) if chg is not None else None,
             "open_alerts": k["open_alerts"]["value"]}
    if not act_t.empty:
        weak = act_t.iloc[-1]
        facts.update(weakest_sector=weak["group"], weakest_sector_change_pct=round(float(weak["change_pct"]), 1),
                     sectors_compared=len(act_t))
        if is_ar():
            facts["weakest_sector_ar"] = name_ar(weak["group"])
    if not summ.empty and int(summ.iloc[0]["worked"]) > 0:
        best = summ.iloc[0]
        facts.update(best_measured_action=ACTIONS[best["action"]][0], best_measured_action_ar=ACTIONS[best["action"]][1],
                     best_measured_action_record=f"worked {int(best['worked'])} of {int(best['uses'])} times, "
                                                 f"average effect {best['avg_effect_pct']:+.1f}%")
    key = f"gov_ai_{cur_lang()}"  # one answer per language, so switching language never shows the other one
    if st.button(tr("Generate recommendations", "إنشاء التوصيات"), type="primary") or key in st.session_state:
        if key not in st.session_state:
            with st.spinner(tr("Analysing facts", "جارٍ تحليل الحقائق")):
                st.session_state[key] = ai.advise("gov_actions", facts, lang=cur_lang())
        res = st.session_state[key]
        st.markdown(res["text"])
        st.caption(tr(f"Engine: {res['engine']}. Based on: ", f"المحرك: {res['engine']}. المستند إلى: ")
                   + "; ".join(res["cited_facts"]))


# ------------------------------------------------------------------ Sectors & groups
def _quarter(q: str) -> str:
    """'2025 Q4' -> '2025 Q4' / 'الربع 4 2025'."""
    y, n = q.split(" Q")
    return f"الربع {n} {y}" if is_ar() else q


def sectors(lang):
    _title("sectors")
    df = be.get_series(["new_reg_total"], group_type="activity", start="2024-01")
    df = df[~df["is_partial"]].copy()
    p = pd.PeriodIndex(df["period"], freq="M")
    df["q"] = p.asfreq("Q").astype(str)
    full_q = df.groupby("q")["period"].nunique()
    df = df[df["q"].isin(full_q[full_q == 3].index)]  # complete quarters only
    q = df.groupby(["group", "q"])["value"].sum().unstack()
    q.columns = [c.replace("Q", " Q") for c in q.columns]
    yoy = ((q / q.shift(4, axis=1) - 1) * 100).iloc[:, 4:].dropna(axis=1, how="all")
    yoy = yoy.loc[yoy.iloc[:, -1].sort_values(ascending=False).index]
    mobile, ar = ch.is_mobile(), is_ar()
    if mobile:  # a phone fits about three quarters next to the sector names
        yoy = yoy.iloc[:, -3:]
    names = [name(n) for n in yoy.index]
    fig = go.Figure(go.Heatmap(
        z=yoy.values, x=list(yoy.columns), y=list(yoy.index), zmid=0, zmin=-40, zmax=40,
        colorscale=[[0, ch.RED], [0.5, "#FFFFFF"], [1, ch.GREEN]],
        text=[["" if pd.isna(v) else f"{v:+.0f}%" for v in row] for row in yoy.values], texttemplate="%{text}",
        customdata=[[n] * yoy.shape[1] for n in names],
        textfont=dict(size=11 if mobile else 12),
        hovertemplate="%{customdata} · %{x}: %{z:+.1f}%" + tr(" YoY", " سنوياً") + "<extra></extra>",
        showscale=not mobile, colorbar=dict(title=tr("YoY", "سنوي"), ticksuffix="%", thickness=12,
                                            x=-0.02 if ar else 1.02, xanchor="right" if ar else "left")))
    ch.style(fig, tr("Which sectors are heating up or cooling down", "أي القطاعات تنشط وأيها تتباطأ"),
             tr("New registrations, % change vs same quarter last year",
                "التسجيلات الجديدة، نسبة التغير مقارنة بالربع نفسه من العام الماضي"),
             max(300, 30 * len(yoy) + 60) if mobile else 440, legend=False)
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(showline=False, ticks="", side="top" if mobile else "bottom",
                     tickvals=list(yoy.columns), ticktext=[_quarter(c) for c in yoy.columns])
    # some official Arabic activity names are long ("... (العباءات النسائية)"), so they are capped on desktop too
    cut = (16 if ar else 18) if mobile else (34 if ar else 60)
    labels = [n if len(n) <= cut else n[:cut - 1].rstrip() + "…" for n in names]
    # short names on phones (full name in the tooltip); Arabic names sit on the right
    fig.update_yaxes(tickvals=list(yoy.index), ticktext=labels, side="right" if ar else "left")
    _plot(fig)
    # each sector's weight in Ajman: its share of new registrations over the last 12 complete months
    last12 = sorted(df["period"].unique())[-12:]
    n12 = df[df["period"].isin(last12)].groupby("group")["value"].sum()
    tot12 = float(be.get_series(["new_reg_total"]).query("period in @last12")["value"].sum()) or float(n12.sum())

    def weight(s):
        n = int(n12.get(s, 0))
        share = n / tot12 * 100 if tot12 else 0
        if ar:
            return f"{sig(f'{share:.1f}%')} من التسجيلات الجديدة في عجمان ({count(n, 'رخصة', 'رخص')})"
        return f"{share:.1f}% of Ajman's new registrations ({n:,} licences)"
    st.dataframe(pd.DataFrame({tr("Sector", "القطاع"): names,
                               tr("Latest quarter YoY %", "آخر ربع، التغير السنوي %"): yoy.iloc[:, -1].round(1).values,
                               tr("Weight in Ajman, last 12 months", "الوزن في عجمان، آخر 12 شهراً"):
                                   [weight(s) for s in yoy.index]}),
                 hide_index=True, width="stretch")

    ui.section(tr("Which groups differ", "أي الفئات تختلف"))
    dims = {"licence_type": tr("Licence type", "نوع الرخصة"), "area": tr("Area", "المنطقة"),
            "activity": tr("Activity", "النشاط")}
    tabs = st.tabs(list(dims.values()))
    for tab, dim in zip(tabs, dims):
        with tab:
            gd = be.group_differences(dim)
            st.markdown(f"**{ui.group_finding(gd)}**")
            n, total = len(gd["table"]), gd.get("groups_total", len(gd["table"]))
            _plot(ch.bar_change(gd["table"], tr("Change H1 2026 vs H1 2025",
                                                "التغير: النصف الأول 2026 مقارنة بالنصف الأول 2025"),
                                tr(f"{n} of {total} groups have complete monthly data in both half-years; the rest are "
                                   "not compared. Months under 5 are suppressed.",
                                   f"{n} من {total} فئة لها بيانات شهرية كاملة في النصفين، ولا تُقارن البقية. "
                                   "تُحجب الأشهر التي تقل عن 5.")))


# ------------------------------------------------------------------ Drivers
def _drv(d: dict, field: str) -> str:
    """Driver text in the current language (Arabic from config/drivers.yaml where given)."""
    return (d.get(f"{field}_ar") or d.get(field) or "") if is_ar() else (d.get(field) or "")


RESULT_AR = {"Observed proxy available; hypothesis testing and verified event context pending.":
             "البيانات البديلة متاحة؛ اختبار الفرضية والتحقق من سياق الأحداث قيد الانتظار."}


def drivers(lang):
    _title("drivers")
    st.caption(tr("Each driver is a hypothesis with a measurable proxy. They are monitored, not proven.",
                  "كل محرك فرضية لها مؤشر قابل للقياس. تخضع للمتابعة، ولم تُثبت."))
    stat = {"ready": tr("Data ready", "البيانات جاهزة"), "partial": tr("Partial data", "بيانات جزئية"),
            "data_needed": tr("Data needed", "بيانات مطلوبة")}
    ds = be.get_drivers()

    def result(d):
        r = d.get("result") or ""
        return RESULT_AR.get(r, r) if is_ar() else r

    st.dataframe(pd.DataFrame([{
        tr("Driver", "المحرك"): _drv(d, "name"), tr("Status", "الحالة"): stat.get(d["status"], d["status"]),
        tr("Hypothesis", "الفرضية"): _drv(d, "hypothesis"), tr("What we measure", "ما نقيسه"): _drv(d, "proxy"),
        tr("Source", "المصدر"): _drv(d, "source"), tr("Finding so far", "النتيجة حتى الآن"): result(d),
    } for d in ds]), hide_index=True, width="stretch")
    for d in ds:
        if d.get("chart") is not None and len(d["chart"]):
            cd = d["chart"]
            pct = d.get("unit") in ("%", "percent", "pct")
            f = go.Figure(go.Scatter(x=ch.dt(cd["period"]), y=cd["value"], mode="lines",
                                     line=dict(color=ch.GOLD, width=3, shape="spline"),
                                     hovertemplate="%{y:.0f}%" if pct else "%{y:,.0f}"))
            unit_txt = "" if pct else tr(" (new registrations per month)", " (التسجيلات الجديدة شهرياً)")
            ch.style(f, f"{_drv(d, 'name')}: {result(d)}", _drv(d, "proxy") + unit_txt, 300, legend=False)
            f.update_yaxes(ticksuffix="%" if pct else "")
            _plot(f)


# ------------------------------------------------------------------ Impact
def impact(lang):
    _title("impact")
    st.markdown(tr(
        "- **Faster decisions.** Changes are flagged within weeks instead of months.\n"
        "- **More businesses kept.** Each extra point of renewal rate keeps about 370 businesses.\n"
        "- **Better targeting.** DED can see which sectors, areas and setup types need support.\n"
        "- **More investors.** New businesses get clear, public guidance on where demand is.",
        "- **قرارات أسرع.** تُرصد التغيرات خلال أسابيع بدلاً من أشهر.\n"
        "- **الحفاظ على منشآت أكثر.** كل نقطة إضافية في معدل التجديد تحافظ على نحو 370 منشأة.\n"
        "- **استهداف أدق.** ترى الدائرة القطاعات والمناطق وأنواع التأسيس التي تحتاج إلى دعم.\n"
        "- **مستثمرون أكثر.** تحصل المنشآت الجديدة على إرشاد عام وواضح حول أماكن الطلب."))
    ui.section(tr("KPI framework", "إطار مؤشرات الأداء"))
    if is_ar():
        rows = [
            ["معدل التجديد", "94.3% (2025)", "95.3% (2027)", "بيانات رخص الدائرة", "شهري"],
            ["منشآت محتفظ بها عبر إجراءات التجديد", "0", "+370 سنوياً", "بيانات رخص الدائرة", "شهري"],
            ["الوقت من الإنذار إلى الإجراء", "أشهر (يدوي)", "أقل من 14 يوماً", "سجل تدقيق نبض عجمان", "شهري"],
            ["التسجيلات الجديدة مقابل السيناريو ب", "−28% (النصف الأول 2026)", "العودة إلى الاتجاه بنهاية 2027",
             "بيانات الدائرة المفتوحة", "شهري"],
            ["خطأ التوقع مقابل الفعلي", "~10% سنوياً", "10% أو أقل، مع المتابعة", "اختبار نبض عجمان الرجعي", "شهري"],
            ["استجابات الدائرة المقاسة الأثر", "0", "كل استجابة خلال 6 أشهر", "سجل الاستجابة في نبض عجمان", "شهري"],
            ["قرارات تستخدم نبض عجمان", "0", "50% أو أكثر من مذكرات السياسات", "استبيان الدائرة", "ربع سنوي"],
            ["جلسات مستشار المستثمر", "0", "1,000 لكل ربع", "استخدام نبض عجمان", "ربع سنوي"],
        ]
        cols = ["المؤشر", "خط الأساس", "المستهدف", "مصدر البيانات", "التكرار"]
    else:
        rows = [
            ["Renewal rate", "94.3% (2025)", "95.3% (2027)", "DED licence data", "Monthly"],
            ["Businesses retained via renewal actions", "0", "+370 / year", "DED licence data", "Monthly"],
            ["Alert-to-action time", "Months (manual)", "< 14 days", "Nabd Ajman audit log", "Monthly"],
            ["New registrations vs scenario B", "−28% (H1 2026)", "Back to trend by end-2027", "DED open data", "Monthly"],
            ["Forecast error vs actuals", "~10% yearly", "≤ 10%, tracked", "Nabd Ajman back-test", "Monthly"],
            ["DED responses with a measured effect", "0", "Every response within 6 months", "Nabd Ajman response ledger", "Monthly"],
            ["Decisions using Nabd Ajman", "0", "≥ 50% of DED policy memos", "DED survey", "Quarterly"],
            ["Investor advisor sessions", "0", "1,000 / quarter", "Nabd Ajman usage", "Quarterly"],
        ]
        cols = ["KPI", "Baseline", "Target", "Data source", "Frequency"]
    st.dataframe(pd.DataFrame(rows, columns=cols), hide_index=True, width="stretch")
    st.caption(tr("Licence data is a signal of economic activity. It is not GDP and not FDI.",
                  "بيانات الرخص مؤشر على النشاط الاقتصادي، وليست الناتج المحلي ولا الاستثمار الأجنبي المباشر."))


# ------------------------------------------------------------------ Export
def export(lang):
    st.caption(tr(f"{be.engine_summary()}.", f"{be.engine_summary()}."))
    _title("export")
    cat = be.get_catalog()
    names = dict(zip(cat["id"], cat["name_en"]))
    if is_ar() and "name_ar" in cat:
        names.update({i: n for i, n in zip(cat["id"], cat["name_ar"]) if isinstance(n, str) and n.strip()})
    c1, c2 = st.columns([2, 1])
    ids = c1.multiselect(tr("Metrics", "المؤشرات"), list(cat["id"]),
                         default=[i for i in ("new_reg_total", "active_licences", "renewal_rate") if i in set(cat["id"])],
                         format_func=lambda i: names.get(i, i))
    groups = {"total": tr("total", "الإجمالي"), "licence_type": tr("licence type", "نوع الرخصة"),
              "activity": tr("activity", "النشاط"), "area": tr("area", "المنطقة")}
    gt = c2.selectbox(tr("Group", "التجميع"), list(groups), format_func=groups.get)
    c3, c4, c5 = st.columns(3)
    start = c3.text_input(tr("From (YYYY-MM)", "من (YYYY-MM)"), "2025-01")
    end = c4.text_input(tr("To (YYYY-MM)", "إلى (YYYY-MM)"), "2026-12")
    fmt = c5.radio(tr("Format", "الصيغة"), ["json", "csv"], horizontal=True)
    if not ids:
        st.warning(tr("Pick at least one metric.", "اختر مؤشراً واحداً على الأقل."))
        return
    prev = be.get_series(ids, None if gt == "total" else gt, start, end)
    st.markdown(tr(f"**Preview**, {len(prev):,} rows", f"**معاينة**، {count(len(prev), 'صف', 'صفوف', 'صفاً')}"))
    st.dataframe(prev.head(200), hide_index=True, width="stretch", height=260)
    st.caption(tr("Columns: **period** is the month or year; **value** is the count or percentage; "
                  "**is_partial** is true for a month that is still in progress, so its count is incomplete. "
                  "Charts and forecasts leave partial months out; keep that in mind when comparing them.",
                  "الأعمدة: **period** هو الشهر أو السنة؛ **value** هو العدد أو النسبة؛ "
                  "**is_partial** صحيح لشهر لم ينتهِ بعد، فعدده غير مكتمل. "
                  "تستبعد الرسوم والتوقعات الأشهر غير المكتملة، فانتبه لذلك عند المقارنة."))
    req = (tuple(ids), gt, start, end, fmt)
    if st.button(tr(f"Prepare {fmt.upper()} export", f"تجهيز ملف {fmt.upper()}"), type="primary"):
        # export() writes an audit-log line, so it runs only when the user asks for a file
        st.session_state.export = (req, be.export(ids, None if gt == "total" else gt, start, end, fmt))
        st.toast(tr("Export logged to the audit trail", "سُجّل التصدير في سجل التدقيق"))
    ready = st.session_state.get("export")
    if ready and ready[0] == req:
        st.download_button(tr(f"Download {fmt.upper()}", f"تنزيل {fmt.upper()}"), ready[1],
                           file_name=f"rased_export.{fmt}", mime="application/json" if fmt == "json" else "text/csv")
    url = f"/v1/indicators/data?ids={','.join(ids)}" + (f"&group={gt}" if gt != "total" else "") + f"&from={start}&to={end}"
    st.markdown(tr("**Same data via the REST API** (header `X-API-Key`):",
                   "**البيانات نفسها عبر واجهة REST البرمجية** (الترويسة `X-API-Key`):"))
    host = os.environ.get("RASED_API_URL", "https://<api-host>").rstrip("/")
    st.code(f"curl -H 'X-API-Key: <your-key>' '{host}{url}'", language="bash")
    if "<api-host>" in host:
        st.caption(tr("Replace <api-host> with the API address and <your-key> with the key issued by DED IT.",
                      "استبدل <api-host> بعنوان واجهة البرمجة و<your-key> بالمفتاح الصادر من تقنية المعلومات في الدائرة."))
    st.caption(tr("Full API docs at /docs. Totals and averages only; groups with fewer than 5 records are hidden.",
                  "التوثيق الكامل في ‎/docs. مجاميع ومتوسطات فقط؛ تُخفى الفئات التي تقل سجلاتها عن 5."))


PAGES = {"overview": overview, "alerts": alerts, "outlook": outlook, "actions": actions, "responses": responses,
         "sectors": sectors,
         "drivers": drivers, "impact": impact, "export": export}


def render(page: str, lang: str):
    PAGES[page](lang)
