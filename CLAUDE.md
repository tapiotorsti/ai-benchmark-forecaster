# CLAUDE.md – AI Benchmark Aggregator & Forecaster

Projekti kokoaa AI-mallien benchmark-tulokset DuckDB:hen, sijoittaa mallit yhteiselle θ-asteikolle jatkuvalla 2PL-IRT-mallilla (PyTorch) ja ennustaa kyvykkyysrintaman sekä hintojen kehitystä.

## Lähdedokumentit (lue ennen isoja muutoksia)
- [ai_benchmark_aggregator_forecaster_tekninen_m_rittely.md](ai_benchmark_aggregator_forecaster_tekninen_m_rittely.md) – matematiikka, skeema ja arkkitehtuuri. **Totuuden lähde kaavoille.**
- [TOTEUTUSSUUNNITELMA.md](TOTEUTUSSUUNNITELMA.md) – kokonaisuudet K0–K7, hyväksymiskriteerit, määrittelyn aukot A1–A7 ja **tilataulukko**. Päivitä tilataulukko, kun kokonaisuus etenee.

## Ympäristö (Windows)
- Virtuaaliympäristö: `.venv` (Python 3.12). Kutsu aina `.venv\Scripts\python.exe` – ei järjestelmän Pythonia.
- Asennus: `.venv\Scripts\python.exe -m pip install -e ".[dev,ui]"` **ja heti perään** `.venv\Scripts\python.exe scripts\fix_editable_pth.py`. Polussa on ä-kirjaimia, ja Python 3.12 lukee editable-asennuksen .pth-tiedoston väärällä merkistöllä. Ilman korjausta `forecaster`-komento kaatuu virheeseen `ModuleNotFoundError`. Testit toimivat ilmankin (`pythonpath = ["src"]`).
- Testit: `.venv\Scripts\python.exe -m pytest`
- Lint: `.venv\Scripts\python.exe -m ruff check .` ja `ruff format --check .`
- CLI: `.venv\Scripts\forecaster.exe <komento>` (esim. `check-config`)

## Rakenne
- `src/forecaster/` – paketti (src-layout). Määrittelyn `src/ingest`, `src/models`, `src/db` = `src/forecaster/{ingest,models,db}`.
- `config/*.yaml` – benchmarkien metatiedot ja ankkurit. Validoidaan Pydantic-malleilla `forecaster/config.py`:ssä; uusi kenttä YAMLiin vaatii myös kentän malliin (`extra="forbid"`).
- `data/` – ei versionhallinnassa. Älä commitoi `.duckdb`- tai `.parquet`-tiedostoja.
- `app/` – Streamlit-dashboard.

## Konventiot
- Koodi, tunnisteet ja SQL englanniksi; docstringit, kommentit ja käyttäjälle näkyvät viestit suomeksi.
- Taulukkodata Polarsilla (ei pandasia, ellei kirjasto vaadi).
- Kaikki satunnaisuus siemenellä (`seed`-parametri) – tulosten on oltava toistettavia.
- Testit eivät saa käyttää verkkoa: ingest-testit ajetaan tallennetuilla raakatiedostoilla `tests/fixtures/`-kansiosta.
- Testit käyttävät muistinvaraista DuckDB:tä (`duckdb.connect(":memory:")`) tai `tmp_path`ia, ei `data/benchmark.duckdb`:tä.
- Toteuttamaton CLI-komento palauttaa koodin 2 (`_not_implemented`).
- Kaikki SQL kirjoitetaan `forecaster/db/repository.py`:hyn. **DuckDB 2.x** vaatii, että jokaisen lauseen tulos luetaan loppuun ennen seuraavaa työtä samalla yhteydellä (virhe `ResourceInUseException`). Käytä aina apufunktioita `_run`, `_one` ja `_pl`, älä `conn.execute(...).fetchone()`:a. Yhteysolio ei enää tarjoa `.pl()`:tä, vaan Polars-tulos saadaan muodossa `conn.sql(q, params=...).pl()`.

