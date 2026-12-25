#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
"""
Menu standard réutilisable pour une application Tkinter :
  - Fichier / Quitter (Ctrl+Q et croix de la fenêtre)
  - Aide / À propos...

Auteur  : Christophe Buton
Licence : MIT

Utilisation dans un projet :
  1. Copier ce fichier à côté du script principal.
  2. Décrire l'application avec AppInfo.
  3. Créer StandardMenu(root, info).

Pour éviter la création d'un dossier __pycache__, écrire dans le script
principal, avant l'import de ce module :
    import sys
    sys.dont_write_bytecode = True

Il n'y a rien à modifier dans ce fichier d'un projet à l'autre.
Lancé directement (python3 menu_standard.py), il affiche une démonstration.
"""

import tkinter as tk
import webbrowser
from dataclasses import dataclass
from tkinter import ttk


FONT = ("DejaVu Sans", 12)
FONT_TITLE = ("DejaVu Sans", 16, "bold")
FONT_LINK = ("DejaVu Sans", 12, "underline")

ICON_SIZE = 96     # Taille maximale de l'icône dans « À propos » (pixels)


@dataclass(frozen=True)
class AppInfo:
    """Informations propres à chaque application."""

    name: str
    version: str
    author: str
    license: str = "MIT"
    url: str = ""               # Vide : pas de lien affiché
    description: str = ""       # Vide : pas de description affichée
    icon_path: str = ""         # Vide ou illisible : pas d'icône


class StandardMenu:
    """Barre de menus « Fichier / Aide » et fenêtre « À propos ».

    can_quit : fonction facultative, appelée avant de fermer. Elle renvoie
    True pour autoriser la fermeture, False pour l'annuler. C'est l'endroit
    où demander une confirmation ou arrêter un travail en cours.

    Les attributs menubar, file_menu et help_menu permettent à l'application
    d'ajouter ses propres entrées.
    """

    def __init__(self, root, info, can_quit=None):
        self.root = root
        self.info = info
        self.can_quit = can_quit
        self.about_window = None        # Fenêtre « À propos » (une seule)

        self.icon = self._load_icon()
        if self.icon:
            # True : l'icône s'applique aussi aux fenêtres secondaires
            root.iconphoto(True, self.icon)

        self._build_menu()
        root.protocol("WM_DELETE_WINDOW", self.quit)

    def _load_icon(self):
        """Charge l'icône ; renvoie None si elle est absente ou illisible."""
        if not self.info.icon_path:
            return None
        try:
            return tk.PhotoImage(master=self.root, file=self.info.icon_path)
        except tk.TclError:
            return None

    def _build_menu(self):
        """Crée la barre de menus et le raccourci clavier."""
        self.menubar = tk.Menu(self.root, font=FONT)

        self.file_menu = tk.Menu(self.menubar, tearoff=False, font=FONT)
        self.file_menu.add_command(label="Quitter", accelerator="Ctrl+Q",
                                   command=self.quit)
        self.menubar.add_cascade(label="Fichier", menu=self.file_menu)

        self.help_menu = tk.Menu(self.menubar, tearoff=False, font=FONT)
        self.help_menu.add_command(label="À propos...", command=self.show_about)
        self.menubar.add_cascade(label="Aide", menu=self.help_menu)

        self.root.config(menu=self.menubar)
        # q et Q : le raccourci fonctionne aussi avec le verrouillage majuscule
        for sequence in ("<Control-q>", "<Control-Q>"):
            self.root.bind_all(sequence, lambda _event: self.quit())

    # --- Fichier / Quitter ---------------------------------------------------
    def quit(self):
        """Ferme l'application, sauf si can_quit s'y oppose."""
        if self.can_quit and not self.can_quit():
            return
        self.root.destroy()

    # --- Aide / À propos -----------------------------------------------------
    def show_about(self):
        """Affiche (ou ramène au premier plan) la fenêtre « À propos »."""
        if self.about_window and self.about_window.winfo_exists():
            self.about_window.lift()
            self.about_window.focus_set()
            return

        info = self.info
        win = self.about_window = tk.Toplevel(self.root)
        win.title("À propos de " + info.name)
        win.resizable(False, False)
        win.transient(self.root)        # Reste au-dessus de la fenêtre principale

        body = ttk.Frame(win, padding=20)
        body.pack(fill="both", expand=True)

        def add_label(text, font=FONT, **pack_options):
            label = ttk.Label(body, text=text, font=font, wraplength=360,
                              justify="center")
            label.pack(**pack_options)
            return label

        if self.icon:
            # Réduction par un facteur entier (arrondi supérieur) si nécessaire
            largest = max(self.icon.width(), self.icon.height())
            factor = max(1, -(-largest // ICON_SIZE))
            small = self.icon.subsample(factor)
            label = ttk.Label(body, image=small)
            label.image = small         # Référence conservée, sinon image effacée
            label.pack(pady=(0, 10))

        add_label(info.name, FONT_TITLE)
        add_label("Version " + info.version, pady=(0, 10))
        if info.description:
            add_label(info.description, pady=(0, 10))
        add_label("Auteur : " + info.author)
        add_label("Licence : " + info.license)

        if info.url:                    # Lien cliquable vers la page du projet
            link = ttk.Label(body, text=info.url, font=FONT_LINK,
                             foreground="#0563c1", cursor="hand2")
            link.pack(pady=(8, 0))
            link.bind("<Button-1>", lambda _event: webbrowser.open(info.url))

        close = ttk.Button(body, text="Fermer", command=win.destroy)
        close.pack(pady=(15, 0))
        close.focus_set()
        win.bind("<Escape>", lambda _event: win.destroy())
        win.bind("<Return>", lambda _event: win.destroy())


# =============================================================================
# Démonstration : squelette minimal d'un nouveau projet
# =============================================================================
def main():
    """Fenêtre vide avec le menu standard."""
    info = AppInfo(
        name="Mon application",
        version="0.10",
        author="Christophe Buton",
        description="Description courte de l'application.",
    )
    root = tk.Tk()
    root.title(info.name)
    root.geometry("480x300")
    StandardMenu(root, info)
    root.mainloop()


if __name__ == "__main__":
    main()
