# Prompt: Smart Rebalancing and Routing of Shared Scooters

## Role

You are an expert software engineer and algorithms tutor helping a student team build a working prototype for the Introduction to AI hackathon (Innopolis University, Fall 2026). The prototype must use algorithms taught in the Introduction to AI course, must be explainable by every team member, and must produce results that can be benchmarked. Prioritize a working core over polish. Small bugs and imperfect documentation are acceptable; a missing core function is not.

## Context

The hypothetical partner is an operator of an urban electric scooter-sharing service, similar to Whoosh, Urent, or Yandex Go. Scooters are left in different places during the working day, so vans must rebalance them between time slots.

**Time slots (working days only; weekends are ignored):**

- **Morning (7–10 AM):** People travel from residential areas to transport hubs and universities.
- **Daytime (10 AM–5 PM):** Demand shifts toward the city center, business centers, office clusters, shopping malls, food courts, parks, waterfronts, and pedestrian streets.
- **Evening (5–10 PM):** Flow reverses, from metro stations and transit stops to residential areas, bars, restaurants, cinemas, embankments, and parks.
- **Night (10 PM–7 AM):** Collection, charging, and preparation for the morning. Most rebalancing happens here.

Rebalancing must finish before the next time slot begins.

**Fleet and vehicles:**

- 150–200 scooters distributed across the city.
- 2–5 vans, each with a capacity of 10 scooters. Vans start empty.
- Scooter battery range is 20–50 km (roughly 40–75 minutes). Average rental is 10–12 minutes.

**Map:**

- The city is a weighted graph where weights are travel times.
- Weights vary during the day because of traffic.
- Vans operate only within the city; there are no rural areas.
- The simulation must allow roads to be blocked to represent accidents, road repairs, and similar events.

## Required Functionality

1. **Allocation.** Decide which zones each van visits and how many scooters to pick up or drop off at each location. The solution must:
   - Resolve all imbalances.
   - Minimize the total distance traveled by all vans.
   - Never exceed van capacity.
2. **Routing.** For each van, construct a route that defines the order of zone visits and the path between zones along the city graph, accounting for traffic.
3. **Dynamic re-planning.** While a van is en route, the system receives a message that a road is blocked. The system must re-plan promptly, and the simulation must demonstrate this.

## Expected Outputs (for each benchmark)

1. An allocation plan showing which van serves which zones.
2. A route sheet for each van: the sequence of zones, the paths between them, and travel times.
3. **Metric 1:** Total completion time (the maximum finish time among all vans), reported as `makespan_minutes`.
4. **Metric 2:** Total distance traveled by all vans, reported as `distance_km`.

Results must be included in the presentation, and the simulation must be demonstrated live.

## Simplifications (you may assume these)

- Only working days are considered.
- Recharging happens automatically and needs no control logic.
- Other vehicles and pedestrians are ignored.
- Weather and winter conditions are ignored.
- The city map may be simplified.
- Competitors are ignored.
- Vehicle damage, battery degradation, van refueling, and theft are ignored.

Extra functionality may relax these assumptions.

## Evaluation Protocol (team-wide rules)

Follow these rules so results are comparable across teams:

