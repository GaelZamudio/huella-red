"""Exercise the filtered report and its CSV export against seeded data."""
import csv
from io import StringIO
import os
import unittest

from account_fixtures import use_test_role
from app import app


@unittest.skipUnless(os.getenv("HUELLARED_TEST_DB") == "1", "Requires an isolated demo database")
class ReportTest(unittest.TestCase):
    def test_read_only_csv_matches_seeded_cats(self):
        client = app.test_client()
        with client.session_transaction() as session:
            use_test_role(session, "consulta")
        self.assertEqual(client.get("/m/reportes?especie=gato").status_code, 200)
        response = client.get("/m/reportes?especie=gato&formato=csv")
        self.assertEqual(response.mimetype, "text/csv")
        rows = list(csv.DictReader(StringIO(response.get_data(as_text=True))))
        self.assertEqual({r["Especie"] for r in rows}, {"gato"})
        self.assertEqual(sum(int(r["Animales"]) for r in rows), 2)