## Matemaattiset sudenkuopat (älä "korjaa" näitä huomaamatta)
- Normalisoitu pistemäärä leikataan välille [1e-3, 1-1e-3] ennen BCE:tä.
- Erottelukyky `a = softplus(a_raw)`; arvausraja `c_j` on kiinteä konfiguraatiosta, ei opittava.
- Poikkeamaresiduaali on **standardoitu** (aukko A4), MAD lasketaan benchmark-kohtaisesti.
- Hinnat luetaan `model_prices`-historiasta (A1), ei `models`-taulun yksittäisestä hinnasta.
- Bootstrapissa θ-epävarmuus otetaan mukaan (A5).
- Epochin `processed_data_for_eci.csv`:n `performance` on **jo** arvausrajalla korjattu. Älä syötä sitä IRT:hen niin, että c_j > 0, koska korjaus tehtäisiin kahdesti (A8). Tuo raakatiedostot.

## Data
- Epoch AI: `https://epoch.ai/data/benchmark_data.zip` (CC BY 4.0). Puretut tiedostot ovat kansiossa `data/raw/epoch_ai/<pvm>/extracted/`. Tärkeimmät: `benchmark_metadata.csv` (arvausraja, katto, julkaisupäivä), `model_metadata.csv` (versio → malli), `<benchmark>.csv` (raakatulokset) ja `epoch_capabilities_index/eci_scores.csv` (vertailukohta).
- Epochin vanhat datapaketit (Internet Archive, 2025-11 alkaen) ovat kansiossa `data/raw/epoch_ai_archive/<aikaleima>/`, ja niitä käyttää ajankohtaan sidottu backtest `forecaster backtest-vintage` (A35). Tavallinen backtest käyttää nykyisiä θ:ita ja katsoo siksi tulevaisuuteen; kalibraatiosta puhuttaessa käytä ajankohtaan sidottua tulosta (`docs/backtest_ajankohta.md`). Komento tallentaa yhteenvedon myös tauluun `forecast_runs` (`kind = 'backtest_vintage'`, vain uusin säilyy), ja Yleiskuva näyttää sen. `get_latest_forecasts` ohittaa sen, koska ajo ei ole viikkoennuste. Viikkoajo (`update`, `run_vintage_backtest`) päivittää vain kannan, koska raportin muuttuminen likaisi työpuun ja estäisi julkaisun. Kun backtest ajetaan käsin uudelleen, päivitä luvut README:ssä ja metodologiassa (molemmat kielet).
- Konfiguraatio: `config/epoch_benchmarks.yaml` (Epochin benchmark → tunniste ja domain; rajat luetaan metatiedoista), `config/benchmarks.yaml` (vain omat testit; sama tunniste ei saa olla kummassakin), `config/model_aliases.yaml` (käsin tehdyt alias-ohitukset), `config/manual_models.yaml` (mallit, joita Epochilla ei vielä ole; Epoch-tuonti lisää ne, Epochin sama tunniste voittaa, eikä niitä viedä julkiseen kantaan). Päivätty uusi versio, jota Epochilla ei ole, lisätään tänne Epochin tunnistetyylillä, ei kohdisteta vanhempaan versioon.
- `model_id` = slug Epochin malliryhmän nimestä, esim. `claude-3-5-sonnet-october-2024`. Versio (`claude-3-5-sonnet-20241022`) on alias.
- `guessing_floor` on **normalisoidulla** asteikolla: Epochin benchmarkeille random_baseline / score_ceiling.
- Datan kartoitus: [docs/datakokeilu_epoch_ai.md](docs/datakokeilu_epoch_ai.md), joka luodaan skriptillä `scripts/spike_epoch_bridges.py`.

## IRT-ajot (K4)
- Tuotantoajo: `forecaster.models.pipeline.run_fit`, ei `fit_and_store`. `fit_and_store` ohittaa karsinnan ja poikkeamat, ja sitä käytetään vain testeissä.
- Overall-ajo nollaa ja asettaa `evaluations.is_outlier`-liput. Domain-ajot käyttävät näitä lippuja ja vaativat olemassa olevan overall-ajon.
- Diagnostiikka: `forecaster fit --report` tuottaa tiedoston `docs/irt_diagnostiikka.md`. Tarkista ECI-Spearman (> 0.9) ja vakaus aina, kun dataa tai ankkureita muutetaan.
- ECI-korrelaatio on toistettavuuden tarkistus (pääosin sama data), ei validointi. Asteikon ennustekyky mitataan komennolla `forecaster validate` (`models/validation.py`, A36): pois jätetyt tulokset ja uuden testin kylmäkäynnistys, tulos `docs/validointi.md`. Aja se, kun IRT-mallia, karsintaa tai ankkureita muutetaan.

