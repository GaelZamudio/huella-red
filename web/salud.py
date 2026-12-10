"""Medical visits and their clinical details share one transaction."""
from datetime import date

import psycopg
from flask import abort, flash, redirect, render_template, request, session, url_for

from app import app, conectar, login_requerido
from mensajes import FormError, msg
from registros import TYPES, assign_number


VISITS = """
    SELECT m.id_animal, a.nombre, m.fecha, m.tipo, m.observaciones,
           concat_ws(' · ', v.nombre,
               CASE WHEN d.dosis_num IS NOT NULL THEN 'Dosis ' || d.dosis_num END,
               CASE WHEN d.fecha_proxima_dosis IS NOT NULL THEN
                    'Próxima dosis ' || to_char(d.fecha_proxima_dosis, 'DD/MM/YYYY') END,
               s.tipo_cirugia, s.complicaciones, t.diagnostico,
               CASE WHEN t.duracion_dias IS NOT NULL THEN t.duracion_dias || ' días' END,
               m.observaciones) AS detalle
    FROM atencion_medica m JOIN animal a USING (id_animal)
    LEFT JOIN vacunacion d USING (id_animal, num_atencion)
    LEFT JOIN vacuna v USING (id_vacuna)
    LEFT JOIN cirugia s USING (id_animal, num_atencion)
    LEFT JOIN tratamiento t USING (id_animal, num_atencion)
"""
TITLES = {"consulta": "Consulta", "vacunacion": "Vacunación", "cirugia": "Cirugía", "tratamiento": "Tratamiento"}


@app.get("/salud")
@login_requerido
def salud():
    with conectar() as conn:
        visits = conn.execute(VISITS + " ORDER BY m.fecha DESC, m.id_animal, m.num_atencion DESC LIMIT 50").fetchall()
    return render_template("salud.html", visits=visits, titles=TITLES)


def required(form, name):
    value = form.get(name, "").strip()
    if not value:
        raise FormError("Completa los campos obligatorios de la atención.")
    return value


def save_vaccination(conn, animal, number, form):
    vaccine = required(form, "id_vacuna")
    if vaccine == "nueva":
        new = {}
        assign_number(conn, "vacuna", new)
        vaccine = new["id_vacuna"]
        conn.execute("""
            INSERT INTO vacuna (id_vacuna, nombre, especie_destino, intervalo_refuerzo_dias)
            SELECT %s, %s, especie, %s FROM animal WHERE id_animal=%s
        """, (vaccine, required(form, "nombre_vacuna"), form.get("intervalo") or None, animal))
    result = conn.execute("""
        INSERT INTO vacunacion (id_animal, num_atencion, id_vacuna, dosis_num, fecha_proxima_dosis)
        SELECT m.id_animal, m.num_atencion, v.id_vacuna, %s,
               COALESCE(%s::date, m.fecha + v.intervalo_refuerzo_dias)
        FROM atencion_medica m JOIN animal a USING (id_animal)
        JOIN vacuna v ON v.especie_destino=a.especie
        WHERE m.id_animal=%s AND m.num_atencion=%s AND v.id_vacuna=%s
    """, (required(form, "dosis_num"), form.get("proxima") or None, animal, number, vaccine))
    if result.rowcount != 1:
        raise FormError("Selecciona una vacuna del catálogo para la especie de este animal.")


@app.route("/salud/nueva", methods=["GET", "POST"])
@login_requerido
def nueva_atencion():
    if session["rol"] not in ("app", "admin"):
        abort(403)
    form = request.form
    animal = form.get("id_animal") if request.method == "POST" else request.args.get("animal", "")
    with conectar() as conn:
        animals = conn.execute("SELECT id_animal, nombre, especie FROM animal ORDER BY nombre, id_animal").fetchall()
        schedule_today = conn.execute("SELECT (CURRENT_TIMESTAMP AT TIME ZONE 'America/Mexico_City')::date AS day").fetchone()["day"]
        vaccines = conn.execute("SELECT * FROM vacuna ORDER BY nombre, especie_destino").fetchall()
        vets = conn.execute("SELECT id_persona, concat_ws(' ', nombres, ap_paterno) AS nombre FROM veterinario "
                            "JOIN persona USING (id_persona) ORDER BY nombre").fetchall()
        clinics = conn.execute("SELECT id_clinica, nombre FROM clinica ORDER BY nombre").fetchall()
        if request.method == "POST":
            try:
                with conn.transaction():
                    kind = required(form, "tipo")
                    if kind not in TYPES["atencion_medica"]:
                        raise FormError("Selecciona un tipo de atención.")
                    key = {"id_animal": required(form, "id_animal")}
                    assign_number(conn, "atencion_medica", key)
                    number = key["num_atencion"]
                    conn.execute("""
                        INSERT INTO atencion_medica
                        (id_animal,num_atencion,fecha,tipo,observaciones,id_persona,id_clinica)
                        VALUES (%s,%s,%s,%s,%s,%s,%s)
                    """, (animal, number, required(form, "fecha"), kind, form.get("observaciones") or None,
                          form.get("id_persona") or None, form.get("id_clinica") or None))
                    if kind == "vacunacion":
                        save_vaccination(conn, animal, number, form)
                    elif kind == "cirugia":
                        conn.execute("INSERT INTO cirugia (id_animal,num_atencion,tipo_cirugia,complicaciones) "
                                     "VALUES (%s,%s,%s,%s)", (animal, number, required(form, "tipo_cirugia"),
                                                               form.get("complicaciones") or None))
                    elif kind == "tratamiento":
                        conn.execute("INSERT INTO tratamiento (id_animal,num_atencion,diagnostico,duracion_dias) "
                                     "VALUES (%s,%s,%s,%s)", (animal, number, required(form, "diagnostico"),
                                                               required(form, "duracion_dias")))
                conn.commit()
            except (psycopg.Error, FormError) as exc:
                conn.rollback()
                flash(msg(exc))
            else:
                flash("Atención registrada en el historial.")
                return redirect(url_for("animal_ficha", id=int(animal)))
    return render_template("atencion.html", f=form, animal=animal, animals=animals, vaccines=vaccines,
                           vets=vets, clinics=clinics, titles=TITLES, today=date.today().isoformat(),
                           schedule_today=schedule_today)
