"""Small offline generator checks on synthetic dbt instructions and fixtures."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from grain import declarations, propose


class TestGrain(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.task = Path(tmp.name)
        (self.task / "tests").mkdir()
        (self.task / "solution").mkdir()
        (self.task / "solution/solve.sh").write_text(
            "cat > models/report.sql\nselect data, thing_id, day, thing_key from source\n"
        )
        self.instruction = self.task / "instruction.md"
        self.instruction.write_text("#### report\nOne row per thing_id.\n")
        self.test_py = self.task / "tests/test_outputs.py"

    def generate(self, source, key="thing_id"):
        self.test_py.write_text(source)
        grain, old, new = propose(self.task, "report", key)
        self.assertEqual(source, old)
        self.assertEqual(old, self.test_py.read_text())
        self.assertIn(key, grain.keys)
        namespace = {}
        exec(new, namespace)
        return namespace

    def test_per_entity_requires_a_coverage_rule(self):
        self.test_py.write_text("def test_report(): pass")
        heading = "#### report\n### Metrics to calculate (per thing)\n"
        self.instruction.write_text(heading + "Show thing_id.")
        self.assertEqual(list(declarations(self.task)), [])
        self.instruction.write_text(
            heading + "The output must contain every thing with a non-null `thing_id`."
        )
        [g] = list(declarations(self.task))
        self.assertEqual(g.keys, ("thing_id",))

    def test_metrics_need_a_matching_pair(self):
        self.test_py.write_text("def test_report(): pass")
        heading = "#### report\nMetrics (per `thing_id`, `day`):\n"
        self.instruction.write_text(heading + "For each (thing_id, month) ...")
        self.assertEqual(list(declarations(self.task)), [])
        self.instruction.write_text(
            heading + "For each `(thing_id, day)`, calculate ..."
        )
        [g] = list(declarations(self.task))
        self.assertEqual(g.keys, ("thing_id", "day"))

    def test_row_index(self):
        code = """
def fixture(fn): return fn
def query():
    return 'select data, thing_id from main.report'
@fixture
def report_rows():
    return query()
class TestReport:
    def test_any(self, report_rows):
        assert report_rows
"""
        test = self.generate(code)["TestReport"]().test_unique_thing_id
        test([(1, 1), (1, 2)])
        with self.assertRaises(AssertionError):
            test([(1, 1), (2, 1)])

    def test_paired_key(self):
        self.instruction.write_text("#### report\nOne row per (thing_id, day).")
        code = """
def execute_scalar(conn, db_type, query):
    return conn.execute(query).fetchone()[0]
def test_report(conn):
    c, db_type = conn
    execute_scalar(c, db_type, "SELECT thing_id, day FROM main.report")
"""
        test = self.generate(code)["test_unique_thing_id_day"]
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE report (thing_id, day)")
        db.execute("INSERT INTO report VALUES (1, 2), (1, 3)")
        test((db, "sqlite"))
        db.execute("INSERT INTO report VALUES (1, 2)")
        with self.assertRaises(AssertionError):
            test((db, "sqlite"))

    def test_query_model(self):
        code = """
def query_model(model_name, columns):
    return globals()['rows']
class TestReport:
    def test_has_rows(self):
        rows = query_model("report", "thing_id")
        assert rows
"""
        ns = self.generate(code)
        test = ns["TestReport"]().test_unique_thing_id
        ns["rows"] = [(1,), (2,)]
        test()
        ns["rows"].append((2,))
        with self.assertRaises(AssertionError):
            test()

    def test_dormant_key(self):
        self.instruction.write_text(
            "#### report\nOne row per thing_id.\n| thing_key | Surrogate key (use thing_id) |"
        )
        code = '''
DB = "main"
COLUMNS = ("thing_id", "thing_key")
def execute_query(sql):
    return globals()['counts']
class TestReport:
    def test_unique_keys(self):
        query = f"""
        SELECT COUNT(*) as total, COUNT(DISTINCT thing_key) as unique_keys
        FROM {DB}.report
        """
        result = execute_query(query)
'''
        ns = self.generate(code, "thing_key")
        test = ns["TestReport"]().test_unique_keys
        ns["counts"] = [(3, 3)]
        test()
        ns["counts"] = [(3, 2)]
        with self.assertRaises(AssertionError):
            test()

    def test_derived_row_number_is_not_a_natural_key(self):
        self.instruction.write_text(
            "#### report\nGrain: One row per (date, store)\n"
            "- Required columns: `business_date`, `store_id`, `store_name`"
        )
        (self.task / "solution/solve.sh").write_text(
            "cat > models/report.sql\nselect business_date, store_name, "
            "row_number() over (order by store_name) as store_id from source\n"
        )
        code = """
def _schema_marts():
    return "main"
def execute_scalar(conn, db_type, query):
    return conn.execute(query).fetchone()[0]
def test_report(db):
    conn, db_type = db
    schema = _schema_marts()
    execute_scalar(conn, db_type, f"SELECT COUNT(*) FROM {schema}.report")
"""
        ns = self.generate(code, "business_date")
        test = ns["test_unique_business_date_store_name"]
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE report (business_date, store_name, store_id)")
        db.execute("INSERT INTO report VALUES (1, 'A', 1), (1, 'B', 2), (2, 'A', 3)")
        test((db, "sqlite"))
        db.execute("INSERT INTO report VALUES (1, 'A', 4)")
        with self.assertRaises(AssertionError):
            test((db, "sqlite"))

    def test_reject_mismatched_key(self):
        with self.assertRaisesRegex(ValueError, "modified column"):
            self.generate("# report thing_id", "other_id")

    def test_plus_separated_key(self):
        self.instruction.write_text("#### report\nOne row per thing_id + day")
        self.test_py.write_text("# report thing_id day")
        self.assertEqual(next(declarations(self.task)).keys, ("thing_id", "day"))

    def test_reject_ambiguous_grain(self):
        self.instruction.write_text(
            "#### report\nOne row per thing_id + day\nOne row per thing_id"
        )
        with self.assertRaisesRegex(ValueError, "unambiguous"):
            self.generate("# report thing_id day")


if __name__ == "__main__":
    unittest.main()
