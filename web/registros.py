"""Table-backed forms for the academic model. Each request uses the active DB role."""
import json
from flask import abort, flash, redirect, render_template, request, session, url_for
from mensajes import FormError
import psycopg
from psycopg import sql

from app import app, conectar, login_requerido, msg, pagina_autorizada


# Primary key order also determines the row links for composite keys.
KEYS = {
    "zona": ("id_zona",), "persona": ("id_persona",), "rescatista": ("id_persona",),
    "adoptante": ("id_persona",), "veterinario": ("id_persona",),
    "hogar_temporal": ("id_hogar",), "hogar_especie": ("id_hogar", "especie"),
    "rescate": ("id_rescate",), "rescate_rescatista": ("id_rescate", "id_persona"),
    "animal": ("id_animal",), "perro": ("id_animal",), "gato": ("id_animal",),
    "otro": ("id_animal",), "estancia": ("id_animal", "id_hogar", "id_persona", "fecha_inicio"),
    "solicitud_adopcion": ("id_animal", "id_persona", "fecha_solicitud"),
    "adopcion": ("id_animal", "id_persona", "fecha_adopcion"),
    "seguimiento": ("id_animal", "id_persona", "fecha_adopcion", "num_seguimiento"),
    "clinica": ("id_clinica",), "vacuna": ("id_vacuna",),
    "atencion_medica": ("id_animal", "num_atencion"),
    "vacunacion": ("id_animal", "num_atencion"), "cirugia": ("id_animal", "num_atencion"),
    "tratamiento": ("id_animal", "num_atencion"),
}
PARENTS = {"hogar_especie": "hogar_temporal", "rescate_rescatista": "rescate",
           "perro": "animal", "gato": "animal", "otro": "animal"}
TITLES = {"hogar_especie": "Especies aceptadas", "rescate_rescatista": "Rescatistas asignados",
          "perro": "Perros", "gato": "Gatos", "otro": "Otras especies"}
CREATE_VIEWS = {"rescate": "rescate_nuevo", "animal": "animal_nuevo",
                "solicitud_adopcion": "solicitudes", "adopcion": "solicitudes"}
SUBTYPES = {"perro", "gato", "otro"}
AUTO_IDS = {"zona", "persona", "hogar_temporal", "clinica", "vacuna"}
NUMBERED_DETAILS = {"atencion_medica", "seguimiento"}
APP_DELETE = {"rescate_rescatista", "hogar_especie", "solicitud_adopcion"}
CHOICES = {
    "especie": ("perro", "gato", "otro"), "especie_destino": ("perro", "gato", "otro"),
    "sexo": ("hembra", "macho"), "tipo_vivienda": ("casa", "departamento", "vecindad", "otro"),
    "tamano": ("chico", "mediano", "grande"), "nivel_energia": ("bajo", "medio", "alto"),
    "medio": ("visita", "llamada", "mensaje", "videollamada"),
    "tipo_ingreso": ("rescate_en_calle", "reporte_ciudadano", "entrega_voluntaria"),
}
TYPES = {"clinica": ("publica", "privada", "universitaria", "asociacion_civil"),
         "atencion_medica": ("consulta", "vacunacion", "cirugia", "tratamiento")}
LOOKUPS = {
    "id_animal": "SELECT id_animal AS id, COALESCE(nombre, especie::text) AS label FROM animal",
    "id_hogar": "SELECT id_hogar AS id, COALESCE(alias, calle) AS label FROM hogar_temporal",
    "id_rescate": "SELECT id_rescate AS id, descripcion_lugar AS label FROM rescate",
    "id_zona": "SELECT id_zona AS id, concat_ws(', ', colonia, municipio) AS label FROM zona",
    "id_clinica": "SELECT id_clinica AS id, nombre AS label FROM clinica",
    "id_vacuna": "SELECT id_vacuna AS id, concat_ws(' · ', nombre, especie_destino) AS label FROM vacuna",
}
LOOKUPS["id_madre"] = LOOKUPS["id_animal"]
LABELS = {
    "id_animal": "Animal", "id_hogar": "Hogar temporal", "id_rescate": "Rescate",
    "id_zona": "Zona", "id_clinica": "Clínica", "id_vacuna": "Vacuna", "id_madre": "Madre",
    "id_persona": "Persona", "intervalo_refuerzo_dias": "Intervalo de refuerzo (días)",
    "especie_destino": "Especie", "fecha_inicio": "Fecha de ingreso", "fecha_fin": "Fecha de salida",
    "motivo_salida": "Motivo de salida", "fecha_proxima_dosis": "Próxima dosis", "dosis_num": "Dosis",
    "num_atencion": "N.º de atención", "num_seguimiento": "N.º de seguimiento",
    "ap_paterno": "Apellido paterno", "ap_materno": "Apellido materno", "telefono": "Teléfono",
    "capacidad_max": "Capacidad máxima", "cp": "Código postal", "direccion": "Dirección",
}