## Ennusteet (K5)
- Hinnat: `llm_prices` (simonw, **ei lisenssiä → vain omaan käyttöön**), `manual` (`config/manual_prices.yaml`), `openrouter` (päivittäinen tilannekuva), `openrouter_backfill` (rakennetaan aina uudelleen; nykyhinta julkaisupäivästä, jos muuta historiaa ei ole) ja `vendor` (oma hintakanta `config/vendor_prices/*.yaml`, CC0). Avoimen mallin (vähintään yksi `host`-rivi) rivit tallennetaan lähteellä `vendor_open`, muut lähteellä `vendor`. `get_price_at_dates`:ssa `vendor` ohittaa muut lähteet mallin ensimmäisestä omasta `valid_from`-päivästä alkaen (vanhemmat kuukaudet muista lähteistä); `vendor_open` ei ohita, vaan kunakin päivänä otetaan halvempi omasta ja muiden lähteiden voimassa olevasta hinnasta (oma hinta voi vain laskea sarjaa tai täyttää kuukaudet, joilta muilla lähteillä ei ole hintaa; `openrouter_backfill` on avoimella mallilla vain viimeinen vaihtoehto). `sources=OWN_PRICE_SOURCES` antaa vertailuajon. Avoimille malleille kirjataan (kirjaussääntö, kattavuus vielä osittainen) valmistaja + DeepInfra, Together AI ja Fireworks AI (`host`); ingest tallentaa kunakin päivänä halvimman voimassa olevan (`cheapest_over_hosts`). Rivi merkitään `status: verified` vain, jos arvo on luettu lähde-URL:sta (päiväys `checked`). Alennukset: alennus, jota ei ole ilmoitettu määräaikaiseksi, kirjataan hinnaksi; määräaikaiseksi ilmoitettu kampanja vain, jos päättymispäivä tiedetään (silloin myös paluurivi normaalihintaan); muuten vain huomautukseen. Samoissa tiedostoissa `retirements` (taulu `model_retirements`): malli pois hintasarjasta valmistajan toteutuneesta tai ilmoitetusta sulkupäivästä alkaen, kaikista lähteistä (ilmoitettu päivä päivitetään, jos se siirtyy); avoimille malleille vain, jos mikään isäntä ei tarjoa mallia.
- Kustannustrendi sovitetaan hintaennätyksiin ja sensuroituihin pisteisiin (A16), ja ennuste rajataan välille [markkinan lattia, nykyinen halvin] (A17). Älä palauta kuukausisarjaregressiota.
- Ennusteista jätetään pois mallit, joiden θ-SE > `max_theta_se` (A18).
- Tulkinta (A37, `models/interpret.py`): ennuste käännetään odotetuksi tulokseksi vertailutesteillä (`reference_benchmarks`), ja mitattavuusraja (`measurability_*`) varoittaa, kun ennuste ulottuu alueelle, jolla hyvin mitatut testit erottelevat enää heikosti (raja on sopimus; osa-alueilla vain osa-alueen testit). Eivät muuta ennustetta, joten ne eivät kuulu menetelmäversioon.
- Puuttuvien testitulosten ennusteet (A40, `models/result_forecast.py`, `forecaster forecast-results`): oma menetelmäversio `RESULT_METHOD_VERSION`, joka ei kuulu rintamaennusteen versioon. Muutos vaatii uuden version ja perusteen A40:n tavoin ennen ajoa oikealla datalla. Ratkeamisen toteuma on ensimmäisen tilannekuvan tulos. Kannassa on vain uusin ajo, historia on ennustekirjassa (`results/`). Viikkoajo ei kirjoita raporttia; kun ajat sen käsin valitsimella `--report`, päivitä luvut metodologiassa (molemmat kielet).
- Mallien vertailu (A38): `models/covariance.py` (CR3, rypäs malli × osa-alue) ja `models/comparison.py`. Kovarianssi lasketaan overall-ajon jälkeen, eikä se saa muuttaa `irt_engine.py`:n sovitusta tai keskivirhettä (menetelmä jäädytetty). Validointi: `scripts/validate_comparison.py 200` (noin tunti). Yhden osa-alueen mallien θ-rivit ovat NaN (pois vertailusta); älä korvaa niitä nollilla, koska nollavarianssi tarkoittaa ankkuria. Vain uusimman overall-ajon θ-kovarianssi säilytetään.
- **Menetelmä on jäädytetty (A34).** Kyvykkyys- ja kustannusennusteen menetelmällä on versio `METHOD_VERSION` (`forecaster.py`), joka tallennetaan jokaiseen ennusteeseen, ja toteumaseuranta (A30) raportoi tulokset versioittain. Sormenjälkitesti `tests/test_method_version.py` kaatuu, jos ennusteen tulos muuttuu samalla datalla tai jos `config/forecast.yaml`:n menetelmäkenttä tai koodin menetelmäoletus muuttuu. Menetelmää muutetaan vain näin:
  1. Kirjaa peruste ja odotettu vaikutus ennen kuin muutosta arvioidaan oikealla datalla (rivi menetelmäversiotaulukkoon `TOTEUTUSSUUNNITELMA.md`:ssä, tila "suunniteltu").
  2. Validoi synteettisesti (Monte Carlo), ja pyydä `math-reviewer`ilta katselmointi.
  3. Nosta `METHOD_VERSION`, lisää uusi avain `FINGERPRINTS`-sanakirjaan (`python tests/test_method_version.py`; vanhoja avaimia ei muokata) ja täydennä taulukon rivi.
  Älä viritä menetelmää samalla oikealla datalla, jolla ongelma havaittiin. Refaktorointi ei saa muuttaa sormenjälkeä; jos se muuttaa satunnaislukujen kulutusjärjestystä, se on menetelmämuutos. Jos testi kaatuu pelkän riippuvuuspäivityksen (NumPy, SciPy, statsmodels) jälkeen, kyse ei ole menetelmämuutoksesta: tarkista ja kirjaa erikseen. Vertailuennuste (A32) ja diagnostiikka eivät kuulu versioon, ellei niitä käytetä ennusteissa.

