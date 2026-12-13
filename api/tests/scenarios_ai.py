"""Dynamic CSP scenarios on the real road graph, without the API or the database. Usage: python3 tests/scenarios_ai.py"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ai import astar, csp

G = astar.load_graph()
now = datetime.now(timezone.utc)
cache = {}


def eta(unit, incident):
    key = (unit["id"], incident["id"])
    if key not in cache:
        cache[key] = astar.travel_time(G, csp.position(unit), csp.position(incident))[0]
    return cache[key]


def unit(id, lat, lon, level):
    return {"id": id, "latitude": lat, "longitude": lon, "support_level": level}


def incident(id, lat, lon, severity, waited_min=0):
    return {"id": id, "latitude": lat, "longitude": lon, "severity": severity,
            "created_at": now - timedelta(minutes=waited_min)}


def run(name, incidents, units):
    cache.clear()
    plan = csp.assign(incidents, units, eta)
    print(name)
    for i in incidents:
        etas = ", ".join(f"unit {u['id']} {eta(u, i) / 60:.1f} min" for u in units)
        print(f"  incident {i['id']} (sev {i['severity']}) -> {plan.get(i['id'], 'pending')}   [{etas}]")
    print()


SALDANHA = (38.7340, -9.1450)
LUMIAR, BAIXA, BENFICA = (38.7700, -9.1600), (38.7139, -9.1394), (38.7510, -9.2000)

run("No suitable unit: severity 1 needs an advanced unit",
    [incident(1, *LUMIAR, 1), incident(2, *BAIXA, 3)], [unit(10, *SALDANHA, "basic")])

for waited in (0, 65):
    run(f"Aging: severity 5 waiting {waited} min vs a new severity 4",
        [incident(1, *BAIXA, 4), incident(2, *BENFICA, 5, waited)], [unit(10, *SALDANHA, "basic")])
