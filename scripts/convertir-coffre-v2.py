#!/usr/bin/env python3
"""Convertit ``coffre.enc`` v1 (sha256 direct) vers v2 (scrypt + sel, lot D).

Usage : ``python scripts/convertir-coffre-v2.py [--coffre CHEMIN]``
Le mot de passe est demandé au clavier (getpass) — JAMAIS en argument ni loggé.
Une sauvegarde ``<fichier>.v1.bak`` est écrite avant tout écrasement ; le script
refuse de tourner si elle existe déjà (pas d'écrasement silencieux) et vérifie
le fichier converti en le relisant.

Sorties : 0 = converti (ou déjà en v2), 1 = usage/fichier, 2 = mot de passe
incorrect ou fichier illisible, 3 = sauvegarde déjà présente.
"""

import argparse
import getpass
import json
import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
sys.path.insert(0, os.path.join(RACINE, "src"))

from bridge_coffre import chiffrer_coffre, dechiffrer_coffre  # noqa: E402


def main() -> int:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--coffre", default=os.path.join(RACINE, "coffre.enc"))
    ns = args.parse_args()

    chemin = ns.coffre
    if not os.path.isfile(chemin):
        print(f"Introuvable : {chemin}", file=sys.stderr)
        return 1
    with open(chemin, "rb") as fp:
        brut = fp.read()
    if brut.lstrip().startswith(b"{"):
        print("Déjà en format v2 : rien à faire.")
        return 0

    mot_de_passe = getpass.getpass("Mot de passe du coffre : ")
    try:
        secrets = dechiffrer_coffre(brut, mot_de_passe)
    except ValueError as err:
        print(f"Fichier illisible : {err}", file=sys.stderr)
        return 2
    except Exception:
        # Fernet.InvalidToken (mauvais mot de passe) ou autre échec fermé.
        print("Mot de passe incorrect ou fichier illisible.", file=sys.stderr)
        return 2

    sauvegarde = chemin + ".v1.bak"
    if os.path.exists(sauvegarde):
        print(f"Refus : la sauvegarde existe déjà ({sauvegarde}) — "
              "déplacez-la ou supprimez-la avant de recommencer.",
              file=sys.stderr)
        return 3
    with open(sauvegarde, "wb") as fp:
        fp.write(brut)

    nouveau = chiffrer_coffre(secrets, mot_de_passe)
    with open(chemin, "wb") as fp:
        fp.write(nouveau)

    # Vérification : le fichier converti se relit avec le même mot de passe.
    with open(chemin, "rb") as fp:
        verifie = dechiffrer_coffre(fp.read(), mot_de_passe)
    assert verifie == secrets, "vérification après conversion impossible"
    print(f"Converti en v2 ({len(nouveau)} octets). "
          f"Sauvegarde v1 : {sauvegarde} — à supprimer quand tout marche.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
