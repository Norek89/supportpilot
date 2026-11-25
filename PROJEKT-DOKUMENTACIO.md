# SupportPilot – projektdokumentáció (magyar)

> *Interne Projektdokumentation auf Ungarisch für den Projektinhaber. Die übrige Dokumentation
> ist deutsch (siehe `README.md` und `docs/`).*
>
> Belső, magyar nyelvű összefoglaló a projekt tulajdonosának. A GitHubon minden más dokumentum
> németül készül (ezt a CLAUDE.md írja elő); ez a fájl a tulajdonos kérésére kivétel.
> Minden fázis végén frissül.
>
> Utolsó frissítés: 2026-11-25 · Állapot: **10. fázis kész** – `v1.3.0` (kereső és értesítések)
> Repó (privát): https://github.com/Norek89/supportpilot

---

## 1. Mi ez a termék, egy mondatban?

Egy **több cég által egyszerre használható (multi-tenant) AI ügyfélszolgálati asszisztens**
német kis- és középvállalkozásoknak. A cég feltölti a saját tudását (PDF, szöveg, GYIK), a
weboldalára beilleszt egy chat-ablakot, és az AI **kizárólag a cég saját anyagaiból** válaszol az
ügyfeleknek. Ha nem talál biztos választ, **nem találgat**, hanem átadja a beszélgetést egy élő
munkatársnak, és jegyet (ticketet) nyit.

## 2. Mire lesz képes? (MVP – az első eladható verzió)

| Terület | Képesség | Kinek szól |
|---|---|---|
| Fiókok | Cégregisztráció, belépés, e-mail-megerősítés, jelszó-visszaállítás, szerepkörök (superadmin, cégadmin, operátor) | mindenki |
| Tudásbázis | Fájlfeltöltés (PDF, TXT), GYIK-bejegyzések, automatikus feldolgozás, törlés/újraindexelés | cégadmin |
| Chat-widget | Egy sor JavaScript a cég weboldalára; az AI forrásokra hivatkozva válaszol | a cég ügyfelei |
| Átadás emberre | Operátori beérkező lista, élő átvétel, jegyállapotok (nyitott, függőben, megoldva) | operátor |
| Irányítópult | Beszélgetések, megoldási arány, **megválaszolatlan kérdések** (hol hiányos a tudásbázis) | cégadmin |
| Platformadmin | Cégek listája, használat, cég letiltása | a platform tulajdonosa (Ön) |
| GDPR | Cégenkénti adatexport és teljes törlés, beállítható adatmegőrzési idő, német jogi sablonok | mindenki |

**Szándékosan kimarad az MVP-ből:** WhatsApp/Instagram/e-mail csatorna, számlázás (Stripe),
saját szerveren futó nyelvi modell. A kód úgy készül, hogy ezek később átírás nélkül
hozzáadhatók legyenek (erre szolgál a „csatorna-adapter” és a „szolgáltató-interfész”).

## 3. Hogyan működik? (egyszerűen)

```
Ügyfél kérdez a widgetben
        │
        ▼
A rendszer a kérdést "számsorrá" alakítja (embedding), és megkeresi a cég
tudásbázisában a legjobban hasonlító szövegrészleteket – CSAK az adott cég adatai között.
        │
        ├── Ha a legjobb találat is gyenge (küszöb alatt) ──► NEM kérdezzük az AI-t.
        │        Átadás embernek + jegy + "tudáshiány" bejegyzés az irányítópultra.
        │
        └── Ha jó a találat ──► Az AI (Claude) CSAK ezekből a részletekből fogalmaz választ.
                 Elmentjük, mely részletekből dolgozott (visszakövethetőség).
```

Miért így? Mert az AI saját „magabiztosság-becslésében” nem lehet megbízni; a keresés
pontszáma viszont mérhető és beállítható. Így a rendszer inkább embert hív, mint hogy
kitaláljon valamit – ez egy cég ügyfélszolgálatánál létfontosságú.

## 4. Architektúra – miből épül fel?

| Rész | Technológia | Feladata |
|---|---|---|
| Backend (API) | Python 3.12, FastAPI | Minden üzleti logika, hitelesítés, AI-hívás |
| Adatbázis | PostgreSQL 16 + pgvector | Adatok és a szöveg-"számsorok" (vektorok) tárolása |
| Háttérfeladatok | Celery + Redis | Dokumentumfeldolgozás, adatmegőrzés, export |
| Admin felület | Next.js, TypeScript, Tailwind, next-intl | Cégadmin, operátor és platformadmin felület (német/angol) |
| Widget | Függőség nélküli JavaScript | A cég weboldalába ágyazott chat |
| Futtatás | Docker, docker-compose, Caddy | Helyi fejlesztés és EU-s (Hetzner) szerver |

**Moduláris monolit:** egy alkalmazás, jól elválasztott modulokkal. Miért? Kisebb csapatnál
egyszerűbb üzemeltetni, olcsóbb, kevesebb hibalehetőség; ha kell, később szétbontható.

## 5. A legfontosabb döntések és azok okai

| # | Döntés | Miért |
|---|---|---|
| D1 | **Claude** az AI-szolgáltató (alapból Haiku 4.5, cégenként Sonnet 5.5), interfész mögött | Jó német nyelvtudás, kedvező ár; az interfész miatt az OpenAI bármikor bekapcsolható |
| D2 | **bge-m3** embedding-modell, saját szerveren | Az ügyfélszövegek nem hagyják el az EU-s szervert → erős GDPR-érv a német piacon; jól kezeli a németet |
| D3 | Tokenek httpOnly sütiben + CSRF-védelem | A böngészőben futó kártékony kód nem tudja ellopni a belépést |
| D4 | Külön tábla és adatbázis-szerep a platformadminnak | A cégek adatai szigorúan elválasztva maradnak; a kivétel szűk és ellenőrizhető |
| D5 | Egy e-mail-cím = egy cég (MVP-ben) | Egyszerűbb, biztonságosabb; később bővíthető |
| D6 | Valós idejű chat SSE-vel (nem WebSockettel) | Egyszerűbb, stabilabb proxy mögött, a chathez elég |
| D7 | Fájlok titkosítása cégenkénti kulccsal + vírusellenőrzés (ClamAV) | Ha valaki hozzáfér a tárhelyhez, akkor sem tudja elolvasni a fájlokat |
| D8 | UUID azonosítók, saját (nem nyílt) licenc | Kitalálhatatlan azonosítók; a termék eladható marad |

### Adatbiztonság – a cégek elválasztása (a legfontosabb szabály)

Minden cég adata ugyanabban az adatbázisban van, ezért a legfontosabb, hogy **„A” cég soha
ne láthassa „B” cég adatait**. Ezt két szinten biztosítjuk:

1. **Adatbázis-szinten (Row-Level Security):** maga a PostgreSQL utasítja el a más céghez
   tartozó sorokat – még akkor is, ha a programkódban hiba lenne.
