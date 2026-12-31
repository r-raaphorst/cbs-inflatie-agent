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
