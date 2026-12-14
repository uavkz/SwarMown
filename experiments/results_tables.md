# Multi-Field Experiment Results (auto-generated)

Records used: exp_results.jsonl 640, exp_roadside.jsonl 120, exp_ga_exact.jsonl 88, exp_baselines.jsonl 176, exp_budget.jsonl 224, exp_sens.jsonl 480, exp_grid.jsonl 72, exp_real.jsonl 48 (1104 of the base model at the standard budget of 40 generations).
Skipped 0 unparsable lines and 32 repeated jobs.

## Table 1 — Joint GA vs Random Search (matched eval budget)

Where some final plans of a group lie beyond the hard day limit, the cost cell gives the median and, in brackets, the number of plans inside the limit, and a difference that involves such a group is taken between the medians and marked (med), followed by the number of plans of the compared group inside the limit: beyond the limit the penalty is exponential, so a mean is not informative.

| Campaign | N | GA best_fit | RS best_fit | GA improv. | p (MWU) | p (Holm) | GA cover | RS cover |
|---|---|---|---|---|---|---|---|---|
| C2close | 2 | 35.4 ± 0.1 | 37.4 ± 0.7 | +5.4% | 0.00016 | 0.0017 ** | 100% | 100% |
| C2far | 2 | 46.4 ± 0.1 | 48.4 ± 0.7 | +4.1% | 0.00016 | 0.0017 ** | 100% | 100% |
| C3big | 3 | 139.4 ± 2.1 | 161.4 ± 7.2 | +13.6% | 0.00016 | 0.0017 ** | 100% | 100% |
| C3line | 3 | 66.0 ± 0.3 | 68.7 ± 0.6 | +4.0% | 0.00016 | 0.0017 ** | 100% | 100% |
| C3tri | 3 | 69.8 ± 0.2 | 71.6 ± 0.2 | +2.5% | 0.00016 | 0.0017 ** | 100% | 100% |
| C5holes | 5 | 126.6 ± 1.4 | 142.5 ± 4.3 | +11.1% | 0.00016 | 0.0017 ** | 100% | 100% |
| C5mixed | 5 | 108.2 ± 0.8 | 115.4 ± 0.8 | +6.3% | 0.00016 | 0.0017 ** | 100% | 100% |
| C5size | 5 | 97.5 ± 0.6 | 104.6 ± 0.5 | +6.8% | 0.00016 | 0.0017 ** | 100% | 100% |
| C5varied | 5 | 80.6 ± 0.7 | 86.1 ± 0.6 | +6.4% | 0.00016 | 0.0017 ** | 100% | 100% |
| C10grid | 10 | 371.5 ± 4.3 | 549.4 [3/8] | +32.3% (med) | 0.00016 | 0.0017 ** | 100% | 100% |
| C15scatter | 15 | 337.8 ± 5.0 | 420.2 ± 6.2 | +19.6% | 0.00016 | 0.0017 ** | 100% | 100% |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within this table (family of 11 tests). Asterisks refer to the adjusted p.

## Table 2 — Ablation: cost increase when a dimension is not optimized

Each dimension frozen at a reasonable default. Positive Δ% = freezing hurts (the dimension matters). Where some final plans of a group lie beyond the hard day limit, the cost cell gives the median and, in brackets, the number of plans inside the limit, and a difference that involves such a group is taken between the medians and marked (med), followed by the number of plans of the compared group inside the limit: beyond the limit the penalty is exponential, so a mean is not informative.

| Campaign | full | Fixed visit order | Fixed flight direction | Fixed start corner | Fixed drone sequence (mid-class) |
|---|---|---|---|---|---|
| C3line | 66.0 (base) | -0.2% ns (p 0.51, Holm 1) | +4.6% ** (p 0.00016, Holm 0.005) | +0.1% ns (p 0.65, Holm 1) | +2.1% ** (p 0.00016, Holm 0.005) |
| C5mixed | 108.2 (base) | +0.4% ns (p 0.51, Holm 1) | +5.9% ** (p 0.00016, Holm 0.005) | +0.3% ns (p 0.72, Holm 1) | +2.4% ** (p 0.00016, Holm 0.005) |
| C5holes | 126.6 (base) | +1.1% ns (p 0.16, Holm 1) | +5.6% ** (p 0.00016, Holm 0.005) | +1.8% ns (p 0.007, Holm 0.1) | +7.0% ** (p 0.00016, Holm 0.005) |
| C10grid | 371.5 (base) | -2.6% * (p 0.00062, Holm 0.011) | +13.0% (med) [7/8] ** (p 0.00016, Holm 0.005) | -1.1% ns (p 0.13, Holm 1) | -1.3% ns (p 0.13, Holm 1) |
| C5varied | 80.6 (base) | -0.4% ns (p 0.16, Holm 1) | +6.8% ** (p 0.00016, Holm 0.005) | +0.2% ns (p 0.51, Holm 1) | +2.9% ** (p 0.00016, Holm 0.005) |
| C5size | 97.5 (base) | -1.0% ns (p 0.0047, Holm 0.075) | +3.8% ** (p 0.00016, Holm 0.005) | -0.6% ns (p 0.065, Holm 0.84) | +4.2% ** (p 0.00016, Holm 0.005) |
| C3big | 139.4 (base) | -0.7% ns (p 0.44, Holm 1) | +8.9% ** (p 0.00016, Holm 0.005) | +0.0% ns (p 0.88, Holm 1) | +96.6% ** (p 0.00016, Holm 0.005) |
| C15scatter | 337.8 (base) | -3.4% ** (p 0.00016, Holm 0.005) | +8.0% ** (p 0.00016, Holm 0.005) | -2.5% ns (p 0.038, Holm 0.53) | +0.7% ns (p 0.44, Holm 1) |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within this table (family of 32 tests). Asterisks refer to the adjusted p.

## Table 2b — Granularity: shared campaign-wide value vs per-field values

Dimension still optimized but shared across fields. Positive Δ% = per-field variation matters. Where some final plans of a group lie beyond the hard day limit, the cost cell gives the median and, in brackets, the number of plans inside the limit, and a difference that involves such a group is taken between the medians and marked (med), followed by the number of plans of the compared group inside the limit: beyond the limit the penalty is exponential, so a mean is not informative.

| Campaign | full | Shared flight direction | Shared start corner | Shared drone sequence |
|---|---|---|---|---|
| C5size | 97.5 (base) | +1.5% * (p 0.003, Holm 0.021) | -0.5% ns (p 0.23, Holm 0.94) | +0.4% ns (p 0.33, Holm 0.94) |
| C5holes | 126.6 (base) | +2.2% * (p 0.0019, Holm 0.015) | +0.0% ns (p 0.72, Holm 0.94) | +1.2% ns (p 0.23, Holm 0.94) |
| C10grid | 371.5 (base) | +2.2% ns (p 0.01, Holm 0.062) | -0.9% ns (p 0.1, Holm 0.52) | -4.6% ** (p 0.00016, Holm 0.0014) |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within this table (family of 9 tests). Asterisks refer to the adjusted p.

## Table 2c — Road-side control: road on the north side of every second field (*R roles)

Same parcels as the base campaigns, road side alternating; base rows (uniform south roads) shown for contrast. Probes the start-corner gene when road placement varies; fixed_dir_start freezes direction AND corner together (no 180-degree-rotation compensation channel). Where some final plans of a group lie beyond the hard day limit, the cost cell gives the median and, in brackets, the number of plans inside the limit, and a difference that involves such a group is taken between the medians and marked (med), followed by the number of plans of the compared group inside the limit: beyond the limit the penalty is exponential, so a mean is not informative.

