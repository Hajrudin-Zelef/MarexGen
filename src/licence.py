"""Licence MarexGen (lot 19-3) : un PC, deux applis, sans internet.

Signature Ed25519 (``cryptography``, déjà présent). La clé publique vit
dans ``cle_publique.txt`` à côté de ce module (copies identiques dans
``win/`` et ``tools/``, vérifiées par test) ; la clé secrète ne vit que
sur le PC du vendeur, chiffrée dans
``%APPDATA%\\MarexGen-Licences\\cle-licence.enc`` (même chiffrement que
le coffre), jamais dans le dépôt, un paquet, un journal ou une erreur.

La licence est un texte court à coller, ``MGX1-…`` : version,
identifiant, numéro du PC, type (annuelle 365 jours ou à vie), date de
création, date de fin, signature. Pas de nom de personne dedans.
Espaces, retours à la ligne et tirets perdus par une messagerie sont
acceptés. Rangée dans ``%LOCALAPPDATA%\\MarexGen\\licence.json``
(écriture atomique, ce n'est pas un secret) et vérifiée à chaque
lecture : signature, version, numéro du PC, dates. Un fichier modifié
est refusé.

Le numéro du PC vient de ``MachineGuid`` (lecture sans droits
administrateur), haché avec un préfixe propre à MarexGen ; le
``MachineGuid`` lui-même n'est jamais affiché ni envoyé. Format
``XXXX-XXXX-XXXX-XXXX``, même alphabet sans ambiguïté que
``activation.py``, avec un caractère de contrôle qui détecte une faute
de frappe. Le même calcul existe en Go (``win/``, ``tools/``), avec des
valeurs de référence communes dans les tests.

SAM ne peut ni lire la clé secrète, ni créer, modifier ou supprimer
une licence, ni ouvrir la page « Donner une licence » : motifs
protégés dans ``bridge_securite`` (refus dur, Godmode compris),
verdict dans ``bridge_autorisations``, et ce module lancé en ligne de
commande refuse toujours — il n'y a aucune CLI utile, donc aucune à
protéger. Le mot de passe de la clé et la clé secrète sont enregistrés
comme secrets connus (masquage) dès qu'ils sont connus du pont.
"""

import base64
import hashlib
import json
import os
import secrets
import sys
from datetime import date, datetime, timedelta, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey, Ed25519PublicKey)

from activation import ALPHABET_CODE
from bridge_coffre import chiffrer_coffre, dechiffrer_coffre
from bridge_securite import enregistrer_secret_connu

VERSION = 1
PREFIXE = "MGX1"
# Emplacement livré vide, reconnaissable : les scripts de construction
# refusent de construire tant que la vraie clé publique n'y est pas
# (scripts/creer-cle-licence.py l'écrit dans les trois copies).
CLE_PUBLIQUE_A_REMPLACER = "A_REMPLACER_PAR_LA_CLE_PUBLIQUE"

TYPE_ANNUELLE = "annuelle"
TYPE_VIE = "vie"
_TYPES = {TYPE_ANNUELLE: 1, TYPE_VIE: 2}
_TYPES_INVERSES = {v: k for k, v in _TYPES.items()}
DUREE_ANNUELLE_JOURS = 365

# Messages du brief, mot pour mot.
MESSAGE_AUTRE_PC = "Cette licence est pour un autre PC. Vérifie le numéro."
MESSAGE_INCOMPLETE = ("Il manque un morceau. Copie toute la licence, "
                      "puis réessaie.")
MESSAGE_INVALIDE = "Cette licence n'est pas valable. Demande-en une autre."
MESSAGE_DATE = ("La date de ce PC n'est pas bonne. "
                "Corrige-la, puis réessaie.")
MESSAGE_NUMERO_INTROUVABLE = (
    "Je ne trouve pas le numéro de ce PC. Redémarre le PC, puis réessaie.")
MESSAGE_NUMERO_FAUTE = (
    "Ce numéro de PC n'est pas bon : vérifie-le, "
    "il y a peut-être une faute de frappe.")
MESSAGE_CLE_PUBLIQUE_ABSENTE = (
    "Cette copie de MarexGen n'a pas encore sa clé de licence. "
    "Demande une copie à jour à la personne qui te l'a donnée.")
