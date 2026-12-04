import unittest

from app.domain.contracts import DEMOS, OTHER_POLICY, POLICY, RECORDS
from app.domain.engine import evaluate
from app.domain.workflow import apply


class SwatchTests(unittest.TestCase):
    def test_demos(self):
        for query, expected in DEMOS:
            result = evaluate(query, RECORDS[::-1], POLICY, {})["items"]
            self.assertEqual(result[0]["id"] if result else None, expected)

    def test_same_roll_duplicate_and_incompatible_fiber(self):
        result = evaluate(DEMOS[0][0], RECORDS, POLICY, {})
        self.assertEqual([r["id"] for r in result["items"]], ["FS-17", "FS-21"])
        self.assertEqual(result["metadata"]["excluded"]["duplicate_roll"], 1)
        self.assertEqual(result["metadata"]["excluded"]["incompatible"], 1)

    def test_preview_color_gate(self):
        result = evaluate(DEMOS[0][0], RECORDS, OTHER_POLICY, {})
        self.assertEqual([r["id"] for r in result["items"]], ["FS-17"])

    def test_dimensions_are_not_interchangeable(self):
        self.assertFalse(evaluate(dict(DEMOS[0][0], width_cm=141), RECORDS, POLICY, {})["items"])

    def test_claim_changes_all_swatch_labels_and_next_rank(self):
        change = apply("claim-cut", {"id": "FS-17", "length_cm": 95, "width_cm": 120}, RECORDS, POLICY, {})
        self.assertEqual(change["response"], {"roll": "ROLL-B", "length_cm": 80, "updated_ids": ["FS-17", "FS-18"]})
        rows = [r for r in RECORDS if r["roll"] != "ROLL-B"] + change["changes"]
        self.assertEqual(evaluate(DEMOS[0][0], rows, POLICY, {})["items"][0]["id"], "FS-21")

    def test_inconsistent_roll_requires_inventory_check(self):
        rows = [dict(r, length_cm=155) if r["id"] == "FS-18" else r for r in RECORDS]
        with self.assertRaisesRegex(ValueError, "不一致"):
            apply("claim-cut", {"id": "FS-17", "length_cm": 10, "width_cm": 30}, rows, POLICY, {})
        updated = apply("set-roll-length", {"roll": "ROLL-B", "length_cm": 105}, rows, POLICY, {})
        self.assertTrue(all(row["length_cm"] == 105 for row in updated["changes"]))

    def test_fiber_composition_validation(self):
        query = dict(DEMOS[-1][0], fiber={"cotton": 40})
        with self.assertRaisesRegex(ValueError, "100"):
            evaluate(query, RECORDS, POLICY, {})