| Campaign | full | Fixed start corner | Fixed flight direction | Fixed flight direction + start corner |
|---|---|---|---|---|
| C5mixed | 108.2 (base) | +0.3% ns (p 0.72, Holm 1) | +5.9% ** (p 0.00016, Holm 0.0028) | +7.4% ** (p 0.00016, Holm 0.0028) |
| C5mixedR | 109.4 (base) | -0.4% ns (p 0.51, Holm 1) | +5.7% ** (p 0.00016, Holm 0.0028) | +7.0% ** (p 0.00016, Holm 0.0028) |
| C5size | 97.5 (base) | -0.6% ns (p 0.065, Holm 0.39) | +3.8% ** (p 0.00016, Holm 0.0028) | +7.9% ** (p 0.00016, Holm 0.0028) |
| C5sizeR | 97.4 (base) | -0.4% ns (p 0.23, Holm 0.94) | +4.4% ** (p 0.00016, Holm 0.0028) | +7.9% ** (p 0.00016, Holm 0.0028) |
| C10grid | 371.5 (base) | -1.1% ns (p 0.13, Holm 0.65) | +13.0% (med) [7/8] ** (p 0.00016, Holm 0.0028) | +104.3% (med) [0/8] ** (p 0.00016, Holm 0.0028) |
| C10gridR | 376.0 (base) | +0.7% ns (p 0.33, Holm 0.98) | +15.8% (med) [5/8] ** (p 0.00016, Holm 0.0028) | +144.7% (med) [0/8] ** (p 0.00016, Holm 0.0028) |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within this table (family of 18 tests). Asterisks refer to the adjusted p.

## Table 3 — Scaling with number of fields (canonical GA: full, OX+inversion)

Total time is the campaign duration under the single-crew model; the next column is the duration of the same plans under the parallel-service formula (final.time_parallel).

| Campaign | N | best_fit | wall (s) | total time (h) | same plans, parallel service (h) | transit (h) | soft pen. % of cost | coverage | GA order-gap vs opt |
|---|---|---|---|---|---|---|---|---|---|
| C2close | 2 | 35.4 ± 0.1 | 6.0 | 2.24 | 2.24 | 0.01 | 0.0% | 100% | 0.0% |
| C2far | 2 | 46.4 ± 0.1 | 5.8 | 3.34 | 3.34 | 1.11 | 0.0% | 100% | 0.0% |
| C3big | 3 | 139.4 ± 2.1 | 27.6 | 7.83 | 7.50 | 0.21 | 0.2% | 100% | 2.4% |
| C3line | 3 | 66.0 ± 0.3 | 8.8 | 4.58 | 4.58 | 0.99 | 0.0% | 100% | 0.0% |
| C3tri | 3 | 69.8 ± 0.2 | 8.9 | 4.92 | 4.92 | 1.23 | 0.0% | 100% | 0.0% |
| C5holes | 5 | 126.6 ± 1.4 | 80.0 | 7.77 | 7.75 | 0.43 | 0.1% | 100% | 5.5% |
| C5mixed | 5 | 108.2 ± 0.8 | 15.1 | 7.39 | 7.39 | 1.33 | 0.0% | 100% | 1.1% |
| C5size | 5 | 97.5 ± 0.6 | 15.1 | 5.76 | 5.76 | 0.38 | 0.0% | 100% | 6.9% |
| C5varied | 5 | 80.6 ± 0.7 | 13.2 | 5.05 | 5.05 | 0.32 | 0.0% | 100% | 2.0% |
| C10grid | 10 | 371.5 ± 4.3 | 30.5 | 13.04 | 13.04 | 0.77 | 45.7% | 100% | 43.8% |
| C15scatter | 15 | 337.8 ± 5.0 | 25.5 | 12.07 | 12.07 | 1.93 | 40.4% | 100% | 37.4% |

## Table 4 — Truck-speed sensitivity (full GA, OX+inversion)

Where some final plans of a group lie beyond the hard day limit, the cost cell gives the median and, in brackets, the number of plans inside the limit, and a difference that involves such a group is taken between the medians and marked (med), followed by the number of plans of the compared group inside the limit: beyond the limit the penalty is exponential, so a mean is not informative.

| Campaign | truck km/h | best_fit | transit (h) | GA order-gap vs opt |
|---|---|---|---|---|
| C5mixed | 20 | 140.5 ± 1.6 | 2.66 | 0.7% |
| C5mixed | 40 | 108.2 ± 0.8 | 1.33 | 1.1% |
| C5mixed | 60 | 103.7 ± 0.6 | 0.90 | 2.2% |
| C5mixed | 80 | 101.3 ± 0.7 | 0.70 | 5.4% |
| C10grid | 20 | 423.8 [7/8] | 1.32 | 23.2% |
| C10grid | 40 | 371.5 ± 4.3 | 0.77 | 43.8% |
| C10grid | 60 | 353.0 ± 2.8 | 0.52 | 46.8% |
| C10grid | 80 | 345.5 ± 4.2 | 0.39 | 46.5% |

## Table 5 — Ordering operators: joint cost (C10grid) vs TSP-subproblem gap

Joint-cost column: n=8 seeds for ox_inversion (canonical) and rk, n=3 for the other operator pairs (robustness check only); TSP gaps are 30 repetitions each at 2000 tour evaluations, the budget of one joint run. C5* = mean over C5mixed, C5holes, C5size.

| Operator | C10grid joint best_fit | C10grid TSP gap% | C15 TSP gap% | C5* TSP gap% |
|---|---|---|---|---|
| ox_swap | 365.1 ± 0.8 (n=3) | 13.25% | 21.47% | 1.13% |
| ox_insert | 368.5 ± 6.5 (n=3) | 10.21% | 21.54% | 0.34% |
| ox_inversion | 371.5 ± 4.3 (n=8) | 5.86% | 12.83% | 1.66% |
| pmx_swap | 371.3 ± 5.9 (n=3) | 14.34% | 24.33% | 1.50% |
| pmx_insert | 370.3 ± 1.9 (n=3) | 8.61% | 20.09% | 0.22% |
| pmx_inversion | 368.0 ± 0.3 (n=3) | 9.54% | 14.67% | 1.66% |
| cx_swap | 374.4 ± 6.1 (n=3) | 16.68% | 26.31% | 2.99% |
| cx_insert | 375.7 ± 0.3 (n=3) | 10.32% | 30.29% | 0.48% |
| cx_inversion | 366.9 ± 4.6 (n=3) | 9.03% | 21.38% | 2.37% |
| rk | 370.9 ± 6.2 (n=8) | 14.57% | 24.60% | 0.28% |
| nearest-neighbour (constructive) | — | 19.33% | 10.20% | — |

## Table 5b — Order encoding on the joint problem: permutation (OX+inversion) vs random keys

| Campaign | N | perm best_fit | rk best_fit | Δ | p (MWU) | p (Holm) | perm order-gap | rk order-gap |
|---|---|---|---|---|---|---|---|---|
| C10grid | 10 | 371.5 ± 4.3 | 370.9 ± 6.2 | -0.2% | 0.72 | 1 ns | 43.8% | 40.3% |
| C15scatter | 15 | 337.8 ± 5.0 | 336.7 ± 6.4 | -0.3% | 0.65 | 1 ns | 37.4% | 38.4% |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within this table (family of 2 tests). Asterisks refer to the adjusted p.

