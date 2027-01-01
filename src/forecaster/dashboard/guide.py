"""Dashboardin opasteet: termien selitteet ja sivukohtaiset "Miten tätä luetaan" -tekstit.

Tekstit ovat yhdessä paikassa, jotta ne pysyvät yhtenäisinä metodologian kanssa
(docs/metodologia.md) ja ne voidaan katselmoida kerralla (report-reviewer). Tulkintaväitteet
kirjataan faktana vain, jos ne on todennettu; muuten ne merkitään hypoteeseiksi tai
sopimuksiksi (CLAUDE.md).
"""

from __future__ import annotations

from forecaster.weekly_site import ASSISTANT_URL

# --- Termit: mittareiden ja taulukon sarakkeiden help=-tekstit --------------------------

TERMS: dict[str, str] = {
    "theta": (
        "Kyvykkyys yhteisellä asteikolla (2PL-IRT). Ankkurit: GPT-4 (kesäkuu 2023) = 0 ja "
        "GPT-5 = 3.5. Asteikko on suhteellinen: θ ei ole prosentti eikä pistemäärä."
    ),
    "theta_se": (
        "θ:n keskivirhe. Suuri SE tarkoittaa epävarmaa θ:aa, yleensä koska mallilla on vähän "
        "tuloksia tai ne ovat heikosti erottelevista testeistä. Ennusteista jätetään pois "
        "mallit, joiden SE ylittää asetuksen max_theta_se (oletuksena 1). Tämä on ennusteen "
        "käyttämä keskivirhe, ja se on simulaation mukaan yleensä liian pieni, koska siinä "
        "tulokset oletetaan toisistaan riippumattomiksi. Mallit-sivulla on varovaisempi arvio."
    ),
    "cautious_se": (
        "θ:n keskivirhe, jossa on mukana se, että mallin tulokset saman osa-alueen testeillä "
        "poikkeavat yhdessä. Simulaatiossa, jossa riippuvuus vastasi dataa, θ ± 1.28 × SE sisälsi "
        "oikean arvon 84–87 %:ssa tapauksista (tavoite 80 %), joten arvio on keskimäärin hieman "
        "varovainen. Yksittäisellä mallilla se voi olla myös liian pieni. Jos tulokset ovat "
        "yhdeltä osa-alueelta, arvio perustuu muiden mallien tyypilliseen korjaukseen (mediaani). "
        "Ennuste käyttää toista, yleensä pienempää keskivirhettä."
    ),
    "uncertain": (
        "θ on heikosti määrätty (ennusteen oma SE suurempi kuin asetus max_theta_se, "
        "oletuksena 1). Tyypillisesti tuloksia on vähän (useimmiten 3–5) ja ne ovat "
        "heikosti erottelevista testeistä. Osalla tuloksia on myös arvausrajalla, ja suurin "
        "SE on tällainen tapaus. Mallit jätetään pois ennusteista."
    ),
    "tier": (
        "Ryhmä alkaa sen parhaasta mallista ja jatkuu ensimmäiseen siitä erottuvaan malliin "
        "(P vähintään asetus comparison_level, oletuksena 0.95). Erottamattomuus ei ole "
        "transitiivista, joten raja on osin sopimus: eri ryhmien mallit voivat olla "
        "erottamattomia, ja saman ryhmän kaksi muuta mallia voivat "
        "erottua toisistaan. Tyhjä: malli ei ole vertailussa, koska sen tulokset ovat yhdeltä "
        "osa-alueelta tai sen CR3-keskivirhe on liian suuri (A38). Raja voi ylittyä myös mallilla, "
        "jota ei ole merkitty epävarmaksi, koska se merkintä perustuu ennusteen käyttämään "
        "keskivirheeseen (HC3), ei taulukon SE-sarakkeeseen."
    ),
    "pairwise": (
        "P(θ_i > θ_j) klusterirobustista kovarianssista (A38): saman mallin tulokset samalla "
        "osa-alueella ovat yksi rypäs, koska ne poikkeavat yhdessä. Normaaliapproksimaatio. "
        "Simulaatiossa 30 parhaan mallin todennäköisyydet olivat varovaisia keskialueella (noin "
        "65 % toteutui 72–73 %:ssa pareista) ja yli 99 %:n alueella hieman "
        "ylivarmoja, eikä muiden mallien todennäköisyyksiä ole "
        "mitattu. Luku kuvaa tulosten epävarmuutta yhdellä kyvykkyysasteikolla, ei paremmuutta "
        "yksittäisessä tehtävässä, eikä se korjaa kärjen valikoitumista (A31). Kahden ankkurin "
        "järjestys on varma sopimuksesta."
    ),
    "rank_interval": (
        "Mallin sija vertailluista malleista, kun θ:iden epävarmuus ja korrelaatiot otetaan "
        "huomioon (oletuksena 5.–95. persentiili, nimellisesti 90 %). Simulaatiossa väli kattoi "
        "oikean sijan 30 parhaalla mallilla 93–94 %:ssa, kaikilla vertailluilla malleilla "
        "87–89 %:ssa ja kahden osa-alueen malleilla noin 84–85 %:ssa tapauksista, eli kärjen "
        "ulkopuolella väli on liian kapea (A38)."
    ),
    "n_domains": (
        "Osa-alueet, joilta mallilla on tuloksia (poistetut poikkeamat pois lukien). Kun niitä "
        "on kaksi, vertailun epävarmuus on arvioitu vain kahdesta ryppäästä ja on siksi epätarkka."
    ),
    "frontier": (
        "Rintama (Pareto): malli, jonka θ ylitti kaikkien aiemmin julkaistujen mallien θ:n. "
        "Saman päivän julkaisuista vain paras."
    ),
    "slope": (
        "Kehitysvauhti: rintaman θ:n kasvu vuodessa. Bootstrap-jakauman mediaani, jossa ovat "
        "mukana sovitusikkunat (A28–A29)."
    ),
    "p50_interval": (
        "P50 on bootstrap-jakauman keskikohta, ei varma ennuste. P10–P90 on nimellisesti 80 %:n "
        "väli yksittäiselle tulevalle rintamamallille; kalibraatiota ei ole vielä todennettu."
    ),
    "n_frontier": (
        "Rintamapisteet sovitusjaksolla. Trendi sovitetaan vain näihin, joten pieni määrä "
        "tarkoittaa epävarmaa trendiä. Alle 12 pisteen rintamalla ennusteväliä levennetään "
        "automaattisesti (A27); synteettisesti noin 9 pisteellä kattavuus oli silloin "
        "nimellistasolla, eikä pienempiä rintamia ole mitattu."
    ),
    "halving": (
        "Aika, jossa tason halvin hinta puolittuu nykyisellä laskuvauhdilla. – tai ∞ = hinta "
        "ei laske."
    ),
    "historical_halving": "Puoliintumisaika koko sovitusjaksolta (vertailukohta nykyvauhdille).",
    "cost_status": (
        "Hinta laskee / lasku pysähtynyt (viimeisen 12 kk:n trendi ei laske) / ei laske / "
        "markkinan lattialla (halvin hinta on jo lähellä koko markkinan halvinta mallia)."
    ),
    "cheapest": (
        "Halvin julkaistu listahinta mallille, jonka θ ≥ taso: (3 × input + output) / 4 USD "
        "miljoonaa tokenia kohden. Toteutunut hinta voi olla moninkertainen."
    ),
    "b": (
        "Vaikeus: θ, jolla malli saa puolet arvausrajan ja katon välisestä vaihteluvälistä. "
        "Kun erottelukyky a on pieni, b ei kuvaa vaikeutta luotettavasti."
    ),
    "a": (
        "Erottelukyky: kuinka jyrkästi tulos nousee θ:n mukana. Pieni a = testi kertoo θ:sta vähän."
    ),
    "c": "Arvausraja: satunnaisarvauksen tulos normalisoidulla asteikolla (Epochin metatiedoista).",
    "saturation": (
        "Parhaan mallin odotettu osuus arvausrajan yläpuolisesta vaihteluvälistä. ≥ 0.9: testi "
        "erottelee kärkimalleja enää heikosti (raja on sopimus, ei mitattu)."
    ),
    "outliers": (
        "Sovituksesta poistetut epäilyttävän hyvät tulokset (robusti z > 3, enintään yksi per "
        "malli). Mahdollinen kontaminaatio, ei todennettu."
    ),
    "residual": (
        "Havaittu − ennustettu tulos. Positiivinen = malli pärjäsi testissä paremmin kuin sen θ "
        "ennustaa."
    ),
    "rmse": "Jäännösten neliökeskiarvon juuri: kuinka hyvin yksi θ selittää mallin tulokset.",
    "selection_bias": (
        "Rintamaan päätyy malleja, joiden mittausvirhe sattui olemaan positiivinen, joten "
        "havaitut ennätykset ovat todellista kyvykkyyttä korkeampia. Harha arvioidaan "
        "parametrisella bootstrapilla (θ̂ oletetaan todeksi ja siihen lisätään mittausvirhe). "
        "Pääennuste koskee havaittuja ennätyksiä; korjattu luku arvioi todellista kyvykkyyttä."
    ),
    "prospective": (
        "Aiemmin tallennetut ennusteet verrattuna niiden jälkeen julkaistuihin rintamamalleihin. "
        "Toisin kuin backtest, ennuste on tehty oikeasti etukäteen (A30). Toteumat ovat "
        "nykyisestä IRT-ajosta, joten mallin θ voi poiketa ennustehetken arvosta."
    ),
    "vintage_backtest": (
        "Ajankohtaan sidottu backtest (A35): jokaiselle lähtöpäivälle IRT ja ennuste sovitetaan "
        "uudelleen vain niillä tuloksilla, jotka olivat silloin Epochin datapaketissa "
        "(arkistoidut tilannekuvat). Luku on lähtöpäivien keskiarvo P10–P90-välille osuneiden "
        "osuudesta; odotus 0.80. Rajoitukset: menetelmän asetukset valittiin saman jakson "
        "backtestien perusteella, joten tulos ei ole otoksen ulkopuolinen. Lähtöpäivät arvioivat "
        "osin samoja malleja, ja toteumien θ ja muut tiedot kuin tulosten julkaisuhetki ovat "
        "nykyisestä datasta. Tulos on herkkä toteumien θ-arvoille, jotka tarkentuvat datan "
        "karttuessa: noin 0.1 θ:n muutos voi siirtää osuutta selvästi. Luku päivittyy "
        "viikkoajossa. Erittely viimeisimmästä käsin ajetusta backtestistä: "
        "docs/backtest_ajankohta.md (luvut voivat poiketa tästä)."
    ),
    "ceiling": (
        "Mitattavuusraja (A37): suurin θ, jossa jokin hyvin mitattu testi (erottelukyky a ≥ 1, "
        "vähintään 15 ajossa ollutta mallia ilman poikkeamia; asetukset tiedostossa "
        "config/forecast.yaml) on noin 88 %:ssa "
        "arvausrajan ja katon välisestä matkasta. Sen yläpuolella hyvin mitatut testit "
        "erottelevat enää heikosti, joten θ-ennusteen tarkistaminen nykyisillä testeillä on "
        "epävarmaa. Raja on sopimus, ei havaittu taitekohta; se riippuu usein yhdestä testistä, "
        "eikä sen omaa epävarmuutta näytetä. Osa-alueilla raja lasketaan osa-alueen testeistä."
    ),
    "reference_score": (
        "Odotettu tulos = osuus testin katosta IRT-kaavalla c + (1 − c)·σ(a(θ − b)) mallille, "
        "jonka θ on rintaman nykyarvo tai ennusteen P50. Se on mallin odotusarvo, ei havaittu "
        'tulos: vertaa sarakkeeseen "Paras havaittu" (se voi olla rintamaa heikomman mallin '
        "tulos). Vertailu ei ole riippumaton tarkistus, koska samat tulokset määräävät testin "
        "parametrit. Käännös koskee havaittuja ennätyksiä, joissa on rintamavalinnan "
        "harha (A31): kun harha on positiivinen, korjatut tulokset ovat matalampia, ja kun "
        "se on negatiivinen, korkeampia. Käännös perii IRT-mallin oletukset "
        "(yksi kyvykkyysulottuvuus, testin parametrit nykyisestä ajosta), eikä se sisällä testin "
        "parametrien epävarmuutta. Mitattavuusrajan yläpuolella se on ekstrapolaatio. "
        "Kyllääntynyt testi on jo nykyrintamalla oman rajansa yläpuolella, joten se ei kerro "
        "ennusteesta juuri mitään. Osa-alueilla näytetään vain osa-alueen omat vertailutestit."
    ),
}


