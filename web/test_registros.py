"""Integration checks for record forms. Run only against a disposable seeded DB."""
import os
import json
import unittest
from uuid import uuid4

from account_fixtures import use_test_role
from app import app
from registros import KEYS


@unittest.skipUnless(os.getenv("HUELLARED_TEST_DB") == "1", "Requires an isolated demo database")
class RecordViewsTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.token = uuid4().hex
        self.login("admin")

    def login(self, role):
        with self.client.session_transaction() as session:
            use_test_role(session, role)
            session["_csrf"] = self.token

    def test_all_record_pages(self):
        for table in KEYS:
            with self.subTest(table=table):
                self.assertEqual(self.client.get("/registros/" + table).status_code, 200)
                self.assertEqual(self.client.get("/registros/" + table + "/nuevo",
                                                 follow_redirects=True).status_code, 200)

    def test_clinic_lifecycle_and_roles(self):
        self.login("consulta")
        path = "/registros/clinica"
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(self.client.get(path + "/nuevo").status_code, 403)
        self.login("app")
        form = dict(nombre=self.token, direccion="Calle 1", telefono="5512345678",
                    tipo="privada", _csrf=self.token)
        self.assertEqual(self.client.post(path + "/nuevo", data=form).status_code, 302)
        from app import conectar
        from flask import session
        with app.test_request_context():
            session["rol"] = "app"
            with conectar() as conn:
                clinic = conn.execute("SELECT id_clinica FROM clinica WHERE nombre=%s", (self.token,)).fetchone()
        key = "?id_clinica=" + str(clinic["id_clinica"])
        form["direccion"] = "Calle 2"
        self.assertEqual(self.client.post(path + "/editar" + key, data=form).status_code, 302)
        self.assertIn(b"Calle 2", self.client.get(path, query_string={"q": self.token}).data)
        self.assertEqual(self.client.post(path + "/eliminar" + key, data=form).status_code, 403)
        self.login("admin")
        self.assertEqual(self.client.post(path + "/eliminar" + key, data=form).status_code, 302)
        self.assertEqual(self.client.get(path + "/editar" + key).status_code, 404)

    def test_medical_detail_uses_the_selected_visit(self):
        self.login("app")
        base = "/registros/"
        visit = dict(id_animal="1", num_atencion="1", fecha="2026-11-01",
                     tipo="tratamiento", _csrf=self.token)
        self.assertEqual(self.client.post(base + "atencion_medica/nuevo", data=visit).status_code, 302)
        data = dict(parent=json.dumps(["1", "1"]), diagnostico="Control", duracion_dias="7",
                    _csrf=self.token)
        self.assertEqual(self.client.post(base + "tratamiento/nuevo", data=data).status_code, 302)
        self.assertIn(b"Control", self.client.get(base + "tratamiento").data)
        response = self.client.post(base + "cirugia/nuevo", data=data)
        self.assertIn("Selecciona un registro relacionado válido.".encode(), response.data)
        key = "?id_animal=1&num_atencion=1"
        edit = base + "atencion_medica/editar" + key
        response = self.client.post(edit, data=dict(visit, tipo="cirugia"))
        self.assertIn(b"El tipo elegido es incompatible", response.data)
        self.assertEqual(self.client.post(edit, data=dict(visit, observaciones="Control posterior")).status_code, 302)
        self.assertIn(b"Control posterior", self.client.get(base + "atencion_medica").data)
        self.login("admin")
        self.assertEqual(self.client.post(base + "atencion_medica/eliminar" + key,
                                          data={"_csrf": self.token}).status_code, 302)
        self.assertEqual(self.client.get(base + "tratamiento/editar" + key).status_code, 404)
