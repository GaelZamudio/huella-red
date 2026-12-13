# HuellaRed

**Animal rescue, foster care and adoption in one shared record.**

HuellaRed helps rescue teams answer three questions about each animal. Where did it come from? What care has it received? Where can it go next? Staff can review a rescue, find a foster home with space, record medical visits and follow an adoption through to a possible return.

This academic project uses **Flask, Jinja and PostgreSQL 17**. The interface is in Spanish. The walkthrough uses the labels shown on screen.

[Quick start](#quick-start) · [Guided demo](#guided-demo) · [Architecture](#architecture) · [Data integrity](#data-integrity) · [Access control](#access-control) · [Testing](#testing) · [Troubleshooting](#troubleshooting)

![HuellaRed dashboard showing six animals in care, three recent rescues and three pending applications](docs/images/dashboard.png)

*The dashboard on a fresh installation. Select a status in the chart legend to open the corresponding animal list.*

## Quick start

Install Docker with the Compose v2 plugin and Git. On Windows, start Docker Desktop in Linux container mode. Docker builds both Python environments. The commands below use PowerShell 7.1 or later.

### 1. Get the project

```powershell
git clone https://github.com/GaelZamudio/huella-red.git
cd huella-red
Copy-Item env.example .env
```

### 2. Configure the first administrator

Open `.env` and fill in every blank value. Use a password manager to generate distinct credentials. Keep this file private.

| Setting | Purpose |
| --- | --- |
| `SECRET_KEY` | Random key for signing Flask sessions. Use at least 32 random bytes. Changing it invalidates existing sessions. |
| `BOOTSTRAP_ADMIN_USER`, `BOOTSTRAP_ADMIN_PASSWORD` | First web account. The username defaults to `admin`. Use a password of at least eight characters. |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Database name and PostgreSQL administrator credentials for initialization. |
| `HUELLARED_APP_PASSWORD`, `HUELLARED_CONSULTA_PASSWORD`, `HUELLARED_ADMIN_PASSWORD` | Passwords for the three database identities used by the web application. |
| `POSTGRES_PORT` | Host port for an optional SQL client. Defaults to `5433`. |
| `COOKIE_SECURE` | Use `0` for local HTTP and `1` for HTTPS. |

### 3. Start the services

```powershell
docker compose up --build -d
docker compose ps -a
```

Wait for `postgres` to report **healthy** and `web` to be **running**. Both `configurar` and `semilla` should exit with code **0**. Open [HuellaRed](http://localhost:8000) and sign in with the bootstrap account.

Under **Administración → Usuarios y roles → Crear cuenta**, create a personal **Operación** account. Sign out using the arrow beside your username and sign back in with the new account.

> **Existing installations**
>
> Keep the original `.env` and `data/` directory. Back up the database before upgrading. If upgrading from role selection, add the bootstrap settings before rebuilding. The initializer creates the first administrator only when the account table is empty. Editing the bootstrap password later does not reset an existing account.

## Guided demo

The seed contains six animals from three rescues, one active foster home and three pending applications. The screenshots come from a running instance with fictional records. Following the walkthrough changes your local demo data.

### Follow Canela from rescue to adoption

1. In **Rescates**, find rescue **#1** in Roma Norte. In **Animales**, search for **Canela** and open her profile. Her timeline includes the rescue and Mariana Soto’s application.
2. Choose **Registrar vacunación**. The form selects Canela and the visit type. Choose **Agregar vacuna al catálogo…**, enter `Vacuna de demostración`, set the example interval to `30` days and leave the next dose blank. Select **Guardar atención**. The timeline shows the dose and the calculated follow-up date.

   ![Canela’s profile after recording the sample vaccination, with the pending application and rescue below it](docs/images/animal-profile.png)

3. Open **Adopciones → Solicitudes → Pendientes**. Find Canela and select **Aprobar**. Reopen her profile and check for **Adoptado** and the active adoption notice.
4. Return to **Panel**. With the original sample data, pending applications drop from **3 to 2** and active adoptions rise from **0 to 1**.

<details>
<summary>View the three pending applications before approval</summary>

![Pending applications for Rocky, Luna and Canela with approval and rejection controls](docs/images/applications.png)

</details>

### Find a foster placement

Open **Hogares**, select **Gato**, check **Solo con cupo** and choose **Filtrar**. Casa Ana accepts any species. Max occupies one of its four places, leaving three available. The summary covers all active homes. Filters apply to the directory below it.

To start a stay, open an eligible animal’s profile and select **Asignar hogar temporal**. Use **Registrar salida del hogar** when the animal leaves.

<details>
<summary>View network capacity and Casa Ana’s occupancy</summary>

![Foster directory showing Casa Ana at 25 percent occupancy and three available places](docs/images/foster-homes.png)

</details>

### Check a report against its CSV

In **Reportes**, choose **gato** and select **Filtrar**. The two cats in the sample data were rescued in Del Valle. Luna is available for adoption and Michi is receiving care. Select a status in the legend to see the matching animals, or choose **Descargar CSV** and sum the **Animales** column to verify the chart total.

![Report filtered to cats showing two animals in Del Valle across two statuses](docs/images/reports.png)

## Architecture

[Docker Compose](compose.yaml) runs two long-lived services and two initialization jobs on the local host. Solid arrows show runtime connections. Dotted arrows show the order in which Compose starts the services.

```mermaid
flowchart TB
    browser["Browser"]
    client["Optional SQL client · pgAdmin"]
    subgraph host["Local host · Docker Compose"]
        web["web<br/>Python 3.12 · Gunicorn · Flask<br/>Jinja · Psycopg 3"]
        db[("postgres<br/>PostgreSQL 17")]
        setup["configurar<br/>Python 3.13 · inicializar.py<br/>Schema, migrations and roles"]
        seed["semilla<br/>psql · semilla.sql<br/>Initial demo records"]
        disk[("Persistent data<br/>./data")]
        web -->|"SQL · postgres:5432"| db
        db <-->|"Bind mount"| disk
        db -.->|"pg_isready succeeds"| setup
        setup -.->|"Exit 0"| seed
        seed -.->|"Exit 0"| web
    end
    browser -->|"HTTP · 127.0.0.1:8000"| web
    client -->|"SQL · 127.0.0.1:5433"| db
    classDef service fill:#143f36,color:#ffffff,stroke:#143f36
    classDef job fill:#e3efe9,color:#143f36,stroke:#468575
    classDef external fill:#fff6eb,color:#453726,stroke:#bb9669
    class web,db service
    class setup,seed job
    class browser,client,disk external
```

**Request flow.** Gunicorn runs two workers. Flask checks the session and route permissions, then uses Psycopg to execute parameterized SQL. Jinja renders the response. Bootstrap Grid and Bootstrap Icons support the responsive interface, and Chart.js renders the status charts.

**Startup and persistence.** The [initializer](db/inicializar.py) takes a transaction-level advisory lock, applies the [base schema](db/esquema.sql) and [numbered migrations](db/migraciones), then configures roles and the first account. It records each migration’s SHA-256 checksum. Add a new migration for a schema change instead of editing one already applied.

A new schema requests the [demo seed](db/semilla.sql) once. The seed consumes that request and inserts the records in one transaction. A failure rolls back both operations. Subsequent starts preserve edits and deletions.

Both published ports bind to `127.0.0.1`. A host SQL client uses `POSTGRES_PORT`, while containers use `postgres:5432`. Run `docker compose down` to stop the stack. PostgreSQL stores its files in `./data`, mounted at `/var/lib/postgresql/data`.

## Data integrity

The relational model links each animal to one rescue. A rescue can involve several animals and several rescuers. Foster stays, medical visits and adoptions retain their own dates and identifiers so the animal’s history survives each change of status.

| Workflow | Enforced behavior |
| --- | --- |
| Foster care | An open stay occupies one place. Admission and reopening require an active home with capacity and a compatible species. An empty species list accepts all species. A home’s capacity cannot fall below current occupancy. |
| Medical care | A visit and its clinical details are saved together. The detail must match the visit type. A vaccine must match the animal’s species, including after catalog edits. A newly assigned next dose cannot be in the past. |
| Adoption | The animal must be available when an application is submitted and approved. Approval creates the adoption, marks the animal adopted, closes any open stay and rejects competing pending applications in one transaction. |
| Return | Recording a return changes the animal’s status to **rescatado**. Staff can correct the date or reason, but the recorded date cannot be cleared. An active adoption blocks foster placement. |

The [adoption workflow](web/flujos.py), [medical visit handler](web/salud.py) and [record editor](web/registros.py) coordinate operations across tables. PostgreSQL applies foreign keys, checks, unique indexes and triggers to protect the stored records.

## Access control

People sign in with individual web accounts. Flask rechecks account status and role on every protected request. Deactivation takes effect on the next request. Passwords are stored as Werkzeug hashes, and state-changing forms require a CSRF token.

| Web role | PostgreSQL login → group | Scope |
| --- | --- | --- |
| **Consulta** | `huellared_consulta` → `hr_consulta` | Read domain records and export reports through permitted views. |
| **Operación** | `huellared_app` → `hr_app` | Read, create and update domain records. Delete permissions cover only `hogar_especie`, `rescate_rescatista` and `solicitud_adopcion`. |
| **Administración** | `huellared_admin` → `hr_admin` | Manage domain tables and create or deactivate web accounts. |

The application uses the administrator identity for account lookups. Domain queries use the signed-in user’s assigned database role. See the [role grants](db/seguridad/roles.sql) and [account configuration](db/seguridad/configurar.py).

## Testing

> **Use a disposable installation.** The integration tests create accounts and modify records. Start with a separate fresh checkout and its own empty `data/` directory. Stop any other HuellaRed stack first because the default container name and host ports are shared.

Follow the quick start in that checkout. Run the following commands from its root before changing the sample data. Use the default bootstrap username `admin` for this test installation. When prompted, enter the password from its `.env` file.

```powershell
docker compose run --rm --no-deps -v ./db:/checks:ro semilla psql -f /checks/tests/seed-once.sql
$testPassword = Read-Host "Test administrator password" -MaskInput
try {
    docker compose exec -T -e HUELLARED_TEST_DB=1 -e "BOOTSTRAP_ADMIN_PASSWORD=$testPassword" web python -m unittest discover -v
} finally {
    Remove-Variable testPassword
}
```

The [seed regression](db/tests/seed-once.sql) checks that a deleted rescue assignment stays deleted. The Python suite covers authentication, permissions, concurrent registrations, foster capacity, adoption transitions, medical records and CSV totals. A successful run ends with `OK`. A run that skips the database tests does not verify the installation.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Compose reports a missing variable | Compare `.env` with [env.example](env.example). Fill in all required secrets and run `docker compose config --quiet`. |
| The web service never starts | Run `docker compose ps -a` and `docker compose logs configurar semilla`. Both jobs must finish successfully. |
| Sign-in returns to the login page | Check that `COOKIE_SECURE` matches HTTP or HTTPS. After editing `.env`, run `docker compose up -d` to recreate affected services. |
| Docker Hub or pip times out during the build | Check connectivity to the registry or package index and retry `docker compose up --build -d`. |
| A database client cannot connect | Use the host address `127.0.0.1` and the port in `POSTGRES_PORT`. Check the database health with `docker compose ps`. |
