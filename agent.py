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
        "\$filter": "Bestedingscategorieen eq 'T001112' and (Measure eq 'M000215' or Measure eq 'M000216' or Measure eq 'M000241' or Measure eq 'M000242' or Measure eq 'M000238' or Measure eq 'M000239')",
        "\$select": "Perioden,Measure,Value"
    }
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json().get("value", [])

    if not data:
        test_resp = requests.get(url, params={"\$top": 5}, timeout=30)
        raise ValueError(
            f"Geen data ontvangen van CBS 86141NED met huidige filter. "
            f"Voorbeeld van API-structuur: {test_resp.json().get('value', [])[:1]}"
        )

    df = pd.DataFrame(data)
    df = df[df["Perioden"].str.contains("MM", na=False)].copy()
    df["maand"] = df["Perioden"].str.replace("MM", "-")
    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")

    piv = df.pivot_table(
        index="maand", columns="Measure", values="Value", aggfunc="first"
    ).reset_index()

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
        "\$filter": f"Bestedingscategorieen eq 'T001112' and ({filter_codes})",
        "\$select": "Perioden,Measure,Value"
    }
    resp = requests.get(obs_url, params=params, timeout=30)
    resp.raise_for
