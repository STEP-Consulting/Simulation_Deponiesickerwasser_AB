# -*- coding: utf-8 -*-
"""
Streamlit-Oberfläche: Deponiesickerwasser-Simulation
Verfahren: NF, FCDI, ADS und kombinierte Konzepte

Integrierter Rechenkern
"""

import hmac
import os
from html import escape

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import copy
from typing import NamedTuple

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

        # NF (Modul B / Standardwerte aus Excel)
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
    # ng/h / (ng/mg) = mg/h -> /1e9 = t/h -> *24*365 = t/a
    t_a = (m_ads_ng_h / qe_ng_mg) / 1.0e9 * 24.0 * TAGE_JAHR
    return float(t_a), qe_ng_mg


def _ak_verbrauch_csb(q_m3_h, c0_mg_l, ce_mg_l, qe_mg_g):
    """AK-Verbrauch [t/a] für CSB analog zur Excel-Berechnung."""
    c0_eff = max(float(c0_mg_l), 0.0)
    ce_eff = max(min(float(ce_mg_l), c0_eff), 0.0)
    if qe_mg_g <= 0.0 or c0_eff <= ce_eff or q_m3_h <= 0.0:
        return 0.0
    # m³/h * mg/L = g/h; g/h / (mg/g) = g/h / 1000 = kg/h -> *24*365/1000 = t/a
    t_a = q_m3_h * (c0_eff - ce_eff) / (qe_mg_g * 1000.0) * 24.0 * TAGE_JAHR / 1000.0
    return float(t_a)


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

    y_nf = float(np.clip(p["nf_ausbeute"], 0.05, 0.99))
    y_fcdi = float(np.clip(p["fcdi_ausbeute"], 0.05, 0.99))

    q_nf_perm = q_fcdi_dil = q_fcdi_konz = q_ads = q_prod = 0.0
    c_pfas20_end = c_pfas4_end = c_kurz_end = c_lang_end = c_csb_end = 0.0
    energie_kwh_h = 0.0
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

        energie_kwh_h = q_fcdi_dil * p["fcdi_sec_kwh_m3_dil"]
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

        energie_kwh_h = q_nf_perm * p["nf_sec_kwh_m3_perm"]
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

        energie_kwh_h = q_nf_perm * p["nf_sec_kwh_m3_perm"] + q_fcdi_dil * p["fcdi_sec_kwh_m3_dil"]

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

        energie_kwh_h = q_nf_perm * p["nf_sec_kwh_m3_perm"] + q_fcdi_dil * p["fcdi_sec_kwh_m3_dil"]
        ak_pfas_t_a, _ = _ak_verbrauch_pfas(q_ads, c_pfas20_dil, c_pfas20_ads)
        ak_csb_t_a = _ak_verbrauch_csb(q_ads, c_csb_dil, c_csb_ads, p["csb_qe_mg_g"])

    else:
        raise ValueError(f"Unbekanntes Konzept: {konzept}")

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

    # Bereits berechnete Teilströme für Fließbild und Vergleich bereitstellen.
    roh = Strom(q_feed, c_pfas20_0, c_pfas4_0, c_csb_0)
    produkt = Strom(q_prod, c_pfas20_end, c_pfas4_end, c_csb_end)
    stroeme = {"Zulauf": roh, "Endwasser": produkt}
    stufen = {}
    zulauf = roh
    if "nf" in konzept:
        perm = Strom(q_nf_perm, c_pfas20_perm, c_pfas4_perm, c_csb_perm)
        konz = Strom(q_nf_konz, c_pfas20_konz, c_pfas4_konz, c_csb_konz)
        stroeme.update({"NF-Permeat": perm, "NF-Konzentrat": konz})
        stufen["NF"] = (zulauf, perm, p["nf_sec_kwh_m3_perm"])
        zulauf = konz
    if "fcdi" in konzept:
        dil = Strom(q_fcdi_dil, c_pfas20_dil, c_pfas4_dil, c_csb_dil)
        # Für das FCDI-Konzentrat liefert der Rechenkern nur den Volumenstrom.
        stroeme["FCDI-Diluat"] = dil
        stroeme["FCDI-Konzentrat"] = Strom(q_fcdi_konz, np.nan, np.nan, np.nan)
        stufen["FCDI"] = (zulauf, dil, p["fcdi_sec_kwh_m3_dil"])
        # Die bestehende ADS-Rechnung verwendet die Konzentrationen des Diluats.
        zulauf = dil._replace(q=q_fcdi_konz)
    if "ads" in konzept:
        ablauf = produkt if konzept == "ads" else Strom(
            q_ads, c_pfas20_ads, c_pfas4_ads, c_csb_ads)
        stroeme["ADS-Ablauf"] = ablauf
        stufen["ADS"] = (zulauf, ablauf, 0.0)

    return {"df": df, "kenn": kenn, "stroeme": stroeme, "stufen": stufen}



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


