#!/usr/bin/env python3
"""Lance le pont seul dans un terminal, pour débogage (Task 11).

Même point d'entrée que l'app Go (``src/bridge.main()``) : stdin/stdout JSON
Lines visibles à la main, stderr libre pour les logs. Encodage forcé :
``PYTHONIOENCODING=utf-8`` + ``sys.stdout.reconfigure(errors="replace")``
(sous Windows, le stdout redirigé peut tomber sur une codepage locale).

Exemples à la main (une ligne JSON par commande, Entrée pour envoyer) :
  {"name": "authenticate", "id": 1, "password": "…"}
  {"name": "list_sessions", "id": 2}
  {"name": "send", "id": 3, "texte": "dis bonjour"}

Usage : python scripts/dev-bridge.py   (racine du projet, interpréteur avec
open-interpreter installé — machine Windows, Task 12)
"""

import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
if RACINE not in sys.path:
    sys.path.insert(0, RACINE)
if os.path.join(RACINE, "src") not in sys.path:
    sys.path.insert(0, os.path.join(RACINE, "src"))

import bridge


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:      # noqa : stdout non reconfigurable → on tente quand même
        pass
    print("Pont MarexGen (debug) — commandes JSON Lines sur stdin, "
          "Ctrl-D pour fermer le flux.", file=sys.stderr)
    return bridge.main()


if __name__ == "__main__":
    sys.exit(main())
