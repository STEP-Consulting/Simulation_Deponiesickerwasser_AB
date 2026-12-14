# -*- coding: utf-8 -*-
"""
Rechenkern der Deponiesickerwasser-Simulation (ohne Streamlit).

Konzepte:
  "ads"         : Direkte Adsorption (GAK / AK)
  "fcdi_ads"    : FCDI + Adsorption
  "nf_ads"      : Nanofiltration + Adsorption
  "nf_fcdi"     : Nanofiltration + FCDI
  "nf_fcdi_ads" : Nanofiltration + FCDI + Adsorption
"""

import copy
from typing import NamedTuple
import numpy as np
import pandas as pd

BETRIEBSSTUNDEN_JAHR = 8760.0
TAGE_JAHR = 365.0

GRENZWERTE_DEPONIE = {
    "PFAS_20_ng_L": 1000.0,
    "PFOA_PFOS_ng_L": 300.0,
    "CSB_mg_L": 300.0,
}

FREUNDLICH_PFAS = pd.DataFrame([
    {"Substanz": "PFBA",   "Kette": "kurz", "MW": 214.039, "kF": 0.828, "inv_n": 0.42, "feed_ads": 3400.0},
    {"Substanz": "PFBS",   "Kette": "kurz", "MW": 300.090, "kF": 1.900, "inv_n": 0.41, "feed_ads": 21900.0},
    {"Substanz": "PFPeA",  "Kette": "kurz", "MW": 263.039, "kF": 0.620, "inv_n": 0.45, "feed_ads": 1500.0},
    {"Substanz": "PFPeS",  "Kette": "kurz", "MW": 350.100, "kF": np.nan, "inv_n": np.nan, "feed_ads": 97.0},
    {"Substanz": "PFHxA",  "Kette": "kurz", "MW": 314.054, "kF": 2.060, "inv_n": 0.35, "feed_ads": 1400.0},
    {"Substanz": "PFHxS",  "Kette": "kurz", "MW": 400.110, "kF": 3.130, "inv_n": 0.44, "feed_ads": 560.0},
    {"Substanz": "PFHpA",  "Kette": "lang", "MW": 364.062, "kF": 3.020, "inv_n": 0.34, "feed_ads": 640.0},
    {"Substanz": "PFHpS",  "Kette": "lang", "MW": 450.120, "kF": np.nan, "inv_n": np.nan, "feed_ads": 38.0},
    {"Substanz": "PFOA",   "Kette": "lang", "MW": 414.070, "kF": 4.020, "inv_n": 0.31, "feed_ads": 1900.0},
    {"Substanz": "PFOS",   "Kette": "lang", "MW": 500.130, "kF": 4.480, "inv_n": 0.21, "feed_ads": 270.0},
    {"Substanz": "PFNA",   "Kette": "lang", "MW": 464.078, "kF": np.nan, "inv_n": np.nan, "feed_ads": 49.0},
    {"Substanz": "PFDA",   "Kette": "lang", "MW": 515.086, "kF": np.nan, "inv_n": np.nan, "feed_ads": 46.0},
])

FREUNDLICH_CSB = {
    "kF_ng_mg": 1.023,
    "n": 2.036,
    "qe_avg_mg_g": 345.0,
}

DEFAULT_FEED = {
    "q_feed": 10.0,         # m³/h
    "pfas_20": 31880.0,     # ng/L (Real Feed)
    "pfas_4": 2779.0,       # ng/L
    "pfas_kurz": 28937.0,   # ng/L
    "pfas_lang": 2943.0,    # ng/L
    "csb": 755.0,           # mg/L
}


class Strom(NamedTuple):
    """Volumenstrom in m³/h, PFAS in ng/L und CSB in mg/L."""
    q: float
    pfas20: float
    pfas4: float
    csb: float


