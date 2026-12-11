"""Verify the handover transaction with the operation role in a seeded test database."""
from contextlib import contextmanager
import os
import unittest
from unittest.mock import patch
import psycopg

from flask import session
from account_fixtures import use_test_role
from app import app, conectar


@unittest.skipUnless(os.getenv("HUELLARED_TEST_DB") == "1", "Requires an isolated seeded database")
class HandoverTest(unittest.TestCase):
    def test_manual_status_respects_active_adoption(self):
        client = app.test_client()
        with client.session_transaction() as s:
            use_test_role(s, "app")
            s["_csrf"] = "test"
        url = "/m/animal/1/estado"
        form = {"_csrf": "test", "estado": "disponible_adopcion"}
        self.assertEqual(client.post(url, data=dict(form, estado="adoptado")).status_code, 400)
        with app.test_request_context():
            session["rol"] = "app"
            with conectar() as conn, conn.transaction(force_rollback=True):
                @contextmanager
                def connection():
                    with conn.transaction():
                        yield conn

                with patch("flujos.conectar", connection):
                    conn.execute("INSERT INTO adopcion (id_animal,id_persona,fecha_adopcion) VALUES (1,3,CURRENT_DATE)")
                    conn.execute("UPDATE animal SET estado_actual='adoptado' WHERE id_animal=1")
                    page = client.post(url, data=form, follow_redirects=True)
                    self.assertNotIn(b'name="estado"', page.data)
                    status = "SELECT estado_actual FROM animal WHERE id_animal=1"
                    self.assertEqual(conn.execute(status).fetchone()["estado_actual"], "adoptado")
                    conn.execute("UPDATE adopcion SET fecha_devolucion=CURRENT_DATE WHERE id_animal=1")
                    page = client.post(url, data=form, follow_redirects=True)
                    self.assertIn(b'name="estado"', page.data)
                    self.assertNotIn(b'value="adoptado"', page.data)
                    self.assertEqual(conn.execute(status).fetchone()["estado_actual"], "disponible_adopcion")
        with client.session_transaction() as s:
            use_test_role(s, "consulta")
        self.assertEqual(client.post(url, data=form).status_code, 403)

    def test_return_resets_status_once(self):
        with app.test_request_context():
            session["rol"] = "app"
            with conectar() as conn, conn.transaction(force_rollback=True):
                conn.execute("INSERT INTO adopcion (id_animal,id_persona,fecha_adopcion) VALUES (1,3,CURRENT_DATE - 2)")
                conn.execute("UPDATE animal SET estado_actual='adoptado' WHERE id_animal=1")
                update = "UPDATE adopcion SET fecha_devolucion=CURRENT_DATE, motivo_devolucion=%s WHERE id_animal=1"
                status = "SELECT estado_actual FROM animal WHERE id_animal=1"
                with self.assertRaises(psycopg.errors.CheckViolation) as failure, conn.transaction():
                    conn.execute("UPDATE adopcion SET fecha_devolucion=CURRENT_DATE + 1 WHERE id_animal=1")
                self.assertEqual(failure.exception.diag.constraint_name, "ck_adopcion_devolucion_no_futura")
                self.assertIsNone(conn.execute("SELECT fecha_devolucion FROM adopcion WHERE id_animal=1")
                                  .fetchone()["fecha_devolucion"])
                self.assertEqual(conn.execute(status).fetchone()["estado_actual"], "adoptado")
                conn.execute(update, ("Devolución",))
                self.assertEqual(conn.execute(status).fetchone()["estado_actual"], "rescatado")
                conn.execute("UPDATE animal SET estado_actual='en_atencion' WHERE id_animal=1")
                conn.execute(update, ("Motivo corregido",))
                conn.execute("UPDATE adopcion SET fecha_devolucion=CURRENT_DATE - 1 WHERE id_animal=1")
                with self.assertRaises(psycopg.errors.CheckViolation) as failure, conn.transaction():
                    conn.execute("UPDATE adopcion SET fecha_devolucion=NULL, motivo_devolucion=NULL WHERE id_animal=1")
                self.assertEqual(failure.exception.diag.constraint_name, "ck_adopcion_conservar_devolucion")
                saved = conn.execute("SELECT fecha_devolucion=CURRENT_DATE - 1 AS corrected, motivo_devolucion "
                                     "FROM adopcion WHERE id_animal=1").fetchone()
                self.assertEqual(saved, {"corrected": True, "motivo_devolucion": "Motivo corregido"})
                self.assertEqual(conn.execute(status).fetchone()["estado_actual"], "en_atencion")

    def test_stale_form_cannot_create_or_approve_a_request(self):
        client = app.test_client()
        with client.session_transaction() as s:
            use_test_role(s, "app")
            s["_csrf"] = "test"
        with app.test_request_context():
            session["rol"] = "app"
            with conectar() as conn, conn.transaction(force_rollback=True):
                @contextmanager
                def connection():
                    with conn.transaction():
                        yield conn

                conn.execute("UPDATE animal SET estado_actual='en_atencion' WHERE id_animal=1")
                form = dict(id_animal=1, id_persona=3, fecha="2026-11-10", _csrf="test")
                with patch("flujos.conectar", connection):
                    client.post("/m/solicitud_adopcion/nueva", data=dict(form, id_persona=4))
                    client.post("/m/solicitud_adopcion/resolver", data=dict(form, accion="aprobar"))
                    requests = conn.execute("SELECT estado FROM solicitud_adopcion WHERE id_animal=1").fetchall()
                    self.assertEqual(requests, [{"estado": "pendiente"}])
                    self.assertIsNone(conn.execute("SELECT 1 FROM adopcion WHERE id_animal=1").fetchone())
                    client.post("/m/solicitud_adopcion/resolver", data=dict(form, accion="rechazar"))
                    self.assertEqual(conn.execute("SELECT estado FROM solicitud_adopcion WHERE id_animal=1")
                                     .fetchone()["estado"], "rechazada")

    def test_approval_with_open_absent_or_future_stay(self):
        client = app.test_client()
        with client.session_transaction() as s:
            use_test_role(s, "app")
            s["_csrf"] = "test"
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
