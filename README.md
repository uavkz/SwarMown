# SwarMown: multi-field coverage planning for a truck-carried UAV fleet

This repository holds the planner, the campaign generators, the experiment harness, the raw results and the analysis scripts of the paper

> K. Yakunin, V. Levashenko, E. Zaitseva, S. Cherny, and R. I. Mukhamediev, "Multi-Field Coverage Path Planning for a Truck-Carried Heterogeneous UAV Fleet: Joint Genetic Optimization Versus a Two-Stage Planner," manuscript submitted to *IEEE Access*, 2026.

Every table and figure of the paper is regenerated from the files in this repository; see [Reproducing the paper](#reproducing-the-paper). The code also contains the Django web application and the single-field optimizers of the two earlier papers on the same system ([1], [2] below).

**Versions.** The revised manuscript corresponds to the tag `ieee-access-r1`, the first submitted version to the tag `ieee-access-submission`. Between the two the model was corrected in three places (complete-sortie range rule, single-crew launch schedule, coverage grid anchored at the field boundary with the step measured on the ground) and every experiment was run again, so the numbers of the two versions differ. [`experiments/multi_field_experiments.md`](experiments/multi_field_experiments.md) describes the changes and the job matrix.

## The problem

A light truck carries a fleet of agricultural drones between several fields in one working day. At each field the truck stops on a service road, the drones sweep the parcel in a boustrophedon (lawn-mower) pattern from the stops and return. One crew launches and services the drones, one at a time. Under one monetary objective (drone wear, crew time, overtime penalty) the planner chooses

- the order in which the fields are visited,
- the flight direction and the start corner of the sweep at each field,
- which drones of a heterogeneous fleet fly at each field and in what sequence,
- where the truck stops along the road of each field.

The cost is separable: the visit order does not depend on the per-field decisions, and the fields interact only through the overtime term. The paper compares planners that use this structure to different degrees, all at the same evaluation budget:

- a **joint genetic algorithm (GA)** whose chromosome holds all decisions (the reference formulation), **random search** and **simulated annealing** on the same encoding;
- a **two-stage planner** that fixes the visit order first (nearest-neighbour or exact tour) and spends the whole budget on the coverage parameters;
- a **decomposed planner** that takes the exact tour and runs one evolutionary search per field, coupled through the campaign cost.

## Main results

All numbers are means over 8 seeds at 2000 evaluations per run unless stated otherwise; p-values are Holm-adjusted Mann–Whitney tests (`experiments/results_tables.md`).

| Finding | Numbers |
|---|---|
| The joint GA beats random search on all eleven base campaigns | 2.5–32.3% lower cost, adjusted p ≤ 0.0017 |
| Simulated annealing on the same encoding is at least as good as the joint GA | −0.3% to −9.0%, significant on four campaigns (−6.7% at 10 fields, −9.0% at 15) |
| The two-stage planner with the exact tour is cheaper on the large campaigns | −4.7% at 10 fields, −11.0% at 15 |
| The decomposed planner has the lowest mean cost on every campaign | −0.5% to −20.0% against the joint GA, significant on nine of eleven (−11.4% at 10 fields, −20.0% at 15) |
| The ranking holds at larger budgets and scales | decomposed planner 5.8–23.0% below the joint GA after 8000 evaluations on 10 to 30 fields |
| On 20 fields planned for one working day the difference is one of feasibility | exact-tour planners inside the 14 h hard limit in every seed after 1000 evaluations, joint GA only after 8000 |
| Flight direction and drone sequence are worth optimizing | freezing the direction costs 3.8–13.0%; freezing the drone sequence costs 96.6% on the campaign with ~780 ha fields |
| The start corner is redundant given the flight direction; an evolved visit order does not pay | fixed start corner: no significant change; fixed default order: −2.6% and −3.4% at 10 and 15 fields |
| Real field boundaries and road-network distances (R12-real) reproduce the ranking | random search +29.7%, simulated annealing −6.3%, two-stage (exact tour) −7.5%, decomposed −16.4% against the joint GA |
| Every stored plan passes the audit | 1896 plans, 17,451 sorties, none longer than the range of its drone; all 519,627 required grid points visited; every cost reproduced |

The ten- to twenty-field campaigns operate close to the day limit (best plans of 10.8–13 h against a soft limit of 8 h and a hard limit of 14 h). 101 of the 1864 runs end beyond the hard limit of their campaign, where the penalty is exponential; the tables report such groups by their median and by the number of plans inside the limit (`results_tables.md`, Table 18 lists them).

## Repository layout

| Path | Content |
|---|---|
| `mainapp/service_routing.py`, `mainapp/services_draw.py`, `mainapp/utils.py` | Single-field route constructor: coverage grid, boustrophedon sweep, truck stops, drone assignment under the range rule, obstacle detours, flight-time and cost model |
| `scripts/ga_multi_common.py` | Multi-field campaign model: chromosome, directed transit matrix (geodesic or road network), single-crew launch schedule, cost model, GA operators, random-keys encoding, ablation modes |
| `scripts/exp_campaigns.py`, `scripts/exp_campaign_varied.py`, `scripts/exp_campaign_big.py`, `scripts/exp_campaign_scale.py` | Deterministic generators of the synthetic campaigns and of the five-class fleet |
| `scripts/exp_campaign_real.py`, `experiments/real_case/` | Real-boundary campaign R12real: parcels and roads from OpenStreetMap, road-network distance matrix, selection rules |
| `scripts/exp_run.py` | Experiment harness: builds the job matrix (joint GA, random search, simulated annealing, two-stage and decomposed planners, ablations, operator grid, budget, sensitivity and control studies) and runs it in parallel |
| `scripts/exp_ordering.py`, `scripts/exp_tsp_operators.py` | Ordering subproblem: exact tours (Held–Karp, mixed-integer program beyond 15 fields), nearest-neighbour and default tours, operator and encoding study on the pure tour problem |
| `scripts/exp_verify_plans.py` | Independent audit of every stored plan: complete sortie lengths against the drone range, required against visited waypoints, area coverage, recorded against recomputed cost |
| `scripts/exp_analyze.py`, `scripts/exp_figures_maps.py` | Tables (`experiments/results_tables.md`, `experiments/results_summary.json`) and figures (`experiments/figures/`) |
| `scripts/exp_*.jsonl` | Raw results of all 1896 runs (see [the protocol](experiments/multi_field_experiments.md)): `exp_results` main matrix (640), `exp_roadside` (120), `exp_ga_exact` (88), `exp_baselines` (176), `exp_budget` (256), `exp_sens` (480), `exp_grid` (72), `exp_real` (48), `exp_mutrate` (16) |
| `scripts/exp_ordering.json`, `scripts/exp_tsp.json`, `scripts/exp_manifest.json`, `scripts/exp_road_km.json` | Reference tours per campaign, operator study on the tour subproblem, campaign ids in the database, road-network transit matrix of R12real |
| `experiments/plan_audit.json` | Result of the plan audit |
| `experiments/multi_field_experiments.md` | Experimental protocol: model corrections, campaigns, fleet, job matrix, run counts |
| `experiments/archive/` | Result files of earlier model versions, not used in the paper |
| `mainapp/`, `restapp/`, `templates/` | Django web application: field editor, route visualization, campaign views, CSV/MAVLink export |
| `scripts/genetic.py`, `scripts/genetic_holes.py` | Single-field optimizers of the earlier papers [1], [2] |

## Setup

Python 3.9 is required (the pinned Django 3.0 does not run on newer interpreters).

```bash
python -m venv venv39
venv39\Scripts\activate            # Windows;  Linux/macOS: source venv39/bin/activate
pip install -r requirements.txt
git clone https://github.com/LostFan123/pode.git && cd pode && git checkout 0ad2db3 && pip install . && cd ..
python manage.py migrate
```

PODE is the polygon-decomposition library used for fields with obstacles. The test suite runs with `python manage.py test`; the multi-field model alone with `python manage.py test mainapp.tests.test_multi_field`.

## Reproducing the paper

All commands run from the repository root inside the virtual environment. The shipped result files are the ones analysed in the paper, so steps 1, 4, 5 and 6 are enough to rebuild every table and figure; steps 2 and 3 re-run the optimization itself.

1. **Create the campaigns and the fleet** in the local database. The first script resets all experiment campaigns and writes `scripts/exp_manifest.json`; the others add their campaigns and must run after it. The real-boundary campaign is built from the stored files in `experiments/real_case/` (no network access).

   ```bash
   python scripts/exp_campaigns.py
   python scripts/exp_campaign_varied.py
   python scripts/exp_campaign_big.py
   python scripts/exp_campaign_scale.py
   python scripts/exp_campaign_real.py
   ```

2. **Ordering subproblem** (minutes): exact, nearest-neighbour, default and worst tours per campaign, then the operator and encoding study on the pure tour problem (30 repetitions per operator pair, 2000 tour evaluations each).

   ```bash
   python scripts/exp_ordering.py          # -> scripts/exp_ordering.json
   python scripts/exp_tsp_operators.py     # -> scripts/exp_tsp.json
   ```

3. **Optimization runs.** The complete matrix needs about 18 processor-hours, about two hours of wall-clock time with 8 to 14 worker processes on an Intel Core i7-1260P. The number of workers does not affect the results: every job draws its random numbers from a stream keyed by its own configuration.

   ```bash
   COMMON="--ngen 40 --pop 50 --seeds 8 --workers 14"
   python scripts/exp_run.py $COMMON --nn_seed --transit_roles C5mixed,C10grid            # main matrix, 640 runs
   python scripts/exp_run.py $COMMON --block roadside  --out scripts/exp_roadside.jsonl   # start-corner control study, 120
   python scripts/exp_run.py $COMMON --block exact     --out scripts/exp_ga_exact.jsonl   # two-stage planner, exact tour, 88
   python scripts/exp_run.py $COMMON --block baselines --out scripts/exp_baselines.jsonl  # simulated annealing, decomposed planner, 176
   python scripts/exp_run.py $COMMON --block budget    --out scripts/exp_budget.jsonl     # budgets up to 8000 evaluations, 10 to 30 fields, 256
   python scripts/exp_run.py $COMMON --block sens      --out scripts/exp_sens.jsonl       # sensitivity of the cost model, 480
   python scripts/exp_run.py $COMMON --block grid      --out scripts/exp_grid.jsonl       # grid step 100 m, 72
   python scripts/exp_run.py $COMMON --block real      --out scripts/exp_real.jsonl       # real-boundary case study, 48
   python scripts/exp_run.py $COMMON --block mutrate   --out scripts/exp_mutrate.jsonl    # mutation-rate check, 16
   ```

   Results are appended one JSON record per line as jobs finish, so an interrupted block can be continued with `--resume` (records of failed jobs and a line cut off by the interruption are dropped and those jobs run again). `--smoke` runs a short sanity check of the pipeline.

4. **Plan audit** (minutes): constructs every stored plan again and checks sortie ranges, waypoint coverage, area coverage and the recorded cost.

   ```bash
   python scripts/exp_verify_plans.py      # -> experiments/plan_audit.json
   ```

5. **Tables and statistics** (a few minutes): `experiments/results_tables.md`, `experiments/results_summary.json` and the statistical figures. All p-values are Holm-adjusted within each table.

   ```bash
   python scripts/exp_analyze.py
   ```

6. **Map figures**: the campaign gallery, the solved example plans and the map of the case study, reconstructed by re-running the route constructor on the recorded best individuals (needs the campaigns of step 1 in the database).

   ```bash
   python scripts/exp_figures_maps.py
   ```

### Where each table and figure of the paper comes from

| Paper | Repository |
|---|---|
| Table 4 (campaigns), Table 5 (fleet) | `scripts/exp_campaigns.py` (`build_layouts`, `FLEET_SPECS`), `exp_campaign_varied.py`, `exp_campaign_big.py`, `exp_campaign_scale.py`, `exp_campaign_real.py` |
| Table 6, random search, simulated annealing and joint GA | `results_tables.md` Tables 1, 10 and 10b |
| Table 7, ablations | `results_tables.md` Table 2 |
| Table 8, start-corner control study | `results_tables.md` Table 2c (from `exp_roadside.jsonl`) |
| Table 9, granularity | `results_tables.md` Table 2b |
| Table 10, fleet composition | `results_tables.md` Table 8 |
| Table 11, reference tours | `results_tables.md` Table 6 (`exp_ordering.json`) |
| Table 12, ordering operators and encodings | `results_tables.md` Tables 5 and 5b (`exp_tsp.json`, joint runs) |
| Table 13, scaling and runtime | `results_tables.md` Table 3 |
| Table 14, two-stage planner (nearest-neighbour tour) vs joint GA | `results_tables.md` Table 7 |
| Table 15, exact vs nearest-neighbour stage-one tour | `results_tables.md` Table 7b (`exp_ga_exact.jsonl`) |
| Table 16, joint GA, two-stage planner and decomposed planner | `results_tables.md` Tables 10 and 10b (`exp_ga_exact.jsonl`, `exp_baselines.jsonl`) |
| Table 17, budget and scale study | `results_tables.md` Tables 11, 11b and 11c (`exp_budget.jsonl`) |
| Tables 18 and 19, sensitivity analysis | `results_tables.md` Tables 12 and 12b (`exp_sens.jsonl`) |
| Table 20, single-crew schedule vs parallel service | `results_tables.md` Table 13 |
| Table 21, grid step 100 m | `results_tables.md` Tables 14 and 14b (`exp_grid.jsonl`) |
| Table 22, real-boundary case study | `results_tables.md` Table 15 (`exp_real.jsonl`) |
| Table 23, plan audit | `results_tables.md` Table 16 (`experiments/plan_audit.json`) |
| Table 24 (Appendix A), truck-speed sweep | `results_tables.md` Table 4 |
| Table 25 (Appendix B), cost decomposition | `results_tables.md` Table 9 |
| Day-limit paragraphs of Section VI-K | `results_tables.md` Tables 17 and 18 |
| Fig. 1, campaign gallery | `experiments/figures/fig8_campaigns.png` (`exp_figures_maps.py`) |
| Fig. 2, solved plans | `experiments/figures/fig9_example_plan.png` (`exp_figures_maps.py`) |
| Fig. 3, convergence GA vs random search | `experiments/figures/fig1_convergence.png` |
| Fig. 4, ablation bars | `experiments/figures/fig2_ablation.png` |
| Fig. 5, fleet composition | `experiments/figures/fig7_fleet.png` |
| Fig. 6, operators on the tour subproblem | `experiments/figures/fig5_tsp_operators.png` |
| Fig. 7, truck-speed sweep | `experiments/figures/fig4_transit.png` |
| Fig. 8, two-stage planner vs joint GA | `experiments/figures/fig6_nn_hybrid.png` |
| Fig. 9, all methods at the standard budget | `experiments/figures/fig11_methods.png` |
| Fig. 10, budget and scale study | `experiments/figures/fig10_budget.png` |
| Fig. 11, real-boundary case study | `experiments/figures/fig12_real_case.png` (`exp_figures_maps.py`) |

Campaign names in the result files are `C2close`, `C2far`, `C3line`, `C3tri`, `C3big`, `C5mixed`, `C5holes` (C5-obstacles in the paper), `C5varied`, `C5size`, `C10grid`, `C15scatter`, `C20scatter`, `C30scatter` and `R12real`; the control variants with the road on the north side of every second field carry the suffix `R`.

### Result record format

Each line of a result file is one run:

| Field | Meaning |
|---|---|
| `role`, `campaign_id`, `seed` | Campaign name, its database id, random seed |
| `method` | `ga` joint GA, `rs` random search, `sa` simulated annealing, `ga_nn` two-stage with the nearest-neighbour tour, `ga_exact` two-stage with the exact tour, `cc` decomposed planner |
| `crossover`, `mutation` | Operators on the order gene (`ox`, `pmx`, `cx` × `swap`, `insert`, `inversion`) or `rk` for the random-keys encoding |
| `ablation` | `full`, or the frozen dimension (`fixed_order`, `fixed_direction`, `fixed_start`, `fixed_dir_start`, `fixed_drones`), or a campaign-wide shared value (`single_direction`, `single_start`, `single_drones`) |
| `variant`, `params` | `base`, or the name of a sensitivity variant (`crew_x2`, `setup_30min`, `grid_100m`, `mutation_1/L`, …) with the changed model parameters |
| `truck_speed` | `null` for the canonical 40 km/h, otherwise the speed of the sweep |
| `borderline_time`, `max_time` | Soft and hard limit of the campaign duration in hours (8 and 14; 16 and 28 for C30scatter) |
| `ngen`, `pop`, `n_evals` | Budget (generations × individuals) |
| `wall_s`, `cpu_s` | Wall-clock time and processor time of the single-threaded run; `cpu_s` is recorded in the blocks that were run after the main matrix and is not affected by a suspended machine |
| `best_fit`, `curve`, `time_curve` | Best cost in $, the best-so-far curve per generation (per 50 evaluations) and, in the same blocks as `cpu_s`, the duration of the best-so-far plan at the same points |
| `final` | Components of the best plan: `drone_price` (wear), `salary` (crew), `penalty`, `time` (campaign duration under the single-crew schedule, h), `time_parallel` (duration under parallel service, h), `transit_time` (h), `infield_h` (truck driving along the field roads, h), `truck_km`, `starts` (launches), `max_range_use` (longest sortie as a share of the drone range), `grid_total`/`grid_missed` (required and unvisited waypoints), `drone_usage` (flights and hours per drone id) |
| `best_order`, `best_ind` | Visit order and the full chromosome at full numerical precision: order gene, per-field directions, start corners, drone sequences and truck-stop ratios |

Drone ids in `drone_usage` and `best_ind.drones` are database ids. The analysis scripts resolve them against the fleet in the current database, so the shipped files and freshly produced runs can both be analysed.

## Web application

The Django application visualizes fields, obstacles, roads and the resulting routes, and exports waypoints as CSV, MAVLink plan files or images.

```bash
python manage.py generate_drones     # sample fleet
python manage.py runserver
```

Docker: `docker-compose up --build`.

The web application and the single-field scripts still build the coverage grid as the historical lattice in the projected plane (`get_grid(anchored=False)`); the experiments of the paper use the anchored grid.

## Earlier work on this system

1. R. I. Mukhamediev, K. Yakunin, M. Aubakirov, I. Assanov, Y. Kuchin, A. Symagulov, V. Levashenko, E. Zaitseva, D. Sokolov, and Y. Amirgaliyev, "Coverage path planning optimization of heterogeneous UAVs group for precision agriculture," *IEEE Access*, vol. 11, pp. 5789–5803, 2023, doi: [10.1109/ACCESS.2023.3235207](https://doi.org/10.1109/ACCESS.2023.3235207).
2. K. Yakunin, V. Levashenko, E. Zaitseva, S. Chernyi, and R. I. Mukhamediev, "An algorithm for planning coverage of an area with obstacles with a heterogeneous group of drones using a genetic algorithm and parameterized polygon decomposition," *Drones*, vol. 9, no. 9, Art. no. 658, 2025, doi: [10.3390/drones9090658](https://doi.org/10.3390/drones9090658).

## Citation

```bibtex
@unpublished{yakunin2026multifield,
  author = {Yakunin, Kirill and Levashenko, Vitaly and Zaitseva, Elena and Cherny, Sergey and Mukhamediev, Ravil I.},
  title  = {Multi-Field Coverage Path Planning for a Truck-Carried Heterogeneous {UAV} Fleet: Joint Genetic Optimization Versus a Two-Stage Planner},
  note   = {Manuscript submitted to IEEE Access},
  year   = {2026}
}
```

Corresponding author: Kirill Yakunin, yakuninkirill671@gmail.com.
