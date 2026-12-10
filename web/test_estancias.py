"""Exercise foster admission and departure using the seeded operation role."""
import os
import unittest

import psycopg
from flask import session
from app import app, conectar


@unittest.skipUnless(os.getenv("HUELLARED_TEST_DB") == "1", "Requires an isolated seeded database")
class FosterCapacityTest(unittest.TestCase):
    def test_last_place_and_reopening_a_stay(self):
        with app.test_request_context():
            session["rol"] = "app"
            with conectar() as conn, conn.transaction(force_rollback=True):
                # The seed already has one open stay at this home.
                conn.execute("UPDATE hogar_temporal SET capacidad_max=2 WHERE id_hogar=1")
                admit = """INSERT INTO estancia (id_animal,id_hogar,id_persona,fecha_inicio)
                           VALUES (%s,1,1,CURRENT_DATE)"""
                conn.execute(admit, (1,))
                for query, args in [(admit, (3,)), ("UPDATE hogar_temporal SET capacidad_max=1 WHERE id_hogar=1", ())]:
                    with self.assertRaises(psycopg.errors.CheckViolation) as failure, conn.transaction():
                        conn.execute(query, args)
                    self.assertEqual(failure.exception.diag.constraint_name, "ck_foster_occupancy")
                conn.execute("UPDATE estancia SET fecha_fin=CURRENT_DATE WHERE id_animal=1")
                conn.execute(admit, (3,))
                with self.assertRaises(psycopg.errors.CheckViolation), conn.transaction():
                    conn.execute("UPDATE estancia SET fecha_fin=NULL WHERE id_animal=1")
                conn.execute("UPDATE hogar_temporal SET activo=false WHERE id_hogar=1")
                with self.assertRaises(psycopg.errors.CheckViolation) as failure, conn.transaction():
                    conn.execute(admit, (6,))
                self.assertEqual(failure.exception.diag.constraint_name, "ck_foster_active")
