# HuellaRed

HuellaRed is an academic information system for animal rescue and adoption. It connects each animal to its rescue, foster stays, medical history and adoption records. The web interface is in Spanish.

## Run locally

Install Docker with the Compose plugin. On Windows, start Docker Desktop with Linux containers enabled. From PowerShell on a fresh checkout, run

```powershell
git clone https://github.com/GaelZamudio/huella-red.git
cd huella-red
Copy-Item env.example .env
```

Fill in the blank values in `.env` before starting the services. Generate a random `SECRET_KEY` with a password manager and use a different password for each PostgreSQL account. The `HUELLARED_*_PASSWORD` variables configure the database identities used by the web roles. Set `BOOTSTRAP_ADMIN_USER` and `BOOTSTRAP_ADMIN_PASSWORD` for the first administrator. Web passwords require at least eight characters. Use `COOKIE_SECURE=0` for local HTTP and `1` for HTTPS. Keep `.env` private.

```powershell
docker compose up --build -d
docker compose ps -a
```

Open [HuellaRed on localhost](http://localhost:8000). The `postgres` and `web` services stay running. The `configurar` and `semilla` jobs exit with status 0 after preparing the database. If startup stops before the web service is ready, inspect the jobs with `docker compose logs configurar semilla`. Stop the stack with `docker compose down`. Database files persist in the local `data/` directory.

## Walk through the demo

A fresh installation loads the demo records once. Restarting Compose or upgrading an existing database preserves edits and deletions. If the first seed run fails, PostgreSQL rolls it back and the next run can retry.

When upgrading from role-based sign-in, add the bootstrap settings to your existing `.env` before rebuilding. The initializer creates the first administrator only when the account table is empty. Subsequent starts preserve accounts and password hashes. **Usuarios y roles** lets administrators create and deactivate accounts. Deactivation takes effect on the user's next protected request. Each signed-in user's assigned role selects the PostgreSQL identity for domain queries.

1. Sign in with the bootstrap administrator, open **Administración → Usuarios y roles**, and create a personal **Operación** account. Sign out and use that account for the walkthrough.
2. Open **Rescates** and choose a rescue. In **Animales**, open an animal's profile to see its origin and timeline.
3. Open **Adopciones → Solicitudes**. On a fresh database, the seed includes three pending requests. Approve one to create an adoption.
4. Check **Adopciones** and reopen the animal's profile. Approval records the handover to the adopter. In one transaction, HuellaRed records the adoption, marks the animal as adopted, closes its open foster stay (if any) on the adoption date with the reason **Adopción**, and rejects other pending requests for that animal. This step updates the local demo data.

## Working with records

Recording a return date on an active adoption moves the animal back to **rescatado** in the same transaction. Staff can review the animal before marking it available for adoption again.
After a return is recorded, staff can correct its date or reason. The date must remain present so the adoption stays closed.

The module lists support search and pagination. In **Animales**, **Rescates** and **Solicitudes**, use **Ver registros y detalles** to open the underlying records. Forms use existing people, zones, animals and other related records as selectable values. The available actions depend on the active role.

To record a vaccination, open an animal's profile and choose **Registrar atención → Vacunación**. Select a vaccine or add one to the catalog in the same form, enter the dose number and save. Leaving the next dose date blank uses the vaccine's booster interval when available. The visit and its details are committed together and appear in the animal's timeline. The same form supports consultations, surgery and treatment. Open **Salud** to start a visit without first selecting an animal or to review recent visits across animals.

The animal profile also links to foster placement. Select **Asignar hogar temporal** to start a stay or **Registrar salida del hogar** to update an open stay.

While an adoption is active, the animal cannot enter another foster home or reopen a stay. Recording the return makes foster placement available again.

Each vaccine dose must match the animal's species, including doses entered through the record editor. Catalog edits must preserve the species compatibility of previously administered doses.

Each open stay occupies one place. PostgreSQL checks the home's active status and capacity on admission or reopening. Record the departure once the animal has left, using today's date or an earlier date. Saving the departure frees the place. A capacity change must accommodate all current residents.

A foster home with an empty species list accepts any species. When the list has entries, new admissions, transfers into the home and reopened stays must match one of them. Removing the last entry makes the home unrestricted again.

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