# --- Sivukohtaiset ohjeet ------------------------------------------------------------------

PAGE_GUIDES: dict[str, str] = {
    "overview": """
- **Yläosa** kertoo rintaman nykytason ja 12 kuukauden ennusteen samasta laskennasta kuin
  mittarit.
- **"Miksi ennuste näyttää tältä?"** kokoaa ennusteen luvuista lyhyen arvion: vasemmalla se,
  mistä taso ja väli tulevat, oikealla se, mitä ennusteessa ei ole mukana ja mikä on epävarmaa.
  Teksti päivittyy datan mukana.
- **"Kuinka luotettavia ennusteet ovat?"** kertoo, miten ennusteiden osuvuutta seurataan.
- **Kuvaaja:** jokainen piste on malli julkaisupäivän ja kyvykkyyden θ mukaan. Siniset pisteet
  ovat rintama eli mallit, jotka ylittivät kaikki aiemmat; niissä virhepalkki on ± SE.
- **Taulukko ja lataus:** kaavion yläpuolelta voi vaihtaa mallit, trendin ja ennustevälin
  taulukoksi tai ladata ne CSV-tiedostoina (mitattavuusraja näkyy vain kaaviossa). Molemmat
  noudattavat valittua aikaväliä. Kaavion kulman kamerapainike tallentaa kuvan. Jos jaat
  tietoja eteenpäin, mainitse lähde ja muutokset: "Data: Epoch AI (https://epoch.ai/data),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), muokattu". θ-arvot ja ennusteet
  ovat tämän projektin laskemia, eivät Epochin.
- **Kaistat:** tummempi kaista on trendin epävarmuus, vaaleampi väli yksittäiselle tulevalle
  rintamamallille (P10–P90, nimellisesti 80 %). P50 on jakauman keskikohta, ei varma ennuste.
- **Kehitysvauhti** on rintaman θ:n kasvu vuodessa. Ennuste olettaa, että vauhti jatkuu
  samana; se ei ennakoi tulevia muutoksia vauhdissa.
- **θ:n yksikkö** on suhteellinen: kokonaiskyvykkyydessä GPT-4 (kesäkuu 2023) = 0 ja
  GPT-5 = 3.5 (osa-alueilla GPT-5:n θ poikkeaa tästä). Konkreettisemmin ennuste näkyy osiossa
  "Mitä ennuste tarkoittaa vertailutesteillä" odotettuna tuloksena tunnetuilla testeillä,
  jos osa-alueella on vertailutestejä.
- **Mitattavuusraja** (katkopisteviiva): sen yläpuolella hyvin mitatut testit erottelevat enää
  heikosti, joten sinne ulottuvan ennusteen tarkistaminen nykyisillä testeillä on epävarmaa.
  Raja on sopimus ja riippuu usein yhdestä testistä.
- **Mitä ei voi päätellä:**
  - Rintamassa on vain muutamia kymmeniä pisteitä (määrä näkyy arviossa), joten välit ovat
    leveitä. Kalibraatiota ei voi vielä todentaa: aiempien ennusteiden seuranta alkoi
    2026-11-19, ja ajankohtaan sidotussa backtestissä on vain kymmenkunta eri mallia, eikä
    se ole otoksen ulkopuolinen.
  - Kehitysvauhdin P10–P90 on synteettisessä kokeessa tasaisessa kehityksessä hieman liian
    leveä (kattavuus noin 0.9 nimellisen 0.8:n sijaan). Leveys johtuu sovitusikkunoista (A28).
    Ikkunat valittiin ennustevälin vuoksi, eikä kehitysvauhdin välin kattavuutta vauhdin
    muuttuessa ole mitattu.
  - Rintamaan päätyvät mallit, joiden mittausvirhe sattui olemaan positiivinen, joten ennuste
    koskee havaittuja ennätyksiä. Arviossa kerrotaan harhakorjattu todellinen kyvykkyys (A31), jos
    harhan itseisarvo on vähintään 0.05 θ. Korjaus on likimääräinen, eikä korjatun välin
    kattavuutta ole mitattu.
  - Osa-alueiden θ on laskettu kokonaisasteikon testiparametreilla.
""",
    "weekly": """
- **Vertailu:** sivu vertaa viikon ensimmäisen ennustepäivän ajoa edellisen ennusteviikon
  vastaavaan.
  Muutokset sen jälkeen näkyvät vasta seuraavassa katsauksessa, joten Yleiskuva voi olla edellä.
- **Teksti** kootaan automaattisesti lasketuista luvuista. Se kertoo, mikä luvuissa muuttui, ei
  sitä, miksi mallit kehittyivät.
- **Miksi ennuste muuttui:** ennuste lasketaan uudelleen vaihe vaiheelta. Ensin päivitetään
  aiempien mallien arviot, sitten ennustepäivä ja lopuksi lisätään uudet mallit. Jako riippuu
  järjestyksestä. Alle 0.1 θ:n muutosta ei eritellä.
- **Arvio muuttui:** mallin θ voi muuttua, vaikka malli ei muutu. Uudet tulokset muuttavat
  arviota, ja ne voivat siirtää myös testien vaikeusarvioita. Epävarmuus voi pienentyä tai kasvaa.
- **Lukuja ei muuteta** jälkikäteen, vaikka arviot muuttuisivat. Jälkikäteen kootut katsaukset
  on merkitty.
""",
    "model": """
- **Mitä sivu tekee:** se kokoaa yhden mallin tiedot. Valitun mallin osoitteen voi jakaa linkkinä.
- **Haku** ehdottaa malleja jo osasta nimeä. Jos malli ei löydy, kokeile lyhyempää hakua.
- **Arvioitu sija** on väli, koska mallien järjestystä ei tunneta tarkasti. Se koskee vain
  malleja, joilla on tarpeeksi tuloksia vertailuun.
- **Voittaa muista malleista** on suora laskelma testituloksista. Testin muut mallit voivat olla
  vanhoja, joten uudella mallilla osuus on helposti suuri.
- **Ero odotettuun** vertaa tuloksia mallin omaan yleiseen tasoon. Se kertoo, missä malli on
  suhteessa itseensä vahva, ei sitä, onko se parempi kuin muut.
- **Sija testissä** on laskettu aineistomme malleista, ei kaikista testatuista malleista.
- **Ennusteet** näytetään vain malleille, jotka on julkaistu enintään 12 kuukautta sitten ja joiden
  kyvykkyysarvio on riittävän tarkka.
- **Hinnat** ovat listahintoja omasta hintakannasta. Kaikilla malleilla ei ole hintaa.
""",
    "switch": """
- **Mitä sivu tekee:** se etsii nykyistä malliasi halvemmat mallit ja arvioi, ovatko ne vähintään
  yhtä kyvykkäitä. Kustannus lasketaan samalla tokenimäärällä kuin nyt.
- **Lasku vai tokenit:** lasku muutetaan tokeneiksi nykyisen mallin hinnalla. Se koskee
  rajapinnan (API) käyttöä, ei kiinteitä tilauksia.
- **Todennäköisyys** koskee yleistä kyvykkyyttä kaikissa testeissä (A38). Se kuvaa tulosten
  rajallisuutta, ei sitä, sopiiko malli tehtävääsi. Luotettavuus on testattu
  simulaatiolla vain 30 kärkimallilla.
- **Käyttötarkoitus:** tulokset verrataan suoraan niissä valitun käytön testeissä, joissa
  molemmilla malleilla on tulos. Ehdotetun mallin on pärjättävä vähintään puolessa niistä.
  "Vahvempi" vaatii vähintään kolme yhteistä testiä ja kaksi kolmasosaa pisteistä (tasapeli on
  puoli voittoa). Rajat ovat sopimuksia, eivät tilastollisia testejä.
- **Suurin säästö** on halvin ehdot täyttävä malli. Uudella mallilla voi olla vasta vähän
  tuloksia valitusta käytöstä, vaikka se olisi yleisesti vahva.
- **Hinnat** ovat listahintoja omasta hintakannasta: suljetuilla malleilla valmistajan hinta,
  avoimilla halvin kirjattu palveluntarjoaja. Kaikilla malleilla ei ole hintaa.
- **Mitä ei voi päätellä:** uusi malli voi käyttää enemmän tokeneita samaan tehtävään, jolloin
  säästö pienenee. Kokeile mallia omilla tehtävilläsi ennen vaihtoa.
""",
    "scorecard": """
- **Etukäteen tehdyt** ennusteet on tallennettu ennen kuin tulos oli Epoch AI:n datassa. Tulos on
  voinut olla julki muualla, mutta ennuste ei käyttänyt sitä. Ne ovat vahvin näyttö, mutta
  toteumia kertyy hitaasti.
- **Testi vanhalla datalla** on laskettu jälkikäteen niin, että jokainen ennuste näki vain silloin
  julkaistut tulokset. Pistemäärät ja muut tiedot ovat nykyisestä datasta.
- **Luvattu osuvuus** on 80 %: niin usein toteuman pitäisi osua P10–P90-välille. Selvästi pienempi
  osuvuus tarkoittaa, että välit ovat liian kapeita tai ennusteet järjestelmällisesti liian matalia
  tai korkeita. Selvästi suurempi tarkoittaa liian leveitä välejä.
- **Epävarmuusväli** lasketaan malleittain, koska saman mallin tulokset riippuvat toisistaan.
  Testituloksilla otetaan huomioon myös se, että saman testin virheet voivat olla samansuuntaisia.
  Alle viidestä mallista väliä ei lasketa, ja osuvuuden sijaan näytetään osumien
  määrä toteutuneista ennusteista.
- **Vertailukohta** on yksinkertainen arvaus, joka olisi voitu tehdä samana päivänä. Ennusteesta on
  hyötyä vain, jos sen virhe on pienempi.
- **Hudit:** selitys kertoo, sopiiko huti mittausvirheeseen tai näkyykö sama poikkeama mallin tai
  testin muissa tuloksissa. Se ei kerro, mistä poikkeama johtuu.
- **Testitulokset:** kunkin mallin ja testin ensimmäinen ennuste lasketaan, ja toteuma on
  tulos, joka ilmestyi ensimmäisenä Epoch AI:n datapakettiin. Pistemäärä on nykyisestä datasta,
  joten Epochin myöhempi korjaus muuttaa sitä.
- **Mitä ei voi päätellä:**
  - Kärjen toteumat (θ) ovat nykyisestä IRT-ajosta ja voivat muuttua, kun tuloksia tulee lisää.
  - Epoch ei julkaise tuloksia satunnaisesti valituista testeistä, joten osuvuus koskee
    julkaistuja tuloksia, ei kaikkia avoimia ennusteita.
  - Vanhan datan testissä menetelmän asetukset valittiin osin saman jakson perusteella.
""",
    "models": """
- **Taulukko:** mallien kyvykkyys θ ja sen keskivirhe SE (varovainen arvio: CR3, yhden
  osa-alueen malleilla korjattu HC3; jos sitä ei voi laskea, ennusteen SE). Älä päättele
  kahden mallin järjestystä SE:istä, sillä mallien virheet korreloivat. Ennuste käyttää toista,
  yleensä pienempää keskivirhettä (HC3).
- **Ryhmä ja sijaväli** (A38): ryhmän mallit eivät erotu sen parhaasta mallista. Leveä sijaväli
  tarkoittaa epävarmaa järjestystä. Kärjen ulkopuolella sijavälit ovat simulaation mukaan liian
  kapeita. Tyhjä: malli ei ole vertailussa.
- **Kahden mallin ero:** todennäköisyys, että toinen malli on kyvykkäämpi, kun mallien virheiden
  korrelaatio otetaan huomioon. Valittavana ovat vain vertailussa olevat mallit.
- **Epävarma:** mallit, joiden ennusteessa käytettävä SE ylittää asetuksen `max_theta_se`
  (oletuksena 1). Niiden θ on
  heikosti määrätty. Tyypillisesti tuloksia on vain muutama ja ne ovat heikosti erottelevista
  testeistä. Ne jätetään pois ennusteista.
- **Mallikohtainen näkymä:** havaittu tulos (piste) ja IRT-mallin ennuste (viiva) jokaisessa
  testissä vaikeusjärjestyksessä. Ennuste näytetään myös testeille, joita mallilla ei ole.
- **Jäännös** = havaittu − ennustettu. Suuret jäännökset kertovat, ettei yksi θ selitä mallin
  tuloksia hyvin (esim. malli on vahva yhdellä osa-alueella).
- **Poikkeama:** sovituksesta poistettu epäilyttävän hyvä tulos. Huonoja tuloksia ei poisteta,
  koska ne voivat olla aitoa heikkoutta.
- **Mitä ei voi päätellä:** θ mittaa kykyä niissä testeissä, jotka aineistossa ovat. Se ei ole
  yleinen "älykkyys", ja testien valinta vaikuttaa siihen.
""",
    "benchmarks": """
- **b (vaikeus):** θ, jolla malli saa puolet arvausrajan ja katon välisestä vaihteluvälistä.
- **a (erottelukyky):** kuinka jyrkästi tulos nousee θ:n mukana. Kun a on pieni (alle noin
  0.35), testi kertoo θ:sta vähän, eikä sen b:tä kannata tulkita vaikeutena.
- **c (arvausraja):** satunnaisarvauksen tulos normalisoidulla asteikolla.
- **Saturaatio:** parhaan mallin odotettu osuus vaihteluvälistä. Kun se on ≥ 0.9, testi erottelee
  kärkimalleja enää heikosti (raja on sopimus, ei mitattu).
- **Poistetut poikkeamat:** epäilyttävän hyvät yksittäistulokset (enintään yksi per malli), jotka
  voivat viitata kontaminaatioon. Myös poikkeuksellisen huonot tulokset liputetaan, mutta niitä
  ei poisteta. Laajaa, tasaista kontaminaatiota suodatin ei havaitse.
""",
    "costs": """
- **Näkymät:** *Hinta tasolla* näyttää valitun kyvykkyystason halvimman hinnan ja ennusteen.
  *Mallit* näyttää nykyhinnan kyvykkyyden funktiona malleille, joiden θ on riittävän tarkka
  (θ-SE ≤ ennusteiden raja), sekä valittujen mallien hintahistorian.
- **Kustannusrintama** (Mallit-näkymä): malli on rintamalla, jos mikään muu malli ei ole
  sitä parempi kyvykkyydessä tai hinnassa olematta huonompi toisessa. Rintaman ulkopuolelle
  jäävälle mallille on olemassa vähintään yhtä kyvykäs malli, joka ei ole kalliimpi.
  Rintama lasketaan θ:n piste-estimaateista: useimmat rintaman ulkopuoliset mallit ovat
  θ-keskivirheen päässä niitä hallitsevasta mallista. Hinta on tokenia kohden; tehtävää
  kohden kustannus riippuu myös tokenimäärästä. θ ei myöskään kerro kaikesta, mikä tekee
  mallista käyttökelpoisen (esim. nopeus, kontekstiikkunan enimmäispituus tai kuvasyötteen
  tuki).
- **Iso-kyvykkyyskäyrä:** joka kuukausi halvin malli, jonka θ ≥ valittu taso. Kun käyrä laskee,
  sama kyvykkyys halpenee.
- **Hinta** on halvin julkaistu listahinta (3 × input + output) / 4 USD / 1 M tokenia
  (yhdistetty hinta, kuvaajissa ja taulukoissa "blended"). Valmistajien hinnastot ilmoittavat
  input- ja output-hinnan erikseen; Mallit-näkymän hinta–kyvykkyys-kuvaajan hover-ruutu ja
  taulukko näyttävät ne.
  Toteutunut keskihinta voi olla moninkertainen, joten luvut kuvaavat parasta mahdollista
  hintaa, eivät tyypillistä.
- **Puoliintumisaika** kertoo, kuinka nopeasti tason halvin hinta puolittuu nykyvauhdilla.
- **Ennuste** on rajattu välille [alaraja, nykyinen halvin]: halvin saatavilla oleva hinta ei
  voi nousta. Alaraja h kuukauden päähän on halvin malli, joka on enintään β·h/12 θ tasoa
  heikompi (β = kehitysvauhti; 24 kk:n päähän noin 3.7 θ), jos se on selvästi (alle 2/3)
  halvempi kuin tason nykyinen halvin. Muuten alaraja on koko markkinan halvin (A26,
  heuristiikka).
- **Markkinan lattialla:** tason halvin hinta on jo lähellä koko markkinan halvinta mallia.
  Ennuste olettaa, ettei hinta laske markkinan nykyisen halvimman alle, joten kehityksen
  oletetaan näkyvän kyvykkyyden nousuna samalla hinnalla. Uudet halvat mallit voivat laskea
  lattiaa.
- **Mitä ei voi päätellä:** jos tasolla on alle vuoden hintahistoria, puoliintumisaika on hyvin
  epävarma, eikä lyhyt jakso kerro, jatkuuko lasku.
- **Hintalähteet:** hinnat ovat vain omasta hintakannasta (CC0), joka kattaa rajatun joukon
  malleja. Osalla malleista (etenkin avoimilla) sen historia alkaa vasta havaintopäivästä.
  Siksi tason halvin hinta voi olla todellista markkinahintaa korkeampi, ja puoliintumisaika
  ja tila voivat olla toiset kuin kattavammalla aineistolla. "Koko markkina" ja markkinan
  lattia tarkoittavat tämän hintakannan malleja.
""",
    "simulator": """
- **Mitä tapahtuu:** IRT sovitetaan uudelleen muutetuilla painoilla tai ilman valittuja testejä.
  Tallennettuun ajoon ja tietokantaan ei kosketa.
- **Δθ** on mallin θ:n muutos tallennettuun ajoon nähden. Suuri muutos kertoo, että mallin θ
  nojaa paljon muutettuihin testeihin.
- **Rintaman kulmakerroin** on tässä lineaarinen pienimmän neliösumman suora koko jaksolle (ei
  bootstrapia, ei palaista mallia, ei SE-suodatusta). Se ei ole vertailukelpoinen Yleiskuvan
  kehitysvauhtiin eikä sen koko jakson kulmakertoimeen. Vertaa sitä vain tallennetun ajon
  samaan lukuun (delta).
- Ankkurit pidetään kiinteinä, kunhan ankkurimallit jäävät aineistoon, joten asteikot ovat
  vertailukelpoisia. Keskivirheitä ei lasketa.
""",
    "data_quality": """
- **Päivitysajot:** viikoittaisen `forecaster update` -ajon tila ja hälytykset. WARNING ei ole
  virhe: syy voi olla esim. uusi tunnistamaton nimi tai vanhentunut
  hintatarkistus.
- **Ingest-ajot:** jokaisen datalähteen tuonti, haetut ja tallennetut rivit.
- **Tuntemattomat nimet:** datalähteiden malli- ja testinimet, joita ei tunnistettu. Ne eivät
  välttämättä ole virheitä. Kohdistukset lisätään käsin.
- **Karanteeni:** rivit, joita ei voitu tuoda (esim. malli ilman julkaisupäivää).
""",
}


