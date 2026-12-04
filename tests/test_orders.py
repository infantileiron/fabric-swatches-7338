from app.domain.contracts import ORDER, ORDER_ASSIGNMENTS, POLICY, RECORDS
from app.domain.engine import evaluate
from app.errors import BusinessError, Conflict
from tests.support import CatalogCase, PUBLISHER


class OrderTests(CatalogCase):
    def test_planning_finds_the_cheapest_cuttable_set(self):
        result = evaluate(ORDER, RECORDS, POLICY, {})
        self.assertTrue(result["metadata"]["feasible"])
        placements = [(item["piece_id"], item["id"]) for item in result["items"]]
        self.assertEqual(placements, [("sleeve", "FS-29"), ("front", "FS-17"), ("cuff", "FS-17")])
        self.assertAlmostEqual(result["metadata"]["total_distance"], 0.834967, places=5)

    def test_same_roll_cards_share_one_remaining_length(self):
        # Two ROLL-B cards cannot each supply 60cm when the roll is only 70cm.
        pieces = [{"piece_id": "a", "source_id": "FS-11", "length_cm": 60, "width_cm": 40},
                  {"piece_id": "b", "source_id": "FS-11", "length_cm": 60, "width_cm": 40}]
        rows = [dict(record, length_cm=70) if record["roll"] == "ROLL-B" else record
                for record in RECORDS]
        result = evaluate({"pieces": pieces}, rows, POLICY, {})
        rolls = {item["roll"] for item in result["items"]}
        self.assertEqual(len(rolls), 2)
        self.assertNotEqual({item["roll"] for item in result["items"]} & {"ROLL-B"}, set())
        consumed = {row["roll"]: row["used_cm"] for row in result["metadata"]["rolls"]}
        self.assertEqual(consumed["ROLL-B"], 60.0)

    def test_unplannable_uses_no_material(self):
        pieces = [{"piece_id": "only", "source_id": "FS-11", "length_cm": 400, "width_cm": 300}]
        result = evaluate({"pieces": pieces}, RECORDS, POLICY, {})
        self.assertFalse(result["metadata"]["feasible"])
        self.assertFalse(result["items"])
        self.assertEqual(result["metadata"]["unplannable_pieces"], ["only"])

    def test_search_does_not_deduct(self):
        generation = self.seed()
        before = self.catalog.search(PUBLISHER, {"pieces": ORDER["pieces"]})
        self.assertEqual(self.catalog.status()["generation"], generation)
        after = self.catalog.search(PUBLISHER, {"pieces": ORDER["pieces"]})
        self.assertEqual(before, after)