## Table 6 — Field-ordering: heuristics vs exact optimum (transit hours)

The optimum is exact: Held-Karp up to N = 15, a mixed-integer program beyond (solver column). The worst tour is computed only where Held-Karp applies.

| Campaign | N | optimal | solver | nearest-nbr (gap) | default (gap) | worst |
|---|---|---|---|---|---|---|
| C2close | 2 | 0.010 | held-karp | 0.010 (0%) | 0.010 (0%) | 0.060 |
| C2far | 2 | 1.114 | held-karp | 1.114 (0%) | 1.114 (0%) | 1.163 |
| C3big | 3 | 0.209 | held-karp | 0.209 (0%) | 0.209 (0%) | 0.353 |
| C3line | 3 | 0.989 | held-karp | 0.989 (0%) | 0.989 (0%) | 2.038 |
| C3tri | 3 | 1.225 | held-karp | 1.235 (1%) | 1.235 (1%) | 1.285 |
| C5holes | 5 | 0.410 | held-karp | 0.410 (0%) | 0.492 (20%) | 0.968 |
| C5mixed | 5 | 1.321 | held-karp | 1.394 (6%) | 1.397 (6%) | 2.847 |
| C5mixedR | 5 | 1.410 | held-karp | 1.416 (0%) | 1.445 (2%) | 2.837 |
| C5size | 5 | 0.357 | held-karp | 0.357 (0%) | 0.360 (1%) | 0.690 |
| C5sizeR | 5 | 0.381 | held-karp | 0.381 (0%) | 0.392 (3%) | 0.694 |
| C5varied | 5 | 0.310 | held-karp | 0.340 (10%) | 0.350 (13%) | 0.583 |
| C10grid | 10 | 0.535 | held-karp | 0.638 (19%) | 0.618 (16%) | 1.842 |
| C10gridR | 10 | 0.661 | held-karp | 0.821 (24%) | 0.775 (17%) | 1.876 |
| R12real | 12 | 1.577 | held-karp | 1.775 (13%) | 2.440 (55%) | 4.194 |
| C15scatter | 15 | 1.403 | held-karp | 1.546 (10%) | 1.892 (35%) | 4.724 |
| C20scatter | 20 | 2.240 | milp | 2.382 (6%) | 6.057 (170%) | — |
| C30scatter | 30 | 3.643 | milp | 4.025 (10%) | 10.588 (191%) | — |

## Table 7 — NN-fixed hybrid vs plain joint GA (full, OX+inversion, matched budget)

The hybrid freezes the order gene at the nearest-neighbour tour and spends the whole (identical) evaluation budget on the per-field coverage parameters.

| Campaign | N | GA best_fit | NN-GA best_fit | Δ cost | p (MWU) | p (Holm) | GA order-gap | NN-GA order-gap |
|---|---|---|---|---|---|---|---|---|
| C5mixed | 5 | 108.2 ± 0.8 | 108.4 ± 0.5 | +0.2% | 0.72 | 1 ns | 1.1% | 5.5% |
| C5holes | 5 | 126.6 ± 1.4 | 126.5 ± 1.4 | -0.1% | 0.72 | 1 ns | 5.5% | 0.0% |
| C10grid | 10 | 371.5 ± 4.3 | 362.4 ± 2.9 | -2.5% | 0.0019 | 0.0093 ** | 43.8% | 19.3% |
| C5varied | 5 | 80.6 ± 0.7 | 80.4 ± 0.3 | -0.3% | 0.44 | 1 ns | 2.0% | 9.5% |
| C5size | 5 | 97.5 ± 0.6 | 96.7 ± 0.5 | -0.8% | 0.038 | 0.15 ns | 6.9% | 0.0% |
| C15scatter | 15 | 337.8 ± 5.0 | 307.7 ± 1.8 | -8.9% | 0.00016 | 0.00093 *** | 37.4% | 10.2% |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within this table (family of 6 tests). Asterisks refer to the adjusted p.

## Table 7b — Two-stage planner: exact stage-one tour vs nearest-neighbour tour

Both variants freeze the order gene (exact tour vs NN tour) and spend the identical evaluation budget on the per-field coverage parameters; the NN variant was run on the six campaigns of Table 7. Δ vs joint GA compares the exact variant with the plain joint GA (tested in Table 10).

| Campaign | N | NN two-stage | Exact two-stage | Δ vs NN | p (MWU) | p (Holm) | Δ vs joint GA | exact duration (h) |
|---|---|---|---|---|---|---|---|---|
| C2close | 2 | — | 35.4 ± 0.1 | — | — | — | -0.0% | 2.24 |
| C2far | 2 | — | 46.4 ± 0.1 | — | — | — | +0.0% | 3.34 |
| C3big | 3 | — | 138.4 ± 0.8 | — | — | — | -0.8% | 7.75 |
| C3line | 3 | — | 66.0 ± 0.2 | — | — | — | -0.0% | 4.58 |
| C3tri | 3 | — | 69.6 ± 0.2 | — | — | — | -0.3% | 4.91 |
| C5holes | 5 | 126.5 ± 1.4 | 126.1 ± 0.9 | -0.3% | 0.44 | 0.88 ns | -0.4% | 7.50 |
| C5mixed | 5 | 108.4 ± 0.5 | 107.6 ± 0.6 | -0.8% | 0.015 | 0.059 ns | -0.5% | 7.36 |
| C5size | 5 | 96.7 ± 0.5 | 96.4 ± 0.4 | -0.3% | 0.57 | 0.88 ns | -1.1% | 5.68 |
| C5varied | 5 | 80.4 ± 0.3 | 80.0 ± 0.5 | -0.4% | 0.16 | 0.48 ns | -0.7% | 5.02 |
| C10grid | 10 | 362.4 ± 2.9 | 354.1 ± 2.3 | -2.3% | 0.00031 | 0.0019 ** | -4.7% | 12.73 |
| C15scatter | 15 | 307.7 ± 1.8 | 300.7 ± 2.8 | -2.3% | 0.00062 | 0.0031 ** | -11.0% | 11.39 |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within this table (family of 6 tests). Asterisks refer to the adjusted p.

## Table 8 — Fleet composition of the best plans (canonical GA, mean over seeds)

Share of flights performed by each airframe; |D| = distinct airframes used.

| Campaign | N | |D| | Scout (Mini-class) | Light (Phantom-class) | Mid (Mavic-class) | Long (Evo-class) | Heavy (M300-class) |
|---|---|---|---|---|---|---|---|
| C2close | 2 | 1.0 | 0% | 100% | 0% | 0% | 0% |
| C2far | 2 | 1.0 | 0% | 100% | 0% | 0% | 0% |
| C3big | 3 | 3.9 | 22% | 36% | 23% | 20% | 0% |
| C3line | 3 | 1.0 | 0% | 100% | 0% | 0% | 0% |
| C3tri | 3 | 1.0 | 0% | 100% | 0% | 0% | 0% |
| C5holes | 5 | 2.8 | 19% | 61% | 14% | 6% | 0% |
| C5mixed | 5 | 1.5 | 0% | 88% | 12% | 0% | 0% |
| C5size | 5 | 2.4 | 33% | 58% | 8% | 0% | 0% |
| C5varied | 5 | 1.4 | 8% | 90% | 2% | 0% | 0% |
| C10grid | 10 | 3.1 | 12% | 55% | 30% | 2% | 0% |
| C15scatter | 15 | 3.5 | 29% | 49% | 17% | 5% | 0% |

