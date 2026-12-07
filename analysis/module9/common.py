"""Read-only Pi-Py trace analysis helpers (Python standard library)."""
from __future__ import annotations
import csv
import math
from datetime import datetime
from pathlib import Path


def to_float(value):
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (ValueError, TypeError):
        return None


def to_bool(value):
    return str(value).strip().lower() in ('true', '1', 'yes')


def load_trace(path):
    rows = []
    with Path(path).open(newline='', encoding='utf-8-sig') as handle:
        for row in csv.DictReader(handle):
            try:
                t = datetime.fromisoformat(row['timestamp'])
            except (KeyError, ValueError):
                continue
            t1, t2 = to_float(row.get('temp1')), to_float(row.get('temp2'))
            if t1 is None or t2 is None:
                continue
            row = dict(row)
            row['_time'] = t
            row['_t1'] = t1
            row['_t2'] = t2
            rows.append(row)
    rows.sort(key=lambda r: r['_time'])
    # Dedup timestamp to avoid over-weighting repeated reads of the status file.
    return list({r['_time']: r for r in rows}.values())


def linear_slope(x, y):
    if len(x) < 3 or len(set(x)) < 3:
        raise ValueError('Need 3 distinct timestamped observations')
    mean_x = sum(x) / len(x)
    mean_y = sum(y) / len(y)
    denom = sum((z - mean_x) ** 2 for z in x)
    if denom <= 0:
        raise ValueError('Degenerate time series')
    return sum((a - mean_x) * (b - mean_y) for a, b in zip(x, y)) / denom


def seconds_since_start(rows):
    origin = rows[0]['_time']
    return [(r['_time'] - origin).total_seconds() for r in rows]
