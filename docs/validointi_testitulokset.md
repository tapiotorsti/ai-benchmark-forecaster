# Puuttuvien testitulosten ennusteiden validointi (A40)

_Generoitu 2026-12-22 komennolla `forecaster forecast-results --report`._

> **Lähteet.** Benchmark-data: [Epoch AI](https://epoch.ai/data), lisenssi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); vanhat datapaketit [Internet Archivesta](https://web.archive.org/). Raportti on johdettu aineistosta: tulokset on normalisoitu, aggregoitu ja niihin on sovitettu IRT-malli.

## Mitä tämä mittaa
Jokaiselle arkistoidulle tilannekuvalle sovitetaan IRT vain silloin julkaistuilla tuloksilla ja ennustetaan testit, joista mallilla ei vielä ollut tulosta. Ennustetta verrataan myöhemmin ilmestyneeseen tulokseen. Kukin mallin ja testin pari lasketaan kerran, ensimmäisestä ennusteesta. Luvut ovat normalisoidulla asteikolla (0–1). Välin tavoite on 80 %. Suluissa olevat välit on laskettu malleittain otetulla bootstrapilla. Sarake malli × testi on varovaisempi: otanta tehdään sekä malleista että testeistä, koska myös saman testin virheet voivat riippua toisistaan.

Menetelmä, vaihtoehto R1b ja hyväksymisehdot kirjattiin toteutussuunnitelmaan (A40) ennen ensimmäistä ajoa. Toteuman määritelmää täsmennettiin ensimmäisen ajon jälkeen (ks. A40); osuvuudet pysyivät kahden desimaalin tarkkuudella samoina. R1: väli lähtöpäivän omasta ristiinvalidoinnista. R1b: väli aiemmista ennusteista, joiden tulos oli jo ilmestynyt lähtöpäivään mennessä (vähintään 50).

Rajoitukset: mukana ovat vain parit, joiden tulos on ilmestynyt. Epoch ja mallien kehittäjät valitsevat, mitä ajetaan, joten osuvuus ei välttämättä päde testeihin, joita ei koskaan ajeta. Toteuma on tulos siinä tilannekuvassa, jossa pari oli ensimmäisen kerran. Tilannekuvasta käytetään vain tietoa siitä, mitkä tulokset olivat julkaistuja; pistemäärien mahdolliset korjaukset, julkaisupäivät ja testien metatiedot ovat nykyisestä datasta. Osa tuloksista on voinut olla julki muualla ennen kuin ne tulivat Epochin datapakettiin; ennuste ei käyttänyt niitä.

## Välien osuvuus

| | tuloksia / malleja | välin osuvuus (90 %:n väli) | 90 %:n väli, malli × testi | malleittain | alle / yli | välin leveys | virheen keskiarvo |
|---|---|---|---|---|---|---|---|
| R1 | 453 / 109 | 0.71 (0.66–0.75) | 0.63–0.78 | 0.73 | 0.10 / 0.19 | 0.23 | +0.029 |
| R1, samat ennusteet kuin R1b | 397 / 102 | 0.72 (0.67–0.76) | 0.63–0.79 | 0.73 | 0.11 / 0.18 | 0.23 | +0.024 |
| R1b | 397 / 102 | 0.79 (0.75–0.83) | 0.71–0.86 | 0.82 | 0.10 / 0.11 | 0.29 | +0.024 |

## Piste-ennusteen virhe

RMSE, 453 tulosta. Etu = vertailukohdan RMSE − ennusteen RMSE.

| menetelmä | RMSE | ennusteen etu (90 %:n väli) |
|---|---|---|
| ennuste (IRT) | 0.130 | – |
| testin keskiarvo | 0.262 | +0.132 (+0.111 – +0.155) |
| 1PL-malli | 0.167 | +0.037 (+0.027 – +0.047) |
| tarjoajan edellinen malli | 0.176 | +0.045 (+0.025 – +0.066) |

Tarjoajan edellinen malli: jos tarjoajalla ei ole aiempaa tulosta testissä, käytetään testin keskiarvoa. Pelkillä pareilla, joille edellinen tulos löytyy (356), RMSE on 0.178 ja ennusteen 0.125.

## R1b ryhmittäin

Kuvaileva jako, jota ei käytetty menetelmän valintaan.

| | tuloksia / malleja | välin osuvuus (90 %:n väli) | 90 %:n väli, malli × testi | malleittain | alle / yli | välin leveys | virheen keskiarvo |
|---|---|---|---|---|---|---|---|
| lähtöpäivä ennen 2026-10-31 | 322 / 81 | 0.80 (0.75–0.84) | 0.71–0.88 | 0.82 | 0.09 / 0.11 | 0.30 | +0.026 |
| lähtöpäivä 2026-10-31 tai myöhemmin | 75 / 21 | 0.76 (0.65–0.89) | 0.60–0.92 | 0.82 | 0.13 / 0.11 | 0.26 | +0.014 |
| mallilla 3–5 tulosta | 129 / 19 | 0.79 (0.70–0.88) | 0.66–0.90 | 0.81 | 0.09 / 0.12 | 0.31 | +0.030 |
| mallilla 6–12 tulosta | 190 / 59 | 0.81 (0.75–0.86) | 0.70–0.90 | 0.82 | 0.12 / 0.07 | 0.29 | +0.010 |
| mallilla yli 12 tulosta | 78 / 35 | 0.74 (0.64–0.83) | 0.57–0.89 | 0.75 | 0.08 / 0.18 | 0.26 | +0.048 |
