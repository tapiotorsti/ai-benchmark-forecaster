"""Dashboardin opasteet: termien selitteet ja sivukohtaiset "Miten tätä luetaan" -tekstit.

Tekstit ovat yhdessä paikassa, jotta ne pysyvät yhtenäisinä metodologian kanssa
(docs/metodologia.md) ja ne voidaan katselmoida kerralla (report-reviewer). Tulkintaväitteet
kirjataan faktana vain, jos ne on todennettu; muuten ne merkitään hypoteeseiksi tai
sopimuksiksi (CLAUDE.md).
"""

from __future__ import annotations

# --- Termit: mittareiden ja taulukon sarakkeiden help=-tekstit --------------------------

TERMS: dict[str, str] = {
    "theta": (
        "Kyvykkyys yhteisellä asteikolla (2PL-IRT). Ankkurit: GPT-4 (kesäkuu 2023) = 0 ja "
        "GPT-5 = 3.5. Asteikko on suhteellinen: θ ei ole prosentti eikä pistemäärä."
    ),
    "theta_se": (
        "θ:n keskivirhe. Suuri SE tarkoittaa epävarmaa θ:aa, yleensä koska mallilla on vähän "
        "tuloksia tai ne ovat heikosti erottelevista testeistä. Ennusteista jätetään pois "
        "mallit, joiden SE ylittää asetuksen max_theta_se (oletuksena 1)."
    ),
    "uncertain": (
        "θ on heikosti määrätty (SE suurempi kuin asetus max_theta_se, oletuksena 1). "
        "Tyypillisesti tuloksia on vähän (useimmiten 3–5) ja ne ovat heikosti erottelevista "
        "testeistä. Osalla tuloksia on myös arvausrajalla, ja suurin SE on tällainen "
        "tapaus. Mallit jätetään pois ennusteista (A18)."
    ),
    "tier": (
        "Ryhmä alkaa sen parhaasta mallista ja jatkuu ensimmäiseen siitä erottuvaan malliin "
        "(P vähintään asetus comparison_level, oletuksena 0.95). Erottamattomuus ei ole "
        "transitiivista, joten raja on osin sopimus: eri ryhmien mallit voivat olla "
        "erottamattomia, ja saman ryhmän kaksi muuta mallia voivat "
        "erottua toisistaan. Tyhjä: malli ei ole vertailussa, koska sen tulokset ovat yhdeltä "
        "osa-alueelta tai sen CR3-keskivirhe on liian suuri (A38). Raja voi ylittyä myös mallilla, "
        "jota ei ole merkitty epävarmaksi, koska se merkintä perustuu SE-sarakkeeseen."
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
  mittarit. Kortit sen alla kertovat, miten ennusteiden osuvuutta seurataan.
- **Kuvaaja:** jokainen piste on malli julkaisupäivän ja kyvykkyyden θ mukaan. Siniset pisteet
  ovat rintama eli mallit, jotka ylittivät kaikki aiemmat; niissä virhepalkki on ± SE.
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
  - Rintamassa on vain muutamia kymmeniä pisteitä (määrä näkyy mittarissa), joten välit ovat
    leveitä. Kalibraatiota ei voi vielä todentaa: aiempien ennusteiden seuranta alkoi
    2026-11-19, ja ajankohtaan sidotussa backtestissä on vain kymmenkunta eri mallia, eikä
    se ole otoksen ulkopuolinen.
  - Kehitysvauhdin P10–P90 on synteettisessä kokeessa tasaisessa kehityksessä hieman liian
    leveä (kattavuus noin 0.9 nimellisen 0.8:n sijaan). Leveys johtuu sovitusikkunoista (A28).
    Ikkunat valittiin ennustevälin vuoksi, eikä kehitysvauhdin välin kattavuutta vauhdin
    muuttuessa ole mitattu.
  - Rintamaan päätyvät mallit, joiden mittausvirhe sattui olemaan positiivinen, joten ennuste
    koskee havaittuja ennätyksiä. Mittareiden alla näkyy harhakorjattu arvio todellisesta
    kyvykkyydestä (A31); kokonaisennusteessa (2026-11-23) se on 6–24 kk:n horisonteilla noin
    0.15–0.25 θ havaittua matalampi. Korjaus on likimääräinen, eikä korjatun välin kattavuutta
    ole mitattu.
  - Osa-alueiden θ on laskettu kokonaisasteikon testiparametreilla.
""",
    "models": """
- **Taulukko:** mallien kyvykkyys θ ja sen keskivirhe SE. Älä päättele
  kahden mallin järjestystä SE:istä, sillä mallien virheet korreloivat ja
  taulukon SE (HC3) ei ole sama kuin vertailun keskivirhe (CR3).
- **Ryhmä ja sijaväli** (A38): ryhmän mallit eivät erotu sen parhaasta mallista. Leveä sijaväli
  tarkoittaa epävarmaa järjestystä. Kärjen ulkopuolella sijavälit ovat simulaation mukaan liian
  kapeita. Tyhjä: malli ei ole vertailussa.
- **Kahden mallin ero:** todennäköisyys, että toinen malli on kyvykkäämpi, kun mallien virheiden
  korrelaatio otetaan huomioon. Valittavana ovat vain vertailussa olevat mallit.
- **Epävarma:** mallit, joiden SE ylittää asetuksen `max_theta_se` (oletuksena 1). Niiden θ on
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
- **Hintalähteet:** julkisessa versiossa hinnat ovat vain omasta hintakannasta (CC0), joka
  kattaa rajatun joukon malleja. Osalla malleista (etenkin avoimilla) sen historia alkaa vasta
  havaintopäivästä. Siksi luvut voivat poiketa paikallisesta versiosta, jossa on mukana kaikki
  hintalähteet: tason halvin hinta voi olla korkeampi, ja puoliintumisaika ja tila voivat
  erota kumpaan suuntaan tahansa. Markkinan lattia on julkisessa versiossa hintakannan halvin
  hinta. Muita hintalähteitä ei julkaista lisenssi- tai käyttöehtosyistä.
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
  virhe: se tarkoittaa yleensä uusia tunnistamattomia mallinimiä.
- **Ingest-ajot:** jokaisen datalähteen tuonti, haetut ja tallennetut rivit.
- **Tuntemattomat nimet:** pääosin hintalähteiden mallinimet, joita ei tunnistettu. Ne eivät
  ole virheitä: useimmista malleista ei ole benchmark-tuloksia. Ehdotukset kohdistuksiksi saa
  komennolla `forecaster aliases`.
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
        "setting max_theta_se (1 by default) are left out of the forecasts."
    ),
    "uncertain": (
        "θ is poorly determined (SE larger than the setting max_theta_se, 1 by default). "
        "Typically there are few results (most often 3–5) and they come from weakly "
        "discriminating benchmarks. Some also have results at the guessing floor, and the "
        "largest SE is such a case. These models are left out of the forecasts (A18)."
    ),
    "tier": (
        "A tier starts from its best model and continues up to the first model that is "
        "distinguishable from it (P at least the setting comparison_level, 0.95 by default). "
        "Indistinguishability is not transitive, so the boundary is partly a convention: models "
        "in different tiers can be indistinguishable, and two other models in the same tier can "
        "be distinguishable from each other. Empty: the model is not in the comparison because "
        "its results come from a single domain or its CR3 standard error is too large (A38). "
        "The limit can also be exceeded by a model that is not marked uncertain, because that "
        "mark is based on the SE column."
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
  as the metrics. The cards below it show how the accuracy of the forecasts is tracked.
- **Chart:** each point is a model by release date and capability θ. Blue points are the
  frontier, i.e. models that exceeded all earlier ones; their error bar is ± SE.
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
  - The frontier has only a few dozen points (the number is shown in the metric), so the
    intervals are wide. Calibration cannot be verified yet: tracking of earlier forecasts
    started on 2026-11-19, and the backtest with the data of the time has only about ten
    distinct models and is not out of sample.
  - In a synthetic experiment with steady progress, the P10–P90 of the pace of progress is
    slightly too wide (coverage about 0.9 instead of the nominal 0.8). The width comes from the
    fit windows (A28). The windows were chosen for the sake of the forecast interval, and the
    coverage of the pace interval when the rate changes has not been measured.
  - Models whose measurement error happened to be positive end up on the frontier, so the
    forecast concerns observed records. Below the metrics a bias-corrected estimate of true
    capability is shown (A31); in the overall forecast (2026-11-23) it is about 0.15–0.25 θ
    lower than observed at the 6–24 month horizons. The correction is approximate, and the
    coverage of the corrected interval has not been measured.
  - Domain θ values are computed with the benchmark parameters of the overall scale.
""",
    "models": """
- **Table:** the models' capability θ and its standard error SE. Do not infer the order of
  two models from their SEs, because the models' errors are correlated and the table's SE
  (HC3) is not the same as the comparison's standard error (CR3).
- **Tier and rank interval** (A38): the models in a tier are not distinguishable from its best
  model. A wide rank interval means an uncertain order. Outside the top, the rank intervals are
  too narrow according to simulation. Empty: the model is not in the comparison.
- **Difference between two models:** the probability that one model is more capable, taking
  the correlation of the models' errors into account. Only models in the comparison can be
  selected.
- **Uncertain:** models whose SE exceeds the setting `max_theta_se` (1 by default). Their θ is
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
- **Price sources:** in the public version, prices come only from our own price collection
  (CC0). It covers a limited set of models, and for some models (mainly open ones) its history
  starts only at the observation date. The figures can therefore differ from the local version,
  which uses all price sources: the cheapest price of a level can be higher, and the halving
  time and status can differ in either direction. In the public version the market price floor
  is the cheapest price in the collection. The other price sources are not published for
  licensing or terms-of-service reasons.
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
  error: it usually means new unrecognised model names.
- **Ingest runs:** the import of each data source, rows fetched and stored.
- **Unknown names:** mostly model names from price sources that were not recognised. They are
  not errors: most models have no benchmark results. Suggested mappings are available with the
  command `forecaster aliases`.
- **Quarantine:** rows that could not be imported (e.g. a model without a release date).
""",
}


def term(key: str, lang: str = "fi") -> str:
    """Termin selite help=-parametriin."""
    return (TERMS_EN if lang == "en" else TERMS)[key]


def page_guide_text(page: str, lang: str = "fi") -> str:
    """Sivun "Miten tätä luetaan" -teksti."""
    return (PAGE_GUIDES_EN if lang == "en" else PAGE_GUIDES)[page]
