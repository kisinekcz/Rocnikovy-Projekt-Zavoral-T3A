# Analýza sledování Instagram Reels (InstagramAnalyzer + MindScope)

Ročníkový projekt, 1. pololetí.
**Autor:** Kryštof Zavoral, třída T3A
**Termín odevzdání:** 18. 12. 2026

<p align="center"><img src="docs/img/logo.png" alt="Logo aplikace" width="160"></p>

## Obsah
1. [Cíl projektu](#1-cíl-projektu)
2. [Současný stav](#2-současný-stav)
3. [Jak to celé funguje](#3-jak-to-celé-funguje)
4. [Členové](#4-členové)
5. [Plán na 2. pololetí](#5-plán-na-2-pololetí)
6. [Poděkování a použití AI](#6-poděkování-a-použití-ai)
7. [Použité nástroje a citace](#7-použité-nástroje-a-citace)
8. [Struktura repozitáře](#8-struktura-repozitáře)

## 1. Cíl projektu
Vytvořit vlastní nástroj, který mi ukáže, **čemu na Instagramu věnuji pozornost**: jaká témata sleduji, jak dlouho se u videí (Reels) zdržím a kolik jich jen přeskočím.

Projekt má dvě části:

| Část | Co dělá | Technologie |
|---|---|---|
| **InstagramAnalyzer** (Android aplikace) | Na telefonu zaznamenává, jaké Reels sleduji: autor, popisek, hashtagy, zvuk, doba sledování a screenshot. Výsledek ukládá do souboru JSON. | Kotlin, Android Accessibility API |
| **MindScope** (webový dashboard) | Načte JSON z aplikace, uloží ho do databáze, určí témata a zobrazí přehledy a grafy. | Python, FastAPI, SQLite, JavaScript, Plotly |

**Cíl ve stylu zadání:** Navrhněte a naprogramujte aplikaci pro Android, která bez zásahu do chování uživatele zaznamenává sledované Reels, a webový dashboard, který z těchto záznamů vytvoří přehled témat a času stráveného sledováním. V druhém pololetí doplňte automatickou kategorizaci pomocí lokální AI (rozpoznání textu a obrazu).

**Důležitá zásada:** všechna data zůstávají lokálně na mém telefonu a počítači. Nic se neposílá na internet. Do repozitáře jsem nedával žádná svá reálná data, jen vymyšlená ukázková (`docs/sample-data/`).

## 2. Současný stav

### 2.1 Android aplikace InstagramAnalyzer – hotovo a funkční
- Běží jako *přístupnostní služba* a čte text na obrazovce, pouze když je otevřený Instagram (`com.instagram.android`).
- Pro každý Reel zapisuje: autora, popisek, hashtagy, zvuk, dobu sledování, počet zhlédnutí, čas a screenshot.
- **Jeden záznam na jeden Reel**: když se k Reelu vrátím, záznam se naváže na původní a čas se sčítá.
- Zkrácený popisek **sám rozbalí a zase zavře** a screenshot pořídí dřív, než se popis otevře.
- Pokud Reel nemá popis, uloží se prázdný popisek a jen screenshot. Komentáře se nikdy nepoužijí jako popis.
- Data lze exportovat do ZIP souboru (JSON + screenshoty + ladicí log).
- Vlastní tmavé rozhraní a logo (lupa s přehrávacím trojúhelníkem).

![Logo](docs/img/logo.png)

Aplikace na telefonu (jména autorů v seznamu jsou ze soukromí zakrytá):

<p>
<img src="docs/img/app-hlavni.png" alt="Hlavní obrazovka aplikace" width="300">
<img src="docs/img/app-export.png" alt="Export dat a poslední Reels" width="300">
</p>

Podrobnosti: [android-app/README.md](android-app/README.md)

### 2.2 Webový dashboard MindScope (verze 0.2) – hotovo a funkční
- **Import** JSON z aplikace: načítá dobu sledování, autora, hashtagy, zvuk i informaci, zda měl Reel popis. Před importem je povinný souhlas, náhled souboru je volitelný.
- **Slučování místo mazání:** stejný záznam se při dalším importu aktualizuje, nevzniká duplicita a historie roste.
- **Témata** určují pravidla podle klíčových slov a hashtagů (14 témat, např. Gaming, Sports, Food, Animals).
- **Přehled pozornosti:** celkový čas, průměr na Reel, podíl rychle přeskočených (do 4 s) a opravdu sledovaných (od 10 s), témata podle času, hodiny dne, tvůrci s nejvíce času, hashtagy a týdenní vývoj. Změřená fakta jsou oddělena od odhadů.
- Filtr podle tématu a typu média, detail záznamu, historie importů, smazání dat.
- 31 automatických testů, databáze se při startu sama upgraduje.

Screenshoty z ukázkových dat:

![Celý dashboard](docs/img/dashboard-cely.png)
![Přehled pozornosti](docs/img/dashboard-pozornost.png)
![Témata a aktivita](docs/img/dashboard-temata.png)
![Import](docs/img/dashboard-import.png)
![Detail záznamu](docs/img/dashboard-detail.png)

Podrobnosti: [web-dashboard/README.md](web-dashboard/README.md)

### 2.3 Co ještě není hotovo
- Kategorizace pomocí AI (viz [plán](#5-plán-na-2-pololetí)). Teď se témata určují jen pravidly, takže zhruba třetina Reels zůstává bez tématu (v mém posledním exportu 8 z 22).
- Screenshoty se v dashboardu zatím nezobrazují.
- Dashboard je jednouživatelský lokální prototyp, bez přihlášení.

## 3. Jak to celé funguje

Tok dat:

![Tok dat](docs/img/diagram-tok-dat.png)

Postup aplikace při jednom Reelu:

![Postup aplikace](docs/img/diagram-app.png)

Databáze dashboardu:

![Databáze](docs/img/diagram-db.png)

Podrobný popis problémů, které jsem řešil, najdeš v [docs/PROBLEMY-A-RESENI.md](docs/PROBLEMY-A-RESENI.md).

## 4. Členové
Projekt zpracovávám sám.
- Kryštof Zavoral (T3A)

## 5. Plán na 2. pololetí
1. **Kategorizace pomocí lokální AI.** Postup: rozpoznání textu ze screenshotů (OCR), poté zařazení do témat malým jazykovým modelem. Pro Reels bez textu doplnit model, který rozumí obrazu. Vše poběží lokálně a v dávkách přes noc (počítač: Intel i7-8565U, 16 GB RAM, bez výkonné grafiky, takže na CPU).
2. Ručně označit asi 30 Reels a změřit, jak je AI přesná.
3. Možnost ručně opravit téma u záznamu (ruční označení má vždy přednost).
4. Zobrazení screenshotů v dashboardu.
5. Dokončit dokumentaci a natočit **video** (cca 10 min) o tom, jak vše funguje.
6. Zkusit odevzdat finální podobu do 15. 1.

## 6. Poděkování a použití AI
Na projektu jsem pracoval sám. Při práci mi pomáhaly **AI nástroje: Claude (Anthropic), Google Gemini a ChatGPT (OpenAI)**. Kód jsem psal a upravoval v Android Studiu a v editoru Cursor, dokumentace a verze jsou na GitHubu.

**S čím pomáhaly:**
- **Google Gemini:** vytvoření původní verze mobilní aplikace InstagramAnalyzer. Programovací jazyk Kotlin neovládám, proto jsem ji nechal napsat AI.
- **Claude:** oprava mobilní aplikace (problémy popsané v [docs/PROBLEMY-A-RESENI.md](docs/PROBLEMY-A-RESENI.md)), její nový design a logo a dokončení funkcí. Dále drobné opravy webu a několik nových funkcí (čtení nových polí z exportu, slučování importů, statistiky pozornosti, testy, rozdělení kódu na moduly) a sestavení této dokumentace.
- **ChatGPT (OpenAI):** dílčí pomoc při práci na projektu.

**Moje práce:**
- **Webový dashboard MindScope:** původní verzi jsem celou vytvořil já (databáze, import, témata, grafy, rozhraní).
- **Zadání a nápad** celého projektu a rozhodnutí, jaká data se mají zaznamenávat a jaká jsou zbytečná.
- **Testování aplikace na vlastním telefonu** a hlášení chyb z reálného používání (např. popisek se nezavřel, Reel se zapsal dvakrát, popis se u některého Reelu neotevřel). Podle nich se aplikace opravovala.
- **Volba lokálního zpracování** dat kvůli soukromí.

Další lidé mi s projektem nepomáhali.

## 7. Použité nástroje a citace
Seznam zdrojů je v [docs/CITACE.md](docs/CITACE.md).

## 8. Struktura repozitáře
```
├── README.md                 hlavní dokumentace (tento soubor)
├── android-app/              zdrojový kód Android aplikace (Kotlin)
├── web-dashboard/            webový dashboard (FastAPI + SQLite + Plotly)
└── docs/
    ├── PROBLEMY-A-RESENI.md  postup práce, problémy a jejich řešení
    ├── CITACE.md             citace a doporučená literatura
    ├── img/                  screenshoty, logo a diagramy
    ├── sample-data/          vymyšlená ukázková data
    └── *.mmd                 zdroje diagramů (Mermaid)
```
