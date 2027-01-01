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
    resp.raise_for_status()
    df = pd.DataFrame(resp.json().get("value", []))

    if df.empty or "Perioden" not in df.columns:
        return pd.DataFrame(columns=["maand", "cpi_mm", "cpia_mm", "cpi_jj", "cpia_jj"])

    df = df[df["Perioden"].str.contains("MM", na=False)].copy()
    df["maand"] = df["Perioden"].str.replace("MM", "-")
    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")

    piv = df.pivot_table(
        index="maand", columns="Measure", values="Value", aggfunc="first"
    ).reset_index()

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
        "Zoek via Google Zoeken naar de meest recente macro-economische inflatieverwachtingen (jaarmutatie in procenten) "
        "voor Nederland voor 2027 en 2028 van deze 5 bronnen: "
        "1) CPB (Centraal Planbureau - CEP of MEV), "
        "2) DNB (De Nederlandsche Bank - Voorjaars- of Najaarsraming), "
        "3) Rabobank Research (Economisch Kwartaalbericht / inflatievooruitzichten), "
        "4) ING Research en/of ABN AMRO Group Economics, "
        "5) Trading Economics (Netherlands Inflation Rate Forecast - inclusief maand- en kwartaalpaden). "
        "Belangrijke regels: "
        "- Gebruik uitsluitend cijfers die je daadwerkelijk in recente publicaties vindt. Vul null in als een cijfer ontbreekt. "
        "- Geef in de toelichting per bron aan: het gevonden cijfer, of het om nationale CPI of Europese HICP gaat, de publicatiedatum van het rapport, en of deze bron een uitsplitsing per maand of kwartaal geeft. "
        "Geef het resultaat uitsluitend als een geldig JSON-object zonder markdown-opmaak met exact deze structuur: "
        '{"cpb": {"2027": null, "2028": null}, "dnb": {"2027": null, "2028": null}, '
        '"rabobank": {"2027": null, "2028": null}, "ing_abn": {"2027": null, "2028": null}, '
        '"trading_economics": {"2027": null, "2028": null, "pad": "Noteer hier de exacte maand- of kwartaalcijfers indien gevonden"}, '
        '"toelichting": "Gestructureerde analyse per bron (cijfer, CPI/HICP, publicatiedatum en beschikbaarheid maand-/kwartaaldata)"}'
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
        cpb_2027 = data.get("cpb", {}).get("2027")
        rabo_2027 = data.get("rabobank", {}).get("2027")
        
        return {
            "cpb_inflatie_pct": float(cpb_2027) if cpb_2027 is not None else 2.5,
            "rabobank_inflatie_pct": float(rabo_2027) if rabo_2027 is not None else 2.5,
            "alle_bronnen": data,
            "toelichting": str(data.get("toelichting", "Ramingen opgehaald via Gemini Search."))
        }
    except Exception as e:
        return {
            "cpb_inflatie_pct": 2.5,
            "rabobank_inflatie_pct": 2.5,
            "toelichting": f"Fallback gebruikt door parse-fout ({str(e)}): {ruwe_tekst}"
        }

