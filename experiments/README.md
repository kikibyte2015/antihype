# External benchmark results

The optimized planner completed **51 of 51** adapted station-rebalancing cases. Greedy completed **49 of 51**. Each successful plan reached every station target, stayed inside the deadline and capacity limits, and finished with empty vans. Both methods used explicit paths and the same course evaluator.

## Distance and completion time

The means in this table use only cases where **both** methods completed. The paired column gives that denominator. The reduction is computed from summed fleet distance on those same cases. Makespan is the last van’s finish time in minutes.

| Adapted source | Attempted | Paired | Greedy km | Optimized km | Greedy min | Optimized min | Distance reduction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Sabancı EMDRBS | 20 | 19 | 188.02 | 84.75 | 106.76 | 67.06 | 54.92% |
| HKU SDTBRP | 10 | 9 | 55.05 | 25.58 | 66.89 | 42.78 | 53.54% |
| NYC CitiBike BBSS | 21 | 21 | 81.81 | 48.15 | 88.19 | 69.19 | 41.14% |
| **All** | **51** | **49** | **118.08** | **58.20** | **91.48** | **63.51** | **50.71%** |

The course evaluator rejected greedy on Sabancı instance 22 and HKU instance v2n50 for crossing their deadlines. The optimized plans achieved **394.12 km / 209.72 min** against a 540-minute deadline and **52.69 km / 82.03 min** against a 180-minute deadline, respectively. Both failures appear in the results with blank metrics. The experiment retains all selected cases regardless of outcome. [Per-case metrics](../results/external/metrics.csv) · [Both methods’ timed route sheets and failure records](../results/external/routes.jsonl.gz)

## Which inputs were tested?

All allocation tests use an overnight weekday slot, empty ten-scooter vans, instantaneous service, and open routes starting at the depot. Each positive off-diagonal matrix entry becomes a directed station-to-station edge. A path can pass through another station without serving it. Matrix edges describe travel between stations and have no underlying street geometry. No closure or time-of-day traffic observations are supplied in these runs.

For every matrix test a constant **24 km/h** supplies the missing metric. For Sabancı the distance matrix is interpreted in metres and the travel times are modeled. For HKU and CitiBike the matrix provides time and **kilometres are modeled**. This speed assumption makes distance proportional to travel time on each edge. Summed distance and parallel fleet makespan can still reward different allocations. These numbers compare two planners on identical projections of the sources. The publishers’ original optimization results concern different operating rules.

