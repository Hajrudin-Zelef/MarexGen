"""Outil page du lot 14d : SAM pilote une vraie page web, l'utilisateur
la voit en direct dans l'application (écran du service page_service).

    python src/page.py ouvrir <url>
    python src/page.py lire
    python src/page.py liens
    python src/page.py cliquer <n° ou texte>
    python src/page.py valider <n° ou texte>  (bouton qui engage :
        payer, envoyer, supprimer… accord de l'utilisateur d'abord)
    python src/page.py remplir <n°> <texte>
    python src/page.py defiler
    python src/page.py retour
    python src/page.py fermer
    python src/page.py stop          (coupe l'action en cours)

Sortie : texte français simple sur stdout, jamais de HTML brut.
« lire » rend le texte de la page et les éléments numérotés [n],
6000 caractères maximum au total. Code retour 0 si succès, 1 si
échec (message clair, préfixe « REFUS_SITE: » si le site bloque :
SAM bascule alors sur browse, un seul essai), 2 si usage incorrect.

Le service (page_service.py) est lancé au premier « ouvrir », un seul
processus, arrêté après 10 min sans action ou sur « fermer ». Le jeton
lui est transmis par stdin, jamais en argument ni affiché ; page.py le
relit dans <données>/page/service.json (port + pid + jeton).
"""
import http.client
import json
import os
import secrets
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_securite as secu

USAGE = ("Usage : page.py ouvrir <url> | "
         "chercher <site> <mots> | lire | liens | "
         "cliquer <n° ou texte> | valider <n° ou texte> | "
         "remplir <n°> <texte> | defiler | "
         "retour | fermer | stop")


def _lire_etat():
    try:
        with open(secu.chemin_etat(), encoding="utf-8") as fichier:
            etat = json.load(fichier)
        if isinstance(etat, dict) and etat.get("port") and etat.get("jeton"):
            return etat
    except (OSError, ValueError):
        pass
    return None


def _envoyer(etat, demande, delai=25.0):
    connexion = http.client.HTTPConnection(
        "127.0.0.1", int(etat["port"]), timeout=delai)
    try:
        connexion.request(
            "POST", "/action",
            body=json.dumps(demande).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "X-Jeton": etat["jeton"]})
        reponse = connexion.getresponse()
        corps = reponse.read()
        if reponse.status == 403:
            return {"ok": False, "texte": "Jeton refusé par le service page."}
        return json.loads(corps.decode("utf-8"))
    finally:
        connexion.close()


def _service_vivant(etat):
    if not etat:
        return False
    try:
        resultat = _envoyer(etat, {"action": "etat"}, delai=2.0)
        return bool(resultat.get("ok"))
    except Exception:
        return False


class _VerrouLancement:
    """Un seul lancement à la fois si deux page.py démarrent ensemble."""
    def __init__(self):
        dossier = secu.dossier_page()
        os.makedirs(dossier, exist_ok=True)
        self.chemin = os.path.join(dossier, "lancement.lock")
        self.fichier = None

    def __enter__(self):
        self.fichier = open(self.chemin, "a+")
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.fichier.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fichier, fcntl.LOCK_EX)
        except OSError:
            pass
        return self

    def __exit__(self, *_):
        try:
            if os.name == "nt":
                import msvcrt
                self.fichier.seek(0)
                msvcrt.locking(self.fichier.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fichier, fcntl.LOCK_UN)
        except OSError:
            pass
        self.fichier.close()