## Dashboard (K6)
- Laskenta ja kuvaajat ovat paketissa `forecaster/dashboard/` (`data.py` testattava ilman Streamlitia, `charts.py` Plotly, `ui.py` välimuisti). `app/pages/*.py` ovat ohuita. SQL on edelleen vain `repository.py`:ssä.
- Dashboard on kaksikielinen. Käyttäjälle näkyvät tekstit kirjoitetaan pareina `tr("suomeksi", "in English")` (`ui.tr`; `data.py` ja `charts.py` saavat `lang`-parametrin). Termien selitteet ja sivuohjeet ovat `guide.py`:n sanakirjoissa `TERMS`/`TERMS_EN` ja `PAGE_GUIDES`/`PAGE_GUIDES_EN`, joiden avainten on vastattava toisiaan. Julkisen version oletuskieli on englanti.
- `POLARS_MAX_THREADS=1` on pakollinen ennen polarsin tuontia (A22), muuten prosessi kaatuu Streamlitin säikeissä. Älä poista asetusta `app/dashboard.py`:stä, CLI:stä tai `tests/conftest.py`:stä.
- Välimuisti käyttää `st.cache_resource`a. Avaimena on kannan muokkausaika, joten uusi `fit` tai `ingest` mitätöi välimuistin. Älä muokkaa välimuistista saatuja olioita paikallaan.
- Sivutestit (`tests/test_dashboard.py`) käyttävät Streamlitin `AppTest`ia synteettisellä tiedostokannalla.
- Julkinen versio: `forecaster export-public` → `public/benchmark.duckdb`, julkaisu `scripts/publish_public.py` haaraan `public-data` (Streamlit Community Cloud, pusku vain käsin `--push`). Uusi taulu lisätään joko `PUBLIC_EXPORT_TABLES`- tai `PUBLIC_EXPORT_EXCLUDED`-luetteloon (`repository.py`). Julkiseen kantaan viedään hinnoista vain oma hintakanta (`OWN_PRICE_SOURCES`, CC0), joten Kustannukset-sivu on julkinen ja laskee pelkästä omasta hintakannasta; sivu, joka tarvitsee muita hintalähteitä tai tallennettuja kustannusennusteita, lisätään joukkoon `LOCAL_ONLY_PAGES` (`ui.py`). Julkiseen kantaan saa viedä vain dataa, jonka lisenssi sallii julkaisun. Julkisen tilan tekstit ("benchmark-data vain Epoch AI:lta", lisenssiteksti) olettavat, että kaikki tulokset tulevat Epochilta; vienti pysähtyy muuhun tuloslähteeseen, ja uuden lähteen kanssa tekstit ja vienti päivitetään yhdessä.

