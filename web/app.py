"""HuellaRed application, session handling and role-aware navigation."""
from mensajes import msg

import hmac
import os
import re
import secrets
from functools import wraps

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from flask import (Flask, abort, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=0, x_proto=1)
if os.environ["SECRET_KEY"].strip() in ("", "agrega-una-cadena-larga-aleatoria-aqui"):
    raise ValueError("Configura una SECRET_KEY aleatoria en .env.")
if os.getenv("COOKIE_SECURE", "1") not in ("0", "1"):
    raise ValueError("COOKIE_SECURE debe ser 0 o 1.")
app.config.update(
    SECRET_KEY=os.environ["SECRET_KEY"],
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "1") == "1",
    SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

# Rol de la web = usuario de Postgres. La base impone los permisos reales.
ROLES = {r: {"db_user": os.environ[f"DB_USER_{r.upper()}"],
             "db_pass": os.environ[f"DB_PASS_{r.upper()}"]}
         for r in ("app", "consulta", "admin")}
ETIQUETAS = {"app": ("Operación", "Registra rescates, adopciones y atención médica."),
             "consulta": ("Consulta", "Solo lectura: listados y reportes."),
             "admin": ("Administración", "Administra los datos y las cuentas de acceso.")}

T, E, A = {"app", "consulta", "admin"}, {"app", "admin"}, {"admin"}
PAGES = [
    ("rescate", "Rescates", "Operación", T),
    ("animal", "Animales", "Operación", T),
    ("estancia", "Estancias", "Operación", E),
    ("hogar_temporal", "Hogares temporales", "Operación", T),
    ("solicitud_adopcion", "Solicitudes", "Adopciones", E),
    ("adopcion", "Adopciones", "Adopciones", T),
    ("seguimiento", "Seguimientos", "Adopciones", E),
    ("atencion_medica", "Atenciones", "Salud", T),
    ("vacunacion", "Vacunación", "Salud", E),
    ("cirugia", "Cirugías", "Salud", E),
    ("tratamiento", "Tratamientos", "Salud", E),
    ("clinica", "Clínicas", "Salud", T),
    ("vacuna", "Catálogo de vacunas", "Salud", T),
    ("persona", "Personas", "Personas", T),
    ("rescatista", "Rescatistas", "Personas", T),
    ("adoptante", "Adoptantes", "Personas", T),
    ("veterinario", "Veterinarios", "Personas", T),
    ("zona", "Zonas", "Catálogos", E),
    ("reportes", "Reportes", "Análisis", T),
    ("usuarios", "Usuarios y roles", "Administración", A),
]
PAGINAS = {slug: dict(slug=slug, titulo=title, seccion=section, roles=roles)
           for slug, title, section, roles in PAGES}
TIPOS_INGRESO = ["rescate_en_calle", "reporte_ciudadano", "entrega_voluntaria"]
CONTADORES = [("Animales en cuidado", "animal", "estado_actual NOT IN ('adoptado','fallecido')"),
              ("Rescates registrados", "rescate", ""),
              ("Solicitudes pendientes", "solicitud_adopcion", "estado = 'pendiente'"),
              ("Adopciones vigentes", "adopcion", "fecha_devolucion IS NULL"),
              ("Hogares activos", "hogar_temporal", "activo")]


def conectar(rol=None):
    r = ROLES[rol or session["rol"]]
    return psycopg.connect(
        host=os.getenv("DB_HOST", "db"), port=os.getenv("DB_PORT", "5432"),
        dbname=os.environ["DB_NAME"], user=r["db_user"], password=r["db_pass"],
        row_factory=dict_row)


def login_requerido(f):
    @wraps(f)
    def interno(*a, **k):
        usuario = session.get("usuario")
        if not usuario:
            session.clear()
            return redirect(url_for("login"))
        with conectar("admin") as conn:
            account = conn.execute("SELECT rol FROM public.cuenta WHERE usuario=%s AND activa", (usuario,)).fetchone()
        if not account:
            session.clear()
            return redirect(url_for("login"))
        session["rol"] = account["rol"]
        return f(*a, **k)
    return interno