def _lancer_service():
    jeton = secrets.token_urlsafe(32)
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "page_service.py")
    dossier = secu.dossier_page()
    os.makedirs(dossier, exist_ok=True)
    journal = open(os.path.join(dossier, "service.log"), "ab")
    options = {}
    if os.name == "nt":
        options["creationflags"] = (subprocess.DETACHED_PROCESS
                                    | subprocess.CREATE_NEW_PROCESS_GROUP)
    else:
        options["start_new_session"] = True
    processus = subprocess.Popen(
        [sys.executable, script], stdin=subprocess.PIPE,
        stdout=journal, stderr=journal, **options)
    processus.stdin.write((jeton + "\n").encode("utf-8"))
    processus.stdin.close()
    journal.close()
    limite = time.monotonic() + 10
    while time.monotonic() < limite:
        etat = _lire_etat()
        # Le jeton, pas le pid : dans un .venv Windows, python.exe est un
        # lanceur et le vrai service porte un autre numéro.
        if etat and etat.get("jeton") == jeton and _service_vivant(etat):
            return etat
        if processus.poll() is not None:
            break
        time.sleep(0.1)
    raise RuntimeError("le service page n'a pas démarré")


def _obtenir_service(lancer):
    etat = _lire_etat()
    if _service_vivant(etat):
        return etat
    if not lancer:
        return None
    with _VerrouLancement():
        etat = _lire_etat()
        if _service_vivant(etat):
            return etat
        return _lancer_service()


def demander(demande):
    """Une action, service lancé au besoin (utilisé aussi par sites.py)."""
    return _envoyer(_obtenir_service(lancer=True), demande)


def chercher(site, mots):
    """Accueil du site, recherche tapée et lancée sous les yeux de
    l'utilisateur. Champ introuvable : adresse de recherche connue."""
    import sites
    try:
        accueil = sites.adresse(site)
        if not sites._sans_fenetre(accueil):
            return {"ok": False, "texte": secu.PREFIXE_REFUS_SITE
                    + "site utilisé connecté ou lecture sans fenêtre éteinte. Utilise browse."}
        rendu = demander({"action": "ouvrir", "url": accueil, "descente": False})
        if rendu.get("ok"):
            rendu = demander({"action": "rechercher", "texte": mots})
        if rendu.get("ok") or secu.PREFIXE_REFUS_SITE in str(rendu.get("texte")):
            return rendu
        try:
            directe = sites.adresse(site, mots)
        except sites.Erreur:
            return rendu
        return demander({"action": "ouvrir", "url": directe})
    except sites.Erreur as exc:
        return {"ok": False, "texte": str(exc)}


def main(argv):
    if not argv:
        print(USAGE)
        return 2
    commande, reste = argv[0].lower(), argv[1:]
    if commande == "chercher":
        if len(reste) < 2 or not " ".join(reste[1:]).strip():
            print(USAGE)
            return 2
        try:
            resultat = chercher(reste[0], " ".join(reste[1:]).strip())
        except Exception:
            resultat = {"ok": False, "texte": "option indisponible: le service page ne répond pas"}
        print(str(resultat.get("texte") or "").strip())
        return 0 if resultat.get("ok") else 1
    if commande == "ouvrir":
        if len(reste) != 1:
            print(USAGE)
            return 2
        demande = {"action": "ouvrir", "url": reste[0]}
    elif commande in ("lire", "liens", "defiler", "retour", "fermer", "stop"):
        if reste:
            print(USAGE)
            return 2
        demande = {"action": commande}
    elif commande in ("cliquer", "valider"):
        if not reste:
            print(USAGE)
            return 2
        demande = {"action": commande, "cible": " ".join(reste)}
    elif commande == "remplir":
        if len(reste) < 2 or not reste[0].isdigit():
            print(USAGE)
            return 2
        demande = {"action": "remplir", "numero": int(reste[0]),
                   "texte": " ".join(reste[1:])}
    else:
        print(USAGE)
        return 2

    try:
        etat = _obtenir_service(lancer=(commande == "ouvrir"))
    except RuntimeError as exc:
        print(f"option indisponible: {exc}")
        return 1
    if etat is None:
        if commande in ("fermer", "stop"):
            print("Page déjà fermée.")
            return 0
        print("Aucune page ouverte : commence par « ouvrir <url> ».")
        return 1
    try:
        resultat = _envoyer(etat, demande)
    except Exception:
        print("Service page injoignable : réessaie avec « ouvrir <url> ».")
        return 1
    texte = str(resultat.get("texte") or "").strip()
    if texte:
        print(texte)
    return 0 if resultat.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
