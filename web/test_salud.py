"""Exercise atomic medical visits with the permissions used by the web UI."""
import os
from datetime import date, timedelta
import unittest
from uuid import uuid4

import psycopg
from flask import session
from account_fixtures import use_test_role
from app import app, conectar
from registros import assign_number


@unittest.skipUnless(os.getenv("HUELLARED_TEST_DB") == "1", "Requires an isolated seeded database")
class MedicalVisitTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.token = uuid4().hex
        with self.client.session_transaction() as s:
            use_test_role(s, "app")
            s["_csrf"] = self.token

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
            use_test_role(s, "consulta")
        self.assertEqual(self.client.get("/salud").status_code, 200)
        self.assertNotIn(b"Registrar atenci", self.client.get("/m/animal/3").data)
        self.assertEqual(self.client.get("/salud/nueva").status_code, 403)
        self.assertEqual(self.save("consulta").status_code, 403)

    def test_record_editors_preserve_vaccine_species(self):
        name = "Vacuna " + self.token
        self.save("vacunacion", id_vacuna="nueva", nombre_vacuna=name, dosis_num="1")
        with app.test_request_context():
            session["rol"] = "app"
            with conectar() as conn:
                dose = conn.execute("""SELECT d.* FROM vacunacion d JOIN vacuna v USING (id_vacuna)
                                       WHERE v.nombre=%s""", (name,)).fetchone()
                key = {}
                assign_number(conn, "vacuna", key)
                dog = key["id_vacuna"]
                conn.execute("INSERT INTO vacuna (id_vacuna,nombre,especie_destino) VALUES (%s,%s,'perro')",
                             (dog, name))
                with self.assertRaises(psycopg.errors.CheckViolation) as failure, conn.transaction():
                    conn.execute("UPDATE animal SET especie='perro' WHERE id_animal=3")
                self.assertEqual(failure.exception.diag.constraint_name, "ck_vaccine_species_history")
                with self.assertRaises(psycopg.errors.CheckViolation) as failure, conn.transaction():
                    conn.execute("INSERT INTO vacunacion (id_animal,num_atencion,id_vacuna,dosis_num) "
                                 "VALUES (3,%s,%s,2)", (dose["num_atencion"], dog))
                self.assertEqual(failure.exception.diag.constraint_name, "ck_dose_species")
        response = self.client.post("/registros/vacunacion/editar", query_string={
            "id_animal": 3, "num_atencion": dose["num_atencion"]},
            data=dict(_csrf=self.token, id_vacuna=dog, dosis_num=1))
        self.assertIn("Selecciona una vacuna para la especie".encode(), response.data)
        response = self.client.post("/registros/vacuna/editar", query_string={"id_vacuna": dose["id_vacuna"]},
                                    data=dict(_csrf=self.token, nombre=name, especie_destino="perro"))
        self.assertIn("incompatible con las dosis".encode(), response.data)
        response = self.client.post("/registros/vacuna/editar", query_string={"id_vacuna": dose["id_vacuna"]},
                                    data=dict(_csrf=self.token, nombre=name, especie_destino="gato",
                                              intervalo_refuerzo_dias=30))
        self.assertEqual(response.status_code, 302)
