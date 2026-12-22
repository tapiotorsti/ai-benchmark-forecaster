# IRT-diagnostiikka

_Generoitu 2026-12-22 komennolla `forecaster fit --report`. Ajo `irt_overall_20261222T093359009381_7684cad0`._

> Data: [Epoch AI](https://epoch.ai/data), lisenssi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Tämä raportti on johdettu aineistosta: tulokset on normalisoitu, aggregoitu ja niihin on sovitettu IRT-malli.

## 1. Ajo
- Domain: **overall**
- Mallit 362, benchmarkit 62, havainnot 3706
- Konvergoi: **True** (gradientti 9.9e-06, 701 iteraatiota)
- Ankkurit (fixed): gpt-4-jun-2023 = 0, gpt-5 = 3.5
- Hajontaparametri φ (diagnostiikka): 0.0312
- Ei varoituksia (Hessian positiividefiniitti, ankkurit löytyivät)

## 2. Karsinta
- Pudotettu 111 mallia (alle rajan tuloksia) ja 1 benchmarkia: superglue
- Pudotetut mallit: ai-co-mathematician, amazon-nova-micro, bloom-176b, chutes-glm-4-5-fp8, chutes-qwen3-next-80b-a3b-instruct, claude-1-3, claude-mythos-preview, codestral, codex-mini-2025-05-16, command-a, composer-2-5, computer-use-preview-2025-03-11, davinci-003, dbrx, deepinfra-qwen3-next-80b-a3b-instruct, deepseek-coder-v2-lite-instruct, deepseek-r1-0528-qwen3-8b, deepseek-r1-distill-qwen-1-5b, deepseek-v2-5-sep-2024, deepseek-v3-1-terminus, deepseek-v3-2-speciale, dracarys2-72b-instruct, dracarys2-llama-3-1-70b-instruct, eurus-2-7b-prime, gemini-2-0-flash-lite, gemini-2-5-deep-think, gemini-2-5-flash-lite-sep-2025, gemini-3-deep-think, gemini-robotics-er-1-5-preview, gemma-3-1b, glm-4-5, glm-4-5-air, gpt-3-5-turbo-instruct, gpt-3-6-7b, gpt-3-medium, gpt-3-xl-babbage, gpt-4o-jan-2025, gpt-4o-mar-2025, gpt-5-1-codex, gpt-5-1-codex-mini … (+71)

## 3. Kytkentä ja siltamallit
- Yhtenäisiä komponentteja: **1** (kaikki samalla asteikolla)
- Siltamallit (≥1 vanha [<2023] ja ≥1 uusi [≥2025] testi): **162**, vahvat (≥2+2): 50
- Vain vanhoja: 96, vain uusia: 102

## 4. Poikkeamat (määrittely 4.3, A4)
55 havaintoa liputettu (|robusti z| > 3 σ-ekvivalenttia, z = (r − mediaani) / (1.4826·MAD) benchmarkin sisällä): 12 high, 43 low. **Sovituksesta poistettu 11** (vain high = mahdollinen kontaminaatio, enintään 1 per malli, ei karsintarajan alle); sovitus ajettu uudelleen kerran.

`low`-tulokset jätetään sovitukseen: ne voivat olla aitoa heikkoutta, jota yksiulotteinen malli ei selitä. Tarkista ne käsin ennen mahdollista poistoa.

| model_id | benchmark_id | y | yhat | resid | robust_z | direction | excluded |
|---|---|---|---|---|---|---|---|
| claude-opus-4-5 | vpct | 0.400 | 0.653 | -0.531 | -7.825 | low | False |
| gpt-5-nano | lmca | 0.093 | 0.312 | -0.472 | -6.142 | low | False |
| deepseek-r1-distill-qwen-32b | livebench | 0.455 | 0.651 | -0.411 | -6.010 | low | False |
| chatglm2-6b | piqa | 0.733 | 0.831 | -0.261 | -5.728 | low | False |
| gpt-4-1-mini | cadeval | 0.160 | 0.391 | -0.473 | -5.477 | low | False |
| chatglm2-6b | lambada | 0.543 | 0.711 | -0.370 | -5.457 | low | False |
| minimax-m3 | otis_mock_aime | 0.711 | 0.907 | -0.675 | -5.348 | low | False |
| qwen3-235b-a22b | math_level_5 | 0.689 | 0.877 | -0.576 | -5.255 | low | False |
| phi-2 | hellaswag | 0.561 | 0.816 | -0.661 | -5.042 | low | False |
| gpt-4-jun-2023 | lmca | 0.201 | 0.092 | 0.378 | 4.659 | high | True |
| llama-3-1-8b | mmlu | 0.561 | 0.726 | -0.370 | -4.651 | low | False |
| qwen3-8b | lmca | 0.104 | 0.247 | -0.332 | -4.357 | low | False |
| gemini-3-pro | vpct | 0.910 | 0.763 | 0.346 | 4.245 | high | True |
| qwen-3-8-27b | geobench | 0.380 | 0.739 | -0.818 | -4.232 | low | False |
| claude-3-5-sonnet-october-2024 | math_level_5 | 0.569 | 0.763 | -0.456 | -4.188 | low | False |
| gpt-oss-120b | otis_mock_aime | 0.889 | 0.622 | 0.551 | 4.186 | high | True |
| deepseek-r1-distill-qwen-14b | gpqa_diamond | 0.461 | 0.662 | -0.424 | -4.135 | low | False |
| claude-sonnet-4-6 | otis_mock_aime | 0.858 | 0.960 | -0.518 | -4.127 | low | False |
| gemini-1-5-flash-sep-2024 | mmlu | 0.739 | 0.854 | -0.324 | -4.082 | low | False |
| gemini-2-0-flash-dec-2024 | mmlu | 0.797 | 0.895 | -0.322 | -4.049 | low | False |
| gpt-5-nano | proofbench | 0.120 | 0.013 | 0.959 | 4.013 | high | True |
| qwen2-5-coder-0-5b | hellaswag | 0.506 | 0.731 | -0.508 | -3.948 | low | False |
| gpt-5-nano | dtbench | 0.627 | 0.768 | -0.336 | -3.892 | low | False |
| phi-2 | winogrande | 0.547 | 0.734 | -0.422 | -3.882 | low | False |
| claude-3-5-sonnet-october-2024 | otis_mock_aime | 0.085 | 0.310 | -0.486 | -3.880 | low | False |
| phi-2 | triviaqa | 0.452 | 0.735 | -0.641 | -3.771 | low | False |
| gemini-4-argon | mazebench | 0.140 | 0.060 | 0.336 | 3.704 | high | True |
| glm-5-3 | otis_mock_aime | 0.911 | 0.978 | -0.458 | -3.662 | low | False |
| gpt-5-4 | deepresearch_bench | 0.351 | 0.492 | -0.283 | -3.654 | low | False |
| deepseek-r1-distill-llama-70b | livebench | 0.545 | 0.655 | -0.232 | -3.597 | low | False |
| gpt-2-1-5b | metr_time_horizons | 0.101 | 0.033 | 0.385 | 3.575 | high | True |
| claude-sonnet-4 | geobench | 0.370 | 0.685 | -0.678 | -3.575 | low | False |
| glm-5-2 | otis_mock_aime | 0.864 | 0.956 | -0.445 | -3.560 | low | False |
| gpt-5-4-nano | chess_puzzles | 0.450 | 0.206 | 0.603 | 3.536 | high | True |
| qwen-1-8b | lambada | 0.584 | 0.687 | -0.222 | -3.462 | low | False |
| mimo-v2-5-pro | lmca | 0.347 | 0.477 | -0.260 | -3.444 | low | False |
| claude-opus-4 | math_level_5 | 0.850 | 0.939 | -0.372 | -3.440 | low | False |
| internlm-chat-20b | mmlu | 0.574 | 0.437 | 0.276 | 3.433 | high | False |
| claude-fable-5-2 | remote_labor_index | 0.413 | 0.308 | 0.227 | 3.420 | high | True |
| gpt-4-1-nano | lmca | 0.064 | 0.158 | -0.258 | -3.418 | low | False |

## 5. Benchmarkien parametrit (järjestetty vaikeuden b mukaan)

**Huom:** 3 testin b on yli 2 yksikköä testattujen mallien θ-alueen (`theta_min`…`theta_max`) ulkopuolella (triviaqa, lambada, cl_bench) – b on ekstrapolaatio, älä tulkitse sitä vaikeutena. Raja on epätarkka, jos θ-alueen ääripää on yksittäinen heikosti määrätty malli (ks. `se`).
**Huom:** 6 testin erottelukyky a < 0.35 (triviaqa, lambada, piqa, hellaswag, geobench, deepresearch_bench): testi kertoo θ:sta vähän. Syytä ei ole todennettu. Mahdollisia syitä (hypoteeseja): tulos kasvaa hitaasti laajalla θ-välillä (korkea `rho_theta_y`), mittari on kohinainen tai mittaa muuta kuin θ:aa (matala `rho_theta_y`; huomioi myös kapea `theta_min`…`theta_max`, joka yksinään madaltaa korrelaatiota), todellinen katto on alle 1 tai arviointiasetukset vaihtelevat.

| benchmark_id | b | a | c | n | theta_min | theta_max | rho_theta_y | domain |
|---|---|---|---|---|---|---|---|---|
| triviaqa | -8.43 | 0.16 | 0.00 | 37 | -3.80 | 1.43 | 0.38 | general |
| lambada | -7.72 | 0.18 | 0.00 | 25 | -3.80 | -0.41 | 0.53 | general |
| piqa | -6.31 | 0.18 | 0.53 | 57 | -8.84 | 1.43 | 0.88 | general |
| hellaswag | -5.13 | 0.34 | 0.26 | 65 | -8.84 | 1.43 | 0.78 | general |
| openbookqa | -2.10 | 0.69 | 0.25 | 42 | -8.84 | -0.07 | 0.95 | general |
| gsm8k | -1.98 | 0.95 | 0.00 | 66 | -5.77 | 0.90 | 0.96 | math |
| arc_ai2 | -1.94 | 0.78 | 0.25 | 76 | -8.84 | 1.43 | 0.91 | general |
| winogrande | -1.50 | 0.36 | 0.50 | 77 | -8.84 | 1.43 | 0.78 | general |
| mmlu | -1.38 | 0.57 | 0.25 | 118 | -5.77 | 1.71 | 0.96 | general |
| bbh | -1.07 | 0.74 | 0.25 | 45 | -4.22 | 1.43 | 0.95 | reasoning |
| geobench | -0.57 | 0.26 | 0.00 | 44 | 0.48 | 5.19 | 0.52 | general |
| anli | 0.46 | 0.83 | 0.33 | 11 | -2.35 | -0.07 | 0.83 | general |
| math_level_5 | 0.81 | 1.54 | 0.00 | 91 | -1.54 | 3.50 | 0.98 | math |
| livebench | 1.01 | 0.69 | 0.00 | 40 | -0.58 | 3.46 | 0.92 | general |
| fiction_livebench | 1.69 | 1.11 | 0.00 | 51 | 0.77 | 3.50 | 0.77 | general |
| gpqa_diamond | 1.70 | 1.09 | 0.26 | 232 | -2.15 | 6.44 | 0.98 | reasoning |
| metr_time_horizons | 1.78 | 0.47 | 0.00 | 36 | -3.70 | 4.26 | 0.97 | agentic |
| swe_bench_verified | 1.81 | 0.58 | 0.00 | 32 | 0.97 | 4.52 | 0.80 | coding |
| dtbench | 1.90 | 0.88 | 0.40 | 178 | -2.20 | 5.81 | 0.97 | reasoning |
| otis_mock_aime | 2.02 | 1.81 | 0.00 | 224 | -2.15 | 6.44 | 0.98 | math |
| aider_polyglot | 2.11 | 1.44 | 0.00 | 48 | 0.59 | 3.50 | 0.93 | coding |
| cadeval | 2.26 | 0.82 | 0.00 | 14 | -0.23 | 3.09 | 0.88 | coding |
| arc_agi | 2.88 | 2.07 | 0.00 | 101 | 0.97 | 6.14 | 0.97 | reasoning |
| weirdml | 2.94 | 0.72 | 0.00 | 123 | -0.52 | 5.57 | 0.94 | coding |
| cybench | 3.00 | 1.24 | 0.00 | 20 | 0.10 | 4.08 | 0.96 | agentic |
| osworld | 3.02 | 1.18 | 0.00 | 8 | 0.90 | 3.77 | 0.93 | agentic |
| the_agent_company | 3.02 | 1.28 | 0.00 | 14 | 0.43 | 2.84 | 0.92 | agentic |
| terminal_bench | 3.31 | 1.46 | 0.00 | 38 | 2.04 | 4.52 | 0.94 | agentic |
| frontiermath_2025_02 | 3.45 | 1.91 | 0.00 | 69 | 0.83 | 4.80 | 0.97 | math |
| surface_evolver_bench | 3.49 | 1.26 | 0.00 | 24 | 2.04 | 4.96 | 0.90 | reasoning |
| frontiermath_t1_3_v2 | 3.49 | 1.59 | 0.00 | 112 | -0.52 | 6.44 | 0.98 | math |
| simplebench | 3.64 | 0.82 | 0.17 | 106 | -0.28 | 6.14 | 0.92 | reasoning |
| vpct | 3.66 | 2.23 | 0.33 | 25 | 0.59 | 3.90 | 0.72 | reasoning |
| lmca | 3.66 | 0.65 | 0.00 | 143 | -0.52 | 5.81 | 0.97 | reasoning |
| arc_agi_2 | 3.90 | 2.28 | 0.00 | 99 | 0.59 | 6.14 | 0.98 | reasoning |
| balrog | 3.96 | 0.43 | 0.00 | 32 | -2.15 | 5.57 | 0.90 | agentic |
| critpt_v2 | 4.00 | 1.16 | 0.00 | 61 | 2.04 | 6.14 | 0.96 | reasoning |
| apex_agents | 4.10 | 0.77 | 0.00 | 70 | 2.04 | 6.14 | 0.83 | agentic |
| proofbench | 4.11 | 2.68 | 0.00 | 77 | 2.59 | 5.81 | 0.95 | math |
| gdpval | 4.12 | 0.69 | 0.00 | 11 | 0.97 | 3.90 | 0.66 | agentic |
| frontiermath_t4_v2 | 4.34 | 2.33 | 0.00 | 92 | 2.36 | 6.44 | 0.96 | math |
| simpleqa_verified | 4.34 | 0.72 | 0.00 | 118 | 0.59 | 6.44 | 0.75 | general |
| frontiermath_tier4_2025_07 | 4.37 | 2.00 | 0.00 | 52 | 1.07 | 4.80 | 0.88 | math |
| gso_bench | 4.48 | 1.69 | 0.00 | 29 | 0.97 | 5.57 | 0.94 | coding |
| deepresearch_bench | 4.49 | 0.13 | 0.00 | 24 | 2.40 | 4.52 | 0.41 | agentic |
| mirrorcode | 4.53 | 1.21 | 0.00 | 50 | 3.50 | 6.44 | 0.77 | coding |
| chess_puzzles | 4.69 | 1.07 | 0.05 | 116 | 0.59 | 6.44 | 0.91 | reasoning |
| mystery_game_puzzles | 4.82 | 1.80 | 0.09 | 108 | -0.52 | 6.44 | 0.89 | reasoning |
| ebr_bench | 4.86 | 1.92 | 0.00 | 42 | 2.77 | 6.44 | 0.97 | reasoning |
| frontiercode | 4.93 | 0.76 | 0.00 | 42 | 2.59 | 5.57 | 0.90 | coding |
| hle | 5.03 | 0.94 | 0.05 | 43 | 0.13 | 5.57 | 0.97 | reasoning |
| exploitbench | 5.04 | 0.91 | 0.00 | 8 | 2.56 | 4.52 | 0.98 | agentic |
| frontierswe | 5.11 | 1.31 | 0.00 | 27 | 3.27 | 5.81 | 0.92 | coding |
| furniture_assembly | 5.13 | 2.57 | 0.30 | 57 | 3.49 | 6.44 | 0.92 | reasoning |
| weirdml_v3 | 5.35 | 1.47 | 0.00 | 27 | 3.27 | 5.81 | 0.97 | coding |
| osworld_2 | 5.59 | 1.35 | 0.00 | 9 | 3.19 | 4.99 | 0.95 | agentic |
| spireclimb | 5.95 | 2.89 | 0.00 | 20 | 4.18 | 6.44 | 0.91 | agentic |
| mazebench | 6.25 | 2.79 | 0.00 | 24 | 3.50 | 5.81 | 0.93 | agentic |
| cl_bench_life | 6.41 | 0.64 | 0.00 | 13 | 2.75 | 4.52 | 0.86 | general |
| posttrainbench | 6.42 | 0.41 | 0.00 | 25 | 3.71 | 5.81 | 0.77 | agentic |
| remote_labor_index | 6.63 | 1.20 | 0.00 | 19 | 2.89 | 5.79 | 0.97 | agentic |
| cl_bench | 7.02 | 0.40 | 0.00 | 19 | 2.66 | 4.26 | 0.69 | general |

**Äärimmäiset θ (> 6 mediaanista):** baichuan1-7b (-4.2), cerebras-gpt-13b (-5.3), deepseek-coder-1-3b (-5.8), dolly-2-0-12b (-4.3), gpt-2-1-5b (-8.5), gpt-j-6b (-4.6), gpt-neo-2-7b (-8.0), open-llama-7b (-4.1), opt-1-3b (-8.3), opt-13b (-4.4), phi-1-5 (-4.5), redpajama-incite-7b-base (-4.2), stablelm-tuned-alpha-7b (-8.8)

## 6. Kärki (θ ± SE)

| model_id | theta | se | n_obs |
|---|---|---|---|
| gpt-ada | 6.44 | 0.30 | 11 |
| claude-opus-5-6 | 6.32 | 0.38 | 5 |
| gpt-6-3-astra | 6.14 | 0.24 | 15 |
| claude-fable-5-2 | 5.81 | 0.24 | 23 |
| gemini-4-neon | 5.79 | 0.22 | 22 |
| gpt-6-2-astra | 5.78 | 0.19 | 20 |
| gemini-4-carbon | 5.60 | 0.18 | 21 |
| claude-sonnet-5-6 | 5.59 | 0.26 | 5 |
| gpt-6-astra | 5.57 | 0.18 | 29 |
| gpt-6-2-sol | 5.49 | 0.20 | 19 |
| claude-opus-5-5 | 5.43 | 0.18 | 25 |
| gpt-6-1-sol | 5.40 | 0.18 | 23 |
| gpt-6-1-terra | 5.38 | 0.17 | 16 |
| gemini-4-argon | 5.20 | 0.16 | 24 |
| claude-fable-5-1 | 5.19 | 0.17 | 28 |
| gemini-4-hydrogen | 5.17 | 0.16 | 21 |
| claude-sonnet-5-5 | 5.14 | 0.18 | 23 |
| claude-opus-5 | 4.99 | 0.16 | 25 |
| claude-fable-5 | 4.96 | 0.16 | 26 |
| gpt-6-sol | 4.91 | 0.15 | 22 |

## 7. Järjestyksen uskottavuus: vertailu Epoch ECI:hin (A10)
- Yhteisiä malleja 289, Spearman **0.999** (OK, tavoite > 0.9)
- Huom: ECI on IRT-malli samasta Epoch-datasta, joten tämä on toistettavuuden tarkistus, ei riippumaton validointi.

Suurimmat järjestyserot:

| model_id | theta | se | n_obs | eci | rank_theta | rank_eci |
|---|---|---|---|---|---|---|
| mistral-medium-3-5 | 2.59 | 0.35 | 7 | 139.69 | 136.00 | 151.00 |
| gemma-3-12b | 0.80 | 0.57 | 4 | 120.61 | 196.00 | 211.00 |
| gpt-oss-120b | 2.04 | 0.20 | 13 | 139.73 | 163.00 | 150.00 |
| qwen3-8b | 1.93 | 0.31 | 5 | 132.04 | 165.00 | 178.00 |
| deepseek-v3-1 | 2.15 | 0.37 | 5 | 140.70 | 156.00 | 144.00 |
| gemma-2-9b | -0.21 | 0.21 | 7 | 111.98 | 220.00 | 231.00 |
| qwen-1-8b | -3.60 | 0.99 | 6 | 53.65 | 277.00 | 288.00 |
| gemini-2-5-pro-may-2025 | 2.59 | 0.24 | 8 | 140.62 | 135.00 | 145.00 |
| qwen3-30b-a3b-instruct-jul-2025 | 2.09 | 0.46 | 4 | 134.59 | 158.00 | 168.00 |
| qwen-7b | -1.96 | 0.52 | 6 | 87.89 | 253.00 | 263.00 |

## 8. Vakaus: yksi benchmark kerrallaan pois
Tunnusluvut vain malleille, jotka on testattu poistetulla benchmarkilla (`n_tested`). z = Δθ / √|SE²_lobo − SE²_full| (Hausman-tyyppinen heuristiikka); jos poisto ei muuta mallia systemaattisesti, z on likimain N(0,1) ja `share_z_within_1_96` ≈ 0.95. Jakauma on approksimaatio, koska sandwich-SE ja priorit rikkovat Hausman-testin tehokkuusoletuksen. `median_shift_se` = Δθ / SE_full (havainnollinen). `untested_median_shift_se` = muiden mallien muutos (asteikon siirtymä).

Tarkistettu: kaikki 62 testiä. Heikoin tarkistetuista: **gso_bench** (0.81); mediaani 0.99.

| benchmark_id | n_tested | median_z | share_z_within_1_96 | median_shift_se | max_shift | untested_median_shift_se | n_dropped |
|---|---|---|---|---|---|---|---|
| gso_bench | 27 | 0.74 | 0.81 | 0.15 | 0.06 | 0.05 | 1 |
| mirrorcode | 49 | 1.30 | 0.84 | 0.20 | 0.09 | 0.04 | 0 |
| gsm8k | 58 | 0.63 | 0.84 | 0.53 | 3.59 | 0.12 | 7 |
| dtbench | 164 | 0.81 | 0.85 | 0.17 | 0.13 | 0.09 | 12 |
| hellaswag | 63 | 0.85 | 0.87 | 0.33 | 0.84 | 0.07 | 2 |
| frontiermath_t4_v2 | 91 | 0.71 | 0.88 | 0.24 | 0.20 | 0.03 | 0 |
| arc_agi_2 | 98 | 0.74 | 0.89 | 0.20 | 0.20 | 0.05 | 0 |
| fiction_livebench | 49 | 0.66 | 0.90 | 0.26 | 0.32 | 0.02 | 1 |
| proofbench | 72 | 0.58 | 0.90 | 0.28 | 0.29 | 0.00 | 4 |
| anli | 11 | 0.19 | 0.91 | 0.04 | 0.97 | 0.00 | 0 |
| surface_evolver_bench | 24 | 0.88 | 0.92 | 0.15 | 0.10 | 0.00 | 0 |
| aider_polyglot | 44 | 0.65 | 0.93 | 0.25 | 0.30 | 0.04 | 3 |
| otis_mock_aime | 211 | 0.46 | 0.94 | 0.21 | 1.61 | 0.13 | 11 |
| cybench | 19 | 0.58 | 0.95 | 0.22 | 0.10 | 0.04 | 1 |
| weirdml | 117 | 0.38 | 0.95 | 0.09 | 0.13 | 0.06 | 4 |
| ebr_bench | 41 | 0.73 | 0.95 | 0.19 | 0.11 | 0.02 | 0 |
| frontiermath_2025_02 | 66 | 0.40 | 0.95 | 0.15 | 0.18 | 0.02 | 2 |
| mmlu | 110 | 0.39 | 0.95 | 0.20 | 0.76 | 0.08 | 7 |
| arc_agi | 100 | 0.87 | 0.96 | 0.22 | 0.17 | 0.03 | 0 |
| furniture_assembly | 57 | 0.31 | 0.96 | 0.05 | 0.20 | 0.00 | 0 |
| metr_time_horizons | 33 | 0.47 | 0.97 | 0.09 | 0.05 | 0.09 | 2 |
| terminal_bench | 34 | 0.48 | 0.97 | 0.16 | 0.35 | 0.02 | 3 |
| simplebench | 103 | 0.35 | 0.97 | 0.08 | 0.05 | 0.00 | 2 |
| chess_puzzles | 115 | 0.60 | 0.97 | 0.16 | 0.24 | 0.02 | 0 |
| simpleqa_verified | 117 | 0.72 | 0.97 | 0.16 | 0.17 | 0.01 | 0 |
| bbh | 40 | 0.35 | 0.97 | 0.12 | 0.17 | 0.04 | 4 |
| math_level_5 | 81 | 0.31 | 0.98 | 0.36 | 0.39 | 0.02 | 8 |
| hle | 41 | 0.33 | 0.98 | 0.05 | 0.04 | 0.01 | 1 |
| mystery_game_puzzles | 105 | 0.43 | 0.98 | 0.08 | 0.18 | 0.01 | 1 |
| critpt_v2 | 59 | 0.44 | 0.98 | 0.15 | 0.16 | 0.01 | 1 |
| arc_ai2 | 75 | 0.50 | 0.99 | 0.27 | 2.23 | 0.01 | 1 |
| winogrande | 76 | 0.25 | 0.99 | 0.07 | 0.62 | 0.01 | 1 |
| gpqa_diamond | 218 | 0.44 | 1.00 | 0.17 | 0.27 | 0.10 | 12 |
| apex_agents | 69 | 0.51 | 1.00 | 0.07 | 0.05 | 0.00 | 1 |
| balrog | 30 | 0.41 | 1.00 | 0.07 | 0.17 | 0.01 | 1 |
| cadeval | 14 | 0.39 | 1.00 | 0.06 | 0.06 | 0.01 | 0 |
| cl_bench | 19 | 0.17 | 1.00 | 0.02 | 0.01 | 0.00 | 0 |
| cl_bench_life | 13 | 0.17 | 1.00 | 0.02 | 0.01 | 0.00 | 0 |
| deepresearch_bench | 23 | 0.06 | 1.00 | 0.01 | 0.01 | 0.00 | 0 |
| exploitbench | 8 | 0.34 | 1.00 | 0.04 | 0.01 | 0.00 | 0 |
| frontiercode | 42 | 0.45 | 1.00 | 0.05 | 0.07 | 0.00 | 0 |
| frontiermath_t1_3_v2 | 111 | 0.32 | 1.00 | 0.13 | 0.20 | 0.02 | 0 |
| frontiermath_tier4_2025_07 | 50 | 0.48 | 1.00 | 0.14 | 0.09 | 0.03 | 1 |
| frontierswe | 27 | 0.33 | 1.00 | 0.07 | 0.03 | 0.00 | 0 |
| gdpval | 10 | 0.41 | 1.00 | 0.05 | 0.03 | 0.01 | 0 |
| geobench | 43 | 0.24 | 1.00 | 0.04 | 0.04 | 0.00 | 0 |
| lambada | 24 | 0.22 | 1.00 | 0.07 | 0.31 | 0.01 | 1 |
| livebench | 38 | 0.38 | 1.00 | 0.12 | 0.22 | 0.03 | 2 |
| lmca | 135 | 0.17 | 1.00 | 0.04 | 0.21 | 0.02 | 7 |
| mazebench | 24 | 0.16 | 1.00 | 0.02 | 0.04 | 0.00 | 0 |
| openbookqa | 41 | 0.38 | 1.00 | 0.18 | 0.53 | 0.01 | 1 |
| osworld | 8 | 0.71 | 1.00 | 0.13 | 0.06 | 0.00 | 0 |
| osworld_2 | 9 | 0.25 | 1.00 | 0.03 | 0.01 | 0.00 | 0 |
| piqa | 54 | 0.16 | 1.00 | 0.05 | 0.48 | 0.01 | 3 |
| posttrainbench | 25 | 0.17 | 1.00 | 0.02 | 0.01 | 0.00 | 0 |
| remote_labor_index | 18 | 0.13 | 1.00 | 0.02 | 0.01 | 0.00 | 0 |
| spireclimb | 20 | 0.99 | 1.00 | 0.18 | 0.16 | 0.00 | 0 |
| swe_bench_verified | 31 | 0.21 | 1.00 | 0.03 | 0.08 | 0.00 | 0 |
| the_agent_company | 14 | 0.46 | 1.00 | 0.17 | 0.18 | 0.01 | 0 |
| triviaqa | 36 | 0.22 | 1.00 | 0.06 | 0.32 | 0.01 | 0 |
| vpct | 24 | 0.24 | 1.00 | 0.05 | 0.05 | 0.02 | 0 |
| weirdml_v3 | 27 | 0.24 | 1.00 | 0.05 | 0.02 | 0.00 | 0 |
