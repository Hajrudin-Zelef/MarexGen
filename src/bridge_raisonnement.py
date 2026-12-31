"""Lot 14m : raisonnement par modèle (DeepSeek, OpenRouter, OpenCode Go).

Le réglage est une carte ``{"Fournisseur|label": true/false}`` dans les
paramètres. Sans entrée, le raisonnement est coupé : répondre vite est la
règle, réfléchir se demande avec le bouton. L'ordre part toujours, sinon le
modèle déciderait seul malgré un bouton éteint. Le catalogue OpenRouter
est lu en arrière-plan (GET /api/v1/models sans clé ni donnée utilisateur),
gardé 24 h dans un cache atomique de 20 Mo au plus, et ne bloque jamais le
démarrage ni une réponse.
"""

import json
import os
import threading
import time
import urllib.request

MODELE_URL = "https://openrouter.ai/api/v1/models"
DELAI_MAX = 10.0
TAILLE_MAX = 20 * 1024 * 1024
DUREE_CACHE = 24 * 3600
FICHIER_CACHE = "raisonnement-openrouter.json"

ETAT_REGLABLE = "reglable"
ETAT_TOUJOURS = "toujours"
ETAT_AUCUN = "aucun"
ETAT_INCONNU = "inconnu"


def cle_modele(slot):
    return f"{getattr(slot, 'fournisseur', '')}|{getattr(slot, 'label', '')}"


def analyser_reponse(octets):
    """Réponse GET /api/v1/models → {id: {mandatory, default_enabled} | None}.

    None si trop grosse, non UTF-8, JSON invalide ou forme inhabituelle :
    jamais d'exception vers l'appelant."""
    if not isinstance(octets, (bytes, bytearray)) or len(octets) > TAILLE_MAX:
        return None
    try:
        donnees = json.loads(bytes(octets).decode("utf-8"))
    except Exception:
        return None
    if not isinstance(donnees, dict):
        return None
    liste = donnees.get("data")
    if not isinstance(liste, list):
        return None
    catalogue = {}
    for modele in liste:
        if not isinstance(modele, dict):
            continue
        identifiant = modele.get("id")
        if not isinstance(identifiant, str) or not identifiant:
            continue
        raisonnement = modele.get("reasoning")
        if isinstance(raisonnement, dict):
            catalogue[identifiant] = {
                "mandatory": bool(raisonnement.get("mandatory", False)),
                "default_enabled": bool(raisonnement.get("default_enabled", False)),
            }
        else:
            catalogue[identifiant] = None
    return catalogue


def lire_cache(dossier, maintenant=None, duree=DUREE_CACHE):
    """Catalogue en cache s'il est lisible, même périmé (> 24 h) : hors
    ligne, l'ancienne copie garde les réglages de raisonnement de
    l'utilisateur au lieu de les réactiver sans le dire. La fraîcheur se
    teste à part (cache_frais) pour lancer la mise à jour en fond.
    Copie abîmée ou absente : None."""
    chemin = os.path.join(dossier, FICHIER_CACHE)
    maintenant = time.time() if maintenant is None else float(maintenant)
    try:
        if os.path.getsize(chemin) > TAILLE_MAX:
            return None
        with open(chemin, "r", encoding="utf-8") as f:
            donnees = json.load(f)
        if not isinstance(donnees, dict):
            return None
        horodatage = donnees.get("timestamp")
        modeles = donnees.get("modeles")
        if isinstance(horodatage, bool) or not isinstance(horodatage, (int, float)):
            return None
        age = maintenant - float(horodatage)
        if age < 0:
            return None
        if not isinstance(modeles, dict):
            return None
        propre = {}
        for identifiant, info in modeles.items():
            if not isinstance(identifiant, str) or not identifiant:
                continue
            if isinstance(info, dict):
                propre[identifiant] = {
                    "mandatory": bool(info.get("mandatory", False)),
                    "default_enabled": bool(info.get("default_enabled", False)),
                }
            else:
                propre[identifiant] = None
        return propre
    except Exception:
        return None



def cache_frais(dossier, maintenant=None, duree=DUREE_CACHE):
    """Vrai si la copie en cache a moins de ``duree`` (24 h)."""
    chemin = os.path.join(dossier, FICHIER_CACHE)
    maintenant = time.time() if maintenant is None else float(maintenant)
    try:
        with open(chemin, "r", encoding="utf-8") as f:
            donnees = json.load(f)
        horodatage = donnees.get("timestamp") if isinstance(donnees, dict) else None
        if isinstance(horodatage, bool) or not isinstance(horodatage, (int, float)):
            return False
        age = maintenant - float(horodatage)
        return 0 <= age < duree
    except Exception:
        return False