MESSAGE_CLE_SECRETE_AUTRE = (
    "Cette clé secrète ne correspond pas à la clé publique de cette "
    "appli : aucune licence n'a été créée.")
MESSAGE_PLUS_COURTE = (
    "Cette licence finit avant celle déjà en place : je garde l'ancienne.")


def message_finie(fin):
    """« Ta licence est finie depuis le … . Tes documents sont toujours là. »"""
    return (f"Ta licence est finie depuis le {fin:%d/%m/%Y}. "
            "Tes documents sont toujours là.")


class ErreurLicence(ValueError):
    """Refus de licence, message français clair, jamais de secret dedans."""


# ── numéro du PC ─────────────────────────────────────────────────────────────
def _caractere_controle(indices):
    # Somme pondérée : détecte une faute de frappe (un caractère changé
    # ou deux voisins inversés, sauf cas rares du modulo).
    return sum((i + 1) * v for i, v in enumerate(indices)) % len(ALPHABET_CODE)


def numero_pc_depuis_guid(guid):
    """MachineGuid → « XXXX-XXXX-XXXX-XXXX ». Même calcul en Go."""
    normalise = str(guid or "").strip().strip("{}").lower()
    if not normalise:
        raise ErreurLicence(MESSAGE_NUMERO_INTROUVABLE)
    empreinte = hashlib.sha256(
        b"MarexGen-PC-v1\x00" + normalise.encode("utf-8")).digest()
    indices = [b % len(ALPHABET_CODE) for b in empreinte[:15]]
    indices.append(_caractere_controle(indices))
    brut = "".join(ALPHABET_CODE[i] for i in indices)
    return "-".join(brut[i:i + 4] for i in range(0, 16, 4))


def numero_pc():
    """Numéro de ce PC, depuis MachineGuid (sans droits administrateur).
    Introuvable : message clair, jamais un numéro commun à plusieurs PC."""
    guid = ""
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SOFTWARE\Microsoft\Cryptography") as cle:
                guid = str(winreg.QueryValueEx(cle, "MachineGuid")[0])
        except Exception:
            guid = ""
    if not guid.strip():
        raise ErreurLicence(MESSAGE_NUMERO_INTROUVABLE)
    return numero_pc_depuis_guid(guid)


def valider_numero_pc(texte):
    """Numéro saisi → forme « XXXX-XXXX-XXXX-XXXX », ou ErreurLicence
    (faute de frappe détectée par le caractère de contrôle)."""
    brut = "".join(str(texte or "").split()).replace("-", "").upper()
    if len(brut) != 16 or any(c not in ALPHABET_CODE for c in brut):
        raise ErreurLicence(MESSAGE_NUMERO_FAUTE)
    indices = [ALPHABET_CODE.index(c) for c in brut]
    if _caractere_controle(indices[:15]) != indices[15]:
        raise ErreurLicence(MESSAGE_NUMERO_FAUTE)
    return "-".join(brut[i:i + 4] for i in range(0, 16, 4))


# ── clé publique ─────────────────────────────────────────────────────────────
def chemin_cle_publique():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "cle_publique.txt")


def lire_cle_publique(chemin=None):
    """Octets de la clé publique, ou None si l'emplacement est encore
    vide (ou illisible) : aucune licence ne peut alors être vérifiée."""
    try:
        with open(chemin or chemin_cle_publique(), encoding="utf-8") as f:
            texte = f.read().strip()
    except OSError:
        return None
    if not texte or texte == CLE_PUBLIQUE_A_REMPLACER:
        return None
    try:
        brut = base64.b64decode(texte, validate=True)
    except Exception:
        return None
    return brut if len(brut) == 32 else None


# ── format du texte de licence ───────────────────────────────────────────────
# Charge signée (28 octets) : version(1) identifiant(8) numéro du PC
# (16 caractères × 5 bits = 10 octets) type(1) création(jours, 4)
# fin(jours, 4 ; 0 = à vie). Puis la signature Ed25519 (64 octets).
# Le tout est écrit en base 31 dans l'alphabet sans ambiguïté
# (31 lettres), longueur fixe, groupé par 4.
_TAILLE_CHARGE = 28
_TAILLE_SIGNATURE = 64
_LONGUEUR_TEXTE = 149  # 92 octets en base 31, longueur fixe
_EPOQUE = date(1970, 1, 1)