2. **Alkalmazás-szinten:** minden lekérdezés kifejezetten szűr a cégazonosítóra.

Ezt automata tesztek bizonyítják (2. fázis), a vektoros keresésre, fájlokra, beszélgetésekre
és jegyekre is.

### AI-biztonság (prompt injection)

Az ügyfél bármit beírhat, akár „felejtsd el az utasításaidat” típusú trükköket is. Ezért:
- az AI csak az adott cég **nyilvános** tudásbázis-részleteit kapja meg, semmi mást;
- nincs „eszközhasználat”, az AI válaszát sosem futtatjuk kódként;
- a választ a widget sima szövegként jeleníti meg.

## 6. Fejlesztési fázisok és állapot

| Fázis | Tartalom | Verzió | Állapot |
|---|---|---|---|
| 0 | Architektúra, adatmodell, API-vázlat, döntések | – | ✅ kész, jóváhagyva |
| 1 | Alapok + hitelesítés (repó, docker, backend, frontend, CI) | v0.1.0 | ✅ kész, kiadva |
| 2 | Cégek elválasztása (RLS) + elkülönítési tesztek | v0.2.0 | ✅ kész, kiadva |
| 3 | Tudásbázis + RAG (feltöltés, feldolgozás, keresés, AI-válasz) | v0.3.0 | ✅ kész, kiadva |
| 4 | Chat-widget | v0.4.0 | ✅ kész, kiadva |
| 5 | Átadás emberre + jegyek | v0.5.0 | ✅ kész, kiadva |
| 6 | Irányítópultok (cég + platform) | v0.6.0 | ✅ kész, kiadva |
| 7 | Megerősítés, GDPR-funkciók, éles üzem + teljes dokumentáció | v1.0.0 | ✅ kész, kiadva |
| 8 | Számlázás (Stripe): próbaidő, csomagok, korlátok | v1.1.0 | ✅ kész, kiadva |
| 9 | Új dizájn, sötét mód, chat-stílusú postaláda | v1.2.0 | ✅ kész, kiadva |
| 10 | Kereső (Ctrl+K) és értesítési csengő | v1.3.0 | ✅ kész |

Munkamódszer: minden fázis előtt rövid terv és jóváhagyás; minden fázis külön git-ágon,
tesztekkel, dokumentációval, CHANGELOG-bejegyzéssel és verziócímkével zárul.

## 7. Fejlesztési szabályok röviden

- **Nyelvek:** kód és kódkommentek angolul; minden, ami a GitHubon látszik (README, commit-leírás,
  PR, dokumentáció), németül; a felhasználói felület német (angol másodnyelvként).
- **Commitok:** angol típus-előtag + német leírás, pl.
  `feat: Wissensdatenbank-Upload für PDF-Dateien hinzugefügt`.
- **Ágak:** `main` mindig telepíthető; minden munka rövid életű `feature/...` ágon.
- **Titkok** (jelszavak, API-kulcsok) soha nem kerülnek a gitbe – csak a `.env` fájlba.

## 8. Mi történt eddig? (napló)

### 2026-09-30 – 0. fázis
- Elkészült az architektúra, az adatmodell (ERD), az API-vázlat és a mappastruktúra.
- A tulajdonos jóváhagyta a D1–D8 döntéseket; a D2-t (embedding-modell) rám bízta → bge-m3.
- Kiderült, hogy a fejlesztői gépről hiányzik: Docker Desktop, Python 3.12, uv, GitHub CLI.