def ecrire_cache(dossier, catalogue, maintenant=None):
    """Écriture atomique (.tmp + os.replace) ; False si disque en échec."""
    try:
        os.makedirs(dossier, exist_ok=True)
        cible = os.path.join(dossier, FICHIER_CACHE)
        tmp = f"{cible}.{os.getpid()}.{threading.get_ident()}.tmp"
        charge = {
            "timestamp": time.time() if maintenant is None else float(maintenant),
            "modeles": catalogue,
        }
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(charge, f, ensure_ascii=False, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, cible)
        return True
    except Exception:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        return False


def telecharger_catalogue(url=MODELE_URL, timeout=DELAI_MAX, max_octets=TAILLE_MAX,
                          ouvreur=None):
    """GET public sans clé ni donnée utilisateur ; None si réseau/format KO."""
    ouvreur = ouvreur or urllib.request.urlopen
    requete = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "MarexGen/1.0 (catalogue raisonnement)",
    })
    reponse = None
    try:
        reponse = ouvreur(requete, timeout=timeout)
        octets = reponse.read(int(max_octets) + 1)
        if len(octets) > max_octets:
            return None
        return analyser_reponse(octets)
    except Exception:
        return None
    finally:
        if reponse is not None:
            try:
                reponse.close()
            except Exception:
                pass


def rafraichir_catalogue(dossier, url=MODELE_URL, timeout=DELAI_MAX,
                         max_octets=TAILLE_MAX, ouvreur=None, maintenant=None):
    """Télécharge puis remplace le cache si le catalogue est valide."""
    catalogue = telecharger_catalogue(url=url, timeout=timeout,
                                      max_octets=max_octets, ouvreur=ouvreur)
    if catalogue is None:
        return None
    ecrire_cache(dossier, catalogue, maintenant=maintenant)
    return catalogue


def lancer_rafraichissement(dossier, sur_maj=None, url=MODELE_URL,
                            timeout=DELAI_MAX, max_octets=TAILLE_MAX,
                            ouvreur=None):
    """Lecture en arrière-plan : jamais attendue par le démarrage ou une réponse."""
    def travail():
        try:
            catalogue = rafraichir_catalogue(dossier, url=url, timeout=timeout,
                                             max_octets=max_octets, ouvreur=ouvreur)
            if catalogue is not None and sur_maj is not None:
                sur_maj(catalogue)
        except Exception:
            pass
    fil = threading.Thread(target=travail, daemon=True, name="pont-raisonnement")
    fil.start()
    return fil


def raisonnement_modele(slot, catalogue=None):
    """{etat: reglable|toujours|aucun|inconnu, defaut: bool} pour un slot."""
    fournisseur = getattr(slot, "fournisseur", "")
    label = getattr(slot, "label", "")
    if fournisseur == "DeepSeek":
        return {"etat": ETAT_REGLABLE, "defaut": False}
    if fournisseur == "OpenCodeGo":
        import bridge_alias
        return {"etat": ETAT_REGLABLE if bridge_alias.niveaux(slot) else ETAT_INCONNU,
                "defaut": False}
    if fournisseur == "OpenRouter":
        if catalogue is None or label not in catalogue:
            return {"etat": ETAT_INCONNU, "defaut": False}
        info = catalogue.get(label)
        if not isinstance(info, dict):
            return {"etat": ETAT_AUCUN, "defaut": False}
        if info.get("mandatory"):
            return {"etat": ETAT_TOUJOURS, "defaut": True}
        return {"etat": ETAT_REGLABLE, "defaut": False}
    return {"etat": ETAT_INCONNU, "defaut": False}


def extra_body_raisonnement(slot, valeur, catalogue=None):
    """Champ extra_body à ajouter, ou None (rien envoyé)."""
    if not isinstance(valeur, bool):
        return None
    fournisseur = getattr(slot, "fournisseur", "")
    if fournisseur == "DeepSeek":
        return {"thinking": {"type": "enabled" if valeur else "disabled"}}
    if fournisseur == "OpenRouter":
        capacite = raisonnement_modele(slot, catalogue)
        if capacite["etat"] == ETAT_TOUJOURS:
            return {"reasoning": {"enabled": True}} if valeur else None
        if capacite["etat"] == ETAT_REGLABLE:
            if valeur:
                return {"reasoning": {"enabled": True}}
            return {"reasoning": {"effort": "none"}}
        return None
    return None


def appliquer_extra_body(params, slot, reglages, catalogue=None):
    """Copie params et complète extra_body sans écraser l'existant."""
    p = dict(params or {})
    valeur = reglages.get(cle_modele(slot)) if isinstance(reglages, dict) else None
    extra = extra_body_raisonnement(slot, valeur is True, catalogue)
    if not extra:
        return p
    base = p.get("extra_body")
    if not isinstance(base, dict):
        base = {}
    else:
        base = dict(base)
    for nom, valeur in extra.items():
        if isinstance(valeur, dict) and isinstance(base.get(nom), dict):
            fusion = dict(base[nom])
            fusion.update(valeur)
            base[nom] = fusion
        else:
            base[nom] = dict(valeur) if isinstance(valeur, dict) else valeur
    p["extra_body"] = base
    return p