@app.template_filter("field_label")
def field_label(name, table):
    if name == "id_persona" and table in PERSON_ROLES:
        return PERSON_ROLES[table].capitalize()
    return LABELS.get(name, name.replace("_", " ").capitalize())
PERSON_ROLES = {"estancia": "rescatista", "rescate_rescatista": "rescatista",
                "seguimiento": "adoptante", "atencion_medica": "veterinario"}


def parent_options(conn, table):
    if table == "seguimiento":
        columns = ("id_animal", "id_persona", "fecha_adopcion")
        rows = conn.execute("""
            SELECT d.*, concat_ws(' · ', a.nombre, p.nombres, p.ap_paterno, d.fecha_adopcion) AS label
            FROM adopcion d JOIN animal a USING (id_animal) JOIN persona p USING (id_persona)
            ORDER BY fecha_adopcion DESC, d.id_animal
        """).fetchall()
        label = "Adopción"
    elif table in ("vacunacion", "cirugia", "tratamiento"):
        columns = ("id_animal", "num_atencion")
        rows = conn.execute("""
            SELECT m.*, concat_ws(' · ', a.nombre, m.fecha, m.num_atencion) AS label
            FROM atencion_medica m JOIN animal a USING (id_animal)
            WHERE m.tipo = %s ORDER BY m.fecha DESC, m.id_animal, m.num_atencion
        """, (table,)).fetchall()
        label = "Atención médica"
    else:
        return (), "", {}
    return columns, label, {json.dumps([str(r[k]) for k in columns]): r["label"] for r in rows}


def access(table):
    if table not in KEYS:
        abort(404)
    page = pagina_autorizada(PARENTS.get(table, table))
    return TITLES.get(table, page["titulo"])


def can_delete(table):
    return session["rol"] == "admin" or (session["rol"] == "app" and table in APP_DELETE)


def identifiers(names):
    return sql.SQL(", ").join(map(sql.Identifier, names))


def key_filter(table):
    return sql.SQL(" AND ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in KEYS[table])


def key_values(table):
    try:
        return [request.args[k] for k in KEYS[table]]
    except KeyError:
        abort(400)


def assign_number(conn, table, values):
    keys = KEYS[table]
    number = keys[-1]
    scope = keys[:-1]
    lock_name = ":".join([table, *(str(values[k]) for k in scope)])
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (lock_name,))
    query = sql.SQL("SELECT COALESCE(MAX({}), 0) + 1 AS id FROM {}").format(
        sql.Identifier(number), sql.Identifier(table))
    if scope:
        query += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(
            sql.SQL("{} = %s").format(sql.Identifier(k)) for k in scope)
    values[number] = conn.execute(query, [values[k] for k in scope]).fetchone()["id"]


@app.get("/registros/<table>")
@login_requerido
def registros(table):
    title = access(table)
    q = request.args.get("q", "").strip()
    offset = max(0, request.args.get("pagina", 1, type=int) - 1) * 50
    if table == "hogar_temporal":
        return foster_directory(q, offset)
    with conectar() as conn:
        rows = conn.execute(sql.SQL(
            "SELECT r.* FROM {} AS r WHERE strpos(lower(r::text), lower(%s)) > 0 "
            "ORDER BY {} DESC LIMIT 51 OFFSET %s"
        ).format(sql.Identifier(table), identifiers(KEYS[table])), (q, offset)).fetchall()
    return render_template("registros.html", table=table, title=title, rows=rows[:50],
                           more=len(rows) > 50, page=offset // 50 + 1, q=q,
                           keys=KEYS[table], create_view=CREATE_VIEWS.get(table),
                           allow_create=table not in SUBTYPES, allow_delete=can_delete(table),
                           related={k: TITLES[k] for k, parent in PARENTS.items() if parent == table})


