# -*- coding: utf-8 -*-
"""
Streamlit-Oberfläche: Deponiesickerwasser-Simulation
Verfahren: NF, FCDI, ADS und kombinierte Konzepte

Rechenkern: simulation.py
"""

import hmac
import os
from html import escape

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

import simulation as sim


# =========================================================
# 1. SEITENEINSTELLUNGEN
# =========================================================

st.set_page_config(
    page_title="Deponiesickerwasser-Simulation: NF, FCDI & ADS",
    page_icon="♻️",
    layout="wide",
)


# =========================================================
# 2. PASSWORTSCHUTZ
# =========================================================

def hole_passwort():
    try:
        pw = st.secrets["password"]
        if pw is not None and str(pw) != "":
            return str(pw)
    except Exception:
        pass
    env_pw = os.environ.get("APP_PASSWORD")
    return env_pw if env_pw else None


def check_password():
    """True, wenn das Passwort korrekt eingegeben wurde."""
    if st.session_state.get("password_correct", False):
        return True

    soll = hole_passwort()
    st.subheader("🔒 Passwortgeschützter Bereich")

    if not soll:
        st.error(
            "Es ist kein Passwort konfiguriert. Bitte `password` in "
            "`.streamlit/secrets.toml` (bzw. in den Secrets der Hosting-Plattform) "
            "oder die Umgebungsvariable `APP_PASSWORD` setzen."
        )
        return False

    with st.form("login_form", clear_on_submit=False):
        pwd = st.text_input(
            "Bitte gib das Passwort ein, um die Simulation zu starten:",
            type="password",
        )
        submitted = st.form_submit_button("Anmelden")

    if submitted:
        if hmac.compare_digest(pwd.encode("utf-8"), soll.encode("utf-8")):
            st.session_state["password_correct"] = True
            st.rerun()
        else:
            st.error("Falsches Passwort!")

    return False


if not check_password():
    st.stop()


# =========================================================
# 3. HILFSFUNKTIONEN
# =========================================================

