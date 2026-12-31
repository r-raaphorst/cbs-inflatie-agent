mport os
import json
import datetime
import requests
import pandas as pd
import numpy as np
from google import genai
from google.genai import types
def haal_cbs_data(tabel_id):
base_url = f"cbs.nl{tabel_id}"
# Haal definities op om de juiste codes te matchen
measures = requests.get(f"{base_url}/MeasureCodes").json().get("value", [])
periods = requests.get(f"{base_url}/PeriodenCodes").json().get("value", [])
# Filter alleen maandcijfers (formaat bijv. 2025MM01) en totaal alle bestedingen
period_map = {p["Identifier"]: p["Title"] for p in periods if "MM" in p["Identifier"]}

# Zoek de juiste MeasureCodes voor CPI, CPI-A en mutaties
measure_map = {}
for m in measures:
titel = m["Title"].lower()
ident = m["Identifier"]
if ident in ["M000215", "M000216", "M000241", "M000242", "M000238", "M000239"]:
measure_map[ident] = ident
elif "consumentenprijsindex" in titel and "afgeleid" not in titel and "mutatie" not in titel:
measure_map["CPI"] = ident
elif "afgeleide" in titel and "mutatie" not in titel:
measure_map["CPIA"] = ident
elif "maandmutatie" in titel and "afgeleid" not in titel:
measure_map["MM_CPI"] = ident
elif "maandmutatie" in titel and "afgeleid" in titel:
measure_map["MM_CPIA"] = ident
elif "jaarmutatie" in titel and "afgeleid" not in titel:
measure_map["JM_CPI"] = ident
elif "jaarmutatie" in titel and "afgeleid" in titel:
measure_map["JM_CPIA"] = ident

# Haal observaties op (filter op Totaal bestedingen = 000000)
obs_url = f"{base_url}/Observations?$filter=Bestedingscategorieen eq '000000'"
resp = requests.get(obs_url).json()
data = resp.get("value", [])
while "@odata.nextLink" in resp:
resp = requests.get(resp["@odata.nextLink"]).json()
data.extend(resp.get("value", []))
rows = []
for item in data:
per = item.get("Perioden")
if per in period_map:
rows.append({
"Perioden": per,
"Measure": item.get("Measure"),
"Value": item.get("Value")
})
df = pd.DataFrame(rows)
if df.empty:
return pd.DataFrame()
df_piv = df.pivot(index="Perioden", columns="Measure", values="Value").reset_index()

# Hernoem kolommen naar standaard namen
rename_dict = {}
if "M000215" in df_piv.columns: rename_dict["M000215"] = "CPI"
elif "CPI" in measure_map: rename_dict[measure_map["CPI"]] = "CPI"
if "M000216" in df_piv.columns: rename_dict["M000216"] = "CPIA"
elif "CPIA" in measure_map: rename_dict[measure_map["CPIA"]] = "CPIA"
if "M000241" in df_piv.columns: rename_dict["M000241"] = "MM_CPI"
elif "MM_CPI" in measure_map: rename_dict[measure_map["MM_CPI"]] = "MM_CPI"
if "M000242" in df_piv.columns: rename_dict["M000242"] = "MM_CPIA"
elif "MM_CPIA" in measure_map: rename_dict[measure_map["MM_CPIA"]] = "MM_CPIA"
if "M000238" in df_piv.columns: rename_dict["M000238"] = "JM_CPI"
elif "JM_CPI" in measure_map: rename_dict[measure_map["JM_CPI"]] = "JM_CPI"
if "M000239" in df_piv.columns: rename_dict["M000239"] = "JM_CPIA"
elif "JM_CPIA" in measure_map: rename_dict[measure_map["JM_CPIA"]] = "JM_CPIA"
df_piv = df_piv.rename(columns=rename_dict)
df_piv["Jaar"] = df_piv["Perioden"].str[:4].astype(int)
df_piv["Maand"] = df_piv["Perioden"].str[6:8].astype(int)
df_piv["Datum"] = df_piv["Perioden"].str[:4] + "-" + df_piv["Perioden"].str[6:8]
return df_piv.sort_values("Datum").reset_index(drop=True)

