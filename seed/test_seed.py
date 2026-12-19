import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from . import seed
from .datasets import datasets
from .excel import MODEL_NAME, PERIOD_NAME, REFERENCE, check_excel_result, excel_dataset


class DatasetTests(unittest.TestCase):
    def test_reference_balance_and_offsets(self):
        examples = list(datasets())
        self.assertEqual(examples, list(datasets()))
        self.assertIn(excel_dataset(), examples)
        examples = [(m, periods) for m, periods in examples if m["name"] != MODEL_NAME]
        self.assertEqual([len(m["flows"]) for m, _ in examples], [7, 100, 300, 1000])
        for model, periods in examples:
            with self.subTest(model=model["name"]):
                self.assertEqual(len({p["period_name"] for p in periods}), 4)
                reference = {f["id"]: f["measured_value"] for f in model["flows"]}
                used = set()
                for node in model["nodes"]:
                    terms = node["equations"]
                    used.update(t["flow_id"] for t in terms)
                    self.assertEqual(sum(t["sign"] * reference[t["flow_id"]] for t in terms), 0)
                self.assertEqual(used, set(reference))
                differences = []
                for period in periods:
                    readings = {m["flow_id"]: m["value"] for m in period["measurements"]}
                    self.assertEqual(readings.keys(), reference.keys())
                    differences.append({k: v - reference[k] for k, v in readings.items() if v != reference[k]})
                self.assertEqual(differences[0], {})
                self.assertTrue(0 < max(map(abs, differences[1].values())) <= 0.050001)
                self.assertEqual(differences[2], {"X1": 3})
                self.assertEqual(differences[3], {"X1": 3, "X5": 2})


class ExcelTests(unittest.TestCase):
    def test_exact_measurements_and_tolerances(self):
        model, (period,) = excel_dataset()
        self.assertEqual(period["period_name"], PERIOD_NAME)
        self.assertEqual(len(model["nodes"]), 3)
        self.assertEqual(len(model["flows"]), 7)
        values = {m["flow_id"]: m["value"] for m in period["measurements"]}
        self.assertEqual(values["X1"], 10.005491934148877)
        for flow, pct in zip(model["flows"], [2, 4, 10, 2, 2, 2, 2]):
            self.assertEqual(flow["measured_value"], values[flow["id"]])
            self.assertAlmostEqual(flow["tolerance"], flow["measured_value"] * pct / 100)

    def test_check_detects_wrong_flow_and_wrong_statistic(self):
        result = {
            "status": "success", "is_consistent": True,
            "balanced_flows": [
                {"id": key, "original_value": f["measured"], "balanced_value": f["reconciled"]}
                for key, f in REFERENCE["flows"].items()
            ],
            "weighted_sum_squares": REFERENCE["weighted_sum"],
            "global_test_limit": REFERENCE["chi_square_limit"],
        }
        check_excel_result(result)
        with self.assertRaisesRegex(ValueError, "C34"):
            check_excel_result(dict(result, weighted_sum_squares=0))
        result["balanced_flows"][0]["balanced_value"] += 0.001
        with self.assertRaisesRegex(ValueError, "X1"):
            check_excel_result(result)


class SeedTests(unittest.TestCase):
    def setUp(self):
        self.model, self.periods = next(datasets())
        self.saved = dict(self.model, id=8, version=1)
        patcher = patch.object(seed, "datasets", return_value=[(self.model, self.periods)])
        patcher.start()
        self.addCleanup(patcher.stop)

    @patch.object(seed, "request")
    def test_resume_only_missing_period(self, request):
        student = {"id": 9, "name": "Курсовая работа", "version": 1}
        changed = dict(self.periods[0], measurements=[{"flow_id": "X1", "value": 123}])
        request.side_effect = [[student, self.saved], [changed, *self.periods[2:]], {}]
        seed.populate()
        self.assertEqual(request.call_count, 3)
        request.assert_called_with("/api/measurements/8", self.periods[1])

    @patch.object(seed, "request")
    def test_other_schema_is_untouched(self, request):
        request.return_value = [dict(self.saved, nodes=[])]
        with self.assertRaises(RuntimeError):
            seed.populate()
        request.assert_called_once_with("/api/plant-models")

    @patch.object(seed.time, "sleep")
    @patch.object(seed, "request")
    def test_wait_for_service_and_recheck_after_concurrent_insert(self, request, sleep):
        request.side_effect = [
            URLError("starting"),
            {}, [], HTTPError("/api/plant-models", 409, "conflict", {}, None),
            {}, [self.saved], self.periods,
        ]
        seed.main()
        self.assertEqual(sleep.call_count, 2)
        request.assert_called_with("/api/measurements/8")

    @patch.object(seed, "request")
    def test_invalid_input_fails_without_retry(self, request):
        request.side_effect = HTTPError("/api/plant-models", 422, "invalid", {}, None)
        with self.assertRaises(HTTPError):
            seed.main()
        self.assertEqual(request.call_count, 1)