## Table 9 — Cost decomposition of the best plans (canonical GA, mean over seeds)

Cost = wear W (drone price) + crew S (salary) + overtime penalty P, in $; launches, transit and campaign duration of the same plans.

| Campaign | N | Wear W | Crew S | Penalty P | Crew share | Launches | Transit (h) | Duration (h) |
|---|---|---|---|---|---|---|---|---|
| C2close | 2 | 7.0 | 28.4 | 0.0 | 80% | 2.0 | 0.01 | 2.2 |
| C2far | 2 | 7.0 | 39.4 | 0.0 | 85% | 2.0 | 1.11 | 3.3 |
| C3big | 3 | 42.0 | 97.1 | 0.3 | 70% | 6.2 | 0.21 | 7.8 |
| C3line | 3 | 11.2 | 54.8 | 0.0 | 83% | 3.0 | 0.99 | 4.6 |
| C3tri | 3 | 11.6 | 58.2 | 0.0 | 83% | 3.0 | 1.23 | 4.9 |
| C5holes | 5 | 29.6 | 96.9 | 0.2 | 76% | 6.4 | 0.43 | 7.8 |
| C5mixed | 5 | 19.3 | 88.9 | 0.0 | 82% | 5.0 | 1.33 | 7.4 |
| C5size | 5 | 21.9 | 75.6 | 0.0 | 78% | 6.0 | 0.38 | 5.8 |
| C5varied | 5 | 15.1 | 65.5 | 0.0 | 81% | 5.0 | 0.32 | 5.1 |
| C10grid | 10 | 41.5 | 160.4 | 169.6 | 43% | 10.0 | 0.77 | 13.0 |
| C15scatter | 15 | 35.7 | 165.7 | 136.5 | 49% | 15.0 | 1.93 | 12.1 |

## Table 10 — Methods at the standard budget of 2000 evaluations (mean ± SD over seeds, $)

Random search, simulated annealing and the joint GA optimize the whole plan; the two-stage planner fixes the exact tour and runs one GA over the remaining genes; the decomposed planner fixes the exact tour and evolves one subpopulation per field. Where some final plans of a group lie beyond the hard day limit, the cost cell gives the median and, in brackets, the number of plans inside the limit, and a difference that involves such a group is taken between the medians and marked (med), followed by the number of plans of the compared group inside the limit: beyond the limit the penalty is exponential, so a mean is not informative.

| Campaign | N | random search | simulated annealing | joint GA | two-stage (exact tour) | decomposed |
|---|---|---|---|---|---|---|
| C2close | 2 | 37.4 ± 0.7 | 35.2 ± 0.1 | 35.4 ± 0.1 | 35.4 ± 0.1 | 35.2 ± 0.1 |
| C2far | 2 | 48.4 ± 0.7 | 46.3 ± 0.1 | 46.4 ± 0.1 | 46.4 ± 0.1 | 46.2 ± 0.1 |
| C3big | 3 | 161.4 ± 7.2 | 137.4 ± 0.4 | 139.4 ± 2.1 | 138.4 ± 0.8 | 136.6 ± 0.9 |
| C3line | 3 | 68.7 ± 0.6 | 65.7 ± 0.2 | 66.0 ± 0.3 | 66.0 ± 0.2 | 65.5 ± 0.1 |
| C3tri | 3 | 71.6 ± 0.2 | 69.4 ± 0.3 | 69.8 ± 0.2 | 69.6 ± 0.2 | 69.2 ± 0.1 |
| C5holes | 5 | 142.5 ± 4.3 | 125.4 ± 1.0 | 126.6 ± 1.4 | 126.1 ± 0.9 | 121.8 ± 0.5 |
| C5mixed | 5 | 115.4 ± 0.8 | 107.0 ± 0.4 | 108.2 ± 0.8 | 107.6 ± 0.6 | 105.5 ± 0.4 |
| C5size | 5 | 104.6 ± 0.5 | 95.7 ± 0.4 | 97.5 ± 0.6 | 96.4 ± 0.4 | 94.9 ± 0.3 |
| C5varied | 5 | 86.1 ± 0.6 | 78.9 ± 0.3 | 80.6 ± 0.7 | 80.0 ± 0.5 | 78.0 ± 0.1 |
| C10grid | 10 | 549.4 [3/8] | 346.4 ± 3.7 | 371.5 ± 4.3 | 354.1 ± 2.3 | 329.3 ± 0.6 |
| C15scatter | 15 | 420.2 ± 6.2 | 307.6 ± 5.7 | 337.8 ± 5.0 | 300.7 ± 2.8 | 270.2 ± 0.5 |

## Table 10b — Methods: cost difference to the joint GA and tests

| Campaign | SA Δ vs GA | p | p (Holm) | two-stage Δ vs GA | p | p (Holm) | decomposed Δ vs GA | p | p (Holm) | decomposed Δ vs two-stage | p | p (Holm) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C2close | -0.5% | 0.021 | 0.21 ns | -0.0% | 0.96 | 1 ns | -0.6% | 0.003 | 0.053 ns | -0.6% | 0.01 | 0.16 ns |
| C2far | -0.3% | 0.0047 | 0.079 ns | +0.0% | 0.8 | 1 ns | -0.5% | 0.00062 | 0.016 * | -0.5% | 0.0019 | 0.037 * |
| C3big | -1.5% | 0.01 | 0.16 ns | -0.8% | 0.33 | 1 ns | -2.0% | 0.0047 | 0.079 ns | -1.2% | 0.0019 | 0.037 * |
| C3line | -0.5% | 0.015 | 0.18 ns | -0.0% | 0.88 | 1 ns | -0.8% | 0.00062 | 0.016 * | -0.8% | 0.00016 | 0.0068 ** |
| C3tri | -0.5% | 0.015 | 0.18 ns | -0.3% | 0.19 | 1 ns | -0.9% | 0.00016 | 0.0068 ** | -0.6% | 0.00062 | 0.016 * |
| C5holes | -1.0% | 0.13 | 1 ns | -0.4% | 0.38 | 1 ns | -3.9% | 0.00016 | 0.0068 ** | -3.4% | 0.00016 | 0.0068 ** |
| C5mixed | -1.0% | 0.01 | 0.16 ns | -0.5% | 0.19 | 1 ns | -2.5% | 0.00016 | 0.0068 ** | -2.0% | 0.00062 | 0.016 * |
| C5size | -1.9% | 0.00016 | 0.0068 ** | -1.1% | 0.0011 | 0.023 * | -2.6% | 0.00016 | 0.0068 ** | -1.6% | 0.00016 | 0.0068 ** |
| C5varied | -2.1% | 0.00016 | 0.0068 ** | -0.7% | 0.1 | 0.94 ns | -3.3% | 0.00016 | 0.0068 ** | -2.6% | 0.00016 | 0.0068 ** |
| C10grid | -6.7% | 0.00016 | 0.0068 ** | -4.7% | 0.00016 | 0.0068 ** | -11.4% | 0.00016 | 0.0068 ** | -7.0% | 0.00016 | 0.0068 ** |
| C15scatter | -9.0% | 0.00016 | 0.0068 ** | -11.0% | 0.00016 | 0.0068 ** | -20.0% | 0.00016 | 0.0068 ** | -10.2% | 0.00016 | 0.0068 ** |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within this table (family of 44 tests). Asterisks refer to the adjusted p.

