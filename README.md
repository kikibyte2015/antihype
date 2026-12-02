# antihype

A Python prototype for the Innopolis University Introduction to AI hackathon. It moves scooters from surplus stations to deficit stations before the next weekday traffic period. Each van gets an ordered pickup and delivery plan, an explicit road path for every leg, and a timed route sheet.

## Run the live demo

Use Python 3.9 or later from the repository root. The planner and tests use the standard library.

```sh
python3 -m rebalance demo --interactive
```

At minute 1, press Enter to close X → D and D → X. Van v0 has already collected six scooters and entered A → X. At minute 2 it reaches X and changes its remaining path to X → C → D. The two vans finish at minutes 8 and 3, with 4.9 km of fleet travel. Type `-` at the road report to run the same dispatch without the closure (4 minutes, 3.5 km), or enter different directed edge IDs. The evaluator checks the roads actually closed in that run.

For a non-interactive demonstration and a machine-readable timeline:

```sh
python3 -m rebalance demo --log /tmp/closure-demo.json
```

The [recorded example](results/closure-demo.json) includes the original path, the closure message, the revised path, onboard load, completed stops, and final route sheets.

## Watch a case

Run any benchmark-v2 case from the repository root. Your default browser opens an offline replay and starts animating the verified roads driven by each van.

```sh
python3 -m rebalance solve docs/benchmarks_v2/cases/easy_daytime_s11.json
```

The page includes per-van route sheets, pickups, drops and closure times. Use **Pause**, **Reset** or the speed selector during playback. Cases without map coordinates use a schematic grid. The `demo` command opens a replay after dispatch finishes, including the closures chosen during an interactive run. When loading a case and solution by hand, use **Reroute log (optional)** to import the JSON saved by `demo --log` and show where each van replanned.

Add `--html route.html` to keep the page at a chosen location. By default the CLI prints a temporary HTML path. Add `--no-open` to run headlessly, or combine both flags to export a replay without opening it. Batch benchmarks run without opening browser tabs.

## Solve and verify a case

```sh
python3 -m rebalance solve docs/benchmarks_v2/cases/easy_daytime_s11.json \
  --output /tmp/solution.json --sheet /tmp/route-sheet.json
python3 docs/benchmarks_v2/benchmark.py evaluate \
  docs/benchmarks_v2/cases/easy_daytime_s11.json /tmp/solution.json
```

Use `--method greedy` on the solve command for the baseline. The solution JSON follows the evaluator’s submission schema. Every van has a route, including idle vans, and every stop has an `edge_ids` list (empty when already at the station). The sheet adds departure, arrival, leg duration, pickup/drop quantity, load after service, fleet totals and final station stocks.

To look for a shorter plan subject to the optimized solver's finish time, use the optional hybrid method. Its ACO candidates go through the same independent evaluator. The default method is `optimized`.

```sh
python3 -m rebalance solve docs/benchmarks_v2/cases/easy_daytime_s11.json --method hybrid
```

See the [comparison of speed, peak memory and route quality](experiments/PLANNER_COMPARISON.md) for the incremental solver, hybrid and OR-Tools GLS.

## How the planner works

1. **Model the city.** A road is directed and has a length in km and a travel time for each period. Stations specify current and target stock. Vans begin empty, may carry up to ten scooters, and can finish at their last delivery. Transfers are instantaneous, traffic weights stay fixed within a period, and road closures persist.
2. **Construct two plans.** The supplied greedy heuristic serves deficits in decreasing order, choosing the van and source with the earliest delivery, then the best km per scooter. Our second construction gives the next available van the closest pickup or drop it can serve. It reserves each quantity against the remaining imbalance. Pickups only draw from original surpluses and drops only fill original deficits, so vans can execute their reservations in parallel.
3. **Find road paths.** Dijkstra on directed adjacency lists uses period travel time for the greedy baseline. Distance-oriented candidates minimize km, then break ties by travel time. The router caches a shortest-path tree for each origin and set of closed roads.
4. **Improve stop order.** Search both constructions for up to eight rounds. Try moving an adjacent, equal-quantity pickup/drop pair to another van, then shift individual stops within each van’s route. Score changed routes on the initially open graph. Check prefix loads, final empty load and nominal deadline.
5. **Select by verified outcomes.** Dispatch and replay the baseline, the two distance-routed seeds, and their improved variants. The course evaluator checks each candidate’s explicit road paths, stock, capacity and deadline. Keep the complete candidate with the lowest total distance, using makespan to break distance ties. If all tried candidates fail, the command exits with an error. This bounded heuristic has no optimality guarantee.
6. **Dispatch online.** A simulated clock releases closure messages before any new road entry at that time. The dispatcher receives the current closures and the committed stop plan. A van already on a road finishes that traversal. At a junction it replaces a blocked path suffix while keeping its cargo and completed stops. The benchmark compares candidates after replay on the supplied scenario. The separate live demo commits its plan before connecting the message feed.