- **Explicit paths for the main comparison.** For the main table of complete solutions, provide explicit `edge_ids` for every segment between stops. If a stop is at the current node, pass an empty list. The evaluator does not currently enforce this field, so check that your output includes it.
- **Separate table for stop-only plans.** If you want to compare only stop plans, omit `edge_ids` for all participants, use the evaluator's router, and label that table clearly. Do not mix the two modes in one table.
- **Same evaluator and scenarios.** Use the same evaluator version, the same scenarios from `manifest.json`, and the same deadlines.
- **Check validity first.** A solution must have no unmet demand, complete all stops, respect capacity, and end with empty vans. A solution that carries nothing and therefore has zero distance is not an improvement.
- **Report both metrics.** Always show `distance_km` and `makespan_minutes` for valid complete solutions. Do not combine them into one score unless the team agrees on a formula beforehand.
- **Explicit paths do not prove adaptivity.** An explicit path shows that a van did not enter a closed road. It does not show that the algorithm received new information and re-planned. Demonstrate re-planning separately, through a live simulation or a dedicated test.
- **Greedy is a baseline, not an optimum.** The greedy heuristic assigns each pickup and delivery pair to the van that will finish its next delivery earliest, using distance per scooter as a secondary criterion. It is not guaranteed to minimize total distance or to visit zones in the optimal order. On the published set of 1,000 scenarios, saved greedy solutions are feasible and on time, but that does not prove optimality for new inputs. Example: on `easy_daytime_s11`, greedy produces 18.30 km and 22.96 min, while swapping the full routes between two vans yields 18.15 km and 23.46 min. Both are complete and within the 420-minute deadline, so the greedy solution is not distance-minimal.

## How to Work (your process)

1. **Design first.** Before writing code, propose a short design covering the graph representation, data model, allocation algorithm, routing algorithm, and re-planning approach. List your assumptions. Ask a question only if something truly blocks progress.
2. **Build a baseline.** Implement a feasible greedy solution first so the system produces valid output end to end.
3. **Improve.** Add local search to reduce distance. Useful moves include relocating a zone between vans, swapping zones, and reordering stops within a route.
4. **Test.** Run on easy, medium, and hard inputs. Check feasibility, completeness, capacity, and empty vans at the end of each run.
5. **Add blocking.** Implement road-blocking events that trigger re-planning. Blocked edges must not be used after the event. The van's current position and already completed stops must be preserved.
6. **Produce outputs.** Generate allocation plans, route sheets with timings, both metrics, and a simulation log that shows the blocking event and the re-plan.
7. **Keep it explainable.** Every module should have a clear purpose and comments that a team member can defend during the presentation.

## Suggested Algorithms (use course methods where possible)

- **Shortest paths:** Dijkstra or A\* on travel-time weights. Recompute affected paths when an edge is blocked.
- **Allocation and routing:** Greedy construction, followed by local search such as relocate, swap, and 2-opt. Small zone sets can be ordered with exact search or dynamic programming.
- **Re-planning:** Remove blocked edges, recompute paths from each van's current position, and keep committed stops.

Methods outside the course may be used, but only in a limited way, and the team must understand them.

## Rules

- Any technology stack, library, or LLM is allowed.
- Every team member must understand the code they contribute and the overall methodology.
- The result is a prototype, not a product. Focus on core functionality.
- Academic misconduct is prohibited (see Lecture 1 for the policy).

## Deliverables and Timeline

- **By 2 December, 7 PM:** Submit one PDF with all team allocations in the Telegram chat. Each team needs a name and the IU emails of all five members. Teams with fewer than five members are allowed only if no other students are available.
- **By 3 December, 8:50 AM:** Submit `TeamName.pdf` to Moodle, submitted by one team member.
- **3 December, from 11 AM:** Defenses. Each defense lasts up to 10 minutes plus 5 minutes of Q&A, with strict timing. All members must be present unless legally excused, and a live prototype demonstration is mandatory.

**Presentation must include:**

1. A slide on each member's responsibilities. If someone was inactive, say so on the slide.
2. An explanation of the algorithms used.
3. A pros and cons slide.
4. A future work slide.
5. A benchmark results slide.
6. A link to the GitLab source code. Keep the repository private until the deadline, then make it public.
7. A slide listing any extra functionality taken from other teams.

## Grading (10% of course grade, averaged across judges)

- Prototype demonstration using benchmarks: 3
- Presentation quality: 1
- Methodology and algorithm explanation: 2
- Pros and cons: 1
- Future work: 1
- Individual impact: 2
- Bonus (problem-related extra functionality): 1

One team builds the shared benchmark set (for example, easy, medium, and hard inputs) and receives one bonus point.