# --- Englanninkieliset vastineet: sama sisältö, samat avaimet --------------------------

TERMS_EN: dict[str, str] = {
    "theta": (
        "Capability on a common scale (2PL IRT). Anchors: GPT-4 (June 2023) = 0 and "
        "GPT-5 = 3.5. The scale is relative: θ is neither a percentage nor a score."
    ),
    "theta_se": (
        "Standard error of θ. A large SE means an uncertain θ, usually because the model has few "
        "results or they come from weakly discriminating benchmarks. Models whose SE exceeds the "
        "setting max_theta_se (1 by default) are left out of the forecasts. This is the standard "
        "error the forecast uses, and according to simulation it is usually too small, because it "
        "assumes the results are independent of each other. The Models page has a "
        "more cautious estimate."
    ),
    "cautious_se": (
        "Standard error of θ that allows for a model's results on tests in the same domain "
        "deviating together. In a simulation where the dependence matched the data, θ ± 1.28 × SE "
        "contained the true value in 84–87 % of cases (target 80 %), so the estimate is slightly "
        "cautious on average. For an individual model it can also be too small. If the results "
        "come from a single domain, the estimate relies on the typical (median) correction of the "
        "other models. The forecast uses a different, usually smaller standard error."
    ),
    "uncertain": (
        "θ is poorly determined (the forecast's own SE is larger than the setting max_theta_se, "
        "1 by default). "
        "Typically there are few results (most often 3–5) and they come from weakly "
        "discriminating benchmarks. Some also have results at the guessing floor, and the "
        "largest SE is such a case. These models are left out of the forecasts."
    ),
    "tier": (
        "A tier starts from its best model and continues up to the first model that is "
        "distinguishable from it (P at least the setting comparison_level, 0.95 by default). "
        "Indistinguishability is not transitive, so the boundary is partly a convention: models "
        "in different tiers can be indistinguishable, and two other models in the same tier can "
        "be distinguishable from each other. Empty: the model is not in the comparison because "
        "its results come from a single domain or its CR3 standard error is too large (A38). "
        "The limit can also be exceeded by a model that is not marked uncertain, because that "
        "mark is based on the standard error the forecast uses (HC3), not on the SE column of the "
        "table."
    ),
    "pairwise": (
        "P(θ_i > θ_j) from a cluster-robust covariance (A38): a model's results in the same "
        "domain form one cluster, because they deviate together. Normal approximation. In "
        "simulation, the probabilities for the top 30 models were conservative in the middle "
        "range (about 65 % came true in 72–73 % of pairs) and slightly overconfident above 99 %; "
        "the probabilities for other models have not been measured. The number describes the "
        "uncertainty of the results on a single capability scale, not superiority in any single "
        "task, and it does not correct for selection at the top (A31). The order of the two "
        "anchors is certain by convention."
    ),
    "rank_interval": (
        "The model's rank among the compared models, taking the uncertainty and correlations of "
        "the θ values into account (5th–95th percentile by default, nominally 90 %). In "
        "simulation the interval covered the true rank in 93–94 % of cases for the top 30 "
        "models, 87–89 % for all compared models and about 84–85 % for models with two domains, "
        "so outside the top the interval is too narrow (A38)."
    ),
    "n_domains": (
        "Domains in which the model has results (excluding removed outliers). When there are "
        "two, the comparison uncertainty is estimated from only two clusters and is therefore "
        "imprecise."
    ),
    "frontier": (
        "Frontier (Pareto): a model whose θ exceeded the θ of all previously released models. "
        "Of releases on the same day, only the best."
    ),
    "slope": (
        "Pace of progress: growth of frontier θ per year. Median of the bootstrap distribution, "
        "including the fit windows (A28–A29)."
    ),
    "p50_interval": (
        "P50 is the middle of the bootstrap distribution, not a certain forecast. P10–P90 is a "
        "nominally 80 % interval for a single future frontier model; calibration has not yet "
        "been verified."
    ),
    "n_frontier": (
        "Frontier points in the fit period. The trend is fitted to these only, so a small number "
        "means an uncertain trend. With fewer than 12 frontier points the forecast interval is "
        "widened automatically (A27); synthetically, with about 9 points the coverage was then "
        "at the nominal level, and smaller frontiers have not been measured."
    ),
    "halving": (
        "Time for the cheapest price of the level to halve at the current rate of decline. – or "
        "∞ = the price is not falling."
    ),
    "historical_halving": (
        "Halving time over the whole fit period (reference for the current rate)."
    ),
    "cost_status": (
        "Price falling / decline stalled (the trend over the last 12 months is not falling) / "
        "not falling / at the market price floor (the cheapest price is already close to the "
        "cheapest model on the whole market)."
    ),
    "cheapest": (
        "Cheapest published list price for a model with θ ≥ level: (3 × input + output) / 4 USD "
        "per million tokens. The price actually paid can be several times higher."
    ),
    "b": (
        "Difficulty: the θ at which a model gets half of the range between the guessing floor "
        "and the ceiling. When the discrimination a is small, b does not describe difficulty "
        "reliably."
    ),
    "a": (
        "Discrimination: how steeply the score rises with θ. Small a = the benchmark says little "
        "about θ."
    ),
    "c": "Guessing floor: the score of random guessing on the normalised scale (Epoch metadata).",
    "saturation": (
        "The best model's expected share of the range above the guessing floor. ≥ 0.9: the "
        "benchmark now discriminates weakly between top models (the limit is a convention, not "
        "measured)."
    ),
    "outliers": (
        "Suspiciously good results removed from the fit (robust z > 3, at most one per model). "
        "Possible contamination, not verified."
    ),
    "residual": (
        "Observed − predicted score. Positive = the model did better on the benchmark than its "
        "θ predicts."
    ),
    "rmse": "Root mean square of the residuals: how well a single θ explains the model's results.",
    "selection_bias": (
        "Models whose measurement error happened to be positive end up on the frontier, so the "
        "observed records are higher than the true capability. The bias is estimated with a "
        "parametric bootstrap (θ̂ is assumed true and measurement error is added to it). The main "
        "forecast concerns observed records; the corrected figure estimates true capability."
    ),
    "prospective": (
        "Previously saved forecasts compared with frontier models released after them. Unlike a "
        "backtest, the forecast was genuinely made in advance (A30). The outcomes come from the "
        "current IRT run, so a model's θ may differ from its value at forecast time."
    ),
    "vintage_backtest": (
        "Backtest with the data of the time (A35): for each origin date, the IRT model and the "
        "forecast are refitted using only the results that were in Epoch's data package at the "
        "time (archived snapshots). The figure is the mean over origin dates of the share that "
        "fell inside the P10–P90 interval; expected 0.80. Limitations: the method settings were "
        "chosen based on backtests of the same period, so the result is not out of sample. The "
        "origin dates partly evaluate the same models, and the outcomes' θ and all information "
        "other than when results were published come from the current data. The result is "
        "sensitive to the outcomes' θ values, which are refined as data accumulates: a change "
        "of about 0.1 θ can shift the share clearly. The figure is refreshed by the weekly "
        "update. Details from the latest manual run: docs/backtest_ajankohta.md (in Finnish; "
        "figures may differ from this)."
    ),
    "ceiling": (
        "Measurability limit (A37): the largest θ at which some well-measured benchmark "
        "(discrimination a ≥ 1, at least 15 models in the run excluding outliers; settings in "
        "config/forecast.yaml) is at about 88 % of the way from the guessing floor to the "
        "ceiling. Above it, well-measured benchmarks discriminate only weakly, so checking a θ "
        "forecast with current benchmarks is uncertain. The limit is a convention, not an "
        "observed turning point; it often depends on a single benchmark, and its own "
        "uncertainty is not shown. For domains the limit is computed from the domain's "
        "benchmarks."
    ),
    "reference_score": (
        "Expected score = share of the benchmark's ceiling from the IRT formula "
        "c + (1 − c)·σ(a(θ − b)) for a model whose θ is the current frontier or the forecast "
        "P50. It is the model's expected value, not an observed score: compare with the column "
        '"Best observed" (which may be the score of a model weaker than the frontier). The '
        "comparison is not an independent check, because the same results determine the "
        "benchmark's parameters. The translation concerns observed records, which carry the "
        "frontier selection bias (A31): when the bias is positive, corrected scores are lower, "
        "and when it is negative, higher. The translation inherits the IRT model's assumptions "
        "(one capability dimension, benchmark parameters from the current run), and it does not "
        "include the uncertainty of the benchmark parameters. Above the measurability limit it "
        "is an extrapolation. A saturated benchmark is already above its own limit at the "
        "current frontier, so it says almost nothing about the forecast. For domains only the "
        "domain's own reference benchmarks are shown."
    ),
}

