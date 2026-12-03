# Incremental search, guarded ACO and OR-Tools

## Results

Distance and makespan are means over verified cases; failure counts are included in coverage. Timing and memory statistics include failed attempts. P95 is the nearest-rank 95th percentile across cases. Paired distance savings use the original solver on the very same verified cases.

| Suite | Method | Valid / attempted | Fleet km | Makespan min | CPU mean / P95 ms | Peak RSS P95 MiB | Paired km saved |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Course | Original | 1000/1000 | 38.22 | 35.41 | 39.69 / 111.88 | 18.66 | 0.00% |
| Course | Optimized | 1000/1000 | 38.22 | 35.41 | 15.99 / 42.05 | 18.61 | 0.00% |
| Course | Hybrid | 1000/1000 | 36.40 | 33.44 | 61.72 / 158.88 | 20.27 | 4.76% |
| Course | GLS (100 ms search) | 1000/1000 | 32.29 | 39.11 | 111.01 / 123.78 | 50.00 | 15.52% |
| Course | GLS (hybrid CPU checkpoint) | 995/1000 | 33.82 | 39.97 | 61.35 / 158.52 | 50.25 | 11.94% |
| External | Original | 51/51 | 64.68 | 66.74 | 222.32 / 1213.41 | 26.67 | 0.00% |
| External | Optimized | 51/51 | 64.68 | 66.74 | 48.18 / 346.67 | 26.64 | 0.00% |
| External | Hybrid | 51/51 | 62.25 | 63.06 | 147.99 / 992.36 | 27.47 | 3.75% |
| External | GLS (100 ms search) | 51/51 | 60.88 | 69.06 | 127.01 / 269.00 | 62.45 | 5.87% |
| External | GLS (hybrid CPU checkpoint) | 51/51 | 62.36 | 82.02 | 148.34 / 997.28 | 63.95 | 3.58% |

All 1,051 optimized plans matched the original explicit solution hashes. Hybrid shortened the fleet distance on 379/1,000 course cases and 18/51 external fleet plans, with zero later finishes. On easy_daytime_s11 it produced 7.93 km / 13.51 minutes versus 11.19 km / 23.46 minutes. On edge_closure_detour all three production configurations returned 4.90 km / 8.00 minutes.

The hybrid can retain an intermediate ant meeting the finish-time ceiling. On the same seed (11), post-selecting only the final distance-winning ant from the earlier experiment would have saved 3.16% of course distance and 2.83% externally.

For low-latency dispatch, the optimized default used 2.48 times less mean CPU on the course suite and 4.61 times less on the external suite. P95 process RSS stayed within 0.1 MiB of the original on both. For shorter routes under the original finish-time ceiling, hybrid saved 4.76% and 3.75% across the two suites. It requires additional CPU. GLS with a 100 ms search allowance gave the lowest average distance at a higher course makespan and memory footprint. With the hybrid CPU checkpoint, GLS certified 995/1,000 course plans and 51/51 external plans. On the 995 matched course cases it averaged 33.82 km / 39.97 min, versus hybrid's 36.57 km / 33.57 min. On external cases hybrid averaged 62.25 km / 63.06 min versus 62.36 km / 82.02 min for budget-matched GLS. The five missing plans are computational checkpoint misses, not proof of infeasibility.

## Methods

- **Original** runs the unmodified solver exported from Git revision `f5fca8b`.
- **Optimized** is the default `rebalance solve`. It reproduces the course greedy priority and tie order using fastest-path tree costs shared across destinations and dispatch. The initial greedy assignments and quantities also matched the unmodified benchmark on all 1,051 cases. Only visited stations enter the local-search cost table, and fastest-path trees are released before distance-search trees accumulate. Inside local search, a route stores arrival-cost totals, station nodes and the load at each insertion gap. Moving one stop changes a constant number of directed arcs. The permitted insertion range ends at the first prefix that would violate capacity. This makes one full within-route relocation sweep quadratic in the number of stops, with linear extra profile storage per route. Previously the sweep copied and rescored a full route at each candidate position, giving cubic worst-case time. This bound excludes road preprocessing, other operators and replay. Plans still require independent replay with explicit road edges.
- **Hybrid** first runs the optimized solver, then runs the 25-ant search (seed 11). Each newly verified ACO candidate competes under the original finish-time ceiling, including intermediate ants that do not win the unconstrained colony. An accepted candidate must shorten the current distance by more than the evaluator tolerance. Colony reinforcement still uses the best unconstrained verified candidate of each round. If the optimized heuristic has no solution, hybrid can return a feasible colony result. The command keeps a verified zero-distance solution immediately.
- **GLS** is a separate OR-Tools 9.12.4544 experiment. Each unit of station imbalance is one mandatory pickup or delivery visit. Vans start at their specified nodes, with zero load, capacity ten and open ends requiring zero load. Unit copies allow the optimizer to divide a station's imbalance across vans and repeated visits. No pickup is preassigned to a particular delivery. Co-located consecutive actions are combined on export. Two native integer matrices describe distance-first Dijkstra paths and their travel times (both scaled by one million). The search uses a nearby-plan warm start when accepted by the model, with a construction fallback. OR-Tools receives 100 ms of wall-clock search time per case; measured full-call time includes matrix construction and replay. Closures are applied in the project's dispatcher; a candidate that fails replay is counted as a failure. The integer approximation and nominal open-road model can exclude feasible assignments or propose a candidate that fails exact replay. The model's matrix memory is quadratic in the number of unit visits, which can substantially exceed the number of stations.
- **GLS at hybrid's CPU budget** receives that same case's measured hybrid CPU time. The checkpoint starts before graph and model construction. It considers the verified nearby seed and replayed search incumbents available by the checkpoint. A solution reaching verification afterwards receives no credit. The search uses its remaining time as a wall-clock limit, with CPU checks in solution callbacks. Model setup and solver cleanup can extend the measured full call beyond the checkpoint. The mode reports failures if it cannot certify a solution in time. This checkpoint includes per-candidate replay and can return a different plan from fixed-time GLS.