def haal_externe_ramingen():
client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
vandaag = datetime.date.today().strftime("%Y-%m-%d")
prompt = f"""
Datum vandaag: {vandaag}.
Zoek de meest recente officiële macro-economische inflatieverwachtingen (CPI jaar-op-jaar in %) voor Nederland voor het komende jaar op van:
1. Het Centraal Planbureau (CPB) - bijv. CEP, MEV of recente raming.
2. Rabobank Research - bijv. Kwartaalbericht of recente inflatie-update.
Geef het antwoord UITSLUITEND als een geldig JSON-object zonder markdown-opmaak, met exact deze structuur:
{{
"cpb_inflatie_pct": 2.5,
"rabobank_inflatie_pct": 2.7,
"toelichting": "Korte samenvatting van de gebruikte CPB en Rabobank ramingen en publicatiedatum."
}}

    # 7. Voorspel 12 maanden vooruit vanaf de laatst bekende maand
    actuele_voorspelling = []
    laatste_datum = pd.to_datetime(laatste_maand + "-01")
    huidige_cpi = laatste_cpi
    huidige_cpia = laatste_cpia

    for i in range(1, 13):
        doel_datum = laatste_datum + pd.DateOffset(months=i)
        m_str = doel_datum.strftime("%Y-%m")
        m_num = doel_datum.month

        # Verwachte maandmutatie (seizoenspatroon + correctie naar macro-anker)
        m_groei_verw = (seizoen.get(m_num, 0.2) + correctie_verw) / 100.0
        m_groei_min = (seizoen.get(m_num, 0.2) + correctie_min) / 100.0
        m_groei_max = (seizoen.get(m_num, 0.2) + correctie_max) / 100.0

        huidige_cpi = huidige_cpi * (1 + m_groei_verw)
        cpi_min = huidige_cpi * (1 + (m_groei_min - m_groei_verw))
        cpi_max = huidige_cpi * (1 + (m_groei_max - m_groei_verw))

        # CPI-A volgt de groei van CPI minus het historische belastingverschil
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

    # 8. Bestaand archief inladen (indien aanwezig) voor backtesting
    output_pad = "voorspelling.json"
    if os.path.exists(output_pad):
        with open(output_pad, "r", encoding="utf-8") as f:
            bestaande_data = json.load(f)
    else:
        bestaande_data = {"archief": []}

    peildatum = datetime.now().strftime("%Y-%m-%d")
    
    # Voeg nieuwe snapshot toe aan archief (voorkom dubbele op dezelfde dag)
    archief = [item for item in bestaande_data.get("archief", []) if item.get("peildatum") != peildatum]
    archief.append({
        "peildatum": peildatum,
        "bronnen": macro,
        "consensus_percentage": consensus_pct,
        "voorspelling": actuele_voorspelling
    })

    # Koppel werkelijke CBS-cijfers aan eerdere voorspellingen in het archief
    werkelijk_map = df_2025.set_index("maand")[["cpi", "cpia"]].to_dict("index")
    for snap in archief:
        for v in snap["voorspelling"]:
            w = werkelijk_map.get(v["maand"])
            v["cpi_werkelijk"] = round(w["cpi"], 2) if w and pd.notna(w["cpi"]) else None
            v["cpia_werkelijk"] = round(w["cpia"], 2) if w and pd.notna(w["cpia"]) else None

    # 9. Alles opslaan in voorspelling.json
    eindresultaat = {
        "laatst_bijgewerkt": peildatum,
        "laatst_bekende_cbs_maand": laatste_maand,
        "bronnen_info": macro,
        "consensus_percentage": consensus_pct,
        "actuele_voorspelling": actuele_voorspelling,
        "archief": archief[-24:] # Bewaar de laatste 24 snapshots
    }

    with open(output_pad, "w", encoding="utf-8") as f:
        json.dump(eindresultaat, f, indent=2, ensure_ascii=False)

    print("Voorspelling succesvol opgeslagen in voorspelling.json!")

if __name__ == "__main__":
    genereer_voorspelling()