PAGE_GUIDES_EN: dict[str, str] = {
    "overview": """
- **The top** states the current frontier and the 12-month forecast from the same computation
  as the metrics.
- **"Why does the forecast look like this?"** is a short assessment built from the forecast's own
  figures: on the left, where the level and the interval come from; on the right, what is not
  included and what is uncertain. The text is updated with the data.
- **"How reliable are the forecasts?"** shows how the accuracy of the forecasts is tracked.
- **Chart:** each point is a model by release date and capability θ. Blue points are the
  frontier, i.e. models that exceeded all earlier ones; their error bar is ± SE.
- **Table and download:** above the chart you can switch the models, the trend and the
  prediction interval to a table or download them as CSV files (the measurability limit is
  shown only in the chart). Both follow the selected time range. The camera button in the
  corner of the chart saves an image. If you share the data, credit the source and note the
  changes: "Data: Epoch AI (https://epoch.ai/data),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified". The θ values and
  forecasts are computed by this project, not by Epoch.
- **Bands:** the darker band is the uncertainty of the trend, the lighter one the interval for a
  single future frontier model (P10–P90, nominally 80 %). P50 is the middle of the
  distribution, not a certain forecast.
- **Pace of progress** is the growth of frontier θ per year. The forecast assumes the rate stays
  the same; it does not anticipate future changes in the rate.
- **The unit of θ** is relative: for overall capability GPT-4 (June 2023) = 0 and
  GPT-5 = 3.5 (in domains GPT-5's θ differs from this). More concretely, the forecast is shown
  in the section "What the forecast means on reference benchmarks" as the expected score on
  known benchmarks, if the domain has reference benchmarks.
- **Measurability limit** (dash-dot line): above it, well-measured benchmarks discriminate only
  weakly, so checking a forecast that reaches there with current benchmarks is uncertain.
  The limit is a convention and often depends on a single benchmark.
- **What cannot be concluded:**
  - The frontier has only a few dozen points (the number is shown in the assessment), so the
    intervals are wide. Calibration cannot be verified yet: tracking of earlier forecasts
    started on 2026-11-19, and the backtest with the data of the time has only about ten
    distinct models and is not out of sample.
  - In a synthetic experiment with steady progress, the P10–P90 of the pace of progress is
    slightly too wide (coverage about 0.9 instead of the nominal 0.8). The width comes from the
    fit windows (A28). The windows were chosen for the sake of the forecast interval, and the
    coverage of the pace interval when the rate changes has not been measured.
  - Models whose measurement error happened to be positive end up on the frontier, so the forecast
    concerns observed records. The assessment gives a bias-corrected estimate of true capability
    (A31) if the absolute bias is at least 0.05 θ. The correction is approximate, and the coverage
    of the corrected interval has not been measured.
  - Domain θ values are computed with the benchmark parameters of the overall scale.
""",
    "weekly": """
- **Comparison:** the page compares the run of the week's first forecast day with that of the
  previous forecast week. Later changes appear only in the next review, so the Overview may be
  ahead.
- **The text** is put together automatically from computed numbers. It tells what changed in the
  numbers, not why the models improved.
- **Why the forecast changed:** the forecast is recomputed step by step. First the estimates of
  earlier models are updated, then the forecast date, and finally the new models are added. The
  split depends on the order. A change of less than 0.1 θ is not broken down.
- **Estimate moved:** a model's θ can change although the model does not. New results change the
  estimate, and they can also shift the estimated difficulty of the tests. The uncertainty can
  shrink or grow.
- **The figures are not changed** afterwards, even if the estimates are revised. Reviews compiled
  afterwards are marked.
""",
    "model": """
- **What the page does:** it gathers the details of one model. The address of the selected model
  can be shared as a link.
- **The search** suggests models from part of the name. If you cannot find a model, try a shorter
  search.
- **Estimated rank** is a range, because the order of the models is not known exactly. It covers
  only models with enough results to be compared.
- **Other models beaten** is a direct count from test results. The other models on a test can be
  old, so a new model easily gets a large share.
- **Versus expected** compares the results with the model's own general level. It shows where the
  model is strong relative to itself, not whether it is better than others.
- **Rank on the test** is computed from the models in our data, not from every model ever tested.
- **Forecasts** are shown only for models released in the past 12 months whose capability estimate
  is precise enough.
- **Prices** are list prices from our own price collection. Not every model has a price.
""",
    "switch": """
- **What the page does:** it finds models that are cheaper than your current one and estimates
  whether they are at least as capable. The cost is computed for the same number of tokens as now.
- **Bill or tokens:** the bill is converted to tokens at your current model's price. It applies to
  use through the API, not to flat subscriptions.
- **The probability** concerns general capability across all tests (A38). It reflects the limited
  number of results, not whether the model suits your task. Its reliability has
  been tested by simulation only for the top 30 models.
- **Intended use:** scores are compared directly on the tests for the chosen use in which both
  models have a result. A suggested model must hold its own in at least half of them. "Stronger"
  requires at least three shared tests and two thirds of the points (a tie is half a win). The
  limits are conventions, not statistical tests.
- **Biggest saving** is the cheapest model that meets the conditions. A new model may have few
  results for the chosen use so far even if it is strong in general.
- **Prices** are list prices from our own price collection: the maker's price for closed models,
  the cheapest recorded provider for open ones. Not every model has a price.
- **What cannot be concluded:** a new model may use more tokens for the same task, which shrinks
  the saving. Test the model on your own tasks before you switch.
""",
    "scorecard": """
- **Made in advance:** these forecasts were saved before the result was in Epoch AI's data. The
  result may have been public elsewhere, but the forecast did not use it. They are the strongest
  evidence, but outcomes accumulate slowly.
- **Test with old data** was computed afterwards so that every forecast saw only the results
  published at the time. The scores and other details come from the current data.
- **The promised accuracy** is 80 %: that is how often the outcome should fall within P10–P90. A
  clearly lower accuracy means that the intervals are too narrow or the forecasts systematically too
  low or too high. A clearly higher one means that the intervals are too wide.
- **The uncertainty interval** is computed by model, because the results of one model depend on each
  other. For test results it also accounts for errors on the same test pointing the same way. It is
  not computed for fewer than five models, and the number of hits out of the resolved
  forecasts is shown instead of the accuracy.
- **The baseline** is a simple guess that could have been made on the same day. The forecast is
  useful only if its error is smaller.
- **Misses:** the explanation tells whether the miss is compatible with measurement error or whether
  the same deviation shows in other results of the model or the test. It does not tell what caused
  the deviation.
- **Test results:** the first forecast for each model and test is counted, and the outcome is the
  result that first appeared in Epoch AI's data package. The score comes from the current data, so a
  later correction by Epoch changes it.
- **What cannot be concluded:**
  - The outcomes of the frontier (θ) come from the current IRT run and can change as results are
    added.
  - Epoch does not publish results for randomly chosen tests, so the accuracy concerns published
    results, not all open forecasts.
  - In the test with old data, the method settings were chosen partly based on the same period.
""",
    "models": """
- **Table:** the models' capability θ and its standard error SE (a cautious estimate: CR3, or
  a corrected HC3 for models with a single domain; if it cannot be computed, the forecast's
  SE). Do not infer the order of two models from their SEs, because the models' errors are
  correlated. The forecast uses a different, usually smaller standard error (HC3).
- **Tier and rank interval** (A38): the models in a tier are not distinguishable from its best
  model. A wide rank interval means an uncertain order. Outside the top, the rank intervals are
  too narrow according to simulation. Empty: the model is not in the comparison.
- **Difference between two models:** the probability that one model is more capable, taking
  the correlation of the models' errors into account. Only models in the comparison can be
  selected.
- **Uncertain:** models whose SE in the forecast exceeds the setting `max_theta_se` (1 by
  default). Their θ is
  poorly determined. Typically there are only a few results and they come from weakly
  discriminating benchmarks. They are left out of the forecasts.
- **Per-model view:** observed score (point) and the IRT model's prediction (line) on each
  benchmark in order of difficulty. The prediction is also shown for benchmarks the model has
  no result on.
- **Residual** = observed − predicted. Large residuals mean that a single θ does not explain
  the model's results well (e.g. the model is strong in one domain).
- **Outlier:** a suspiciously good result removed from the fit. Poor results are not removed,
  because they may be genuine weakness.
- **What cannot be concluded:** θ measures ability on the benchmarks in the data. It is not
  general "intelligence", and the choice of benchmarks affects it.
""",
    "benchmarks": """
- **b (difficulty):** the θ at which a model gets half of the range between the guessing floor
  and the ceiling.
- **a (discrimination):** how steeply the score rises with θ. When a is small (below about
  0.35), the benchmark says little about θ, and its b should not be interpreted as difficulty.
- **c (guessing floor):** the score of random guessing on the normalised scale.
- **Saturation:** the best model's expected share of the range. When it is ≥ 0.9, the
  benchmark now discriminates weakly between top models (the limit is a convention, not
  measured).
- **Removed outliers:** suspiciously good individual results (at most one per model) that may
  indicate contamination. Exceptionally poor results are also flagged, but they are not
  removed. The filter does not detect broad, even contamination.
""",
    "costs": """
- **Views:** *Price at a level* shows the cheapest price and the forecast for the selected
  capability level. *Models* shows the current price against capability for the models whose
  θ is precise enough (θ-SE ≤ the forecasts' limit), and the price history of the selected
  models.
- **Cost frontier** (Models view): a model is on the frontier if no other model beats it on
  capability or price without being worse on the other. For a model off the frontier there is
  a model at least as capable that costs no more. The frontier uses point estimates of θ: most
  models off the frontier are within θ standard error of a model that dominates them. Price is
  per token; the cost per task also depends on how many tokens a model uses. θ also does not
  capture everything that makes a model useful (for example speed, maximum context window or
  support for image input).
- **Iso-capability curve:** each month, the cheapest model with θ ≥ the selected level. When the
  curve falls, the same capability gets cheaper.
- **Price** is the cheapest published list price (3 × input + output) / 4 USD / 1 M tokens
  (a combined price, labelled "blended" in the charts and tables). Vendor price lists show the
  input and output prices separately; the hover box of the Models view's price–capability
  chart and the table show them.
  The average price actually paid can be several times higher, so the figures describe the
  best possible price, not a typical one.
- **Halving time** tells how fast the cheapest price of the level halves at the current rate.
- **The forecast** is bounded to [lower bound, current cheapest]: the cheapest available price
  cannot rise. The lower bound h months ahead is the cheapest model at most β·h/12 θ weaker
  than the level (β = pace of progress; about 3.7 θ at 24 months), if it is clearly (below
  2/3) cheaper than the level's current cheapest. Otherwise the lower bound is the cheapest on
  the whole market (A26, heuristic).
- **At the market price floor:** the level's cheapest price is already close to the cheapest
  model on the whole market. The forecast assumes the price does not fall below the market's current
  cheapest, so progress is assumed to show as rising capability at the same price. New cheap
  models can lower the floor.
- **What cannot be concluded:** if the level has less than a year of price history, the halving
  time is very uncertain, and a short period does not tell whether the decline continues.
- **Price sources:** prices come only from our own price collection (CC0), which covers a
  limited set of models. For some models (mainly open ones) its history starts only at the
  observation date. The cheapest price of a level can therefore be higher than the true market
  price, and the halving time and status can differ from what more complete data would give.
  "The whole market" and the market price floor refer to the models in this collection.
""",
    "simulator": """
- **What happens:** IRT is refitted with changed weights or without the selected benchmarks.
  The saved run and the database are not touched.
- **Δθ** is the change in the model's θ relative to the saved run. A large change means that
  the model's θ relies heavily on the changed benchmarks.
- **Frontier slope** here is a linear least-squares line over the whole period (no bootstrap,
  no piecewise model, no SE filtering). It is not comparable with the pace of progress on the
  Overview page or its whole-period slope. Compare it only with the same figure for the saved
  run (delta).
- The anchors are kept fixed as long as the anchor models remain in the data, so the scales
  are comparable. Standard errors are not computed.
""",
    "data_quality": """
- **Update runs:** status and alerts of the weekly `forecaster update` run. WARNING is not an
  error: the cause can be, for example, a new unrecognised name or an outdated price check.
- **Ingest runs:** the import of each data source, rows fetched and stored.
- **Unknown names:** model and benchmark names from the data sources that were not recognised.
  They are not necessarily errors. Mappings are added by hand.
- **Quarantine:** rows that could not be imported (e.g. a model without a release date).
""",
}


