"""Present the same normalized results in a terminal, a file or a spreadsheet."""

import csv
import io
from html import escape

METRICS = ("IOPS", "MiB/s", "P50 ms", "P99 ms", "P99.9 ms")
NOTE = (
    "Completion latency in ms. Pooled bins combine JSON+ histograms. "
    "Worst job is the highest per-job percentile, not a pooled percentile. "
    "A dash means unavailable. Throughput assumes concurrent jobs."
)


def analysis_table(runs):
    headers = ("Run", "I/O", "Jobs", *METRICS, "Latency basis")
    rows = [
        (name, direction, r.sources, r.iops, r.mib_s, *r.latency_ms, r.method)
        for name, data in runs.items()
        for direction, r in data.items()
    ]
    return headers, rows


def comparison_table(before, after):
    if before.keys() != after.keys():
        raise ValueError("run paths differ. Match relative filenames or compare two files directly")
    rows = []
    for name, a in before.items():
        b = after[name]
        if a.keys() != b.keys():
            raise ValueError(f"{name}: I/O directions differ")
        for direction, base in a.items():
            new = b[direction]
            if base.sources != new.sources:
                raise ValueError(f"{name}: active job counts differ for {direction}")
            metrics_a = base.iops, base.mib_s, *base.latency_ms
            metrics_b = new.iops, new.mib_s, *new.latency_ms
            for i, (metric, x, y) in enumerate(zip(METRICS, metrics_a, metrics_b)):
                basis = "rate" if i < 2 else base.method
                comparable = i < 2 or base.method == new.method
                if not comparable:
                    basis = f"{base.method} / {new.method} (unpaired)"
                change = (y / x - 1) * 100 if comparable and x and y is not None else None
                rows.append((name, direction, metric, x, y, change, basis))
    return ("Run", "I/O", "Metric", "Baseline", "Candidate", "Delta %", "Basis"), rows


def printable(value):
    return "".join(ch if ch.isprintable() else " " for ch in str(value))


def display(header, value):
    if value is None:
        return "—"
    if header == "Delta %":
        return f"{value:+.2f}%"
    if isinstance(value, float):
        if 0 < abs(value) < 0.001:
            return f"{value:.3g}"
        return f"{value:,.3f}".rstrip("0").rstrip(".")
    return printable(value)


def csv_cell(value):
    if isinstance(value, str):
        text = printable(value)
        return "'" + text if text.lstrip().startswith(("=", "@", "+", "-")) else text
    return value


def render(title, table, fmt, note=NOTE):
    headers, rows = table
    if fmt == "csv":
        buf = io.StringIO(newline="")
        writer = csv.writer(buf)
        writer.writerow(headers)
        writer.writerows([csv_cell(v) for v in row] for row in rows)
        return buf.getvalue()
    lines = [[display(h, v) for h, v in zip(headers, row)] for row in rows]
    if fmt == "html":
        return html_report(title, headers, lines, note)
    if fmt == "markdown":

        def md(s):
            return (
                escape(s, quote=False).replace("\\", "\\\\").replace("|", "\\|").replace("[", "\\[")
            )

        block = [
            "| " + " | ".join(map(md, row)) + " |"
            for row in [headers, ["---"] * len(headers), *lines]
        ]
        return f"# CephBenchLens · {title}\n\n" + "\n".join(block) + f"\n\n{note}\n"
    widths = [max(map(len, col)) for col in zip(headers, *lines)]
    block = [
        "  ".join(v.ljust(w) for v, w in zip(row, widths)).rstrip()
        for row in [headers, ["─" * w for w in widths], *lines]
    ]
    return f"CephBenchLens · {title}\n\n" + "\n".join(block) + f"\n\n{note}\n"


def html_report(title, headers, lines, note):
    head = "".join(f'<th scope="col">{escape(h)}</th>' for h in headers)
    body = []
    for row in lines:
        cells = []
        for h, value in zip(headers, row):
            style = ""
            if h == "Delta %" and value not in ("—", "+0.00%", "-0.00%"):
                higher = row[2] in METRICS[:2]
                style = ' class="gain"' if higher == value.startswith("+") else ' class="loss"'
            cells.append(f"<td{style}>{escape(value)}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>CephBenchLens · {escape(title)}</title>
<style>
:root {{color-scheme:light; font:16px system-ui;color:#132c39;background:#f2f6f7}}
main {{max-width:1170px;margin:6vh auto;padding:0 3vw}}
header {{display:flex;align-items:center;justify-content:space-between;font-weight:700}}
header span {{letter-spacing:.13em;font-size:.73rem;color:#426573}}
b {{color:#007265}} h1 {{font-size:clamp(1.8rem,4vw,3rem);letter-spacing:-.04em}}
section {{overflow:auto;border:1px solid #d3dfe2;border-radius:14px}}
table {{border-collapse:collapse;background:white;width:100%;font-size:.91rem;white-space:nowrap}}
td,th {{text-align:right;padding:1em;border-bottom:1px solid #e4e9ec;font-variant-numeric:tabular-nums}}
th {{background:#143442;color:white;font-size:.84rem}}
:is(td,th):nth-child(-n+2),:is(td,th):last-child {{text-align:left}}
tr:nth-child(even) {{background:#f8fafb}} tr:hover {{background:#e8f5f1}}
.gain {{color:#00725b;font-weight:bold}} .loss {{color:#ae391d;font-weight:bold}}
p {{color:#45616a;max-width:85ch;line-height:1.6;font-size:.93rem}}
@media print {{section {{overflow:visible}} table {{font-size:9pt}} td,th {{padding:4pt;color:black}}}}
</style>
<main><header><strong>CephBench<b>Lens</b></strong><span>OFFLINE · {len(lines)} ROWS</span></header>
<h1>{escape(title)}</h1>
<section><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></section>
<p>{escape(note)}</p></main></html>
"""