def _encoder_base31(brut):
    valeur = int.from_bytes(brut, "big")
    caracteres = []
    for _ in range(_LONGUEUR_TEXTE):
        valeur, reste = divmod(valeur, len(ALPHABET_CODE))
        caracteres.append(ALPHABET_CODE[reste])
    if valeur:
        raise ErreurLicence(MESSAGE_INVALIDE)
    return "".join(reversed(caracteres))


def _decoder_base31(texte, taille):
    valeur = 0
    for c in texte:
        valeur = valeur * len(ALPHABET_CODE) + ALPHABET_CODE.index(c)
    if valeur >= 1 << (taille * 8):
        raise ErreurLicence(MESSAGE_INVALIDE)
    return valeur.to_bytes(taille, "big")


def _numero_en_octets(numero):
    indices = [ALPHABET_CODE.index(c) for c in numero.replace("-", "")]
    accumulateur = 0
    for indice in indices:
        accumulateur = (accumulateur << 5) | indice
    return accumulateur.to_bytes(10, "big")


def _numero_depuis_octets(brut):
    accumulateur = int.from_bytes(brut, "big")
    indices = [(accumulateur >> (5 * (15 - i))) & 31 for i in range(16)]
    if any(i >= len(ALPHABET_CODE) for i in indices):
        raise ErreurLicence(MESSAGE_INVALIDE)
    texte = "".join(ALPHABET_CODE[i] for i in indices)
    return "-".join(texte[i:i + 4] for i in range(0, 16, 4))


def _jours(jour):
    return (jour - _EPOQUE).days


def _jour(jours):
    return _EPOQUE + timedelta(days=jours)


def formater_licence(brut):
    texte = _encoder_base31(brut)
    return PREFIXE + "-" + "-".join(
        texte[i:i + 4] for i in range(0, len(texte), 4))


def creer_licence(cle_secrete, numero, type_licence, debut=None,
                  creation=None, identifiant=None):
    """Texte de licence signé. ``cle_secrete`` : graine Ed25519 (32
    octets). Annuelle : fin = ``debut`` + 365 jours (``debut`` =
    création sauf renouvellement, où elle part de l'ancienne fin).
    À vie : pas de fin. Le nom de la personne n'y est jamais."""
    numero = valider_numero_pc(numero)
    if type_licence not in _TYPES:
        raise ErreurLicence("Choisis Annuelle ou À vie.")
    creation = creation or date.today()
    debut = debut or creation
    fin = debut + timedelta(days=DUREE_ANNUELLE_JOURS) \
        if type_licence == TYPE_ANNUELLE else None
    if identifiant is None:
        identifiant = secrets.token_bytes(8)
    charge = (
        bytes([VERSION]) + bytes(identifiant) + _numero_en_octets(numero)
        + bytes([_TYPES[type_licence]])
        + _jours(creation).to_bytes(4, "big")
        + (_jours(fin) if fin else 0).to_bytes(4, "big"))
    signature = Ed25519PrivateKey.from_private_bytes(
        bytes(cle_secrete)).sign(charge)
    return formater_licence(charge + signature)


