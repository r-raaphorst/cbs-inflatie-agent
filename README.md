# CBS Inflatie Agent

Deze repository verzamelt dagelijks automatisch de nieuwste Nederlandse inflatiecijfers (CPI en CPI afgeleid) en macro-economische ramingen, en berekent op basis daarvan een 12-maandsvoorspelling. Alle uitkomsten worden opgeslagen in `voorspelling.json`.

## Wat de agent doet
* **CBS-data ophalen:** Leest de officiële maandreeksen uit de CBS OData API (`86141NED` voor 2025=100 en `83131NED` voor 2015=100, totaal bestedingen `T001112`). De volledige historie wordt gebruikt om seizoenspatronen en het verschil tussen CPI en CPI-A te bepalen.
* **Macro-ramingen verzamelen:** Haalt via Gemini (`gemini-3.5-flash-lite`) met Google Search de meest recente inflatieverwachtingen voor Nederland op van het CPB en Rabobank Research.
* **Voorspelling & bandbreedte:** Combineert de seizoenspatronen met de macro-ramingen en recente CBS-cijfers tot een maandelijkse 12-maands vooruitblik (verwachte waarde, ondergrens, bovengrens en consensuspercentage).
  De voorspellingen worden samengesteld op basis van de volgende bronnen:
  * **CBS (Centraal Bureau voor de Statistiek):** Officiële CPI- en CPI-afgeleid maandreeksen via de OData API (`86141NED` voor 2025=100 en `83131NED` voor 2015=100, 
      totaal bestedingen `T001112`).
  * **CPB (Centraal Planbureau):** Actuele macro-economische inflatieramingen (CPI) voor Nederland.
  * **Rabobank Research (RaboResearch):** Actuele inflatieverwachtingen voor Nederland (HICP/CPI) uit de meest recente kwartaal- en sectorprognoses.
*De macro-ramingen van CPB en Rabobank worden bij elke run automatisch opgehaald en toegelicht via Google Search in `bronnen_info` binnen `voorspelling.json`.*
* **Backtest:** Berekent een eenmalige 1-maand-vooruit backtest vanaf november 2024 (zonder vooruitblik) om de modelafwijking te kunnen vergelijken met de werkelijke CBS-cijfers.
* **Automatische run:** Draait via GitHub Actions dagelijks om 06:00 UTC (`.github/workflows/run_agent.yml`) en werkt `voorspelling.json` automatisch bij.

## Waarvoor de gegevens worden gebruikt
`voorspelling.json` dient als centraal bronbestand voor een **Excel-werkboek (`tabel-CBS`)**. Via een VBA-macro (`Alles_Importeren_Van_GitHub`) worden in één keer alle gegevens vanaf november 2024 geïmporteerd:
* `werkelijke_cbs`: officiële CBS-indexen, maand- en jaarmutaties (kolommen `B, C, E, F, G, H`).
* `backtest`: historische modelwaarden vanaf november 2024 ter evaluatie van de nauwkeurigheid (kolommen `AD–AJ`).
* `actuele_voorspelling`: de actuele 12-maandsvoorspelling (kolommen `AD–AJ`).

Voor maanden waarin het CBS nog geen definitieve waarde heeft gepubliceerd, plaatst Excel in kolommen `B` en `C` automatisch een verwijzende formule naar de voorspelling. Zodra een nieuw CBS-cijfer beschikbaar is, wordt de formule bij de volgende import overschreven door de werkelijke waarde.
