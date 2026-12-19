import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from main import generate, review
from quotes import evaluate


SOURCE = Path("data/quotes")


class QuoteTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.report = generate(SOURCE, self.out)
        self.rows = {r["id"]: r for r in self.report["quotes"]}

    def test_evidence(self):
        for key, row in self.rows.items():
            path = SOURCE / f"{key}.txt"
            lines = path.read_text(encoding="utf8").splitlines()
            for field in row["fields"].values():
                self.assertEqual(field["fragment"], lines[field["line"] - 1])
                self.assertEqual(field["file"], path.name)
                self.assertEqual(field["supplier"], row["fields"]["supplier"]["value"])
        self.assertEqual([self.rows[k]["fields"]["days"]["value"] for k in "ABC"], [21, 14, 35])
        self.assertEqual(self.rows["A"]["fields"]["months"]["value"], 12)

    def test_duplicate(self):
        a, copy = self.rows["A"], self.rows["A2"]
        self.assertEqual(copy["duplicate_of"], "A")
        self.assertEqual(copy["sha256"], a["sha256"])
        self.assertNotIn("price", copy)
        self.assertEqual(self.report["ranking"], ["A", "C"])

    def test_missing_and_power(self):
        self.assertEqual(self.rows["A"]["missing"], [])
        self.assertEqual(self.rows["C"]["missing"], ["garantía"])
        b = self.rows["B"]
        self.assertEqual(b["missing"], ["kW COP", "garantía"])
        self.assertIsNone(b["kw_cop"])
        self.assertEqual(b["status"], "pendiente")
        self.assertEqual(b["price"]["usd"], "160000.00")

    def test_threshold_unit_and_rating_independently(self):
        path = self.out / "X.txt"
        for power, status in [("1500 kW PRP", "pendiente"), ("1500 kVA COP", "pendiente"),
                              ("1199 kW COP", "insuficiente"), ("1200 kW COP", "comparable")]:
            with self.subTest(power=power):
                text = (SOURCE / "A.txt").read_text(encoding="utf8")
                path.write_text(text.replace("1.200 kW COP", power), encoding="utf8")
                self.assertEqual(evaluate([path])[0]["quotes"][0]["status"], status)

    def test_fx(self):
        self.assertEqual(self.rows["C"]["price"], dict(currency="EUR", amount=170000,
                                                      rate="1.10", usd="187000.00"))
        self.assertEqual(self.rows["A"]["price"]["usd"], "185000.00")

    def test_audit(self):
        events = [json.loads(line) for line in (self.out / "decisions.jsonl").read_text(encoding="utf8").splitlines()]
        for event in events:
            self.assertTrue(event["reason"])
        results = {(e["id"], e["rule"]): e["result"] for e in events}
        self.assertEqual(results["A2", "deduplicate"], "A")
        self.assertEqual(results["B", "eligibility"], "pendiente")
        self.assertEqual(results["C", "normalize"], self.rows["C"]["price"])
        self.assertEqual(results["C", "missing"], ["garantía"])
        self.assertEqual(results["B", "draft"], "requiere confirmación")
        self.assertEqual(results[None, "ranking"], ["A", "C"])

    def test_drafts(self):
        drafts = {p.stem: p.read_text(encoding="utf8") for p in (self.out / "drafts").glob("*.txt")}
        self.assertEqual(set(drafts), {"B", "C"})
        self.assertIn("kW COP", drafts["B"])
        self.assertNotIn("kW COP", drafts["C"])
        for draft in drafts.values():
            self.assertIn("garantía", draft)

    def test_confirmation(self):
        folder = self.out / "approved"
        preview = StringIO()
        with redirect_stdout(preview), patch("sys.stdin.isatty", return_value=True):
            with patch("builtins.input", return_value="CONFIRMAR C"):
                review(self.report, "B", folder)
            self.assertFalse(folder.exists())
            self.assertIn(self.rows["B"]["draft"], preview.getvalue())
            with patch("builtins.input", return_value="CONFIRMAR B"):
                review(self.report, "B", folder)
            self.assertEqual((folder / "B.txt").read_bytes(), (self.out / "drafts/B.txt").read_bytes())

    def test_reject_pipe(self):
        with redirect_stdout(StringIO()), patch("sys.stdin.isatty", return_value=False):
            with self.assertRaises(ValueError):
                review(self.report, "B", self.out / "approved")

    def test_invalid_input(self):
        path = self.out / "X.txt"
        for extra in ["Precio: EUR 190000", "Entrega: mañana"]:
            path.write_bytes((SOURCE / "A.txt").read_bytes() + extra.encode())
            with self.assertRaisesRegex(ValueError, "inválido o repetido"):
                evaluate([path])

    def test_demo_reproducible(self):
        def snapshot(folder):
            return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
        self.assertEqual(snapshot(self.out), snapshot(Path("demo")))
        self.assertEqual(json.loads((self.out / "report.json").read_text(encoding="utf8")), self.report)
