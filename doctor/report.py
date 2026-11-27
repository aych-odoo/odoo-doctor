"""Plain-text report a student can paste in the workshop chat (Checks tab > Copy report)."""
import os
import platform

from . import __version__, odoo, postgres

LOG_LINES = 50


def _hide_secret(key, value):
    if ("password" in key or "passwd" in key) and value not in ("", "False"):
        return "****"
    return value


def build(results, conf_path):
    """results: the list from checks.run_all()."""
    lines = [f"Odoo Doctor {__version__} on {platform.platform()}", "", "== Checks"]
    for name, result in results:
        lines.append(f"{'OK  ' if result.ok else 'FAIL'} {name}: {result.message}")

    lines += ["", "== PostgreSQL installs"]
    for pg in postgres.find_installs():
        lines.append(f"{pg.version} on port {pg.port}, service {pg.service}, {pg.bin}")

    lines += ["", f"== odoo.conf ({conf_path})"]
    if conf_path:
        for key, value in odoo.read_conf(conf_path).items():
            lines.append(f"{key} = {_hide_secret(key, value)}")

    log = odoo.log_path(conf_path) if conf_path else None
    lines += ["", f"== Last {LOG_LINES} log lines ({log})"]
    if log and os.path.exists(log):
        lines.append(odoo.tail(log, LOG_LINES))
    return "\n".join(lines)