def standard_parameter():
    """Standardwerte angelehnt an die Arbeitsblätter der Excel-Simulation."""
    return {
        "konzept": "nf_ads",
        "q_feed": DEFAULT_FEED["q_feed"],
        "feed": copy.deepcopy(DEFAULT_FEED),

        # NF (Modul B / Standardwerte aus Excel; Ausbeute fest bei 50 %)
        "nf_ausbeute": 0.50,
        "nf_druck_bar": 12.0,
        "nf_sec_kwh_m3_perm": 0.4074074074074074,
        "nf_ret_pfas20": 99.93656495603152,
        "nf_ret_pfas4": 99.9342645850452,
        "nf_ret_kurz": 99.93900353437465,
        "nf_ret_lang": 99.91172029271692,
        "nf_ret_csb": 96.79611650485437,

        # FCDI
        "fcdi_ausbeute": 0.50,
        "fcdi_sec_kwh_m3_dil": 2.542,
        "fcdi_ret_pfas20": 92.26966252703338,
        "fcdi_ret_pfas4": 76.01726929303831,
        "fcdi_ret_kurz": 93.42679843714089,
        "fcdi_ret_lang": 68.08531078874051,
        "fcdi_ret_csb": 9.465020576131689,

        # ADS / Aktivkohle
        "ads_ausbeute": 1.00,
        "ads_ret_pfas20": 96.89396950535154,
        "ads_ret_pfas4": 96.89396950535154,
        "ads_ret_kurz": 96.89396950535154,
        "ads_ret_lang": 96.89396950535154,
        "ads_ret_csb": 50.0,
        "csb_qe_mg_g": 345.0,

        # Energie- und Kostenannahmen (Pumpenwirkungsgrad im Bereich 60-90 %)
        "eta_pumpe": 0.75,
        "strompreis_eur_kwh": 0.18,
        "gak_preis_eur_kg": 2.00,
    }


def freundlich_beladung_ng_mg(ce_ng_l, kf, inv_n):
    """Beladung Qe [ng/mg] bei Gleichgewichtskonzentration Ce [ng/L]."""
    if ce_ng_l <= 0.0 or not np.isfinite(kf) or not np.isfinite(inv_n):
        return 0.0
    return float(kf * (ce_ng_l ** inv_n))


def berechne_freundlich_tabelle(ce_ng_l=1000.0):
    """Berechnet Freundlich-Beladungen für die gelisteten PFAS."""
    rows = []
    for _, r in FREUNDLICH_PFAS.iterrows():
        qe = freundlich_beladung_ng_mg(ce_ng_l, r["kF"], r["inv_n"]) if pd.notna(r["kF"]) else np.nan
        rows.append({
            "Substanz": r["Substanz"],
            "Kette": r["Kette"],
            "MW [g/mol]": r["MW"],
            "Feed ADS [ng/L]": r["feed_ads"],
            "kF": r["kF"],
            "1/n": r["inv_n"],
            f"Qe bei Ce={ce_ng_l:.0f} ng/L [ng/mg]": qe,
        })
    return pd.DataFrame(rows)


def _ak_verbrauch_pfas(q_m3_h, c0_ng_l, ce_ng_l, kf=1.9110817610062893, inv_n=0.39879559748427673):
    """AK-Verbrauch [t/a] für PFAS analog zur Excel-Berechnung."""
    c0_eff = max(float(c0_ng_l), 0.0)
    ce_eff = max(min(float(ce_ng_l), c0_eff), 0.0)
    qe_ng_mg = freundlich_beladung_ng_mg(ce_eff, kf, inv_n)
    m_ads_ng_h = q_m3_h * (c0_eff - ce_eff)
    if qe_ng_mg <= 0.0 or m_ads_ng_h <= 0.0:
        return 0.0, qe_ng_mg
    t_a = (m_ads_ng_h / qe_ng_mg) / 1.0e9 * 24.0 * TAGE_JAHR
    return float(t_a), qe_ng_mg


