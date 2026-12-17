# InstagramAnalyzer (Android)

Aplikace v Kotlinu, která jako *přístupnostní služba* zaznamenává Instagram Reels, které na telefonu sleduji.

![Logo](../docs/img/logo.png)

<p>
<img src="../docs/img/app-hlavni.png" alt="Hlavní obrazovka" width="280">
<img src="../docs/img/app-export.png" alt="Export a poslední Reels" width="280">
</p>

*Původní verzi vytvořil Google Gemini, opravu, design, logo a dokončení funkcí Claude. Viz [poděkování](../README.md#6-poděkování-a-použití-ai).*

## Co zaznamenává
Pro každý Reel jeden záznam v `instagram_history.json`:

| Pole | Význam |
|---|---|
| `session` | jedinečné ID záznamu |
| `timestamp`, `last_seen` | kdy byl Reel poprvé a naposledy vidět |
| `author` | autor Reelu |
| `caption`, `has_description`, `caption_full` | popisek, zda nějaký byl, zda se podařilo přečíst celý |
| `hashtags` | hashtagy z popisku |
| `audio` | název zvuku (pokud ho Instagram ukazuje) |
| `watch_duration_sec`, `visits` | celková doba sledování a počet návratů |
| `screenshot` | název souboru se screenshotem |

## Jak to funguje
1. Služba je omezená jen na balíček `com.instagram.android` (v `accessibility_service_config.xml`).
2. Z obrazovky čte autora, popisek, hashtagy a zvuk.
3. Nový Reel se zapíše až po potvrzení (autor + počty sdílení a uložení), aby se nezapisovaly přechodné stavy.
4. Pokud je popisek zkrácený, služba **klikne přímo na prvek** „… / Zobrazit víc“, přečte celý text a panel zavře tlačítkem Zpět. Screenshot se pořizuje dříve, než se panel otevře.
5. Při návratu k Reelu se záznam naváže na starý.

Diagram: [../docs/img/diagram-app.png](../docs/img/diagram-app.png)

## Instalace
1. Otevři složku `android-app` v Android Studiu a sestav aplikaci (minSdk 24, snímání obrazovky vyžaduje Android 11+).
2. Nainstaluj do telefonu.
3. V aplikaci otevři nastavení přístupnosti a zapni službu *InstagramAnalyzer*.
4. Otevři Instagram a sleduj Reels. Přehled je vidět v aplikaci.
5. Tlačítkem exportu vytvoř ZIP (JSON + screenshoty + ladicí log) a nahraj JSON do dashboardu.

## Soukromí
- Data zůstávají v telefonu, aplikace neposílá nic na internet.
- Ukládají se jen údaje výše. Komentáře ostatních lidí se nepoužívají.
- Export obsahuje screenshoty Reels, tak ho nesdílej ani nedávej do veřejného repozitáře.

## Soubory
- `app/src/main/java/.../InstaTrackerService.kt` – přístupnostní služba (sběr dat)
- `app/src/main/java/.../MainActivity.kt` – rozhraní, statistiky, export
- `app/src/main/res/` – vzhled, barvy, ikony
