"""Read one fio result per file. Never infer concurrency from filenames."""

import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

PERCENTILES = (50, 99, 99.9)
DIRECTIONS = ("read", "write", "trim")


@dataclass(frozen=True)
class Result:
    sources: int
    iops: float
    mib_s: float
    latency_ms: tuple[float | None, ...]
    method: str


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("expected a numeric metric")
    if value < 0 or not math.isfinite(value):
        raise ValueError("negative or non-finite metric")
    return value


def obj(value):
    if not isinstance(value, dict):
        raise TypeError("expected a JSON object")
    return value


def load_json(file):
    try:
        return json.loads(file.read_text(encoding="utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid JSON ({exc})") from exc


def files(path: Path):
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise ValueError(f"{path}: not a file or directory")
    found = sorted(p for p in path.rglob("*.json") if p.is_file() and not p.is_symlink())
    if not found:
        raise ValueError(f"{path}: no JSON files")
    return found


def samples(file):
    doc = obj(load_json(file))
    remote = "client_stats" in doc
    jobs = doc.get("client_stats" if remote else "jobs")
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("expected a non-empty fio jobs or client_stats list")
    groups = set()
    for job in jobs:
        obj(job)
        if remote and job.get("jobname") == "All clients":
            continue
        groups.add(number(job.get("groupid", 0)))
        if len(groups) > 1:
            raise ValueError(
                "multiple reporting groups: split sequential phases into separate runs"
            )
        if number(job.get("error", 0)):
            raise ValueError("fio job reported an I/O error")
        if not any(key in job for key in DIRECTIONS):
            raise ValueError("job has no read/write/trim sections")
        for direction in DIRECTIONS:
            if direction not in job:
                continue
            section = obj(job[direction])
            if not section:
                continue
            iops = number(section.get("iops"))
            if "bw_bytes" in section:
                bw = number(section["bw_bytes"]) / 2**20
            else:
                bw = number(section.get("bw")) / 1024
            count = number(section.get("total_ios", 0))
            if iops or bw or count:
                yield direction, iops, bw, latency(section)


def latency(section):
    # Convert every latency axis to milliseconds before combining distributions.
    for key, scale in (("clat_ns", 1e6), ("clat_us", 1e3), ("clat_ms", 1)):
        if key in section:
            values = obj(section[key])
            break
    else:
        return {}, {}
    bins = Counter()
    for bucket, count in obj(values.get("bins", {})).items():
        if type(count) is not int or count < 0:
            raise ValueError("invalid histogram count")
        bins[number(float(bucket)) / scale] += count
    if bins and (not bins.total() or bins.total() != values.get("N", bins.total())):
        raise ValueError("incomplete latency histogram")
    points = {
        number(float(k)): number(v) / scale for k, v in obj(values.get("percentile", {})).items()
    }
    return bins, points


def quantiles(histogram):
    # Nearest rank on fio's bucket representatives, with integer thresholds.
    total = histogram.total()
    result = []
    seen = 0
    for bucket, count in sorted(histogram.items()):
        seen += count
        while len(result) < len(PERCENTILES) and seen * 1000 >= total * round(
            PERCENTILES[len(result)] * 10
        ):
            result.append(bucket)
    return result


def summarize(parts):
    histograms = [item[2][0] for item in parts]
    if all(histograms):
        merged = Counter()
        for hist in histograms:
            merged.update(hist)
        values, method = quantiles(merged), "pooled bins"
    else:
        # Standard JSON cannot reconstruct the pooled distribution.
        detail = [
            dict(zip(PERCENTILES, quantiles(h))) if h else points for _, _, (h, points) in parts
        ]
        values = [
            max(d[p] for d in detail) if all(p in d for d in detail) else None for p in PERCENTILES
        ]
        method = "worst job" if len(parts) > 1 else "reported"
        if all(v is None for v in values):
            method = "unavailable"
    return Result(
        len(parts),
        number(math.fsum(x[0] for x in parts)),
        number(math.fsum(x[1] for x in parts)),
        tuple(values),
        method,
    )


def run(group):
    parts = {d: [] for d in DIRECTIONS}
    for file in group:
        try:
            rows = list(samples(file))
            if not rows:
                raise ValueError("no active I/O")
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"{file.name}: {exc}") from exc
        for direction, iops, bw, lat in rows:
            parts[direction].append((iops, bw, lat))
    return {d: summarize(items) for d, items in parts.items() if items}


def analyze(path, clients=False):
    inputs = files(path)
    if clients:
        return {"combined": run(inputs)}
    if path.is_file():
        return {path.name: run(inputs)}
    return {str(file.relative_to(path)): run([file]) for file in inputs}