def foster_directory(q, offset):
    species = request.args.get("especie", "")
    available = request.args.get("cupo") == "libre"
    if species and species not in CHOICES["especie"]:
        abort(400)
    with conectar() as conn:
        totals = conn.execute("""
            SELECT count(*) AS activos, coalesce(sum(h.capacidad_max), 0) AS capacidad,
                   (SELECT count(*) FROM estancia e JOIN hogar_temporal t USING (id_hogar)
                    WHERE t.activo AND e.fecha_fin IS NULL) AS ocupados
            FROM hogar_temporal h WHERE h.activo
        """).fetchone()
        rows = conn.execute("""
            SELECT h.*, z.colonia, z.municipio,
                   concat_ws(' ', p.nombres, p.ap_paterno, p.ap_materno) AS responsable,
                   ocupacion.ocupados, admision.especies
            FROM hogar_temporal h JOIN zona z USING (id_zona) JOIN persona p USING (id_persona)
            CROSS JOIN LATERAL (SELECT count(*) AS ocupados FROM estancia e
                WHERE e.id_hogar = h.id_hogar AND e.fecha_fin IS NULL) ocupacion
            CROSS JOIN LATERAL (SELECT array_agg(s.especie::text ORDER BY s.especie) AS especies
                FROM hogar_especie s WHERE s.id_hogar = h.id_hogar) admision
            WHERE strpos(lower(concat_ws(' ', h::text, z.colonia, z.municipio,
                         p.nombres, p.ap_paterno, p.ap_materno)), lower(%(q)s)) > 0
              AND (NOT %(available)s OR (h.activo AND ocupacion.ocupados < h.capacidad_max))
              AND (%(species)s::text = '' OR admision.especies IS NULL OR %(species)s = ANY(admision.especies))
            ORDER BY h.activo DESC, (h.capacidad_max - ocupacion.ocupados) DESC, h.id_hogar DESC
            LIMIT 51 OFFSET %(offset)s
        """, dict(q=q, available=available, species=species, offset=offset)).fetchall()
    return render_template("hogares.html", rows=rows[:50], more=len(rows) > 50,
                           page=offset // 50 + 1, totals=totals, q=q, available=available,
                           species=species, options=CHOICES["especie"], allow_delete=can_delete("hogar_temporal"))


def fields_for(conn, table, editing):
    fields = conn.execute("""
        SELECT column_name AS name, data_type, character_maximum_length AS length,
               is_nullable = 'NO' AND column_default IS NULL AS required,
               column_default IS NOT NULL AS has_default, domain_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s ORDER BY ordinal_position
    """, (table,)).fetchall()
    hidden = set(KEYS[table]) if editing or table in AUTO_IDS else set()
    if table in NUMBERED_DETAILS:
        hidden.add(KEYS[table][-1])
    if table == "animal":
        hidden.update(("especie", "estado_actual"))
    if table == "solicitud_adopcion":
        hidden.add("estado")
    for f in fields:
        name = f["name"]
        if name in hidden:
            continue
        f["choices"] = TYPES.get(table, ()) if name == "tipo" else CHOICES.get(name, ())
        if f["data_type"] == "boolean":
            f["choices"] = ("true", "false")
        f["kind"] = {"integer": "number", "date": "date",
                     "timestamp without time zone": "datetime-local"}.get(f["data_type"], "text")
        lookup = LOOKUPS.get(name)
        if name == "id_persona":
            lookup = "SELECT p.id_persona AS id, concat_ws(' ', nombres, ap_paterno, ap_materno) AS label FROM persona p"
            if table in PERSON_ROLES:
                lookup += " JOIN " + PERSON_ROLES[table] + " USING (id_persona)"
        if lookup:
            f["options"] = conn.execute(lookup + " ORDER BY label, id").fetchall()
        yield f


