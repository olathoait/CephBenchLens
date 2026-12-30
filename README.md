# CephBenchLens

An offline command-line tool for comparing storage benchmarks. Feed it fio JSON
or JSON+ files from Ceph, local disks or other storage. It also summarizes
individual Ceph historic operation snapshots.

[![CI](https://github.com/olathoait/CephBenchLens/actions/workflows/ci.yml/badge.svg)](https://github.com/olathoait/CephBenchLens/actions/workflows/ci.yml)
[MIT license](LICENSE) · Python 3.10+ · Standard library at runtime

[Download v0.1.0](https://github.com/olathoait/CephBenchLens/releases/tag/v0.1.0) ·
[Share a result](https://github.com/olathoait/CephBenchLens/issues/new?template=field-feedback.yml)

![HTML report comparing two synthetic mixed 4 KiB workloads](docs/comparison.png)

*Example report from synthetic inputs. The read P99 falls from 2.6 to 1.85 ms.
The write P99 is shown separately, so improvements in one direction cannot
hide a regression in the other.*

## Try the synthetic examples

Clone this repository and run the commands below. No installation, cluster access,
SSH credentials or fio executable is needed.

```sh
git clone --branch v0.1.0 --depth 1 https://github.com/olathoait/CephBenchLens.git
cd CephBenchLens
python3 -m cephbenchlens analyze examples/baseline
python3 -m cephbenchlens compare examples/baseline examples/tuned
python3 -m cephbenchlens report examples/baseline -o baseline.html
python3 -m cephbenchlens compare examples/baseline examples/tuned --format html -o comparison.html
python3 -m cephbenchlens slowops examples/historic-ops.json --min-seconds 0.5
```

The mixed 4 KiB example has two simulated concurrent jobs. The baseline should
show 30,000 read IOPS, 12,200 write IOPS and 2.6 ms read P99. These numbers
only demonstrate the calculations.

## Install the CLI

Download the wheel and `SHA256SUMS` from the [release](https://github.com/olathoait/CephBenchLens/releases/tag/v0.1.0).
From the download directory on Linux or macOS, check the checksum and install
in an isolated environment. The CLI runs without network access.

```sh
shasum -a 256 -c SHA256SUMS
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --no-deps cephbenchlens-0.1.0-py3-none-any.whl
cephbenchlens --help
```

To build from a checkout instead, run `python -m pip install .` in the
environment. The build requires setuptools 77.0.3 or newer.

## Compare two Ceph RBD runs

Start with existing fio results. For concurrent clients, keep one directory
per run. In this example both clients used the same 4 KiB mixed workload
and ran at the same time within each run.

```text
before/
  client-1.json
  client-2.json
after/
  client-1.json
  client-2.json
```

```sh
cephbenchlens analyze before --clients
cephbenchlens compare before after --clients --format html -o rbd-comparison.html
cephbenchlens compare before after --format csv -o per-client.csv
```

Open `rbd-comparison.html` locally. Check the read and write rows separately.
Use the per-client CSV to investigate an outlier. If your files are separate
repetitions, omit `--clients` from every command to avoid adding their rates.

For an exported historic operations snapshot, run
`cephbenchlens slowops snapshot.json --min-seconds 1`. The count includes
operations lasting exactly one second.

## Input contract

- Supply one complete UTF-8 JSON document per file. Use fio's
  [JSON+ format](https://fio.readthedocs.io/en/latest/fio_doc.html#cmdoption-output-format)
  for latency histograms. Concatenated status updates and text logs are unsupported.
- A directory is searched recursively for `*.json`. Use a dedicated directory
  for each input type. Each file represents one independent run by default.
  Repetitions stay separate. Relative paths label the results.
- One file can have several concurrent `jobs` or `client_stats` entries.
  The aggregate client row is skipped to avoid counting it twice. Different
  reporting group IDs in one file are rejected. Split sequential phases first.
- For separate files from concurrent clients of **one** run, use `--clients`.
  Never use this option to combine sequential runs or different workloads.
  Confirm matching run windows yourself.
- Compare two files directly, or two directory trees with matching relative
  paths. With `--clients`, each directory becomes one combined run instead.
  The active directions and number of contributing job records per direction
  must match. Check block size, queue depth, duration, job grouping, hardware
  and workload mix before interpreting a difference.
- For `slowops`, supply a Ceph historic operations JSON object containing an
  `ops` array with a numeric `duration` in seconds per operation.
  The minimum is inclusive. Overlapping snapshots stay separate. No object
  or client descriptions are included. Cross-snapshot deduplication and
  correlation with fio timestamps are outside this preview.

## Reading the numbers

| Field | Meaning |
| --- | --- |
| Jobs | Active fio records for that direction, after any fio-side grouping |
| IOPS | Sum of concurrent job rates, separately for read, write and trim |
| MiB/s | Sum of bandwidth using bw_bytes divided by 2²⁰, falling back to bw divided by 1024 |
| Pooled bins | Merge completion-latency sample counts. Use nearest rank at P50, P99 and P99.9 on fio bucket representatives, converted to ms |
| Reported | A single job's supplied completion-latency percentile |
| Worst job | Highest percentile among contributing jobs when any histogram is unavailable. Requires that percentile from every job |
| Delta % | 100 × (candidate / baseline − 1). Blank for zero baseline, missing values or incompatible latency methods |

Unavailable latency is shown as a dash or blank CSV cell. Histogram precision
is bounded by fio bucket widths. Individual job percentiles cannot reconstruct
a combined distribution. For this reason the tool never averages them.

## Output and privacy

Every command accepts `--format text|markdown|csv|html` and `-o FILE`. Default
output is terminal text except for `report`, which emits self-contained HTML.
Existing files are never overwritten by `-o`. Exit status is 0 on success, 1
on input or output errors and 2 for incorrect usage. A failed fio job stops
the report. The tool makes no network calls and performs no storage tests.
Reports include input filenames and relative paths. Use neutral labels before
sharing and keep raw data outside the source tree.

## Development

```sh
python3 -m unittest discover -s tests
uvx ruff check cephbenchlens tests
uvx ruff format --check cephbenchlens tests
uv build --wheel
```

## Feedback and contributions

Did the results match your own calculations? [Share a result or report a problem](https://github.com/olathoait/CephBenchLens/issues/new?template=field-feedback.yml)
with your tool versions and input format. Use synthetic examples and leave
out raw logs, credentials and infrastructure identifiers.
See [contributing](CONTRIBUTING.md) for test and pull request guidance.

Released under the [MIT license](LICENSE).
