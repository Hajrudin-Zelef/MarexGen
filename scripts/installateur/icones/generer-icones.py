#!/usr/bin/env python3
"""Génère les .bmp de l'installateur (lot 19-6) depuis les images du projet.

Maintenance seulement : les .bmp produits sont livrés tels quels,
creer-installateur.ps1 ne régénère rien. À relancer si un logo change.

Sources, jamais redessinées :
- applis externes : vrais logos de MarexGen-Tools
  (tools/frontend/src/assets/outils/<id>.png ou .svg) ;
- fonctions de MarexGen : chemins SVG du menu de gauche, lus dans
  win/frontend/src/components/Sidebar.tsx (ICONES) ;
- chromium : aucun logo dans le projet -> icône neutre (globe au trait,
  même style que le menu), jamais un faux logo. À remplacer par le vrai
  logo de l'éditeur le jour où il est fourni, licence notée avec les
  autres ;
- robot : robot-tete.webp + robot-corps.webp superposés
  (win/frontend/src/assets/), fond blanc pour les pages de l'assistant.

Sortie (dans ce dossier) :
- <id>-20/25/30/40.bmp : 32 bits avec transparence (alpha prémultiplié,
  en-tête BITMAPV5), pour 100/125/150/200 % ;
- robot-grand-<100|125|150|200>.bmp : 164x314 à 100 %, page Bienvenue ;
- robot-petit-<100|125|150|200>.bmp : 55x58 à 100 %, haut à droite.

Prérequis : Python + Pillow, Node, et un Chrome/Chromium pour rendre
les SVG (variable CHROME = chemin du binaire, MAREXGEN_CHROME_FLAGS =
options en plus, séparées par des espaces).
"""

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[2]
OUTILS_ASSETS = RACINE / "tools" / "frontend" / "src" / "assets" / "outils"
SIDEBAR = RACINE / "win" / "frontend" / "src" / "components" / "Sidebar.tsx"
ASSETS = RACINE / "win" / "frontend" / "src" / "assets"

TAILLES = (20, 25, 30, 40)          # 100, 125, 150, 200 %
ECHELLES = (100, 125, 150, 200)
FONCTIONS = ("documents", "agenda", "actualites", "monpc")
COULEUR_MENU = "#243447"            # trait des icônes du menu de gauche