## Table 10c — Methods: mean campaign duration of the best plans (h)

| Campaign | N | random search | simulated annealing | joint GA | two-stage (exact tour) | decomposed |
|---|---|---|---|---|---|---|
| C2close | 2 | 2.38 | 2.22 | 2.24 | 2.24 | 2.22 |
| C2far | 2 | 3.48 | 3.33 | 3.34 | 3.34 | 3.32 |
| C3big | 3 | 8.52 | 7.86 | 7.83 | 7.75 | 7.76 |
| C3line | 3 | 4.76 | 4.55 | 4.58 | 4.58 | 4.53 |
| C3tri | 3 | 5.04 | 4.89 | 4.92 | 4.91 | 4.87 |
| C5holes | 5 | 7.97 | 7.61 | 7.77 | 7.50 | 7.66 |
| C5mixed | 5 | 7.87 | 7.33 | 7.39 | 7.36 | 7.20 |
| C5size | 5 | 6.42 | 5.62 | 5.76 | 5.68 | 5.56 |
| C5varied | 5 | 5.41 | 4.94 | 5.05 | 5.02 | 4.86 |
| C10grid | 10 | 14.04 | 12.66 | 13.04 | 12.73 | 12.35 |
| C15scatter | 15 | 13.40 | 11.61 | 12.07 | 11.39 | 10.85 |

## Table 11 — Budget and scale study: cost after 1000 to 8000 evaluations (mean ± SD over seeds, $)

Joint GA, two-stage and decomposed planner: best-so-far cost of runs of 8000 evaluations (the runs have no budget-dependent parameter, so the curve gives the result at every smaller budget). Simulated annealing: a separate run per budget, because its cooling schedule spans the budget. Random search: 2000 evaluations. C30scatter is planned over a two-day horizon (limits in Table 11c). Where not every seed has found a plan inside the hard day limit, the cell gives the median and, in brackets, the number of seeds inside the limit: beyond the limit the penalty is exponential, so the mean is not informative.

| Campaign | N | Method | 1000 | 2000 | 4000 | 8000 |
|---|---|---|---|---|---|---|
| C10grid | 10 | random search | — | 549.4 [3/8] | — | — |
| C10grid | 10 | simulated annealing | 362.9 ± 6.0 | 346.4 ± 3.7 | 340.3 ± 3.1 | 334.2 ± 1.8 |
| C10grid | 10 | joint GA | 392.7 ± 4.1 | 371.5 ± 4.3 | 358.6 ± 4.6 | 348.0 ± 4.8 |
| C10grid | 10 | two-stage (exact tour) | 366.2 ± 2.1 | 354.1 ± 2.3 | 345.3 ± 3.1 | 339.0 ± 2.1 |
| C10grid | 10 | decomposed | 331.6 ± 1.2 | 329.3 ± 0.6 | 328.2 ± 0.3 | 327.8 ± 0.3 |
| C15scatter | 15 | random search | — | 420.2 ± 6.2 | — | — |
| C15scatter | 15 | simulated annealing | 328.0 ± 9.5 | 307.6 ± 5.7 | 291.0 ± 6.2 | 284.6 ± 2.9 |
| C15scatter | 15 | joint GA | 371.1 ± 7.5 | 337.8 ± 5.0 | 317.0 ± 6.3 | 300.8 ± 5.3 |
| C15scatter | 15 | two-stage (exact tour) | 313.1 ± 3.1 | 300.7 ± 2.8 | 291.0 ± 2.7 | 284.8 ± 1.2 |
| C15scatter | 15 | decomposed | 272.2 ± 1.1 | 270.2 ± 0.5 | 269.1 ± 0.2 | 268.7 ± 0.2 |
| C20scatter | 20 | random search | — | 4.9e11 [0/8] | — | — |
| C20scatter | 20 | simulated annealing | 1.3e6 [0/8] | 120,119 [1/8] | 628.8 [4/8] | 444.5 ± 11.1 |
| C20scatter | 20 | joint GA | 3.3e7 [0/8] | 116,023 [0/8] | 687.6 [0/8] | 454.8 ± 6.7 |
| C20scatter | 20 | two-stage (exact tour) | 455.9 ± 6.5 | 433.6 ± 2.1 | 420.7 ± 2.3 | 408.7 ± 2.4 |
| C20scatter | 20 | decomposed | 391.4 ± 1.7 | 388.3 ± 1.5 | 386.5 ± 0.4 | 385.6 ± 0.4 |
| C30scatter | 30 | random search | — | 698.7 ± 12.0 | — | — |
| C30scatter | 30 | simulated annealing | 620.3 ± 23.7 | 548.5 ± 19.1 | 484.8 ± 17.9 | 445.9 ± 18.9 |
| C30scatter | 30 | joint GA | 585.3 ± 11.9 | 503.3 ± 20.3 | 445.4 ± 13.1 | 400.4 ± 10.3 |
| C30scatter | 30 | two-stage (exact tour) | 366.8 ± 4.2 | 351.2 ± 3.2 | 339.1 ± 1.3 | 331.1 ± 1.5 |
| C30scatter | 30 | decomposed | 310.7 ± 0.2 | 309.3 ± 0.1 | 308.5 ± 0.1 | 308.1 ± 0.1 |

## Table 11b — Budget and scale study: two-stage and decomposed planner versus the joint GA

Δ is the difference of the means; where one of the two methods has seeds beyond the hard day limit it is the difference of the medians and is marked (med).

| Campaign | Evaluations | joint GA | two-stage Δ vs GA | p | p (Holm) | decomposed Δ vs GA | p | p (Holm) |
|---|---|---|---|---|---|---|---|---|
| C10grid | 1000 | 392.7 ± 4.1 | -6.8% | 0.00016 | 0.005 ** | -15.6% | 0.00016 | 0.005 ** |
| C10grid | 2000 | 371.5 ± 4.3 | -4.7% | 0.00016 | 0.005 ** | -11.4% | 0.00016 | 0.005 ** |
| C10grid | 4000 | 358.6 ± 4.6 | -3.7% | 0.00062 | 0.005 ** | -8.5% | 0.00016 | 0.005 ** |
| C10grid | 8000 | 348.0 ± 4.8 | -2.6% | 0.00062 | 0.005 ** | -5.8% | 0.00016 | 0.005 ** |
| C15scatter | 1000 | 371.1 ± 7.5 | -15.6% | 0.00016 | 0.005 ** | -26.7% | 0.00016 | 0.005 ** |
| C15scatter | 2000 | 337.8 ± 5.0 | -11.0% | 0.00016 | 0.005 ** | -20.0% | 0.00016 | 0.005 ** |
| C15scatter | 4000 | 317.0 ± 6.3 | -8.2% | 0.00016 | 0.005 ** | -15.1% | 0.00016 | 0.005 ** |
| C15scatter | 8000 | 300.8 ± 5.3 | -5.3% | 0.00016 | 0.005 ** | -10.7% | 0.00016 | 0.005 ** |
| C20scatter | 1000 | 3.3e7 [0/8] | -100.0% (med) | 0.00016 | 0.005 ** | -100.0% (med) | 0.00016 | 0.005 ** |
| C20scatter | 2000 | 116,023 [0/8] | -99.6% (med) | 0.00016 | 0.005 ** | -99.7% (med) | 0.00016 | 0.005 ** |
| C20scatter | 4000 | 687.6 [0/8] | -38.8% (med) | 0.00016 | 0.005 ** | -43.8% (med) | 0.00016 | 0.005 ** |
| C20scatter | 8000 | 454.8 ± 6.7 | -10.1% | 0.00016 | 0.005 ** | -15.2% | 0.00016 | 0.005 ** |
| C30scatter | 1000 | 585.3 ± 11.9 | -37.3% | 0.00016 | 0.005 ** | -46.9% | 0.00016 | 0.005 ** |
| C30scatter | 2000 | 503.3 ± 20.3 | -30.2% | 0.00016 | 0.005 ** | -38.6% | 0.00016 | 0.005 ** |
| C30scatter | 4000 | 445.4 ± 13.1 | -23.9% | 0.00016 | 0.005 ** | -30.7% | 0.00016 | 0.005 ** |
| C30scatter | 8000 | 400.4 ± 10.3 | -17.3% | 0.00016 | 0.005 ** | -23.0% | 0.00016 | 0.005 ** |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within this table (family of 32 tests). Asterisks refer to the adjusted p.

