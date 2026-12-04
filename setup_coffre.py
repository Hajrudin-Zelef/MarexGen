"""
SETUP COFFRE v2 — SAM Agent
Crée ou met à jour coffre.enc (mot de passe app + clés API chiffrées).

  • Volet 1 : OpenRouter
  • Volet 2 : DeepSeek API (directe)
  • Volet 3 : OpenCode Go (abonnement requis, clé sur la console OpenCode)
  • Un coffre existant n'est JAMAIS écrasé sans confirmation, et une copie coffre.enc.bak est faite avant toute écriture
  • Test optionnel des clés (vérifie la clé et, pour DeepSeek, le solde)
"""
import getpass
import json
import os
import shutil
import sys
import urllib.request
import urllib.error

import agent_chat  # v1 + v2 (lot D) — le setup reste dans le même dossier que l'agent

COFFRE = "coffre.enc"
SAUVEGARDE = COFFRE + ".bak"

# URLs de vérification de clé
DEEPSEEK_BALANCE_URL = "https://api.deepseek.com/user/balance"
OPENROUTER_KEY_URL = "https://openrouter.ai/api/v1/auth/key"
OPENCODE_MODELS_URL = "https://opencode.ai/zen/go/v1/models"


# ───────────────────────── chiffrement (délégué à l'agent : v1 + v2) ─────────────────────────
def gen_key(password: str) -> bytes:
    """Conservé pour compatibilité (anciens scripts) : v1 historique, inchangé."""
    return agent_chat.gen_key(password)


def lire_coffre(mot_de_passe):
    """Lit v1 ET v2 (auto-détection) via l'agent."""
    with open(COFFRE, "rb") as fp:
        return agent_chat.dechiffrer_coffre(fp.read(), mot_de_passe)


def ecrire_coffre(mot_de_passe, data):
    """Écriture sûre en v2 : sauvegarde de l'ancien coffre, écriture dans un
    fichier temporaire, puis remplacement. (v1 lisible partout.)"""
    chiffre = agent_chat.chiffrer_coffre_v2(data, mot_de_passe)
    if os.path.exists(COFFRE):
        shutil.copy2(COFFRE, SAUVEGARDE)
    tmp = COFFRE + ".tmp"
    with open(tmp, "wb") as fp:
        fp.write(chiffre)
    os.replace(tmp, COFFRE)


# ───────────────────────── tests de clés ─────────────────────────
def _get(url, cle, timeout=10):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {cle}", "User-Agent": "sam-agent-setup"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode() or "{}")


def tester_deepseek(cle):
    """Renvoie (ok, message). ok=None si le test n'a pas pu être fait (réseau)."""
    try:
        d = _get(DEEPSEEK_BALANCE_URL, cle)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return False, "clé refusée par DeepSeek"
        return None, f"test impossible (HTTP {e.code})"
    except Exception as e:      # noqa
        return None, f"test impossible ({type(e).__name__})"
    infos = d.get("balance_infos") or []
    if infos:
        morceaux = [f"{i.get('total_balance', '?')} {i.get('currency', '')}".strip() for i in infos]
        solde = ", ".join(morceaux)
    else:
        solde = "solde non communiqué"
    if d.get("is_available") is False:
        return False, f"clé valide mais solde insuffisant ({solde})"
    return True, f"clé valide · solde : {solde}"


def tester_openrouter(cle):
    try:
        d = _get(OPENROUTER_KEY_URL, cle)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return False, "clé refusée par OpenRouter"
        return None, f"test impossible (HTTP {e.code})"
    except Exception as e:      # noqa
        return None, f"test impossible ({type(e).__name__})"
    data = d.get("data") or {}
    reste = data.get("limit_remaining")
    extra = f" · crédit restant : {reste}" if reste is not None else ""
    return True, "clé valide" + extra


# ───────────────────────── saisie ─────────────────────────
def masque(cle):
    return f"****{cle[-4:]}" if cle else "(aucune)"


def avertir_format(cle, fournisseur):
    """Détecte les clés collées dans le mauvais volet (c'était la cause de l'erreur 'User not found')."""
    if not cle:
        return
    if fournisseur == "openrouter" and not cle.startswith("sk-or-"):
        print("  ⚠ Une clé OpenRouter commence normalement par « sk-or-v1- ». Vérifie que ce n'est pas une clé DeepSeek.")
    if fournisseur == "deepseek" and cle.startswith("sk-or-"):
        print("  ⚠ Cette clé ressemble à une clé OpenRouter (« sk-or- »). Une clé DeepSeek est de la forme « sk-xxxxxxxx… ».")


def demander_cle(titre, actuelle, fournisseur, aide):
    print(f"\n── {titre} ──")
    print(f"  {aide}")
    print(f"  Clé actuelle : {masque(actuelle)}")
    invite = "  Nouvelle clé (Entrée = garder l'actuelle) : " if actuelle else "  Clé (Entrée = passer ce volet) : "
    saisie = input(invite).strip().strip('"').strip("'")
    if not saisie:
        return actuelle
    avertir_format(saisie, fournisseur)
    return saisie


def tester_opencode_go(cle):
    """Renvoie (ok, message). ok=None si le test n'a pas pu être fait (réseau)."""
    try:
        d = _get(OPENCODE_MODELS_URL, cle)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return False, "clé refusée par OpenCode Go"
        return None, f"test impossible (HTTP {e.code})"
    except Exception as e:      # noqa
        return None, f"test impossible ({type(e).__name__})"
    modeles = d.get("data") or []
    return True, f"clé acceptée · {len(modeles)} modèle(s) annoncé(s)"
