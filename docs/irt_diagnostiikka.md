# IRT-diagnostiikka

_Generoitu 2026-12-17 komennolla `forecaster fit --report`. Ajo `irt_overall_20261217T203308011886_4cf5b12f`._

> Data: [Epoch AI](https://epoch.ai/data), lisenssi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Tämä raportti on johdettu aineistosta: tulokset on normalisoitu, aggregoitu ja niihin on sovitettu IRT-malli.

## 1. Ajo
- Domain: **overall**
- Mallit 353, benchmarkit 61, havainnot 3593
- Konvergoi: **True** (gradientti 9.7e-06, 653 iteraatiota)
- Ankkurit (fixed): gpt-4-jun-2023 = 0, gpt-5 = 3.5
- Hajontaparametri φ (diagnostiikka): 0.0312
- Ei varoituksia (Hessian positiividefiniitti, ankkurit löytyivät)

## 2. Karsinta
- Pudotettu 111 mallia (alle rajan tuloksia) ja 1 benchmarkia: superglue
- Pudotetut mallit: ai-co-mathematician, amazon-nova-micro, bloom-176b, chutes-glm-4-5-fp8, chutes-qwen3-next-80b-a3b-instruct, claude-1-3, claude-mythos-preview, codestral, codex-mini-2025-05-16, command-a, composer-2-5, computer-use-preview-2025-03-11, davinci-003, dbrx, deepinfra-qwen3-next-80b-a3b-instruct, deepseek-coder-v2-lite-instruct, deepseek-r1-0528-qwen3-8b, deepseek-r1-distill-qwen-1-5b, deepseek-v2-5-sep-2024, deepseek-v3-1-terminus, deepseek-v3-2-speciale, dracarys2-72b-instruct, dracarys2-llama-3-1-70b-instruct, eurus-2-7b-prime, gemini-2-0-flash-lite, gemini-2-5-deep-think, gemini-2-5-flash-lite-sep-2025, gemini-3-deep-think, gemini-robotics-er-1-5-preview, gemma-3-1b, glm-4-5, glm-4-5-air, gpt-3-5-turbo-instruct, gpt-3-6-7b, gpt-3-medium, gpt-3-xl-babbage, gpt-4o-jan-2025, gpt-4o-mar-2025, gpt-5-1-codex, gpt-5-1-codex-mini … (+71)

## 3. Kytkentä ja siltamallit
- Yhtenäisiä komponentteja: **1** (kaikki samalla asteikolla)
- Siltamallit (≥1 vanha [<2023] ja ≥1 uusi [≥2025] testi): **160**, vahvat (≥2+2): 50
- Vain vanhoja: 96, vain uusia: 95

## 4. Poikkeamat (määrittely 4.3, A4)
55 havaintoa liputettu (|robusti z| > 3 σ-ekvivalenttia, z = (r − mediaani) / (1.4826·MAD) benchmarkin sisällä): 12 high, 43 low. **Sovituksesta poistettu 11** (vain high = mahdollinen kontaminaatio, enintään 1 per malli, ei karsintarajan alle); sovitus ajettu uudelleen kerran.

`low`-tulokset jätetään sovitukseen: ne voivat olla aitoa heikkoutta, jota yksiulotteinen malli ei selitä. Tarkista ne käsin ennen mahdollista poistoa.

| model_id | benchmark_id | y | yhat | resid | robust_z | direction | excluded |
|---|---|---|---|---|---|---|---|
| claude-opus-4-5 | vpct | 0.400 | 0.652 | -0.530 | -8.150 | low | False |
| deepseek-r1-distill-qwen-32b | livebench | 0.455 | 0.651 | -0.410 | -5.996 | low | False |
| gpt-5-nano | lmca | 0.093 | 0.313 | -0.474 | -5.971 | low | False |
| chatglm2-6b | piqa | 0.733 | 0.831 | -0.261 | -5.729 | low | False |
| chatglm2-6b | lambada | 0.543 | 0.711 | -0.370 | -5.447 | low | False |
| minimax-m3 | otis_mock_aime | 0.711 | 0.908 | -0.682 | -5.431 | low | False |
| gpt-4-1-mini | cadeval | 0.160 | 0.390 | -0.472 | -5.387 | low | False |
| qwen3-235b-a22b | math_level_5 | 0.689 | 0.878 | -0.577 | -5.271 | low | False |
| phi-2 | hellaswag | 0.561 | 0.816 | -0.661 | -5.041 | low | False |
| llama-3-1-8b | mmlu | 0.561 | 0.726 | -0.370 | -4.647 | low | False |
| gpt-4-jun-2023 | lmca | 0.201 | 0.091 | 0.383 | 4.577 | high | True |
| gemini-3-pro | vpct | 0.910 | 0.764 | 0.344 | 4.437 | high | True |
| qwen-3-8-27b | geobench | 0.380 | 0.740 | -0.819 | -4.256 | low | False |
| claude-3-5-sonnet-october-2024 | math_level_5 | 0.569 | 0.764 | -0.458 | -4.213 | low | False |
| qwen3-8b | lmca | 0.104 | 0.246 | -0.330 | -4.199 | low | False |
| deepseek-r1-distill-qwen-14b | gpqa_diamond | 0.461 | 0.661 | -0.423 | -4.189 | low | False |
| gpt-oss-120b | otis_mock_aime | 0.889 | 0.623 | 0.549 | 4.160 | high | True |
| claude-sonnet-4-6 | otis_mock_aime | 0.858 | 0.959 | -0.511 | -4.099 | low | False |
| gpt-5-nano | proofbench | 0.120 | 0.012 | 0.996 | 4.089 | high | True |
| gemini-1-5-flash-sep-2024 | mmlu | 0.739 | 0.854 | -0.324 | -4.077 | low | False |
| gemini-2-0-flash-dec-2024 | mmlu | 0.797 | 0.896 | -0.322 | -4.051 | low | False |
| qwen2-5-coder-0-5b | hellaswag | 0.506 | 0.731 | -0.508 | -3.948 | low | False |
| claude-3-5-sonnet-october-2024 | otis_mock_aime | 0.085 | 0.311 | -0.489 | -3.931 | low | False |
| phi-2 | winogrande | 0.547 | 0.734 | -0.422 | -3.882 | low | False |
| gpt-5-nano | dtbench | 0.627 | 0.770 | -0.339 | -3.861 | low | False |
| phi-2 | triviaqa | 0.452 | 0.735 | -0.641 | -3.770 | low | False |
| gpt-5-4 | deepresearch_bench | 0.351 | 0.492 | -0.282 | -3.662 | low | False |
| glm-5-3 | otis_mock_aime | 0.911 | 0.977 | -0.448 | -3.607 | low | False |
| glm-5-2 | otis_mock_aime | 0.864 | 0.956 | -0.447 | -3.600 | low | False |
| deepseek-r1-distill-llama-70b | livebench | 0.545 | 0.655 | -0.231 | -3.593 | low | False |
| claude-sonnet-4 | geobench | 0.370 | 0.685 | -0.677 | -3.590 | low | False |
| gpt-2-1-5b | metr_time_horizons | 0.101 | 0.033 | 0.384 | 3.523 | high | True |
| deepseek-v4-1-flash | remote_labor_index | 0.096 | 0.052 | 0.199 | 3.486 | high | True |
| gpt-5-4-nano | chess_puzzles | 0.450 | 0.206 | 0.604 | 3.473 | high | True |
| claude-opus-4 | math_level_5 | 0.850 | 0.939 | -0.373 | -3.459 | low | False |
| qwen-1-8b | lambada | 0.584 | 0.687 | -0.222 | -3.455 | low | False |
| internlm-chat-20b | mmlu | 0.574 | 0.437 | 0.276 | 3.431 | high | False |
| mimo-v2-5-pro | lmca | 0.347 | 0.479 | -0.264 | -3.393 | low | False |
| qwen-1-8b | mmlu | 0.282 | 0.414 | -0.268 | -3.370 | low | False |
| instructgpt-175b | lambada | 0.864 | 0.738 | 0.286 | 3.368 | high | True |

## 5. Benchmarkien parametrit (järjestetty vaikeuden b mukaan)

**Huom:** 3 testin b on yli 2 yksikköä testattujen mallien θ-alueen (`theta_min`…`theta_max`) ulkopuolella (triviaqa, lambada, cl_bench) – b on ekstrapolaatio, älä tulkitse sitä vaikeutena. Raja on epätarkka, jos θ-alueen ääripää on yksittäinen heikosti määrätty malli (ks. `se`).
**Huom:** 6 testin erottelukyky a < 0.35 (triviaqa, lambada, piqa, hellaswag, geobench, deepresearch_bench): testi kertoo θ:sta vähän. Syytä ei ole todennettu. Mahdollisia syitä (hypoteeseja): tulos kasvaa hitaasti laajalla θ-välillä (korkea `rho_theta_y`), mittari on kohinainen tai mittaa muuta kuin θ:aa (matala `rho_theta_y`; huomioi myös kapea `theta_min`…`theta_max`, joka yksinään madaltaa korrelaatiota), todellinen katto on alle 1 tai arviointiasetukset vaihtelevat.

| benchmark_id | b | a | c | n | theta_min | theta_max | rho_theta_y | domain |
|---|---|---|---|---|---|---|---|---|
| triviaqa | -8.39 | 0.16 | 0.00 | 37 | -3.79 | 1.43 | 0.38 | general |
| lambada | -7.69 | 0.19 | 0.00 | 25 | -3.79 | -0.41 | 0.53 | general |
| piqa | -6.28 | 0.18 | 0.53 | 57 | -8.80 | 1.43 | 0.88 | general |
| hellaswag | -5.12 | 0.34 | 0.26 | 65 | -8.80 | 1.43 | 0.78 | general |
| openbookqa | -2.10 | 0.69 | 0.25 | 42 | -8.80 | -0.07 | 0.95 | general |
| gsm8k | -1.97 | 0.95 | 0.00 | 66 | -5.75 | 0.89 | 0.96 | math |
| arc_ai2 | -1.94 | 0.78 | 0.25 | 76 | -8.80 | 1.43 | 0.91 | general |
| winogrande | -1.50 | 0.36 | 0.50 | 77 | -8.80 | 1.43 | 0.78 | general |
| mmlu | -1.37 | 0.58 | 0.25 | 118 | -5.75 | 1.70 | 0.96 | general |
| bbh | -1.07 | 0.75 | 0.25 | 45 | -4.20 | 1.43 | 0.95 | reasoning |
| geobench | -0.56 | 0.26 | 0.00 | 44 | 0.48 | 5.14 | 0.52 | general |
| anli | 0.46 | 0.83 | 0.33 | 11 | -2.35 | -0.07 | 0.83 | general |
| math_level_5 | 0.81 | 1.55 | 0.00 | 91 | -1.54 | 3.50 | 0.98 | math |
| livebench | 1.00 | 0.69 | 0.00 | 40 | -0.58 | 3.46 | 0.92 | general |
| fiction_livebench | 1.68 | 1.11 | 0.00 | 51 | 0.77 | 3.50 | 0.78 | general |
| gpqa_diamond | 1.70 | 1.09 | 0.26 | 225 | -2.11 | 5.71 | 0.98 | reasoning |
| metr_time_horizons | 1.77 | 0.47 | 0.00 | 36 | -3.69 | 4.24 | 0.97 | agentic |
| swe_bench_verified | 1.81 | 0.59 | 0.00 | 32 | 0.96 | 4.48 | 0.81 | coding |
| dtbench | 1.90 | 0.89 | 0.40 | 178 | -2.19 | 5.71 | 0.97 | reasoning |
| otis_mock_aime | 2.01 | 1.81 | 0.00 | 215 | -2.11 | 5.71 | 0.98 | math |
| aider_polyglot | 2.10 | 1.44 | 0.00 | 48 | 0.59 | 3.50 | 0.93 | coding |
| cadeval | 2.25 | 0.83 | 0.00 | 14 | -0.23 | 3.09 | 0.88 | coding |
| arc_agi | 2.90 | 1.93 | 0.00 | 99 | 0.96 | 5.71 | 0.97 | reasoning |
| weirdml | 2.93 | 0.73 | 0.00 | 123 | -0.52 | 5.46 | 0.94 | coding |
| cybench | 2.99 | 1.24 | 0.00 | 20 | 0.09 | 4.06 | 0.96 | agentic |
| osworld | 3.01 | 1.17 | 0.00 | 8 | 0.89 | 3.76 | 0.93 | agentic |
| the_agent_company | 3.01 | 1.29 | 0.00 | 14 | 0.42 | 2.83 | 0.92 | agentic |
| terminal_bench | 3.30 | 1.47 | 0.00 | 38 | 2.04 | 4.48 | 0.95 | agentic |
| frontiermath_2025_02 | 3.44 | 1.92 | 0.00 | 69 | 0.82 | 4.77 | 0.97 | math |
| surface_evolver_bench | 3.46 | 1.26 | 0.00 | 24 | 2.04 | 4.90 | 0.90 | reasoning |
| frontiermath_t1_3_v2 | 3.50 | 1.62 | 0.00 | 103 | -0.52 | 5.71 | 0.98 | math |
| simplebench | 3.61 | 0.84 | 0.17 | 105 | -0.27 | 5.71 | 0.92 | reasoning |
| lmca | 3.64 | 0.66 | 0.00 | 143 | -0.52 | 5.71 | 0.97 | reasoning |
| vpct | 3.65 | 2.48 | 0.33 | 24 | 0.59 | 3.89 | 0.70 | reasoning |
| arc_agi_2 | 3.90 | 2.27 | 0.00 | 97 | 0.59 | 5.71 | 0.98 | reasoning |
| balrog | 3.92 | 0.43 | 0.00 | 32 | -2.11 | 5.46 | 0.90 | agentic |
| critpt_v2 | 4.00 | 1.22 | 0.00 | 57 | 2.04 | 5.71 | 0.96 | reasoning |
| apex_agents | 4.09 | 0.82 | 0.00 | 67 | 2.04 | 5.71 | 0.83 | agentic |
| proofbench | 4.09 | 2.75 | 0.00 | 76 | 2.59 | 5.69 | 0.95 | math |
| gdpval | 4.11 | 0.70 | 0.00 | 11 | 0.96 | 3.89 | 0.66 | agentic |
| simpleqa_verified | 4.24 | 0.74 | 0.00 | 109 | 0.59 | 5.71 | 0.76 | general |
| frontiermath_t4_v2 | 4.32 | 2.43 | 0.00 | 85 | 2.35 | 5.71 | 0.96 | math |
| frontiermath_tier4_2025_07 | 4.35 | 2.04 | 0.00 | 52 | 1.07 | 4.77 | 0.88 | math |
| gso_bench | 4.44 | 1.74 | 0.00 | 29 | 0.96 | 5.46 | 0.94 | coding |
| deepresearch_bench | 4.47 | 0.13 | 0.00 | 24 | 2.39 | 4.48 | 0.40 | agentic |
| mirrorcode | 4.51 | 1.25 | 0.00 | 47 | 3.50 | 5.71 | 0.71 | coding |
| chess_puzzles | 4.63 | 1.12 | 0.05 | 108 | 0.59 | 5.71 | 0.90 | reasoning |
| mystery_game_puzzles | 4.79 | 1.76 | 0.09 | 99 | -0.52 | 5.71 | 0.89 | reasoning |
| ebr_bench | 4.83 | 1.93 | 0.00 | 39 | 2.78 | 5.71 | 0.96 | reasoning |
| frontiercode | 4.87 | 0.79 | 0.00 | 42 | 2.59 | 5.46 | 0.90 | coding |
| hle | 4.97 | 0.96 | 0.05 | 43 | 0.13 | 5.46 | 0.97 | reasoning |
| exploitbench | 5.01 | 0.92 | 0.00 | 8 | 2.55 | 4.48 | 0.98 | agentic |
| frontierswe | 5.04 | 1.38 | 0.00 | 27 | 3.26 | 5.71 | 0.92 | coding |
| furniture_assembly | 5.05 | 2.91 | 0.30 | 51 | 3.48 | 5.71 | 0.91 | reasoning |
| weirdml_v3 | 5.28 | 1.55 | 0.00 | 27 | 3.26 | 5.69 | 0.97 | coding |
| osworld_2 | 5.49 | 1.42 | 0.00 | 9 | 3.19 | 4.94 | 0.95 | agentic |
| spireclimb | 5.82 | 3.20 | 0.00 | 18 | 4.16 | 5.71 | 0.88 | agentic |
| posttrainbench | 6.28 | 0.44 | 0.00 | 24 | 3.71 | 5.71 | 0.78 | agentic |
| cl_bench_life | 6.35 | 0.65 | 0.00 | 13 | 2.75 | 4.48 | 0.86 | general |
| remote_labor_index | 6.40 | 1.31 | 0.00 | 17 | 2.90 | 5.50 | 0.96 | agentic |
| cl_bench | 6.97 | 0.41 | 0.00 | 19 | 2.66 | 4.24 | 0.69 | general |

**Äärimmäiset θ (> 6 mediaanista):** baichuan1-7b (-4.2), cerebras-gpt-13b (-5.3), deepseek-coder-1-3b (-5.8), dolly-2-0-12b (-4.3), gpt-2-1-5b (-8.5), gpt-j-6b (-4.6), gpt-neo-2-7b (-8.0), open-llama-7b (-4.1), opt-1-3b (-8.2), opt-13b (-4.4), phi-1-5 (-4.5), redpajama-incite-7b-base (-4.2), stablelm-tuned-alpha-7b (-8.8)

## 6. Kärki (θ ± SE)

| model_id | theta | se | n_obs |
|---|---|---|---|
| gemini-4-neon | 5.71 | 0.23 | 20 |
| gpt-6-2-astra | 5.69 | 0.20 | 19 |
| claude-fable-5-2 | 5.69 | 0.28 | 22 |
| gemini-4-carbon | 5.50 | 0.18 | 20 |
| gpt-6-astra | 5.46 | 0.17 | 28 |
| gpt-6-2-sol | 5.37 | 0.19 | 18 |
| claude-opus-5-5 | 5.35 | 0.18 | 24 |
| gpt-6-1-sol | 5.32 | 0.18 | 22 |
| gpt-6-1-terra | 5.32 | 0.16 | 15 |
| gemini-4-argon | 5.14 | 0.16 | 24 |
| claude-fable-5-1 | 5.14 | 0.16 | 27 |
| gemini-4-hydrogen | 5.13 | 0.16 | 18 |
| claude-sonnet-5-5 | 5.08 | 0.17 | 22 |
| claude-opus-5 | 4.94 | 0.15 | 25 |
| claude-fable-5 | 4.90 | 0.16 | 26 |
| gpt-6-sol | 4.87 | 0.14 | 21 |
| gpt-5-6-sol | 4.79 | 0.15 | 28 |
| gpt-5-5-pro | 4.77 | 0.14 | 12 |
| muse-wonder | 4.65 | 0.13 | 15 |
| kimi-k3-1-pro | 4.61 | 0.14 | 17 |

## 7. Järjestyksen uskottavuus: vertailu Epoch ECI:hin (A10)
- Yhteisiä malleja 269, Spearman **0.999** (OK, tavoite > 0.9)
- Huom: ECI on IRT-malli samasta Epoch-datasta, joten tämä on toistettavuuden tarkistus, ei riippumaton validointi.

Suurimmat järjestyserot:

| model_id | theta | se | n_obs | eci | rank_theta | rank_eci |
|---|---|---|---|---|---|---|
| mistral-medium-3-5 | 2.59 | 0.34 | 7 | 140.22 | 123.00 | 138.00 |
| deepseek-v3-1 | 2.15 | 0.37 | 5 | 140.87 | 144.00 | 131.00 |
| gpt-oss-120b | 2.04 | 0.20 | 13 | 140.24 | 150.00 | 137.00 |
| qwen3-8b | 1.92 | 0.31 | 5 | 132.32 | 153.00 | 165.00 |
| gemini-2-5-pro-may-2025 | 2.58 | 0.24 | 8 | 140.56 | 124.00 | 136.00 |
| palm-2-l | -0.98 | 1.66 | 4 | 114.13 | 219.00 | 208.00 |
| qwen3-30b-a3b-instruct-jul-2025 | 2.09 | 0.45 | 4 | 134.95 | 146.00 | 156.00 |
| qwen-7b | -1.95 | 0.51 | 6 | 89.89 | 234.00 | 243.00 |
| gemma-2-9b | -0.21 | 0.21 | 7 | 112.56 | 205.00 | 214.00 |
| internlm-20b | -1.34 | 0.41 | 6 | 99.45 | 222.00 | 231.00 |

## 8. Vakaus: yksi benchmark kerrallaan pois
Tunnusluvut vain malleille, jotka on testattu poistetulla benchmarkilla (`n_tested`). z = Δθ / √|SE²_lobo − SE²_full| (Hausman-tyyppinen heuristiikka); jos poisto ei muuta mallia systemaattisesti, z on likimain N(0,1) ja `share_z_within_1_96` ≈ 0.95. Jakauma on approksimaatio, koska sandwich-SE ja priorit rikkovat Hausman-testin tehokkuusoletuksen. `median_shift_se` = Δθ / SE_full (havainnollinen). `untested_median_shift_se` = muiden mallien muutos (asteikon siirtymä).

Tarkistettu: kaikki 61 testiä. Heikoin tarkistetuista: **gso_bench** (0.78); mediaani 0.98.

| benchmark_id | n_tested | median_z | share_z_within_1_96 | median_shift_se | max_shift | untested_median_shift_se | n_dropped |
|---|---|---|---|---|---|---|---|
| gso_bench | 27 | 0.79 | 0.78 | 0.16 | 0.07 | 0.04 | 1 |
| gsm8k | 58 | 0.63 | 0.84 | 0.53 | 3.56 | 0.12 | 7 |
| mirrorcode | 46 | 1.18 | 0.85 | 0.21 | 0.09 | 0.04 | 0 |
| dtbench | 164 | 0.83 | 0.86 | 0.18 | 0.13 | 0.09 | 12 |
| hellaswag | 63 | 0.85 | 0.87 | 0.33 | 0.83 | 0.07 | 2 |
| arc_agi_2 | 96 | 0.81 | 0.89 | 0.20 | 0.19 | 0.05 | 0 |
| frontiermath_t4_v2 | 84 | 0.68 | 0.89 | 0.25 | 0.13 | 0.04 | 0 |
| anli | 11 | 0.19 | 0.91 | 0.04 | 0.96 | 0.00 | 0 |
| surface_evolver_bench | 24 | 0.89 | 0.92 | 0.16 | 0.09 | 0.00 | 0 |
| fiction_livebench | 49 | 0.62 | 0.92 | 0.26 | 0.32 | 0.02 | 1 |
| critpt_v2 | 55 | 0.42 | 0.93 | 0.15 | 0.16 | 0.01 | 1 |
| cadeval | 14 | 0.37 | 0.93 | 0.06 | 0.06 | 0.01 | 0 |
| weirdml | 117 | 0.39 | 0.93 | 0.09 | 0.13 | 0.06 | 4 |
| otis_mock_aime | 202 | 0.48 | 0.94 | 0.24 | 1.59 | 0.13 | 11 |
| proofbench | 71 | 0.57 | 0.94 | 0.30 | 0.29 | 0.00 | 4 |
| cybench | 19 | 0.56 | 0.95 | 0.22 | 0.11 | 0.04 | 1 |
| frontiermath_2025_02 | 66 | 0.39 | 0.95 | 0.17 | 0.18 | 0.02 | 2 |
| mmlu | 110 | 0.40 | 0.95 | 0.20 | 0.76 | 0.08 | 7 |
| frontiermath_tier4_2025_07 | 50 | 0.46 | 0.96 | 0.13 | 0.10 | 0.02 | 1 |
| furniture_assembly | 51 | 0.24 | 0.96 | 0.04 | 0.06 | 0.00 | 0 |
| chess_puzzles | 107 | 0.60 | 0.96 | 0.16 | 0.21 | 0.02 | 0 |
| frontierswe | 27 | 0.34 | 0.96 | 0.07 | 0.03 | 0.00 | 0 |
| arc_agi | 98 | 0.42 | 0.97 | 0.15 | 0.16 | 0.02 | 0 |
| metr_time_horizons | 33 | 0.47 | 0.97 | 0.09 | 0.05 | 0.09 | 2 |
| terminal_bench | 34 | 0.53 | 0.97 | 0.17 | 0.35 | 0.02 | 3 |
| ebr_bench | 38 | 0.55 | 0.97 | 0.17 | 0.08 | 0.02 | 0 |
| bbh | 40 | 0.35 | 0.97 | 0.12 | 0.17 | 0.04 | 4 |
| math_level_5 | 81 | 0.31 | 0.98 | 0.38 | 0.39 | 0.03 | 8 |
| hle | 41 | 0.31 | 0.98 | 0.05 | 0.04 | 0.01 | 1 |
| aider_polyglot | 44 | 0.67 | 0.98 | 0.25 | 0.30 | 0.04 | 3 |
| mystery_game_puzzles | 96 | 0.39 | 0.98 | 0.08 | 0.06 | 0.01 | 1 |
| simplebench | 102 | 0.31 | 0.98 | 0.07 | 0.05 | 0.01 | 2 |
| simpleqa_verified | 108 | 0.75 | 0.98 | 0.14 | 0.17 | 0.01 | 0 |
| arc_ai2 | 75 | 0.50 | 0.99 | 0.27 | 2.22 | 0.01 | 1 |
| winogrande | 76 | 0.25 | 0.99 | 0.07 | 0.62 | 0.01 | 1 |
| gpqa_diamond | 211 | 0.42 | 1.00 | 0.16 | 0.27 | 0.09 | 12 |
| apex_agents | 66 | 0.42 | 1.00 | 0.07 | 0.05 | 0.00 | 1 |
| balrog | 30 | 0.45 | 1.00 | 0.07 | 0.16 | 0.01 | 1 |
| cl_bench | 19 | 0.17 | 1.00 | 0.02 | 0.01 | 0.00 | 0 |
| cl_bench_life | 13 | 0.18 | 1.00 | 0.02 | 0.01 | 0.00 | 0 |
| deepresearch_bench | 23 | 0.06 | 1.00 | 0.01 | 0.01 | 0.00 | 0 |
| exploitbench | 8 | 0.35 | 1.00 | 0.04 | 0.01 | 0.00 | 0 |
| frontiercode | 42 | 0.43 | 1.00 | 0.05 | 0.06 | 0.00 | 0 |
| frontiermath_t1_3_v2 | 102 | 0.33 | 1.00 | 0.13 | 0.19 | 0.02 | 0 |
| gdpval | 10 | 0.42 | 1.00 | 0.05 | 0.03 | 0.01 | 0 |
| geobench | 43 | 0.25 | 1.00 | 0.04 | 0.04 | 0.00 | 0 |
| lambada | 24 | 0.22 | 1.00 | 0.07 | 0.31 | 0.01 | 1 |
| livebench | 38 | 0.39 | 1.00 | 0.12 | 0.22 | 0.03 | 2 |
| lmca | 135 | 0.23 | 1.00 | 0.05 | 0.22 | 0.02 | 7 |
| openbookqa | 41 | 0.38 | 1.00 | 0.18 | 0.53 | 0.01 | 1 |
| osworld | 8 | 0.83 | 1.00 | 0.13 | 0.06 | 0.00 | 0 |
| osworld_2 | 9 | 0.24 | 1.00 | 0.02 | 0.01 | 0.00 | 0 |
| piqa | 54 | 0.16 | 1.00 | 0.05 | 0.48 | 0.01 | 3 |
| posttrainbench | 24 | 0.15 | 1.00 | 0.02 | 0.01 | 0.00 | 0 |
| remote_labor_index | 16 | 0.11 | 1.00 | 0.01 | 0.01 | 0.00 | 0 |
| spireclimb | 18 | 0.98 | 1.00 | 0.19 | 0.23 | 0.00 | 0 |
| swe_bench_verified | 31 | 0.21 | 1.00 | 0.03 | 0.08 | 0.00 | 0 |
| the_agent_company | 14 | 0.46 | 1.00 | 0.17 | 0.18 | 0.01 | 0 |
| triviaqa | 36 | 0.22 | 1.00 | 0.06 | 0.32 | 0.01 | 0 |
| vpct | 23 | 0.24 | 1.00 | 0.05 | 0.05 | 0.02 | 0 |
| weirdml_v3 | 27 | 0.23 | 1.00 | 0.05 | 0.03 | 0.00 | 0 |