def ecrire_bmp32(image, chemin):
    """BMP 32 bits, alpha prémultiplié (ce qu'attend Windows/Inno)."""
    image = image.convert("RGBA")
    largeur, hauteur = image.size
    pixels = bytearray()
    for y in range(hauteur - 1, -1, -1):        # BMP : bas en premier
        for x in range(largeur):
            r, g, b, a = image.getpixel((x, y))
            pixels += bytes((b * a // 255, g * a // 255, r * a // 255, a))
    taille_dib = 124                            # BITMAPV5HEADER
    decalage = 14 + taille_dib
    entete = struct.pack("<2sIHHI", b"BM", decalage + len(pixels), 0, 0, decalage)
    dib = struct.pack(
        "<IiiHHIIiiII", taille_dib, largeur, hauteur, 1, 32, 3,
        len(pixels), 2835, 2835, 0, 0)
    masques = struct.pack("<IIII", 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000)
    dib += masques + b"sRGB" + b"\x00" * (taille_dib - len(dib) - len(masques) - 4)
    chemin.write_bytes(entete + dib + bytes(pixels))


def carre_contenu(image, cote=512):
    """Image centrée dans un carré transparent, sans déformation."""
    image = image.convert("RGBA")
    boite = image.getchannel("A").getbbox()   # marges transparentes rognées
    if boite:
        image = image.crop(boite)
    fond = Image.new("RGBA", (cote, cote), (0, 0, 0, 0))
    copie = image.copy()
    copie.thumbnail((cote, cote), Image.LANCZOS)
    fond.alpha_composite(copie, ((cote - copie.width) // 2,
                                 (cote - copie.height) // 2))
    return fond


def chemins_menu():
    """Chemins SVG des icônes du menu, lus dans Sidebar.tsx (ICONES)."""
    texte = SIDEBAR.read_text(encoding="utf-8")
    bloc = texte.split("const ICONES", 1)[1].split("\n}", 1)[0]
    icones = {}
    for nom, chemins in re.findall(r"(\w+): \[([^\]]+)\]", bloc):
        icones[nom] = re.findall(r"'([^']+)'", chemins)
    manquantes = [f for f in FONCTIONS if f not in icones]
    if manquantes:
        raise SystemExit(f"icônes du menu introuvables dans Sidebar.tsx : {manquantes}")
    return icones


def svg_menu(chemins):
    traits = "".join(f'<path d="{d}"/>' for d in chemins)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
            f'fill="none" stroke="{COULEUR_MENU}" stroke-width="1.7" '
            f'stroke-linecap="round" stroke-linejoin="round">{traits}</svg>')


def svg_neutre_chromium():
    # Globe au trait, même style que le menu : neutre, pas un logo.
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
            f'fill="none" stroke="{COULEUR_MENU}" stroke-width="1.7" '
            f'stroke-linecap="round" stroke-linejoin="round">'
            f'<circle cx="12" cy="12" r="9"/>'
            f'<ellipse cx="12" cy="12" rx="4" ry="9"/>'
            f'<path d="M3.5 9h17M3.5 15h17"/></svg>')


def rendre_svg(svgs):
    """Rend {id: texte svg} en {id: Image 512x512} via Chrome headless."""
    chrome = os.environ.get("CHROME") or shutil.which(
        "google-chrome") or shutil.which("chromium") or shutil.which("chrome")
    if not chrome:
        raise SystemExit("Chrome/Chromium introuvable : poser CHROME=<chemin>.")
    ids = sorted(svgs)
    cote = 512
    cellules = "".join(
        f'<div style="width:{cote}px;height:{cote}px">{svgs[i]}</div>'
        for i in ids)
    # Les svg du projet ont leur propre taille : on force la cellule.
    page = ("<!doctype html><html><head><style>"
            "html,body{margin:0;background:transparent}"
            "div{float:left}svg{display:block;width:512px;height:512px}"
            f"</style></head><body>{cellules}</body></html>")
    with tempfile.TemporaryDirectory() as tmp:
        html = Path(tmp) / "icones.html"
        html.write_text(page, encoding="utf-8")
        sortie = Path(tmp) / "icones.png"
        port = 9223
        options = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
                   f"--remote-debugging-port={port}",
                   f"--user-data-dir={tmp}/profil"]
        options += os.environ.get("MAREXGEN_CHROME_FLAGS", "").split()
        options.append("about:blank")
        processus = subprocess.Popen(
            options, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(60):
                try:
                    urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/json/list", timeout=1)
                    break
                except Exception:
                    time.sleep(0.5)
            subprocess.run(
                ["node", str(ICI / "capture-svg.js"), html.as_uri(),
                 str(cote * len(ids)), str(cote), str(sortie), str(port)],
                check=True)
        finally:
            processus.terminate()
        grille = Image.open(sortie).convert("RGBA")
    return {identifiant: grille.crop((i * cote, 0, (i + 1) * cote, cote))
            for i, identifiant in enumerate(ids)}


def robot_complet():
    corps = Image.open(ASSETS / "robot-corps.webp").convert("RGBA")
    tete = Image.open(ASSETS / "robot-tete.webp").convert("RGBA")
    robot = Image.new("RGBA", corps.size, (0, 0, 0, 0))
    robot.alpha_composite(corps)
    robot.alpha_composite(tete)
    return robot


def image_robot(robot, largeur, hauteur, boite):
    """Robot (recadré par boite) centré sur fond blanc largeur x hauteur."""
    morceau = robot.crop(boite)
    fond = Image.new("RGBA", (largeur, hauteur), (255, 255, 255, 255))
    morceau.thumbnail((largeur, hauteur), Image.LANCZOS)
    fond.alpha_composite(morceau, ((largeur - morceau.width) // 2,
                                   (hauteur - morceau.height) // 2))
    return fond.convert("RGB")


def main():
    catalogue = json.loads(
        (RACINE / "tools" / "outils.json").read_text(encoding="utf-8"))
    applis = [o["id"] for o in catalogue["outils"]]

    sources = {}       # id -> Image 512x512 transparente
    svgs = {}
    menu = chemins_menu()
    for fonction in FONCTIONS:
        svgs[fonction] = svg_menu(menu[fonction])
    svgs["chromium"] = svg_neutre_chromium()
    for appli in applis:
        png = OUTILS_ASSETS / f"{appli}.png"
        svg = OUTILS_ASSETS / f"{appli}.svg"
        if png.exists():
            sources[appli] = carre_contenu(Image.open(png))
        elif svg.exists():
            svgs[appli] = svg.read_text(encoding="utf-8")
        else:
            raise SystemExit(f"logo introuvable pour l'appli {appli} "
                             f"dans {OUTILS_ASSETS}")
    sources.update(rendre_svg(svgs))

    for identifiant, image in sorted(sources.items()):
        for taille in TAILLES:
            petit = image.resize((taille, taille), Image.LANCZOS)
            ecrire_bmp32(petit, ICI / f"{identifiant}-{taille}.bmp")
        print(f"{identifiant} : {len(TAILLES)} tailles")

    robot = robot_complet()
    boite_robot = robot.getbbox()
    boite_tete = (90, 0, 490, 320)      # tête + antenne, pour le petit format
    for echelle in ECHELLES:
        grand = image_robot(robot, 164 * echelle // 100,
                            314 * echelle // 100, boite_robot)
        grand.save(ICI / f"robot-grand-{echelle}.bmp")
        petit = image_robot(robot, max(1, 55 * echelle // 100),
                            max(1, 58 * echelle // 100), boite_tete)
        petit.save(ICI / f"robot-petit-{echelle}.bmp")
    print("robot : grand (Bienvenue) et petit (haut à droite), 4 échelles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
