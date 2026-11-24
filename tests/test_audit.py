import json
import unittest
from fractions import Fraction

from splitwitness import Policy, audit_rows
from splitwitness.report import render_html


class AuditTests(unittest.TestCase):
    def test_key_is_composite_trimmed_and_case_sensitive(self):
        train = [{"a": "01", "b": "North"}, {"a": "01", "b": "South"}, {"a": "01", "b": "North"}]
        test = [{"a": " 01", "b": "North "}, {"a": "01", "b": "north"}, {"a": "1", "b": "North"}]
        r = audit_rows(train, test, Policy(keys=("a", "b")))
        self.assertEqual(r["checks"][0]["witnesses"], [{"test_row": 1, "train_row": 1}])
        self.assertEqual(r["flagged_rows"], 1)

    def test_duplicate_signatures_keep_first_row_and_distinct_work_count(self):
        r = audit_rows([{"x": "a b c"}, {"x": "c a b"}], [{"x": "C B A"}], Policy(text="x"))
        self.assertEqual(r["search"], {"distinct_training_sets": 1, "possible_pairs": 1, "verified_pairs": 1})
        self.assertEqual(r["checks"][0]["flagged_rows"], 0)
        self.assertEqual(r["checks"][1]["witnesses"][0], {"test_row": 1, "train_row": 1, "shared": 3, "union": 3})

    def test_date_offsets_boundary_equality_microseconds_and_global_scope(self):
        train = [{"t": "2026-04-03", "g": "A"}, {"t": "2026-04-03T08:00:00+08:00", "g": "B"}]
        test = [{"t": "2026-04-02T23:59:59.999999Z", "g": "C"},
                {"t": "2026-04-03T00:00:00Z", "g": "D"}, {"t": "2026-04-04", "g": "E"}]
        r = audit_rows(train, test, Policy(group="g", time="t"))
        w = r["checks"][1]["witnesses"]
        self.assertEqual([(x["train_row"], x["training_lead_us"]) for x in w], [(1, 1), (1, 0)])
        self.assertEqual(r["flagged_rows"], 2)

    def test_overlapping_checks_limits_and_missing_values(self):
        train = [{"t": "a b", "g": "guest"}, {"t": " ", "g": ""}]
        r = audit_rows(train, train, Policy(text="t", group="g"), limit=0)
        self.assertEqual([c["flagged_rows"] for c in r["checks"]], [1, 1, 1])
        self.assertEqual(r["flagged_rows"], 1)
        self.assertFalse(r["coverage_complete"])
        for check in r["checks"]:
            self.assertEqual((check["train_eligible"], check["test_eligible"], check["witnesses"]), (1, 1, []))
        self.assertEqual(r["status"], "review")

    def test_empty_inputs_and_clean_split(self):
        policy = Policy(group="g")
        for train, test in (([], []), ([], [{"g": "A"}]), ([{"g": "A"}], [])):
            self.assertEqual(audit_rows(train, test, policy)["status"], "incomplete")
        self.assertEqual(audit_rows([{"g": "A"}], [{"g": "B"}], policy)["status"], "clear")

    def test_report_names_escaped_and_raw_values_omitted(self):
        column = "<private&column>"
        rows = [{column: "secret content slug 8320"}]
        result = audit_rows(rows, rows, Policy(text=column))
        page = render_html(result)
        self.assertIn("&lt;private&amp;column&gt;", page)
        self.assertNotIn(column, page)
        self.assertNotIn("secret content", page + json.dumps(result))
        self.assertNotIn("<script src", page)

    def test_invalid_policy_row_and_time_fail_with_context(self):
        for make in (lambda: Policy(), lambda: Policy(keys=("x", "x")), lambda: Policy(text="x", threshold=Fraction(0))):
            with self.assertRaises(ValueError):
                make()
        for stamp in ("2026-04-04T12:30:00", "yesterday", "2026-13-40"):
            with self.assertRaisesRegex(ValueError, "Training record 1"):
                audit_rows([{"t": stamp}], [], Policy(time="t"))
        with self.assertRaisesRegex(ValueError, "Evaluation record 1"):
            audit_rows([], [{}], Policy(group="g"))

    def test_attributed_report_and_single_record_grammar(self):
        r = audit_rows([{"g": "A"}], [{"g": "A"}], Policy(group="g"))
        r["source"] = {"name": "Sample & study", "url": "https://example.org/data"}
        html = render_html(r)
        self.assertIn("1 of 1 evaluation row needs review", html)
        self.assertIn("Sample &amp; study", html)
        r["source"]["url"] = "about:blank"
        with self.assertRaises(ValueError):
            render_html(r)
