# Contributing to CephBenchLens

We welcome reports from people comparing storage workloads, especially across
different versions of fio and Ceph.

## Share a result

[Open the feedback form](https://github.com/olathoait/CephBenchLens/issues/new?template=field-feedback.yml).
Include the command, software versions, input format and whether the result
matched an independent check. Both successful runs and unexpected behavior help.

Issues, comments and pull requests are public. Reproduce the behavior with
synthetic inputs. Remove identifying filenames, addresses, hostnames, paths,
job names and customer data. Never attach production logs or credentials.

## Propose a change

Start from the latest main branch. Keep changes focused and add a test with
small synthetic data for each calculation or input format you change.
For a bug fix, include a case that fails before the fix. Use Python 3.10 or later.

```sh
python3 -m unittest discover -s tests
uvx ruff check cephbenchlens tests
uvx ruff format --check cephbenchlens tests
```

In the pull request, explain the expected result and how you verified it.
If your change touches packaging, install the wheel in a clean environment
and run the examples from outside the source tree.
