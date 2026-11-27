# Odoo Doctor

Windows tool that diagnoses and fixes common problems with an Odoo 20 install
made by the official Windows installer (`odoo_setup_20.0.exe`).

It runs as admin and has four tabs:

- **Checks**: runs checks in order and offers buttons (e.g. **Fix**) when a fix exists.
  **Copy report** copies the results, `odoo.conf` (passwords hidden), PostgreSQL installs and the
  last 50 log lines, for students to paste in the workshop chat.
  - Odoo service and `odoo.conf` found
  - Odoo writes a log file (Fix: set `logfile` in `odoo.conf` and restart)
  - PostgreSQL 16+ installed (Download button opens the PostgreSQL 16 installer in the browser;
    the student installs it). With several installs, Doctor uses the newest one and its real port.
  - PostgreSQL service running (Fix: start it)
  - Odoo can log in to PostgreSQL (Fix: create the `odoo` role with your superuser and update `odoo.conf`; **Forgot password**: reset the superuser password first, no old password needed)
  - Odoo service running (Fix: start it)
  - Odoo answers on HTTP
- **Server**: start, stop or restart the Odoo service, and open Odoo in the browser.
- **Config**: edit `odoo.conf` and add an addons folder (warns if the folder is a module itself
  or contains no modules).
- **Logs**: **Open live log** opens a PowerShell window that follows `odoo.log` (like `tail -f`), or open it in Notepad.

## Adding a check

Write a function in `doctor/checks.py` that takes `ctx` and returns a `Result` (with `Action`s for any fixes),
then add it to `CHECKS`.

## Run / build (on Windows)

```
python main.py        # asks for admin (UAC) if not already elevated
build.bat             # produces dist\OdooDoctor-<version>.exe
```

## Releasing a new version

1. Bump `__version__` in `doctor/__init__.py`: `20.0.0` → `20.0.1` → ... and `21.0.0` for Odoo 21.
   Commit it.
2. Tag the commit with the same version and push both:
   ```
   git tag 20.0.1
   git push origin 20.0 20.0.1
   ```
   GitHub Actions (`.github/workflows/release.yml`) builds the exe on Windows and publishes a
   GitHub Release with `OdooDoctor-20.0.1.exe`. It fails if the tag and `__version__` differ.
3. Share the release's exe with students. The version is in the file name and the window title,
   so you can see who has an old copy.

For a test build without a release: Actions tab → Release → Run workflow; the exe is in the run's
artifacts. `build.bat` still builds locally on a Windows PC.

The exe is not signed, so Windows SmartScreen may warn the first time: **More info → Run anyway**.

There are no runtime dependencies beyond the Python standard library.
PyInstaller is only needed to build the exe.
