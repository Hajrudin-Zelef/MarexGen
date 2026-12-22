"""Wrapper de test d'intégration (Task 11) : le pont RÉEL avec un faux moteur.

Importe ``src/bridge.py`` et lance sa ``boucle()`` authentique — protocole JSON
Lines sur stdin/stdout, patches des symboles terminal, crypto Fernet du coffre,
store de sessions disque — en y injectant les fakes que ``main()`` réel tire
d'open-interpreter (absent de cette machine de dev ; les vraies dépendances
vivent sur la machine Windows, Task 12) :

- ``interpreter`` : faux open-interpreter, ``.chat`` yield des chunks
  déterministes (mêmes dicts que le vrai flux) ;
- ``load_coffre`` : déchiffrement RÉEL du coffre de test (même schéma que
  ``setup_coffre.py`` : ``agent_chat.gen_key`` + Fernet), généré par
  ``win/bridge/integration_test.go`` — un mauvais mot de passe lève
  ``InvalidToken`` naturellement ;
- ``slots`` : Slots réels de agent_chat, fenêtre pré-posée (la découverte de
  fenêtre passe par litellm, absent ici) ;
- ``sessions`` : store disque RÉEL pointé sur un dossier de test ;
- ``configurer: False`` : ``configurer_interpreter`` exige open-interpreter.

Câblé sur stdin/stdout comme ``main()`` — l'app Go (ou un humain en debug)
parle le protocole réel. Variables d'environnement :

- ``PONT_COFFRE``    : chemin du coffre de test (obligatoire) ;
- ``PONT_SESSIONS``  : dossier du store de sessions (défaut ``data/sessions``).
- ``PONT_MEMOIRES``  : dossier du store de mémoires par session (défaut ``data/memoires``).

Lancé par ``win/bridge/integration_test.go`` (``go test -tags integration``).
"""

import json
import os
import sys
import threading

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RACINE not in sys.path:
    sys.path.insert(0, RACINE)
if os.path.join(RACINE, "src") not in sys.path:
    sys.path.insert(0, os.path.join(RACINE, "src"))

import agent_chat
import bridge
from bridge_memoires import Memoires
from bridge_sessions import Sessions


class FauxInterpreter:
    """Faux open-interpreter : ``.messages`` + ``.chat`` à chunks déterministes
    (mêmes dicts que tests/bridge_boucle.py : un bloc message complet)."""

    def __init__(self):
        self.messages = []
        self.system_message = ""          # présent sur le vrai open-interpreter

    def chat(self, texte, display=False, stream=True):
        self.messages.append({"role": "user", "type": "message", "content": texte})
        for ch in ({"type": "message", "role": "assistant", "start": True},
                   {"type": "message", "role": "assistant", "content": f"réponse à {texte}"},
                   {"type": "message", "role": "assistant", "end": True}):
            yield ch
        self.messages.append({"role": "assistant", "type": "message",
                              "content": f"réponse à {texte}"})


def charger_coffre(chemin_coffre):
    """Chargeur RÉEL du coffre de test : même schéma que load_coffre_pont
    (gen_key + Fernet), sans getpass ni sys.exit. Lève InvalidToken si le mot
    de passe est faux, OSError si le coffre est absent."""
    from cryptography.fernet import Fernet

    def charger(mot_de_passe):
        with open(chemin_coffre, "rb") as fp:
            return json.loads(
                Fernet(agent_chat.gen_key(mot_de_passe)).decrypt(fp.read()).decode("utf-8"))
    return charger


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:      # noqa : stdout non reconfigurable (rare) → on tente quand même
        pass

    chemin_coffre = os.environ.get("PONT_COFFRE")
    if not chemin_coffre:
        print("PONT_COFFRE manquant (coffre de test attendu)", file=sys.stderr)
        return 2
    dossier_sessions = os.environ.get("PONT_SESSIONS",
                                      os.path.join(RACINE, "data", "sessions"))
    dossier_memoires = os.environ.get("PONT_MEMOIRES",
                                      os.path.join(RACINE, "data", "memoires"))

    slots = [agent_chat.Slot(label, "x/" + label, "IntegFaux", "cle-integ")
             for label in ("integ-mini", "integ-maxi")]
    for slot in slots:
        slot.fenetre = 100000              # découverte de fenêtre = litellm (absent ici)

    injection = {
        "interpreter": FauxInterpreter(),
        "load_coffre": charger_coffre(chemin_coffre),
        "slots": slots,
        "sessions": Sessions(dossier_sessions),
        "memoires": Memoires(dossier_memoires),
        "configurer": False,
        # Lots 8 à 12 : données à côté des sessions de test, pas de résumé
        # du matin automatique (il ouvrirait une session pendant le test).
        "dossier_app": os.path.join(os.path.dirname(dossier_sessions), "app"),
        "planificateur": False,
    }

    verrou = threading.Lock()

    def ecrivain(objet):
        with verrou:
            sys.stdout.buffer.write(bridge.encoder_ligne(objet))
            sys.stdout.buffer.flush()

    def lecteur():
        while True:
            brut = sys.stdin.buffer.readline()
            if not brut:
                return None
            try:
                return bridge.decoder_ligne(brut)
            except ValueError as e:     # ligne invalide : signalée, le flux continue
                with verrou:
                    sys.stdout.buffer.write(bridge.encoder_ligne(
                        {"name": "erreur", "message": f"ligne invalide : {e}"}))
                    sys.stdout.buffer.flush()

    bridge.boucle(lecteur, ecrivain, injection)
    return 0


if __name__ == "__main__":
    sys.exit(main())