def genereer_backtest(hist, geldig_2025, start_maand="2024-11"):
    """Eenmalige 1-maand-vooruit backtest zonder data leakage."""
    resultaat = []
    doel_rijen = geldig_2025[geldig_2025["maand"] >= start_maand].sort_values("maand")

    for _, doel in doel_rijen.iterrows():
        m_str = str(doel["maand"])
        m_num = int(m_str[5:7])

        # Alleen historie vóór de doelmaand gebruiken
        h_voor = hist[hist["maand"] < m_str].copy()
        g_voor = geldig_2025[geldig_2025["maand"] < m_str].sort_values("maand")
        if g_voor.empty or h_voor.empty:
            continue

        vorige = g_voor.iloc[-1]
        vorige_cpi = float(vorige["cpi"])
        vorige_cpia = float(vorige["cpia"])

        # Seizoensgemiddelde voor deze maand op basis van data vóór m_str
        seizoen_m = h_voor[h_voor["maand_num"] == m_num]["cpi_mm"].dropna()
        gem_mm = float(seizoen_m.mean()) if not seizoen_m.empty else 0.2
        std_mm = float(seizoen_m.std()) if len(seizoen_m) > 2 else 0.25

        # Recente 3-maands trend bijsturing + 24-maands CPI vs CPI-A verschil
        recent_jj = g_voor["cpi_jj"].dropna().tail(3)
        doel_jj = float(recent_jj.mean()) if not recent_jj.empty else 2.5
        seizoen_alle = h_voor.groupby("maand_num")["cpi_mm"].mean().to_dict()
        som_seizoen = sum(seizoen_alle.get(m, 0.2) for m in range(1, 13))
        correctie = (doel_jj - som_seizoen) / 12.0

        recent_diff = h_voor.dropna(subset=["cpi_mm", "cpia_mm"]).tail(24)
        cpia_trend = float((recent_diff["cpi_mm"] - recent_diff["cpia_mm"]).mean()) if not recent_diff.empty else 0.02

        m_groei = (gem_mm + correctie) / 100.0
        m_min = (gem_mm + correctie - std_mm) / 100.0
        m_max = (gem_mm + correctie + std_mm) / 100.0

        cpi_verw = vorige_cpi * (1 + m_groei)
        cpia_verw = vorige_cpia * (1 + m_groei - (cpia_trend / 100.0))

        resultaat.append({
            "maand": m_str,
            "cpi_verwacht": round(cpi_verw, 2),
            "cpi_ondergrens": round(vorige_cpi * (1 + m_min), 2),
            "cpi_bovengrens": round(vorige_cpi * (1 + m_max), 2),
            "cpia_verwacht": round(cpia_verw, 2),
            "cpia_ondergrens": round(vorige_cpia * (1 + m_min - (cpia_trend / 100.0)), 2),
            "cpia_bovengrens": round(vorige_cpia * (1 + m_max - (cpia_trend / 100.0)), 2),
            "consensus_percentage": 0.0
        })

    return resultaat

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

    cbs_recent_jj = float(geldig_2025["cpi_jj"].dropna().tail(3).mean()) if not geldig_2025["cpi_jj"].dropna().empty else (cpb_val + rabo_val) / 2.0

    bronnen_lijst = [cpb_val, rabo_val, cbs_recent_jj]
    doel_jaarinflatie_verw = (0.4 * cpb_val) + (0.4 * rabo_val) + (0.2 * cbs_recent_jj)
    doel_jaarinflatie_min = min(bronnen_lijst)
    doel_jaarinflatie_max = max(bronnen_lijst)

    verschil = abs(cpb_val - rabo_val)
    consensus_pct = max(0.0, min(100.0, round(100.0 - (verschil * 25.0), 1)))

    som_seizoen = sum(seizoen.get(m, 0.2) for m in range(1, 13))
    correctie_verw = (doel_jaarinflatie_verw - som_seizoen) / 12.0
    correctie_min = (doel_jaarinflatie_min - som_seizoen) / 12.0
    correctie_max = (doel_jaarinflatie_max - som_seizoen) / 12.0

    actuele_voorspelling = []
    laatste_datum = pd.to_datetime(laatste_maand + "-01")
    huidige_cpi = laatste_cpi
    huidige_cpia = laatste_cpia

    for i in range(1, 13):
        doel_datum = laatste_datum + pd.DateOffset(months=i)
        m_str = doel_datum.strftime("%Y-%m")
        m_num = doel_datum.month

        m_groei_verw = (seizoen.get(m_num, 0.2) + correctie_verw) / 100.0
        m_groei_min = (seizoen.get(m_num, 0.2) + correctie_min) / 100.0
        m_groei_max = (seizoen.get(m_num, 0.2) + correctie_max) / 100.0

        huidige_cpi = huidige_cpi * (1 + m_groei_verw)
        cpi_min = huidige_cpi * (1 + (m_groei_min - m_groei_verw))
        cpi_max = huidige_cpi * (1 + (m_groei_max - m_groei_verw))

        cpia_groei_verw = m_groei_verw - (cpia_verschil_trend / 100.0)
        huidige_cpia = huidige_cpia * (1 + cpia_groei_verw)
        cpia_min = huidige_cpia * (1 + (m_groei_min - m_groei_verw))
        cpia_max = huidige_cpia * (1 + (m_groei_max - m_groei_verw))

        actuele_voorspelling.append({
            "maand": m_str,
            "cpi_verwacht": round(huidige_cpi, 2),
            "cpi_ondergrens": round(cpi_min, 2),
            "cpi_bovengrens": round(cpi_max, 2),
            "cpia_verwacht": round(huidige_cpia, 2),
            "cpia_ondergrens": round(cpia_min, 2),
            "cpia_bovengrens": round(cpia_max, 2),
            "consensus_percentage": consensus_pct
        })

    output_pad = "voorspelling.json"
    if os.path.exists(output_pad):
        with open(output_pad, "r", encoding="utf-8") as f:
            bestaande_data = json.load(f)
    else:
        bestaande_data = {"archief": []}

    peildatum = datetime.now().strftime("%Y-%m-%d")

    archief = [item for item in bestaande_data.get("archief", []) if item.get("peildatum") != peildatum]
    archief.append({
        "peildatum": peildatum,
        "bronnen": macro,
        "consensus_percentage": consensus_pct,
        "voorspelling": actuele_voorspelling
    })

    werkelijk_map = df_2025.set_index("maand")[["cpi", "cpia"]].to_dict("index")
    for snap in archief:
        for v in snap["voorspelling"]:
            w = werkelijk_map.get(v["maand"])
            v["cpi_werkelijk"] = round(w["cpi"], 2) if w and pd.notna(w["cpi"]) else None
            v["cpia_werkelijk"] = round(w["cpia"], 2) if w and pd.notna(w["cpia"]) else None

    # Werkelijke CBS-cijfers vanaf november 2024 exporteren voor Excel (mutaties als decimaal/percentage)
    werkelijke_cbs = []
    df_vanaf = df_2025[df_2025["maand"] >= "2024-11"].dropna(how="all", subset=["cpi", "cpia"]).sort_values("maand")
    for _, rij in df_vanaf.iterrows():
        werkelijke_cbs.append({
            "maand": str(rij["maand"]),
            "cpi": round(float(rij["cpi"]), 2) if pd.notna(rij["cpi"]) else None,
            "cpia": round(float(rij["cpia"]), 2) if pd.notna(rij["cpia"]) else None,
            "cpi_mm": round(float(rij["cpi_mm"]) / 100.0, 6) if pd.notna(rij["cpi_mm"]) else None,
            "cpia_mm": round(float(rij["cpia_mm"]) / 100.0, 6) if pd.notna(rij["cpia_mm"]) else None,
            "cpi_jj": round(float(rij["cpi_jj"]) / 100.0, 6) if pd.notna(rij["cpi_jj"]) else None,
            "cpia_jj": round(float(rij["cpia_jj"]) / 100.0, 6) if pd.notna(rij["cpia_jj"]) else None,
        })

    backtest = genereer_backtest(hist, geldig_2025, start_maand="2024-11")
    
    eindresultaat = {
        "laatst_bijgewerkt": peildatum,
        "laatst_bekende_cbs_maand": laatste_maand,
        "bronnen_info": macro,
        "consensus_percentage": consensus_pct,
        "werkelijke_cbs": werkelijke_cbs,
        "backtest": backtest,
        "actuele_voorspelling": actuele_voorspelling,
        "archief": archief[-24:]
    }

    with open(output_pad, "w", encoding="utf-8") as f:
        json.dump(eindresultaat, f, indent=2, ensure_ascii=False)

    print("Voorspelling succesvol opgeslagen in voorspelling.json!")


if __name__ == "__main__":
    genereer_voorspelling()