The project has no new runtime dependency for either production method. OR-Tools is optional in the comparison environment. [OR-Tools routing search options](https://developers.google.com/optimization/routing/routing_options) · [Vehicle capacity dimensions](https://developers.google.com/optimization/routing/cvrp)

## Measurement

All methods use the same 1,000 checksummed course scenarios, all 51 adapted external cases, and the same exact evaluator. External results use the [project's dataset projections](README.md). Every method/case runs in a fresh macOS process, with five independent cases in flight on an Apple M5, Python 3.9.6. For original, optimized and hybrid, per-case CPU and elapsed times are medians of three calls. Each GLS configuration has one time-limited run per case. Imports, interpreter startup and input decoding are excluded from call timing. Peak RSS includes the interpreter, native libraries and all allocations in the process. RSS is a high-water mark, not a count of Python objects. Wall-clock-limited search and measured times can vary across machines and runs. Test coverage concerns this suite and these parameter settings.

## Reproduce

Run from the repository root with Python 3.9 and the three [verified external archives](README.md#reproduce). The baseline checkout is read-only input to the runner.

```sh
bench_dir=$(mktemp -d)
mkdir "$bench_dir/original"
git archive f5fca8b | tar -x -C "$bench_dir/original"
python3 -m venv "$bench_dir/venv"
"$bench_dir/venv/bin/python" -m pip install ortools==9.12.4544
"$bench_dir/venv/bin/python" -m experiments.compare_planners "$bench_dir/original" "$bench_dir/comparison.csv" --external-data /tmp/antihype-external --workers 5
"$bench_dir/venv/bin/python" -m unittest discover -s tests
python3 -m unittest discover -s docs/benchmarks_v2
```

The [per-case CSV](../results/planner-comparison.csv) contains quality, CPU, elapsed time, peak RSS, explicit-plan digests, and failures. Aggregates use each case once per configuration.

## Additional caching in optimized solve

A paired run against revision `26f741e` measured the two changes together. For each routing objective, Dijkstra now reuses a node's open outgoing roads and their ordered weights across searches from different sources. The prepared lists belong to one router and one closure snapshot. Local search also remembers when a van's current stop order has no improving single-stop move. Moving stops rebuilds the affected van profiles and allows that search to run again.

| Suite | Verified pairs | Mean CPU before → after (ms) | CPU reduction | P95 CPU before → after (ms) | P95 peak RSS before → after (MiB) | Mean fleet km, both | Mean finish min, both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Course | 1,000 | 11.14 → 9.28 | 16.7% | 29.19 → 23.82 | 18.55 → 18.55 | 38.22 | 35.41 |
| External | 51 | 37.62 → 28.14 | 25.2% | 237.64 → 160.62 | 25.86 → 26.41 | 64.68 | 66.74 |

All 1,051 explicit solution hashes matched before and after, including the saved optimized plans from the four-planner experiment. On easy, medium and hard course cases, mean CPU fell by 5.4%, 11.5% and 18.2%, respectively. The nine small edge cases took 0.254 ms before and 0.256 ms after on average. All 24 road-network detour checks also reproduced their saved outputs.

Each version and case ran in a fresh macOS process on an Apple M5 with Python 3.9.6. Each reported CPU and elapsed time is the median of three complete calls with fresh planner caches. Four cases ran concurrently, version order alternated by case, and the Python hash seed was fixed at 11. Peak RSS includes the interpreter. Both columns come from this run. [Paired per-case measurements](../results/cache-comparison.csv)

Run from the updated checkout, using the three [external source archives](README.md#reproduce).

```sh
before_dir=$(mktemp -d)
git archive 26f741e rebalance docs/benchmarks_v2/benchmark.py | tar -x -C "$before_dir"
PYTHONHASHSEED=11 python3 -m experiments.compare_cache "$before_dir" /tmp/cache-comparison.csv --external-data /tmp/antihype-external --workers 4
```