@app.route("/registros/<table>/<action>", methods=["GET", "POST"])
@login_requerido
def registro_form(table, action):
    title = access(table)
    if action not in ("nuevo", "editar", "eliminar"):
        abort(404)
    if action == "editar" and table in ("hogar_especie", "rescate_rescatista"):
        abort(404)
    if session["rol"] == "consulta" or (action == "eliminar" and not can_delete(table)):
        abort(403)
    editing = action != "nuevo"
    if not editing and table in CREATE_VIEWS:
        return redirect(url_for(CREATE_VIEWS[table]))
    if not editing and table in SUBTYPES:
        return redirect(url_for("animal_nuevo"))
    key = key_values(table) if editing else []
    target = sql.Identifier(table)
    with conectar() as conn:
        row = {"id_animal": request.args.get("animal", "")} if table == "estancia" else {}
        if editing:
            row = conn.execute(sql.SQL("SELECT * FROM {} WHERE {}").format(
                target, key_filter(table)), key).fetchone()
            if row is None:
                abort(404)
        fields = list(fields_for(conn, table, editing))
        if table == "adopcion" and row.get("fecha_devolucion") is not None:
            for field in fields:
                if field["name"] == "fecha_devolucion":
                    field["required"] = True
        parent_keys, parent_label, parents = ((), "", {}) if editing else parent_options(conn, table)
        fields = [f for f in fields if f["name"] not in parent_keys]
        if request.method == "POST":
            try:
                if action == "eliminar":
                    result = conn.execute(sql.SQL("DELETE FROM {} WHERE {}").format(
                        target, key_filter(table)), key)
                else:
                    values = {}
                    if parent_keys:
                        selected = request.form.get("parent", "")
                        if selected not in parents:
                            raise FormError("Selecciona un registro relacionado válido.")
                        values.update(zip(parent_keys, json.loads(selected)))
                    for field in fields:
                        name = field["name"]
                        value = request.form.get(name, "").strip()
                        if not value and (field["required"] or (editing and field["has_default"])):
                            raise FormError("Completa el campo " + name.replace("_", " ") + ".")
                        if value and field["choices"] and value not in field["choices"]:
                            raise FormError("Opción inválida en " + name.replace("_", " ") + ".")
                        if field["domain_name"] == "d_telefono" and not (
                                len(value) == 10 and value.isascii() and value.isdigit()):
                            raise FormError("El teléfono debe tener 10 dígitos.")
                        if value or editing or not field["has_default"]:
                            values[name] = value or None
                    if editing:
                        assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(
                            sql.Identifier(name)) for name in values)
                        result = conn.execute(sql.SQL("UPDATE {} SET {} WHERE {}").format(
                            target, assignments, key_filter(table)), [*values.values(), *key])
                    else:
                        if table in AUTO_IDS or table in NUMBERED_DETAILS:
                            assign_number(conn, table, values)
                        if table == "vacunacion" and not values["fecha_proxima_dosis"]:
                            next_dose = conn.execute("""
                                SELECT m.fecha + v.intervalo_refuerzo_dias AS fecha
                                FROM atencion_medica m CROSS JOIN vacuna v
                                WHERE m.id_animal=%s AND m.num_atencion=%s AND v.id_vacuna=%s
                            """, (values["id_animal"], values["num_atencion"],
                                  values["id_vacuna"])).fetchone()
                            values["fecha_proxima_dosis"] = next_dose["fecha"] if next_dose else None
                        placeholders = sql.SQL(", ").join(sql.Placeholder() for _ in values)
                        result = conn.execute(sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                            target, identifiers(values), placeholders), list(values.values()))
                if result.rowcount != 1:
                    abort(404)
                conn.commit()
            except (psycopg.Error, ValueError) as exc:
                conn.rollback()
                flash(msg(exc))
            else:
                flash("Registro eliminado." if action == "eliminar" else "Registro guardado.")
                return redirect(url_for("registros", table=table))
    return render_template("registro_form.html", title=title, table=table, action=action,
                           fields=fields, values=request.form if request.method == "POST" else row,
                           row=row, parent_label=parent_label, parents=parents)