## Päivitys ja CI (K7)
- `forecaster update` (`src/forecaster/update.py`) ajaa koko putken ja tallentaa tuloksen tauluun `pipeline_runs`. Se ajetaan omalla koneella ajastettuna (`scripts/schedule_update.ps1`), ei GitHub Actionsissa (A23). CLI:n `update` pyytää järjestelmää ja näyttöä pysymään hereillä ajon ajaksi (`forecaster/power.py`), koska 2026-12-14 ajo pysähtyi valmiustilaan tunneiksi; toimivuutta Modern Standbyssä ei ole todennettu (tarkistus: Kernel-Power 506/507 järjestelmälokissa ajon aikana). Vaiheiden kestot sisältävät mahdollisen lepotilan. Actions ajaa vain lintin ja testit (`.github/workflows/ci.yml`).
- Ajastettu ajo käyttää valitsinta `--publish`: onnistuneen päivityksen jälkeen `scripts/publish_public.py --push` päivittää julkisen haaran. Julkaisu ohitetaan kriittisen virheen jälkeen, ja sen epäonnistuminen on varoitus. Julkaisu vaatii, että `main` on valittuna eikä seuratuissa tiedostoissa ole commitoimattomia muutoksia. Se rakennetaan paikallisesta `main`ista, joten **puskemattomatkin commitit päätyvät julkiseen haaraan**: älä jätä mainiin ajastuksen yli committia, jota ei saa julkaista.
- Laatuportti (`src/forecaster/release_gate.py`, `forecaster check-release`, A39) ajetaan ennen julkaisua sekä `update --publish`issa että `publish_public.py`:ssä, ja se vertaa kantaa haaran `origin/public-data` kantaan. Estävä löydös on kriittinen virhe, muut ovat varoituksia. Älä löysää rajaa siksi, että se laukesi: selvitä syy ja julkaise aito muutos käsin valitsimella `--accept-changes` (ei ohita rikkinäistä tilaa, `NEVER_ACCEPT`). Rajojen muutos on käyttäjän päätös; päivitä samalla README (molemmat kielet).
- Ennustekirja (`src/forecaster/ledger.py`, haara `forecast-ledger`, työkansio `data/forecast_ledger`): jokainen tallennettu kyvykkyysennuste (`forecasts/`) ja testitulosennusteiden ajo (`results/`) omana tiedostonaan. Kirjaan **vain lisätään**: älä muuta tai poista tiedostoja tai `index.csv`:n rivejä, älä puske haaraa `--force`-valinnalla äläkä yhdistä siihen muita haaroja. Virheellinenkin ennuste jää kirjaan. Julkaistavat kentät ovat luettelossa `FORECAST_FIELDS`; uusi kenttä vain, jos se perustuu pelkkään Epochin dataan (kirja ei tarkista tuloslähteitä itse: jos lisäät muun tuloslähteen, tarkista kirja ennen puskua). `forecast` ja `update` kirjaavat ennusteen heti (uusinta-ajo korvaisi kannan rivin), ja `update --publish` puskee kirjan; epäonnistuminen on varoitus `ledger_failed`. Uusi komento, joka tallentaa ennusteita, kirjaa ne samalla tavalla.
- DuckDB-tiedoston lukko on prosessien välillä poissulkeva myös lukutilassa. Kirjoittava koodi avaa yhteyden kutsulla `Repository.connect(..., wait_seconds=...)` ja pitää sen auki vain vaiheen ajan. Verkkohaut tehdään ennen kuin yhteys avataan.
- Uusi datalähde lisätään myös `update.py`:n `DEFAULT_SOURCES`-listaan. Lista `unknown_aliases` sisältää pelkät tunnisteet, ja ehdotukset menevät kenttään `alias_suggestions`. Uusien nimien hälytys vertaa nimiä ajojen välillä. Oman hintakannan ylläpitohälytykset: `vendor_prices.maintenance_alerts` (warning: vahvistamaton poistuminen eli `checked` puuttuu tai on ennen poistumispäivää, hinnan tarkistus (`checked`, uusin rivi per malli + isäntä) yli `STALE_DAYS` päivää vanha, avoimen mallin muiden lähteiden uusin hinta alle 1/`OPEN_GAP_RATIO` omasta (`open_price_gap`; aidoksi todettu ero kuitataan `gap_checks`-listaan, esim. `config/vendor_prices/market_checks.yaml`, kokonaislukurajalla `max_ratio`, josta muun lähteen hintaa ei voi päätellä, ja varoitus palaa, kun kuittaus on yli `STALE_DAYS` päivää vanha tai suhde ylittää rajan), avoimen painon mallilla vain valmistajan rivejä (`open_without_host`: käsitellään suljettuna, joten kirjaa isäntähinta tai poista rivi); info: poikkeamat > 10 % (avoimilla malleilla vain, kun oma hinta on muita pienempi; tarkistettu poikkeama kuitataan `mismatch_checks`-listaan avaimella malli + oman rivin `valid_from` ja suunnalla `own_lower` ilman muiden lähteiden lukuja, ja tiedote palaa, kun suunta kääntyy, oma rivi vaihtuu tai kuittaus on yli `STALE_DAYS` päivää vanha), tarkistamattomat hintarivit). Ajetaan omana vaiheenaan vain, jos vendor-tuonti onnistui.
- Skeemamuutos: lisää taulu muodossa `IF NOT EXISTS`, kasvata `SCHEMA_VERSION`-arvoa ja lisää vanha versio joukkoon `ADDITIVE_MIGRATIONS_FROM`.