def analyser_licence(texte, cle_publique, numero_attendu,
                     aujourd_hui=None, date_recente_vue=None):
    """Verdict sur un texte de licence, sans rien écrire.

    {etat: valable|finie|autre_pc|incomplete|invalide|date_fausse,
     message, type, creation, fin, numero, identifiant}
    Dates en ISO (fin "" = à vie). ``date_recente_vue`` (datetime) :
    horloge plus de 48 h avant elle → date_fausse, sauf à vie, jamais
    bloquée par la date."""
    maintenant_exact = aujourd_hui if isinstance(aujourd_hui, datetime) else None
    aujourd_hui = (aujourd_hui.date() if isinstance(aujourd_hui, datetime)
                   else aujourd_hui or date.today())
    verdict = {"etat": "invalide", "message": MESSAGE_INVALIDE, "type": "",
               "creation": "", "fin": "", "numero": "", "identifiant": ""}
    brut = "".join(str(texte or "").split()).replace("-", "").upper()
    if not brut:
        verdict.update(etat="incomplete", message=MESSAGE_INCOMPLETE)
        return verdict
    if not brut.startswith(PREFIXE):
        # Préfixe absent ou abîmé : si le reste a la bonne longueur,
        # c'est un texte étranger, pas un morceau manquant.
        if len(brut) < len(PREFIXE) + _LONGUEUR_TEXTE:
            verdict.update(etat="incomplete", message=MESSAGE_INCOMPLETE)
        return verdict
    corps = brut[len(PREFIXE):]
    if len(corps) < _LONGUEUR_TEXTE:
        verdict.update(etat="incomplete", message=MESSAGE_INCOMPLETE)
        return verdict
    if len(corps) > _LONGUEUR_TEXTE or \
            any(c not in ALPHABET_CODE for c in corps):
        return verdict
    if not cle_publique or len(cle_publique) != 32:
        verdict["message"] = MESSAGE_CLE_PUBLIQUE_ABSENTE
        return verdict
    try:
        donnees = _decoder_base31(corps, _TAILLE_CHARGE + _TAILLE_SIGNATURE)
    except ErreurLicence:
        return verdict
    charge, signature = donnees[:_TAILLE_CHARGE], donnees[_TAILLE_CHARGE:]
    try:
        Ed25519PublicKey.from_public_bytes(bytes(cle_publique)).verify(
            signature, charge)
    except (InvalidSignature, ValueError):
        return verdict
    if charge[0] != VERSION or charge[19] not in _TYPES_INVERSES:
        return verdict
    type_licence = _TYPES_INVERSES[charge[19]]
    creation_jours = int.from_bytes(charge[20:24], "big")
    fin_jours = int.from_bytes(charge[24:28], "big")
    # Dates plausibles seulement (la signature protège déjà le reste).
    if not _jours(date(2020, 1, 1)) <= creation_jours <= _jours(date(2100, 1, 1)):
        return verdict
    if type_licence == TYPE_VIE and fin_jours != 0:
        return verdict
    if type_licence == TYPE_ANNUELLE and fin_jours <= creation_jours:
        return verdict
    try:
        numero = _numero_depuis_octets(charge[9:19])
    except ErreurLicence:
        return verdict
    creation = _jour(creation_jours)
    fin = _jour(fin_jours) if fin_jours else None
    verdict.update(type=type_licence, creation=creation.isoformat(),
                   fin=fin.isoformat() if fin else "", numero=numero,
                   identifiant=charge[1:9].hex())
    if numero_attendu and numero != valider_numero_pc(numero_attendu):
        verdict.update(etat="autre_pc", message=MESSAGE_AUTRE_PC)
        return verdict
    if type_licence == TYPE_ANNUELLE and date_recente_vue is not None:
        maintenant = maintenant_exact or datetime.combine(
            aujourd_hui, datetime.min.time(), tzinfo=timezone.utc)
        if maintenant.tzinfo is None:
            maintenant = maintenant.replace(tzinfo=timezone.utc)
        recente = date_recente_vue
        if recente.tzinfo is None:
            recente = recente.replace(tzinfo=timezone.utc)
        if recente - maintenant > timedelta(hours=48):
            verdict.update(etat="date_fausse", message=MESSAGE_DATE)
            return verdict
    if fin is not None and aujourd_hui >= fin:
        verdict.update(etat="finie", message=message_finie(fin))
        return verdict
    verdict.update(etat="valable", message="")
    return verdict


# ── fichier licence.json ─────────────────────────────────────────────────────
def dossier_licence():
    """%LOCALAPPDATA%\\MarexGen (repli dev hors Windows)."""
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        return os.path.join(local, "MarexGen")
    return os.path.join(os.path.expanduser("~"), ".cache", "MarexGen")


def chemin_licence():
    return os.path.join(dossier_licence(), "licence.json")


def chemin_date_recente():
    return os.path.join(dossier_licence(), "licence-date.bin")


def _ecrire_atomique(chemin, contenu):
    dossier = os.path.dirname(os.path.abspath(chemin))
    os.makedirs(dossier, exist_ok=True)
    tmp = chemin + ".tmp"
    with open(tmp, "wb") as f:
        f.write(contenu)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, chemin)