The planner is in [planner.py](rebalance/planner.py) and [search.py](rebalance/search.py). The [router](rebalance/routing.py) and [dispatcher](rebalance/dispatch.py) implement the road-level decisions. The supplied [benchmark package](docs/benchmarks_v2) provides the greedy allocator, evaluator, manifest, and test inputs.

## Benchmark results

Both methods completed all 1,000 manifest cases by their deadlines, with zero unmet demand and empty vans. Columns show arithmetic means per scenario. Distance is the sum across vans. Makespan is the finish time of the last van.

| Group | Cases | Greedy km | Greedy min | Optimized km | Optimized min |
| --- | ---: | ---: | ---: | ---: | ---: |
| Easy | 331 | 18.39 | 24.99 | 9.71 | 17.26 |
| Medium | 330 | 71.80 | 61.83 | 30.89 | 34.49 |
| Hard | 330 | 216.46 | 112.10 | 75.12 | 55.33 |
| Controls | 9 | 2.96 | 5.33 | 2.80 | 5.78 |
| **All** | **1,000** | **101.24** | **65.71** | **38.22** | **35.41** |

Total distance fell by **62.25%**. The optimized plan used fewer km in 992 cases and matched the baseline in eight. It finished later in 52 cases. For example, on `easy_daytime_s11` distance fell from 18.30 to 11.19 km while makespan rose from 22.96 to 23.46 min.

Both columns use explicit paths from this project’s router, the same scenarios and the unmodified v2 evaluator. The greedy column uses the supplied greedy stop allocation with fastest-path dispatch. The supplied stop-only CSV uses the evaluator’s router, which searches again at every junction. Its metrics differ from this explicit greedy run on 15 cases.

## Reproduce the results

```sh
python3 -m unittest discover -s docs/benchmarks_v2 -p 'test_*.py' -v
python3 -m unittest discover -s tests -v
python3 -m rebalance benchmark --output-dir /tmp/antihype-results
```

The benchmark verifies manifest SHA-256 checksums before solving. [metrics.csv](results/metrics.csv) contains one row per scenario and method. [routes.jsonl.gz](results/routes.jsonl.gz) contains both methods’ full allocation and timed route sheets, one JSON record per scenario. To inspect one archived solution:

```sh
python3 - <<'PY'
import gzip, json
with gzip.open("results/routes.jsonl.gz", "rt") as records:
    for line in records:
        case = json.loads(line)
        if case["case_id"] == "easy_daytime_s11":
            print(json.dumps(case["optimized"], indent=2))
            break
PY
```

## External benchmarks

The optimized planner completed all 51 adapted Sabancı, HKU and CitiBike cases. Greedy completed 49. On those 49 matched cases, total distance fell by 50.71%. Two city road extracts supplied a further 24 live closure tests. The [external benchmark report](experiments/README.md) documents the source data, selection rules, modeled units, missed deadlines and reproduction commands.

## Defense

Open the [defense PDF](presentation/antihype.pdf) or its [editable HTML source](presentation/defense.html). Print the HTML to PDF in landscape with background graphics enabled to export an updated deck. The closure walkthrough on slide 5 corresponds to the interactive command above.
