"""Tkinter window: Checks / Server / Config / Logs tabs."""

import os
import subprocess
import threading
import tkinter as tk
import webbrowser
from collections.abc import Callable
from tkinter import filedialog, messagebox, scrolledtext, simpledialog, ttk

from . import __version__, checks, odoo, report, winutil



class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title(f"Odoo Doctor {__version__}")
        root.geometry("900x600")
        self.service = odoo.find_service()
        self.conf_path = odoo.find_conf()

        # loading bar
        bar = ttk.Frame(root)
        bar.pack(fill="x", padx=5, pady=3)
        self.status = tk.StringVar(value="Ready")
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=150)
        self.progress.pack(side="right")
        ttk.Label(bar, textvariable=self.status, anchor="w").pack(side="left", fill="x")
        self.busy = 0  # number of tasks running

        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True)

        self.build_checks(self.add_tab(tabs, "Checks"))
        self.build_server(self.add_tab(tabs, "Server"))
        self.build_config(self.add_tab(tabs, "Config"))
        self.build_logs(self.add_tab(tabs, "Logs"))
        self.run_checks()

    def add_tab(self, tabs: ttk.Notebook, title: str):
        frame = ttk.Frame(tabs, padding=10)
        tabs.add(frame, text=title)
        return frame

    def run_async(self, fn: Callable, done: Callable | None = None, message="Working…"):
        """Run fn in a thread (keeps the window responsive), then done(result) on the UI thread."""
        self.busy += 1
        self.status.set(message)
        self.progress.start(10)

        def finish(callback):
            self.busy -= 1
            if not self.busy:
                self.progress.stop()
                self.status.set("Ready")
            callback()

        def worker():
            try:
                result = fn()
            except Exception as e:
                error = str(e)
                self.root.after(
                    0,
                    lambda: finish(lambda: messagebox.showerror("Odoo Doctor", error)),
                )
                return
            self.root.after(0, lambda: finish(lambda: done and done(result)))

        threading.Thread(target=worker, daemon=True).start()

    # --- Checks --------------------------------------------------------------

    def build_checks(self, frame: ttk.Frame):
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w")
        ttk.Button(buttons, text="Run checks", command=self.run_checks).pack(side="left", padx=2)
        ttk.Button(buttons, text="Copy report", command=self.copy_report).pack(side="left", padx=2)
        self.last_results = []
        self.check_rows = ttk.Frame(frame)
        self.check_rows.pack(fill="both", expand=True, pady=10)

    def clear_checks(self):
        for child in self.check_rows.winfo_children():
            child.destroy()

    def run_checks(self):
        self.clear_checks()
        ttk.Label(self.check_rows, text="Running checks…").grid(
            row=0, column=1, sticky="w"
        )
        self.run_async(checks.run_all, self.show_checks, "Running checks…")

    def show_checks(self, results):
        self.last_results = results
        self.clear_checks()
        for row, (name, result) in enumerate(results):
            ttk.Label(
                self.check_rows,
                text="✔" if result.ok else "✘",
                foreground="green" if result.ok else "red",
            ).grid(row=row, column=0, sticky="nw", padx=5)
            ttk.Label(self.check_rows, text=result.message, wraplength=650).grid(
                row=row, column=1, sticky="w", pady=3
            )
            for col, action in enumerate(result.actions, start=2):
                ttk.Button(
                    self.check_rows,
                    text=action.label,
                    command=lambda a=action: self.run_action(a),
                ).grid(row=row, column=col, padx=5)

    def copy_report(self):
        """Copy checks, odoo.conf and the end of the log, for the student to paste in the chat."""
        if not self.last_results:
            messagebox.showinfo("Odoo Doctor", "Wait for the checks to finish, then try again.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(report.build(self.last_results, self.conf_path))
        messagebox.showinfo("Odoo Doctor", "Report copied. Paste it (Ctrl+V) in the workshop chat.")

    def run_action(self, action):
        answers = []
        for prompt in action.ask:
            answer = simpledialog.askstring(
                "Odoo Doctor",
                prompt,
                parent=self.root,
                show="*" if "password" in prompt.lower() else "",
            )
            if answer is None:
                return
            answers.append(answer)

        def done(res):
            ok, out = res
            if not ok:
                messagebox.showerror(f"{action.label} failed", out or "Unknown error")
            self.run_checks()

        self.run_async(lambda: action.run(*answers), done, action.busy)

    # --- Server --------------------------------------------------------------

    def build_server(self, frame: ttk.Frame):
        self.server_status = tk.StringVar()
        ttk.Label(frame, text=f"Service: {self.service or 'not found'}").pack(
            anchor="w"
        )
        ttk.Label(frame, textvariable=self.server_status, font=("", 14, "bold")).pack(
            anchor="w", pady=10
        )
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w")
        actions = [
            ("Start", winutil.start_service, "Starting Odoo…"),
            ("Stop", winutil.stop_service, "Stopping Odoo…"),
            ("Restart", odoo.restart, "Restarting Odoo…"),
        ]
        for label, action, message in actions:
            ttk.Button(
                buttons,
                text=label,
                command=lambda a=action, m=message: self.service_action(a, m),
            ).pack(side="left", padx=2)
        ttk.Button(buttons, text="Refresh", command=self.refresh_server).pack(
            side="left",
            padx=2,
        )
        ttk.Button(
            buttons,
            text="Open Odoo",
            command=lambda: webbrowser.open(odoo.url(self.conf_path)),
        ).pack(side="left", padx=2)
        self.refresh_server()

    def refresh_server(self):
        self.server_status.set(
            f"Status: {winutil.service_status(self.service)}" if self.service else ""
        )

    def service_action(self, action, message="Working…"):
        def done(res):
            ok, out = res
            if not ok:
                messagebox.showerror("Odoo Doctor", out)
            self.refresh_server()

        self.run_async(lambda: action(self.service), done, message)

    # --- Config --------------------------------------------------------------

    def build_config(self, frame: ttk.Frame):
        ttk.Label(frame, text=f"File: {self.conf_path or 'not found'}").pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=5)
        ttk.Button(buttons, text="Reload", command=self.load_conf).pack(
            side="left", padx=2
        )
        ttk.Button(buttons, text="Save", command=self.save_conf).pack(
            side="left", padx=2
        )
        ttk.Button(
            buttons, text="Save & Restart", command=lambda: self.save_conf(restart=True)
        ).pack(side="left", padx=2)
        ttk.Button(buttons, text="Add addons folder…", command=self.add_addons).pack(
            side="left", padx=2
        )
        self.conf_text = scrolledtext.ScrolledText(frame, font=("Consolas", 10))
        self.conf_text.pack(fill="both", expand=True)
        self.load_conf()

    def load_conf(self):
        if not self.conf_path:
            return
        with open(self.conf_path) as f:
            self.conf_text.delete("1.0", "end")
            self.conf_text.insert("1.0", f.read())

    def save_conf(self, restart=False):
        if not self.conf_path:
            return
        with open(self.conf_path, "w") as f:
            f.write(self.conf_text.get("1.0", "end-1c"))
        if restart:
            self.service_action(odoo.restart, "Restarting Odoo…")
        else:
            self.status.set("Saved. Restart the server to apply.")

    def add_addons(self):
        folder = filedialog.askdirectory(
            title="Choose a folder containing your modules"
        )
        if not folder or not self.conf_path:
            return
        folder = os.path.normpath(folder)
        # Common mistake: picking a module itself instead of the folder that contains the modules
        if os.path.isfile(os.path.join(folder, "__manifest__.py")):
            parent = os.path.dirname(folder)
            question = (f"'{os.path.basename(folder)}' is a module itself. Odoo needs the folder that "
                        f"contains your modules.\n\nAdd its parent folder instead?\n{parent}")
            if not messagebox.askyesno("Odoo Doctor", question):
                return
            folder = parent
        modules = odoo.find_modules(folder)
        if not modules:
            question = (f"No Odoo modules (folders with a __manifest__.py) found in:\n{folder}\n\n"
                        "Are you sure this is the right folder?")
            if not messagebox.askyesno("Odoo Doctor", question):
                return
        current = odoo.read_conf(self.conf_path).get("addons_path", "")
        paths = [p for p in current.split(",") if p.strip()]
        paths.append(folder)
        odoo.write_conf(self.conf_path, addons_path=",".join(paths))
        self.load_conf()
        self.status.set(f"Addons folder added ({len(modules)} modules). Restart the server to apply.")

    # --- Logs ----------------------------------------------------------------

    def build_logs(self, frame: ttk.Frame):
        ttk.Label(frame, text="Open live log shows the log in a window that keeps printing new lines "
                              "as Odoo writes them. Close it any time.").pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=5)
        ttk.Button(buttons, text="Open live log", command=self.open_live_log).pack(side="left", padx=2)
        ttk.Button(buttons, text="Open in Notepad", command=self.open_logs).pack(side="left", padx=2)

    def log_path(self):
        """Path of the log file, or None (after telling the user why)."""
        path = odoo.log_path(self.conf_path) if self.conf_path else None
        if not path:
            messagebox.showinfo("Odoo Doctor", "Odoo is not writing a log file. "
                                               "Go to the Checks tab and click Fix on the log file check.")
        elif not os.path.exists(path):
            messagebox.showinfo("Odoo Doctor", f"Log file not created yet:\n{path}\n\nStart or restart the server.")
            path = None
        return path

    def open_live_log(self):
        """Like `tail -f`: a PowerShell window showing the last 200 lines, then new ones as they come."""
        path = self.log_path()
        if path:
            quoted = path.replace("'", "''")
            command = f"Get-Content -LiteralPath '{quoted}' -Encoding UTF8 -Tail 200 -Wait"
            subprocess.Popen(["powershell", "-NoExit", "-Command", command],
                             creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))

    def open_logs(self):
        path = self.log_path()
        if path:
            subprocess.Popen(["notepad.exe", path])


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()
