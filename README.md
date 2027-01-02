# AI Benchmark Aggregator & Forecaster

**Suomeksi** · [English](README.en.md)

Kokoaa tekoälymallien benchmark-tulokset ja hinnat yhteen DuckDB-tietokantaan, sijoittaa mallit yhteiselle kyvykkyysasteikolle (θ, jatkuva 2PL-IRT) ja ennustaa kyvykkyysrintaman kehitystä sekä API-hintojen laskua.

**Sivusto:** [etusivu ja mallihaku](https://www.capabilityforecast.com/fi/) · [sovellus](https://app.capabilityforecast.com/?lang=Suomi)

- Metodologia ja rajoitukset: [docs/metodologia.md](docs/metodologia.md)
- Tekninen määrittely: [ai_benchmark_aggregator_forecaster_tekninen_m_rittely.md](ai_benchmark_aggregator_forecaster_tekninen_m_rittely.md)
- Toteutussuunnitelma: [TOTEUTUSSUUNNITELMA.md](TOTEUTUSSUUNNITELMA.md)
- Uuden datalähteen lisääminen: [docs/uusi_datalahde.md](docs/uusi_datalahde.md)

## Pikaopas

```powershell
forecaster update        # hae data, sovita IRT, laske ennusteet ja backtest (noin 2–5 min)
forecaster dashboard     # avaa dashboard selaimeen (http://127.0.0.1:8501)
```

## Asennus

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev,ui]"
python scripts\fix_editable_pth.py   # tarvitaan, jos polussa on ä/ö-kirjaimia (Python < 3.13)
```

## Käyttö

```powershell
forecaster --help
forecaster check-config     # validoi config/*.yaml
pytest                      # testit (nopeat)
pytest -m slow              # Monte Carlo -validoinnit (~30 s)
```

| Komento | Tila |
|---|---|
| `check-config` | valmis |
| `init-db` | valmis: luo `data/benchmark.duckdb` ja synkronoi benchmarkit |
| `ingest` | valmis: `ingest all` (Epoch + oma hintakanta `vendor`), `ingest epoch_ai --from <kansio>`, `ingest internal --from <csv>` |
| `fit` | valmis: karsinta → sovitus → poikkeamat → uudelleensovitus. `--report` kirjoittaa `docs/irt_diagnostiikka.md` (`--stability none\|key\|all`), `--domain <osa-alue>` linkitetään overall-asteikkoon, `--min-obs`, `--no-outliers`, `--no-anchors` |
| `forecast` | valmis: rintamatrendi, kustannusten puoliintumisaika (tasot määritellään tiedostossa `config/forecast.yaml`), backtest ja aiempien ennusteiden toteutuminen. Tulos kirjoitetaan tiedostoon `docs/ennusteet.md` (paikallinen, ei repossa). Asetukset ovat tiedostossa `config/forecast.yaml` |
| `validate` | valmis: θ-asteikon validointi. Ennustaa tuloksia, joita sovitus ei nähnyt: pois jätetyt tulokset (ristiinvalidointi, vertailukohtina 1PL-tyyppinen malli ja testin keskiarvo) ja uuden testin kylmäkäynnistys (testi kerrallaan pois, parametrit muutamasta tuloksesta). Kirjoittaa `docs/validointi.md`. `--folds`, `--n-cal`, `--no-cold-start`. Kesto noin 2 min, ilman kylmäkäynnistystä noin 20 s |
| `forecast-results` | valmis: ennusteet testeille, joista mallilla ei vielä ole tulosta (IRT-sovituksen mallit, jotka on julkaistu enintään 12 kk sitten ja joiden θ-SE on enintään 1), ja niiden validointi: ennusteet lasketaan vanhoista tilannekuvista ja niitä verrataan myöhemmin ilmestyneisiin tuloksiin. Tallentaa kantaan (Mallit-sivu) ja ennustekirjaan. `--report` kirjoittaa `docs/validointi_testitulokset.md`. Käyttää jo ladattuja tilannekuvia (ks. `backtest-vintage`). Kesto noin 5 min |
| `backtest-vintage` | valmis: ajankohtaan sidottu backtest. IRT sovitetaan jokaiselle lähtöpäivälle uudelleen vain niillä tuloksilla, jotka olivat Epochin datapaketissa sinä päivänä (arkistoidut tilannekuvat Internet Archivesta, ladataan kansioon `data/raw/epoch_ai_archive/`), ja tulosta verrataan tavalliseen backtestiin. Kirjoittaa `docs/backtest_ajankohta.md` ja tallentaa yhteenvedon kantaan (Yleiskuva-sivu). Viikkoajo (`update`) päivittää kannan yhteenvedon, mutta ei raporttia, joten raportin ja dokumenttien luvut ovat viimeisimmästä käsiajosta. `--origins auto` (oletus: lähtöpäivinä tilannekuvien päivät) tai `3,6,9` (kk taaksepäin; tilannekuva voi silloin olla viikkoja vanha), `--no-fetch`, `--n-boot` |
| `dashboard` | valmis: Streamlit-sovellus, jossa on 11 sivua ja ohje: Yleiskuva, Viikkokatsaus (mikä muuttui viikon aikana), Mallit, Mallin tiedot (haku ja yhden mallin tulokset, ennusteet ja hinnat), Mallin vaihto (halvemmat vaihtoehdot nykyiselle mallille), Pistekirja (ennusteiden osumat ja hudit), Benchmarkit, Kustannukset, Simulaattori, Data ja lähteet sekä Datan laatu (vain paikallisesti). Vaatii `fit`-ajon. Tietokanta avataan vain lukutilassa. Päivitysten hälytykset näkyvät jokaisen sivun yläreunassa. `--port`, `--address` |
| `update` | valmis: koko päivitys yhdellä komennolla: haku, tuonti, IRT (kokonaisuus ja osa-alueet), ennusteet, ajankohtaan sidottu backtest (vain kantaan, ei raporttia), testitulosennusteet, viikkokatsaus ja tarkistukset. Windowsissa ajo pyytää järjestelmää ja näyttöä pysymään hereillä ajon ajan, jottei kone siirry lepotilaan kesken ajon. Toimivuutta Modern Standby -koneella ei ole todennettu, eikä pyyntö estä kannen sulkemista tai virtapainiketta. Hälyttää, jos haku tai tuonti kaatuu, tulee uusia tunnistamattomia nimiä tai IRT ei konvergoi. Oman hintakannan ylläpito: varoittaa, kun poistumispäivä on mennyt eikä sitä ole tarkistettu sen jälkeen (`checked` puuttuu tai on aiempi) tai kun poistumattoman mallin isäntäkohtainen uusin hinta on tarkistettu yli 90 päivää sitten (rivit ilman tarkistuspäivää kuuluvat tarkistamattomiin), kun avoimen painon mallilla on vain valmistajan hinta eikä tuoretta tarkistusta isännistä tai kun enintään 120 päivää sitten julkaistulla mallilla on testituloksia mutta ei hintaa eikä tuoretta kuittausta siitä, ettei julkista hintaa ole. Lisäksi se kertoo (info) tarkistamattomien hintarivien määrän. Nämä eivät vaikuta paluukoodiin. Paluukoodi 1 kriittisestä virheestä. Loki: `data/logs/`. `--publish`, `--no-vintage`, `--no-domains`, `--n-boot` (vain ennusteet; backtest käyttää `forecast.yaml`:n arvoa) |
| `export-public` | valmis: vie julkaistavan osan kannasta tiedostoon `public/benchmark.duckdb` (ks. [Julkinen dashboard](#julkinen-dashboard)). `--out` |
| `weekly` | valmis: tallentaa puuttuvat viikkokatsaukset (`update` tekee saman joka viikko) (uudet mallit, kärki, ennusteen muutos ja sen osat). `--push` julkaisee staattisen sivuston ja RSS-syötteen (haara `gh-pages`). Noin minuutti viikkoa kohti |
| `check-prices` | valmis: vertaa oman hintakannan voimassa olevia hintoja tarjoajien hinnastosivuihin tai julkisiin hintarajapintoihin (DeepInfra ja Wafer; `config/price_pages.yaml`) ja listaa muuttuneet, poistuneet ja käsin tarkistettavat hinnat linkkeineen. Noudattaa robots.txt-sääntöjä. Alibaba Cloudin sivua ei haeta (ehdot kieltävät automaattisen haun); hinnat tarkistetaan käsin. Hintoja se ei muuta; `--write` päivittää vain ennallaan olevien rivien tarkistuspäivän (`checked`). Noin puoli minuuttia, ajetaan käsin |
| `assistant` | valmis: MCP-palvelin tekoälyavustajalle (esim. Claude). Julkinen palvelin on osoitteessa `https://mcp.capabilityforecast.com/mcp`, ja liittämisohje on sovelluksen Ohje-sivulla; paikallisen version avustaja käynnistää itse. Kolme lukevaa työkalua: mallin tiedot ja hinnat, halvemmat vaihtoehdot todennäköisyyksineen sekä testitulos tai sen ennuste. Lukee julkista kantaa (`export-public`) ja omaa hintakantaa, laskenta on sama kuin sovelluksessa. Paikallinen versio vaatii asennuksen `pip install -e ".[assistant]"`. `--http` käynnistää palvelimen vain tämän koneen osoitteeseen, ellei `--address` muuta sitä. `--port`, `--db` |
| `open-data` | valmis: kirjoittaa avoimen datan julkaistavan taulun (kyvykkyysarviot, Parquet) ja datakortin kansioon (`--out`) esikatselua varten. Ei julkaise mitään |
| `publish-hf` | valmis: julkaisee staattisen sivuston, sovelluksen, avoimen datan ja avustajatyökalun Hugging Faceen (ks. [Julkinen dashboard](#julkinen-dashboard)). `--only site`, `--only app`, `--only data` tai `--only assistant` julkaisee vain yhden |
| `site --out <kansio>` | valmis: rakentaa staattisen sivuston (etusivu, mallihaku, mallisivut ja viikkokatsaukset) kansioon esikatselua varten, ei julkaise |
| `check-release` | valmis: laatuportti, vertaa kantaa viimeksi julkaistuun ja kertoo, estyykö julkaisu |
| `ledger` | valmis: lisää tallennetut kyvykkyys- ja testitulosennusteet julkiseen ennustekirjaan (haara `forecast-ledger`, pusku `--push`) |

## Automaattinen päivitys

`forecaster update` ajetaan omalla koneella viikoittain Windowsin Tehtävien ajoituksella:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\schedule_update.ps1                          # maanantaisin klo 7
powershell -ExecutionPolicy Bypass -File scripts\schedule_update.ps1 -Day Sunday -Time 20:00  # oma ajankohta
powershell -ExecutionPolicy Bypass -File scripts\schedule_update.ps1 -NoPublish               # ilman julkaisua
powershell -ExecutionPolicy Bypass -File scripts\schedule_update.ps1 -Remove                  # poista ajastus
```

Ajo tehdään piilotettuna nykyisen käyttäjän oikeuksin, kun käyttäjä on kirjautuneena. Jos kone on ajankohtana sammuksissa, ajo tehdään seuraavalla käynnistyksellä. Tulokset ja hälytykset näkyvät dashboardin yläreunassa ja Datan laatu -sivulla. Jos viimeisestä onnistuneesta päivityksestä on yli 10 päivää, dashboard varoittaa vanhasta datasta.

Ajastettu ajo käyttää valitsinta `forecaster update --publish`: kun päivitys onnistuu, julkinen data viedään ja puskataan haaraan `public-data` (ks. [Julkinen dashboard](#julkinen-dashboard)). Jos päivityksessä on kriittinen virhe (haku, tuonti, kokonais-IRT tai ennusteet), julkaisu ohitetaan. Ennen julkaisua ajetaan myös laatuportti (ks. alla). Varoitukset, kuten epäonnistunut osa-aluesovitus, ajankohtaan sidottu backtest tai testitulosennusteet, eivät estä julkaisua (silloin Yleiskuvan backtest-kortti jää edelliseen ajoon). Julkaisu vaatii, että `main` on valittuna, seuratuissa tiedostoissa ei ole commitoimattomia muutoksia ja gitin tunnukset on tallennettu (ajo ei voi kysyä niitä). Julkaisu rakennetaan paikallisesta `main`-haarasta, joten myös puskemattomat commitit julkaistaan. Jos julkaisu epäonnistuu (esimerkiksi haara, julkisen viennin tarkistus tai pusku), siitä tulee varoitus `publish_failed`, mutta paikallinen päivitys on silti tehty.

Laatuportti ajetaan, kun data julkaistaan, ja erikseen komennolla `forecaster check-release`. Se vertaa uutta kantaa viimeksi julkaistuun:

- **Julkaisu estetään**, jos ajo näyttää rikkinäiseltä: mallien θ:n mediaanimuutos on yli 0,10, malleista tai havainnoista katoaa yli 5 %, kehitysvauhti muuttuu yli 0,5 θ/v, 12 kuukauden ennuste (P50) muuttuu yli 1,0 θ, järjestyskorrelaatio Epochin ECI:hin on enintään 0,9, ankkurimalli puuttuu tai on siirtynyt, θ-arvot tai ennuste ovat virheellisiä tai ennuste ei ole samasta IRT-ajosta.
- **Pelkkä varoitus** tulee, jos kärkimalli vaihtuu, kärkikymmenikköön nousee malli, jolla on enintään 5 testitulosta, yksittäisen mallin θ siirtyy yli 0,3 (mallit, joiden keskivirhe on enintään 1), kehitysvauhti muuttuu yli 0,10 θ/v, 12 kuukauden ennuste muuttuu yli 0,2 θ tai ajankohtaan sidotun backtestin osuvuus muuttuu yli 0,10. Varoitus tulee myös, jos julkaistua kantaa tai ECI-lukuja ei voida lukea tai jommastakummasta kannasta puuttuu backtest.

Muutoksesta kertova hälytys kertoo myös, mitä aineistossa muuttui samaan aikaan (esimerkiksi uudet mallit ja testit). Se auttaa etsimään syytä, mutta ei todista sitä. Rajat valittiin ajojen 14.11.–22.12.2026 vaihtelun perusteella. Kun estetty muutos on tarkistettu aidoksi, sen voi julkaista komennolla `scripts/publish_public.py --push --accept-changes`. Rikkinäistä tilaa (ankkurit, virheelliset arvot, ennuste eri IRT-ajosta) ei voi ohittaa.

Päivitys ajetaan omalla koneella eikä GitHub Actionsissa: tietokanta ja dashboard ovat paikallisia. GitHub Actions ajaa vain lintin ja testit (`.github/workflows/ci.yml`).

## Dashboard etäkäytössä (vain omille laitteille)

Dashboard kuuntelee oletuksena vain omaa konetta (`127.0.0.1:8501`). Omille laitteille sen saa näkyviin [Tailscalella](https://tailscale.com/) ilman julkista osoitetta:

1. Asenna Tailscale tälle koneelle ja puhelimeen tai muille laitteille, ja kirjaudu samalla tilillä.
2. Käynnistä dashboard: `forecaster dashboard`
3. Jaa se omaan Tailscale-verkkoon: `tailscale serve --bg 8501`
4. Avaa toisella laitteella `https://<koneen-nimi>.<tailnet>.ts.net`. Tarkka osoite näkyy komennolla `tailscale serve status`.

Pysäytys: dashboard suljetaan painamalla Ctrl+C sen ikkunassa, ja jako lopetetaan komennolla `tailscale serve reset`. Käynnissä oleva dashboard vie noin 0,5 GB muistia eikä tyhjäkäynnillä kuormita prosessoria. Laskenta tapahtuu vain sivuja avattaessa: yleiskuvan ensimmäinen lataus kestää noin 13 s ja simulaattorin sovitus noin 5 s.

## Julkinen dashboard

Dashboardista on julkaistavissa versio, jossa on Epoch AI:n data (CC BY 4.0) ja siitä lasketut tulokset (kyvykkyysasteikko, rintamaennuste, mallien vertailu, benchmarkit ja simulaattori) sekä sivut Kustannukset, Mallin tiedot ja Mallin vaihto oman hintakannan (CC0) hinnoilla. Siinä ei ole muiden lähteiden hintoja, tallennettuja kustannusennusteita eikä Datan laatu -sivua (ks. [Data ja lisenssit](#data-ja-lisenssit)). Kustannusluvut lasketaan myös paikallisesti pelkästä omasta hintakannasta. Se kattaa rajatun joukon malleja, joten tason halvin hinta voi olla todellista markkinahintaa korkeampi.

- `forecaster export-public` kirjoittaa julkisen kannan tiedostoon `public/benchmark.duckdb`. Mukana ovat Epochin tulokset, aliakset ja metatiedot (mallit, testit) sekä niistä lasketut IRT-ajot, θ-kovarianssi ja kyvykkyysennusteet backtesteineen ja toteumaseurantoineen. Hinnoista mukana ovat vain oman hintakannan rivit (lähteet `vendor` ja `vendor_open`) ja poistumispäivät niille malleille, jotka viedään julkiseen kantaan. Vienti kopioi vain sallitut taulut (`PUBLIC_EXPORT_TABLES`). Se pysähtyy virheeseen, jos kannassa on muita tuloslähteitä kuin Epoch AI tai jos jossain tekstisarakkeessa esiintyy kielletyn hintalähteen tunniste (esim. `openrouter`) tai `blended_cost`.
- Dashboard käyttää julkista kantaa, kun paikallista kantaa `data/benchmark.duckdb` ei ole, ja piilottaa silloin Datan laatu -sivun. Kustannukset-sivu laskee ennusteen julkisen kannan hinnoista eli pelkästä omasta hintakannasta. Sivun Mallit-näkymä näyttää mallien nykyhinnan kyvykkyyden (θ) funktiona, kustannusrintaman (mallit, joita mikään muu malli ei ole parempi kyvykkyydessä tai hinnassa olematta huonompi toisessa) ja valittujen mallien hintahistorian.
- Dashboard on suomeksi ja englanniksi. Kieli valitaan sivupalkista, ja valinta näkyy osoitteessa (`?lang=English`), joten linkin voi jakaa valitulla kielellä. Julkisen version oletuskieli on englanti, paikallisen suomi.
- `python scripts/publish_public.py` rakentaa haaran `public-data` (main + julkinen kanta + `requirements.txt`) erilliseen työkansioon `data/public_site`. `--push` puskee haaran GitHubiin. Haarassa on aina vain yksi datacommit mainin päällä, joten pusku korvaa edellisen (`--force`). Ajastettu päivitys tekee tämän automaattisesti (`forecaster update --publish`).
- `forecaster ledger` lisää tallennetut kyvykkyys- ja testitulosennusteet ennustekirjaan (haara [`forecast-ledger`](https://github.com/tapiotorsti/ai-benchmark-forecaster/tree/forecast-ledger), työkansio `data/forecast_ledger`): yksi JSON-tiedosto ennustetta kohden ja `index.csv` tiivisteineen. `--push` puskee haaran ilman `--force`-valintaa, ja komento pysähtyy, jos julkaistua ennustetta on muutettu. `forecaster forecast`, `forecaster forecast-results` ja `forecaster update` kirjaavat ennusteen paikallisesti heti, kun se on laskettu, ja `update --publish` myös puskee kirjan, vaikka julkisen kannan julkaisu ohitettaisiin. Kustannusennusteet eivät ole kirjassa; ennen 2026-12-30 ne käyttivät hintalähteitä, joita ei saa julkaista.
- Staattinen sivusto ([suomeksi](https://www.capabilityforecast.com/fi/), [englanniksi](https://www.capabilityforecast.com/)) rakennetaan samasta julkisesta datasta kuin sovellus: etusivu, haku, sivu jokaiselle mallille ja viikkokatsaukset, joiden osoite ei muutu. Katsaukset saa myös RSS-syötteinä ([suomi](https://www.capabilityforecast.com/fi/feed.xml), [englanti](https://www.capabilityforecast.com/feed.xml)). `update --publish` päivittää sivuston haaraan `gh-pages` onnistuneen julkaisun jälkeen, ja epäonnistuminen on varoitus `site_failed`. Kun data julkaistaan käsin, aja sen jälkeen `forecaster weekly --push`. Se ajaa laatuportin eikä julkaise sivuja, jos portti estää.
- **Avoin data:** `forecaster publish-hf` julkaisee myös [datajoukon](https://huggingface.co/datasets/torget/capability-forecast-data), jossa on mallien kyvykkyysarviot Parquet-tauluna (`src/forecaster/open_data.py`). Sarakkeiden selitteet ja varaukset ovat datakortissa. Testituloksia, ennusteita ja hintoja ei julkaista datajoukossa. Jokainen päivitys on oma versionsa (commit), johon voi viitata.
- **Avustajatyökalu:** `forecaster publish-hf` julkaisee myös MCP-palvelimen ([Space](https://huggingface.co/spaces/torget/capability-forecast-mcp), Docker) osoitteeseen `mcp.capabilityforecast.com`. Palvelin vain lukee, ei vaadi kirjautumista eikä tallenna kyselyjä. Se otetaan samasta julkaisukansiosta kuin sovellus.
- **Kävijälaskuri:** sivustolla `www.capabilityforecast.com` on evästeetön kävijälaskuri ([GoatCounter](https://www.goatcounter.com/help/privacy)). Koodi on tiedoston `src/forecaster/site_assets/site.js` lopussa, ja se toimii vain tässä osoitteessa. Jos julkaiset oman version sivustosta, vaihda osoite ja laskurin tili tai poista laskuri. Mittauksen kuvaus on sivuston Data ja lähteet -sivulla.
- `forecaster publish-hf` julkaisee sivuston ja sovelluksen Hugging Faceen kahtena tilana (Space): [staattinen sivusto](https://huggingface.co/spaces/torget/capability-forecast) osoitteeseen `www.capabilityforecast.com` ja [sovellus](https://huggingface.co/spaces/torget/capability-forecast-app) (Docker) osoitteeseen `app.capabilityforecast.com`. Komento ajaa laatuportin ja ottaa sovelluksen julkaisukansiosta `data/public_site`, joten käsin julkaistaessa järjestys on `scripts/publish_public.py --push`, `forecaster weekly --push`, `forecaster publish-hf`. Se vaatii asennuksen `pip install -e ".[publish]"` (ja sen jälkeen `python scripts/fix_editable_pth.py`, jos polussa on ä- tai ö-kirjaimia) ja kirjautumisen `hf auth login`. `update --publish` tekee tämän automaattisesti, ja epäonnistuminen on varoitus `hugging_face_failed`.
- Myös aiemmat osoitteet päivittyvät: [GitHub Pages](https://tapiotorsti.github.io/ai-benchmark-forecaster/) (haara `gh-pages`) ja Streamlit Community Cloud (haara `public-data`, pääskripti `app/dashboard.py`, Python 3.12).

## Data ja lisenssit

Koodi on MIT-lisensoitu (ks. [LICENSE](LICENSE)). Repo ei sisällä ladattua dataa; se haetaan komennolla `forecaster ingest all` kansioon `data/` (ei versionhallinnassa).

| Lähde | Käyttö | Lisenssi |
|---|---|---|
| [Epoch AI](https://epoch.ai/data) | benchmark-tulokset, mallien metatiedot | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Diagnostiikkaraportit (`docs/irt_diagnostiikka.md`, `docs/datakokeilu_epoch_ai.md`, `docs/validointi.md`) on johdettu tästä datasta (normalisointi, aggregointi, IRT-sovitus), ja lähdemaininta on jokaisen raportin alussa. Julkinen kanta (haara `public-data` ja Hugging Facen sovellustila) sisältää tämän datan ja siitä lasketut tulokset, avoin data (Hugging Facen datajoukko) vain siitä lasketut kyvykkyysarviot ja mallien perustiedot (CC BY 4.0, lähdemaininta datakortissa), ja julkinen dashboard mainitsee lähteen jokaisella sivulla |
| [Mercor, APEX-Agents](https://www.mercor.com/apex/apex-agents-leaderboard/) | APEX-Agents-testin tulokset, haettu Epoch AI:n datan kautta | Omistajan kirjallinen lupa näyttää tulokset, käyttää niitä kyvykkyysarvioissa ja ennusteissa ja pitää ne julkisessa kannassa, kun lähde mainitaan: "Source: Mercor, APEX-Agents". Lupa on annettu tälle projektille. Se koskee vain tuloksia, ei tehtäviä tai arviointiohjeita, eikä se ota kantaa maksulliseen käyttöön. Merkinnät ovat tiedostossa `src/forecaster/owner_credits.py` |
| [Internet Archive](https://web.archive.org/) | Epochin datapaketin vanhat versiot (`backtest-vintage`) | sama data kuin yllä (Epoch AI, CC BY 4.0). Arkistosta käytetään vain tietoa siitä, mitkä tulokset olivat julkaistuja kunakin päivänä. `docs/backtest_ajankohta.md` on johdettu tästä datasta, ja lähdemaininta on raportin alussa |
| [SEC, data.sec.gov](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | viiden yhtiön investoinnit tilinpäätöksistä (`scripts/investment_forecast.py`, koe A53) | [saa kopioida ja jakaa ilman lupaa](https://www.sec.gov/about/privacy-information); lähde pyydetään mainitsemaan. Ei käytetä varsinaisessa ennusteessa. Tiedostoja ei ole repossa: skripti hakee ne valitsimella `--fetch` |
| [Arena, leaderboard-dataset](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) | ihmisten sokkoäänistä lasketut pisteet erilliseen vertailukokeeseen (`scripts/arena_comparison.py`, A54); ei vaikuta kyvykkyysarvioon eikä ennusteisiin | CC BY 4.0. Repossa on vain kokeen 219 mallin pisteet, muokattu (`src/forecaster/dashboard/arena_experiment.json`); ei julkisessa kannassa |
| [Euroopan keskuspankki](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/) | euron viitekurssi Mallin vaihto -sivulla (yksi luku koodissa, päivä mainittu) | lähde mainitaan sivulla |
| `config/manual_models.yaml` | mallit, joita Epoch AI:n datassa ei vielä ole (nimi, valmistaja, julkaisupäivä, avoimet painot), jotta hinnat kohdistuvat niihin julkaisusta alkaen. Ilman benchmark-tuloksia mallilla ei ole θ:aa, joten se ei ole mukana kyvykkyysrintamassa eikä kustannustason malleissa (sen hinta voi silti vaikuttaa markkinan lattiaan, joka rajaa kustannusennustetta alhaalta) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Jokaisella rivillä on valmistajan julkaisutiedotteen URL ja tarkistuspäivä. Kun Epoch lisää saman tunnisteen, Epochin tiedot ohittavat rivin; vain tieto avoimista painoista otetaan riviltä, jos se puuttuu Epochilta. Näitä malleja ei viedä julkiseen kantaan, ellei niillä ole Epochin aliasta tai tuloksia |
| `config/vendor_prices/*.yaml` | oma hintakanta: hinnat pääosin valmistajien omista hinnastoista ja hintatiedotteista (avoimille malleille myös isäntien DeepInfra, Together AI, Fireworks AI, Wafer ja Alibaba Cloud hinnastoista, ei OpenRouterista; isäntä merkitty riville, ja oma hinta on halvin kunakin päivänä voimassa oleva; muut palveluntarjoajat voivat olla selvästi halvempia; avoin malli = mallilla on vähintään yksi isäntärivi tai kirjattu tarkistus, ettei näillä isännillä ole sille hintaa) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Jokaisella rivillä on lähde-URL, mahdollinen arkistolinkki ja tila (`verified` = luettu lähteestä, muuten tarkistamaton) sekä päivä, jona hinta viimeksi luettiin lähteestä tai saman tarjoajan hinnastosivulta tai rajapinnasta, tai päättyneellä rivillä päivä, jona myynnin todettiin loppuneen (`checked`). Kaikki kustannuslaskelmat käyttävät vain tätä hintakantaa. Myös tarkistamattomat rivit ovat käytössä. Tiedostoissa on myös mallien poistumispäivät valmistajien käytöstäpoistosivuilta tai muutoslokeista; malli jätetään poistumispäivästä alkaen pois hintasarjasta. Julkiseen kantaan viedään tämän hintakannan rivit ja poistumispäivät (vain julkiseen kantaan vietäville malleille) |

Kolmannen osapuolen tiedostot: `.claude/skills/developing-with-streamlit/` on Streamlitin agenttiohje (Streamlit Inc. / Snowflake Inc., Apache License 2.0). Tiedostot ovat muuttamattomia, ja lisenssin teksti on samassa kansiossa (`LICENSE`).

Testit käyttävät vain keksittyä dataa (`tests/fixtures/`), eivätkä ne käytä verkkoa.

## Rakenne

```text
config/            benchmarks.yaml, anchors.yaml
data/raw/          ladattu raakadata (ei versionhallinnassa)
src/forecaster/
  config.py        polut ja YAML-validointi
  cli.py           komentorivi
  db/              DuckDB-skeema ja kyselyt (K1)
  ingest/          datalähteiden adapterit (K3)
  models/          IRT-moottori (K2) ja ennusteet (K5)
  dashboard/       dashboardin laskenta, kuvaajat ja välimuisti (K6)
  update.py        automaattinen päivitys ja hälytykset (K7)
app/               Streamlit: dashboard.py (navigaatio) + views/ (11 sivua ja ohje)
scripts/           schedule_update.ps1 (ajastus), fix_editable_pth.py, datakokeilu
docs/              metodologia, datalähdeohje, diagnostiikkaraportit
tests/
```

## Rajoitukset lyhyesti

- Rintamassa on vain noin 20 pistettä, joten ennustevälit ovat leveitä. Mediaani (P50) on jakauman keskikohta, ei ennustus.
- Kalibraatio tarkistetaan liukuvalla backtestillä neljältä lähtöpäivältä. Ajossa 2026-11-18 osumaosuus oli 0.93 ± 0.07 (tavoite 0.80). Tehokkaasti riippumattomia lähtöpäiviä on vain neljä, joten aineisto ei kerro, ovatko välit hyvin kalibroituja, liian leveitä vai liian kapeita. Marraskuun 2024 lähtöpäivän ennuste aliarvioi myöhemmän kehityksen (7 pisteestä 5 välillä). Sovitusikkunat ottavat huomioon jo tapahtuneen vauhdin muutoksen, mutta mikään menetelmä ei ennakoi ennustepäivän jälkeistä muutosta. Tämä backtest käyttää nykyisiä θ-arvoja ja katsoo siksi tulevaisuuteen. Ajankohtaan sidotussa backtestissä (`forecaster backtest-vintage`, 11 lähtöpäivää 2025-11 … 2026-10) väli kattoi toteumista 0.76 lähtöpäivien keskiarvona ja 0.83 pisteistä (käsiajo 2026-12-22; edellisessä käsiajossa 2026-12-10 molemmat 1.00). Kaikki hudit tulevat kahdesta uusimmasta rintamamallista. Tulos on herkkä toteumien θ-arvoille, ja toteumia on vain 10 eri mallista, joten aineisto ei erota, ovatko välit hieman kapeita, oikeita vai liian leveitä. Dashboardin Yleiskuva-sivu näyttää viikkoajon uusimman tuloksen, joka voi poiketa näistä luvuista. Aidosti etukäteen tehtyjen ennusteiden seuranta alkoi 2026-11-19.
- θ on suhteellinen asteikko (GPT-4 kesäkuu 2023 = 0, GPT-5 = 3.5). Raportti ja dashboard kääntävät ennusteen odotetuksi tulokseksi vertailutesteillä (HLE, Remote Labor Index, FrontierMath Tier 4, WeirdML v3) ja näyttävät mitattavuusrajan: sen yläpuolella hyvin mitatut testit erottelevat enää heikosti, joten ennusteen tarkistaminen nykyisillä testeillä on epävarmaa. Raja on sopimus, ja se riippuu yhdestä testistä. Raja ja se, mitkä horisontit ylittävät sen, muuttuvat datan mukana; ajantasainen tilanne näkyy dashboardin Yleiskuva-sivulla.
- Rintamaan päätyy malleja osittain siksi, että niiden mittausvirhe sattui olemaan positiivinen. Ennuste on lähes harhaton havaittujen ennätysten suhteen, mutta todellisen kyvykkyyden suhteen ylöspäin vinoutunut. Raportti ja dashboard näyttävät siksi rinnalla harhakorjatun ennusteen.
- Hinnat ovat halvimpia listahintoja. Toteutunut keskihinta voi olla moninkertainen, jos pyynnöt ohjautuvat kalliimmille palveluntarjoajille, joten kustannusennusteet kuvaavat parasta mahdollista hintaa.
- Poikkeamasuodatus tunnistaa vain jyrkät yksittäistapaukset. Laajaa, tasaista kontaminaatiota se ei havaitse.
- IRT olettaa yhden kyvykkyysulottuvuuden. Osa-alueajot antavat osa-alueittaisen näkymän, mutta käyttävät samoja testiparametreja.

Lisätietoa: [docs/metodologia.md](docs/metodologia.md).
