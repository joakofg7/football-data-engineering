import copy, json, sqlite3, tempfile, unittest
from pathlib import Path
from src.pipeline import build, normalize_match, snapshot, validate_payload, ROOT
class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw=ROOT/"data/raw"
        cls.payload=json.loads((cls.raw/"bl1_2023.json").read_text())
    def test_schedule(self):
        self.assertEqual(validate_payload(self.payload,2023),{"records":306,"teams":18,"matchdays":34})
    def test_duplicate_matches_rejected(self):
        bad=copy.deepcopy(self.payload);bad[-1]=bad[0]
        with self.assertRaisesRegex(ValueError,"Duplicate"): validate_payload(bad,2023)
    def test_missing_final_rejected(self):
        bad=copy.deepcopy(self.payload[0]);bad["matchResults"]=[]
        with self.assertRaisesRegex(ValueError,"final score"): normalize_match(bad,2023)
    def test_unfinished_is_not_zero_zero(self):
        bad=copy.deepcopy(self.payload[0]);bad["matchIsFinished"]=False
        _,m=normalize_match(bad,2023)
        self.assertEqual(m[-3:],(0,None,None))
    def test_wrong_season(self):
        with self.assertRaisesRegex(ValueError,"wrong season"): normalize_match(self.payload[0],2024)
    def test_incomplete_schedule(self):
        with self.assertRaisesRegex(ValueError,"Incomplete"): validate_payload(self.payload[:-1],2023)
    def test_snapshot_receipt_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            raw=Path(d); (raw/"bl1_2023.json").write_text("[]")
            (raw/"bl1_2023.meta.json").write_text(json.dumps({"sha256":"wrong","source_url":"https://api.openligadb.de/getmatchdata/bl1/2023"}))
            with self.assertRaisesRegex(ValueError,"receipt mismatch"): snapshot(2023,raw,offline=True)
    def test_build_repeated_and_relational_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            o=Path(d); report=build([2023,2024],self.raw,o,offline=True)
            self.assertTrue(all(all(s["checks"].values()) for s in report["seasons"]))
            def counts():
                with sqlite3.connect(o/"football.sqlite") as db:
                    return (db.execute("select count(*) from fixture").fetchone()[0],
                            db.execute("select count(*) from team_match").fetchone()[0],
                            db.execute("pragma foreign_key_check").fetchall())
            self.assertEqual(counts(),(612,1224,[]))
            build([2023,2024],self.raw,o,offline=True)
            self.assertEqual(counts(),(612,1224,[]))
    def test_failed_build_preserves_existing_database(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"out"; build([2023],self.raw,out,offline=True)
            original=(out/"football.sqlite").read_bytes()
            with self.assertRaises(FileNotFoundError): build([2000],self.raw,out,offline=True)
            self.assertEqual((out/"football.sqlite").read_bytes(),original)
if __name__=="__main__": unittest.main()
