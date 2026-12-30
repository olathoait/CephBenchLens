import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from cephbenchlens.fio import analyze
from cephbenchlens.report import comparison_table


def job(iops=4, **latency):
    return {"read": {"iops": iops, "bw": 1024, **latency}}


class Results(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def save(self, *jobs, name="run.json", key="jobs"):
        file = self.root / name
        file.write_text(json.dumps({key: jobs}))
        return file

    def read(self, *jobs):
        return analyze(self.save(*jobs))["run.json"]["read"]

    def test_concurrent_jobs_and_units(self):
        a = job(3)
        a["read"]["bw_bytes"] = 2097152
        result = self.read(a, job(7), job(5))
        self.assertEqual((result.sources, result.iops, result.mib_s), (3, 15, 4))
        self.assertEqual(result.latency_ms, (None, None, None))

    def test_separate_directions(self):
        a = job()
        a["write"] = {"iops": 7, "bw": 2048}
        a["trim"] = {"iops": 0, "bw": 0}
        row = analyze(self.save(a))["run.json"]
        self.assertEqual(list(row), ["read", "write"])
        self.assertEqual(row["write"].mib_s, 2)

    def test_multi_client_fio_skips_aggregate(self):
        path = self.save(job(), job(7), {**job(11), "jobname": "All clients"}, key="client_stats")
        self.assertEqual(analyze(path)["run.json"]["read"].iops, 11)

    def test_separate_repetitions_and_explicit_clients(self):
        self.save(job(2))
        self.save(job(3), name="other.json")
        self.assertEqual(len(analyze(self.root)), 2)
        self.assertEqual(analyze(self.root, True)["combined"]["read"].iops, 5)

    def test_weighted_histogram_rank(self):
        a = job(clat_ns={"bins": {"1000000": 990}, "N": 990})
        b = job(clat_us={"bins": {"5000": 9, "30000": 1}, "N": 10})
        r = self.read(a, b)
        self.assertEqual(r.method, "pooled bins")
        self.assertEqual(r.latency_ms, (1, 1, 5))

    def test_reported_percentiles_are_never_averaged(self):
        a = job(clat_ns={"percentile": {"99.000000": 500000, "50": 100}})
        b = job(clat_us={"percentile": {"99": 2500}})
        self.assertEqual(self.read(a).latency_ms, (0.0001, 0.5, None))
        self.assertEqual(self.read(a, b).latency_ms, (None, 2.5, None))
        self.assertEqual(self.read(a, b).method, "worst job")
        self.assertEqual(self.read(a, job()).latency_ms, (None, None, None))

    def test_mixed_histograms_and_points(self):
        a = job(clat_ns={"bins": {"1500000": 3}})
        b = job(clat_us={"percentile": {"99": 100}})
        self.assertEqual(self.read(a, b).latency_ms, (None, 1.5, None))

    def test_fail_closed(self):
        for data in [
            (),
            (job(-2),),
            (job(float("nan")),),
            (job(True),),
            (job("4"),),
            (job(), {**job(), "error": 5}),
            (job(), {**job(), "groupid": 1}),
            (job(clat_ns={"bins": {"1": 1}, "N": 2}),),
            (job(clat_ns={"bins": {"1": -1}}),),
            ({"read": {}},),
            ([],),
            ({"read": {"iops": 2}},),
            (job(clat_us={"percentile": None}),),
        ]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                analyze(self.save(*data))

    def test_delta_and_basis(self):
        a = analyze(self.save(job(4, clat_ms={"percentile": {"99": 1}})))
        b = analyze(self.save(job(5, clat_ms={"bins": {"2": 2}})))
        _, rows = comparison_table(a, b)
        self.assertEqual(rows[0][5], 25)
        self.assertIsNone(rows[3][5])
        self.assertIn("unpaired", rows[3][6])

    def test_no_zero_denominator(self):
        a = analyze(self.save(job(0)))
        self.assertIsNone(comparison_table(a, a)[1][0][5])

    def test_mismatched_inputs(self):
        a = analyze(self.save(job()))
        b = analyze(self.save({"write": job()["read"]}))
        with self.assertRaisesRegex(ValueError, "directions"):
            comparison_table(a, b)
        with self.assertRaisesRegex(ValueError, "paths"):
            comparison_table(a, {})

    def test_different_active_clients(self):
        a = analyze(self.save(job()))
        b = analyze(self.save(job(), job()))
        with self.assertRaisesRegex(ValueError, "counts differ"):
            comparison_table(a, b)
