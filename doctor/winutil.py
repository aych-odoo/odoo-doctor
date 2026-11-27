"""Small Windows helpers: run commands without a console window, read HKLM registry."""
import ctypes
import os
import subprocess
import sys

try:
    import winreg
except ImportError:  # lets the code be imported/compiled on Linux
    winreg = None

SERVICES_KEY = r"SYSTEM\CurrentControlSet\Services"


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except AttributeError:  # not Windows
        return True


def relaunch_as_admin():
    """Start this program again elevated (shows the UAC prompt). Returns False if refused."""
    if getattr(sys, "frozen", False):  # built exe
        args = sys.argv[1:]
    else:  # python main.py: elevated processes start in System32, so pass an absolute path
        args = [os.path.abspath(sys.argv[0])] + sys.argv[1:]
    result = ctypes.windll.shell32.ShellExecuteW(
        None,
        "runas",
        sys.executable,
        subprocess.list2cmdline(args),
        None,
        1,
    )
    return result > 32  # ShellExecute returns > 32 on success


def run(cmd, env=None, timeout=120):
    """Run a command, return (ok, combined output)."""
    full_env = {**os.environ, **(env or {})}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=full_env,
            timeout=timeout,
            creationflags=flags,
        )  # no check=True: a failing command is a normal result here, reported through `ok`
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    return p.returncode == 0, (p.stdout + p.stderr).strip()


def reg_subkeys(path):
    """Names of the subkeys of HKLM\\path ([] if missing)."""
    if winreg is None:
        return []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            subkey_count, _value_count, _last_modified = winreg.QueryInfoKey(key)
            return [winreg.EnumKey(key, i) for i in range(subkey_count)]
    except OSError:
        return []


def reg_value(path, name):
    """Value HKLM\\path\\name (None if missing)."""
    if winreg is None:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            value, _val_type = winreg.QueryValueEx(key, name)
            return value
    except OSError:
        return None


def find_services(prefix):
    """Windows services whose name starts with prefix (case-insensitive)."""
    return [name for name in reg_subkeys(SERVICES_KEY) if name.lower().startswith(prefix.lower())]


def find_service(prefix: str) -> str | None:
    """Searches for service name and returns first"""
    services = find_services(prefix)
    return services[0] if services else None


def service_status(name: str) -> str:
    """'Running', 'Stopped', 'StartPending', ... or 'Not found'."""
    ok, out = run(["powershell", "-NoProfile", "-Command", f"(Get-Service -Name '{name}').Status"])
    return out if ok and out else "Not found"


def start_service(name: str):
    return run(["net", "start", name])


def stop_service(name: str):
    return run(["net", "stop", name])
