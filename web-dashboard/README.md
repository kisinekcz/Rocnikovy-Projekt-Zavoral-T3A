# MindScope (webový dashboard)

Lokální webová aplikace (FastAPI + SQLite + JavaScript + Plotly), která zpracuje JSON export z aplikace [InstagramAnalyzer](../android-app/README.md) a ukáže, čemu věnuji pozornost.

![Dashboard](../docs/img/dashboard-cely.png)

*Screenshoty jsou z vymyšlených ukázkových dat (`../docs/sample-data/sample_export.json`).*

## Spuštění (Windows)
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py -m uvicorn app.main:app --reload
```
Pak otevři http://127.0.0.1:8000 (dokumentace API na `/docs`).
Pro vyzkoušení nahraj `../docs/sample-data/sample_export.json`.

## Co umí
- Import JSON z aplikace i obyčejného Instagram exportu (s povinným souhlasem)
- Slučování importů bez duplicit, historie se hromadí
- Určení témat podle pravidel (`app/topics.py`, 14 témat)
- Statistiky pozornosti: čas, přeskočené a sledované Reels, témata podle času, hodiny dne, tvůrci, hashtagy, týdenní vývoj
- Filtr, detail záznamu, historie importů, smazání dat

## Struktura
| Soubor | Úloha |
|---|---|
| `app/main.py` | API a routy |
| `app/importer.py` | čtení a čištění exportů |
| `app/topics.py` | témata a pravidla |
| `app/analytics.py` | statistiky pozornosti |
| `app/insights.py` | textové shrnutí témat |
| `app/models.py`, `app/database.py` | databáze (SQLite), automatický upgrade sloupců |
| `static/` | rozhraní, grafy (Plotly je uložený lokálně) |
| `tests/` | automatické testy |

## API
`GET /api/summary`, `GET /api/posts`, `GET /api/topics`, `GET /api/analytics`, `GET /api/imports`, `POST /api/import/instagram`, `POST /api/import/instagram/preview`, `POST /api/demo-data`, `DELETE /api/imports`

## Testy
```powershell
py -m pytest tests
```

## Omezení
- Lokální prototyp pro jednoho uživatele, bez přihlášení.
- Témata zatím určují jen klíčová slova a hashtagy, takže se mohou mýlit a část Reels zůstane bez tématu. V 2. pololetí přibude lokální AI (OCR + jazykový model). Ruční a AI kategorie už databáze rozlišuje (`origin`).
- Databáze `mindscope.db` obsahuje osobní data. Je v `.gitignore` a nesmí do repozitáře.

## Plány
Viz [ROADMAP.txt](ROADMAP.txt) (původní plán fází) a [hlavní README](../README.md#5-plán-na-2-pololetí).
