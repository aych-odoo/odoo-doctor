"""Locate the Odoo install (service + odoo.conf) and manage it."""
import configparser
import glob
import os
import urllib.request

from . import winutil


def find_service():
    return winutil.find_service("odoo-server")


def find_conf():
    """Path of odoo.conf, assumes that default odoo.conf is used"""
    found = glob.glob(r"C:\Program Files\Odoo*\server\odoo.conf")
    return found[0] if found else None


def _parser(path):
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(path)
    if not cp.has_section("options"):
        cp.add_section("options")
    return cp


def read_conf(path):
    return dict(_parser(path)["options"])


def write_conf(path, **values):
    cp = _parser(path)
    for key, value in values.items():
        cp["options"][key] = str(value)
    with open(path, "w") as f:
        cp.write(f)


def log_path(conf_path):
    """The conf's logfile, or None. Without it the service's output is lost (NSSM doesn't capture it)."""
    value = read_conf(conf_path).get("logfile", "")
    return value if value not in ("", "False") else None


def default_log_path(conf_path):
    return os.path.join(os.path.dirname(conf_path), "odoo.log")


def tail(path, lines, max_bytes=256_000):
    """Last `lines` lines of a (possibly huge) text file, reading only its end."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - max_bytes))
        text = f.read().decode("utf-8", errors="replace")
    return "\n".join(text.splitlines()[-lines:])


def find_modules(folder):
    """Names of the Odoo modules directly inside folder (subfolders with a __manifest__.py)."""
    return [name for name in os.listdir(folder)
            if os.path.isfile(os.path.join(folder, name, "__manifest__.py"))]


def url(conf_path):
    return f"http://localhost:{read_conf(conf_path).get('http_port', '8069')}"


def http_ok(conf_path):
    try:
        urllib.request.urlopen(url(conf_path) + "/web/health", timeout=3)
        return True
    except Exception:
        return False


def restart(service):
    winutil.stop_service(service)
    return winutil.start_service(service)
