"""return_calc_check: recompute Sharpe, Sortino, growth, drawdown and cash-flow returns."""
import io
import json
import os
import unittest
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from return_calc_check.calc import xirr
from return_calc_check.cli import main
from return_calc_check.load import read_report
from return_calc_check.model import Finding, Result
from return_calc_check.checks import check_report

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")
NL = chr(10)
S = ["0.010", "-0.020", "0.015", "-0.005", "0.012", "-0.030", "0.020", "0.004", "-0.010", "0.008"]
MS = [("2008-01-01", "-10000"), ("2008-03-01", "2750"), ("2008-10-30", "4250"), ("2009-02-15", "3250"), ("2009-04-01", "2750")]


def series(returns: Optional[List[Optional[str]]] = None, stated: Optional[Dict[str, str]] = None, **conv: Any) -> Result:
    conventions: Dict[str, Any] = {"ddof": 1, "annualization": 252, "rf": "0", "rf_mode": "annual_geometric", "missing": "skip", "sortino": "target_downside"}
    conventions.update(conv)
    doc: Dict[str, Any] = {"id": "S-1", "kind": "series", "returns": returns or S, "periods_per_year": 252, "conventions": conventions, "stated": stated or {}}
    return check_report("t.json", read_report(doc))


def cash(flows: List[Dict[str, str]], stated: Optional[Dict[str, str]] = None, **kw: Any) -> Result:
    doc: Dict[str, Any] = {
        "id": "C-1", "kind": "cashflow", "period_start": "2025-11-01", "period_end": "2025-11-30", "begin_value": "100000",
        "end_value": "160000", "flows": flows, "large_flow_pct": "10", "day_weight": "end_of_day", "label": "TWR", "stated": stated or {},
    }
    doc.update(kw)
    return check_report("t.json", read_report(doc))


FLOW = {"date": "2025-11-11", "amount": "50000", "value_before": "120000"}
BARE = {"date": "2025-11-11", "amount": "50000"}


def six(value: Optional[float]) -> str:
    return "%.6f" % value if value is not None else "n/a"


def of(result: Result, check: str, severity: str) -> List[Finding]:
    return [f for f in result.findings if f.check == check and f.severity == severity]


def run(doc: object, *flags: str) -> Tuple[int, str, str]:
    data = doc if isinstance(doc, bytes) else json.dumps(doc).encode("utf-8")
    out, err = io.StringIO(), io.StringIO()
    code = main(list(flags) + ["t.json"], out, err, lambda path: data)
    return code, out.getvalue(), err.getvalue()


def sample(name: str) -> bytes:
    with open(os.path.join(SAMPLES, name), "rb") as handle:
        return handle.read()