# --- Ohjesivu: johdanto lukijalle, jolle aihe ei ole tuttu ---------------------------------
# Sivu (app/views/help.py): johdanto, tehtäväkortit (linkit sivuille) ja välilehdet. Tekniset
# määritelmät ovat Sanasto-välilehdellä TERMS-sanakirjasta.

HELP_INTRO = """
Sovellus seuraa, kuinka kyvykkäitä tekoälyn kielimallit ovat, kuinka nopeasti parhaat mallit
kehittyvät ja kuinka nopeasti tietyn tasoinen kyvykkyys halpenee. Testitulokset tulevat
Epoch AI:lta, ja data päivitetään kerran viikossa. Epoch testaa uudet mallit viiveellä, joten
aivan uusimmat mallit puuttuvat usein.
"""

HELP_INTRO_EN = """
This app tracks how capable AI language models are, how quickly the best models improve and
how quickly a given level of capability gets cheaper. The test results come from Epoch AI, and
the data is updated once a week. Epoch tests new models with a delay, so the very newest models
are often missing.
"""

# Tehtäväkortit: sivu → (lukijan tavoite, mitä sivu näyttää). Jokainen julkinen sivu on mukana
# (testi valvoo), jotta uusi sivu ei unohdu ohjeesta.
HELP_TASKS: dict[str, tuple[str, str]] = {
    "model.py": ("Tutustu yhteen malliin", "Taso, testitulokset, ennusteet ja hinnat."),
    "models.py": ("Vertaa malleja", "Kaikki mallit järjestyksessä ja kahden mallin ero."),
    "switch.py": ("Löydä halvempi malli", "Vaihtoehdot nykyiselle mallillesi ja säästö."),
    "overview.py": ("Katso ennuste", "Mihin parhaiden mallien kyvykkyys on menossa."),
    "weekly.py": ("Mitä muuttui viikossa?", "Uudet mallit, testitulokset ja ennusteen muutos."),
    "scorecard.py": ("Ovatko ennusteet osuneet?", "Ennusteet verrattuna toteutuneeseen."),
    "costs.py": ("Seuraa hintoja", "Kuinka nopeasti sama kyvykkyys halpenee."),
    "benchmarks.py": ("Tutki testejä", "Vaikeus, erottelukyky ja lähes ratkaistut testit."),
    "simulator.py": (
        "Kokeile omia painotuksia",
        "Miten arviot muuttuvat, jos testejä painotetaan toisin.",
    ),
    "sources.py": ("Tarkista lähteet", "Mistä data tulee, kuinka tuoretta se on ja lisenssit."),
}
HELP_TASKS_EN: dict[str, tuple[str, str]] = {
    "model.py": ("Look up one model", "Level, test results, forecasts and prices."),
    "models.py": ("Compare models", "All models in order, and the gap between two models."),
    "switch.py": ("Find a cheaper model", "Alternatives to your current model and the saving."),
    "overview.py": ("See the forecast", "Where the capability of the best models is heading."),
    "weekly.py": (
        "What changed this week?",
        "New models, test results and the change in the forecast.",
    ),
    "scorecard.py": ("Have the forecasts held up?", "Forecasts compared with what happened."),
    "costs.py": ("Follow prices", "How quickly the same capability gets cheaper."),
    "benchmarks.py": ("Explore the tests", "Difficulty, discrimination and nearly solved tests."),
    "simulator.py": (
        "Try your own weights",
        "How the estimates change if tests are weighted differently.",
    ),
    "sources.py": ("Check the sources", "Where the data comes from, how fresh it is and licences."),
}

