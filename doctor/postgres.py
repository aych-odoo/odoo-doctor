"""Find, test and configure PostgreSQL (through psql.exe, no python driver).

An install is described by a PgConfig (see find_installs()).
"""
import os
from dataclasses import dataclass

from . import winutil

INSTALLS_KEY = r"SOFTWARE\PostgreSQL\Installations"
DOWNLOAD_URL = "https://get.enterprisedb.com/postgresql/postgresql-16.14-1-windows-x64.exe"
MIN_VERSION = 16  # Odoo 20's release.MIN_PG_VERSION
ODOO_USER, ODOO_PASSWORD = "odoo", "odoopwd"


@dataclass
class PgConfig:
    """One PostgreSQL install."""
    service: str  # Windows service name, e.g. "postgresql-x64-16" or "PostgreSQL_For_Odoo"
    bin: str      # folder with psql.exe, e.g. C:\Program Files\PostgreSQL\16\bin
    data: str     # data folder with postgresql.conf and pg_hba.conf
    version: str  # full version, e.g. "16.4"
    major: int    # major version only, e.g. 16 (compared to MIN_VERSION)
    port: str     # from postgresql.conf, e.g. "5432"; str because odoo.conf and psql use it as text


def read_port(data_dir: str) -> str:
    """The `port = 5433` line of postgresql.conf (the installer picks 5433 if 5432 is taken)."""
    port = "5432"  # PostgreSQL's default when the line is commented out
    with open(os.path.join(data_dir, "postgresql.conf"), encoding="utf-8", errors="replace") as f:
        for line in f:
            key, _, value = line.partition("=")
            if key.strip() == "port":
                port = value.split("#")[0].strip()  # drop a trailing "# comment"
    return port


def find_installs() -> list[PgConfig]:
    """All PostgreSQL installs, as registered by the PostgreSQL (EDB) installer.

    Each install has a registry key like HKLM\\SOFTWARE\\PostgreSQL\\Installations\\postgresql-x64-16
    with the values read below. Odoo's own installer finds PostgreSQL the same way.
    """
    installs = []
    for name in winutil.reg_subkeys(INSTALLS_KEY):
        key = rf"{INSTALLS_KEY}\{name}"
        base_dir = winutil.reg_value(key, "Base Directory")  # C:\Program Files\PostgreSQL\16
        data_dir = winutil.reg_value(key, "Data Directory")  # C:\Program Files\PostgreSQL\16\data
        version = winutil.reg_value(key, "Version")          # 16.4
        service = winutil.reg_value(key, "Service ID")       # postgresql-x64-16
        if not (base_dir and data_dir and version and service):
            continue
        installs.append(PgConfig(
            service=service,
            bin=os.path.join(base_dir, "bin"),
            data=data_dir,
            version=version,
            major=int(version.split(".")[0]),
            port=read_port(data_dir),
        ))
    return installs


def find_newest() -> PgConfig | None:
    return max(find_installs(), key=lambda pg: pg.major, default=None)


def psql(pg: PgConfig, user: str, password: str, sql: str) -> tuple[bool, str]:
    """Run one SQL statement on the local server of install `pg`, return (ok, output)."""
    cmd = [
        os.path.join(pg.bin, "psql.exe"), "-w",
        "-h", "localhost",
        "-p", pg.port,
        "-U", user, "-d", "postgres",
        "-tAc", sql,
    ]
    return winutil.run(cmd, env={"PGPASSWORD": password})


def can_login(pg: PgConfig, conf: dict) -> tuple[bool, str]:
    """Can Odoo's db_user/db_password from odoo.conf log in? Odoo writes "False" for unset options."""
    user = conf.get("db_user", "False")
    password = conf.get("db_password", "False")
    if user == "False" or password == "False":
        return False, "db_user or db_password is not set in odoo.conf."
    return psql(pg, user, password, "select 1")


def create_odoo_role(pg: PgConfig, su_user: str, su_password: str) -> tuple[bool, str]:
    """Create (or reset) the odoo role with CREATEDB, using a superuser login."""
    opts = f"LOGIN CREATEDB NOSUPERUSER NOCREATEROLE PASSWORD '{ODOO_PASSWORD}'"
    ok, out = psql(pg, su_user, su_password, f"CREATE ROLE {ODOO_USER} WITH {opts}")
    if not ok and "already exists" in out:
        ok, out = psql(pg, su_user, su_password, f"ALTER ROLE {ODOO_USER} WITH {opts}")
    return ok, out


def reset_password(pg: PgConfig, user: str, new_password: str) -> tuple[bool, str]:
    """Reset a role's password without knowing the old one.

    Temporarily makes localhost logins password-free (trust) in pg_hba.conf,
    sets the new password, then always puts the original pg_hba.conf back.
    """
    hba = os.path.join(pg.data, "pg_hba.conf")
    backup = hba + ".doctor-backup"
    if not os.path.exists(hba):
        return False, f"pg_hba.conf not found: {hba}"
    os.replace(hba, backup)
    try:
        with open(hba, "w") as f:
            f.write("host all all 127.0.0.1/32 trust\nhost all all ::1/128 trust\n")
        winutil.stop_service(pg.service)
        ok, out = winutil.start_service(pg.service)
        if not ok:
            return ok, out
        role = user.replace('"', '""')
        password = new_password.replace("'", "''")
        return psql(pg, user, "", f"ALTER ROLE \"{role}\" WITH PASSWORD '{password}'")
    finally:
        os.replace(backup, hba)
        winutil.stop_service(pg.service)
        winutil.start_service(pg.service)
