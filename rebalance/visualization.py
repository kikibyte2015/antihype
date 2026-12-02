"""Generate an offline HTML replay from a verified solver run."""

import json
from pathlib import Path
import sys
import tempfile
import webbrowser


TEMPLATE = Path(__file__).resolve().parents[1] / "presentation" / "vizualizator.html"
DATA_SLOT = '<script id="run-data" type="application/json">'


def visualize(case, solution, replay, method, *, html=None, open_browser=True, events=None):
    if html is None and not open_browser:
        return
    states = {route["truck_id"]: dict(route, reroutes=list(route["reroutes"])) for route in replay["routes"]}
    for truck in case["trucks"]:
        states[truck["id"]]["node"] = truck["start_node_id"]  # position of an idle van
    metrics = {key: replay[key] for key in ("complete", "unmet_target", "target_coverage",
                                             "distance_km", "makespan_minutes", "vehicle_minutes")}
    metrics["reroute_count"] = None  # Explicit paths alone don't record replanning decisions.
    if events is not None:
        replans = [event for event in events if event["kind"] == "replan"]
        for event in replans:
            states[event["truck_id"]]["reroutes"].append(
                {"at_minute": event["minute"], "node_id": event["node"]})
        metrics["reroute_count"] = len(replans)
    payload = dict(case=case, solution=solution, method=method, states=states, metrics=metrics)
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    template = TEMPLATE.read_text(encoding="utf-8")
    slot = DATA_SLOT + "</script>"
    if template.count(slot) != 1:
        raise ValueError("The visualizer template needs exactly one empty run-data script.")
    page = template.replace(slot, DATA_SLOT + data + "</script>", 1)
    if html is None:
        with tempfile.NamedTemporaryFile(mode="w", prefix="antihype-", suffix=".html",
                                         encoding="utf-8", delete=False) as stream:
            stream.write(page)
            html = Path(stream.name)
    else:
        html = html.resolve()
        if html == TEMPLATE or html.suffix.lower() not in (".html", ".htm"):
            raise ValueError("Choose a separate .html file for the replay")
        html.parent.mkdir(parents=True, exist_ok=True)
        html.write_text(page, encoding="utf-8")
    print(f"Route replay: {html}", file=sys.stderr)
    if open_browser and not webbrowser.open_new_tab(html.as_uri()):
        print("Open the saved replay in your browser.", file=sys.stderr)
