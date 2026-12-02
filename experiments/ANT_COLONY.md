# Ant-colony allocation experiment

The experimental colony produced shorter valid routes on average, with longer fleet makespans. All methods met every deadline on these inputs. The existing `rebalance solve` is the production comparator at commit `f25cfd2`. The experiment runs separately.

## Outcomes

Means are per case for the deterministic solver and per case and random seed for the experimental methods. Distance is total fleet kilometres. Makespan is the last van's finish time in simulated minutes. CPU is single-process computation time in milliseconds. There are 1,000 course cases and 51 external cases, each run with seeds 11, 23 and 47 for the colony. These are repeated measurements on the same cities. No best-of-three selection enters the tables.

| Dataset | Method | Valid runs | Fleet km | Makespan (min) | Mean CPU (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| Course | Current solve | 1,000/1,000 | 38.22 | 35.41 | 33.41 |
| Course | ACO at solve's CPU budget | 3,000/3,000 | 34.01 | 48.29 | 32.80 |
| Course | ACO, full run | 3,000/3,000 | 33.58 | 47.67 | 37.79 |
| Course | Same search, pheromones disabled | 3,000/3,000 | 33.97 | 48.08 | 37.74 |
| External | Current solve | 51/51 | 64.68 | 66.74 | 155.29 |
| External | ACO at solve's CPU budget | 153/153 | 59.65 | 95.44 | 72.00 |
| External | ACO, full run | 153/153 | 59.03 | 94.32 | 80.18 |
| External | Same search, pheromones disabled | 153/153 | 59.53 | 96.02 | 78.48 |

At the CPU checkpoint the colony saved 11.02% of fleet distance on course cases and 7.77% on external cases relative to current solve. With the full iteration allowance the savings reached 12.13% and 8.73%. Full ACO returned shorter / equal / longer distances in 2,372 / 171 / 457 course comparisons and 112 / 14 / 27 external comparisons. Its course mean distance across the three individual seeds ranged from 33.57 to 33.61 km.

### What the pheromones contributed

Switching off pheromone reinforcement and keeping the same seeds, constructor and 25-ant allowance isolated the effect of learning across rounds. Full ACO reduced distance by a further **1.14%** on course cases and **0.85%** externally relative to that control. The bulk of the distance improvement was already present with the stochastic multi-start constructor. The isolated size of the gain depends on these parameters.

### Impact on dispatch

- On `easy_daytime_s11`, solve returned 11.19 km / 23.46 min. ACO with seed 11 returned 7.93 km / 13.51 min.
- On `sabanci-22`, all three ACO seeds returned 355.30 km / 528.36 min, leaving under 12 minutes before the 540-minute deadline. Current solve returned 394.12 km / 209.72 min.
- On `hku-v2-n50`, current solve returned 52.69 km / 82.03 min. All three full colony runs used more kilometres and finished later. On the course closure demo both methods returned 4.90 km / 8.00 min.

**Integration choice.** Running both solvers and choosing the verified plan by distance, breaking ties on makespan, would have saved 12.91% of course distance and 9.44% externally relative to solve. If the operational requirement is to avoid a later finish as well, keep solve's plan unless ACO is at least as good on both metrics. Applying this second rule to the same paired results would have saved **2.97%** and **1.89%**, with strictly shorter distances in 702/3,000 and 32/153 comparisons. Both are post-run selections from a single colony seed per comparison and would require paying for both searches. Neither assumes access to the best of three seeds.

## Implementation and protocol

Each ant constructs all stop assignments from scratch. With empty cargo it can choose any van and reachable pickup. A loaded van keeps choosing feasible pickups and deliveries until it empties. Station balances are reserved at each choice, and quantities respect load and capacity. This construction allows consolidation of pickups and idle vans. The heuristic combines batch size and inverse squared travel distance. Most choices exploit the highest score; the others sample probabilistically. The first ant is deterministic. Four ants per round use distance-first road weights, and one uses time-first weights. Dijkstra supplies road paths in both planners.

Five rounds of five ants use evaporation of 20% of excess pheromone and reinforcement of station transitions in the round's best verified plan. The solver ranks on fleet km, then makespan. Each candidate must pass the existing dispatcher and independent course evaluator using explicit roads, route timing, station inventory, empty final loads and deadlines. The colony never uses solve's plan as a seed. Both solvers use the benchmark's offline scenario replay for candidate selection. These measurements assess allocation and stop sequencing under the same dispatch rules.

For each case, the median CPU time of three fresh calls to solve sets that case's checkpoint. `aco_budget` records only results fully verified by that time in the same trace as `aco_full`. Its CPU column is the smaller of the checkpoint and actual full runtime; it is a retrospective snapshot, not an interruptible production time limit. All process timing includes constructing routers and verifying candidates, and excludes loading the input and writing the result file. The benchmarks ran with six separate worker processes on an Apple M5, Python 3.9.6. CPU checkpoints vary between runs. Full-iteration distance and makespan are reproducible for a fixed seed in this runtime.

All 1,000 course manifest checksums and the three pinned external dataset archives were checked. The comparison used all 20 Sabancı, 10 HKU and 21 CitiBike adapted cases, including the two for which the older greedy baseline missed its deadline. HKU and CitiBike kilometres use the project's modeled conversion. See the [external adapters and assumptions](README.md). Course results use the same test suite as earlier project development; they are not an estimate of out-of-sample performance on a new operator's fleet.

## Reproduce

From the repository root, with the three pinned allocation archives in the directory described in the [external experiment instructions](README.md#reproduce):

```sh
python3 -m experiments.compare_ants /tmp/ant-colony.csv --external-data /tmp/antihype-external --workers 6
python3 -m unittest tests.test_ant_colony
```

Omit `--external-data` for the course suite alone. The [per-case CSV](../results/ant-colony.csv) records the group, case, method, seed, CPU time, feasibility, distance and makespan. To inspect an individual verified plan, the final result yielded by `experiments.ant_colony.search(case, seed)` contains the same solution and replay structures as `rebalance.planner.solve(case)`.