def _ak_verbrauch_csb(q_m3_h, c0_mg_l, ce_mg_l, qe_mg_g):
    """AK-Verbrauch [t/a] für CSB analog zur Excel-Berechnung."""
    c0_eff = max(float(c0_mg_l), 0.0)
    ce_eff = max(min(float(ce_mg_l), c0_eff), 0.0)
    if qe_mg_g <= 0.0 or c0_eff <= ce_eff or q_m3_h <= 0.0:
        return 0.0
    t_a = q_m3_h * (c0_eff - ce_eff) / (qe_mg_g * 1000.0) * 24.0 * TAGE_JAHR / 1000.0
    return float(t_a)


def _effektive_energien(p, q_feed, q_nf_zulauf, q_nf_perm, q_fcdi_dil):
    """Berechnet spezifische Energien [kWh/m³] für NF und FCDI über eta_pumpe (60-90 %)."""
    eta_pumpe = float(np.clip(p.get("eta_pumpe", 0.75), 0.60, 0.90))
    nf_druck_bar = float(p.get("nf_druck_bar", 12.0))

    # Hydraulische Pumpenleistung für NF (1 bar * 1 m³/h / 36 = kW),
    # elektrisch korrigiert mit eta_pumpe und bezogen auf NF-Permeat:
    if q_nf_perm > 0.0 and q_nf_zulauf > 0.0:
        nf_sec_eff = (nf_druck_bar * q_nf_zulauf / 36.0) / (eta_pumpe * q_nf_perm)
    else:
        nf_sec_eff = 0.0

    # FCDI-Energiebedarf über den Wirkungsgrad eta_pumpe (bezogen auf Diluat):
    fcdi_basis = float(p.get("fcdi_sec_kwh_m3_dil", 2.542))
    fcdi_sec_eff = fcdi_basis / eta_pumpe if q_fcdi_dil > 0.0 else 0.0

    return eta_pumpe, nf_sec_eff, fcdi_sec_eff