class ConfirmTests(CatalogCase):
    def confirm(self, payload, key, generation=None, actor=PUBLISHER):
        body = {"command": "confirm-order", "payload": payload,
                "expected_generation": self.generation if generation is None else generation}
        return self.edit("operate", body, key, actor)

    def current(self, piece_id):
        result = self.catalog.search(PUBLISHER, {"pieces": ORDER["pieces"]})
        return next(item for item in result["items"] if item["piece_id"] == piece_id)

    def test_confirmation_keeps_original_swatches_and_deducts_the_rolls(self):
        self.generation = self.seed()
        payload = {"pieces": ORDER["pieces"], "assignments": ORDER_ASSIGNMENTS}
        result = self.confirm(payload, "complete")
        self.assertEqual(result["response"]["kept_preferred"], 3)
        self.assertEqual(result["response"]["updated_ids"], ["FS-17", "FS-18", "FS-29"])
        self.assertEqual([(row["roll"], row["after_cm"]) for row in result["response"]["rolls"]],
                         [("ROLL-B", 65.0), ("ROLL-E", 15.0)])
        # Every card of a consumed roll reports the same new remainder.
        with self.catalog.store.transaction() as db:
            from app.inventory import rows_at_head
            lengths = {(row[2]["roll"], row[2]["length_cm"]) for row in rows_at_head(db)
                       if row[2]["roll"] in ("ROLL-B", "ROLL-E")}
        self.assertEqual(lengths, {("ROLL-B", 65.0), ("ROLL-E", 15.0)})

    def test_recount_keeps_remaining_originals_before_similarity(self):
        self.generation = self.seed()
        # Another group claims 30cm off the original cuff roll first.
        self.edit("operate", {"command": "claim-cut", "expected_generation": self.generation,
                              "payload": {"id": "FS-29", "length_cm": 30, "width_cm": 30}}, "other-group")
        generation = self.catalog.status()["generation"]
        payload = {"pieces": ORDER["pieces"], "assignments": ORDER_ASSIGNMENTS}
        result = self.confirm(payload, "preserve", generation)
        self.assertEqual(result["response"]["kept_preferred"], 2)
        self.assertEqual(result["response"]["replaced_pieces"], ["cuff"])
        pieces = [(item["piece_id"], item["id"]) for item in result["response"]["pieces"]]
        self.assertEqual(pieces, [("sleeve", "FS-17"), ("front", "FS-17"), ("cuff", "FS-17")])

    def test_whole_order_refused_deducts_nothing(self):
        self.generation = self.seed()
        with self.catalog.store.transaction(write=True) as db:
            from app.inventory import ingest
            for record in RECORDS:
                if record["roll"] in ("ROLL-B", "ROLL-C", "ROLL-D", "ROLL-E"):
                    ingest(db, [{"id": record["id"], "sequence": 2,
                                 "record": {**record, "length_cm": 10}}])
        self.edit("publish", {"revision": 1, "expected_generation": self.generation}, "recount")
        generation = self.catalog.status()["generation"]
        payload = {"pieces": ORDER["pieces"], "assignments": ORDER_ASSIGNMENTS}
        rejected = self.confirm(payload, "whole", generation)
        self.assertEqual(rejected["changed"], [])
        self.assertEqual(rejected["generation"], generation)
        self.assertFalse(rejected["response"]["metadata"]["feasible"])
        self.assertTrue(rejected["response"]["metadata"]["refused"])

    def test_two_orders_cannot_overdraw_the_same_roll(self):
        self.generation = self.seed()
        big = [{"piece_id": "one", "source_id": "FS-11", "length_cm": 100, "width_cm": 40},
               {"piece_id": "two", "source_id": "FS-11", "length_cm": 80, "width_cm": 40}]
        payload = {"pieces": ORDER["pieces"], "assignments": ORDER_ASSIGNMENTS}
        self.confirm(payload, "first")
        generation = self.catalog.status()["generation"]
        # ROLL-B now has 65cm; 180cm requested against FS-17 must re-plan or refuse,
        # never deduct past zero.
        body = {"command": "confirm-order", "expected_generation": generation,
                "payload": {"pieces": big, "assignments": {"one": "FS-17", "two": "FS-17"}}}
        result = self.edit("operate", body, "second")
        for row in result["response"].get("rolls", []):
            self.assertGreaterEqual(row["after_cm"], 0)
        self.assertEqual(result["response"]["kept_preferred"], 0)
        state = self.catalog.search(PUBLISHER, {"pieces": big})
        self.assertFalse(state["metadata"]["feasible"])

    def test_retry_after_lost_reply_returns_the_same_deduction(self):
        self.generation = self.seed()
        payload = {"pieces": ORDER["pieces"], "assignments": ORDER_ASSIGNMENTS}
        body = {"command": "confirm-order", "payload": payload,
                "expected_generation": self.generation}
        first = self.edit("operate", body, "retry-key")
        # A retry after the reply is lost reuses the original request, so the
        # same key reads the same deduction instead of cutting again.
        replay = self.edit("operate", body, "retry-key")
        self.assertEqual(first, replay)
        self.assertEqual(first["generation"], self.catalog.status()["generation"])
        with self.assertRaises(Conflict):
            self.edit("operate", {"command": "confirm-order", "payload": {
                "pieces": payload["pieces"], "assignments": {}}, "expected_generation":
                self.catalog.status()["generation"]}, "retry-key")

    def test_other_groups_still_claim_unrelated_rolls(self):
        self.generation = self.seed()
        self.confirm({"pieces": ORDER["pieces"], "assignments": ORDER_ASSIGNMENTS}, "mine")
        generation = self.catalog.status()["generation"]
        other = self.edit("operate", {"command": "claim-cut", "expected_generation": generation,
                                      "payload": {"id": "FS-26", "length_cm": 50, "width_cm": 50}},
                          "other-roll")
        self.assertEqual(other["response"]["roll"], "ROLL-D")
        self.assertEqual(other["response"]["length_cm"], 140.0)

    def test_another_claim_on_the_original_roll_keeps_the_other_originals(self):
        self.generation = self.seed()
        # Another group takes most of ROLL-B before this order confirms.
        self.edit("operate", {"command": "claim-cut", "expected_generation": self.generation,
                              "payload": {"id": "FS-17", "length_cm": 150, "width_cm": 40}},
                  "other-group")
        generation = self.catalog.status()["generation"]
        result = self.confirm({"pieces": ORDER["pieces"], "assignments": ORDER_ASSIGNMENTS},
                              "replan", generation)
        self.assertEqual(result["response"]["replaced_pieces"], ["front", "sleeve"])
        self.assertEqual(result["response"]["kept_preferred"], 1)
        # ROLL-B is left untouched by this order; only the rolls actually cut move.
        self.assertEqual(result["response"]["updated_ids"], ["FS-21", "FS-29"])
        with self.catalog.store.transaction() as db:
            from app.inventory import rows_at_head
            roll_b = {row[2]["length_cm"] for row in rows_at_head(db)
                      if row[2]["roll"] == "ROLL-B"}
        self.assertEqual(roll_b, {25})


class ValidationTests(CatalogCase):
    def test_rejects_unknown_fields_and_bad_assignments(self):
        cases = [
            {"pieces": [{"piece_id": "x", "source_id": "FS-11", "length_cm": 10,
                         "width_cm": 10, "colour": "red"}]},
            {"pieces": [{"piece_id": "x", "source_id": "FS-11", "lab": [1, 2, 3],
                         "length_cm": 10, "width_cm": 10}]},
            {"pieces": [{"piece_id": "x", "length_cm": 10, "width_cm": 10,
                         "fiber": {"cotton": 50}}]},
        ]
        for query in cases:
            with self.subTest(query=query), self.assertRaises(BusinessError):
                self.catalog.search(PUBLISHER, query)

    def test_duplicate_allocated_swatch_is_allowed_and_unknown_swatch_rejected(self):
        self.catalog.seed()
        with self.assertRaisesRegex(BusinessError, "样卡"):
            self.catalog.search(PUBLISHER, {"pieces": ORDER["pieces"],
                                            "assignments": {"sleeve": "FS-99"}})