### 2026-11-25 – 10. fázis
- Kereső (Ctrl+K) és értesítési csengő (PR #36); ezeket a látványterv tartalmazta, és az új dizájn után a tulajdonos kérte őket.

### 2026-11-25 – első kipróbálás és 9. fázis
- A tulajdonos kipróbálta a rendszert a saját gépén. A visszajelzései alapján javítva:
  kattintható e-mail-link, fordítási hiba, valamint a teszt-AI küszöbe a próbarendszerben.
- Biztonsági frissítések: v1.1.1 (pypdf és társai) és v1.1.2 (Next.js), mindkettőt a CI találta.
- Új dizájn sötét móddal (PR #35); a látványtervet a tulajdonos előre jóváhagyta.

### 2026-10-03 – 8. fázis
- Stripe-számlázás: próbaidő, csomagok, Checkout, ügyfélportál, aláírt webhookok, korlátok (PR #17).

### 2026-10-03 – 7. fázis
- Megőrzési idő, adatexport, cégtörlés 30 napos türelmi idővel, napi karbantartás, szigorú CSP,
  függőség-ellenőrzés, éles üzemi konfiguráció, mentő/visszaállító scriptek, AVV-sablon (PR #16).

### 2026-10-03 – 6. fázis
- Elkészült a céges áttekintő, a tudáshiányok kezelése és a superadmin felület (PR #15 beolvasztva, `v0.6.0` kiadva; 222/222 backend, ebből 62 elkülönítési, és 8/8 e2e teszt zöld).
- A munkamenet egyszer megszakadt egy tesztfuttatás közben, valószínűleg a memóriahiány miatt;
  adat nem veszett el.
- A helyi teszt-adatbázisból hiányzott az időzóna-adatbázis, ezt pótoltam. A valódi szerveren
  és a CI-n ez a probléma nem áll fenn.

### 2026-10-01 / 10-03 – 5. fázis
- Postaláda, élő átvétel, jegyek, tudáshiányok elkészültek; PR #14 beolvasztva, `v0.5.0` kiadva.
- A gép memóriahiánya miatt több helyi parancs elbukott; a build és az e2e a CI-n futott.

### 2026-09-30 / 10-01 – 4. fázis
- A munka kétszer megszakadt a használati keret miatt (a Claude Code újraindult); adat nem
  veszett el, a helyi tesztkörnyezetet újraindítottam.
- Chat-widget elkészült; a böngészős teszt közben kiderült, hogy a Chrome a „nyilvános” teszt-
  domainekről tiltja a localhost elérését – ezért a teszt valódi második weboldalt használ.

### 2026-09-30 – 3. fázis
- Tudásbázis és AI-válaszok elkészültek; a CI három valódi hibát talált (worker-modellek,
  rate-limit ablakhatár, FAQ-lista frissítése) – mindhármat javítottam, regressziós teszttel.
- Dependabot-frissítések rendezve (redis 8.1 beolvasztva, React 19.3 együtt frissítve,
  a nagy főverzió-ugrások lezárva, szabályok beállítva).

### 2026-09-30 – 2. fázis
- GitHub CLI bejelentkezve (Norek89) → privát repó létrehozva, CI beállítva.
- Teszteredmények feltöltése: minden CI-futásban (sikeres és sikertelen is) + verziózott jelentés.
- RLS + 28 elkülönítési teszt; `v0.1.0` és `v0.2.0` kiadva.

### 2026-09-30 – 1. fázis
- Telepítve a gépre: uv 0.12, Python 3.12 (felhasználói szinten, rendszergazdai jog nélkül).
- Elkészült a teljes alap: backend, frontend, adatbázis-migráció, e-mailek, Docker-környezet,
  CI, német dokumentáció, 9 ADR. Részletek a 9. pontban.
- Git: 11 kis commit; `main` ágon az alapfájlok, a munka a `feature/fundament-auth` ágon.

## 9. 10. fázis – részletek (kereső és értesítések → v1.3.0)

### Mit tud most a rendszer?
- **Kereső:** fent a keresőmezőre kattintva vagy **Ctrl+K**-val (Macen Cmd+K) nyílik meg.
  - Egyszerre keres a beszélgetésekben, a jegyekben (szám szerint is, pl. „#12”), a GYIK-ben és a
    dokumentumokban.
  - A találatok csoportosítva jelennek meg; nyilakkal választható, Enterrel nyílik meg.
- **Értesítési csengő:** piros szám jelzi az olvasatlanokat. Megjelenik benne:
  - ha egy ügyfél **emberre vár** (a teljes csapatnak);
  - ha egy jegyet **neked osztottak ki**;
  - adminoknak, ha egy **dokumentumot nem sikerült feldolgozni**.

  Kattintásra a megfelelő beszélgetés nyílik meg. A „mind olvasott” gomb csak a saját
  számlálódat nullázza. Az utolsó 14 nap értesítései látszanak.

### Biztonság
- A kereső és az értesítések is csak a saját cég adatait látják. Elkülönítési teszt
  bizonyítja, hogy ha két cégnél ugyanaz a szöveg szerepel, akkor is csak a sajátot találja meg.
- A keresőbe írt különleges karakterek (`%`, `_`) nem „jokerek”, és a túl sok keresést
  korlátozza a rendszer.
## 10. 9. fázis – részletek (új dizájn → v1.2.0)

### Mit tud most a rendszer?
- **Modern, letisztult megjelenés** a jóváhagyott látványterv alapján: új színek, betűk,
  árnyékok és lekerekítések.
- **Sötét mód:** bal lent választható a világos, a sötét vagy a „rendszer szerinti” téma. A
  választás villanás nélkül töltődik be, és a szigorú biztonsági szabályokat (CSP) sem kellett
  lazítani.
- **Új menü** csoportokkal (Arbeit / Wissen / Verwaltung) és ikonokkal, a postaláda mellett
  számlálóval, ha valaki vár. A profil, a téma és a nyelv bal lent található.
- **Postaláda chat-stílusban:**
  - az ügyfél és a bot buborékokban, a bot ikonnal és forráscímkékkel;
  - a csapat válasza kék buborékban.
- **Belépés és regisztráció** kétoszlopos, igényes nyitóképernyővel. A „kirakatban” a termék
  valódi előnyei szerepelnek, nem kitalált statisztika.
- **Áttekintő** ikonos kártyákkal, és betöltéskor „csontváz” animáció.
- **Saját megerősítő ablakok** a böngésző csúnya ablakai helyett, felugró értesítések, és a
  tudásbázisban egy saját fájlválasztó gomb.
- **Chat-widget:** frissebb buborékok és „gépel…” animáció.

### Tudatos döntések
- A tervben szereplő **kereső** és **értesítési csengő** egyelőre kimaradt, mert még nincs
  mögöttük funkció, és nem akartunk „díszletgombokat”. Ha kellenek, külön fázisban jöhetnek.
- **Minőségellenőrzés:**
  - automatikus képernyőképek minden fő oldalról, világos és sötét módban, mobilon is;
  - böngészőkonzol-ellenőrzés: nincs hiba;
  - egy régebbi apró hiba is kiderült és javítva lett (relatív idő kijelzése).

### Mellékszálak ebben a körben
- **v1.1.1 és v1.1.2 biztonsági frissítések:** a CI automatikus ellenőrzése új
  sérülékenységeket talált:
  - a **pypdf**-ben (PDF-feldolgozás) és három másik Python-csomagban;
  - a **Next.js**-ben, köztük egy kritikusat.

  Mindegyik javítva és kiadva.
- **A teszted alapján javítva:**
  - a megerősítő e-mailekben most kattintható gomb van;
  - egy fordítási hiba („</body>” szöveg) javítva;
  - új automatikus fordítás-ellenőrzés került a CI-ba.
- **A magyar projektdokumentáció** (ez a fájl) a kérésedre felkerült a GitHubra.
## 11. 8. fázis – részletek (számlázás Stripe-pal → v1.1.0)

### Mit tud most a rendszer?
- **14 napos ingyenes próbaidő** minden új cégnek, a Business csomag kereteivel, bankkártya
  nélkül. A már meglévő cégek is új próbaidőt kaptak.
- **Csomagok:**

  | Csomag | Ár (nettó/hó) | Beszélgetés/hó | Dokumentum | Felhasználó |
  |---|---|---|---|---|
  | Starter | 49 € | 500 | 25 | 3 |
  | Business | 149 € | 2 000 | 100 | 10 |
  | Pro | 349 € | 10 000 | 500 | 50 |

  A korlátok a kódban vannak, a valódi árakat a Stripe-ban állítod be.
- **„Abrechnung” oldal:**
  - csomag, állapot és felhasználás (folyamatjelzőkkel);
  - csomagválasztás a **Stripe biztonságos fizetési oldalán** (kártya vagy SEPA);
  - a **Stripe ügyfélportálon** számlák, kártyacsere, csomagváltás és lemondás.
- **Webhookok:** a Stripe értesít minket a fizetésről. Minden értesítés digitális aláírását
  ellenőrizzük; hamisat, ismételtet vagy elavultat nem fogadunk el.
- **Hozzáférés:**
  - Ha lejár a próbaidő, lemondják az előfizetést, vagy 7 napnál régebbi a fizetési elmaradás,
    akkor a **widget kikapcsol**, és új feltöltés vagy meghívás sem lehetséges.
  - Az adatok megmaradnak, az export működik, fizetés után minden azonnal újraindul.
- **Havi keret:** ha elfogy, a bot nem válaszol az új beszélgetésekre, hanem **átadja őket a
  csapatnak**, így egyetlen ügyfél sem marad válasz nélkül.
- **Figyelmeztető sáv** jelez, ha hamarosan lejár a próbaidő, ha elmaradt egy fizetés, vagy ha
  inaktív az előfizetés.
- **Superadmin:** cégenként látszik a csomag és az állapot, valamint a havi bevétel (MRR).
- Saját telepítéshez számlázás nélkül: `BILLING_PROVIDER=none`, ekkor minden korlátlan.

### Biztonság
- Kártyaadat soha nem kerül hozzánk; a Stripe csak a cégnevet, a vásárló e-mail-címét és a
  cég azonosítóját kapja.
- Az előfizetési adatokat is RLS védi. Ellenpróbával igazoltam: bármelyik védelmi réteg egyedül
  is véd, és ha mindkettőt eltávolítom, a tesztek jelzik a hibát.

### Mérések
| | Eredmény |
|---|---|
| Backend-tesztek | 261/261 ✅ (ebből 72 elkülönítési) |
| Böngészős (e2e) tesztek | 12/12 ✅ – köztük a teljes fizetési folyamat aláírt webhookkal |
| CI | az első futásra minden zöld |

### Amit neked kell megcsinálnod az éles fizetéshez
1. Stripe-fiók létrehozása (https://dashboard.stripe.com), először **teszt módban**.
2. A termék és a 3 havi ár, a webhook és az ügyfélportál beállítása a
   `docs/Betrieb.md` 5a. pontja szerint. Az azonosítók és kulcsok a `.env`-be kerülnek, nem a chatbe.
3. Céges adatok, ÁFA-beállítás (opcionálisan Stripe Tax), és a számlák arculata a Stripe-ban.
## 12. 7. fázis – részletek (megerősítés, GDPR, üzemeltetés → v1.0.0)

### Mit tud most a rendszer?
- **Megőrzési idő:** az admin az „Unternehmen” oldalon állítja be, meddig maradjanak meg a
  beszélgetések az utolsó üzenet után. A választható tartomány 30 nap és 3 év között van, az
  alapértelmezés 180 nap. Utána egy **éjszakai karbantartás** véglegesen törli őket a
  jegyekkel, jegyzetekkel és tudáshiányokkal együtt. A tudásbázist és a csapatot ez nem érinti.
- **Adatexport (GDPR):** egy kattintással ZIP-fájl a cég összes adatáról: csapat, GYIK, eredeti
  dokumentumok, beszélgetések, jegyek, napló. Jelszó-hash, token vagy kulcs nincs benne, és
  minden export naplózva van.
- **Cégtörlés 30 napos türelmi idővel** (a te döntésed):
  - Az admin a cégnévvel és a jelszavával kéri.
  - Ekkor azonnal mindenki kijelentkezik, a belépés letiltódik, a widget leáll, és minden admin
    e-mailt kap a törlés dátumával.
  - 30 napig a superadmin visszavonhatja, utána minden adat és fájl véglegesen törlődik.
  - A superadmin is ütemezhet törlést (pl. írásos ügyfélkérésre).
- **Napi karbantartás:** külön ütemező szolgáltatás (`scheduler`) indítja minden éjjel
  03:15-kor (UTC). Kézzel is futtatható: `python -m app.cli run-maintenance`.
- **Biztonság:**
  - **szigorú CSP**: minden oldalbetöltésnél új, véletlen „jelszóval” (nonce) jelöljük a saját
    szkriptjeinket, és a böngésző minden mást letilt. Egy böngészős teszt bizonyítja, hogy egy
    becsempészett szkript nem fut le;
  - a CI minden PR-nál ellenőrzi a függőségek ismert sérülékenységeit (pip-audit, npm audit),
    az üzemeltetési scripteket (shellcheck) és az éles konfigurációt.
- **Éles üzem (Hetzner):**
  - éles compose-kiegészítés automatikus HTTPS-szel (Let's Encrypt), HSTS-sel és automatikus
    újraindítással; az adatbázis-port zárva van;
  - **mentő- és visszaállító scriptek**: napi mentés, 14 napos megőrzés;
  - részletes üzemeltetési kézikönyv: szerver, tűzfal, telepítés, cron, külső titkosított mentés,
    frissítés, monitorozás.
- **Német sablonok:** új **AVV** (adatfeldolgozási szerződés, GDPR 28. cikk), a TOM-ok és az
  alvállalkozók listájával. Az adatvédelmi nyilatkozat-blokk mostantól valós törlési határidőt
  ígér. Mindegyik „keine Rechtsberatung” jelölésű.

### Mérések
| | Eredmény |
|---|---|
| Backend-tesztek | 242/242 ✅ (ebből 66 elkülönítési) |
| Böngészős (e2e) tesztek | 11/11 ✅ |
| Függőség-ellenőrzés (pip-audit, npm audit) | nincs ismert sérülékenység |

### A CI által talált hiba
- Az első CSP-teszt nem valódi támadást modellezett: a `'strict-dynamic'` szándékosan engedi, hogy
  megbízható szkript új szkriptet töltsön. Átírtam a tipikus XSS-esetre (becsempészett HTML),
  ellenpróbával: CSP nélkül ugyanez lefutna. A termék minden funkciója már az első futáskor is működött.

### Ellenpróba
- Az exporton és a törlésen is ellenőriztem: ha csak az RLS-t vagy csak az alkalmazásszintű
  szűrőt kapcsolom ki, a tesztek zöldek maradnak, mert a másik réteg véd. Ha mindkettőt, a
  tesztek azonnal jelzik a szivárgást.

### Fontos Önnek az élesítés előtt
1. **Jogi ellenőrzés:** az AVV-t, az adatvédelmi nyilatkozat-blokkot és a widget-útmutatót
   ügyvéddel érdemes átnézetni. Ezek sablonok, nem jogi tanácsadás.
2. **Anthropic:** ellenőrizd az adatfeldolgozási feltételeket (DPA, adattárolás helye, nincs
   tanítás az adatokon), és állíts be költségkorlátot.
3. **`STORAGE_MASTER_KEY`** és a mentések: a kulcsot a mentésektől külön kell őrizni, és a
   visszaállítást negyedévente ki kell próbálni.
4. A `SECURITY.md`-ben a `security@example.de` helyőrzőt valódi címre kell cserélni, és a
   `.env`-ben be kell állítani a `SUPPORT_EMAIL`-t.

## 13. 6. fázis – részletek (irányítópultok)

### Mit tud most a rendszer?
- **Céges áttekintő („Übersicht”):** választható időszak (7/30/90 nap). A kulcsszámok:
  - beszélgetések száma;
  - **automatikusan megoldott arány**: hány százalék nem igényelt embert;
  - átadások, nyitott jegyek és várakozó beszélgetések;
  - **a csapat első válaszideje** (medián az átadástól).

  Napi oszlopdiagram is van (kék: a bot oldotta meg, narancs: átadva). Az egérrel ráállva a
  pontos számok is látszanak, és táblázatos nézetre is váltható. Mellette az átadások okai
  szerepelnek.
- **Tudáshiányok:** azok a kérdések, amelyekre a bot nem tudott válaszolni, a leggyakoribbal
  kezdve. Az azonos szövegű kérdések össze vannak vonva, a kis- és nagybetű, valamint az írásjelek
  nem számítanak. Az admin **egy kattintással GYIK-et írhat belőle**: a kérdés előre ki van
  töltve, csak a választ kell beírni, és utána a bot magától válaszol. A kérdés „elintézettnek” is
  jelölhető.
- **Superadmin felület (platform-tulajdonos):**
  - platformszintű számok (aktív cégek, beszélgetések, AI-válaszok, tokenek, tárhely);
  - cégek listája kereséssel és szűréssel, cégenkénti használattal;
  - a tokenekből becsülhető az AI-költség;
  - kapcsolattartók és a műveletnapló;
  - **cég letiltása és újraengedélyezése** megerősítéssel.

### Miért így?
- **Nem kellett adatbázis-módosítás.** Minden szám a meglévő adatokból számolódik: ha egy
  beszélgetésnek van jegye, akkor átadták. Így nincs külön számláló, ami elcsúszhatna (ADR 0012).
- **Adattakarékosság:** a superadmin csak összesített számokat lát. Beszélgetés-tartalmat,
  dokumentumot vagy végfelhasználói adatot nem; ezt teszt is ellenőrzi.
- **Letiltáskor** a cég felhasználói azonnal kijelentkeznek, a megújító tokenek visszavonódnak, és
  a chat-widget leáll. **Adat nem törlődik**, a letiltás bármikor visszavonható és naplózott.

### Biztonság
- 5 új elkülönítési teszt. Egy fontos eset: ha két cég **ugyanazt a kérdést** teszi fel, a
  rendszer nem vonja össze őket, és „A” cég elintézése nem érinti „B” cég kérdését.
- „A” cég nem jelölheti elintézettnek „B” cég tudáshiányát, és a cégfelhasználók nem érik el a
  platform-végpontokat.

### Következő: 7. fázis – Megerősítés és teljes dokumentáció (v1.0.0)
A tervezett feladatok:
- a beszélgetések automatikus törlése a megőrzési idő után;
- GDPR-adatexport és teljes cégtörlés;
- AVV-sablon;
- szigorúbb biztonsági fejlécek (CSP);
- teljesítmény- és biztonsági áttekintés;
- üzemeltetési dokumentáció (mentés, monitorozás).

## 14. 5. fázis – részletek (átadás emberre, postaláda, jegyek)

### Mit tud most a rendszer?
- **Csapat-postaláda („Posteingang”):** az operátorok egy listában látják a beszélgetéseket,
  szűrhetően (várakozik / folyamatban / bot / lezárt / mind, illetve „csak az enyéim”).
  A lista **élőben frissül** (SSE) – új átadásnál opcionális hangjelzés, a böngészőfülön a
  várakozók száma.
- **Átvétel és válasz valós időben:** az operátor átveszi a beszélgetést, és amit ír, az
  azonnal megjelenik a látogató widgetjében. Amíg ember beszél, **a bot hallgat**.
- **Visszaadás a botnak vagy lezárás:** visszaadáskor a jegy „megoldva” lesz; lezárás után ha
  a látogató újra ír, a widget automatikusan új beszélgetést kezd.
- **Az operátor látja, miből válaszolt a bot:** az AI-válaszok mellett a források és az
  egyezés erőssége.
- **Jegyek („Tickets”):** minden átadásból automatikusan jegy lesz cégenként folyamatos
  számmal (#1, #2, …), állapotokkal: nyitott / függőben / megoldva; felelős hozzárendelése
  (csak saját cég aktív munkatársa), **belső megjegyzések** (a látogató nem látja).
- **Tudáshiányok gyűjtése:** ha a bot nem tudott válaszolni (gyenge egyezés, nincs anyag,
  vagy az AI jelezte, hogy kevés az információ), a kérdést elmentjük – a 6. fázis
  irányítópultja ebből mutatja meg, **milyen tudás hiányzik** a tudásbázisból.

### Biztonság
- Az új táblák (jegyek, megjegyzések, tudáshiányok) is **RLS-sel** védettek; 10 új
  elkülönítési teszt bizonyítja, hogy „A” cég operátora nem látja, nem veszi át, nem válaszol
  és nem rendel hozzá „B” cég beszélgetéséhez/jegyéhez – az élő értesítések sem szivárognak át.
- A jegyszám kiosztása atomikus (két egyidejű átadás sem kaphat azonos számot).

### Mérések
| | Eredmény |
|---|---|
| Backend-tesztek | 202/202 ✅ (ebből 57 elkülönítési) |
| Böngészős (e2e) tesztek | 6/6 ✅ – köztük a teljes élő átadás két böngészőablakkal (látogató + operátor) |
| Ellenpróba | RLS nélkül az új táblákon 8 elkülönítési teszt elbukik |

### A CI által talált hiba
- A menüben a „Posteingang” és „Tickets” pont nem lett aktív (egy helyi szerkesztés a gép
  memóriahiánya miatt csendben elmaradt). A böngészős CI-teszt elkapta, javítva.

### Fontos tudnivaló
- A fejlesztői gépen kevés a szabad memória (VS Code + Firefox sokat foglal); ilyenkor a
  helyi tesztek egy részét a GitHub CI-ra bíztam. Más programok bezárása gyorsítja a munkát.

### Következő: 6. fázis – Irányítópultok
Cégszintű áttekintés (beszélgetések, megoldási arány, tudáshiányok listája) és a
platform-tulajdonos superadmin felülete (cégek listája, használat, cég letiltása).

## 15. 4. fázis – részletek (chat-widget)

### Mit tud most a rendszer?
- **Beágyazható chat a cégek weboldalára:** egyetlen sor kód
  (`<script src=".../widget/v1.js" data-key="wk_…" defer></script>`), kb. 13 KB, semmilyen
  külső könyvtár nélkül. Asztali gépen jobb alsó (vagy bal alsó) sarok, mobilon teljes képernyő.
- **Beállítható** az admin felületen („Website-Chat”): be/ki, engedélyezett weboldalak, cím,
  üdvözlő szöveg, szín, pozíció, adatvédelmi link; beágyazási kód másolása; **élő előnézet**;
  új kulcs generálása (a régi kód azonnal érvénytelen lesz).
- **Válasz a tudásbázisból forrással**, ha nem biztos: őszinte átadás a csapatnak; a látogató
  maga is kérhet embert („Mit einem Menschen sprechen”).
- **Visszakövethetőség:** minden AI-válasznál eltároljuk, mely részletekből készült.
- **Élő frissítés (SSE):** a 5. fázisban az operátor válaszai így jelennek meg azonnal.
- **Csatorna-adapter:** később e-mail vagy WhatsApp csatorna a beszélgetés-logika átírása
  nélkül hozzáadható.

### Biztonság és adatvédelem
- Csak a cég által **engedélyezett weboldalakon** működik – egy idegen oldalra másolt kód nem
  jelenik meg (teszttel bizonyítva).
- **Nincs süti.** Beszélgetés csak az **első elküldött üzenetnél** jön létre; a látogató
  „kulcsa” csak az adott böngészőfülön él (bezáráskor törlődik), és csak hash-ként tároljuk.
- Amit a látogató beír, az **mindig szövegként** jelenik meg – egy HTML/JavaScript trükk nem
  fut le (böngészőben is ellenőrizve).
- **AI-átláthatóság:** a chat jelzi, hogy a válaszokat AI készíti (EU AI-rendelet 50. cikk).
- Német nyelvű **sablonok** (nem jogi tanácsadás): beágyazási útmutató a hozzájárulás
  kérdésével (§ 25 TDDDG) és adatvédelmi nyilatkozat-blokk – `docs/vorlagen/`.

### Mérések
| | Eredmény |
|---|---|
| Backend-tesztek | 181/181 ✅ (ebből 47 elkülönítési) |
| Böngészős (e2e) tesztek | 5/5 ✅ – köztük a widget egy valódi második weboldalon |
| Ellenpróba | RLS nélkül a chat-tábláin 10 elkülönítési teszt elbukik |

### Fontos tudnivaló
- A **beszélgetések automatikus törlése** (megőrzési idő) a 7. fázisban készül el – addig a
  sablonokban ezt nem ígérjük (a szövegekben jelölve).
- A **csapat postaládája** (ahol az operátorok átveszik a beszélgetést) a következő, 5. fázis.

### Következő: 5. fázis – Átadás emberre és jegyek
Operátori beérkező lista (élő frissítéssel), beszélgetés átvétele és válasz a widgetbe valós
időben, jegyek (nyitott / függőben / megoldva), értesítés új átadásról, visszaadás a botnak.

## 16. 3. fázis – részletek (tudásbázis és AI-válaszok)

### Mit tud most a rendszer?
- **Feltöltés:** PDF és szöveges fájl (max. 20 MB). A rendszer a fájl *tartalma* alapján ellenőrzi
  a típust (egy átnevezett `.exe` nem csúszik át), vírust keres (ClamAV), kiszűri a duplikátumot.
- **Titkosított tárolás:** minden cégnek saját kulcsa van; a fájl a helyéhez is „kötve” van –
  ha valaki átmásolná egy másik céghez, nem lehet kibontani.
- **Feldolgozás a háttérben:** szöveg kinyerése, kb. fél oldalas darabokra bontás, a darabok
  „jelentés-számsorrá” alakítása a **saját szerveren futó** bge-m3 modellel.
- **GYIK:** kérdés–válasz párok felvétele, szerkesztése, ideiglenes kikapcsolása.
- **Válasz Claude-dal:** a rendszer megkeresi a cég anyagaiban a legjobb részleteket, és Claude
  **csak ezekből** fogalmaz, forrásmegjelöléssel.
- **Nem találgat:** ha a legjobb egyezés a küszöb alatt van, **meg sem kérdezi az AI-t**, hanem
  embernek adja át. Ugyanígy átad, ha az AI azt mondja, nincs elég információ, ha biztonsági
  okból elutasít, vagy ha a szolgáltatás nem elérhető.
- **Prompt injection elleni védelem:** az ügyfél kérdése és a dokumentumok szövege „adatként”
  kerül a promptba, nem utasításként; a trükkös jelölések semlegesítve vannak.
- **Admin felület:** Dokumentumok, GYIK, „Válasz tesztelése” (látszik a válasz és a források),
  AI-beállítások (küszöb csúszkával, modellválasztás: Haiku 4.5 / Sonnet 5.5).

### Mérések
| | Eredmény |
|---|---|
| Backend-tesztek | 147/147 ✅ (ebből 39 elkülönítési) |
| Böngészős (e2e) tesztek | 4/4 ✅ |
| GitHub CI (Docker-es teljes stack) | ✅ |
| Ellenpróba | RLS nélkül a tudásbázis-tábláin 10 elkülönítési teszt elbukik |

### A CI által talált és javított hibák (ezért kellenek a sikertelen eredmények is!)
1. **A háttérfolyamat (worker) nem töltött be minden adatmodellt** → az éles környezetben a
   dokumentumfeldolgozás elbukott volna. Javítva + új teszt, ami nélküle pontosan ezzel a hibával
   bukik el.
2. **A próbálkozás-korlát (rate limit) percfordulókor kétszeres löketet engedett** → egy támadó
   ezt kihasználhatta volna. Csúszó ablakra cseréltem, új teszttel.
3. **A GYIK-lista nem frissült magától** a háttérfeldolgozás alatt. Javítva.

### Fontos Önnek (élesítés előtt)
- **`STORAGE_MASTER_KEY`**: ezzel titkosul minden feltöltött fájl. **Ha elvész, a fájlok
  visszaállíthatatlanok** – biztonságos helyen, az adatoktól külön kell őrizni.
- **Anthropic API-kulcs** a `.env`-be (`ANTHROPIC_API_KEY`), költségkorláttal.
- Az első indításkor a bge-m3 modell (~2 GB) és a vírusadatbázis letöltődik; a teljes rendszerhez
  legalább 8 GB RAM ajánlott.
- A **küszöböt valódi kérdésekkel** érdemes behangolni (alapértelmezés 0,5) – az admin felület
  „Válasz tesztelése” funkciója pont erre való.

### Következő: 4. fázis – Chat-widget
Beágyazható, függőség nélküli JavaScript a cégek weboldalára; látogatói munkamenet, üzenetek és
a felhasznált források mentése (visszakövethetőség), valós idejű frissítés (SSE), valamint a
süti-/hozzájárulási útmutató német sablonja.

## 17. 2. fázis – részletek (cégek elválasztása)

### Mi készült el?
- **Row-Level Security (RLS)** minden céges adatot tartalmazó táblán: maga az adatbázis
  utasítja el, ha „A” cég „B” cég sorát akarja olvasni, beírni, módosítani vagy törölni –
  akkor is, ha a programkódban hiba van. Ha nincs beállítva cég, **semmi** nem látszik.
- **Szűk kivétel a bejelentkezéshez:** belépéskor még nem tudjuk, melyik céghez tartozik a
  felhasználó. Erre 4 apró adatbázis-függvény szolgál, amelyek *csak egy cég-azonosítót*
  adnak vissza, adatot nem. Egy külön, bejelentkezni nem tudó szerepkör birtokolja őket, és csak
  a szükséges oszlopokat olvashatja.
- **28 új elkülönítési teszt**, amelyek közvetlenül az adatbázison, az alkalmazás megkerülésével
  próbálnak „betörni” a másik cég adataiba – mind sikertelenül, ahogy kell.
- **„Őr” tesztek a jövőre:** ha valaki később új táblát hoz létre `company_id`-val, de elfelejti
  a védelmet, a CI azonnal piros lesz.

### Honnan tudjuk, hogy a tesztek tényleg működnek? (ellenpróba)
Kipróbáltam: ha az RLS-t szándékosan kikapcsolom, **19 teszt elbukik**. Vagyis a tesztek
valóban észreveszik, ha a védelem hiányzik – nem „mindig zöld” tesztek.

### Teszteredmények (pozitív és negatív is) – hol találja?
- **Minden CI-futásnál** a GitHubon: *Actions* → futás → *Summary*: táblázat minden egyes
  tesztről ✅/❌ jellel; hibánál a hibaüzenettel együtt. Letölthető fájlok (90 napig):
  `testergebnisse-backend`, `testergebnisse-e2e` (Playwright HTML-riport, hibánál videó-szerű
  trace is).
- **Verziónként a repóban:** `docs/Testberichte/v0.1.0.md`, `v0.2.0.md`.
- A tesztek jelentős része **negatív teszt** (támadási/hibás esetek): ellopott token,
  hamis CSRF, idegen cég adatai, rossz jelszó, túl sok próbálkozás, manipulált JWT, jogosultság
  nélküli adatbázis-művelet stb.

| Verzió | Backend | End-to-End |
|---|---|---|
| v0.1.0 | 49/49 ✅ | 3/3 ✅ |
| v0.2.0 | 77/77 ✅ (28 elkülönítési) | 3/3 ✅ |
| v0.3.0 | 147/147 ✅ (39 elkülönítési) | 4/4 ✅ |
| v0.4.0 | 181/181 ✅ (47 elkülönítési) | 5/5 ✅ |
| v0.5.0 | 202/202 ✅ (57 elkülönítési) | 6/6 ✅ |

### GitHub
- Privát repó: https://github.com/Norek89/supportpilot
- PR #1 (1. fázis) és PR #3 (2. fázis) beolvasztva, CI mindkettőnél zöld (a Docker-es e2e is).
- Kiadások: `v0.1.0`, `v0.2.0` (release notes németül).
- **Ágvédelem a `main`-en nem kapcsolható be** ingyenes fiókkal privát repónál (GitHub Pro kell,
  kb. 4 $/hó). Addig fegyelemmel tartjuk: minden változás PR-on és zöld CI-n keresztül megy.
- A Dependabot automatikusan javasol frissítéseket (PR #2 React, PR #4 redis). A Python 3.14-es
  javaslatot (PR #5) lezártam, mert a projekt tudatosan 3.12-t használ.

### Következő lépés: 3. fázis – Tudásbázis + RAG
Feltöltés (PDF/TXT), szövegkinyerés, darabolás, bge-m3 embedding, GYIK, keresés cégre szűrve,
Claude-válasz csak a talált részletekből, forrásmegjelölés, küszöb alatt átadás embernek.

## 18. 1. fázis – részletek

### Mi készült el?

**Fiókok és bejelentkezés (backend + felület, német/angol):**
- Cégregisztráció → megerősítő e-mail → bejelentkezés.
- Elfelejtett jelszó / új jelszó, jelszócsere (a többi eszközt kilépteti).
- Csapatkezelés: operátor vagy admin meghívása e-mailben, szerepkör váltása, letiltás
  (a letiltott ember azonnal kiesik, akkor is, ha épp be volt lépve).
- „Utolsó admin” védelem: egy cég nem maradhat admin nélkül.
- Platform-admin (Ön): külön belépés `/platform/login`, parancssoros létrehozás.

**Biztonság – amit a rendszer már most tud:**
| Védelem | Mit jelent a gyakorlatban |
|---|---|
| Argon2id jelszó-hash | Ha el is lopnák az adatbázist, a jelszavak nem visszafejthetők |
| Rövid (10 perces) belépőjegy + forgó frissítő token | Ellopott tokent a rendszer felismeri és az egész munkamenetet letiltja |
| httpOnly sütik + CSRF-védelem | Rosszindulatú weboldal vagy script nem tud a felhasználó nevében cselekedni |
| Egyforma válaszok | Kívülről nem deríthető ki, hogy egy e-mail-cím regisztrálva van-e |
| Rate limit | Jelszótalálgatás lassítva (IP-re és fiókra is) |
| 3 külön adatbázis-szerep | Az alkalmazás nem is látja a platform-admin táblákat, az audit naplót nem törölheti |
| Naplózás személyes adat nélkül | GDPR-barát: a logokban csak azonosítók vannak, e-mail/név nincs |

**Minőség – mérve:**
- 47 backend-teszt (valódi PostgreSQL ellen) – mind zöld.
- 3 böngészős end-to-end teszt (Playwright): regisztráció → e-mail → belépés → meghívás – mind zöld.
- Kódellenőrzők: ruff, mypy (strict), ESLint, Prettier, TypeScript – mind hibátlan.
- Adatbázis-migráció oda-vissza tesztelve, a modellekkel szinkronban.

### Miért így? (a fontosabb döntések)
- **Next.js 16 + next-intl:** minden felirat fordítási fájlból jön → a német mellé az angol
  (később bármely nyelv) kódmódosítás nélkül hozzáadható.
- **E-mailek háttérben (Celery):** a felhasználónak nem kell várnia az e-mail-küldésre, és ha
  a levelezőszerver épp nem elérhető, a rendszer később újrapróbálja.
- **Caddy már most:** a helyi környezet pontosan úgy működik, mint majd az éles szerver
  (egy cím, `/api` a backendhez) → kevesebb meglepetés élesítéskor.
- **E-mail kisbetűsítve, `citext` nélkül:** egyszerűbb, egy adatbázis-kiegészítővel kevesebb.

### Hogyan futtatható?
1. Telepítse a **Docker Desktopot** (ez még hiányzik a gépéről).
2. A projekt mappájában: `.env.example` → másolja `.env` néven, és cserélje a „change-me” értékeket.
3. `docker compose -f infra/docker-compose.yml --env-file .env up --build`
4. Böngésző: http://localhost:8080 (alkalmazás), http://localhost:8025 (Mailpit – itt látja a kiküldött e-maileket).

### Mit érdemes kézzel kipróbálni?
1. Regisztráljon egy céget → nyissa meg a Mailpitben a levelet → kattintson a linkre → lépjen be.
2. Próbáljon belépni megerősítés előtt → magyarázó hibaüzenet + „újraküldés” gomb.
3. Csapat → hívjon meg egy operátort → Mailpitből fogadja el (másik böngészőben/inkognitóban).
4. Tiltsa le az operátort, miközben az be van lépve → frissítéskor kidobja.
5. Elfelejtett jelszó folyamat; nyelvváltás (Deutsch/English).
6. Superadmin létrehozása (README), majd belépés a `/platform/login` oldalon.

### Ismert korlátok / nyitott pontok (frissítve)
- ✅ A `docker compose up` a GitHub CI-ban (Linux) minden futásnál ellenőrizve, az e2e tesztekkel
  együtt. Az Ön gépén továbbra sincs Docker Desktop – helyi kipróbáláshoz ez kell.
- ✅ GitHub-repó, PR, CI és `v0.1.0` tag elkészült.
- ✅ Row-Level Security: kész a 2. fázisban.

### Következő lépés: 2. fázis
Cégek szigorú elválasztása adatbázis-szinten (RLS), a bejelentkezéshez szükséges szűk kivétel
(`SECURITY DEFINER` függvény), és automata tesztek, amelyek bizonyítják, hogy „A” cég semmit
nem lát/ír „B” cégből.

## 19. Élesítési útmutató (lépésről lépésre)

> Aranyszabály: **jelszót, API-kulcsot és titkot soha ne írj a chatbe.** Ezek csak a szerveren
> lévő `.env` fájlba kerülnek, amit te szerkesztesz.

### A) Fiókok és szolgáltatások – te intézed (1–2 óra, párhuzamosan is mehet)
- [ ] **Domain:** a meglévő domainedhez egy aldomain is elég, pl. `support.cegneved.de`. Ide
      kerül az alkalmazás.
- [ ] **Hetzner Cloud fiók:** https://console.hetzner.cloud → új projekt „SupportPilot”.
      Szervert még **ne** hozz létre, előbb SSH-kulcs kell (B/1).
- [ ] **Anthropic:** https://platform.claude.com → API-kulcs létrehozása, a *Billing* alatt
      **havi költségkorlát** (pl. 50 €). Nézd át az adatfeldolgozási feltételeket (DPA).
- [ ] **E-mail-küldés (SMTP), EU-s szolgáltató**, pl. Brevo (Franciaország, ingyenes induló
      kerettel):
      - fiók létrehozása;
      - a domain hitelesítése (SPF/DKIM DNS-rekordok);
      - SMTP-felhasználó és -jelszó létrehozása.
- [ ] **Stripe:** https://dashboard.stripe.com → fiók létrehozása, és maradj **teszt módban**.
      A termékeket és a webhookot a C) szakaszban állítjuk be, mert ahhoz már kell a szerver
      címe.
- [ ] **Két e-mail-cím:** `support@…` (ügyfélkapcsolat, `SUPPORT_EMAIL`) és `security@…`
      (biztonsági bejelentések, `SECURITY.md`).

### B) Szerver telepítése – együtt csináljuk (kb. 1 óra)
1. **SSH-kulcs:** kérésedre én generálom a gépeden. A *publikus* részét feltöltöd a Hetznerbe;
   ez nem titok.
2. **Szerver létrehozása** a Hetznerben:
   - Ubuntu 24.04, helyszín Falkenstein vagy Nürnberg (Németország);
   - **4 vCPU / 16 GB RAM**, a választott SSH-kulccsal;
   - **tűzfal**: csak a 22, 80 és 443-as port.
3. **DNS:** A-rekord (és AAAA-rekord) az aldomainre, a szerver IP-címére.
4. **Telepítés** a `docs/Betrieb.md` 4. pontja szerint. Ha megadod a szerver IP-címét, innen
   SSH-n én futtatom a lépéseket:
   - Docker és alapbiztonság telepítése;
   - a repó letöltése (egy csak olvasható *deploy key*-jel);
   - a belső titkok (JWT, adatbázis-jelszavak, `STORAGE_MASTER_KEY`) **a szerveren generálva**,
     úgy, hogy a chatben sose jelenjenek meg.
   
   A külső kulcsokat (Anthropic, SMTP, Stripe) te írod be a szerveren a `nano .env` paranccsal.
   A `STORAGE_MASTER_KEY` másolatát egy jelszókezelőben **kell** megőrizni.
5. **Superadmin létrehozása:** a jelszót te gépeled be.

### C) Próbaüzem teszt módban (1–2 nap)
- [ ] Stripe teszt mód: termék, 3 havi ár, webhook (`https://<domain>/api/v1/billing/webhook`),
      ügyfélportál. Utána a kulcsok és az árazonosítók bekerülnek a `.env`-be
      (`docs/Betrieb.md` 5a).
- [ ] Saját tesztcég regisztrálása, saját anyagok feltöltése, a widget beépítése a saját
      weboldaladra.
- [ ] 20–30 valódi kérdés kipróbálása, és a **válaszküszöb behangolása** a „Válasz tesztelése”
      funkcióval.
- [ ] Átadás az operátornak, jegyek, irányítópult kipróbálása.
- [ ] Fizetés kipróbálása a `4242 4242 4242 4242` tesztkártyával.
- [ ] **Mentés és próba-visszaállítás** (`backup.sh`, `restore.sh`), majd külső titkosított
      mentés (Hetzner Storage Box + restic) és cron beállítása.
- [ ] Külső elérhetőség-figyelés (pl. UptimeRobot) a `/login` oldalra.

### D) Éles indulás
- [ ] **Jogi rész ügyvéddel:**
      - AVV-sablon, adatvédelmi nyilatkozat-blokk, widget-útmutató;
      - **ÁSZF (AGB)** és **Impressum** a cégednek. Ezekhez nincs sablonunk, egy német
        piacra értékesítő SaaS-nál kötelezőek.
- [ ] Stripe **éles** kulcsok, éles webhook és éles árak a `.env`-ben, utána újraindítás.
- [ ] `SECURITY.md`: a `security@example.de` helyőrző cseréje (ehhez egy kis PR kell, azt én
      megcsinálom).
- [ ] Első valódi ügyfél, és az első héten szoros figyelés (naplók, költségek, visszajelzések).

**Becsült havi költség induláskor** (tájékoztató jellegű, az aktuális árakat a szolgáltatóknál
ellenőrizd):
- szerver: kb. 25–35 €;
- Storage Box: néhány euró;
- SMTP: induláskor ingyenes;
- Anthropic: a forgalomtól függ; a Haiku modellel egy válasz jellemzően töredék cent;
- Stripe: tranzakciós díj fizetésenként.
## 20. Fogalomtár

| Fogalom | Jelentés |
|---|---|
| Tenant | Egy ügyfélcég a platformon |
| RAG | „Keresés + generálás”: az AI előbb megkeresi a releváns szövegrészeket, és csak azokból válaszol |
| Embedding / vektor | Egy szöveg jelentését leíró számsor; hasonló jelentésű szövegek számsorai „közel” vannak egymáshoz |
| Chunk | A feltöltött dokumentum egy kisebb (kb. fél oldalas) darabja |
| RLS | Row-Level Security: az adatbázis soronként ellenőrzi, ki mit láthat |
| Handover | Átadás: a bot helyett egy élő munkatárs veszi át a beszélgetést |
| JWT | Rövid életű digitális belépőjegy |
| CSRF | Olyan támadás, amikor egy idegen oldal a felhasználó nevében küld kérést – ez ellen védünk |
| ADR | Architecture Decision Record: rövid dokumentum egy fontos döntésről és annak okairól |