def fmt_de(wert, stellen=1):
    """Deutsche Zahlenformatierung."""
    if wert is None:
        return "–"

    try:
        wert = float(wert)
    except (TypeError, ValueError):
        return "–"

    if not np.isfinite(wert):
        return "–"

    text = f"{wert:,.{stellen}f}"
    return (
        text
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def sichere_kennzahl(kenn, schluessel, standard=0.0):
    """Liest eine Kennzahl sicher aus dem Ergebnis-Dictionary."""
    try:
        if not isinstance(kenn, dict):
            return standard
        wert = float(kenn.get(schluessel, standard))
        return wert if np.isfinite(wert) else standard
    except (TypeError, ValueError):
        return standard


# =========================================================
# 4. KONZEPTBEZEICHNUNGEN
# =========================================================

KONZEPT_LABELS = {
    "ads": "Adsorption (ADS)",
    "fcdi_ads": "FCDI + ADS",
    "nf_ads": "NF + ADS",
    "nf_fcdi": "NF + FCDI",
    "nf_fcdi_ads": "NF + FCDI + ADS",
}


# =========================================================
# 5. PROZESSFLIESSBILD
# =========================================================

def build_deponie_svg(konzept, kenn):
    parts = []

    q_feed = sichere_kennzahl(kenn, "q_feed")
    q_prod = sichere_kennzahl(kenn, "q_prod")
    q_ads = sichere_kennzahl(kenn, "q_ads")
    q_nf_perm = sichere_kennzahl(kenn, "q_nf_perm")
    q_fcdi_dil = sichere_kennzahl(kenn, "q_fcdi_dil")
    q_fcdi_konz = sichere_kennzahl(kenn, "q_fcdi_konz")

    def text(x, y, label, cls="label", anchor="middle"):
        return (
            f'<text x="{x}" y="{y}" class="{cls}" '
            f'text-anchor="{anchor}">{escape(str(label))}</text>'
        )

    def line(points, arrow=False):
        coords = " ".join(f"{x},{y}" for x, y in points)
        marker = ' marker-end="url(#arrow)"' if arrow else ""
        return f'<polyline points="{coords}" class="pipe"{marker}/>'

    def box(x, y, w, h, label, sub=None):
        sub_html = ""
        if sub is not None:
            sub_html = (
                f'<text x="{x + w / 2}" '
                f'y="{y + h / 2 + 18}" '
                f'class="subtitle" text-anchor="middle">'
                f'{escape(str(sub))}</text>'
            )

        y_main = y + h / 2 + (1 if sub is not None else 5)

        return f"""
        <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5"/>
        <text x="{x + w / 2}" y="{y_main}"
              class="box-label" text-anchor="middle">
              {escape(str(label))}
        </text>
        {sub_html}
        """

    def junction(x, y):
        return f'<circle cx="{x}" cy="{y}" r="3.5" class="junction"/>'

    parts.append("""
    <svg xmlns="http://www.w3.org/2000/svg"
         width="100%"
         viewBox="0 0 1280 310"
         preserveAspectRatio="xMidYMid meet"
         role="img">

      <defs>
        <marker id="arrow"
                markerWidth="8"
                markerHeight="8"
                refX="7"
                refY="4"
                orient="auto"
                markerUnits="userSpaceOnUse">
          <path d="M0,0 L8,4 L0,8 Z" class="arrowhead"/>
        </marker>
      </defs>

      <style>
        text {
            font-family: Arial, sans-serif;
            font-size: 13px;
            fill: #000;
        }

        .subtitle {
            font-size: 11px;
            fill: #444;
        }

        .box-label {
            font-size: 14px;
            font-weight: bold;
        }

        .label {
            font-size: 11px;
            fill: #222;
        }

        .pipe {
            fill: none;
            stroke: #000;
            stroke-width: 1.8;
            stroke-linecap: round;
            stroke-linejoin: round;
        }

        .arrowhead {
            fill: #000;
            stroke: none;
        }

        rect {
            fill: #fff;
            stroke: #000;
            stroke-width: 1.8;
        }

        .junction {
            fill: #000;
            stroke: none;
        }
      </style>
    """)

    # -----------------------------------------------------
    # Zulauf
    # -----------------------------------------------------
    parts.append(text(15, 92, "Deponie-", anchor="start"))
    parts.append(text(15, 109, "sickerwasser", anchor="start"))
    parts.append(text(15, 127, f"Q = {q_feed:.1f} m³/h", "label", "start"))

    # -----------------------------------------------------
    # Konzept 1: ADS
    # -----------------------------------------------------
    if konzept == "ads":
        parts.append(text(435, 55, "Direkte Adsorption (GAK / AK)", "subtitle"))
        parts.append(line([(115, 105), (360, 105)], True))
        parts.append(box(360, 70, 150, 70, "ADS / GAK", f"Q = {q_ads:.1f} m³/h"))
        parts.append(line([(510, 105), (790, 105)], True))

        parts.append(text(805, 98, "Behandeltes", anchor="start"))
        parts.append(text(805, 115, "Wasser", anchor="start"))
        parts.append(text(805, 132, f"Q = {q_prod:.1f} m³/h", "label", "start"))

    # -----------------------------------------------------
    # Konzept 2: FCDI + ADS
    # -----------------------------------------------------
    elif konzept == "fcdi_ads":
        parts.append(text(385, 55, "FCDI", "subtitle"))
        parts.append(text(715, 160, "Konzentrat-ADS", "subtitle"))

        parts.append(line([(115, 105), (310, 105)], True))
        parts.append(box(310, 70, 150, 70, "FCDI"))

        # Diluat
        parts.append(line([(460, 90), (860, 90)], True))
        parts.append(text(620, 81, f"Diluat ({q_fcdi_dil:.1f} m³/h)"))

        # Konzentrat
        parts.append(
            line([(460, 125), (535, 125), (535, 210), (640, 210)], True)
        )
        parts.append(
            text(545, 200, f"Konz. ({q_fcdi_konz:.1f} m³/h)", "label", "start")
        )

        parts.append(box(640, 175, 150, 70, "ADS / GAK", f"Q = {q_ads:.1f} m³/h"))

        parts.append(line([(790, 210), (860, 210), (860, 90)], True))
        parts.append(junction(860, 90))
        parts.append(line([(860, 90), (940, 90)], True))

        parts.append(text(955, 84, "Gesamtprodukt", anchor="start"))
        parts.append(text(955, 102, f"Q = {q_prod:.1f} m³/h", "label", "start"))

    # -----------------------------------------------------
    # Konzept 3: NF + ADS
    # -----------------------------------------------------
    elif konzept == "nf_ads":
        q_nf_konz = max(0.0, q_feed - q_nf_perm)

        parts.append(text(385, 55, "Nanofiltration", "subtitle"))
        parts.append(text(715, 162, "Konzentrat-ADS", "subtitle"))

        parts.append(line([(115, 105), (310, 105)], True))
        parts.append(box(310, 70, 150, 70, "NF", "Modul B"))

        # Permeat
        parts.append(line([(460, 90), (860, 90)], True))
        parts.append(text(620, 81, f"Permeat ({q_nf_perm:.1f} m³/h)"))

        # Konzentrat
        parts.append(
            line([(460, 125), (535, 125), (535, 210), (640, 210)], True)
        )
        parts.append(
            text(545, 200, f"Konz. ({q_nf_konz:.1f} m³/h)", "label", "start")
        )

        parts.append(box(640, 175, 150, 70, "ADS / GAK", f"Q = {q_ads:.1f} m³/h"))

        parts.append(line([(790, 210), (860, 210), (860, 90)], True))
        parts.append(junction(860, 90))
        parts.append(line([(860, 90), (940, 90)], True))

        parts.append(text(955, 84, "Gesamtprodukt", anchor="start"))
        parts.append(text(955, 102, f"Q = {q_prod:.1f} m³/h", "label", "start"))

    # -----------------------------------------------------
    # Konzept 4: NF + FCDI
    # -----------------------------------------------------
    elif konzept == "nf_fcdi":
        parts.append(text(325, 55, "Nanofiltration", "subtitle"))
        parts.append(text(625, 162, "FCDI (Konz.-Aufarbeitung)", "subtitle"))

        parts.append(line([(115, 105), (250, 105)], True))
        parts.append(box(250, 70, 150, 70, "NF", "Modul B"))

        # NF-Permeat
        parts.append(line([(400, 90), (850, 90)], True))
        parts.append(text(590, 81, f"NF-Permeat ({q_nf_perm:.1f} m³/h)"))

        # NF-Konzentrat
        parts.append(
            line([(400, 125), (465, 125), (465, 210), (550, 210)], True)
        )
        parts.append(box(550, 175, 150, 70, "FCDI"))

        # FCDI-Diluat
        parts.append(line([(700, 200), (850, 200), (850, 90)], True))
        parts.append(junction(850, 90))
        parts.append(text(775, 191, f"Diluat ({q_fcdi_dil:.1f} m³/h)"))

        # FCDI-Konzentrat
        parts.append(line([(700, 225), (850, 225)], True))
        parts.append(
            text(865, 229, f"FCDI-Konzentrat ({q_fcdi_konz:.1f} m³/h)", "label", "start")
        )

        parts.append(line([(850, 90), (930, 90)], True))
        parts.append(text(945, 84, "Gesamtprodukt", anchor="start"))
        parts.append(text(945, 102, f"Q = {q_prod:.1f} m³/h", "label", "start"))

    # -----------------------------------------------------
    # Konzept 5: NF + FCDI + ADS
    # -----------------------------------------------------
    elif konzept == "nf_fcdi_ads":
        parts.append(text(285, 55, "Nanofiltration", "subtitle"))
        parts.append(text(565, 162, "FCDI", "subtitle"))
        parts.append(text(835, 162, "ADS / GAK", "subtitle"))

        parts.append(line([(115, 105), (210, 105)], True))
        parts.append(box(210, 70, 150, 70, "NF", "Modul B"))

        # NF-Permeat
        parts.append(line([(360, 90), (1010, 90)], True))
        parts.append(text(540, 81, f"NF-Permeat ({q_nf_perm:.1f} m³/h)"))

        # NF-Konzentrat zur FCDI
        parts.append(
            line([(360, 125), (420, 125), (420, 210), (490, 210)], True)
        )
        parts.append(box(490, 175, 150, 70, "FCDI"))

        # FCDI-Diluat
        parts.append(line([(640, 195), (710, 195), (710, 90)], True))
        parts.append(junction(710, 90))
        parts.append(text(675, 186, f"Diluat ({q_fcdi_dil:.1f} m³/h)"))

        # FCDI-Konzentrat zur ADS
        parts.append(line([(640, 225), (760, 225)], True))
        parts.append(box(760, 175, 150, 70, "ADS / GAK", f"Q = {q_ads:.1f} m³/h"))

        # ADS-Ablauf
        parts.append(line([(910, 210), (1010, 210), (1010, 90)], True))
        parts.append(junction(1010, 90))
        parts.append(line([(1010, 90), (1075, 90)], True))

        parts.append(text(1090, 84, "Gesamtprodukt", anchor="start"))
        parts.append(text(1090, 102, f"Q = {q_prod:.1f} m³/h", "label", "start"))

    else:
        parts.append(text(640, 150, "Unbekanntes Verfahrenskonzept"))

    parts.append("</svg>")
    return "".join(parts)


# =========================================================
# 6. TITEL UND BEDIENUNG
# =========================================================

st.title("♻️ Behandlung von Deponiesickerwasser: NF, FCDI & Adsorption")

with st.expander("💡 Bedienung & Modellübersicht", expanded=False):
    st.markdown("""
    Übertragenes Simulationsmodell für Deponiesickerwasser auf Basis
    der Excel-Auswertungen.

    **Verfahren:**
    - Nanofiltration (NF)
    - Flow-Electrode Capacitive Deionization (FCDI)
    - Aktivkohleadsorption (ADS / GAK)
    - Kombinationen der drei Verfahren

    **Zielwerte:**
    - PFAS-20 ≤ 1.000 ng/L
    - PFAS-4 ≤ 300 ng/L
    - CSB ≤ 300 mg/L

    **Registerkarten:**
    - Einzelkonzept
    - Konzeptvergleich
    - Freundlich-Isothermen
    """)


# =========================================================
# 7. SIDEBAR: VERFAHRENSAUSWAHL
# =========================================================

st.sidebar.header("⚙️ Verfahrensauswahl")

konzept = st.sidebar.radio(
    "Konzept (Einzelansicht)",
    list(KONZEPT_LABELS.keys()),
    index=2,
    format_func=lambda k: KONZEPT_LABELS[k],
)


# =========================================================
# 8. SIDEBAR: MENGENSTRÖME UND ENERGIE
# =========================================================

with st.sidebar.expander("🔀 Mengenströme & Energie", expanded=True):
    q_feed = st.slider("Zulaufvolumenstrom Q_Feed (m³/h)", 1.0, 100.0, 10.0, 1.0)
    nf_ausbeute = st.slider("NF-Ausbeute Y_NF", 0.20, 0.90, 0.50, 0.05)
    fcdi_ausbeute = st.slider("FCDI-Ausbeute Y_FCDI", 0.20, 0.90, 0.50, 0.05)
    nf_sec = st.number_input("Spez. Energie NF (kWh/m³ Permeat)", 0.0, 10.0, 0.4074, 0.05)
    fcdi_sec = st.number_input("Spez. Energie FCDI (kWh/m³ Diluat)", 0.0, 20.0, 2.542, 0.1)


# =========================================================
# 9. SIDEBAR: RÜCKHALTE UND AKTIVKOHLE
# =========================================================

with st.sidebar.expander("🧪 Rückhalte & Aktivkohle (ADS)", expanded=False):
    nf_ret_pfas20 = st.slider("NF-Rückhalt PFAS-20 (%)", 0.0, 100.0, 99.94, 0.05)
    nf_ret_csb = st.slider("NF-Rückhalt CSB (%)", 0.0, 100.0, 96.80, 0.5)
    fcdi_ret_pfas20 = st.slider("FCDI-Rückhalt PFAS-20 (%)", 0.0, 100.0, 92.27, 0.5)
    fcdi_ret_csb = st.slider("FCDI-Rückhalt CSB (%)", 0.0, 100.0, 9.47, 0.5)
    ads_ret_pfas20 = st.slider("ADS-Rückhalt PFAS-20 (%)", 0.0, 100.0, 96.89, 0.5)
    ads_ret_csb = st.slider("ADS-Rückhalt CSB (%)", 0.0, 100.0, 50.0, 5.0)
    csb_qe = st.number_input("CSB-Beladung Q_e (mg/g)", 10.0, 1000.0, 345.0, 10.0)


# =========================================================
# 10. SIDEBAR: KOSTEN
# =========================================================

with st.sidebar.expander("💶 Kostenannahmen", expanded=False):
    strompreis = st.number_input("Strompreis (€/kWh)", 0.05, 1.00, 0.18, 0.01)
    gak_preis = st.number_input("GAK-/AK-Preis (€/kg)", 0.20, 15.00, 2.00, 0.10)


# =========================================================
# 11 & 14. PLATZHALTER FÜR REIHENFOLGE: ERST FLIESSBILD, DANN EINGABE
# =========================================================

svg_placeholder = st.empty()
feed_placeholder = st.empty()


# =========================================================
# 11. ZULAUFKONZENTRATIONEN (IM UNTEREN CONTAINER GERENDERT)
# =========================================================

with feed_placeholder.container():
    st.header("🧪 Zulaufkonzentrationen (Deponiesickerwasser)")

    if "dep_feed" not in st.session_state:
        st.session_state.dep_feed = dict(sim.DEFAULT_FEED)

    c1, c2, c3, c4, c5 = st.columns(5)

    with c1:
        pfas_20 = st.number_input(
            "PFAS-20 (ng/L)",
            min_value=0.0,
            value=float(st.session_state.dep_feed.get("pfas_20", 0.0)),
            step=500.0,
            key="input_pfas_20",
        )

    with c2:
        pfas_4 = st.number_input(
            "PFAS-4 (ng/L)",
            min_value=0.0,
            value=float(st.session_state.dep_feed.get("pfas_4", 0.0)),
            step=100.0,
            key="input_pfas_4",
        )

    with c3:
        pfas_kurz = st.number_input(
            "PFAS kurzk. (ng/L)",
            min_value=0.0,
            value=float(st.session_state.dep_feed.get("pfas_kurz", 0.0)),
            step=500.0,
            key="input_pfas_kurz",
        )

    with c4:
        pfas_lang = st.number_input(
            "PFAS langk. (ng/L)",
            min_value=0.0,
            value=float(st.session_state.dep_feed.get("pfas_lang", 0.0)),
            step=100.0,
            key="input_pfas_lang",
        )

    with c5:
        csb = st.number_input(
            "CSB (mg/L)",
            min_value=0.0,
            value=float(st.session_state.dep_feed.get("csb", 0.0)),
            step=25.0,
            key="input_csb",
        )

    st.session_state.dep_feed = {
        "pfas_20": pfas_20,
        "pfas_4": pfas_4,
        "pfas_kurz": pfas_kurz,
        "pfas_lang": pfas_lang,
        "csb": csb,
    }


# =========================================================
# 12. SIMULATIONSPARAMETER ERSTELLEN
# =========================================================

p_basis = sim.standard_parameter()

p_basis.update({
    "q_feed": q_feed,
    "feed": dict(st.session_state.dep_feed),
    "nf_ausbeute": nf_ausbeute,
    "fcdi_ausbeute": fcdi_ausbeute,
    "nf_sec_kwh_m3_perm": nf_sec,
    "fcdi_sec_kwh_m3_dil": fcdi_sec,
    "nf_ret_pfas20": nf_ret_pfas20,
    "nf_ret_csb": nf_ret_csb,
    "fcdi_ret_pfas20": fcdi_ret_pfas20,
    "fcdi_ret_csb": fcdi_ret_csb,
    "ads_ret_pfas20": ads_ret_pfas20,
    "ads_ret_csb": ads_ret_csb,
    "csb_qe_mg_g": csb_qe,
    "strompreis_eur_kwh": strompreis,
    "gak_preis_eur_kg": gak_preis,
})


# =========================================================
# 13. SIMULATION FÜR DAS AUSGEWÄHLTE KONZEPT
# =========================================================

p_ein = {
    **p_basis,
    "konzept": konzept,
}

try:
    out = sim.simuliere(p_ein)
    df_res = out["df"]
    kenn = out["kenn"]
except Exception as e:
    st.error(f"Fehler bei der Simulation: {e}")
    st.stop()


# =========================================================
# 14. PROZESSFLIESSBILD OBEN IN DEN PLATZHALTER SCHREIBEN
# =========================================================

with svg_placeholder.container():
    st.subheader("🗺️ Anlagen-Prozessfließbild")

    svg_deponie = build_deponie_svg(konzept, kenn)

    html_deponie = f"""
    <div style="
        background: #ffffff;
        padding: 16px;
        border-radius: 8px;
        border: 1px solid #000000;
        width: 100%;
        box-sizing: border-box;
        overflow-x: auto;
    ">
        <div style="
            min-width: 820px;
            max-width: 1280px;
            margin: 0 auto;
        ">
            {svg_deponie}
        </div>
    </div>
    """

    components.html(
        html_deponie,
        height=340,
        scrolling=False,
    )

    st.divider()

# =========================================================
# 15. REGISTERKARTEN
# =========================================================

tab_ein, tab_vgl, tab_ads = st.tabs([
    "📌 Einzelkonzept",
    "⚖️ Konzeptvergleich",
    "📉 Freundlich-Isothermen",
])


# =========================================================
# 16. TAB: EINZELKONZEPT
# =========================================================

with tab_ein:
    st.subheader(f"🎯 Zielwerte & Kennzahlen: {KONZEPT_LABELS[konzept]}")

    m1, m2, m3, m4, m5 = st.columns(5)

    pfas20_end = sichere_kennzahl(kenn, "pfas20_end")
    pfas4_end = sichere_kennzahl(kenn, "pfas4_end")
    csb_end = sichere_kennzahl(kenn, "csb_end")

    m1.metric(
        "PFAS-20 Endwasser",
        f"{fmt_de(pfas20_end, 1)} ng/L",
        delta="≤ 1.000 ng/L" if pfas20_end <= 1000 else "> 1.000 ng/L",
        delta_color="normal" if pfas20_end <= 1000 else "inverse",
    )

    m2.metric(
        "PFAS-4 Endwasser",
        f"{fmt_de(pfas4_end, 1)} ng/L",
        delta="≤ 300 ng/L" if pfas4_end <= 300 else "> 300 ng/L",
        delta_color="normal" if pfas4_end <= 300 else "inverse",
    )

    m3.metric(
        "CSB Endwasser",
        f"{fmt_de(csb_end, 1)} mg/L",
        delta="≤ 300 mg/L" if csb_end <= 300 else "> 300 mg/L",
        delta_color="normal" if csb_end <= 300 else "inverse",
    )

    m4.metric(
        "Spez. Energie",
        f"{fmt_de(sichere_kennzahl(kenn, 'spez_energie_kwh_m3'), 3)} kWh/m³",
    )

    m5.metric(
        "Gesamtkosten",
        f"{fmt_de(sichere_kennzahl(kenn, 'kosten_gesamt_m3'), 2)} €/m³",
    )

    st.subheader("Stoffbilanz und Simulationsergebnisse")

    if isinstance(df_res, pd.DataFrame) and not df_res.empty:
        num_cols = df_res.select_dtypes(include=[np.number]).columns
        df_anzeige = df_res.copy()
        df_anzeige[num_cols] = df_anzeige[num_cols].round(2)

        st.dataframe(
            df_anzeige,
            use_container_width=True,
            hide_index=True,
        )
    else:
        df_res = pd.DataFrame()
        st.info("Keine tabellarischen Simulationsergebnisse vorhanden.")

    # -----------------------------------------------------
    # Konzentrationsdiagramm
    # -----------------------------------------------------
    st.subheader("Konzentrationsvergleich")

    erforderliche_spalten = {"Einheit", "Parameter", "Feed", "Endwasser"}
    if not df_res.empty and erforderliche_spalten.issubset(df_res.columns):
        pfas_df = df_res[df_res["Einheit"] == "ng/L"].copy()
    else:
        pfas_df = pd.DataFrame()

    if not pfas_df.empty:
        # Log-Skala mag keine 0-Werte; daher Mindestwert > 0 für Darstellung setzen
        feed_plot = np.clip(
            pd.to_numeric(pfas_df["Feed"], errors="coerce").fillna(0.0),
            1e-2,
            None,
        )
        end_plot = np.clip(
            pd.to_numeric(pfas_df["Endwasser"], errors="coerce").fillna(0.0),
            1e-2,
            None,
        )

        fig = go.Figure()

        fig.add_trace(
            go.Bar(
                x=pfas_df["Parameter"],
                y=feed_plot,
                name="Feed",
                customdata=pfas_df["Feed"],
                hovertemplate="%{x}<br>Feed: %{customdata:.2f} ng/L<extra></extra>",
            )
        )

        fig.add_trace(
            go.Bar(
                x=pfas_df["Parameter"],
                y=end_plot,
                name="Endwasser",
                customdata=pfas_df["Endwasser"],
                hovertemplate="%{x}<br>Endwasser: %{customdata:.2f} ng/L<extra></extra>",
            )
        )

        fig.update_layout(
            barmode="group",
            yaxis_type="log",
            yaxis_title="Konzentration [ng/L, log]",
            xaxis_title="Parameter",
            height=420,
            legend_title="Strom",
        )

        st.plotly_chart(
            fig,
            use_container_width=True,
        )
    else:
        st.info("Keine PFAS-Daten für das Diagramm vorhanden.")

    # -----------------------------------------------------
    # CSV-Export
    # -----------------------------------------------------
    if not df_res.empty:
        csv = df_res.to_csv(
            index=False,
            sep=";",
            decimal=",",
        ).encode("utf-8-sig")

        st.download_button(
            "Ergebnisse als CSV herunterladen",
            data=csv,
            file_name="deponie_simulation.csv",
            mime="text/csv",
        )


# =========================================================
# 17. TAB: KONZEPTVERGLEICH
# =========================================================

with tab_vgl:
    st.subheader("⚖️ Vergleich aller fünf Verfahrenskonzepte")

    vgl_rows = []

    for key, title in KONZEPT_LABELS.items():
        p_k = {
            **p_basis,
            "konzept": key,
        }

        try:
            k_res = sim.simuliere(p_k)["kenn"]

            vgl_rows.append({
                "Konzept": title,
                "PFAS-20 [ng/L]": round(sichere_kennzahl(k_res, "pfas20_end"), 1),
                "PFAS-4 [ng/L]": round(sichere_kennzahl(k_res, "pfas4_end"), 1),
                "CSB [mg/L]": round(sichere_kennzahl(k_res, "csb_end"), 1),
                "Energie [kWh/m³]": round(sichere_kennzahl(k_res, "spez_energie_kwh_m3"), 3),
                "AK-Verbrauch [t/a]": round(sichere_kennzahl(k_res, "ak_gesamt_t_a"), 1),
                "Kosten [€/m³]": round(sichere_kennzahl(k_res, "kosten_gesamt_m3"), 2),
            })

        except Exception as e:
            st.warning(f"Das Konzept {title} konnte nicht berechnet werden: {e}")

    if vgl_rows:
        df_vgl = pd.DataFrame(vgl_rows)

        st.dataframe(
            df_vgl,
            use_container_width=True,
            hide_index=True,
        )

        st.download_button(
            "Konzeptvergleich als CSV herunterladen",
            data=df_vgl.to_csv(
                index=False,
                sep=";",
                decimal=",",
            ).encode("utf-8-sig"),
            file_name="deponie_konzeptvergleich.csv",
            mime="text/csv",
        )


# =========================================================
# 18. TAB: FREUNDLICH-ISOTHERMEN
# =========================================================

with tab_ads:
    st.subheader("📉 Freundlich-Adsorptionsmodell (PFAS)")

    ce_wert = st.slider(
        "Gleichgewichtskonzentration Ce (ng/L)",
        min_value=100.0,
        max_value=5000.0,
        value=1000.0,
        step=100.0,
    )

    try:
        df_freundlich = sim.berechne_freundlich_tabelle(ce_wert)

        if isinstance(df_freundlich, pd.DataFrame) and not df_freundlich.empty:
            num_cols_f = df_freundlich.select_dtypes(include=[np.number]).columns
            df_f_anzeige = df_freundlich.copy()
            df_f_anzeige[num_cols_f] = df_f_anzeige[num_cols_f].round(2)

            st.dataframe(
                df_f_anzeige,
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("Keine Daten für die Freundlich-Isothermen vorhanden.")

    except Exception as e:
        st.error(f"Fehler bei der Berechnung der Freundlich-Isothermen: {e}")


# =========================================================
# ENDE DER ANWENDUNG
# =========================================================
