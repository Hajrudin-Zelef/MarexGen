"""Fichier d'activation MarexGen (lot 19-1) : préparer un autre PC.

Celui qui installe prépare l'activation dans SON MarexGen (Paramètres →
« Préparer un autre PC ») : nom de la personne, fournisseur, clé à lui
donner (collée par lui, jamais prise automatiquement dans son coffre ou
ses réglages), clé de recherche web en option. Le résultat est un fichier
``Activation-<nom>.marexgen`` chiffré avec un code de 12 caractères
affiché une seule fois, par le même chiffrement que le coffre
(``bridge_coffre.chiffrer_coffre``, scrypt + Fernet). Le code se donne
autrement que le fichier. Contenu chiffré : version, nom, fournisseur,
clés, date. Valable 7 jours.

Limite à connaître : la personne qui reçoit une clé peut l'utiliser —
c'est la limite de dépense posée sur cette clé (clé séparée, créée pour
cette personne) qui protège, pas ce fichier.

SAM ne peut ni créer ni lire une activation : les commandes du pont
(``activation_creer`` / ``premier_lancement``) sont réservées à l'appli,
les motifs sont protégés dans ``bridge_securite`` (refus dur, Godmode
compris), et ce module lancé en ligne de commande refuse toujours —
il n'y a aucune CLI utile, donc aucune à protéger. La clé et le code
n'apparaissent jamais dans les journaux, l'argv, les erreurs ni la
conversation : ils sont enregistrés comme secrets connus (masquage),
et les messages d'erreur ne contiennent aucun secret.
"""

import secrets
import sys
from datetime import datetime, timedelta, timezone

from bridge_coffre import chiffrer_coffre, dechiffrer_coffre
from bridge_securite import enregistrer_secret_connu
from bridge_settings import MOTEURS_CONNUS

VERSION = 1
VALIDITE_JOURS = 7
TAILLE_MAX = 64 * 1024        # un fichier d'activation fait quelques centaines d'octets

# Les 5 fournisseurs en ligne activables (les IA locales n'ont pas de clé
# à donner). freeai/freellmapi : clé côté appli (DPAPI), pas dans le coffre.
FOURNISSEURS_ACTIVABLES = ("deepseek", "openrouter", "opencode",
                           "freeai", "freellmapi")
MOTEURS_RECHERCHE = MOTEURS_CONNUS

# Alphabet sans ambiguïté à la lecture/dictée : ni 0/O, ni 1/I/L.
ALPHABET_CODE = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
LONGUEUR_CODE = 12

LONGUEUR_MAX_NOM = 80
LONGUEUR_MAX_CLE = 1024


class ErreurActivation(ValueError):
    """Refus d'activation, message français clair, jamais de secret dedans."""


def _maintenant(maintenant):
    if maintenant is None:
        return datetime.now(timezone.utc)
    if maintenant.tzinfo is None:
        return maintenant.replace(tzinfo=timezone.utc)
    return maintenant


def normaliser_code(code):
    """Code saisi → forme de chiffrement : majuscules, sans tirets/espaces."""
    if not isinstance(code, str):
        return ""
    return "".join(code.split()).replace("-", "").upper()


def formater_code(code):
    """« XXXX-XXXX-XXXX » pour l'affichage (une seule fois)."""
    brut = normaliser_code(code)
    return "-".join(brut[i:i + 4] for i in range(0, len(brut), 4))


def generer_code():
    """Code de 12 caractères, tiré par ``secrets`` (jamais ``random``)."""
    return "".join(secrets.choice(ALPHABET_CODE)
                   for _ in range(LONGUEUR_CODE))


def _texte(valeur, maximum):
    return valeur.strip()[:maximum] if isinstance(valeur, str) else ""


def valider_choix(fournisseur, cle, moteur_recherche="", cle_recherche=""):
    """(fournisseur, cle, moteur, cle_recherche) nettoyés, ou
    ErreurActivation. Partagé par la création, la lecture et le mode
    « J'ai ma propre clé » du premier lancement."""
    fournisseur = _texte(fournisseur, 40).lower()
    if fournisseur not in FOURNISSEURS_ACTIVABLES:
        raise ErreurActivation(
            "Choisis un fournisseur parmi DeepSeek, OpenRouter, "
            "OpenCode Go, FreeAI et FreeLLMAPI.")
    cle = _texte(cle, LONGUEUR_MAX_CLE)
    if not cle:
        raise ErreurActivation("Colle la clé à donner à cette personne.")
    moteur = _texte(moteur_recherche, 40).lower()
    cle_recherche = _texte(cle_recherche, LONGUEUR_MAX_CLE)
    if moteur and moteur not in MOTEURS_RECHERCHE:
        raise ErreurActivation("Ce moteur de recherche web n'est pas connu.")
    if cle_recherche and not moteur:
        raise ErreurActivation(
            "Choisis le moteur de recherche web de cette clé, "
            "ou retire la clé de recherche.")
    return fournisseur, cle, moteur, cle_recherche