def ecrire_licence(texte, chemin=None):
    """Range la licence (atomique). Pas un secret : signature + numéro
    du PC protègent. L'avertissement de fin repart de zéro."""
    _ecrire_atomique(chemin or chemin_licence(), json.dumps(
        {"version": VERSION, "licence": str(texte).strip()}).encode("utf-8"))


def lire_texte_licence(chemin=None):
    """Texte rangé, "" si absent, None si fichier illisible/modifié."""
    try:
        with open(chemin or chemin_licence(), encoding="utf-8") as f:
            donnees = json.load(f)
    except FileNotFoundError:
        return ""
    except (OSError, ValueError):
        return None
    if not isinstance(donnees, dict) or \
            not isinstance(donnees.get("licence"), str):
        return None
    return donnees["licence"]


def verdict_fichier(cle_publique, numero_attendu, chemin=None,
                    aujourd_hui=None, date_recente_vue=None):
    """Verdict de la licence rangée, vérifiée à chaque lecture."""
    texte = lire_texte_licence(chemin)
    if texte == "":
        return {"etat": "absente",
                "message": "Il te faut une licence pour utiliser MarexGen.",
                "type": "", "creation": "", "fin": "", "numero": "",
                "identifiant": ""}
    if texte is None:
        return {"etat": "invalide", "message": MESSAGE_INVALIDE, "type": "",
                "creation": "", "fin": "", "numero": "", "identifiant": ""}
    return analyser_licence(texte, cle_publique, numero_attendu,
                            aujourd_hui, date_recente_vue)


def fin_ou_infini(verdict):
    if verdict.get("type") == TYPE_VIE:
        return date.max
    try:
        return date.fromisoformat(verdict.get("fin") or "")
    except ValueError:
        return date.min


def verifier_remplacement(ancien, nouveau):
    """Nouvelle licence : valable, et finit plus tard que l'ancienne
    (si l'ancienne est lisible). Sinon ErreurLicence, rien n'est écrit."""
    if nouveau.get("etat") != "valable":
        raise ErreurLicence(nouveau.get("message") or MESSAGE_INVALIDE)
    if ancien.get("etat") in ("valable", "finie", "date_fausse") and \
            fin_ou_infini(nouveau) <= fin_ou_infini(ancien):
        raise ErreurLicence(MESSAGE_PLUS_COURTE)


# ── date la plus récente déjà vue (DPAPI côté Go, lue ici) ───────────────────
def lire_date_recente(chemin=None):
    """Datetime protégé par DPAPI (écrit par Go), ou None. Hors Windows
    (dev/tests), le fichier est en clair — même repli que dpapi_autres.go."""
    try:
        with open(chemin or chemin_date_recente(), "rb") as f:
            brut = f.read()
    except OSError:
        return None
    if not brut:
        return None
    if os.name == "nt":
        brut = _dechiffrer_dpapi(brut)
        if brut is None:
            return None
    try:
        # 1re ligne : date retenue. La 2e (saut en attente) ne sert qu'à Go.
        return datetime.fromisoformat(brut.decode("utf-8").split()[0])
    except (ValueError, IndexError):
        return None