## Table 11c — Budget and scale study: visit order of the joint GA and budget equivalence

Order gap: excess transit of the joint-GA tour over the optimal tour (at 2000 evaluations from the main matrix, where the campaign is part of it). Last column: evaluations the joint GA needs until its mean best-so-far cost reaches the mean cost that the decomposed planner has after 1000 evaluations.

| Campaign | N | day limits soft/hard (h) | optimal transit (h) | joint GA order gap at 2000 | joint GA order gap at 8000 | joint GA evaluations to reach decomposed at 1000 |
|---|---|---|---|---|---|---|
| C10grid | 10 | 8/14 | 0.535 | 43.8% | 21.6% | not within 8000 |
| C15scatter | 15 | 8/14 | 1.403 | 37.4% | 17.5% | not within 8000 |
| C20scatter | 20 | 8/14 | 2.240 | — | 25.2% | not within 8000 |
| C30scatter | 30 | 16/28 | 3.643 | — | 43.0% | not within 8000 |

## Table 12 — Sensitivity to the cost and time parameters: C3-big, value of the drone sequence

Every variant changes one parameter of the model and re-runs the optimization (8 seeds). Fixed drone sequence: one mid-class drone on every field instead of an optimized sequence. Distinct models, heavy-class share and duration refer to the best plans of the full GA. Where some final plans of a group lie beyond the hard day limit, the cost cell gives the median and, in brackets, the number of plans inside the limit, and a difference that involves such a group is taken between the medians and marked (med), followed by the number of plans of the compared group inside the limit: beyond the limit the penalty is exponential, so a mean is not informative.

| Variant | full GA cost | fixed drone sequence Δ vs full | p | p (Holm) | distinct models | heavy-class share of flights | duration (h) |
|---|---|---|---|---|---|---|---|
| Base model | 139.4 ± 2.1 | +96.6% | 0.00016 | 0.0061 ** | 3.9 | 0% | 7.83 |
| Crew rate 5 $/h | 98.8 ± 0.8 | +76.3% | 0.00016 | 0.0061 ** | 3.9 | 0% | 7.95 |
| Crew rate 20 $/h | 219.0 ± 4.3 | +114.4% | 0.00016 | 0.0061 ** | 3.6 | 2% | 7.84 |
| Launch cost 1.5 $ | 128.9 ± 1.3 | +103.9% | 0.00016 | 0.0061 ** | 3.9 | 0% | 7.70 |
| Launch cost 6 $ | 158.4 ± 2.6 | +86.1% | 0.00016 | 0.0061 ** | 3.9 | 4% | 7.83 |
| Wear rates x0.5 | 118.5 ± 1.1 | +105.8% | 0.00016 | 0.0061 ** | 3.8 | 6% | 7.80 |
| Wear rates x2 | 181.7 ± 4.3 | +83.7% | 0.00016 | 0.0061 ** | 3.8 | 0% | 7.82 |
| Setup time 7.5 min | 129.8 ± 1.4 | +93.5% | 0.00016 | 0.0061 ** | 3.6 | 0% | 7.00 |
| Setup time 30 min | 173.6 ± 4.3 | +83.7% | 0.00016 | 0.0061 ** | 4.0 | 2% | 8.92 |
| Truck cost 0.25 $/km | 145.3 ± 2.7 | +92.2% | 0.00016 | 0.0061 ** | 3.9 | 4% | 7.90 |
| Soft day limit 6 h | 169.2 ± 5.5 | +69.5% | 0.00016 | 0.0061 ** | 3.9 | 0% | 7.70 |
| Soft day limit 10 h | 138.4 ± 1.0 | +75.3% | 0.00016 | 0.0061 ** | 3.2 | 2% | 8.33 |
| Parallel service (no crew constraint) | 129.9 ± 2.8 | +111.2% | 0.00016 | 0.0061 ** | 3.5 | 0% | 6.86 |

## Table 12b — Sensitivity to the cost and time parameters: C10-grid, ranking of the planners

| Variant | joint GA cost | two-stage (exact tour) Δ vs GA | p | p (Holm) | decomposed Δ vs GA | p | p (Holm) | joint GA duration (h) | two-stage duration (h) | decomposed duration (h) |
|---|---|---|---|---|---|---|---|---|---|---|
| Base model | 371.5 ± 4.3 | -4.7% | 0.00016 | 0.0061 ** | -11.4% | 0.00016 | 0.0061 ** | 13.04 | 12.73 | 12.35 |
| Crew rate 5 $/h | 248.9 ± 3.9 | -3.3% | 0.00031 | 0.0061 ** | -10.6% | 0.00016 | 0.0061 ** | 12.98 | 12.75 | 12.35 |
| Crew rate 20 $/h | 612.4 ± 8.3 | -4.7% | 0.00016 | 0.0061 ** | -11.4% | 0.00016 | 0.0061 ** | 13.01 | 12.73 | 12.35 |
| Launch cost 1.5 $ | 344.1 ± 6.2 | -4.1% | 0.00016 | 0.0061 ** | -11.9% | 0.00016 | 0.0061 ** | 13.06 | 12.81 | 12.35 |
| Launch cost 6 $ | 424.7 ± 8.5 | -3.4% | 0.0019 | 0.0061 ** | -10.3% | 0.00016 | 0.0061 ** | 12.98 | 12.74 | 12.35 |
| Wear rates x0.5 | 330.2 ± 5.0 | -3.2% | 0.003 | 0.0061 ** | -10.0% | 0.00016 | 0.0061 ** | 12.96 | 12.75 | 12.35 |
| Wear rates x2 | 442.9 ± 8.4 | -3.8% | 0.00062 | 0.0061 ** | -11.2% | 0.00016 | 0.0061 ** | 12.98 | 12.78 | 12.35 |
| Setup time 7.5 min | 306.8 ± 5.3 | -4.3% | 0.00016 | 0.0061 ** | -11.8% | 0.00016 | 0.0061 ** | 11.75 | 11.51 | 11.10 |
| Setup time 30 min | 6.6e6 [0/8] | -82.4% (med) [0/8] | 0.00016 | 0.0061 ** | -98.8% (med) [0/8] | 0.00016 | 0.0061 ** | 15.46 | 15.22 | 14.85 |
| Truck cost 0.25 $/km | 386.6 ± 8.0 | -3.5% | 0.00062 | 0.0061 ** | -11.0% | 0.00016 | 0.0061 ** | 12.95 | 12.77 | 12.35 |
| Soft day limit 6 h | 376.7 ± 2.3 | -3.0% | 0.00016 | 0.0061 ** | -9.0% | 0.00016 | 0.0061 ** | 12.94 | 12.75 | 12.37 |
| Soft day limit 10 h | 353.2 ± 9.8 | -4.8% | 0.0047 | 0.0061 ** | -14.1% | 0.00016 | 0.0061 ** | 12.97 | 12.75 | 12.36 |
| Parallel service (no crew constraint) | 369.8 ± 5.1 | -3.9% | 0.00016 | 0.0061 ** | -11.0% | 0.00016 | 0.0061 ** | 13.01 | 12.75 | 12.35 |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within Tables 12 and 12b together (family of 39 tests). Asterisks refer to the adjusted p.