# Aiheet välilehdittäin: avain → (otsikko, lyhyt selitys, tarkennus "Lue lisää" -osioon tai "").
# Aiheiden theta ja forecast yläpuolella on kuva oikeilla luvuilla; forecast-tekstin numerot
# 1–4 vastaavat kuvan merkkejä (charts.help_forecast).
HelpTopics = dict[str, tuple[str, str, str]]
HELP: dict[str, HelpTopics] = {
    "basics": {
        "theta": (
            "Kyvykkyys θ",
            """
θ (theta) on mallin paikka yhteisellä asteikolla. **Mitä suurempi θ, sitä vaikeampia tehtäviä
malli todennäköisesti ratkaisee.** Se ei ole prosentti eikä pistemäärä.
""",
            """
Mallit on testattu eri testeillä, joten tilastollinen malli sijoittaa ne samalle asteikolle.
Kokonaiskyvykkyydelle on sovittu kaksi vertailukohtaa: GPT-4 (kesäkuu 2023) = 0 ja GPT-5 = 3.5.
Asteikko toimii vähän kuten celsiusasteet: nollakohta on sovittu, ja olennaista on mallien
välinen ero. θ 4 ei ole kaksi kertaa niin kyvykäs kuin θ 2.
""",
        ),
        "forecast": (
            "Ennuste",
            """
1. **Siniset pisteet** ovat rintama: malleja, joiden θ-arvio on korkeampi kuin yhdenkään
   aiemmin julkaistun mallin.
2. **Pystyviiva** on tämä päivä.
3. **Katkoviiva** on arvioitu kehityssuunta.
4. **Sininen alue** on väli, jolle uuden ennätysmallin pitäisi osua 8 kertaa 10:stä.
   Tämä on tavoite, jota ei ole vielä voitu todentaa.
""",
            """
Väliä merkitään P10–P90. P50 on ennusteen keskikohta: puolet ennustejakaumasta on sen alla.
Välin toteutumista seurataan Yleiskuvassa ja Pistekirjassa. Yleiskuvan
kaaviossa on lisäksi tummempi alue, joka kuvaa vain kehityssuunnan epävarmuutta.

Ennuste olettaa, että viime vuosien kehitysvauhti jatkuu. Vauhti arvioidaan vuoden 2023
jälkeisistä rintamamalleista, viimeisimpiä vuosia painottaen.

Arviot tarkentuvat datan karttuessa, joten rintama voi muuttua. Rintamaan päätyy myös malleja,
joiden tulokset sattuivat olemaan onnekkaita, joten havaitut ennätykset ovat keskimäärin hieman
todellista kyvykkyyttä korkeampia. Yleiskuva näyttää myös korjatun arvion.
""",
        ),
        "benchmark": (
            "Testi eli benchmark",
            """
Malli ratkaisee esimerkiksi matematiikan tai ohjelmoinnin tehtäviä. Tulos on yleensä oikein
ratkaistujen tehtävien osuus.
""",
            "",
        ),
        "se": (
            "Epävarmuus (SE)",
            """
Keskivirhe kertoo, kuinka tarkasti θ tunnetaan. Pieni ero kahden mallin välillä voi olla
sattumaa.
""",
            """
Keskivirhe on usein suuri mallilla, jolla on vähän testituloksia tai tuloksia vain heikosti
erottelevista testeistä. Mallit-sivu kertoo, erottuvatko kaksi mallia toisistaan.
""",
        ),
        "price": (
            "Tokenit ja hinta",
            """
Mallit käsittelevät tekstiä tokeneina eli sanoina tai sanojen osina. Hinnat ovat dollareita
miljoonaa tokenia kohden.
""",
            """
OpenAI:n nyrkkisäännön mukaan yksi token on englanniksi noin ¾ sanaa. Syöte (input) ja
mallin vastaus (output) hinnoitellaan erikseen. Sovellus yhdistää ne yhdeksi luvuksi (blended)
kaavalla (3 × input + output) / 4.

**Esimerkki:** jos input maksaa 2 USD ja output 10 USD, yhdistetty hinta on
(3 × 2 + 10) / 4 = 4 USD.

Kaava olettaa syötettä olevan kolme kertaa enemmän kuin vastausta. Tämä on sopimus: todellinen
suhde vaihtelee käytön mukaan, ja esimerkiksi päättelevät mallit tuottavat paljon
vastaustokeneita.
""",
        ),
    },
    "charts": {
        "hover": (
            "Pisteen tiedot",
            "Vie hiiri pisteen päälle tai napauta sitä, niin näet mallin nimen ja luvut.",
            "",
        ),
        "page_help": (
            "Apua sivuilla",
            """
Lähes jokaisella sivulla on yläosassa osio "Miten tätä luetaan". Lukujen vieressä oleva
?-kuvake selittää luvun.
""",
            "",
        ),
        "log": (
            "Logaritminen hinta-asteikko",
            """
Hintakuvaajissa 0.1 → 1 → 10 USD ovat yhtä pitkän matkan päässä toisistaan. Näin halvat ja
kalliit mallit mahtuvat samaan kuvaan. Suora laskeva viiva tarkoittaa, että hinta laskee joka
vuosi samassa suhteessa.
""",
            "",
        ),
        "cost_band": (
            "Kustannusennusteen kaista",
            """
Väli koskee tason halvinta hintaa. Ennuste on rajattu nykyisen halvimman hinnan ja markkinan
lattian väliin, joten kapea kaista voi johtua rajauksesta eikä varmuudesta.
""",
            "",
        ),
        "cost_frontier": (
            "Kustannusrintama",
            """
Mallit, joille ei löydy toista mallia, joka olisi vähintään yhtä kyvykäs ja enintään yhtä
kallis. Rintama lasketaan θ:n piste-estimaateista, joten moni rintaman ulkopuolinen malli on
epävarmuuden rajoissa yhtä hyvä.
""",
            "",
        ),
        "halving": (
            "Puoliintumisaika",
            """
Aika, jossa tietyn kyvykkyystason halvin hinta puolittuu, jos hinta laskee jatkossakin
nykyvauhtia.
""",
            "",
        ),
    },
    "limits": {
        "own_use": (
            "θ ei kerro sopivuudesta omaan käyttöösi",
            """
θ mittaa kykyä niissä testeissä, jotka aineistossa ovat. Se ei ole yleinen "älykkyys", ja
mallin hyöty omassa käytössäsi voi poiketa.
""",
            "",
        ),
        "contamination": (
            "Testitulos voi olla liian hyvä",
            """
Näin voi käydä, jos testin tehtävät ovat päätyneet mallin koulutusdataan. Tuloksia, jotka ovat
selvästi parempia kuin mallin muut tulokset antavat odottaa, poistetaan (enintään yksi mallia
kohden).
""",
            """
Syy poikkeavaan tulokseen voi olla koulutusdata, mutta sitä ei ole todennettu. Jos malli on
nähnyt monen testin tehtäviä tasaisesti, suodatin ei huomaa sitä.
""",
        ),
        "list_price": (
            "Hinta on listahinta",
            """
Hinnat ovat halvimpia julkaistuja listahintoja, avoimilla malleilla usein jonkin
palveluntarjoajan hinta. Maksettu hinta voi olla moninkertainen, ja tehtäväkohtainen kustannus
riippuu lisäksi siitä, kuinka monta tokenia malli käyttää.
""",
            "",
        ),
        "trend": (
            "Ennuste jatkaa nykyistä kehitystä",
            """
Ennusteet jatkavat viime vuosien kehitysvauhtia. Ne eivät ennakoi läpimurtoja tai hidastumista.
""",
            "",
        ),
    },
    "assistant": {
        "what": (
            "Mitä voit kysyä",
            """
Voit liittää tämän palvelun omaan tekoälyavustajaasi, esimerkiksi Claudeen. Silloin avustaja voi
hakea vastauksen täältä sen sijaan, että luottaisi muistiinsa. Jos se ei tee niin, pyydä sitä
käyttämään AI Capability Forecast -liitintä. Kysy vaikkapa:

- Mikä on halvin malli, joka on todennäköisesti vähintään yhtä hyvä kuin Claude Opus 5?
- Paljonko Claude Opus 5.6 maksaa, ja kuinka hyvä se on?
- Miten Claude Opus 5.6 pärjäisi MazeBenchissä?
""",
            "",
        ),
        "connect": (
            "Liittäminen Claudeen",
            """
1. Avaa Clauden selainversiossa [liittimet](https://claude.ai/customize/connectors).
2. Valitse **Add** ja **Add custom connector**.
3. Liitä yllä oleva osoite ja valitse **Continue**. Valitse kirjautumistavaksi **No sign-in** ja
   lopuksi **Add**.
4. Ota liitin käyttöön keskustelussa **+**-painikkeesta.
""",
            f"""
Ohje on Pro- ja Max-tilauksille. Ilmaisessa Claudessa voi olla yksi oma liitin. Team- ja
Enterprise-tilauksissa liittimen lisää organisaation omistaja.

**Claude Code:** aja komento

```
claude mcp add --transport http ai-capability-forecast {ASSISTANT_URL}
```

**VS Code:** aja komentopaletista **MCP: Add Server** ja anna osoite.

**ChatGPT:** valitse selainversion **Plugins**-sivulla plus-painike ja **Add custom MCP server**.
OpenAI:n ohjeen mukaan toiminto on Business-, Enterprise- ja Edu-tilauksissa.

Olemme kokeilleet työkalua Claudessa ja Claude Codessa. Claudeen lisätty liitin toimi myös
Android-sovelluksessa. VS Coden ja ChatGPT:n ohjeet perustuvat palvelujen omiin ohjeisiin (luettu
30.12.2026).
""",
        ),
        "good_to_know": (
            "Hyvä tietää",
            """
- Luvut lasketaan samalla tavalla kuin sovelluksessa, ja samat rajoitukset koskevat niitä.
- Hinnat ja säästöt koskevat rajapintakäyttöä, josta maksetaan tokenien mukaan, eivät
  kuukausitilauksia, kuten Claude Prota.
- Avustaja kirjoittaa vastauksen itse ja voi tulkita lukuja väärin. Tarkista tärkeä asia
  sovelluksesta.
- Jos palvelua ei ole käytetty pariin päivään, käynnistyminen kestää hetken. Yritä silloin
  uudelleen.
""",
            """
Palvelu on ilmainen eikä vaadi kirjautumista. Avustaja lähettää sille mallin nimen ja muut
haun ehdot, kuten kuukausilaskun, jos kerrot sen. Palvelin ei tallenna niitä. Se toimii Hugging
Facessa, jolla on omat käytäntönsä.
""",
        ),
    },
}

