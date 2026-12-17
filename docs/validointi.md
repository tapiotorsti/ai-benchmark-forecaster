# θ-asteikon validointi (A36)

_Generoitu 2026-12-17 komennolla `forecaster validate`. Data: sama havaintomatriisi kuin tuotantoajossa (poikkeamat pois; viimeisin IRT-ajo `irt_overall_20261217T203308011886_4cf5b12f`), 3593 havaintoa._

> **Lähteet.** Benchmark-data: [Epoch AI](https://epoch.ai/data), lisenssi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Raportti on johdettu aineistosta: tulokset on normalisoitu, aggregoitu ja niihin on sovitettu IRT-malli.

## Mitä tämä mittaa
ECI-vertailu (A10) on toistettavuuden tarkistus, koska ECI on Epochin IRT-tyyppinen malli pääosin samasta datasta. Tässä mitataan, ennustaako θ-asteikko tuloksia, joita sovitus ei nähnyt. Mittarit ovat normalisoidulla asteikolla (tulos suhteessa testin kattoon, 0–1). IRT ennusti parhaiten (RMSE 0.087 vs. 1PL-tyyppinen 0.112 ja testin keskiarvo 0.231). Validointi on aineiston sisäinen: se kertoo, kuinka hyvin yksi θ per malli ja kaksi parametria per testi selittävät havaitut tulokset, mutta ei sitä, että θ mittaisi yleistä kyvykkyyttä datan ulkopuolella.

Rajoitukset: piilotetut tulokset ovat satunnaisotos havaituista, vaikka todellinen puuttuvuus ei ole satunnaista (todennäköisesti koska testejä ajetaan valikoiden). Poikkeamat, karsinta ja ankkurit on päätetty koko datalla, mikä voi tehdä tuloksesta hieman optimistisen. Kylmäkäynnistyksen kalibrointimallit arvotaan satunnaisesti koko θ-alueelta; uusia testejä ajetaan tyypillisesti ensin kärkimalleille, joten kylmäkäynnistyksen tulos on todennäköisesti optimistinen (hypoteesi).

## 1. Pois jätetyt tulokset (5-osainen ristiinvalidointi)
Havainnot jaetaan satunnaisesti 5 osaan; kukin osa ennustetaan muilla sovitetulla mallilla. Havaintoa ei arvioida, jos mallille tai testille jäisi alle karsintarajan (3 / 5) opetushavaintoja. Arvioituja havaintoja 3388 (314 mallia, 61 testiä). Vertailukohdat sovitetaan samoihin opetushavaintoihin: 1PL-tyyppinen malli = c + (1 − c)·σ(μ + m_i + d_j) samalla BCE-häviöllä ja leikkauksella kuin IRT, mutta yhteisellä erottelukyvyllä (kevyt ridge); testin keskiarvo = ei tietoa mallista. IRT:n ja 1PL:n ero mittaa siis testikohtaisen erottelukyvyn hyötyä (IRT:n priorit ja optimointi eroavat hieman). RMSE (testit) = testikohtaisten RMSE:iden keskiarvo. Konvergoitumattomia IRT-sovituksia 0 / 5.

| menetelmä | RMSE | RMSE (testit) | MAE |
|---|---|---|---|
| IRT (2PL) | 0.087 | 0.084 | 0.062 |
| 1PL-tyyppinen additiivinen malli | 0.112 | 0.106 | 0.086 |
| testin keskiarvo | 0.231 | 0.189 | 0.186 |

Osa-alueittain (RMSE):

| osa-alue | n | IRT | 1PL-tyyppinen | testin keskiarvo |
|---|---|---|---|---|
| agentic | 315 | 0.090 | 0.122 | 0.166 |
| coding | 377 | 0.100 | 0.113 | 0.205 |
| general | 726 | 0.094 | 0.118 | 0.158 |
| math | 700 | 0.093 | 0.129 | 0.312 |
| reasoning | 1270 | 0.074 | 0.095 | 0.236 |

Pisteennusteen osuvuus desiileittäin: ennusteen desiilit, ennusteen ja havainnon keskiarvo. Myös testin keskiarvon suurin desiiliero on vain 0.05 (lokerot ryhmittelevät testejä), joten taulukko ei yksin todista erottelukykyä; ennustevälejä se ei mittaa.

| desiili | IRT: ennuste | havaittu | testin keskiarvo: ennuste | havaittu |
|---|---|---|---|---|
| 1 | 0.07 | 0.08 | 0.22 | 0.24 |
| 2 | 0.20 | 0.20 | 0.35 | 0.34 |
| 3 | 0.32 | 0.32 | 0.41 | 0.46 |
| 4 | 0.40 | 0.40 | 0.44 | 0.42 |
| 5 | 0.48 | 0.49 | 0.49 | 0.50 |
| 6 | 0.58 | 0.58 | 0.54 | 0.55 |
| 7 | 0.68 | 0.68 | 0.60 | 0.61 |
| 8 | 0.76 | 0.76 | 0.64 | 0.65 |
| 9 | 0.85 | 0.84 | 0.71 | 0.74 |
| 10 | 0.95 | 0.95 | 0.77 | 0.77 |

## 2. Uuden testin kylmäkäynnistys (5 kalibrointimallia)
Testi kerrallaan pois: IRT sovitetaan ilman sitä, ja testin parametrit sovitetaan 5 satunnaisen mallin tuloksiin (θ tunnettu; 20 arvontaa). Muiden mallien tulokset ennustetaan. `vain b` = erottelukyky kiinnitetty muiden testien mediaaniin. Vertailukohta: kalibrointimallien keskiarvo. Testikohtaiset luvut ovat mediaaneja arvontojen yli. Testit, joilla on alle 10 tunnetun θ:n mallia, ohitetaan (3 kpl); pienen `arvioitu`-määrän rivit ovat kohinaisia.

Testejä 58, arvontoja 1160. 2PL parempi kuin keskiarvo 0.86 testeistä, vain b 0.83. 2PL huonompi kuin vain b 0.28 arvonnoista (todennäköisesti koska kaksi parametria estimoidaan 5 pisteestä; hypoteesi). Konvergoitumattomia IRT-sovituksia 0, epäonnistuneita testin sovituksia 0.

| RMSE | 2PL | vain b | kalibrointimallien keskiarvo |
|---|---|---|---|
| testikohtaisten mediaanien mediaani | 0.090 | 0.112 | 0.197 |
| keskiarvo kaikista arvonnoista | 0.105 | 0.123 | 0.206 |
| P90 kaikista arvonnoista | 0.166 | 0.192 | 0.327 |

| testi | arvioitu | 2PL | vain b | keskiarvo |
|---|---|---|---|---|
| aider_polyglot | 40 | 0.138 | 0.141 | 0.246 |
| anli | 6 | 0.081 | 0.086 | 0.082 |
| apex_agents | 61 | 0.110 | 0.101 | 0.173 |
| arc_agi | 94 | 0.078 | 0.147 | 0.333 |
| arc_agi_2 | 92 | 0.121 | 0.177 | 0.388 |
| arc_ai2 | 70 | 0.124 | 0.127 | 0.208 |
| balrog | 26 | 0.087 | 0.161 | 0.173 |
| bbh | 36 | 0.069 | 0.068 | 0.196 |
| cadeval | 9 | 0.113 | 0.111 | 0.200 |
| chess_puzzles | 103 | 0.111 | 0.094 | 0.209 |
| cl_bench | 14 | 0.077 | 0.069 | 0.043 |
| cl_bench_life | 8 | 0.050 | 0.039 | 0.048 |
| critpt_v2 | 51 | 0.088 | 0.081 | 0.253 |
| cybench | 14 | 0.104 | 0.121 | 0.272 |
| deepresearch_bench | 19 | 0.088 | 0.156 | 0.064 |
| dtbench | 161 | 0.051 | 0.050 | 0.181 |
| ebr_bench | 34 | 0.110 | 0.150 | 0.294 |
| fiction_livebench | 45 | 0.142 | 0.132 | 0.194 |
| frontiercode | 37 | 0.093 | 0.083 | 0.139 |
| frontiermath_2025_02 | 62 | 0.086 | 0.126 | 0.302 |
| frontiermath_t1_3_v2 | 98 | 0.070 | 0.104 | 0.296 |
| frontiermath_t4_v2 | 80 | 0.108 | 0.181 | 0.348 |
| frontiermath_tier4_2025_07 | 46 | 0.063 | 0.105 | 0.196 |
| frontierswe | 22 | 0.082 | 0.085 | 0.205 |
| furniture_assembly | 46 | 0.099 | 0.154 | 0.237 |
| gdpval | 6 | 0.102 | 0.099 | 0.129 |
| geobench | 39 | 0.139 | 0.218 | 0.149 |
| gpqa_diamond | 208 | 0.054 | 0.051 | 0.237 |
| gsm8k | 54 | 0.180 | 0.186 | 0.283 |
| gso_bench | 23 | 0.094 | 0.131 | 0.282 |
| hellaswag | 58 | 0.124 | 0.193 | 0.136 |
| hle | 37 | 0.090 | 0.068 | 0.165 |
| lambada | 19 | 0.109 | 0.159 | 0.075 |
| livebench | 33 | 0.072 | 0.087 | 0.169 |
| lmca | 131 | 0.063 | 0.085 | 0.220 |
| math_level_5 | 78 | 0.089 | 0.118 | 0.322 |
| metr_time_horizons | 29 | 0.044 | 0.117 | 0.156 |
| mirrorcode | 42 | 0.196 | 0.186 | 0.251 |
| mmlu | 106 | 0.072 | 0.115 | 0.198 |
| mystery_game_puzzles | 93 | 0.085 | 0.111 | 0.233 |
| openbookqa | 36 | 0.091 | 0.100 | 0.190 |
| otis_mock_aime | 199 | 0.105 | 0.153 | 0.389 |
| piqa | 49 | 0.082 | 0.112 | 0.051 |
| posttrainbench | 19 | 0.093 | 0.104 | 0.092 |
| proofbench | 67 | 0.130 | 0.194 | 0.324 |
| remote_labor_index | 12 | 0.058 | 0.031 | 0.083 |
| simplebench | 98 | 0.101 | 0.098 | 0.230 |
| simpleqa_verified | 104 | 0.145 | 0.139 | 0.208 |
| spireclimb | 13 | 0.181 | 0.128 | 0.165 |
| surface_evolver_bench | 19 | 0.146 | 0.134 | 0.236 |
| swe_bench_verified | 27 | 0.072 | 0.083 | 0.113 |
| terminal_bench | 30 | 0.103 | 0.116 | 0.243 |
| the_agent_company | 9 | 0.072 | 0.069 | 0.157 |
| triviaqa | 32 | 0.143 | 0.210 | 0.116 |
| vpct | 19 | 0.084 | 0.096 | 0.148 |
| weirdml | 114 | 0.084 | 0.101 | 0.219 |
| weirdml_v3 | 22 | 0.054 | 0.083 | 0.191 |
| winogrande | 71 | 0.067 | 0.106 | 0.099 |