def proposer_tests(data):
    rep = input("\nTester les clés maintenant ? (o/N) : ").strip().lower()
    if rep not in ("o", "oui", "y", "yes"):
        return
    if data.get("openrouter_api_key"):
        ok, msg = tester_openrouter(data["openrouter_api_key"])
        print(f"  OpenRouter : {'✓' if ok else '✗' if ok is False else '?'} {msg}")
    if data.get("deepseek_api_key"):
        ok, msg = tester_deepseek(data["deepseek_api_key"])
        print(f"  DeepSeek   : {'✓' if ok else '✗' if ok is False else '?'} {msg}")
    if data.get("opencode_go_api_key"):
        ok, msg = tester_opencode_go(data["opencode_go_api_key"])
        print(f"  OpenCodeGo : {'✓' if ok else '✗' if ok is False else '?'} {msg}")


def normaliser(data):
    """Garde le champ historique 'api_key' pour rester compatible avec l'ancienne version de l'agent."""
    data["api_key"] = data.get("openrouter_api_key") or data.get("deepseek_api_key") or ""
    return data


# ───────────────────────── scénarios ─────────────────────────
def creer():
    print("\n=== Création du coffre ===")
    pwd = getpass.getpass("Mot de passe coffre : ")
    if not pwd:
        print("Le mot de passe du coffre ne peut pas être vide.")
        return 1
    if pwd != getpass.getpass("Confirmer : "):
        print("Mots de passe différents.")
        return 1

    app = getpass.getpass("Mot de passe app : ")
    if not app:
        print("Le mot de passe app ne peut pas être vide.")
        return 1
    if app != getpass.getpass("Confirmer : "):
        print("Mots de passe différents.")
        return 1

    data = {"app_password": app}
    data["openrouter_api_key"] = demander_cle(
        "Volet 1 : OpenRouter", "", "openrouter", "Clé sur https://openrouter.ai/keys  (forme : sk-or-v1-…)")
    data["deepseek_api_key"] = demander_cle(
        "Volet 2 : DeepSeek API (directe)", "", "deepseek", "Clé sur https://platform.deepseek.com  (forme : sk-…)")
    data["opencode_go_api_key"] = demander_cle(
        "Volet 3 : OpenCode Go", "", "opencode_go", "Clé sur la console OpenCode (abonnement Go requis)")

    if not data["openrouter_api_key"] and not data["deepseek_api_key"] and not data["opencode_go_api_key"]:
        print("\nAucune clé saisie : le coffre ne servirait à rien. Annulé.")
        return 1

    proposer_tests(data)
    ecrire_coffre(pwd, normaliser(data))
    print("\n✓ Coffre créé.")
    return 0


def modifier():
    pwd = getpass.getpass("Mot de passe coffre : ")
    try:
        data = lire_coffre(pwd)
    except Exception:
        print("✗ Mot de passe coffre incorrect. Rien n'a été modifié.")
        return 1

    # anciens coffres : une seule clé 'api_key' -> on la range dans le bon volet
    ancienne = data.get("api_key", "")
    if ancienne and not data.get("openrouter_api_key") and not data.get("deepseek_api_key"):
        if ancienne.startswith("sk-or-"):
            data["openrouter_api_key"] = ancienne
        else:
            data["deepseek_api_key"] = ancienne
            print(f"\n(Ton ancienne clé {masque(ancienne)} ne ressemble pas à une clé OpenRouter : rangée dans le volet DeepSeek.)")

    print("\n=== Modification du coffre (Entrée = ne rien changer) ===")
    nouveau_app = getpass.getpass("Nouveau mot de passe app (Entrée = garder) : ")
    if nouveau_app:
        if nouveau_app != getpass.getpass("Confirmer : "):
            print("Mots de passe différents. Annulé.")
            return 1
        data["app_password"] = nouveau_app

    data["openrouter_api_key"] = demander_cle(
        "Volet 1 : OpenRouter", data.get("openrouter_api_key", ""), "openrouter",
        "Clé sur https://openrouter.ai/keys  (forme : sk-or-v1-…)")
    data["deepseek_api_key"] = demander_cle(
        "Volet 2 : DeepSeek API (directe)", data.get("deepseek_api_key", ""), "deepseek",
        "Clé sur https://platform.deepseek.com  (forme : sk-…)")
    data["opencode_go_api_key"] = demander_cle(
        "Volet 3 : OpenCode Go", data.get("opencode_go_api_key", ""), "opencode_go",
        "Clé sur la console OpenCode (abonnement Go requis)")

    proposer_tests(data)
    ecrire_coffre(pwd, normaliser(data))
    print(f"\n✓ Coffre mis à jour. (copie de l'ancien : {SAUVEGARDE})")
    return 0


def recreer():
    print("\n⚠ Recréer efface le coffre actuel (mot de passe app + clés).")
    print(f"  Une copie sera gardée dans {SAUVEGARDE}.")
    if input("  Tape OUI pour continuer : ").strip() != "OUI":
        print("Annulé.")
        return 1
    shutil.copy2(COFFRE, SAUVEGARDE)
    return creer()


def main():
    print("═══ SETUP COFFRE — SAM Agent ═══")
    if not os.path.exists(COFFRE):
        return creer()

    print(f"Un coffre existe déjà ({os.path.abspath(COFFRE)}).")
    print("  1) Modifier / ajouter des clés (garde le même mot de passe coffre)")
    print("  2) Recréer entièrement (efface l'actuel)")
    print("  3) Quitter")
    choix = input("Choix [1] : ").strip() or "1"
    if choix == "1":
        return modifier()
    if choix == "2":
        return recreer()
    print("Rien modifié.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
