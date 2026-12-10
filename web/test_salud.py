"""Exercise atomic medical visits with the permissions used by the web UI."""
import os
from datetime import date, timedelta
import unittest
from uuid import uuid4

from flask import session
from app import app, conectar


@unittest.skipUnless(os.getenv("HUELLARED_TEST_DB") == "1", "Requires an isolated seeded database")
class MedicalVisitTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.token = uuid4().hex
        with self.client.session_transaction() as s:
            s.update(rol="app", _csrf=self.token)

    def save(self, kind, **values):
        values.setdefault("fecha", (date.today() - timedelta(days=1)).isoformat())
        values.update(tipo=kind, id_animal="3", _csrf=self.token)
        return self.client.post("/salud/nueva", data=values, follow_redirects=True)

    def test_inline_vaccine_and_duplicate_rollback(self):
        vaccine = "Vacuna " + self.token
        self.assertIn(b"/salud/nueva?animal=3", self.client.get("/m/animal/3").data)
        page = self.save("vacunacion", id_vacuna="nueva", nombre_vacuna=vaccine, intervalo="30", dosis_num="1")
        self.assertIn(vaccine.encode(), page.data)
        self.assertIn((date.today() + timedelta(days=29)).strftime("%d/%m/%Y").encode(), page.data)
        with app.test_request_context():
            session["rol"] = "app"
            with conectar() as conn:
                row = conn.execute("SELECT id_vacuna FROM vacuna WHERE nombre=%s", (vaccine,)).fetchone()
                count = "SELECT count(*) AS n FROM atencion_medica WHERE id_animal=3"
                before = conn.execute(count).fetchone()
                error = self.save("vacunacion", id_vacuna=str(row["id_vacuna"]), dosis_num="1",
                                  observaciones="Conservar esto")
                self.assertIn(b"ya tiene registrada esa dosis", error.data)
                self.assertIn(b"Conservar esto", error.data)
                self.assertNotIn(b"uq_vacunacion_dosis", error.data)
                self.assertEqual(before, conn.execute(count).fetchone())

    def test_past_next_dose_is_rejected_even_when_calculated(self):
        for next_date in ("2000-01-02", ""):
            with self.subTest(next_date=next_date):
                result = self.save("vacunacion", id_vacuna="nueva", nombre_vacuna=self.token,
                                   intervalo="1", fecha="2000-01-01", proxima=next_date, dosis_num="1")
                self.assertIn("La próxima dosis debe ser hoy o después".encode(), result.data)

    def test_other_visit_types_and_read_only_access(self):
        for kind, values, expected in [
            ("consulta", {"observaciones": "Revisión general"}, "Revisión general"),
            ("cirugia", {"tipo_cirugia": "Esterilización"}, "Esterilización"),
            ("tratamiento", {"diagnostico": "Revisión", "duracion_dias": "7"}, "7 días"),
        ]:
            with self.subTest(kind=kind):
                self.assertIn(expected.encode(), self.save(kind, **values).data)
        with self.client.session_transaction() as s:
            s["rol"] = "consulta"
        self.assertEqual(self.client.get("/salud").status_code, 200)
        self.assertNotIn(b"Registrar atenci", self.client.get("/m/animal/3").data)
        self.assertEqual(self.client.get("/salud/nueva").status_code, 403)
        self.assertEqual(self.save("consulta").status_code, 403)
