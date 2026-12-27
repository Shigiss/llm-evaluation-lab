import json
import re
import unittest
from unittest.mock import patch

from evaluate_orders import (
    commitment_rule, evaluate, last_number, load_cases,
    metrics, ollama, route, validate,
)


class OrderTests(unittest.TestCase):
    def setUp(self):
        self.cases = {case.id: case for case in load_cases()}

    def test_same_numbers_three_decisions_in_both_languages(self):
        for lang in ("lt", "en"):
            cases = [self.cases[f"{lang}-{i:02}"] for i in [1, 2, 3]]
            self.assertEqual([evaluate(c, commitment_rule).action for c in cases],
                             ["enough", "shortage", "review"])

    def test_missing_trimis_is_an_evidence_gap_even_with_a_correct_proposal(self):
        case = self.cases["lt-05"]
        proposal = {"quantity": 3, "quote": "ties trimis stovais"}
        # Simulate the missing word with a detector restricted to known forms.
        with patch("evaluate_orders.NUMBER", re.compile(r"\b(?:[0-9]+|tris)\b")):
            before = evaluate(case, lambda _: proposal)
        self.assertEqual(before.action, "review")
        self.assertIsNotNone(before.error)
        after = evaluate(case, lambda _: proposal)
        self.assertTrue(after.correct)
        self.assertEqual(after.quantity - case.stock, 1)
        self.assertEqual(after.action, "shortage")

    def test_invented_quote_and_partial_digits_fail_closed(self):
        for quote in ("order two", "2", "02", "1"):
            with self.assertRaises(ValueError):
                validate("Book 12", {"quantity": 2, "quote": quote})

    def test_untrusted_output_types(self):
        for value in (True, 1.0, "1", 0, -1, [], None):
            with self.assertRaises(ValueError):
                validate("Book 1", {"quantity": value, "quote": "1"})

    def test_invalid_is_not_a_correct_abstention(self):
        result = evaluate(self.cases["en-03"], lambda _: {})
        self.assertFalse(result.correct)
        self.assertEqual(result.action, "review")
        self.assertEqual(metrics([result])["invalid"], 1)

    def test_exact_quote_does_not_prove_intent(self):
        wrong = evaluate(self.cases["en-01"], last_number)
        self.assertIsNone(wrong.error)
        self.assertFalse(wrong.correct)
        self.assertEqual(metrics([wrong])["false_shortages"], 1)

    def test_equal_stock_and_zero_stock(self):
        self.assertEqual(route(4, 4), "enough")
        self.assertEqual(route(4, 0), "shortage")
        self.assertEqual(route(None, 0), "review")

    def test_model_only_sees_sentence(self):
        proposal = {"quantity": 4, "quote": "Book 4"}
        with patch("evaluate_orders.HTTPConnection") as constructor:
            conn = constructor.return_value
            response = conn.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps({"response": json.dumps(proposal)})
            self.assertEqual(ollama("Book 4", "local-model"), proposal)
            payload = json.loads(conn.request.call_args.args[2])
            self.assertTrue(payload["prompt"].endswith("Book 4"))
            self.assertNotIn("stock", payload)
            self.assertNotIn("expected", payload)
            conn.close.assert_called_once()

    def test_no_model_score_on_transport_failure(self):
        with patch("evaluate_orders.HTTPConnection") as constructor:
            constructor.return_value.getresponse.return_value.status = 404
            with self.assertRaises(RuntimeError):
                ollama("Book 4", "missing")

    def test_public_scores_and_known_limits(self):
        for reader, exact, false in ((last_number, 7, 11), (commitment_rule, 18, 0)):
            rows = [evaluate(case, reader) for case in self.cases.values()]
            self.assertEqual(metrics(rows), dict(cases=20, exact=exact, shortages=6,
                             shortages_found=4, false_shortages=false, invalid=0))
        self.assertEqual([r.id for r in rows if not r.correct], ["en-09", "lt-09"])


if __name__ == "__main__":
    unittest.main()
