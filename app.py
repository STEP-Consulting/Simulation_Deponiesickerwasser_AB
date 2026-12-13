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

import simulation as sim


# =========================================================
# 1. SEITENEINSTELLUNGEN
# =========================================================

st.set_page_config(
    page_title="AIX-DEZI · Deponiesickerwasser",
    page_icon="♻️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&display=swap');

    :root {
        --primary: #176B87;
        --primary-light: #E8F3F7;
        --accent: #38A3A5;
        --background: #FFFFFF;
        --surface: #FFFFFF;
        --border: #E2E9ED;
        --text: #20313B;
        --muted: #71818A;
    }

    html, body, [class*="css"] {
        font-family: 'DM Sans', sans-serif;
    }

    .stApp {
        background: var(--background);
        color: var(--text);
    }

    .block-container {
        max-width: 1500px;
        padding-top: 3rem;
        padding-bottom: 3rem;
    }

.page-header {padding:16px 22px;background:linear-gradient(110deg,#eaf6f6,#f3f8fc);
            color:#345365;border-radius:12px;margin-bottom:6px}
.page-header h1 {color:#153b50;font-size:1.9rem;letter-spacing:-.03em;padding:4px 0}
.page-header small {color:#146e71;letter-spacing:.11em;font-weight:700}


    @media (max-width: 768px) {
        .block-container {
            padding-top: 3rem;
        }

        .page-header {
            padding: 19px;
        }

        .page-header h1 {
            font-size: 1.6rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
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
    st.subheader("Passwortgeschützter Bereich")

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

def build_deponie_svg(konzept, ergebnis):
    """Produktströme oben zusammenführen, Konzentrate nach unten führen."""
    daten = ergebnis["stroeme"]
    stufen = ergebnis["stufen"]
    teile = []
    dunkel = "#142939"

    def text(x, y, wert, groesse=16, gewicht=400, anker="start", farbe=dunkel):
        teile.append(f'<text x="{x}" y="{y + groesse * 0.34}" font-size="{groesse}" '
                     f'font-weight="{gewicht}" text-anchor="{anker}" fill="{farbe}">'
                     f'{escape(str(wert))}</text>')

    def strom(x, y, titel):
        text(x, y, titel, 19, 700)
        for i, (name, wert, einheit) in enumerate(zip(
            ("Volumenstrom", "PFAS-20", "PFAS-4", "CSB"), daten[titel],
            ("m³/h", "ng/L", "ng/L", "mg/L")
        )):
            if not np.isfinite(wert):
                continue
            zeile = y + 28 + 24*i
            zahl = "< 0,01" if 0 < wert < 0.005 else fmt_de(wert, 2)
            if len(zahl) > 11:
                zahl = f"{wert:.2e}".replace(".", ",")
            text(x, zeile, name, 16, farbe="#536877")
            text(x+183, zeile, zahl, 16 if len(zahl) <= 9 else 14, 600, "end")
            text(x+191, zeile, einheit, 16, farbe="#536877")

    def stufe(x, y, name):
        beschreibung = {"NF": "Nanofiltration", "FCDI": "Kapazitive Entsalzung",
                        "ADS": "Aktivkohleadsorption"}[name]
        zulauf, ablauf, _ = stufen[name]
        info = "Ausbeute " + fmt_de(100 * ablauf.q / zulauf.q, 0) + " %"
        teile.append(f'<rect x="{x-80}" y="{y-45}" width="160" height="90" rx="8" '
                     'fill="white" stroke="#151d22" stroke-width="1.8"/>')
        text(x, y-20, name, 22, 700, "middle")
        text(x, y+4, beschreibung, 15, 400, "middle")
        text(x, y+26, info, 15, 400, "middle")

    def leitung(pfad):
        teile.append(f'<path d="{pfad}" fill="none" stroke="{dunkel}" stroke-width="2"/>')

    def pfeil(x, y, oben=False):
        spitze = "l-5 11 h10 Z" if oben else "l-10 -4 v8 Z"
        teile.append(f'<path d="M{x} {y} {spitze}"/>')

    def knoten(x, y):
        teile.append(f'<circle cx="{x}" cy="{y}" r="5"/>')

    def einmischen(x, y, ende):
        leitung(f"M{x} {y} H{ende-16} Q{ende} {y} {ende} {y-16} V164")
        pfeil(ende, 179, oben=True)
        knoten(ende, 164)

    strom(16, 114, "Zulauf")
    strom(1260, 114, "Endwasser")
    if len(stufen) == 1:
        leitung("M265 164 H670")
        pfeil(670, 164)
        stufe(750, 164, "ADS")
        leitung("M830 164 H1244")
        hoehe = 255
    else:
        erste, zweite = list(stufen)[:2]
        leitung("M265 164 H296")
        pfeil(296, 164)
        stufe(376, 164, erste)
        leitung("M456 164 H1244")
        strom(510, 30, "NF-Permeat" if erste == "NF" else "FCDI-Diluat")
        leitung("M376 209 V344 Q376 360 392 360 H680")
        pfeil(680, 360)
        strom(410, 229, erste + "-Konzentrat")
        stufe(760, 360, zweite)
        strom(873, 222, "FCDI-Diluat" if zweite == "FCDI" else "ADS-Ablauf")
        einmischen(840, 360, 1135)
        hoehe = 433
        if zweite == "FCDI":
            if "ADS" in stufen:
                leitung("M760 405 V518 Q760 534 776 534 H790")
                pfeil(790, 534)
                strom(493, 457, "FCDI-Konzentrat")
                stufe(870, 534, "ADS")
                strom(963, 395, "ADS-Ablauf")
                einmischen(950, 534, 1210)
                hoehe = 600
            else:
                leitung("M760 405 V442 Q760 458 776 458 H1244")
                pfeil(1244, 458)
                strom(1260, 444, "FCDI-Konzentrat")
                hoehe = 505

    pfeil(1244, 164)
    oben = 70 if len(stufen) == 1 else 0
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {oben} 1510 {hoehe-oben}" '
            f'role="img" aria-label="Prozessfließbild {escape(KONZEPT_LABELS[konzept])}" '
            f'font-family="Segoe UI, Arial, sans-serif" fill="{dunkel}">'
            f'<rect width="1510" height="{hoehe}" fill="white"/>' + "".join(teile) + "</svg>")


def stufenvergleich(titel, ergebnis, strompreis):
    """Stufenausgänge und gemischtes Endwasser mit identischen Spalten."""
    k = ergebnis["kenn"]
    stroeme = ergebnis["stroeme"]

    def zeile(name, zulauf, ablauf, sec, ak, kosten):
        def rueckhalt(vor, nach):
            return 100 * (1 - nach / vor) if vor > 0 else np.nan

        return {
            "Konzept": titel, "Stufe": name, "SEC [kWh/m³]": sec,
            "Rückhalt PFAS-20 [%]": rueckhalt(zulauf.pfas20, ablauf.pfas20),
            "Rückhalt PFAS-4 [%]": rueckhalt(zulauf.pfas4, ablauf.pfas4),
            "Rückhalt CSB [%]": rueckhalt(zulauf.csb, ablauf.csb),
            "Ausbeute [%]": 100 * ablauf.q / zulauf.q,
            "PFAS-20 [ng/L]": ablauf.pfas20, "PFAS-4 [ng/L]": ablauf.pfas4,
            "CSB [mg/L]": ablauf.csb, "AK-Verbrauch [t/a]": ak, "Kosten [€/m³]": kosten,
        }

    zeilen = []
    for name, (zulauf, ablauf, sec) in ergebnis["stufen"].items():
        ak = k["ak_gesamt_t_a"] if name == "ADS" else 0.0
        kosten = (k["kosten_ak_m3"] * k["q_feed"] / ablauf.q
                  if name == "ADS" else sec * strompreis)
        zeilen.append(zeile(name, zulauf, ablauf, sec, ak, kosten))
    zeilen.append(zeile("Gesamt", stroeme["Zulauf"], stroeme["Endwasser"],
                        k["spez_energie_kwh_m3"], k["ak_gesamt_t_a"], k["kosten_gesamt_m3"]))
    return zeilen


# =========================================================
# 6. TITEL UND BEDIENUNG
# =========================================================

st.markdown(
    """
    <div class="page-header">
        <small>AIX-DEZI &nbsp; / &nbsp; STEP CONSULTING</small>
        <h1>Behandlung von Deponiesickerwasser</h1>
        Vergleich von fünf Verfahrenskonzepten mit Nanofiltration (NF), kapazitiver Deionisation (FCDI) und Aktivkohleadsorption (ADS)
    </div>
    """,
    unsafe_allow_html=True,
)


with st.expander("Bedienung & Modellübersicht", expanded=False):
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

st.sidebar.header("Verfahrensauswahl")

konzept = st.sidebar.radio(
    "Konzept (Einzelansicht)",
    list(KONZEPT_LABELS.keys()),
    index=2,
    format_func=lambda k: KONZEPT_LABELS[k],
)


# =========================================================
# 8. SIDEBAR: MENGENSTRÖME UND ENERGIE
# =========================================================

with st.sidebar.expander("Mengenströme & Energie", expanded=True):
    q_feed = st.slider("Zulaufvolumenstrom Q_Feed (m³/h)", 1.0, 100.0, 10.0, 1.0)
    nf_ausbeute = st.slider("NF-Ausbeute Y_NF", 0.20, 0.90, 0.50, 0.05)
    fcdi_ausbeute = st.slider("FCDI-Ausbeute Y_FCDI", 0.20, 0.90, 0.50, 0.05)
    nf_sec = st.number_input("Spez. Energie NF (kWh/m³ Permeat)", 0.0, 10.0, 0.4074, 0.05)
    fcdi_sec = st.number_input("Spez. Energie FCDI (kWh/m³ Diluat)", 0.0, 20.0, 2.542, 0.1)


# =========================================================
# 9. SIDEBAR: RÜCKHALTE UND AKTIVKOHLE
# =========================================================

with st.sidebar.expander("Rückhalte & Aktivkohle (ADS)", expanded=False):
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

with st.sidebar.expander("Kostenannahmen", expanded=False):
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
    st.subheader("Zulaufkonzentrationen")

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
    st.subheader("Prozessfließbild · " + KONZEPT_LABELS[konzept])
    st.image(build_deponie_svg(konzept, out), width="stretch")
    if "FCDI" in out["stufen"]:
        hinweis = "Für das FCDI-Konzentrat berechnet das Modell nur den Volumenstrom."
        if "ADS" in out["stufen"]:
            hinweis += " Für die Adsorption setzt es die Konzentrationen des FCDI-Diluats an."
        st.caption(hinweis)
    st.divider()

# =========================================================
# 15. REGISTERKARTEN
# =========================================================

tab_ein, tab_vgl, tab_ads = st.tabs([
    "Einzelkonzept",
    "Konzeptvergleich",
    "Freundlich-Isothermen",
])


# =========================================================
# 16. TAB: EINZELKONZEPT
# =========================================================

with tab_ein:
    st.subheader(f"Zielwerte & Kennzahlen: {KONZEPT_LABELS[konzept]}")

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
            width="stretch",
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
            width="stretch",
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
    st.subheader("Technologien und Gesamtergebnisse je Konzept")
    vgl_rows = []
    for key, title in KONZEPT_LABELS.items():
        try:
            ergebnis = out if key == konzept else sim.simuliere({**p_basis, "konzept": key})
            vgl_rows.extend(stufenvergleich(title, ergebnis, strompreis))
        except Exception as e:
            st.warning(f"Das Konzept {title} konnte nicht berechnet werden: {e}")

    if vgl_rows:
        df_vgl = pd.DataFrame(vgl_rows)
        ansicht = df_vgl.copy()
        for spalte in df_vgl.columns[2:]:
            stellen = 3 if spalte == "SEC [kWh/m³]" else 2
            ansicht[spalte] = df_vgl[spalte].map(lambda wert: fmt_de(wert, stellen))
        gesamt = ansicht.index[ansicht["Stufe"] == "Gesamt"]
        tabelle = ansicht.style.set_properties(
            subset=pd.IndexSlice[gesamt, :],
            **{"background-color": "#E4F4F2", "color": "#124E52", "font-weight": "bold"})
        st.dataframe(tabelle, width="stretch", hide_index=True,
                     height=38 + 35 * len(ansicht),
                     column_config={"Konzept": st.column_config.TextColumn(pinned=True),
                                    "Stufe": st.column_config.TextColumn(pinned=True)})
        st.caption("Die Konzentrationen gelten für den jeweiligen Stufenausgang bzw. das Endwasser. "
                   "Rückhalt und Ausbeute beziehen sich je Stufe auf ihren Zulauf, insgesamt auf das "
                   "Rohwasser. Bei einer Zulaufkonzentration von null ist der Rückhalt undefiniert (–).")
        st.caption("SEC und Kosten gelten je m³ Permeat, Diluat oder ADS-Ablauf, in den Gesamtzeilen "
                   "je m³ Rohwasser. Für ADS berücksichtigt das Modell nur Aktivkohlekosten. "
                   "Nach FCDI rechnet ADS mit dem Konzentratvolumen und den Diluatkonzentrationen.")
        st.download_button(
            "Konzeptvergleich als CSV herunterladen",
            data=df_vgl.to_csv(index=False, sep=";", decimal=",", float_format="%.6f").encode("utf-8-sig"),
            file_name="deponie_konzeptvergleich.csv",
            mime="text/csv",
        )


# =========================================================
# 18. TAB: FREUNDLICH-ISOTHERMEN
# =========================================================

with tab_ads:
    st.subheader("Freundlich-Adsorptionsmodell (PFAS)")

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
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("Keine Daten für die Freundlich-Isothermen vorhanden.")

    except Exception as e:
        st.error(f"Fehler bei der Berechnung der Freundlich-Isothermen: {e}")


# =========================================================
# ENDE DER ANWENDUNG
# =========================================================
