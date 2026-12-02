from copy import deepcopy
import json
from pathlib import Path
import random
import subprocess
import sys
import unittest

from tracking import evaluate
HERE=Path(__file__).resolve().parent
DEMO=json.loads((HERE/"example.json").read_text())


class TrackingTest(unittest.TestCase):
    def test_numeric_only_baseline_flags_three_jumps_but_one_comparable_pair_is_stationary(self):
        positions=[row["position_mm"][0] for row in DEMO["samples"]]
        numeric=[b-a for a,b in zip(positions,positions[1:])]
        self.assertEqual(numeric,[0,0,-10,88,-88,0])
        self.assertEqual(sum(abs(x)>DEMO["threshold_mm"] for x in numeric),3)
        report=evaluate(DEMO)
        self.assertEqual((report["compared_pairs"],report["above_threshold_pairs"]),(1,0))
        self.assertEqual(report["pairs"][2]["withheld_reasons"],["crosses_reference_change"])
        self.assertEqual(report["samples"][3]["interval"],1)

    def test_unrelated_session_and_space_changes_do_not_count(self):
        p=deepcopy(DEMO)
        p["changes"] += [{"session":p["session"],"space":"local","tick":None},
                         {"session":"other","space":p["space"],"tick":155}]
        self.assertEqual(evaluate(DEMO),evaluate(p))

    def test_missing_time_of_relevant_change_requires_review(self):
        for change in ("explicit_missing_time","incomplete_history"):
            p=deepcopy(DEMO)
            if change=="explicit_missing_time":
                p["changes"][0]["tick"]=None
            else:
                p["change_history"]="unknown"
            r=evaluate(p)
            self.assertEqual(r["status"],"REVIEW")
            self.assertEqual(r["compared_pairs"],0)
            self.assertEqual(r["missing_evidence"],["reference_change"])
            self.assertTrue(all(row["interval"] is None for row in r["samples"]))

    def test_exact_boundary_and_order_independence(self):
        p=deepcopy(DEMO)
        p["changes"] += [{"session":p["session"],"space":p["space"],"tick":20},
                         {"session":p["session"],"space":p["space"],"tick":1000}]
        rng=random.Random(57)
        predicted=evaluate(p)
        self.assertEqual([row["interval"] for row in predicted["samples"]],[1,1,1,2,2,2,2])
        for _ in range(40):
            rng.shuffle(p["changes"])
            self.assertEqual(evaluate(p),predicted)

    def test_no_bridge_across_invalid_or_lost_tracking(self):
        r=evaluate(DEMO)
        self.assertEqual([x["state"] for x in r["samples"]][1],"valid_untracked")
        self.assertEqual([x["state"] for x in r["samples"]][4],"invalid")
        self.assertTrue(all(x["sample_to"]==x["sample_from"]+1 for x in r["pairs"]))

    def test_gap_withholds_pair(self):
        p=deepcopy(DEMO)
        p["max_gap_ticks"]=9
        r=evaluate(p)
        self.assertEqual(r["status"],"NO_COMPARABLE_PAIR")
        self.assertEqual(r["pairs"][-1]["withheld_reasons"],["sampling_gap"])

    def test_threshold_euclidean_all_dimensions_no_float(self):
        p=deepcopy(DEMO)
        p["samples"][-1]["position_mm"]=[0,3,4]
        self.assertFalse(evaluate(p)["pairs"][-1]["above_threshold"])
        p["samples"][-1]["position_mm"]=[1,3,4]
        self.assertTrue(evaluate(p)["pairs"][-1]["above_threshold"])

    def test_invalid_or_omitted_position_behaves_safely(self):
        p=deepcopy(DEMO)
        p["samples"][4]["position_mm"]=None
        self.assertEqual(evaluate(p),evaluate(DEMO))
        for fields in ({"position_mm":None},{"position_mm":[0.0,0,0]},{"valid":False},{"tick":145}):
            p=deepcopy(DEMO)
            p["samples"][-1].update(fields)
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                evaluate(p)

    def test_privacy_output_has_no_exact_coordinates_or_times(self):
        text=json.dumps(evaluate(DEMO))
        self.assertNotIn("position",text)
        self.assertNotIn('"tick"',text)
        self.assertNotIn("syn-session",text)
        self.assertNotIn('"stage"',text)

    def test_cli_json_stdin_and_malformed(self):
        cmd=[sys.executable,str(HERE/"tracking.py")]
        result=subprocess.run(cmd+[str(HERE/"example.json")],capture_output=True)
        self.assertEqual(result.returncode,0)
        self.assertEqual(json.loads(result.stdout),evaluate(DEMO))
        invalid=subprocess.run(cmd+["-"],input=b'{"x":0,"x":1}',capture_output=True)
        self.assertEqual((invalid.returncode,invalid.stdout),(2,b""))
