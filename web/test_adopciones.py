"""Verify the handover transaction with the operation role in a seeded test database."""
from contextlib import contextmanager
import os
import unittest
from unittest.mock import patch

from flask import session
from app import app, conectar


@unittest.skipUnless(os.getenv("HUELLARED_TEST_DB") == "1", "Requires an isolated seeded database")
class HandoverTest(unittest.TestCase):
    def test_approval_with_open_absent_or_future_stay(self):
        client = app.test_client()
        with client.session_transaction() as s:
            s.update(rol="app", _csrf="test")
        form = dict(id_animal=1, id_persona=3, fecha="2026-11-10", accion="aprobar", _csrf="test")
        with app.test_request_context():
            session["rol"] = "app"
            with conectar() as conn:
                @contextmanager
                def connection():
                    with conn.transaction():
                        yield conn

                for offset in (None, -1, 1):
                    with self.subTest(offset=offset), conn.transaction(force_rollback=True):
                        if offset is not None:
                            conn.execute("INSERT INTO estancia (id_animal,id_hogar,id_persona,fecha_inicio) "
                                         "VALUES (1,1,1,CURRENT_DATE + %s::int)", (offset,))
                        with patch("flujos.conectar", connection):
                            response = client.post("/m/solicitud_adopcion/resolver", data=form)
                        self.assertEqual(response.status_code, 302)
                        row = conn.execute("""
                            SELECT s.estado, a.estado_actual, d.fecha_adopcion, e.fecha_fin, e.motivo_salida
                            FROM solicitud_adopcion s JOIN animal a USING (id_animal)
                            LEFT JOIN adopcion d USING (id_animal,id_persona)
                            LEFT JOIN estancia e ON e.id_animal=a.id_animal
                            WHERE a.id_animal=1 AND s.id_persona=3
                        """).fetchone()
                        if offset == 1:
                            self.assertEqual(row["estado"], "pendiente")
                            self.assertEqual(row["estado_actual"], "disponible_adopcion")
                            self.assertIsNone(row["fecha_adopcion"])
                            self.assertIsNone(row["fecha_fin"])
                        else:
                            self.assertEqual(row["estado"], "aprobada")
                            self.assertEqual(row["estado_actual"], "adoptado")
                            self.assertIsNotNone(row["fecha_adopcion"])
                            if offset == -1:
                                self.assertEqual(row["fecha_fin"], row["fecha_adopcion"])
                                self.assertEqual(row["motivo_salida"], "Adopción")