HELP_EN: dict[str, HelpTopics] = {
    "basics": {
        "theta": (
            "Capability θ",
            """
θ (theta) is a model's position on a common scale. **The higher θ is, the harder the tasks the
model is likely to solve.** It is neither a percentage nor a score.
""",
            """
The models have been tested on different benchmarks, so a statistical model places them on the
same scale. For overall capability, two reference points are fixed by convention: GPT-4 (June
2023) = 0 and GPT-5 = 3.5. The scale works a bit like degrees Celsius: the zero point is agreed,
and what matters is the difference between models. θ 4 is not twice as capable as θ 2.
""",
        ),
        "forecast": (
            "The forecast",
            """
1. **Blue points** are the frontier: models whose θ estimate is higher than that of any earlier
   released model.
2. **The vertical line** is today.
3. **The dashed line** is the estimated direction of progress.
4. **The blue area** is the range a new record-setting model should fall into 8 times out of 10.
   This is a target that cannot be verified yet.
""",
            """
The range is written P10–P90. P50 is the middle of the forecast: half of the forecast distribution
lies below it. How often the range is hit is tracked on the Overview and Scorecard pages. The
chart on the Overview page also has a darker area, which shows only the uncertainty of the
direction of progress.

The forecast assumes that the pace of progress of recent years continues. The pace is estimated
from frontier models since 2023, weighting the most recent years.

The estimates become more precise as data accumulates, so the frontier can change. Models whose
results happened to be lucky also end up on the frontier, so the observed records are on average
slightly above the true capability. The Overview page also shows a corrected estimate.
""",
        ),
        "benchmark": (
            "Test, or benchmark",
            """
The model solves, for example, maths or programming tasks. The result is usually the share of
tasks solved correctly.
""",
            "",
        ),
        "se": (
            "Uncertainty (SE)",
            """
The standard error tells how precisely θ is known. A small difference between two models can be
chance.
""",
            """
The standard error is often large for a model with few test results or with results only from
weakly discriminating benchmarks. The Models page shows whether two models can be told apart.
""",
        ),
        "price": (
            "Tokens and price",
            """
Models process text as tokens, which are words or parts of words. Prices are in dollars per
million tokens.
""",
            """
OpenAI's rule of thumb is about ¾ of an English word per token. The input and the model's
response (output) are priced separately. The app combines them into one figure (blended) with the
formula (3 × input + output) / 4.

**Example:** if input costs 2 USD and output 10 USD, the blended price is
(3 × 2 + 10) / 4 = 4 USD.

The formula assumes three times as much input as output. This is a convention: the actual ratio
depends on usage, and reasoning models, for example, produce many output tokens.
""",
        ),
    },
    "charts": {
        "hover": (
            "Details of a point",
            "Hover over or tap a point to see the model's name and figures.",
            "",
        ),
        "page_help": (
            "Help on the pages",
            """
Almost every page has a "How to read this" section at the top. The ? icon next to a figure
explains it.
""",
            "",
        ),
        "log": (
            "Logarithmic price scale",
            """
In the price charts, 0.1 → 1 → 10 USD are the same distance apart. This fits cheap and expensive
models in one chart. A straight falling line means the price falls by the same proportion every
year.
""",
            "",
        ),
        "cost_band": (
            "Band of the cost forecast",
            """
The interval refers to the cheapest price at the level. The forecast is bounded between the
current cheapest price and the market floor, so a narrow band can come from the bounds rather
than certainty.
""",
            "",
        ),
        "cost_frontier": (
            "Cost frontier",
            """
Models for which there is no other model that is at least as capable and at most as expensive.
The frontier is computed from point estimates of θ, so many models off the frontier are equally
good within the uncertainty.
""",
            "",
        ),
        "halving": (
            "Halving time",
            """
The time it takes for the cheapest price at a given capability level to halve, if the price
keeps falling at its current rate.
""",
            "",
        ),
    },
    "limits": {
        "own_use": (
            "θ does not tell how well a model suits your work",
            """
θ measures ability on the benchmarks in the data. It is not general "intelligence", and a
model's usefulness for your own work may differ.
""",
            "",
        ),
        "contamination": (
            "A test result can be too good",
            """
This can happen if the benchmark's tasks have ended up in the model's training data. Results
that are clearly better than the model's other results would suggest are removed (at most one
per model).
""",
            """
Training data may be the reason for an unusual result, but this has not been verified. If a
model has seen the tasks of many benchmarks evenly, the filter does not notice it.
""",
        ),
        "list_price": (
            "Prices are list prices",
            """
Prices are the cheapest published list prices, for open models often the price of a hosting
provider. The price actually paid can be several times higher, and the cost per task also
depends on how many tokens the model uses.
""",
            "",
        ),
        "trend": (
            "The forecast extends current progress",
            """
The forecasts extend the pace of progress of recent years. They do not anticipate breakthroughs
or slowdowns.
""",
            "",
        ),
    },
    "assistant": {
        "what": (
            "What you can ask",
            """
You can connect this service to your own AI assistant, such as Claude. The assistant can then look
the answer up here instead of relying on its memory. If it does not, ask it to use the AI
Capability Forecast connector. Try asking:

- What is the cheapest model that is probably at least as good as Claude Opus 5?
- How much does Claude Opus 5.6 cost, and how good is it?
- How would Claude Opus 5.6 do on MazeBench?
""",
            "",
        ),
        "connect": (
            "Connecting it to Claude",
            """
1. Open [connectors](https://claude.ai/customize/connectors) in Claude on the web.
2. Select **Add** and **Add custom connector**.
3. Paste the address above and select **Continue**. Choose **No sign-in** as the sign-in method,
   and then select **Add**.
4. Turn the connector on in a conversation from the **+** button.
""",
            f"""
These steps are for the Pro and Max plans. Free Claude accounts can have one custom connector. On
the Team and Enterprise plans, an organization owner adds the connector.

**Claude Code:** run the command

```
claude mcp add --transport http ai-capability-forecast {ASSISTANT_URL}
```

**VS Code:** run **MCP: Add Server** from the command palette and enter the address.

**ChatGPT:** on the **Plugins** page of the web version, select the plus button and **Add custom
MCP server**. According to OpenAI's instructions, this is available on the Business, Enterprise and
Edu plans.

We have tried the tool in Claude and Claude Code. A connector added to Claude also worked in the
Android app. The VS Code and ChatGPT steps are based on the services' own instructions (read on
30 Dec 2026).
""",
        ),
        "good_to_know": (
            "Good to know",
            """
- The figures are computed in the same way as in the app, and the same limits apply to them.
- Prices and savings are for API use billed by the token, not for monthly subscriptions such as
  Claude Pro.
- The assistant writes the answer itself and can misread the figures. Check anything important in
  the app.
- If the service has not been used for a couple of days, it takes a moment to start. Try again then.
""",
            """
The service is free and needs no sign-in. The assistant sends it the model name and the other
search conditions, such as your monthly bill if you mention it. The server does not store them. It
runs on Hugging Face, which has its own practices.
""",
        ),
    },
}

