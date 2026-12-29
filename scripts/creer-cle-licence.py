"""Créer la clé de licence MarexGen, une seule fois (lot 19-3).

Lancé à la main par le vendeur, depuis le dépôt :

    python scripts/creer-cle-licence.py

Demande deux fois un mot de passe (sans l'afficher, jamais en
argument), crée la paire Ed25519, range la clé secrète chiffrée (même
chiffrement que le coffre) dans
``%APPDATA%\\MarexGen-Licences\\cle-licence.enc``, affiche la clé
publique et l'écrit dans les trois ``cle_publique.txt`` (``win/``,
``tools/``, ``src/``). Une clé existe déjà : refus, jamais
d'écrasement.

Copie ``cle-licence.enc`` sur une clé USB : perdue, plus aucune
licence ne peut être créée pour les MarexGen déjà installés.

SAM ne peut pas lancer ce script : motifs protégés dans
``bridge_securite`` (refus dur, Godmode compris).
"""

import base64
import getpass
import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))
sys.path.insert(0, RACINE)

from cryptography.hazmat.primitives.asymmetric.ed25519 import (  # noqa: E402
    Ed25519PrivateKey)

import licence  # noqa: E402
from bridge_coffre import chiffrer_coffre  # noqa: E402

COPIES_PUBLIQUE = ("win", "tools", "src")


def chemins_publics(racine=RACINE):
    return [os.path.join(racine, dossier, "cle_publique.txt")
            for dossier in COPIES_PUBLIQUE]


def creer(mot_de_passe, racine=RACINE, chemin_secret=None):
    """Crée la paire et écrit les fichiers. Refuse si la clé secrète
    existe déjà (jamais d'écrasement, même en course : lien exclusif).
    Renvoie la clé publique en base64."""
    chemin_secret = chemin_secret or licence.chemin_cle_vendeur()
    if os.path.exists(chemin_secret):
        raise licence.ErreurLicence(
            "Une clé de licence existe déjà sur ce PC : je ne l'écrase "
            "jamais. Si tu l'as perdue, les MarexGen déjà installés ne "
            "peuvent plus recevoir de licence de cette clé.")
    publics = chemins_publics(racine)
    for chemin in publics:
        if not os.path.isdir(os.path.dirname(chemin)):
            raise licence.ErreurLicence(
                "Lance ce script depuis le dépôt MarexGen : le dossier "
                f"{os.path.basename(os.path.dirname(chemin))} est introuvable.")
    cle = Ed25519PrivateKey.generate()
    graine = cle.private_bytes_raw()
    publique = base64.b64encode(
        cle.public_key().public_bytes_raw()).decode("ascii")
    licence.enregistrer_secrets_vendeur(mot_de_passe, graine)
    dossier = os.path.dirname(os.path.abspath(chemin_secret))
    os.makedirs(dossier, exist_ok=True)
    tmp = chemin_secret + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(chiffrer_coffre(
                {"version": licence.VERSION,
                 "cle_secrete": base64.b64encode(graine).decode("ascii")},
                mot_de_passe))
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(chemin_secret):
            raise licence.ErreurLicence(
                "Une clé de licence existe déjà sur ce PC : "
                "je ne l'écrase jamais.")
        # Publiques d'abord : si leur écriture échoue, aucune secrète
        # n'est rangée et on peut recommencer.
        for chemin in publics:
            licence._ecrire_atomique(
                chemin, (publique + "\n").encode("ascii"))
        # Lien exclusif : si une clé est apparue entre-temps, refus
        # plutôt qu'écrasement.
        try:
            os.link(tmp, chemin_secret)
        except FileExistsError:
            raise licence.ErreurLicence(
                "Une clé de licence existe déjà sur ce PC : "
                "je ne l'écrase jamais.") from None
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return publique


def main():
    if len(sys.argv) > 1:
        print("Ce script ne prend aucun argument : le mot de passe se "
              "tape à l'écran, sans s'afficher.", file=sys.stderr)
        return 2
    chemin_secret = licence.chemin_cle_vendeur()
    if os.path.exists(chemin_secret):
        print("Une clé de licence existe déjà sur ce PC : je ne "
              "l'écrase jamais.", file=sys.stderr)
        return 1
    if licence.lire_cle_publique() is not None:
        print("Attention : une clé publique est déjà en place dans le "
              "dépôt. La remplacer rendra les licences impossibles "
              "pour les MarexGen déjà installés avec l'ancienne.")
        reponse = input("Tape REMPLACER pour continuer, sinon Entrée : ")
        if reponse.strip() != "REMPLACER":
            print("Rien n'a été créé.")
            return 1
    mot_de_passe = getpass.getpass(
        "Mot de passe de la clé de licence (8 caractères minimum) : ")
    if len(mot_de_passe) < 8:
        print("Mot de passe trop court : 8 caractères minimum.",
              file=sys.stderr)
        return 1
    confirmation = getpass.getpass("Le même mot de passe, encore : ")
    if confirmation != mot_de_passe:
        print("Les deux mots de passe diffèrent. Rien n'a été créé.",
              file=sys.stderr)
        return 1
    try:
        publique = creer(mot_de_passe)
    except licence.ErreurLicence as e:
        print(str(e), file=sys.stderr)
        return 1
    print("Clé publique (écrite dans win/, tools/ et src/) :")
    print(publique)
    print(f"Clé secrète chiffrée : {chemin_secret}")
    print("Copie ce fichier sur une clé USB maintenant : perdue, plus "
          "aucune licence ne peut être créée pour les MarexGen déjà "
          "installés.")
    print("Ensuite : reconstruis MarexGen et MarexGen-Tools, les "
          "scripts de construction acceptent maintenant la vraie clé.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
