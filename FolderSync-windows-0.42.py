#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FolderSync - Synchronisation Dossier -> Dossier pour Windows 10/11.

Interface Tkinter ; moteur de synchronisation : ROBOCOPY (inclus dans Windows).
Le mode Test utilise /L et ne modifie aucun fichier.

Le fichier menu_standard.py (menu Fichier / Aide) doit être placé
à côté de ce script.
"""

import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

sys.dont_write_bytecode = True      # Pas de dossier __pycache__
import menu_standard


APP_NAME = "FolderSync"
APP_VERSION = "0.42"
APP_URL = "https://github.com/christophebuton/FolderSync"
ICON_PATH = Path(__file__).resolve().parent / "foldersync.png"
CONFIG_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
CONFIG_PATH = CONFIG_DIR / "chemins.json"

# Options Robocopy :
# /E       : copie les sous-dossiers, y compris les dossiers vides
# /PURGE   : supprime dans la destination les éléments absents de la source
# /XO      : ne remplace pas un fichier de destination plus récent
# /FFT     : tolérance de 2 secondes sur les horodatages (FAT/exFAT)
# /COPY:DAT: données, attributs et dates des fichiers
# /DCOPY:DAT : données, attributs et dates des dossiers
# /R /W    : nombre de tentatives et délai en cas d'erreur
# /V /ETA  : sortie détaillée et estimation du temps restant
ROBOCOPY_OPTIONS = [
    "/E", "/PURGE", "/XO", "/FFT",
    "/COPY:DAT", "/DCOPY:DAT",
    "/R:2", "/W:2", "/V", "/ETA",
]

BUTTON_COLORS = {
    "Test": ("#4CAF50", "#45a049"),
    "Sync": ("#2196F3", "#0b7dda"),
    "Cancel": ("#f44336", "#da190b"),
}

FONT = ("Segoe UI", 10)
FONT_BOLD = ("Segoe UI", 10, "bold")
WINDOWS_FORBIDDEN = '<  >  :  "  /  \\  |  ?  *'

# Polices Windows pour le menu et la fenêtre « À propos »
# (menu_standard.py utilise DejaVu Sans, absente de Windows)
menu_standard.FONT = FONT
menu_standard.FONT_TITLE = ("Segoe UI", 16, "bold")
menu_standard.FONT_LINK = ("Segoe UI", 10, "underline")


class SyncWindow(tk.Tk):
    """Fenêtre principale de FolderSync."""

    def __init__(self):
        super().__init__()

        self.title("FolderSync - Synchronisation de dossiers")
        self.geometry("850x610")
        self.minsize(650, 490)

        self._setup_styles()

        self.current_process = None
        self.output_queue = queue.Queue()
        self.cancelled = False

        source, dest = self.load_config()
        self.source_var = tk.StringVar(value=source)
        self.dest_var = tk.StringVar(value=dest)
        self.fs_warning_var = tk.StringVar(
            value=f"Attention : Windows interdit ces caractères dans les noms : "
                  f"{WINDOWS_FORBIDDEN}"
        )

        self.build_ui()
        self.update_status(self.source_status, source)
        self.update_status(self.dest_status, dest)

        self._build_menu()

    def _build_menu(self):
        """Menu Fichier / Aide ; gère aussi l'icône et la croix."""
        info = menu_standard.AppInfo(
            name=APP_NAME,
            version=APP_VERSION,
            author="Christophe Buton",
            url=APP_URL,
            description=(
                "Synchronisation d'un dossier source vers un dossier "
                "de destination sous Windows 10/11, avec Robocopy."
            ),
            icon_path=str(ICON_PATH),
        )
        self.menu = menu_standard.StandardMenu(
            self, info, can_quit=self.can_close
        )

    def _setup_styles(self):
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            style.theme_use("clam")

        style.configure(".", font=FONT)
        style.configure("TButton", font=FONT_BOLD, padding=(8, 8))
        style.configure("Bold.TLabel", font=FONT_BOLD)
        style.configure("Path.TLabel", relief="sunken", padding=4)
        style.configure(
            "Warning.TLabel", font=("Segoe UI", 9, "bold"),
            foreground="#c0392b"
        )
        style.configure("Status.TLabel", font=("Segoe UI", 13, "bold"))

        for name, (normal, hover) in BUTTON_COLORS.items():
            style_name = f"{name}.TButton"
            style.configure(
                style_name, background=normal, foreground="white",
                padding=(8, 12)
            )
            style.map(
                style_name,
                background=[("disabled", "#aaaaaa"), ("active", hover)],
                foreground=[("disabled", "#eeeeee")]
            )

    def build_ui(self):
        main = ttk.Frame(self, padding=15)
        main.pack(fill=tk.BOTH, expand=True)

        self.source_status, self.source_button = self._build_path_row(
            main, "Source :", self.source_var, self.select_source
        )
        self.dest_status, self.dest_button = self._build_path_row(
            main, "Destination :", self.dest_var, self.select_dest
        )

        ttk.Label(
            main, textvariable=self.fs_warning_var,
            style="Warning.TLabel", justify=tk.LEFT, wraplength=800
        ).pack(fill=tk.X, pady=5)

        self._build_action_buttons(main)
        self._build_output_area(main)

        ttk.Button(
            main, text="Fermer", command=lambda: self.menu.quit()
        ).pack(
            side=tk.BOTTOM, anchor="e", pady=(10, 0)
        )

    def _build_path_row(self, parent, label, variable, command):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=6)

        ttk.Label(row, text=label, style="Bold.TLabel").pack(
            side=tk.LEFT, padx=(0, 5)
        )
        ttk.Label(
            row, textvariable=variable, style="Path.TLabel", anchor="w"
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        status = ttk.Label(row, style="Status.TLabel")
        status.pack(side=tk.LEFT, padx=5)

        button = ttk.Button(row, text="Parcourir...", command=command)
        button.pack(side=tk.RIGHT)
        return status, button

    def _build_action_buttons(self, parent):
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.X, pady=10)

        buttons = (
            ("test_button", "Tester la synchronisation",
             "Test", self.test_sync),
            ("sync_button", "Lancer la synchronisation",
             "Sync", self.run_sync),
            ("cancel_button", "Annuler", "Cancel", self.cancel_sync),
        )

        for col, (attr, label, style_prefix, command) in enumerate(buttons):
            frame.columnconfigure(col, weight=1)
            button = ttk.Button(
                frame, text=label, command=command,
                style=f"{style_prefix}.TButton"
            )
            button.grid(row=0, column=col, padx=4, sticky="ew")
            setattr(self, attr, button)

        self.cancel_button.state(["disabled"])

    def _build_output_area(self, parent):
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.text_edit = tk.Text(
            frame, bg="#171717", fg="#e0e0e0",
            font=("Consolas", 10), wrap=tk.WORD,
            insertbackground="white"
        )
        scrollbar = ttk.Scrollbar(
            frame, orient=tk.VERTICAL, command=self.text_edit.yview
        )
        self.text_edit.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.text_edit.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        for tag, color in (
            ("green", "#4CAF50"),
            ("blue", "#2196F3"),
            ("red", "#ff5555"),
        ):
            self.text_edit.tag_config(tag, foreground=color)

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------

    @staticmethod
    def _clean_path(path):
        return os.path.normpath(path) if path else ""

    def load_config(self):
        try:
            with CONFIG_PATH.open("r", encoding="utf-8") as file:
                config = json.load(file)
        except (OSError, json.JSONDecodeError):
            return "", ""

        return (
            self._clean_path(config.get("source_dir", "")),
            self._clean_path(config.get("dest_dir", "")),
        )

    def save_config(self):
        config = {
            "source_dir": self.source_var.get(),
            "dest_dir": self.dest_var.get(),
        }
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            with CONFIG_PATH.open("w", encoding="utf-8") as file:
                json.dump(config, file, indent=2, ensure_ascii=False)
        except OSError as exc:
            self.append_text(
                f"\nImpossible d'enregistrer la configuration : {exc}\n",
                "red"
            )

    # ------------------------------------------------------------------
    # Sélection des dossiers
    # ------------------------------------------------------------------

    def select_source(self):
        path = filedialog.askdirectory(
            title="Sélectionner le répertoire source",
            initialdir=self.source_var.get() or str(Path.home())
        )
        if path:
            self.source_var.set(self._clean_path(path))
            self.update_status(self.source_status, path)
            self.save_config()

    def select_dest(self):
        path = filedialog.askdirectory(
            title="Sélectionner le répertoire de destination",
            initialdir=self.dest_var.get() or str(Path.home())
        )
        if path:
            self.dest_var.set(self._clean_path(path))
            self.update_status(self.dest_status, path)
            self.save_config()

    # ------------------------------------------------------------------
    # Vérifications
    # ------------------------------------------------------------------

    @staticmethod
    def update_status(status_label, path):
        if path and os.path.isdir(path):
            status_label.config(text="✓", foreground="green")
        else:
            status_label.config(text="✗", foreground="red")

    def check_folders(self):
        ok = True
        source = self.source_var.get()
        dest = self.dest_var.get()

        for path, status, name in (
            (source, self.source_status, "source"),
            (dest, self.dest_status, "de destination"),
        ):
            self.update_status(status, path)
            if not path or not os.path.isdir(path):
                self.append_text(
                    f"Le dossier {name} n'existe pas ou n'est pas valide.\n",
                    "red"
                )
                ok = False

        if ok:
            try:
                same = os.path.samefile(source, dest)
                source_is_inside_dest = os.path.commonpath(
                    [source, dest]
                ) == dest
                dest_is_inside_source = os.path.commonpath(
                    [source, dest]
                ) == source
            except (OSError, ValueError):
                same = source_is_inside_dest = dest_is_inside_source = False

            if same or source_is_inside_dest or dest_is_inside_source:
                self.append_text(
                    "Source et destination ne doivent pas être identiques "
                    "ni imbriquées l'une dans l'autre.\n",
                    "red"
                )
                ok = False

        return ok

    # ------------------------------------------------------------------
    # Affichage et état des boutons
    # ------------------------------------------------------------------

    def append_text(self, text, tag=None):
        self.text_edit.insert(tk.END, text, tag)
        self.text_edit.see(tk.END)

    def set_running(self, running):
        for widget in (
            self.test_button, self.sync_button,
            self.source_button, self.dest_button
        ):
            widget.state(["disabled"] if running else ["!disabled"])
        self.cancel_button.state(
            ["!disabled"] if running else ["disabled"]
        )

    # ------------------------------------------------------------------
    # Robocopy
    # ------------------------------------------------------------------

    def test_sync(self):
        self.start_robocopy(dry_run=True)

    def run_sync(self):
        self.start_robocopy(dry_run=False)

    def start_robocopy(self, dry_run):
        if self.current_process is not None:
            return
        if not self.check_folders():
            return

        source = self.source_var.get()
        dest = self.dest_var.get()

        self.text_edit.delete("1.0", tk.END)
        if dry_run:
            self.append_text(
                "=== MODE TEST : aucune modification ne sera effectuée ===\n",
                "green"
            )
        else:
            self.append_text(
                "=== SYNCHRONISATION RÉELLE ===\n", "blue"
            )

        self.append_text(f"Source      : {source}\n")
        self.append_text(f"Destination : {dest}\n\n")

        command = ["robocopy", source, dest, *ROBOCOPY_OPTIONS]
        if dry_run:
            command.append("/L")

        self.append_text("Commande : robocopy " + " ".join(
            f'"{part}"' if " " in part else part for part in command[1:]
        ) + "\n\n")

        self.set_running(True)
        self.cancelled = False
        self.output_queue = queue.Queue()

        try:
            self.current_process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                # Robocopy écrit dans la page de codes OEM (cp850 en français)
                encoding="oem" if os.name == "nt" else "utf-8",
                errors="replace",
                bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            self.current_process = None
            self.append_text(
                f"\nImpossible de lancer Robocopy : {exc}\n", "red"
            )
            self.set_running(False)
            return

        process = self.current_process
        threading.Thread(
            target=self._read_output, args=(process,), daemon=True
        ).start()
        self.after(50, self._poll_output, dry_run, process)

    def _read_output(self, process):
        try:
            if process.stdout:
                for line in process.stdout:
                    self.output_queue.put(line)
        finally:
            self.output_queue.put(None)

    def _poll_output(self, dry_run, process):
        finished = False
        try:
            while True:
                line = self.output_queue.get_nowait()
                if line is None:
                    finished = True
                    break
                self.append_text(line)
        except queue.Empty:
            pass

        if finished:
            self._finish(dry_run, process)
        else:
            self.after(50, self._poll_output, dry_run, process)

    def _finish(self, dry_run, process):
        returncode = process.wait()
        if self.current_process is process:
            self.current_process = None

        if self.cancelled:
            self.append_text("\n--- Opération annulée ---\n", "red")
        elif returncode <= 7:
            if dry_run:
                self.append_text(
                    "\n--- Test terminé : aucune modification effectuée ---\n",
                    "green"
                )
            else:
                self.append_text(
                    "\n--- Synchronisation terminée ---\n", "blue"
                )
            self.append_text(
                f"Code de retour Robocopy : {returncode} "
                "(0 à 7 = résultat sans erreur fatale).\n"
            )
        else:
            self.append_text(
                f"\n--- Robocopy a signalé une erreur "
                f"(code {returncode}) ---\n", "red"
            )

        self.set_running(False)

    def cancel_sync(self):
        process = self.current_process
        if process and process.poll() is None:
            self.cancelled = True
            self.append_text("\n--- Annulation en cours... ---\n", "red")
            try:
                process.terminate()
            except OSError:
                pass
            self.after(
                5000,
                lambda p=process: p.poll() is None and p.kill()
            )

    def can_close(self):
        """Autorise la fermeture, après arrêt de Robocopy s'il tourne."""
        if self.current_process and self.current_process.poll() is None:
            if not self.cancelled:
                self.cancel_sync()
            self.after(200, self.menu.quit)
            return False
        return True


if __name__ == "__main__":
    SyncWindow().mainloop()