# Zulauf und Laborwerte aus E190(TP05)13-3, Auswertung NF und FCDI
p_basis = standard_parameter()
stoffe = (
    ("pfas_20", "pfas20", "PFAS-20", "ng/L", 500.0),
    ("pfas_4", "pfas4", "PFAS-4", "ng/L", 100.0),
    ("pfas_kurz", "kurz", "PFAS kurzkettig", "ng/L", 500.0),
    ("pfas_lang", "lang", "PFAS langkettig", "ng/L", 100.0),
    ("csb", "csb", "CSB", "mg/L", 25.0),
)
with st.sidebar.expander("Zulaufkonzentrationen", expanded=True):
    feed = {
        feld: st.number_input(
            f"{name} ({einheit})", min_value=0.0, value=float(DEFAULT_FEED[feld]),
            step=schritt, key=f"input_{feld}",
        )
        for feld, _, name, einheit, schritt in stoffe
    }
    if abs(feed["pfas_kurz"] + feed["pfas_lang"] - feed["pfas_20"]) > 0.01:
        st.caption("Die Summe der kurz- und langkettigen PFAS weicht von PFAS-20 ab. "
                   "Das Modell verwendet jede Eingabe separat.")
    if feed["pfas_4"] > feed["pfas_20"]:
        st.warning("PFAS-4 ist eine Teilmenge von PFAS-20. Bitte die Eingaben prüfen.")

with st.sidebar.expander("Rückhalte aus Laborversuchen", expanded=False):
    st.caption("NF (Modul B) und FCDI (Realwasser). Die prozentualen "
               "Rückhalte bleiben bei geändertem Zulauf konstant.")
    zeilen = ["| Parameter | NF (%) | FCDI (%) |", "|:---|---:|---:|"]
    for _, stoff, name, _, _ in stoffe:
        nf = fmt_de(p_basis[f"nf_ret_{stoff}"], 3)
        fcdi = fmt_de(p_basis[f"fcdi_ret_{stoff}"], 3)
        zeilen.append(f"| {name} | {nf} | {fcdi} |")
    st.markdown("\n".join(zeilen))

# =========================================================
# 8. SIDEBAR: MENGENSTRÖME UND ENERGIE
# =========================================================

with st.sidebar.expander("Mengenströme & Energie", expanded=True):
    q_feed = st.slider("Zulaufvolumenstrom Q_Feed (m³/h)", 1.0, 100.0, 10.0, 1.0)
    nf_ausbeute = st.slider("NF-Ausbeute Y_NF", 0.20, 0.90, 0.50, 0.05)
    fcdi_ausbeute = st.slider("FCDI-Ausbeute Y_FCDI", 0.20, 0.90, 0.50, 0.05)
    nf_sec = st.number_input("Spez. Energie NF (kWh/m³ Permeat)", 0.0, 10.0, 0.4074, 0.05)
    fcdi_sec = st.number_input("Spez. Energie FCDI (kWh/m³ Diluat)", 0.0, 20.0, 2.542, 0.1)


with st.sidebar.expander("Aktivkohle (ADS)", expanded=False):
    csb_qe = st.number_input("CSB-Beladung Q_e (mg/g)", 10.0, 1000.0, 345.0, 10.0)


# =========================================================
# 10. SIDEBAR: KOSTEN
# =========================================================

with st.sidebar.expander("Kostenannahmen", expanded=False):
    strompreis = st.number_input("Strompreis (€/kWh)", 0.05, 1.00, 0.18, 0.01)
    gak_preis = st.number_input("GAK-/AK-Preis (€/kg)", 0.20, 15.00, 2.00, 0.10)


svg_placeholder = st.empty()


# =========================================================
# 12. SIMULATIONSPARAMETER ERSTELLEN
# =========================================================


p_basis.update({
    "q_feed": q_feed,
    "feed": feed,
    "nf_ausbeute": nf_ausbeute,
    "fcdi_ausbeute": fcdi_ausbeute,
    "nf_sec_kwh_m3_perm": nf_sec,
    "fcdi_sec_kwh_m3_dil": fcdi_sec,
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
    out = simuliere(p_ein)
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
            ergebnis = out if key == konzept else simuliere({**p_basis, "konzept": key})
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
        df_freundlich = berechne_freundlich_tabelle(ce_wert)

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