## Table 13 — Crew model: single-crew schedule versus parallel service for the same plans

Duration of the best plans under the single-crew model that the optimization uses (final.time) and of the same plans re-timed with the parallel-service formula (final.time_parallel: longest per-drone sum of flight and setup times plus all driving along the field road). Difference = single crew minus parallel service; it is negative where the truck drives along the road while the drones fly, which the parallel-service formula does not credit.

| Campaign | N | Planner | duration, single crew (h) | same plans, parallel service (h) | difference (h) | difference (%) | in-field driving (h) |
|---|---|---|---|---|---|---|---|
| C2close | 2 | joint GA | 2.24 | 2.24 | +0.00 | +0.0% | 0.05 |
| C2close | 2 | decomposed | 2.22 | 2.22 | +0.00 | +0.0% | 0.05 |
| C2far | 2 | joint GA | 3.34 | 3.34 | +0.00 | +0.0% | 0.05 |
| C2far | 2 | decomposed | 3.32 | 3.32 | +0.00 | +0.0% | 0.05 |
| C3big | 3 | joint GA | 7.83 | 7.50 | +0.33 | +4.4% | 0.19 |
| C3big | 3 | decomposed | 7.76 | 7.62 | +0.15 | +1.9% | 0.19 |
| C3line | 3 | joint GA | 4.58 | 4.58 | +0.00 | +0.0% | 0.09 |
| C3line | 3 | decomposed | 4.53 | 4.53 | +0.00 | +0.0% | 0.09 |
| C3tri | 3 | joint GA | 4.92 | 4.92 | +0.00 | +0.0% | 0.09 |
| C3tri | 3 | decomposed | 4.87 | 4.87 | +0.00 | +0.0% | 0.09 |
| C5holes | 5 | joint GA | 7.77 | 7.75 | +0.02 | +0.3% | 0.20 |
| C5holes | 5 | decomposed | 7.66 | 7.65 | +0.02 | +0.2% | 0.20 |
| C5mixed | 5 | joint GA | 7.39 | 7.39 | +0.00 | +0.0% | 0.16 |
| C5mixed | 5 | decomposed | 7.20 | 7.20 | +0.00 | +0.0% | 0.16 |
| C5size | 5 | joint GA | 5.76 | 5.76 | +0.00 | +0.0% | 0.15 |
| C5size | 5 | decomposed | 5.56 | 5.56 | +0.00 | +0.0% | 0.15 |
| C5varied | 5 | joint GA | 5.05 | 5.05 | +0.00 | +0.0% | 0.16 |
| C5varied | 5 | decomposed | 4.86 | 4.86 | +0.00 | +0.0% | 0.16 |
| C10grid | 10 | joint GA | 13.04 | 13.04 | +0.00 | +0.0% | 0.33 |
| C10grid | 10 | decomposed | 12.35 | 12.35 | +0.00 | +0.0% | 0.33 |
| C15scatter | 15 | joint GA | 12.07 | 12.07 | +0.00 | +0.0% | 0.29 |
| C15scatter | 15 | decomposed | 10.85 | 10.85 | +0.00 | +0.0% | 0.29 |

## Table 14 — Grid step 100 m versus 200 m: C5-size

The optimization is re-run with a line spacing of 100 m (four times as many grid points). GA gain: cost reduction of the joint GA relative to random search. Launches and distinct models refer to the best plans of the joint GA.

| Grid step | joint GA cost | RS cost | GA gain | p | p (Holm) | fixed drone sequence Δ vs GA | p | p (Holm) | launches | distinct models | duration (h) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 200 m (base) | 97.5 ± 0.6 | 104.6 ± 0.5 | +6.8% | 0.00016 | 0.0016 ** | +4.2% | 0.00016 | 0.0016 ** | 6.0 | 2.4 | 5.76 |
| 100 m | 136.5 ± 0.8 | 149.4 ± 2.9 | +8.7% | 0.00016 | 0.0016 ** | +59.2% | 0.00016 | 0.0016 ** | 8.0 | 3.1 | 7.27 |

## Table 14b — Grid step 100 m versus 200 m: C10-grid

With a 100 m step no planner fits C10-grid into one working day, so the comparison is repeated over a two-day horizon (both limits doubled). Where some final plans of a group lie beyond the hard day limit, the cost cell gives the median and, in brackets, the number of plans inside the limit, and a difference that involves such a group is taken between the medians and marked (med), followed by the number of plans of the compared group inside the limit: beyond the limit the penalty is exponential, so a mean is not informative.

| Grid step | joint GA cost | two-stage (exact tour) Δ vs GA | p | p (Holm) | decomposed Δ vs GA | p | p (Holm) | joint GA duration (h) | two-stage duration (h) | decomposed duration (h) | day limits soft/hard (h) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 200 m (base) | 371.5 ± 4.3 | -4.7% | 0.00016 | 0.0016 ** | -11.4% | 0.00016 | 0.0016 ** | 13.04 | 12.73 | 12.35 | 8/14 |
| 100 m | 2.5e13 [0/8] | -92.3% (med) [0/8] | 0.003 | 0.0059 ** | -100.0% (med) [0/8] | 0.00016 | 0.0016 ** | 17.66 | 17.29 | 16.24 | 8/14 |
| 100 m, two-day horizon | 385.1 ± 7.4 | -2.7% | 0.01 | 0.01 * | -15.8% | 0.00016 | 0.0016 ** | 18.31 | 17.93 | 16.34 | 16/28 |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within Tables 14 and 14b together (family of 10 tests). Asterisks refer to the adjusted p.

## Table 15 — Real-boundary case study (R12real)

Transit uses road-network driving distances between the field roads.

| Reference tour | transit (h) | gap vs optimum |
|---|---|---|
| optimum (held-karp) | 1.577 | 0% |
| nearest-neighbour | 1.775 | 13% |
| default (storage order) | 2.440 | 55% |