## Julkinen repo
Repo julkaistaan avoimena (MIT). Kaiken versionhallintaan menevän on sovittava julkiseksi:
- Ei henkilötietoja: ei sähköposteja, oikeita nimiä, absoluuttisia paikallisia polkuja (`C:\Users\...`) eikä koneen nimiä koodissa, testeissä, dokumenteissa tai lokeissa. Commitit tehdään GitHubin noreply-osoitteella ilman AI-attribuutiorivejä, ja commit-viestit kirjoitetaan **englanniksi**.
- Ei salaisuuksia: API-avaimet luetaan ympäristömuuttujista tai tiedostosta `.streamlit/secrets.toml` (gitignore), eikä niitä koskaan kirjoiteta koodiin tai konfiguraatioon.
- Data: commitoi vain dataa, jonka lisenssi sallii uudelleenjulkaisun, ja mainitse lähde README:n osiossa "Data ja lisenssit". Lisensoimattomasta lähteestä (llm-prices) johdetut tulosteet, kuten `docs/ennusteet.md`, menevät `.gitignore`en. Uusi generoitu raportti: tarkista ennen commitia, mistä lähteistä sen luvut tulevat.
- Testidata (`tests/fixtures/`) on keksittyä tai lisenssin sallimaa, eikä se ole kopio lisensoimattomasta lähteestä.
- Uusi datalähde: README:n lisenssitaulukkoon lisätään rivi.
- README, metodologia ja datalähdeohje ovat kahdella kielellä: `README.md` / `README.en.md`, `docs/metodologia.md` / `docs/metodologia.en.md` ja `docs/uusi_datalahde.md` / `docs/uusi_datalahde.en.md`. Päivitä aina molemmat kieliversiot samassa muutoksessa, ja pyydä `report-reviewer`ia tarkistamaan, että ne vastaavat toisiaan.
- Käsin syötetyt arvot (esim. `config/manual_prices.yaml`) merkitään lähteineen, ja tarkistamattomat arvot merkitään tarkistamattomiksi.

## Työnkulku
- Päätökset, jotka kuuluvat käyttäjälle (lähteet, kynnysarvot, rajaukset), kysytään AskUserQuestion-monivalintana.
- Uusi kokonaisuus: skill `/implement-milestone K<n>`.
- Uusi datalähde: skill `/add-data-source <nimi>`.
- Ennen valmiiksi ilmoittamista: skill `/verify`.
- IRT- tai ennustekoodin muutoksen jälkeen: pyydä `math-reviewer`-agentilta katselmointi.
- Tulkintaväitteet (raportit, metodologia, README, dashboardin tekstit) kirjataan faktana vain, jos ne on todennettu datasta, testistä tai julkaistusta lähteestä. Muuten ne merkitään hypoteeseiksi. Kun raportin generaattori, generoitu raportti tai dashboardin selite- tai opasteteksti muuttuu, pyydä `report-reviewer`-agentilta katselmointi.