class SharpeTests(unittest.TestCase):
    def test_sharpe_ddof1_252(self) -> None:
        self.assertEqual(six(series().summary["sharpe"]), "0.391100")

    def test_sharpe_ddof0_252(self) -> None:
        self.assertEqual(six(series(ddof=0).summary["sharpe"]), "0.412255")

    def test_sharpe_ddof1_365(self) -> None:
        self.assertEqual(six(series(annualization=365).summary["sharpe"]), "0.470689")

    def test_sharpe_rf_annual_geometric(self) -> None:
        self.assertEqual(six(series(rf="0.04").summary["sharpe"]), "0.238913")

    def test_sharpe_rf_per_period(self) -> None:
        self.assertEqual(six(series(rf="0.04", rf_mode="per_period").summary["sharpe"]), "-38.718877")

    def test_sharpe_wrong_ddof_names_candidate(self) -> None:
        found = of(series(stated={"sharpe": "0.412255"}), "ratio", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("matches: ddof 0, annualization 252", found[0].message)
        none = of(series(stated={"sharpe": "9.5"}), "ratio", "error")
        self.assertIn("no listed convention matches", none[0].message)
        self.assertEqual(series(stated={"sharpe": "0.391100"}).findings, [])


class SortinoTests(unittest.TestCase):
    def test_sortino_target_downside(self) -> None:
        self.assertEqual(six(series().summary["sortino"]), "0.531928")

    def test_sortino_negatives_stdev(self) -> None:
        self.assertEqual(six(series(sortino="negatives_stdev").summary["sortino"]), "0.572737")

    def test_sortino_with_rf(self) -> None:
        self.assertEqual(six(series(rf="0.04").summary["sortino"]), "0.322648")

    def test_sortino_wrong_convention_names_candidate(self) -> None:
        found = of(series(stated={"sortino": "0.572737"}), "ratio", "error")
        self.assertIn("sortino negatives_stdev", found[0].message)


class GrowthTests(unittest.TestCase):
    def test_total_return_and_cagr(self) -> None:
        s = series().summary
        self.assertEqual((six(s["total_return"]), six(s["cagr"])), ("0.002809", "0.073259"))
        self.assertEqual(of(series(stated={"total_return": "0.5"}), "growth", "error")[0].message[:30], "stated total_return 0.500000 d")

    def test_gips_subyear_annualizing_is_error(self) -> None:
        doc: Dict[str, Any] = {"id": "S-1", "kind": "series", "returns": S, "periods_per_year": 252, "annualized_cagr": True,
                               "conventions": {"ddof": 1, "annualization": 252, "rf": "0", "rf_mode": "annual_geometric", "missing": "skip", "sortino": "target_downside"}}
        found = of(check_report("t.json", read_report(doc)), "growth", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("annualized a sub-year series (GIPS 2020 2.A.12)", found[0].message)
        doc["periods_per_year"] = 10
        self.assertEqual(check_report("t.json", read_report(doc)).findings, [])

    def test_missing_rows_skip_and_count(self) -> None:
        rows: List[Optional[str]] = list(S)
        rows[3] = None
        self.assertEqual(six(series(rows).summary["cagr"]), "0.244715")
        self.assertEqual(six(series(rows, missing="count").summary["cagr"]), "0.217763")

    def test_missing_convention_is_named(self) -> None:
        rows: List[Optional[str]] = list(S)
        rows[3] = None
        found = of(series(rows, {"cagr": "0.217763"}), "growth", "error")
        self.assertEqual(len(found), 1)
        self.assertIn("matches missing=count", found[0].message)

    def test_sign_warning(self) -> None:
        r = series(["0.5", "-0.4", "0.5", "-0.4"], annualization=1)
        self.assertEqual((six(r.summary["cagr"]), six(r.summary["sharpe"])), ("-0.051317", "0.096225"))
        self.assertEqual(len(of(r, "growth", "warning")), 1)
        self.assertEqual(of(series(), "growth", "warning"), [])


class DrawdownTests(unittest.TestCase):
    def test_drawdown_series(self) -> None:
        self.assertEqual(six(series().summary["max_drawdown"]), "-0.030000")
        self.assertEqual(series(stated={"max_drawdown": "-0.030000"}).findings, [])

    def test_drawdown_first_return_peak_variant(self) -> None:
        r = series(["-0.05", "0.02", "-0.01", "0.03"], {"max_drawdown": "-0.010000"})
        self.assertEqual(six(r.summary["max_drawdown"]), "-0.050000")
        self.assertEqual(len(of(r, "drawdown", "error")), 1)
        info = of(r, "drawdown", "info")
        self.assertEqual(len(info), 1)
        self.assertIn("peak taken from the first return, not the starting 1.0", info[0].message)
        self.assertEqual(of(series(["-0.05", "0.02", "-0.01", "0.03"], {"max_drawdown": "-0.2"}), "drawdown", "info"), [])


class CashflowTests(unittest.TestCase):
    def test_twr_links_at_the_flow(self) -> None:
        self.assertEqual(six(cash([FLOW]).summary["twr"]), "0.129412")

    def test_modified_dietz_day_weights(self) -> None:
        self.assertEqual(six(cash([FLOW]).summary["modified_dietz"]), "0.075000")
        self.assertEqual(six(cash([FLOW], day_weight="start_of_day").summary["modified_dietz"]), "0.074074")

    def test_stated_cashflow_mismatch_is_error(self) -> None:
        r = cash([FLOW], {"twr": "0.1", "modified_dietz": "0.075000"})
        self.assertEqual([f.message[:12] for f in of(r, "cashflow", "error")], ["stated twr 0"])
        self.assertEqual(cash([FLOW], {"twr": "0.129412", "modified_dietz": "0.075000"}).findings, [])

    def test_twr_label_over_large_flow_is_error(self) -> None:
        r = cash([BARE], {"twr": "0.075000"})
        errors = of(r, "cashflow", "error")
        self.assertEqual(len(errors), 1)
        self.assertIn("approximation across a large cash flow", errors[0].message)
        self.assertEqual(len(of(r, "cashflow", "warning")), 1)
        self.assertIsNone(r.summary["twr"])
        mwr = cash([BARE], {"twr": "0.075000"}, label="MWR")
        self.assertEqual(of(mwr, "cashflow", "error"), [])
        self.assertEqual(len(of(mwr, "cashflow", "warning")), 1)
        small = cash([BARE], {"twr": "0.075000"}, large_flow_pct="60")
        self.assertEqual(of(small, "cashflow", "warning"), [])


class XirrTests(unittest.TestCase):
    def test_xirr_microsoft_example(self) -> None:
        flows = [(date.fromisoformat(d), float(a)) for d, a in MS]
        self.assertEqual(six(xirr(flows)), "0.373363")
        self.assertEqual(six(xirr(flows, 360)), "0.367407")
        self.assertIsNone(xirr([(date(2025, 1, 1), 5.0), (date(2025, 6, 1), 6.0)]))

    def test_xirr_360_day_exponent_is_error(self) -> None:
        dated = [{"date": d, "amount": a} for d, a in MS]
        r = cash([], {"xirr": "0.367407"}, dated_flows=dated, period_end="2009-04-01", period_start="2008-01-01")
        errors = of(r, "cashflow", "error")
        self.assertEqual(len(errors), 1)
        self.assertIn("matches a 360-day exponent", errors[0].message)
        ok = cash([], {"xirr": "0.373363"}, dated_flows=dated, period_end="2009-04-01", period_start="2008-01-01")
        self.assertEqual(ok.findings, [])


class CommandLine(unittest.TestCase):
    def test_valid_sample_exits_0(self) -> None:
        code, out, err = run(sample("valid.json"))
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith("files: 1, reports: 3, errors: 0, warnings: 0" + NL))

    def test_fail_sample_exits_1(self) -> None:
        code, out, err = run(sample("fail.json"))
        self.assertEqual((code, err), (1, ""))
        for text in ("BAD-1 ratio error", "BAD-2 growth error", "BAD-3 drawdown error", "BAD-4 cashflow error"):
            self.assertIn(text, out)
        self.assertTrue(out.endswith("files: 1, reports: 4, errors: 5, warnings: 1" + NL))

    def test_json_output(self) -> None:
        code, out, err = run(sample("fail.json"), "--json")
        doc = json.loads(out)
        self.assertEqual((code, len(doc["reports"])), (1, 4))
        self.assertEqual(doc["reports"][0]["figures"]["sharpe"], "0.391100")

    def test_invalid_json_exits_2(self) -> None:
        code, out, err = run(b"{not json")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "error: t.json: the file is not valid UTF-8 JSON" + NL)

    def test_ddof_2_exits_2(self) -> None:
        doc = {"reports": [{"id": "S-1", "kind": "series", "returns": S, "periods_per_year": 252,
                            "conventions": {"ddof": 2, "annualization": 252, "rf": "0", "rf_mode": "annual_geometric", "missing": "skip", "sortino": "target_downside"}}]}
        code, out, err = run(doc)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("ddof must be a whole number from 0 to 1", err)

    def test_single_return_exits_2(self) -> None:
        doc = {"reports": [{"id": "S-1", "kind": "series", "returns": ["0.01", None], "periods_per_year": 252,
                            "conventions": {"ddof": 1, "annualization": 252, "rf": "0", "rf_mode": "annual_geometric", "missing": "skip", "sortino": "target_downside"}}]}
        code, out, err = run(doc)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("at least 2 non-missing returns", err)

    def test_flow_after_period_end_exits_2(self) -> None:
        doc = {"reports": [{"id": "C-1", "kind": "cashflow", "period_start": "2025-11-01", "period_end": "2025-11-30", "begin_value": "100", "end_value": "110",
                            "flows": [{"date": "2025-12-01", "amount": "5"}], "large_flow_pct": "10", "day_weight": "end_of_day", "label": "TWR"}]}
        code, out, err = run(doc)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("flow date 2025-12-01 is outside the period", err)

    def test_bad_values_exit_2(self) -> None:
        base = json.loads(sample("valid.json").decode("utf-8"))["reports"][0]
        for key, value in (("returns", ["0.01", "1.5"]), ("returns", ["0.01", 0.02]), ("returns", ["0.01", "abc"]), ("kind", "other"), ("extra", 1)):
            doc = dict(base)
            doc[key] = value
            self.assertEqual(run({"reports": [doc]})[0], 2, key)
        del base["conventions"]
        self.assertIn("missing required key conventions", run({"reports": [base]})[2])
        conv = {"ddof": 1, "annualization": 252, "rf": "0", "rf_mode": "nope", "missing": "skip", "sortino": "target_downside"}
        self.assertEqual(run({"reports": [dict(base, conventions=conv)]})[0], 2)

    def test_usage_errors_exit_2(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(main([], out, err), 2)
        self.assertEqual(err.getvalue(), "error: expected [--json] FILE..." + NL)
        self.assertEqual(main(["--nope", "x.json"], out, err), 2)
        self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
