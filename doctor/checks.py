"""The list of checks. To handle a new issue, write a check and add it to CHECKS.

A check takes the Context (see detect()) and returns a Result.
A failing Result can offer Actions (one button each). An action's `run` returns
(ok, output). If `ask` is set, the UI prompts for those values first and passes
them to `run` as arguments. `busy` is shown while the action runs.
Checks run in order and stop at the first failure, unless the Result has
blocking=False (later checks don't depend on it).
"""
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass, field

from . import odoo, postgres, winutil


@dataclass
class Action:
    label: str
    run: Callable
    ask: list[str] = field(default_factory=list)  # prompts, e.g. ["Superuser name", "Superuser password"]
    busy: str = "Working…"


@dataclass
class Result:
    ok: bool
    message: str
    actions: list[Action] = field(default_factory=list)
    blocking: bool = True


@dataclass
class Context:
    """Everything the checks need, gathered once by detect()."""
    service: str | None            # Odoo Windows service name, e.g. "odoo-server-20.0"
    conf_path: str | None          # full path of odoo.conf
    conf: dict[str, str]           # the [options] of odoo.conf, e.g. {"db_port": "5432", ...}
    pg: postgres.PgConfig | None   # the newest PostgreSQL install


def detect() -> Context:
    """Gather everything the checks need."""
    conf_path = odoo.find_conf()
    return Context(
        service=odoo.find_service(),
        conf_path=conf_path,
        conf=odoo.read_conf(conf_path) if conf_path else {},
        pg=postgres.find_newest(),
    )


def _use_odoo_role(ctx: Context) -> tuple[bool, str]:
    """Point odoo.conf at the odoo role and restart Odoo."""
    pg = ctx.pg
    odoo.write_conf(
        ctx.conf_path,
        db_host="localhost",
        db_port=pg.port,
        db_user=postgres.ODOO_USER,
        db_password=postgres.ODOO_PASSWORD,
        pg_path=pg.bin,
    )
    return odoo.restart(ctx.service)


# --- checks ------------------------------------------------------------------

def odoo_installed(ctx: Context) -> Result:
    if not ctx.service:
        return Result(False, "Odoo service not found. Install Odoo with the official Windows installer.")
    if not ctx.conf_path:
        return Result(False, f"Service {ctx.service} found but odoo.conf is missing.")
    return Result(True, f"Odoo service {ctx.service}, config {ctx.conf_path}")


def odoo_logging(ctx: Context) -> Result:
    path = odoo.log_path(ctx.conf_path)
    if path:
        return Result(True, f"Odoo writes its log to {path}")

    def fix():
        default = odoo.default_log_path(ctx.conf_path)
        odoo.write_conf(ctx.conf_path, logfile=default)
        return odoo.restart(ctx.service)

    return Result(
        False,
        "Odoo is not writing a log file (logfile is not set in odoo.conf).",
        [Action("Fix", fix, busy="Enabling the log file and restarting Odoo…")],
        blocking=False,
    )


def postgres_installed(ctx: Context) -> Result:
    pg = ctx.pg
    if pg and pg.major >= postgres.MIN_VERSION:
        return Result(True, f"PostgreSQL {pg.version} found in {pg.bin} (port {pg.port})")

    problem = "PostgreSQL is not installed."
    if pg:
        problem = f"PostgreSQL {pg.version} is too old, Odoo 20 needs version {postgres.MIN_VERSION} or newer."

    def download():
        webbrowser.open(postgres.DOWNLOAD_URL)
        return True, ""

    return Result(
        False,
        f"{problem}\nClick Download, run the installer, and remember the password you choose "
        "for the postgres user. Then click Run checks.",
        [Action(f"Download PostgreSQL {postgres.MIN_VERSION}", download)],
    )


def postgres_running(ctx: Context) -> Result:
    name = ctx.pg.service
    status = winutil.service_status(name)
    if status == "Running":
        return Result(True, f"PostgreSQL service {name} is running")
    return Result(
        False,
        f"PostgreSQL service {name} is {status}.",
        [Action("Fix", lambda: winutil.start_service(name))],
    )


def odoo_can_login(ctx: Context) -> Result:
    conf, pg = ctx.conf, ctx.pg
    conf_port = conf.get("db_port") if conf.get("db_port") not in (None, "", "False") else "5432"
    if conf_port != pg.port:
        ok, out = False, f"odoo.conf uses port {conf_port}, but PostgreSQL {pg.version} runs on port {pg.port}."
    else:
        ok, out = postgres.can_login(pg, conf)
    if ok:
        return Result(True, f"Odoo can log in to PostgreSQL {pg.version} as '{conf.get('db_user')}'")

    def fix(su_user, su_password):
        ok, out = postgres.create_odoo_role(pg, su_user, su_password)
        if not ok:
            return ok, out
        return _use_odoo_role(ctx)

    def forgot_password(su_user, new_password):
        ok, out = postgres.reset_password(pg, su_user, new_password)
        if not ok:
            return ok, out
        return fix(su_user, new_password)

    return Result(
        False,
        f"Odoo cannot log in to PostgreSQL {pg.version} as '{conf.get('db_user')}':\n{out}",
        [
            Action(
                "Fix",
                fix,
                ask=[
                    "PostgreSQL superuser name (usually postgres)",
                    "PostgreSQL superuser password",
                ],
                busy="Creating the odoo database user and restarting Odoo…",
            ),
            Action(
                "Forgot password",
                forgot_password,
                ask=[
                    "PostgreSQL superuser name (usually postgres)",
                    "New password for this superuser",
                ],
                busy="Resetting the PostgreSQL password. PostgreSQL restarts twice, this can take a minute…",
            ),
        ],
    )


def odoo_running(ctx: Context) -> Result:
    status = winutil.service_status(ctx.service)
    if status == "Running":
        return Result(True, "Odoo service is running")
    return Result(
        False,
        f"Odoo service is {status}.",
        [Action("Fix", lambda: winutil.start_service(ctx.service))],
    )


def odoo_responds(ctx: Context) -> Result:
    url = odoo.url(ctx.conf_path)
    if odoo.http_ok(ctx.conf_path):
        return Result(True, f"Odoo answers on {url}")
    return Result(
        False,
        f"Odoo does not answer on {url}. It may still be starting; otherwise check the Logs tab.",
    )


CHECKS = [
    odoo_installed,
    odoo_logging,
    postgres_installed,
    postgres_running,
    odoo_can_login,
    odoo_running,
    odoo_responds,
]


def run_all() -> list[tuple[str, Result]]:
    """Run checks in order, stop at the first failure (later checks depend on earlier ones)."""
    ctx = detect()
    results = []
    for check in CHECKS:
        try:
            result = check(ctx)
        except Exception as e:
            result = Result(False, f"{check.__name__} crashed: {e}")
        results.append((check.__name__, result))
        if not result.ok and result.blocking:
            break
    return results
