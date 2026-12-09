"""Table-backed forms for the academic model. Each request uses the active DB role."""
from flask import abort, flash, redirect, render_template, request, session, url_for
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


@app.get("/registros/<table>")
@login_requerido
def registros(table):
    title = access(table)
    q = request.args.get("q", "").strip()
    offset = max(0, request.args.get("pagina", 1, type=int) - 1) * 50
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


def fields_for(conn, table, editing):
    fields = conn.execute("""
        SELECT column_name AS name, data_type, character_maximum_length AS length,
               is_nullable = 'NO' AND column_default IS NULL AS required,
               column_default IS NOT NULL AS has_default, domain_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s ORDER BY ordinal_position
    """, (table,)).fetchall()
    hidden = set(KEYS[table]) if editing or table in AUTO_IDS else set()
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
        yield f


@app.route("/registros/<table>/<action>", methods=["GET", "POST"])
@login_requerido
def registro_form(table, action):
    title = access(table)
    if action not in ("nuevo", "editar", "eliminar"):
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
        row = {}
        if editing:
            row = conn.execute(sql.SQL("SELECT * FROM {} WHERE {}").format(
                target, key_filter(table)), key).fetchone()
            if row is None:
                abort(404)
        fields = list(fields_for(conn, table, editing))
        if request.method == "POST":
            try:
                if action == "eliminar":
                    result = conn.execute(sql.SQL("DELETE FROM {} WHERE {}").format(
                        target, key_filter(table)), key)
                else:
                    values = {}
                    for field in fields:
                        name = field["name"]
                        value = request.form.get(name, "").strip()
                        if not value and (field["required"] or (editing and field["has_default"])):
                            raise ValueError("Completa el campo " + name.replace("_", " ") + ".")
                        if value and field["choices"] and value not in field["choices"]:
                            raise ValueError("Opción inválida en " + name.replace("_", " ") + ".")
                        if field["domain_name"] == "d_telefono" and not (
                                len(value) == 10 and value.isascii() and value.isdigit()):
                            raise ValueError("El teléfono debe tener 10 dígitos.")
                        if value or editing or not field["has_default"]:
                            values[name] = value or None
                    if editing:
                        assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(
                            sql.Identifier(name)) for name in values)
                        result = conn.execute(sql.SQL("UPDATE {} SET {} WHERE {}").format(
                            target, assignments, key_filter(table)), [*values.values(), *key])
                    else:
                        if table in AUTO_IDS:
                            column = KEYS[table][0]
                            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (table,))
                            values[column] = conn.execute(sql.SQL(
                                "SELECT COALESCE(MAX({}), 0) + 1 AS id FROM {}"
                            ).format(sql.Identifier(column), target)).fetchone()["id"]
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
                           row=row)
