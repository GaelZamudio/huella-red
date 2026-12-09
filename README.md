# HuellaRed

HuellaRed is an academic information system for animal rescue and adoption. It connects each animal to its rescue, foster stays, medical history and adoption records. The web interface is in Spanish.

## Run locally

Install Docker with the Compose plugin. On Windows, start Docker Desktop with Linux containers enabled. From PowerShell on a fresh checkout, run

```powershell
git clone https://github.com/GaelZamudio/huella-red.git
cd huella-red
Copy-Item env.example .env
```

Edit `.env` before starting the services. Choose a random `SECRET_KEY` and replace the example passwords. Set `COOKIE_SECURE=0` for local HTTP or `1` for HTTPS. The `LOGIN_PASS_*` variables hold the web sign-in passwords. The `HUELLARED_*_PASSWORD` variables configure the corresponding PostgreSQL accounts.

```powershell
docker compose up --build -d
docker compose ps -a
```

Open [HuellaRed on localhost](http://localhost:8000). The `postgres` and `web` services stay running. The `configurar` and `semilla` jobs exit with status 0 after preparing the database. If startup stops before the web service is ready, inspect the jobs with `docker compose logs configurar semilla`. Stop the stack with `docker compose down`. Database files persist in the local `data/` directory.

## Walk through the demo

1. Sign in as **Operación** with the password configured in `LOGIN_PASS_APP`.
2. Open **Rescates** and choose a rescue. In **Animales**, open an animal's profile to see its origin and timeline.
3. Open **Solicitudes**. On a fresh database, the seed includes three pending requests. Approve one to create an adoption.
4. Check **Adopciones** and reopen the animal's profile. The adoption and change of animal status are committed together. This step updates the local demo data.

## Working with records

The module lists support search and pagination. In **Animales**, **Rescates** and **Solicitudes**, use **Ver registros y detalles** to open the underlying records. Forms use existing people, zones, animals and other related records as selectable values. The available actions depend on the active role.

To record a vaccination, create a visit of type `vacunacion` under **Atenciones**, then choose that visit and its vaccine under **Vacunación**. If the next dose date is left blank, the form calculates it from the visit date and the vaccine's booster interval when one is configured.

Under **Reportes**, filter animals by species to see counts by rescue location and current status. **Descargar CSV** exports the same filtered report.

## Architecture

The browser submits forms to Flask, served by Gunicorn. Flask uses psycopg and explicit SQL to connect to PostgreSQL 17 with the database identity assigned to the active web role. During startup, Compose waits for PostgreSQL, applies the schema and numbered migrations, configures the roles, loads demonstration records, and starts the web service.

| Web role | PostgreSQL group | Database privileges |
| --- | --- | --- |
| Consulta | `hr_consulta` | Read project tables. |
| Operación | `hr_app` | Read, insert and update records. Delete rows from `hogar_especie`, `rescate_rescatista` and `solicitud_adopcion`. |
| Administración | `hr_admin` | Own and administer the project's tables. |

The menu and route checks control access to web pages. PostgreSQL enforces table privileges for every SQL statement. For a database client such as pgAdmin running on the host, connect to `127.0.0.1` using `POSTGRES_PORT` (default `5433`).

## Repository guide

| Path | Purpose |
| --- | --- |
| [compose.yaml](compose.yaml) | Service configuration, startup order and local ports |
| [db/esquema.sql](db/esquema.sql) | Relational model, primary keys and foreign keys |
| [db/migraciones](db/migraciones) | Versioned schema changes and integrity rules |
| [db/seguridad](db/seguridad) | Database identities, ownership and grants |
| [db/semilla.sql](db/semilla.sql) | Fictional records used in the demonstration |
| [web](web) | Flask routes, templates and styles |