_DOCS = "https://github.com/tapiotorsti/ai-benchmark-forecaster/blob/main/docs/"
METHOD_URL = _DOCS + "metodologia.md"
METHOD_URL_EN = _DOCS + "metodologia.en.md"

# Sanaston otsikot TERMS-avaimille (suomi, englanti)
TERM_LABELS: dict[str, tuple[str, str]] = {
    "theta": ("Kyvykkyys θ", "Capability θ"),
    "theta_se": ("Keskivirhe (SE)", "Standard error (SE)"),
    "cautious_se": ("Varovainen keskivirhe", "Cautious standard error"),
    "uncertain": ("Epävarma", "Uncertain"),
    "tier": ("Ryhmä", "Tier"),
    "pairwise": ("Kahden mallin ero", "Difference between two models"),
    "rank_interval": ("Sijaväli", "Rank interval"),
    "n_domains": ("Osa-alueita", "Domains"),
    "frontier": ("Rintama", "Frontier"),
    "slope": ("Kehitysvauhti", "Pace of progress"),
    "p50_interval": ("P50 ja P10–P90", "P50 and P10–P90"),
    "n_frontier": ("Rintamapisteet", "Frontier points"),
    "selection_bias": ("Rintamavalinnan harha", "Frontier selection bias"),
    "ceiling": ("Mitattavuusraja", "Measurability limit"),
    "reference_score": ("Odotettu tulos vertailutesteillä", "Expected score on reference tests"),
    "prospective": ("Etukäteen tehdyt ennusteet", "Forecasts made in advance"),
    "vintage_backtest": ("Backtest silloisella datalla", "Backtest with the data of the time"),
    "b": ("Vaikeus b", "Difficulty b"),
    "a": ("Erottelukyky a", "Discrimination a"),
    "c": ("Arvausraja c", "Guessing floor c"),
    "saturation": ("Saturaatio", "Saturation"),
    "outliers": ("Poikkeamat", "Outliers"),
    "residual": ("Jäännös", "Residual"),
    "rmse": ("RMSE", "RMSE"),
    "cheapest": ("Halvin hinta", "Cheapest price"),
    "halving": ("Puoliintumisaika", "Halving time"),
    "historical_halving": ("Historiallinen puoliintumisaika", "Historical halving time"),
    "cost_status": ("Hinnan tila", "Price status"),
}


# Sanaston ryhmät: (suomi, englanti, TERM_LABELS-avaimet). Jokainen termi on yhdessä ryhmässä.
TERM_GROUPS: list[tuple[str, str, tuple[str, ...]]] = [
    ("Kyvykkyys ja vertailu", "Capability and comparison",
     ("theta", "theta_se", "cautious_se", "uncertain", "tier", "pairwise", "rank_interval",
      "n_domains")),
    ("Ennuste", "Forecast",
     ("frontier", "slope", "p50_interval", "n_frontier", "selection_bias", "ceiling",
      "reference_score", "prospective", "vintage_backtest")),
    ("Testit", "Benchmarks",
     ("b", "a", "c", "saturation", "outliers", "residual", "rmse")),
    ("Hinnat", "Prices", ("cheapest", "halving", "historical_halving", "cost_status")),
]  # fmt: skip


def glossary(lang: str = "fi", query: str = "") -> list[tuple[str, list[tuple[str, str]]]]:
    """Sanasto ryhmittäin: (ryhmä, [(otsikko, tekninen selite)]). query rajaa termit, joiden
    otsikossa tai selitteessä se on (kirjainkoolla ei ole väliä); tyhjät ryhmät jäävät pois."""
    en = lang == "en"
    terms = TERMS_EN if en else TERMS
    q = query.strip().casefold()
    out = []
    for fi_name, en_name, keys in TERM_GROUPS:
        items = [(TERM_LABELS[k][1 if en else 0], terms[k]) for k in keys]
        items = [(t, d) for t, d in items if q in t.casefold() or q in d.casefold()]
        if items:
            out.append((en_name if en else fi_name, items))
    return out


def term(key: str, lang: str = "fi") -> str:
    """Termin selite help=-parametriin."""
    return (TERMS_EN if lang == "en" else TERMS)[key]


def page_guide_text(page: str, lang: str = "fi") -> str:
    """Sivun "Miten tätä luetaan" -teksti."""
    return (PAGE_GUIDES_EN if lang == "en" else PAGE_GUIDES)[page]
