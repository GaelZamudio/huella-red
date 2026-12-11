"""Exercise foster admission and departure using the seeded operation role."""
import os
import unittest

import psycopg
from flask import session
from app import app, conectar


@unittest.skipUnless(os.getenv("HUELLARED_TEST_DB") == "1", "Requires an isolated seeded database")
class FosterCapacityTest(unittest.TestCase):
    def test_active_adoption_blocks_foster_admission_transfer_and_reopening(self):
        with app.test_request_context():
            session["rol"] = "app"
            with conectar() as conn, conn.transaction(force_rollback=True):
                # An existing installation may already contain overlapping records.
                conn.execute("INSERT INTO adopcion (id_animal,id_persona,fecha_adopcion) VALUES (2,3,CURRENT_DATE)")
                conn.execute("""INSERT INTO hogar_temporal
                    (id_hogar,calle,numero,cp,capacidad_max,id_persona,id_zona)
                    VALUES (50,'Prueba','1','03100',4,1,1)""")
                with self.assertRaises(psycopg.errors.CheckViolation) as failure, conn.transaction():
                    conn.execute("UPDATE estancia SET id_hogar=50 WHERE id_animal=2")
                self.assertEqual(failure.exception.diag.constraint_name, "ck_foster_active_adoption")
                conn.execute("UPDATE estancia SET fecha_fin=CURRENT_DATE WHERE id_animal=2")
                reopen = "UPDATE estancia SET fecha_fin=NULL WHERE id_animal=2"
                for query in [reopen, """INSERT INTO estancia (id_animal,id_hogar,id_persona,fecha_inicio)
                                         VALUES (2,50,1,CURRENT_DATE)"""]:
                    with self.assertRaises(psycopg.errors.CheckViolation) as failure, conn.transaction():
                        conn.execute(query)
                    self.assertEqual(failure.exception.diag.constraint_name, "ck_foster_active_adoption")
                conn.execute("UPDATE adopcion SET fecha_devolucion=CURRENT_DATE WHERE id_animal=2")
                conn.execute(reopen)

    def test_species_list_on_admission_and_reopening(self):
        with app.test_request_context():
            session["rol"] = "app"
            with conectar() as conn, conn.transaction(force_rollback=True):
                admit = """INSERT INTO estancia (id_animal,id_hogar,id_persona,fecha_inicio)
                           VALUES (%s,1,1,CURRENT_DATE)"""
                conn.execute(admit, (3,))  # A cat in an unrestricted home.
                conn.execute("INSERT INTO hogar_especie VALUES (1,'perro')")
                conn.execute(admit, (1,))  # A dog on the list.
                conn.execute("UPDATE estancia SET fecha_fin=CURRENT_DATE WHERE id_animal=3")
                reopen = "UPDATE estancia SET fecha_fin=NULL WHERE id_animal=3"
                for query, args in [(admit, (4,)), (reopen, ())]:
                    with self.assertRaises(psycopg.errors.CheckViolation) as failure, conn.transaction():
                        conn.execute(query, args)
                    self.assertEqual(failure.exception.diag.constraint_name, "ck_foster_species")
                conn.execute("DELETE FROM hogar_especie WHERE id_hogar=1")
                conn.execute(reopen)

    def test_last_place_and_reopening_a_stay(self):
        with app.test_request_context():
            session["rol"] = "app"
            with conectar() as conn, conn.transaction(force_rollback=True):
                # The seed already has one open stay at this home.
                conn.execute("UPDATE hogar_temporal SET capacidad_max=2 WHERE id_hogar=1")
                admit = """INSERT INTO estancia (id_animal,id_hogar,id_persona,fecha_inicio)
                           VALUES (%s,1,1,CURRENT_DATE)"""
                conn.execute(admit, (1,))
                with self.assertRaises(psycopg.errors.CheckViolation) as failure, conn.transaction():
                    conn.execute("UPDATE estancia SET fecha_fin=CURRENT_DATE + 1 WHERE id_animal=1")
                self.assertEqual(failure.exception.diag.constraint_name, "ck_estancia_salida_no_futura")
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
