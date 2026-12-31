import os
import json
import requests
import pandas as pd
import numpy as np
from datetime import datetime
from google import genai
from google.genai import types


def haal_cbs_2025_op():
    url = "https://datasets.cbs.nl/odata/v1/CBS/86141NED/Observations"
    params = {
        "$filter": "Bestedingscategorieen eq 'T001112' and (Measure eq 'M000215' or Measure eq 'M000216' or Measure eq 'M000241' or Measure eq 'M000242' or Measure eq 'M000238' or Measure eq 'M000239')",
        "$select": "Perioden,Measure,Value"
    }
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json().get("value", [])

    if not data:
        test_resp = requests.get(url, params={"$top": 5}, timeout=30)
        raise ValueError(
            f"Geen data ontvangen van CBS 86141NED met huidige filter. "
            f"Voorbeeld van API-structuur: {test_resp.json().get('value', [])[:1]}"
        )

    df = pd.DataFrame(data)
    df = df[df["Perioden"].str.contains("MM", na=False)].copy()
    df["maand"] = df["Perioden"].str.replace("MM", "-")

    piv = df.pivot(index="maand", columns="Measure", values="Value").reset_index()
    col_map = {
        "M000215": "cpi",
        "M000216": "cpia",
        "M000241": "cpi_mm",
        "M000242": "cpia_mm",
        "M000238": "cpi_jj",
        "M000239": "cpia_jj"
    }
    piv = piv.rename(columns=col_map)
    for c in col_map.values():
        if c not in piv.columns:
            piv[c] = np.nan
        else:
            piv[c] = pd.to_numeric(piv[c], errors="coerce")
    return piv.sort_values("maand").reset_index(drop=True)


def haal_cbs_2015_op():
    meta_url = "https://datasets.cbs.nl/odata/v1/CBS/83131NED/MeasureCodes"
    meta_resp = requests.get(meta_url, timeout=30)
    meta_resp.raise_for_status()
    measures = meta_resp.json().get("value", [])

    code_map = {}
    for m in measures:
        titel = m.get("Title", "").lower()
        ident = m.get("Identifier", "")
        if "maandmutatie" in titel and "afgeleid" not in titel:
            code_map[ident] = "cpi_mm"
        elif "maandmutatie" in titel and "afgeleid" in titel:
            code_map[ident] = "cpia_mm"
        elif "jaarmutatie" in titel and "afgeleid" not in titel:
            code_map[ident] = "cpi_jj"
        elif "jaarmutatie" in titel and "afgeleid" in titel:
            code_map[ident] = "cpia_jj"

    if not code_map:
        return pd.DataFrame(columns=["maand", "cpi_mm", "cpia_mm", "cpi_jj", "cpia_jj"])

    filter_codes = " or ".join([f"Measure eq '{k}'" for k in code_map.keys()])
    obs_url = "https://datasets.cbs.nl/odata/v1/CBS/83131NED/Observations"
    params = {
        "$filter": f"Bestedingscategorieen eq 'T001112' and ({filter_codes})",
        "$select": "Perioden,Measure,Value"
    }
    resp = requests.get(obs_url, params=params, timeout=30)
    resp.raise_for_status()
    df = pd.DataFrame(resp.json().get("value", []))

    if df.empty or "Perioden" not in df.columns:
        return pd.DataFrame(columns=["maand", "cpi_mm", "cpia_mm", "cpi_jj", "cpia_jj"])

    df = df[df["Perioden"].str.contains("MM", na=False)].copy()
    df["maand"] = df["Perioden"].str.replace("MM", "-")

    piv = df.pivot(index="maand", columns="Measure", values="Value").reset_index()
    piv = piv.rename(columns=code_map)
    for c in ["cpi_mm", "cpia_mm", "cpi_jj", "cpia_jj"]:
        if c not in piv.columns:
            piv[c] = np.nan
        else:
            piv[c] = pd.to_numeric(piv[c], errors="coerce")
    return piv.sort_values("maand").reset_index(drop=True)


def haal_macro_ramingen_op():
    api_key = os.environ.get("GEMINI_API_KEY")
    client = genai.Client(api_key=api_key)

    prompt_tekst = (
        "Zoek via Google Zoeken de meest recente macro-economische inflatieverwachtingen (CPI jaarmutatie in procenten) "
        "voor Nederland voor de komende 12 maanden van zowel het CPB (Centraal Planbureau) als Rabobank Research. "
        "Geef het resultaat uitsluitend als een geldig JSON-object zonder markdown-opmaak met exact deze velden: "
        '{"cpb_inflatie_pct": 2.5, "rabobank_inflatie_pct": 2.7, "toelichting": "Korte samenvatting van beide ramingen en publicatiedatum"}'
    )

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt_tekst,
        config=types.GenerateContentConfig(
            tools=[{"google_search": {}}],
            temperature=0.1
        )
    )

    ruwe_tekst = response.text.strip()
    if ruwe_tekst.startswith("```"):
        ruwe_tekst = ruwe_tekst.strip("`").replace("json\n", "").replace("json", "").strip()

    try:
        data = json.loads(ruwe_tekst)
        return {
            "cpb_inflatie_pct": float(data.get("cpb_inflatie_pct", 2.5)),
            "rabobank_inflatie_pct": float(data.get("rabobank_inflatie_pct", 2.5)),
            "toelichting": str(data.get("toelichting", "Ramingen opgehaald via Gemini Search."))
        }
    except Exception as e:
        return {
            "cpb_inflatie_pct": 2.5,
            "rabobank_inflatie_pct": 2.5,
            "toelichting": f"Fallback gebruikt door parse-fout ({str(e)}): {ruwe_tekst[:150]}"
        }


def genereer_voorspelling():
    df_2025 = haal_cbs_2025_op()
    df_2015 = haal_cbs_2015_op()

    # Volledige historie gebruiken voor nauwkeurige seizoenspatronen en trends
    hist = pd.concat([df_2015, df_2025], ignore_index=True)
    hist = hist.drop_duplicates(subset=["maand"], keep="last").sort_values("maand").reset_index(drop=True)
    hist["maand_num"] = hist["maand"].str.slice(5, 7).astype(int)

    seizoen = hist.groupby("maand_num")["cpi_mm"].mean().to_dict()

    recent = hist.dropna(subset=["cpi_mm", "cpia_mm"]).tail(24)
    if len(recent) > 0:
        cpia_verschil_trend = float((recent["cpi_mm"] - recent["cpia_mm"]).mean())
    else:
        cpia_verschil_trend = 0.02

    geldig_2025 = df_2025.dropna(subset=["cpi", "cpia"]).sort_values("maand")
    laatste_rij = geldig_2025.iloc[-1]
    laatste_maand = str(laatste_rij["maand"])
    laatste_cpi = float(laatste_rij["cpi"])
    laatste_cpia = float(laatste_rij["cpia"])

    macro = haal_macro_ramingen_op()
    cpb_val = macro["cpb_inflatie_pct"]
    rabo_val = macro["rabobank_inflatie_pct"]

    cbs_recent_jj = float(geldig_2025["cpi_jj"].dropna().tail