def simuliere(p):
    """Führt die Simulation für das gewählte Deponiesickerwasser-Konzept aus."""
    konzept = p["konzept"]
    q_feed = float(p["q_feed"])
    if q_feed <= 0.0:
        raise ValueError("Der Zulaufvolumenstrom muss > 0 m³/h sein.")

    f = p["feed"]
    c_pfas20_0 = float(f["pfas_20"])
    c_pfas4_0 = float(f["pfas_4"])
    c_kurz_0 = float(f["pfas_kurz"])
    c_lang_0 = float(f["pfas_lang"])
    c_csb_0 = float(f["csb"])

    # NF-Ausbeute ist für alle Tests auf 50 % (0.50) festgelegt
    y_nf = 0.50
    y_fcdi = float(np.clip(p["fcdi_ausbeute"], 0.05, 0.99))

    q_nf_perm = q_nf_konz = q_fcdi_dil = q_fcdi_konz = q_ads = q_prod = 0.0
    c_pfas20_perm = c_pfas4_perm = c_kurz_perm = c_lang_perm = c_csb_perm = 0.0
    c_pfas20_konz = c_pfas4_konz = c_kurz_konz = c_lang_konz = c_csb_konz = 0.0
    c_pfas20_dil = c_pfas4_dil = c_kurz_dil = c_lang_dil = c_csb_dil = 0.0
    c_pfas20_ads = c_pfas4_ads = c_kurz_ads = c_lang_ads = c_csb_ads = 0.0
    c_pfas20_end = c_pfas4_end = c_kurz_end = c_lang_end = c_csb_end = 0.0
    ak_pfas_t_a = 0.0
    ak_csb_t_a = 0.0

    if konzept == "ads":
        q_ads = q_feed
        q_prod = q_feed * float(p["ads_ausbeute"])
        c_pfas20_end = c_pfas20_0 * (1.0 - p["ads_ret_pfas20"] / 100.0)
        c_pfas4_end = c_pfas4_0 * (1.0 - p["ads_ret_pfas4"] / 100.0)
        c_kurz_end = c_kurz_0 * (1.0 - p["ads_ret_kurz"] / 100.0)
        c_lang_end = c_lang_0 * (1.0 - p["ads_ret_lang"] / 100.0)
        c_csb_end = c_csb_0 * (1.0 - p["ads_ret_csb"] / 100.0)

        ak_pfas_t_a, _ = _ak_verbrauch_pfas(q_ads, c_pfas20_0, c_pfas20_end)
        ak_csb_t_a = _ak_verbrauch_csb(q_ads, c_csb_0, c_csb_end, p["csb_qe_mg_g"])

    elif konzept == "fcdi_ads":
        q_fcdi_dil = q_feed * y_fcdi
        q_fcdi_konz = q_feed - q_fcdi_dil
        q_ads = q_fcdi_konz
        q_prod = q_fcdi_dil + q_ads

        c_pfas20_dil = c_pfas20_0 * (1.0 - p["fcdi_ret_pfas20"] / 100.0)
        c_pfas4_dil = c_pfas4_0 * (1.0 - p["fcdi_ret_pfas4"] / 100.0)
        c_kurz_dil = c_kurz_0 * (1.0 - p["fcdi_ret_kurz"] / 100.0)
        c_lang_dil = c_lang_0 * (1.0 - p["fcdi_ret_lang"] / 100.0)
        c_csb_dil = c_csb_0 * (1.0 - p["fcdi_ret_csb"] / 100.0)

        c_pfas20_ads = c_pfas20_dil * (1.0 - p["ads_ret_pfas20"] / 100.0)
        c_pfas4_ads = c_pfas4_dil * (1.0 - p["ads_ret_pfas4"] / 100.0)
        c_kurz_ads = c_kurz_dil * (1.0 - p["ads_ret_kurz"] / 100.0)
        c_lang_ads = c_lang_dil * (1.0 - p["ads_ret_lang"] / 100.0)
        c_csb_ads = c_csb_dil * (1.0 - p["ads_ret_csb"] / 100.0)

        c_pfas20_end = (q_fcdi_dil * c_pfas20_dil + q_ads * c_pfas20_ads) / q_prod
        c_pfas4_end = (q_fcdi_dil * c_pfas4_dil + q_ads * c_pfas4_ads) / q_prod
        c_kurz_end = (q_fcdi_dil * c_kurz_dil + q_ads * c_kurz_ads) / q_prod
        c_lang_end = (q_fcdi_dil * c_lang_dil + q_ads * c_lang_ads) / q_prod
        c_csb_end = (q_fcdi_dil * c_csb_dil + q_ads * c_csb_ads) / q_prod

        ak_pfas_t_a, _ = _ak_verbrauch_pfas(q_ads, c_pfas20_dil, c_pfas20_ads)
        ak_csb_t_a = _ak_verbrauch_csb(q_ads, c_csb_dil, c_csb_ads, p["csb_qe_mg_g"])

    elif konzept == "nf_ads":
        q_nf_perm = q_feed * y_nf
        q_nf_konz = q_feed - q_nf_perm
        q_ads = q_nf_konz
        q_prod = q_nf_perm + q_ads

        c_pfas20_perm = c_pfas20_0 * (1.0 - p["nf_ret_pfas20"] / 100.0)
        c_pfas4_perm = c_pfas4_0 * (1.0 - p["nf_ret_pfas4"] / 100.0)
        c_kurz_perm = c_kurz_0 * (1.0 - p["nf_ret_kurz"] / 100.0)
        c_lang_perm = c_lang_0 * (1.0 - p["nf_ret_lang"] / 100.0)
        c_csb_perm = c_csb_0 * (1.0 - p["nf_ret_csb"] / 100.0)

        c_pfas20_konz = max((q_feed * c_pfas20_0 - q_nf_perm * c_pfas20_perm) / q_nf_konz, 0.0)
        c_pfas4_konz = max((q_feed * c_pfas4_0 - q_nf_perm * c_pfas4_perm) / q_nf_konz, 0.0)
        c_kurz_konz = max((q_feed * c_kurz_0 - q_nf_perm * c_kurz_perm) / q_nf_konz, 0.0)
        c_lang_konz = max((q_feed * c_lang_0 - q_nf_perm * c_lang_perm) / q_nf_konz, 0.0)
        c_csb_konz = max((q_feed * c_csb_0 - q_nf_perm * c_csb_perm) / q_nf_konz, 0.0)

        c_pfas20_ads = c_pfas20_konz * (1.0 - p["ads_ret_pfas20"] / 100.0)
        c_pfas4_ads = c_pfas4_konz * (1.0 - p["ads_ret_pfas4"] / 100.0)
        c_kurz_ads = c_kurz_konz * (1.0 - p["ads_ret_kurz"] / 100.0)
        c_lang_ads = c_lang_konz * (1.0 - p["ads_ret_lang"] / 100.0)
        c_csb_ads = c_csb_konz * (1.0 - p["ads_ret_csb"] / 100.0)

        c_pfas20_end = (q_nf_perm * c_pfas20_perm + q_ads * c_pfas20_ads) / q_prod
        c_pfas4_end = (q_nf_perm * c_pfas4_perm + q_ads * c_pfas4_ads) / q_prod
        c_kurz_end = (q_nf_perm * c_kurz_perm + q_ads * c_kurz_ads) / q_prod
        c_lang_end = (q_nf_perm * c_lang_perm + q_ads * c_lang_ads) / q_prod
        c_csb_end = (q_nf_perm * c_csb_perm + q_ads * c_csb_ads) / q_prod

        ak_pfas_t_a, _ = _ak_verbrauch_pfas(q_ads, c_pfas20_konz, c_pfas20_ads)
        ak_csb_t_a = _ak_verbrauch_csb(q_ads, c_csb_konz, c_csb_ads, p["csb_qe_mg_g"])

    elif konzept == "nf_fcdi":
        q_nf_perm = q_feed * y_nf
        q_nf_konz = q_feed - q_nf_perm
        q_fcdi_dil = q_nf_konz * y_fcdi
        q_fcdi_konz = q_nf_konz - q_fcdi_dil
        q_prod = q_nf_perm + q_fcdi_dil

        c_pfas20_perm = c_pfas20_0 * (1.0 - p["nf_ret_pfas20"] / 100.0)
        c_pfas4_perm = c_pfas4_0 * (1.0 - p["nf_ret_pfas4"] / 100.0)
        c_kurz_perm = c_kurz_0 * (1.0 - p["nf_ret_kurz"] / 100.0)
        c_lang_perm = c_lang_0 * (1.0 - p["nf_ret_lang"] / 100.0)
        c_csb_perm = c_csb_0 * (1.0 - p["nf_ret_csb"] / 100.0)

        c_pfas20_konz = max((q_feed * c_pfas20_0 - q_nf_perm * c_pfas20_perm) / q_nf_konz, 0.0)
        c_pfas4_konz = max((q_feed * c_pfas4_0 - q_nf_perm * c_pfas4_perm) / q_nf_konz, 0.0)
        c_kurz_konz = max((q_feed * c_kurz_0 - q_nf_perm * c_kurz_perm) / q_nf_konz, 0.0)
        c_lang_konz = max((q_feed * c_lang_0 - q_nf_perm * c_lang_perm) / q_nf_konz, 0.0)
        c_csb_konz = max((q_feed * c_csb_0 - q_nf_perm * c_csb_perm) / q_nf_konz, 0.0)

        c_pfas20_dil = c_pfas20_konz * (1.0 - p["fcdi_ret_pfas20"] / 100.0)
        c_pfas4_dil = c_pfas4_konz * (1.0 - p["fcdi_ret_pfas4"] / 100.0)
        c_kurz_dil = c_kurz_konz * (1.0 - p["fcdi_ret_kurz"] / 100.0)
        c_lang_dil = c_lang_konz * (1.0 - p["fcdi_ret_lang"] / 100.0)
        c_csb_dil = c_csb_konz * (1.0 - p["fcdi_ret_csb"] / 100.0)

        c_pfas20_end = (q_nf_perm * c_pfas20_perm + q_fcdi_dil * c_pfas20_dil) / q_prod
        c_pfas4_end = (q_nf_perm * c_pfas4_perm + q_fcdi_dil * c_pfas4_dil) / q_prod
        c_kurz_end = (q_nf_perm * c_kurz_perm + q_fcdi_dil * c_kurz_dil) / q_prod
        c_lang_end = (q_nf_perm * c_lang_perm + q_fcdi_dil * c_lang_dil) / q_prod
        c_csb_end = (q_nf_perm * c_csb_perm + q_fcdi_dil * c_csb_dil) / q_prod

    elif konzept == "nf_fcdi_ads":
        q_nf_perm = q_feed * y_nf
        q_nf_konz = q_feed - q_nf_perm
        q_fcdi_dil = q_nf_konz * y_fcdi
        q_fcdi_konz = q_nf_konz - q_fcdi_dil
        q_ads = q_fcdi_konz
        q_prod = q_nf_perm + q_fcdi_dil + q_ads

        c_pfas20_perm = c_pfas20_0 * (1.0 - p["nf_ret_pfas20"] / 100.0)
        c_pfas4_perm = c_pfas4_0 * (1.0 - p["nf_ret_pfas4"] / 100.0)
        c_kurz_perm = c_kurz_0 * (1.0 - p["nf_ret_kurz"] / 100.0)
        c_lang_perm = c_lang_0 * (1.0 - p["nf_ret_lang"] / 100.0)
        c_csb_perm = c_csb_0 * (1.0 - p["nf_ret_csb"] / 100.0)

        c_pfas20_konz = max((q_feed * c_pfas20_0 - q_nf_perm * c_pfas20_perm) / q_nf_konz, 0.0)
        c_pfas4_konz = max((q_feed * c_pfas4_0 - q_nf_perm * c_pfas4_perm) / q_nf_konz, 0.0)
        c_kurz_konz = max((q_feed * c_kurz_0 - q_nf_perm * c_kurz_perm) / q_nf_konz, 0.0)
        c_lang_konz = max((q_feed * c_lang_0 - q_nf_perm * c_lang_perm) / q_nf_konz, 0.0)
        c_csb_konz = max((q_feed * c_csb_0 - q_nf_perm * c_csb_perm) / q_nf_konz, 0.0)

        c_pfas20_dil = c_pfas20_konz * (1.0 - p["fcdi_ret_pfas20"] / 100.0)
        c_pfas4_dil = c_pfas4_konz * (1.0 - p["fcdi_ret_pfas4"] / 100.0)
        c_kurz_dil = c_kurz_konz * (1.0 - p["fcdi_ret_kurz"] / 100.0)
        c_lang_dil = c_lang_konz * (1.0 - p["fcdi_ret_lang"] / 100.0)
        c_csb_dil = c_csb_konz * (1.0 - p["fcdi_ret_csb"] / 100.0)

        c_pfas20_ads = c_pfas20_dil * (1.0 - p["ads_ret_pfas20"] / 100.0)
        c_pfas4_ads = c_pfas4_dil * (1.0 - p["ads_ret_pfas4"] / 100.0)
        c_kurz_ads = c_kurz_dil * (1.0 - p["ads_ret_kurz"] / 100.0)
        c_lang_ads = c_lang_dil * (1.0 - p["ads_ret_lang"] / 100.0)
        c_csb_ads = c_csb_dil * (1.0 - p["ads_ret_csb"] / 100.0)

        c_pfas20_end = (q_nf_perm * c_pfas20_perm + q_fcdi_dil * c_pfas20_dil + q_ads * c_pfas20_ads) / q_prod
        c_pfas4_end = (q_nf_perm * c_pfas4_perm + q_fcdi_dil * c_pfas4_dil + q_ads * c_pfas4_ads) / q_prod
        c_kurz_end = (q_nf_perm * c_kurz_perm + q_fcdi_dil * c_kurz_dil + q_ads * c_kurz_ads) / q_prod
        c_lang_end = (q_nf_perm * c_lang_perm + q_fcdi_dil * c_lang_dil + q_ads * c_lang_ads) / q_prod
        c_csb_end = (q_nf_perm * c_csb_perm + q_fcdi_dil * c_csb_dil + q_ads * c_csb_ads) / q_prod

        ak_pfas_t_a, _ = _ak_verbrauch_pfas(q_ads, c_pfas20_dil, c_pfas20_ads)
        ak_csb_t_a = _ak_verbrauch_csb(q_ads, c_csb_dil, c_csb_ads, p["csb_qe_mg_g"])

    else:
        raise ValueError(f"Unbekanntes Konzept: {konzept}")

    q_nf_zulauf = q_feed if "nf" in konzept else 0.0
    eta_pumpe, nf_sec_eff, fcdi_sec_eff = _effektive_energien(
        p, q_feed, q_nf_zulauf, q_nf_perm, q_fcdi_dil
    )

    energie_kwh_h = 0.0
    if "nf" in konzept:
        energie_kwh_h += q_nf_perm * nf_sec_eff
    if "fcdi" in konzept:
        energie_kwh_h += q_fcdi_dil * fcdi_sec_eff

    df = pd.DataFrame([
        {
            "Parameter": "PFAS-20",
            "Einheit": "ng/L",
            "Feed": c_pfas20_0,
            "Endwasser": c_pfas20_end,
            "Reduktion_%": (1.0 - c_pfas20_end / c_pfas20_0) * 100.0 if c_pfas20_0 > 0 else np.nan,
            "Grenzwert": GRENZWERTE_DEPONIE["PFAS_20_ng_L"],
        },
        {
            "Parameter": "PFAS-4 (PFOA/PFOS-Richtwert)",
            "Einheit": "ng/L",
            "Feed": c_pfas4_0,
            "Endwasser": c_pfas4_end,
            "Reduktion_%": (1.0 - c_pfas4_end / c_pfas4_0) * 100.0 if c_pfas4_0 > 0 else np.nan,
            "Grenzwert": GRENZWERTE_DEPONIE["PFOA_PFOS_ng_L"],
        },
        {
            "Parameter": "PFAS kurzkettig",
            "Einheit": "ng/L",
            "Feed": c_kurz_0,
            "Endwasser": c_kurz_end,
            "Reduktion_%": (1.0 - c_kurz_end / c_kurz_0) * 100.0 if c_kurz_0 > 0 else np.nan,
            "Grenzwert": np.nan,
        },
        {
            "Parameter": "PFAS langkettig",
            "Einheit": "ng/L",
            "Feed": c_lang_0,
            "Endwasser": c_lang_end,
            "Reduktion_%": (1.0 - c_lang_end / c_lang_0) * 100.0 if c_lang_0 > 0 else np.nan,
            "Grenzwert": np.nan,
        },
        {
            "Parameter": "CSB",
            "Einheit": "mg/L",
            "Feed": c_csb_0,
            "Endwasser": c_csb_end,
            "Reduktion_%": (1.0 - c_csb_end / c_csb_0) * 100.0 if c_csb_0 > 0 else np.nan,
            "Grenzwert": GRENZWERTE_DEPONIE["CSB_mg_L"],
        },
    ])

    ak_gesamt_t_a = ak_pfas_t_a + ak_csb_t_a
    e_jahr_kwh = energie_kwh_h * BETRIEBSSTUNDEN_JAHR
    jahresmenge_m3 = q_feed * BETRIEBSSTUNDEN_JAHR

    kosten_strom_eur_a = e_jahr_kwh * float(p["strompreis_eur_kwh"])
    kosten_ak_pfas_eur_a = ak_pfas_t_a * 1000.0 * float(p["gak_preis_eur_kg"])
    kosten_ak_csb_eur_a = ak_csb_t_a * 1000.0 * float(p["gak_preis_eur_kg"])
    kosten_ak_eur_a = kosten_ak_pfas_eur_a + kosten_ak_csb_eur_a
    kosten_gesamt_eur_a = kosten_strom_eur_a + kosten_ak_eur_a

    kenn = {
        "q_feed": q_feed,
        "q_prod": q_prod,
        "q_nf_perm": q_nf_perm,
        "q_fcdi_dil": q_fcdi_dil,
        "q_fcdi_konz": q_fcdi_konz,
        "q_ads": q_ads,
        "eta_pumpe": eta_pumpe,
        "nf_sec_eff": nf_sec_eff,
        "fcdi_sec_eff": fcdi_sec_eff,
        "pfas20_end": c_pfas20_end,
        "pfas4_end": c_pfas4_end,
        "csb_end": c_csb_end,
        "spez_energie_kwh_m3": energie_kwh_h / q_feed,
        "e_jahr_kwh": e_jahr_kwh,
        "ak_pfas_t_a": ak_pfas_t_a,
        "ak_csb_t_a": ak_csb_t_a,
        "ak_gesamt_t_a": ak_gesamt_t_a,
        "kosten_strom_m3": kosten_strom_eur_a / jahresmenge_m3,
        "kosten_ak_pfas_m3": kosten_ak_pfas_eur_a / jahresmenge_m3,
        "kosten_ak_csb_m3": kosten_ak_csb_eur_a / jahresmenge_m3,
        "kosten_ak_m3": kosten_ak_eur_a / jahresmenge_m3,
        "kosten_gesamt_m3": kosten_gesamt_eur_a / jahresmenge_m3,
        "kosten_gesamt_eur_a": kosten_gesamt_eur_a,
    }

    roh = Strom(q_feed, c_pfas20_0, c_pfas4_0, c_csb_0)
    produkt = Strom(q_prod, c_pfas20_end, c_pfas4_end, c_csb_end)
    stroeme = {"Zulauf": roh, "Endwasser": produkt}
    stufen = {}
    zulauf = roh
    if "nf" in konzept:
        perm = Strom(q_nf_perm, c_pfas20_perm, c_pfas4_perm, c_csb_perm)
        konz = Strom(q_nf_konz, c_pfas20_konz, c_pfas4_konz, c_csb_konz)
        stroeme.update({"NF-Permeat": perm, "NF-Konzentrat": konz})
        stufen["NF"] = (zulauf, perm, nf_sec_eff)
        zulauf = konz
    if "fcdi" in konzept:
        dil = Strom(q_fcdi_dil, c_pfas20_dil, c_pfas4_dil, c_csb_dil)
        stroeme["FCDI-Diluat"] = dil
        stroeme["FCDI-Konzentrat"] = Strom(q_fcdi_konz, np.nan, np.nan, np.nan)
        stufen["FCDI"] = (zulauf, dil, fcdi_sec_eff)
        zulauf = dil._replace(q=q_fcdi_konz)
    if "ads" in konzept:
        ablauf = produkt if konzept == "ads" else Strom(
            q_ads, c_pfas20_ads, c_pfas4_ads, c_csb_ads)
        stroeme["ADS-Ablauf"] = ablauf
        stufen["ADS"] = (zulauf, ablauf, 0.0)

    return {"df": df, "kenn": kenn, "stroeme": stroeme, "stufen": stufen}