| Method | cost, $ | Δ vs joint GA | p | p (Holm) | duration (h) | transit (h) | order gap vs optimum |
|---|---|---|---|---|---|---|---|
| random search | 340.4 ± 9.6 | +29.7% | 0.00016 | 0.00078 *** | 12.37 | 2.44 | 54.4% |
| simulated annealing | 246.1 ± 7.7 | -6.3% | 0.00062 | 0.0012 ** | 10.68 | 1.97 | 24.8% |
| joint GA | 262.5 ± 4.7 | — | — | — | 10.93 | 1.85 | 17.5% |
| two-stage (NN tour) | 252.8 ± 3.1 | -3.7% | 0.0011 | 0.0012 ** | 10.77 | 1.77 | 12.5% |
| two-stage (exact tour) | 242.9 ± 2.4 | -7.5% | 0.00016 | 0.00078 *** | 10.54 | 1.58 | 0.0% |
| decomposed | 219.4 ± 0.7 | -16.4% | 0.00016 | 0.00078 *** | 10.07 | 1.58 | 0.0% |

p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within this table (family of 5 tests). Asterisks refer to the adjusted p.

## Table 16 — Audit of the final plans (scripts/exp_verify_plans.py)

Every stored best plan is constructed again; the complete length of each sortie (launch leg, working legs, detours, return leg) is compared with the range of its drone, the required grid points are matched against the working waypoints, and the plan is re-evaluated. Field area covered: share of the field area (obstacles excluded) inside squares of side g centred on the visited working waypoints, mean over the plans and smallest value of a plan.

| Result file | plans | sorties | sorties over range | largest range use | grid points required | grid points unvisited | working waypoints off the grid | plans with a cost mismatch | field area covered, mean (min) |
|---|---|---|---|---|---|---|---|---|---|
| exp_baselines.jsonl | 176 | 1013 | 0 | 100.0% | 30051 | 0 | 0 | 0 | 99.7% (96.3%) |
| exp_budget.jsonl | 256 | 4800 | 0 | 81.7% | 60738 | 0 | 0 | 0 | 100.0% (100.0%) |
| exp_ga_exact.jsonl | 88 | 513 | 0 | 100.0% | 15152 | 0 | 0 | 0 | 99.8% (97.1%) |
| exp_grid.jsonl | 72 | 1082 | 0 | 100.0% | 71880 | 0 | 0 | 0 | 100.0% (100.0%) |
| exp_mutrate.jsonl | 16 | 200 | 0 | 75.5% | 4334 | 0 | 0 | 0 | 100.0% (100.0%) |
| exp_real.jsonl | 48 | 576 | 0 | 93.2% | 9829 | 0 | 0 | 0 | 100.0% (100.0%) |
| exp_results.jsonl | 640 | 4565 | 0 | 100.0% | 136820 | 0 | 0 | 0 | 99.7% (96.3%) |
| exp_roadside.jsonl | 120 | 840 | 0 | 99.9% | 27563 | 0 | 0 | 0 | 100.0% (100.0%) |
| exp_sens.jsonl | 480 | 3862 | 0 | 100.0% | 163260 | 0 | 0 | 0 | 100.0% (100.0%) |
| total | 1896 | 17451 | 0 | 100.0% | 519627 | 0 | 0 | 0 | 99.9% (96.3%) |

## Table 17 — Day-limit regime: campaign duration and overtime of the best plans

Durations are those of the best plans found by each method, not lower bounds; the minimum is the shortest duration among the seeds.

| Campaign | Method | duration, mean (h) | duration, min (h) | overtime penalty, mean ($) | penalty share of cost | plans above the soft limit | plans beyond the hard limit | duration, max (h) |
|---|---|---|---|---|---|---|---|---|
| C10grid | random search | 14.04 | 13.93 | 359.8 | 60.1% | 8/8 | 5/8 | 14.15 |
| C10grid | joint GA | 13.04 | 12.90 | 169.6 | 45.7% | 8/8 | 0/8 | 13.16 |
| C10grid | simulated annealing | 12.66 | 12.57 | 151.5 | 43.7% | 8/8 | 0/8 | 12.78 |
| C10grid | two-stage (NN tour) | 12.87 | 12.79 | 162.4 | 44.8% | 8/8 | 0/8 | 12.95 |
| C10grid | two-stage (exact tour) | 12.73 | 12.64 | 156.0 | 44.1% | 8/8 | 0/8 | 12.79 |
| C10grid | decomposed | 12.35 | 12.33 | 138.4 | 42.0% | 8/8 | 0/8 | 12.38 |
| C15scatter | random search | 13.40 | 13.07 | 199.0 | 47.4% | 8/8 | 0/8 | 13.70 |
| C15scatter | joint GA | 12.07 | 11.99 | 136.5 | 40.4% | 8/8 | 0/8 | 12.19 |
| C15scatter | simulated annealing | 11.61 | 11.39 | 115.5 | 37.5% | 8/8 | 0/8 | 11.80 |
| C15scatter | two-stage (NN tour) | 11.52 | 11.43 | 113.7 | 36.9% | 8/8 | 0/8 | 11.58 |
| C15scatter | two-stage (exact tour) | 11.39 | 11.30 | 108.6 | 36.1% | 8/8 | 0/8 | 11.48 |
| C15scatter | decomposed | 10.85 | 10.84 | 87.0 | 32.2% | 8/8 | 0/8 | 10.87 |

## Table 18 — Final plans beyond the hard day limit

101 of the 1864 final plans of the study exceed the hard day limit of their campaign, in 16 of the 228 groups of runs (campaign, method, configuration, model variant, budget). A plan beyond the hard limit is a run in which the method did not find an acceptable plan within its budget; its cost is dominated by the exponential term of the penalty.

| Campaign | Method | Configuration | Model variant | Evaluations | plans beyond the hard limit | duration, min–max (h) | hard limit (h) |
|---|---|---|---|---|---|---|---|
| C10grid | joint GA | Fixed flight direction + start corner | Base model | 2000 | 8/8 | 14.05–14.19 | 14 |
| C10grid | joint GA | Fixed flight direction | Base model | 2000 | 1/8 | 13.81–14.00 | 14 |
| C10grid | joint GA | truck speed 20 km/h | Base model | 2000 | 1/8 | 13.46–14.07 | 14 |
| C10grid | random search | — | Base model | 2000 | 5/8 | 13.93–14.15 | 14 |
| C10grid | decomposed | — | Grid step 100 m | 2000 | 8/8 | 16.16–16.35 | 14 |
| C10grid | decomposed | — | Setup time 30 min | 2000 | 8/8 | 14.82–14.88 | 14 |
| C10grid | joint GA | — | Grid step 100 m | 2000 | 8/8 | 17.46–17.95 | 14 |
| C10grid | joint GA | — | Setup time 30 min | 2000 | 8/8 | 15.33–15.57 | 14 |
| C10grid | two-stage (exact tour) | — | Grid step 100 m | 2000 | 8/8 | 17.11–17.67 | 14 |
| C10grid | two-stage (exact tour) | — | Setup time 30 min | 2000 | 8/8 | 15.17–15.26 | 14 |
| C10gridR | joint GA | Fixed flight direction + start corner | Base model | 2000 | 8/8 | 14.10–14.28 | 14 |
| C10gridR | joint GA | Fixed flight direction | Base model | 2000 | 3/8 | 13.95–14.19 | 14 |
| C20scatter | random search | — | Base model | 2000 | 8/8 | 16.76–17.23 | 14 |
| C20scatter | simulated annealing | — | Base model | 1000 | 8/8 | 14.79–16.06 | 14 |
| C20scatter | simulated annealing | — | Base model | 2000 | 7/8 | 14.00–15.38 | 14 |
| C20scatter | simulated annealing | — | Base model | 4000 | 4/8 | 13.62–14.60 | 14 |