def _dechiffrer_dpapi(chiffre):
    """CryptUnprotectData via ctypes (aucune dépendance). None si échec."""
    try:
        import ctypes
        from ctypes import wintypes

        class Blob(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD),
                        ("pbData", ctypes.POINTER(ctypes.c_byte))]

        entree = Blob(len(chiffre),
                      (ctypes.c_byte * len(chiffre)).from_buffer_copy(chiffre))
        sortie = Blob()
        if not ctypes.windll.crypt32.CryptUnprotectData(
                ctypes.byref(entree), None, None, None, None, 0,
                ctypes.byref(sortie)):
            return None
        try:
            return ctypes.string_at(sortie.pbData, sortie.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(sortie.pbData)
    except Exception:
        return None


# ── côté vendeur ─────────────────────────────────────────────────────────────
def dossier_vendeur():
    """%APPDATA%\\MarexGen-Licences (repli dev hors Windows)."""
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        return os.path.join(appdata, "MarexGen-Licences")
    return os.path.join(os.path.expanduser("~"), ".config",
                        "MarexGen-Licences")


def chemin_cle_vendeur():
    return os.path.join(dossier_vendeur(), "cle-licence.enc")


def chemin_registre():
    return os.path.join(dossier_vendeur(), "registre.enc")


def enregistrer_secrets_vendeur(mot_de_passe, graine=None):
    """Mot de passe et clé secrète = secrets connus (masquage partout)."""
    if mot_de_passe and len(mot_de_passe) >= 4:
        enregistrer_secret_connu(mot_de_passe)
    if graine:
        enregistrer_secret_connu(base64.b64encode(bytes(graine)).decode())
        enregistrer_secret_connu(bytes(graine).hex())


def dechiffrer_cle_vendeur(mot_de_passe, chemin=None):
    """Graine Ed25519 du vendeur, ou ErreurLicence (mot de passe faux
    et fichier abîmé : même phrase, aucun détail, aucun secret)."""
    enregistrer_secrets_vendeur(mot_de_passe)
    try:
        with open(chemin or chemin_cle_vendeur(), "rb") as f:
            brut = f.read()
    except OSError:
        raise ErreurLicence(
            "La clé de licence est introuvable sur ce PC.") from None
    try:
        donnees = dechiffrer_coffre(brut, mot_de_passe)
        graine = base64.b64decode(donnees["cle_secrete"], validate=True)
    except Exception:
        raise ErreurLicence(
            "Mot de passe de la clé incorrect, ou clé illisible.") from None
    if len(graine) != 32:
        raise ErreurLicence(
            "Mot de passe de la clé incorrect, ou clé illisible.")
    enregistrer_secrets_vendeur(mot_de_passe, graine)
    return graine


def verifier_cle_vendeur(graine, cle_publique):
    """La secrète doit correspondre à la publique de l'appli, sinon
    refus clair avant toute création."""
    derivee = Ed25519PrivateKey.from_private_bytes(
        bytes(graine)).public_key().public_bytes_raw()
    if not cle_publique or derivee != bytes(cle_publique):
        raise ErreurLicence(MESSAGE_CLE_SECRETE_AUTRE)


def lire_registre(mot_de_passe, chemin=None):
    """Licences données [{id, nom, numero, type, date, fin}], chiffrées
    sur ce PC avec le mot de passe de la clé. Absent = []."""
    try:
        with open(chemin or chemin_registre(), "rb") as f:
            brut = f.read()
    except FileNotFoundError:
        return []
    except OSError:
        raise ErreurLicence("Le registre des licences est illisible.") from None
    try:
        donnees = dechiffrer_coffre(brut, mot_de_passe)
        licences = donnees["licences"]
    except Exception:
        raise ErreurLicence(
            "Mot de passe de la clé incorrect, ou registre illisible.") from None
    return licences if isinstance(licences, list) else []


def ecrire_registre(licences, mot_de_passe, chemin=None):
    _ecrire_atomique(chemin or chemin_registre(), chiffrer_coffre(
        {"version": VERSION, "licences": licences}, mot_de_passe))


def entree_registre(nom, numero, type_licence, texte, cle_publique,
                    aujourd_hui=None):
    """Ligne du registre, relue depuis la licence signée (dates sûres)."""
    verdict = analyser_licence(texte, cle_publique, numero, aujourd_hui)
    return {"id": verdict["identifiant"], "nom": str(nom).strip()[:80],
            "numero": verdict["numero"], "type": type_licence,
            "date": verdict["creation"], "fin": verdict["fin"]}


def debut_renouvellement(entree, aujourd_hui=None):
    """Renouvellement : part de la date de fin si elle n'est pas
    passée, sinon d'aujourd'hui."""
    maintenant_exact = aujourd_hui if isinstance(aujourd_hui, datetime) else None
    aujourd_hui = (aujourd_hui.date() if isinstance(aujourd_hui, datetime)
                   else aujourd_hui or date.today())
    try:
        fin = date.fromisoformat(entree.get("fin") or "")
    except ValueError:
        return aujourd_hui
    return fin if fin > aujourd_hui else aujourd_hui


if __name__ == "__main__":
    # Interdiction dans la fonction : pas de CLI, refus toujours, sans
    # lire ni recopier l'argv (une licence n'y a rien à faire).
    print("La licence se fait dans l'appli MarexGen, pas en ligne de "
          "commande.", file=sys.stderr)
    sys.exit(2)
