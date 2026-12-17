# Postup práce, problémy a jejich řešení

Tabulky popisují, co se při vývoji pokazilo, proč a jak jsem to vyřešil. Chyby jsem nacházel testováním na vlastním telefonu a rozborem exportovaných JSON souborů a ladicího logu (`tracker_debug.log`).

## A. Android aplikace InstagramAnalyzer
Původní verzi aplikace vytvořil Google Gemini. Chyby jsem našel při testování na svém telefonu a opravu provedl Claude podle mých hlášení.

| # | Problém | Příčina | Řešení |
|---|---|---|---|
| 1 | Videa se náhodně pozastavovala a aplikace sama „komentovala“ | Služba rozbalovala popis klepnutím na souřadnice na obrazovce, které se mezitím posunuly | Místo klepnutí na souřadnice se klikne přímo na prvek (`ACTION_CLICK`) |
| 2 | Popis se u jednoho Reelu otevíral opakovaně | Služba nevěděla, že už popis otevřela | Stavový automat: po kliknutí se čeká a po spatření otevřeného popisu už se neklikne znovu |
| 3 | Popis se občas nezavřel | Instagram mění texty v dolním panelu (např. „Co si o tomhle myslíte?“ → „Zapojte se do konverzace…“), takže detekce panelu selhávala | Rozpoznávání podle stabilních znaků (např. „Odpovědět“, „Zveřejnit“, textové pole), zavření tlačítkem Zpět, ale jen pokud je panel otevřený |
| 4 | Některé popisy se neotevřely (jen hashtagy, nebo jen „Zobrazit víc“) | Kód hledal rozbalení jen u delšího textu | Přidána logika „potřebuje rozbalit“ a záložní čtení řádku s hashtagy |
| 5 | Do popisu se ukládala jména komentujících a texty rozhraní | Čtení všech textů v otevřeném panelu | Seznamy ignorovaných textů a přijímá se jen text od autora Reelu |
| 6 | Duplicitní nebo chybějící záznamy a screenshoty | Záznam vznikal při každém ztotožnění znovu, screenshot se pořizoval i s otevřeným popisem | Záznam má stabilní identitu (autor + počty sdílení a uložení), při návratu se navazuje, screenshot se pořizuje před otevřením popisu |
| 7 | Reel bez popisu měl jako popis komentář | Záložní čtení textů z komentářů | Pro Reel bez popisu se uloží prázdný popisek a jen screenshot |
| 8 | Aplikace vypadala jako „holá“ tlačítka | Výchozí rozhraní | Nové tmavé rozhraní (stav služby, statistiky, poslední Reels, export) a vlastní logo |

Výsledek posledního testu: 22 záznamů, žádné duplicity, 22 otevření popisu a 22 zavření, 2 Reels bez popisu.

## B. Webový dashboard MindScope
Původní verzi webu jsem vytvořil sám. Tyto problémy jsem odhalil při studiu kódu společně s Claudem, který je opravil.

| # | Problém | Řešení |
|---|---|---|
| 1 | Import ignoroval dobu sledování, autora, hashtagy a zvuk | Importér čte nová pole a ukládá je do databáze |
| 2 | Každý import smazal předchozí (historie se nehromadila) | Slučování podle stabilního klíče záznamu, vzniká nový nebo se aktualizuje existující |
| 3 | Limit 500 záznamů zahazoval ty nejnovější | Limit 5000, při překročení se berou nejnovější |
| 4 | Reels bez popisu dostaly text „Zobrazit víc“ | Prázdný popisek zůstane prázdný |
| 5 | 14 z 22 záznamů bez tématu | Více témat, česká klíčová slova a využití hashtagů (po úpravě 8 z 22) |
| 6 | Filtrování se dělalo až po načtení 100 záznamů, a pro každý záznam se volal samostatný dotaz | Filtrování přímo v databázi a kategorie se načítají jedním dotazem |
| 7 | Míchání UTC a místního času | Všude místní čas telefonu |
| 8 | Názvy souborů a témata se vkládaly do stránky bez ošetření (riziko XSS) | Funkce `esc()` pro všechny vkládané texty |
| 9 | Plotly se načítal z internetu | Knihovna je uložená lokálně, dashboard funguje offline |
| 10 | Ruční a budoucí AI kategorie by se přepsaly | Každá kategorie má původ (`rules`, `ai`, `manual`) a ruční nikdy nepřepisují pravidla |
| 11 | Kód byl v jednom souboru o ~1000 řádcích | Rozdělen na `topics`, `importer`, `analytics`, `insights`, `main` |

## C. Rozhodnutí o tom, jaká data ukládat
Z exportu aplikace záměrně **nepoužívám**: texty ostatních lidí (komentáře), identifikátory `reel_key` a `mentions`. Dashboard potřebuje: autora, popisek, hashtagy, dobu sledování, počet zhlédnutí, čas a volitelně zvuk. Vychází to ze zásady minimalizace dat.

## D. Co jsem se naučil
- Přístupnostní služby Androidu se nedají spolehlivě ovládat souřadnicemi, spolehlivější je práce s prvky rozhraní.
- Aplikace třetí strany mění texty a vzhled, takže detekce musí stát na stabilních znacích a musí se testovat na reálných datech.
- Data se musí identifikovat stabilním klíčem, jinak vznikají duplicity.
