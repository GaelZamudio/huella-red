"""Integration coverage for individual sign-in and session revocation."""
import os
import unittest
from uuid import uuid4

from app import app, conectar
from werkzeug.security import check_password_hash


@unittest.skipUnless(os.getenv("HUELLARED_TEST_DB") == "1", "Requires an isolated database")
class AccountTest(unittest.TestCase):
    def post(self, client, path, **data):
        client.get("/login")
        with client.session_transaction() as s:
            data["_csrf"] = s["_csrf"]
        return client.post(path, data=data)

    def test_personal_sign_in_and_revocation(self):
        admin = app.test_client()
        self.assertEqual(self.post(admin, "/login", usuario=os.getenv("BOOTSTRAP_ADMIN_USER", "admin"),
                                   password=os.environ["BOOTSTRAP_ADMIN_PASSWORD"]).status_code, 302)
        for role in ("consulta", "app"):
            username, password = uuid4().hex, uuid4().hex
            self.post(admin, "/m/usuarios", accion="crear", usuario=username, password=password, rol=role)
            with conectar("admin") as conn:
                stored = conn.execute("SELECT clave_hash FROM public.cuenta WHERE usuario=%s", (username,)).fetchone()
                self.assertTrue(check_password_hash(stored["clave_hash"], password))
            user = app.test_client()
            self.assertEqual(self.post(user, "/login", usuario=username, password="wrong").status_code, 200)
            self.assertEqual(self.post(user, "/login", usuario=username, password=password, rol="admin").status_code, 302)
            self.assertEqual(user.get("/panel").status_code, 200)
            self.assertEqual(user.get("/m/usuarios").status_code, 403)
            with user.session_transaction() as s:
                self.assertEqual((s["usuario"], s["rol"]), (username, role))
            self.post(admin, "/m/usuarios", accion="desactivar", usuario=username)
            self.assertEqual(user.get("/panel").location, "/login")
            self.assertEqual(self.post(user, "/login", usuario=username, password=password).status_code, 200)

    def test_old_role_only_session_requires_login(self):
        client = app.test_client()
        with client.session_transaction() as s:
            s["rol"] = "admin"
        self.assertEqual(client.get("/m/usuarios").location, "/login")