@app.before_request
def verificar_csrf():
    if request.method == "POST":
        token = session.get("_csrf")
        if not token or not hmac.compare_digest(request.form.get("_csrf", "").encode(), token.encode()):
            abort(400)


@app.after_request
def protect_responses(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if request.endpoint != "static":
        response.cache_control.no_store = True
    return response


@app.context_processor
def contexto():
    session.setdefault("_csrf", secrets.token_hex(16))
    rol, menu = session.get("rol"), {}
    if rol:
        for p in PAGINAS.values():
            if rol in p["roles"]:
                menu.setdefault(p["seccion"], []).append(p)
    route = request.view_args or {}
    module = route.get("slug") or route.get("table")
    section = PAGINAS.get(module, {}).get("seccion")
    active = {"animales": "animal", "animal_ficha": "animal", "animal_nuevo": "animal",
              "rescates": "rescate", "rescate_nuevo": "rescate", "solicitudes": "adopcion",
              "nueva_atencion": "salud"}.get(request.endpoint, module or request.endpoint)
    active = {"perro": "animal", "gato": "animal", "otro": "animal", "rescate_rescatista": "rescate",
              "estancia": "hogar_temporal", "hogar_especie": "hogar_temporal"}.get(active, active)
    active = {"Adopciones": "adopcion", "Salud": "salud"}.get(section, active)
    return {"csrf": session["_csrf"], "rol": rol, "menu": menu, "section": section, "module": module,
            "active": active,
            "rol_nombre": ETIQUETAS[rol][0] if rol else None}


@app.errorhandler(403)
@app.errorhandler(404)
def error(e):
    texto = {403: "Tu rol no tiene acceso a esta sección.", 404: "No encontramos esa página."}
    return render_template("error.html", codigo=e.code, texto=texto[e.code]), e.code


@app.errorhandler(psycopg.DataError)
def invalid_data(_error):
    return render_template("error.html", codigo=400, texto="Revisa el formato de los datos."), 400


@app.errorhandler(psycopg.OperationalError)
def database_unavailable(_error):
    return render_template("error.html", codigo=503, texto="La base de datos no está disponible."), 503


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("usuario", "").strip().lower()
        with conectar("admin") as conn:
            account = conn.execute("SELECT usuario, rol, clave_hash FROM public.cuenta WHERE usuario=%s AND activa",
                                   (username,)).fetchone()
        if account and check_password_hash(account["clave_hash"], request.form.get("password", "")):
            session.clear()
            session.update(usuario=account["usuario"], rol=account["rol"])
            return redirect(url_for("panel"))
        flash("Usuario o contraseña incorrectos.")
    return render_template("login.html")


@app.route("/m/usuarios", methods=["GET", "POST"])
@login_requerido
def usuarios():
    pagina_autorizada("usuarios")
    with conectar() as conn:
        if request.method == "POST":
            form = request.form
            username = form.get("usuario", "").strip().lower()
            action = form.get("accion")
            if action == "crear":
                password = form.get("password", "")
                if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", username):
                    flash("Usa letras sin acentos, números, puntos, guiones o guiones bajos para el usuario.")
                elif form.get("rol") not in ROLES or len(password) < 8 or not password.strip():
                    flash("Selecciona un rol y escribe una contraseña de al menos 8 caracteres.")
                else:
                    created = conn.execute("INSERT INTO public.cuenta (usuario, clave_hash, rol) VALUES (%s,%s,%s) "
                                           "ON CONFLICT DO NOTHING", (username, generate_password_hash(password), form["rol"]))
                    flash("Cuenta creada." if created.rowcount else "Ese usuario ya existe.")
            elif action == "desactivar":
                conn.execute("LOCK TABLE public.cuenta IN SHARE ROW EXCLUSIVE MODE")
                if username == session["usuario"]:
                    flash("Tu cuenta debe permanecer activa mientras administras los usuarios.")
                elif conn.execute("SELECT 1 FROM public.cuenta WHERE usuario=%s AND activa AND rol='admin'",
                                  (session["usuario"],)).fetchone():
                    conn.execute("UPDATE public.cuenta SET activa=false WHERE usuario=%s", (username,))
                    flash("Cuenta desactivada.")
                else:
                    abort(403)
            else:
                abort(400)
            return redirect(url_for("usuarios"))
        accounts = conn.execute("SELECT usuario, rol, activa FROM public.cuenta ORDER BY usuario").fetchall()
    return render_template("usuarios.html", accounts=accounts, roles=ETIQUETAS)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/")
@login_requerido
def inicio():
    return redirect(url_for("panel"))


@app.get("/panel")
@login_requerido
def panel():
    cifras, recientes, por_estado = [], [], []
    try:
        with conectar() as c:
            for nombre, tabla, cond in CONTADORES:
                q = sql.SQL("SELECT count(*) AS n FROM {}{}").format(
                    sql.Identifier(tabla), sql.SQL(f" WHERE {cond}" if cond else ""))
                cifras.append((nombre, c.execute(q).fetchone()["n"]))
            recientes = c.execute(
                "SELECT r.id_rescate, r.fecha_hora, r.tipo_ingreso, z.colonia, z.municipio "
                "FROM rescate r JOIN zona z USING (id_zona) "
                "ORDER BY r.fecha_hora DESC LIMIT 5").fetchall()
            por_estado = c.execute("SELECT estado_actual AS estado, count(*) AS n "
                                   "FROM animal GROUP BY 1 ORDER BY 2 DESC").fetchall()
    except psycopg.Error as e:
        flash(msg(e))
    return render_template("panel.html", cifras=cifras, recientes=recientes,
                           por_estado=por_estado)


def pagina_autorizada(slug):
    p = PAGINAS.get(slug) or abort(404)
    if session["rol"] not in p["roles"]:
        abort(403)
    return p


@app.get("/m/<slug>")
@login_requerido
def modulo(slug):
    pagina_autorizada(slug)
    return redirect(url_for("registros", table=slug))


@app.route("/rescate/nuevo", methods=["GET", "POST"])
@login_requerido
def rescate_nuevo():
    if session["rol"] not in E:
        abort(403)
    with conectar() as c:
        zonas = c.execute("SELECT id_zona, colonia, municipio FROM zona "
                          "ORDER BY municipio, colonia").fetchall()
        rescatistas = c.execute(
            "SELECT r.id_persona, p.nombres || ' ' || p.ap_paterno AS nombre "
            "FROM rescatista r JOIN persona p USING (id_persona) ORDER BY nombre").fetchall()
        if request.method == "POST":
            f = request.form
            try:
                key = {}
                registros.assign_number(c, "rescate", key)
                nuevo = key["id_rescate"]
                c.execute("INSERT INTO rescate (id_rescate, descripcion_lugar, fecha_hora, "
                          "condicion_inicial, tipo_ingreso, id_zona) VALUES (%s,%s,%s,%s,%s,%s)",
                          (nuevo, f["descripcion_lugar"], f["fecha_hora"],
                           f["condicion_inicial"], f["tipo_ingreso"], int(f["id_zona"])))
                for p in f.getlist("rescatistas"):
                    c.execute("INSERT INTO rescate_rescatista (id_rescate, id_persona) "
                              "VALUES (%s, %s)", (nuevo, int(p)))
            except (psycopg.Error, ValueError, KeyError) as e:
                c.rollback()  # todo o nada
                flash(msg(e))
            else:
                flash(f"Rescate #{nuevo} registrado.")
                return redirect(url_for("modulo", slug="rescate"))
    return render_template("rescate_nuevo.html", zonas=zonas, rescatistas=rescatistas,
                           tipos=TIPOS_INGRESO, v=request.form)


import flujos  # noqa: E402,F401  (registra las rutas de flujos.py)
import registros  # noqa: E402,F401
