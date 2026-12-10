# Ajankohtaan sidottu backtest (A35)

_Generoitu 2026-12-10 komennolla `forecaster backtest-vintage`. Toteumien θ: IRT-ajo `irt_overall_20261209T165821499410_fb7eabba`. Menetelmäversio 1._

> **Lähteet.** Benchmark-data: [Epoch AI](https://epoch.ai/data), lisenssi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); vanhat datapaketit [Internet Archivesta](https://web.archive.org/). Raportti on johdettu aineistosta: tulokset on normalisoitu, aggregoitu ja niihin on sovitettu IRT-malli.

## Mitä tämä mittaa
Tavallinen backtest käyttää nykyisen IRT-ajon θ-arvoja, jotka on sovitettu myös lähtöpäivän jälkeen julkaistulla datalla. Tässä IRT sovitetaan jokaiselle lähtöpäivälle uudelleen vain niillä tuloksilla, jotka olivat Epochin datapaketissa (arkistoitu tilannekuva viimeistään lähtöpäivänä; lähtöpäivät ovat tilannekuvien päiviä), ja ennustetta verrataan samoihin toteutuneisiin rintamapisteisiin enintään 12 kk eteenpäin. **Ajankohtaan sidottu** = likimääräinen etukäteistilanne (päätulos); **nykyisillä θ:illa** = tavallinen backtest samoilla lähtöpäivillä. Toteumat arvioidaan nykyisen IRT-ajon θ:lla. **Virhe** = toteuma − P50: positiivinen = ennuste oli toteumaa matalampi. **Tasosiirtymällä korjattu** on herkkyystarkastelu: toteumat siirretään lähtöpäivän asteikolle vakiintuneiden mallien (SE < 0.3, julkaistu yli vuosi ennen lähtöpäivää) θ-muutoksen mediaanilla.

**Kypsät toteumat** = mallit, jotka on julkaistu viimeistään 2026-09-10. Tuoreimpien mallien θ perustuu vielä harvoihin tuloksiin, joten niiden toteumat ovat epävarmoja; hypoteesina rintamamallin θ voi olla valintaharhan vuoksi yläkanttiin (vrt. A31). Kypsät toteumat ovat myös lyhyemmän horisontin ja aiemman jakson pisteitä, joten ero kypsien ja kaikkien välillä ei erota näitä syitä.

Rajoitukset: lähtöpäivät ovat tilannekuvien päiviä (data ei ole vanhentunutta). Tilannekuvasta käytetään vain tietoa siitä, mitkä tulokset olivat julkaistuja; pistemäärät, mallien julkaisupäivät, versioiden ryhmittely ja aliakset, testien valinta ja arvausrajat sekä ankkurit ovat nykyisestä datasta. Menetelmän asetukset (A27, A28, A33) on valittu tämän jakson backtestien perusteella, joten asetelma ei ole menetelmän valinnan kannalta otoksen ulkopuolinen. Lähtöpäivät arvioivat osin samoja malleja, joten tehokas otoskoko on enintään eri mallien määrä, ja lähtöpäivien SE on alaraja.

## Yhteenveto
Lähtöpäiviä 11. Odotus välin sisällä ≈ 0.80.

Kaikki toteumat:

| | välin sisällä, lähtöpäivien ka. ± SE (min–max) | välin sisällä, pisteistä | pisteitä / eri malleja | virhe θ | itseisvirhe θ | välin leveys θ |
|---|---|---|---|---|---|---|
| ajankohtaan sidottu | 1.00 ± 0.00 (1.00–1.00) | 1.00 | 75 / 10 | +0.03 | 0.15 | 1.19 |
| – tasosiirtymällä korjattu (herkkyys) | 0.98 ± 0.02 (0.80–1.00) | 0.99 | 75 / 10 | +0.10 | 0.17 | 1.19 |
| nykyisillä θ:illa (tavallinen) | 1.00 ± 0.00 (1.00–1.00) | 1.00 | 75 / 10 | +0.04 | 0.11 | 1.06 |

Kypsät toteumat (julkaistu viimeistään 2026-09-10):

| | välin sisällä, lähtöpäivien ka. ± SE (min–max) | välin sisällä, pisteistä | pisteitä / eri malleja | virhe θ | itseisvirhe θ | välin leveys θ |
|---|---|---|---|---|---|---|
| ajankohtaan sidottu | 1.00 ± 0.00 (1.00–1.00) | 1.00 | 42 / 7 | -0.02 | 0.14 | 1.19 |
| – tasosiirtymällä korjattu (herkkyys) | 0.94 ± 0.06 (0.50–1.00) | 0.98 | 42 / 7 | +0.05 | 0.15 | 1.19 |
| nykyisillä θ:illa (tavallinen) | 1.00 ± 0.00 (1.00–1.00) | 1.00 | 42 / 7 | +0.00 | 0.13 | 1.05 |

## Lähtöpäivittäin

| lähtöpäivä | tilannekuva | tuloksia | malleja | rintama | θ/v | θ/v nyk. | tasosiirtymä | pisteitä | sisällä | sisällä nyk. | virhe | virhe nyk. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2025-11-25 | 2025-11-25 | 1690 | 192 | 15 | 2.00 | 1.80 | -0.05 | 10 | 1.00 | 1.00 | -0.22 | +0.10 |
| 2025-12-14 | 2025-12-14 | 1736 | 196 | 15 | 1.89 | 1.85 | -0.05 | 9 | 1.00 | 1.00 | -0.06 | -0.01 |
| 2026-01-01 | 2026-01-01 | 1774 | 200 | 15 | 1.85 | 1.84 | -0.05 | 9 | 1.00 | 1.00 | -0.02 | -0.01 |
| 2026-02-04 | 2026-02-04 | 1826 | 202 | 15 | 1.78 | 1.76 | -0.05 | 9 | 1.00 | 1.00 | +0.06 | +0.08 |
| 2026-03-20 | 2026-03-20 | 2189 | 215 | 18 | 1.74 | 1.81 | -0.09 | 8 | 1.00 | 1.00 | +0.10 | +0.02 |
| 2026-04-27 | 2026-04-27 | 2264 | 222 | 18 | 1.70 | 1.79 | -0.09 | 7 | 1.00 | 1.00 | +0.10 | +0.00 |
| 2026-06-10 | 2026-06-10 | 2412 | 233 | 18 | 1.67 | 1.77 | -0.08 | 6 | 1.00 | 1.00 | +0.16 | +0.01 |
| 2026-07-22 | 2026-07-22 | 2685 | 252 | 19 | 1.71 | 1.77 | -0.09 | 6 | 1.00 | 1.00 | +0.08 | +0.03 |
| 2026-08-22 | 2026-08-22 | 3160 | 266 | 19 | 1.65 | 1.76 | -0.08 | 5 | 1.00 | 1.00 | +0.22 | +0.09 |
| 2026-09-29 | 2026-09-29 | 4157 | 316 | 22 | 1.74 | 1.75 | -0.00 | 3 | 1.00 | 1.00 | +0.14 | +0.11 |
| 2026-10-31 | 2026-10-31 | 4531 | 325 | 21 | 1.73 | 1.75 | -0.01 | 3 | 1.00 | 1.00 | +0.14 | +0.11 |

`rintama` ja `θ/v` = lähtöpäivän IRT-ajon rintamapisteet ja kehitysvauhti; `nyk.` = sama nykyisillä θ:illa; `tasosiirtymä` = vakiintuneiden mallien θ-muutoksen mediaani (nykyinen − lähtöpäivän).