def _enregistrer_secrets(code, cle, cle_recherche):
    # Masquage valeur exacte partout (conversation, journaux, erreurs) :
    # la réponse IPC à l'appli, elle, porte le code/la clé par contrat.
    for valeur in (code, formater_code(code), cle, cle_recherche):
        if valeur and len(valeur) >= 8:
            enregistrer_secret_connu(valeur)


def creer_activation(nom, fournisseur, cle, moteur_recherche="",
                     cle_recherche="", maintenant=None, licence_texte=""):
    """(code affiché « XXXX-XXXX-XXXX », contenu chiffré du fichier).

    Le code n'existe qu'ici et dans la réponse à l'appli : jamais écrit
    dans le fichier, jamais journalisé."""
    nom = _texte(nom, LONGUEUR_MAX_NOM)
    if not nom:
        raise ErreurActivation("Écris le nom de la personne.")
    fournisseur, cle, moteur, cle_recherche = valider_choix(
        fournisseur, cle, moteur_recherche, cle_recherche)
    code = generer_code()
    licence_texte = _texte(licence_texte, 512)
    contenu = {
        "version": VERSION,
        "nom": nom,
        "fournisseur": fournisseur,
        "cle": cle,
        "moteur_recherche": moteur,
        "cle_recherche": cle_recherche,
        "date": _maintenant(maintenant).isoformat(),
    }
    # Lot 19-3 : la licence du PC destinataire voyage dans le fichier
    # (un fichier et un code). Absente : ancien comportement, l'écran
    # demande alors la licence à part.
    if licence_texte:
        contenu["licence"] = licence_texte
    _enregistrer_secrets(code, cle, cle_recherche)
    return formater_code(code), chiffrer_coffre(contenu, code)


def lire_activation(contenu, code, maintenant=None):
    """Contenu déchiffré et validé, ou ErreurActivation (rien d'enregistré
    par l'appelant dans ce cas). Code faux et fichier abîmé donnent la
    même phrase : le chiffrement ne permet pas de les distinguer."""
    code = normaliser_code(code)
    if len(code) != LONGUEUR_CODE or any(c not in ALPHABET_CODE for c in code):
        raise ErreurActivation(
            "Le code fait 12 caractères : vérifie-le, puis réessaie.")
    if not isinstance(contenu, (bytes, bytearray)) or not contenu \
            or len(contenu) > TAILLE_MAX:
        raise ErreurActivation(
            "Ce fichier d'activation est illisible. "
            "Demande le fichier d'origine, puis réessaie.")
    _enregistrer_secrets(code, "", "")
    try:
        donnees = dechiffrer_coffre(bytes(contenu), code)
    except Exception:
        # InvalidToken (code faux / fichier modifié) ou enveloppe
        # illisible : aucune précision qui aiderait à deviner, aucun secret.
        raise ErreurActivation(
            "Le code ne correspond pas à ce fichier d'activation, "
            "ou le fichier est abîmé. Vérifie le code, puis réessaie.") from None
    if not isinstance(donnees, dict) or donnees.get("version") != VERSION:
        raise ErreurActivation(
            "Ce fichier d'activation n'est pas reconnu. "
            "Demande-en un nouveau.")
    nom = _texte(donnees.get("nom"), LONGUEUR_MAX_NOM)
    try:
        fournisseur, cle, moteur, cle_recherche = valider_choix(
            donnees.get("fournisseur"), donnees.get("cle"),
            donnees.get("moteur_recherche"), donnees.get("cle_recherche"))
    except ErreurActivation:
        raise ErreurActivation(
            "Ce fichier d'activation n'est pas reconnu. "
            "Demande-en un nouveau.") from None
    try:
        date = datetime.fromisoformat(str(donnees.get("date") or ""))
    except ValueError:
        raise ErreurActivation(
            "Ce fichier d'activation n'est pas reconnu. "
            "Demande-en un nouveau.") from None
    if _maintenant(maintenant) - _maintenant(date) > timedelta(days=VALIDITE_JOURS):
        raise ErreurActivation(
            "Cette activation a plus de 7 jours : demande-en une nouvelle.")
    _enregistrer_secrets(code, cle, cle_recherche)
    return {
        "version": VERSION,
        # Lot 19-3 : "" pour les anciens fichiers, sans licence.
        "licence": _texte(donnees.get("licence"), 512),
        "nom": nom,
        "fournisseur": fournisseur,
        "cle": cle,
        "moteur_recherche": moteur,
        "cle_recherche": cle_recherche,
        "date": donnees.get("date"),
    }


if __name__ == "__main__":
    # Interdiction dans la fonction : pas de CLI, refus toujours, sans
    # lire ni recopier l'argv (une clé n'y a rien à faire).
    print("L'activation se fait dans l'appli MarexGen, pas en ligne de "
          "commande.", file=sys.stderr)
    sys.exit(2)