- **Sabancı EMDRBS.** Read all 22 numbered instances from Koca and Sharafi. Use the signed scooter demand as the required inventory change, with positive values representing deliveries in this projection. Keep every non-depot quantity and directed distance for each included instance. Model five vans and a 540-minute deadline. Omit battery demand and weight constraints. Instances 20 and 21 require at least 251 and 349 scooters respectively, so their full station demands exceed the course limit of 200. This experiment measures the routing of scooters alone. The paper’s reported saving from coordinating battery swaps answers a different question. [Dataset](https://research.sabanciuniv.edu/id/eprint/52929/)
- **HKU SDTBRP.** Use Mingxuan Chen’s Dataset_1 series with 10, 15, 19, 25 and 50 nodes, two or three vans, and source suffix `_20_10800_false_M`. Keep the published e-bike surpluses and deficits, depot, vehicle count, travel times in seconds and three-hour budget. Use the course capacity of ten in place of twenty. Conventional-bike demand, penalties and charging are outside the projection. The HKU source and its adapted records are subject to CC BY-NC 4.0. [HKU dataset and license](https://doi.org/10.25442/hku.25299145) · [License terms](https://creativecommons.org/licenses/by-nc/4.0/)
- **CitiBike BBSS.** Use the published 40-station NYC snapshots for all 21 Monday–Friday dates in September 2013. For each file, take the longest station prefix for which both total current stock and total target stock fit within 200. Preserve those stations’ current and target counts and both directions of the corresponding travel matrix. The BBSS layout puts the depot in the last matrix row and column. The adapter moves both to index zero. Use three vans and a 540-minute night. These are districts drawn from the authors’ snapshots. The original instances cover a larger fleet. [Urli’s paper](https://arxiv.org/abs/1312.3971) · [Published instances](https://bitbucket.org/tunnuz/citibike-nyc-sept-13/) · [CitiBike instance license](CitiBike-LICENSE.txt) · [TU Wien format description in the benchmark archive](https://ac.tuwien.ac.at/files/resources/instances/bbss/bench2.tar.gz)

**Depot inventory.** When only a signed quantity is supplied, set current stock to the required pickup and target stock to the required delivery. For the selected CitiBike stations use the original stock columns. In all three sources the experiment sets fleet inventory to the largest of 150, the sum of station stocks, and the sum of station targets. The depot holds the balance at start and finish. This preserves the requested change at every selected station and models an explicit source or sink when station changes do not sum to zero. Any idle scooters at the depot count toward the fleet total.

## Road-network and re-planning tests

Four fixed locations per city define 12 ordered trips. For each trip the dispatcher plans the route and enters its first road with one scooter. The test then closes the middle road of that route in both directions. The van finishes the committed traversal and replans at its next junction. An independent Dijkstra implementation from the course evaluator checks the original cost and the minimum remaining cost after the closure. The test also checks path continuity, closed-edge exclusion, the committed first road and final empty cargo.

| Street extract | Nodes | Directed arcs | Initial paths verified | Detours verified |
| --- | ---: | ---: | ---: | ---: |
| New York, DIMACS distance graph | 6,068 | 20,506 | 12 | 12 |
| Karlsruhe, KIT OpenStreetMap graph | 10,187 | 16,792 | 12 | 12 |

All 24 closures increased route cost. The road test uses each graph’s native weight and reports no fleet benchmark score. Trips stay within the extracted street network. The New York bounding box is longitude −74.03 to −73.94 and latitude 40.69 to 40.80. Karlsruhe uses longitude 8.38 to 8.44 and latitude 48.99 to 49.02. Query coordinates and the extraction code are in [roads.py](roads.py). [Per-trip results](../results/external/road-checks.csv)

The New York test uses the Graphty-format mirror of the Ninth DIMACS Challenge’s NY distance graph. The original download returned HTTP 404. The loader verifies the mirror checksum and full source dimensions of **264,346 nodes and 733,846 arcs** before extracting the city region. The Karlsruhe test uses KIT’s OSRM car-profile conversion of the October 2014 OpenStreetMap extract, © OpenStreetMap contributors. [DIMACS Challenge](https://www.diag.uniroma1.it/~challenge9/download.shtml) · [NY mirror and provenance](https://graphty.app/docs/cytoscape-extensions/reference/graphs.html) · [KIT road graphs](https://algo.iti.kit.edu/resources/roadgraphs.php) · [OpenStreetMap attribution](https://www.openstreetmap.org/copyright)

## Sources screened out

- **Li & Lim PDPTW.** All 56 files in the 100-task archive contain at least one indivisible shipment exceeding ten units. Their headers specify 25 available vehicles with capacities of 200, 700 or 1,000. The task also requires each shipment’s paired pickup and delivery to occur on the same vehicle within time windows. Scooter inventory is interchangeable and can be split between vans. Relaxing those rules would invalidate a comparison to the published best-known solutions. [SINTEF benchmark and instance files](https://www.sintef.no/projectweb/top/pdptw/li-lim-benchmark/)
- **Dynamic BlueBikes study.** The policy directs a single truck under stochastic rental demand, with charging and service availability among the outcomes. It supplies no equivalent test of a surprise road closure during a committed trip. The road-network experiment above tests that behavior directly. [Scarpel et al.](https://arxiv.org/abs/2605.14501)

## Reproduce

Run from the repository root with Python 3.9 or later. These experiments use the standard library. The downloads total about 220 MB. Each runner verifies the pinned SHA-256 digests before reading inputs. The raw archives stay outside the repository.

```sh
data_dir=/tmp/antihype-external
mkdir -p "$data_dir"
curl -fL 'https://research.sabanciuniv.edu/id/eprint/52929/1/KocaSharafi-EMDRBS-DataSet.zip' -o "$data_dir/emdrbs.zip"
curl -fL 'https://ndownloader.figshare.com/files/44715163' -o "$data_dir/hku.zip"
curl -fL 'https://bitbucket.org/tunnuz/citibike-nyc-sept-13/get/ea1d32b215cb965325801084a97ce73145f8a585.zip' -o "$data_dir/citibike.zip"
curl -fL 'https://graphty.app/data/graph-samples/v1/road-ny.gsnp.gz' -o "$data_dir/road-ny.gsnp.gz"
curl -fL 'https://i11www.iti.kit.edu/extra/free_roadgraphs/osm-bawu.zip' -o "$data_dir/osm-bawu.zip"
python3 -m experiments.external "$data_dir" /tmp/antihype-external-results
python3 -m experiments.roads "$data_dir" /tmp/antihype-external-results/road-checks.csv
```

The [ant-colony experiment](ANT_COLONY.md) compares stochastic allocation with the current optimized planner on these 51 cases and the course suite.
