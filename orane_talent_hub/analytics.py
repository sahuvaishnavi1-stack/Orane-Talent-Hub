"""Analytics computed live from current records, plus CSV export."""
from __future__ import annotations
import csv
from collections import defaultdict
from .models import STAGES, Store


def pipeline_counts(st: Store) -> dict[str, int]:
    out = {s: 0 for s in STAGES}
    for c in st.cands.values():
        out[c.stage] += 1
    return out


def source_effectiveness(st: Store) -> list[dict]:
    agg: dict[str, list] = defaultdict(lambda: [0, 0, 0])  # apps, hires, days
    for c in st.cands.values():
        a = agg[c.source]
        a[0] += 1
        if c.stage == "Hired" and c.hired_on:
            a[1] += 1
            a[2] += (c.hired_on - c.applied_on).days
    return [{"source": s, "applications": a, "hires": h,
             "conversion_pct": round(h / a * 100, 1) if a else 0.0,
             "avg_days_to_hire": round(d / h, 1) if h else 0.0}
            for s, (a, h, d) in sorted(agg.items())]


def department_fill_rates(st: Store) -> list[dict]:
    agg: dict[str, list] = defaultdict(lambda: [0, 0])
    for r in st.reqs.values():
        if r.status in ("Open", "Filled"):
            agg[r.department][0] += r.openings
            agg[r.department][1] += r.filled_openings
    return [{"department": d, "openings": o, "filled": f,
             "fill_rate_pct": round(f / o * 100, 1) if o else 0.0} for d, (o, f) in sorted(agg.items())]


def export_csv(st: Store, report: str, path: str) -> str:
    rows = {"pipeline": lambda: [{"stage": k, "count": v} for k, v in pipeline_counts(st).items()],
            "sources": lambda: source_effectiveness(st),
            "departments": lambda: department_fill_rates(st)}[report]()
    fields = list(rows[0]) if rows else ["empty"]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return path
