"""Check concurrent submissions through the rescue and animal registration forms."""
from concurrent.futures import ThreadPoolExecutor
import os
from threading import Barrier
import unittest
from uuid import uuid4

from flask import session
from account_fixtures import use_test_role
from app import app, conectar


@unittest.skipUnless(os.getenv("HUELLARED_TEST_DB") == "1", "Requires an isolated seeded database")
class RegistrationTest(unittest.TestCase):
    def test_concurrent_registrations(self):
        marker = uuid4().hex
        for path, fields, query in [
            ("/rescate/nuevo", dict(descripcion_lugar=marker, fecha_hora="2026-10-30T09:00",
                                    condicion_inicial="Estable", tipo_ingreso="rescate_en_calle", id_zona="1"),
             "SELECT id_rescate FROM rescate WHERE descripcion_lugar=%s"),
            ("/m/animal/nuevo", dict(nombre=marker, especie="perro", sexo="hembra", id_rescate="1",
                                     tamano="chico", energia="medio", apto_ninos="si"),
             "SELECT id_animal FROM animal JOIN perro USING (id_animal) WHERE nombre=%s"),
        ]:
            ready = Barrier(4)

            def submit(_):
                client = app.test_client()
                with client.session_transaction() as s:
                    use_test_role(s, "app")
                    s["_csrf"] = marker
                ready.wait(timeout=10)
                return client.post(path, data=dict(fields, _csrf=marker)).status_code

            with self.subTest(path=path), ThreadPoolExecutor(max_workers=4) as pool:
                self.assertEqual(list(pool.map(submit, range(4))), [302] * 4)
                with app.test_request_context():
                    session["rol"] = "app"
                    with conectar() as conn:
                        self.assertEqual(len(conn.execute(query, (marker,)).fetchall()), 4)
