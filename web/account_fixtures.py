"""Provision session identities for tests running against a disposable database."""
from app import conectar


def use_test_role(session, role):
    username = "fixture-" + role
    with conectar("admin") as conn:
        conn.execute("INSERT INTO public.cuenta (usuario, rol, clave_hash) VALUES (%s,%s,'') "
                     "ON CONFLICT DO NOTHING", (username, role))
    session.update(usuario=username, rol=role)
