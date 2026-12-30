"""Lot 11h : détection et masquage de secrets, hachage Godmode.

Choix anti-faux-positifs : une chaîne hex/base64 isolée (≥ 32 caractères)
n'est retenue que si son entropie de Shannon est élevée ET qu'elle mélange
chiffres et lettres (majuscules et minuscules pour le base64). Un SHA de
commit (40 hex, entropie ~3,7 bits/car. en pratique, souvent sans mélange
complet) et un UUID (tirets, segments courts) ne sont donc pas bloqués ;
une clé aléatoire base64 de 40+ caractères (entropie > 4,5) l'est.
Les formats connus (sk-…, ghp_…, JWT, PRIVATE KEY…) sont toujours retenus.
"""
import hashlib
import hmac
import math
import os
import re
import secrets as _secrets
from collections import Counter

_MOTIFS = [
    ("cle_openai", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{16,}")),
    ("cle_openrouter", re.compile(r"\bsk-or-v1-[A-Za-z0-9]{16,}")),
    ("cle_anthropic", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{16,}")),
    ("jeton_github", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}")),
    ("jeton_github", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}")),
    ("cle_aws", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("cle_google", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}")),
    ("jeton_slack", re.compile(r"\bxox[abp]-[A-Za-z0-9-]{10,}")),
    ("jeton_gitlab", re.compile(r"\bglpat-[A-Za-z0-9_-]{16,}")),
    ("bearer", re.compile(r"\bBearer\s+([A-Za-z0-9._~+/-]{12,}=*)")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("cle_privee", re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
        re.DOTALL)),
    ("affectation", re.compile(
        r"(?i)\b(?:password|passwd|pwd|mot de passe|mdp|token|api[_ -]?key|"
        r"secret|clé)\b\s*[:=]\s*['\"]?([^\s'\"]{4,})")),
]
_CHAINE_LONGUE = re.compile(r"\b[A-Za-z0-9+/=_-]{32,}\b")


def _entropie(texte):
    n = len(texte)
    return -sum((c / n) * math.log2(c / n) for c in Counter(texte).values())


def _haute_entropie(chaine):
    if not (any(c.isdigit() for c in chaine) and any(c.isalpha() for c in chaine)):
        return False
    hexad = all(c in "0123456789abcdefABCDEF" for c in chaine)
    if hexad:
        # SHA de commit 40 hex : entropie max 4 bits/car., en pratique ~3,7.
        return len(chaine) >= 48 and _entropie(chaine) > 3.8
    if not (any(c.islower() for c in chaine) and any(c.isupper() for c in chaine)):
        return False
    return _entropie(chaine) > 4.5


def detecter_secrets(texte):
    """[(type, debut, fin)] triés, sans chevauchement."""
    if not texte:
        return []
    trouves = []
    for type_secret, motif in _MOTIFS:
        for m in motif.finditer(texte):
            debut, fin = (m.span(1) if m.groups() else m.span())
            trouves.append((type_secret, debut, fin))
    for m in _CHAINE_LONGUE.finditer(texte):
        if _haute_entropie(m.group()):
            trouves.append(("chaine_entropie", m.start(), m.end()))
    trouves.sort(key=lambda t: (t[1], -(t[2] - t[1])))
    retenus, fin_max = [], -1
    for t in trouves:
        if t[1] >= fin_max:
            retenus.append(t)
            fin_max = t[2]
    return retenus


def masquer(texte):
    if not texte or not isinstance(texte, str):
        return texte
    for connu in SECRETS_CONNUS:
        if connu in texte:
            texte = texte.replace(connu, f"{connu[:4]}…{connu[-4:]}")
    secrets_trouves = detecter_secrets(texte)
    if not secrets_trouves:
        return texte
    morceaux, pos = [], 0
    for _type, debut, fin in secrets_trouves:
        morceaux.append(texte[pos:debut])
        valeur = texte[debut:fin]
        morceaux.append(
            f"{valeur[:4]}…{valeur[-4:]}" if len(valeur) >= 12 else "••••")
        pos = fin
    morceaux.append(texte[pos:])
    return "".join(morceaux)


def masquer_profond(valeur):
    """Masque récursivement les chaînes d'un dict/list (sessions, événements)."""
    if isinstance(valeur, str):
        return masquer(valeur)
    if isinstance(valeur, dict):
        return {k: masquer_profond(v) for k, v in valeur.items()}
    if isinstance(valeur, list):
        return [masquer_profond(v) for v in valeur]
    return valeur


# ── Godmode : hachage scrypt ─────────────────────────────────────────────────
def hacher_mot_de_passe(mot_de_passe):
    sel = _secrets.token_bytes(16)
    empreinte = hashlib.scrypt(mot_de_passe.encode(), salt=sel,
                               n=2 ** 14, r=8, p=1, dklen=32)
    return {"sel": sel.hex(), "empreinte": empreinte.hex(),
            "n": 2 ** 14, "r": 8, "p": 1}


def verifier_mot_de_passe(mot_de_passe, enregistre):
    try:
        sel = bytes.fromhex(enregistre["sel"])
        attendu = bytes.fromhex(enregistre["empreinte"])
        calcule = hashlib.scrypt(
            mot_de_passe.encode(), salt=sel, n=enregistre.get("n", 2 ** 14),
            r=enregistre.get("r", 8), p=enregistre.get("p", 1),
            dklen=len(attendu))
    except Exception:
        return False
    return hmac.compare_digest(calcule, attendu)


FICHIERS_PROTEGES = ("coffre.enc", "securite.json", "prompt_systeme.txt", ".env",
                     "marexgen_nws_cle", "secrets/nws.cle", "secrets\\nws.cle",
                     "secrets/", "secrets\\", "marexgen_cle_", "printenv", "get-childitem env:",
                     # Lot 18-2 F : SAM ne lit, n'envoie et ne modifie
                     # jamais les images de signature et de cachet (dossier
                     # des données et commandes de la page dédiée). Signer
                     # un document passe par "_signature"/"_cachet" dans
                     # documents.py creer, avec carte d'accord obligatoire
                     # (bridge_autorisations), sans toucher aux images.
                     "signature-cachet", "signature.png", "cachet.png",
                     "media/signature", "media\\signature",
                     "media/cachet", "media\\cachet",
                     # Lot 18-2 G : la miniature d'un document signé
                     # contient l'image de la signature (écran seulement),
                     # et la preuve d'accord de suppression ne se fabrique
                     # pas : seul le pont l'écrit après la carte.
                     "document-miniature", "document_miniature",
                     "accord-suppression", "accord-articles",
                     # Lot 19-5 : preuve d'accord « page valider »
                     # (payer/envoyer/supprimer sur une page) : seul le
                     # pont l'écrit après la carte, le service la
                     # consomme une fois.
                     "accord-page-valider",
                     # Lot 18-3 A : même règle pour la preuve d'accord
                     # de modification d'un fichier (carte Modifier).
                     "accord-modification", "propositions-fichiers",
                     # Lot 18-4 A : jeton ntfy chiffré, réglages d'alertes,
                     # preuves d'accord des cartes agenda et magasin
                     # agenda — SAM propose par carte, il ne touche pas
                     # ces fichiers (lire l'agenda passe par agenda.py).
                     "ntfy-jeton", "agenda/alertes", "agenda\\alertes",
                     "accords-agenda", "agenda.json",
                     "agenda-faits",
                     # Lot 18-3 B : programme Filee choisi par l'utilisateur
                     # (« convertir » le lance sans carte), preuve de fin.
                     "filee_confirme", "filee_dossier", "visible-fin-",
                     # Lot 18-1 B : SAM ne modifie pas les modèles de
                     # documents, même en Godmode — commandes de
                     # l'éditeur, import/export de thème et fichiers
                     # des modèles (registre, brouillon, anciens
                     # modeles/<type>.json, thème global). Créer un
                     # document reste possible : il prend le modèle
                     # utilisé sans le toucher.
                     # Noms exacts : un fichier « modeles-devis.docx » ou une
                     # variable « modeles_x » ne doivent pas être bloqués.
                     "modeles-lire", "modeles_lire",
                     "modeles-apercu", "modeles_apercu",
                     "modeles-essai", "modeles_essai",
                     "modeles-brouillon", "modeles_brouillon",
                     "modeles-valider", "modeles_valider",
                     "modeles-dupliquer", "modeles_dupliquer",
                     "modeles-renommer", "modeles_renommer",
                     "modeles-utiliser", "modeles_utiliser",
                     "modeles-retablir", "modeles_retablir",
                     "modeles-supprimer", "modeles_supprimer",
                     "modeles-exporter", "modeles_exporter",
                     "modeles-importer", "modeles_importer",
                     "modeles-logo-choisir", "modeles_logo_choisir",
                     "importer-theme", "importer_theme",
                     "exporter-theme", "exporter_theme",
                     "documents/modeles", "documents\\modeles",
                     "brouillon-editeur",
                     # Lot 18-5 B : SAM lit les contrats
                     # (contrats-lecture) mais ne marque jamais payé,
                     # faite, reportée, renouvelé ou résilié, même en
                     # Godmode : commandes d'action et magasin vivant
                     # protégés, documents.py exige aussi la preuve
                     # de l'appli.
                     "contrats-action", "contrats_action",
                     "contrats-preparer", "contrats_preparer",
                     "contrats-devis-depassement",
                     "contrats_devis_depassement",
                     "suivi-contrats", "suivi_contrats",
                     # Lot 18-9 : prix fournisseurs. SAM cherche, lit,
                     # calcule et note via prix.py, mais ne règle pas
                     # les fournisseurs et ne touche pas les fichiers
                     # des données prix/ à la main (fournisseurs,
                     # historique, taux de change gardé) : commande
                     # d'écriture des réglages et chemins des magasins
                     # protégés, comme suivi-contrats. « prix.py »
                     # n'est pas visé : l'appel légitime à l'outil
                     # passe. Pas de motif « oublier » : le mot seul
                     # est trop générique (mémoire) ; le refus dur
                     # vient de la clé de l'appli exigée par prix.py,
                     # et le verdict écriture ouvre le volet.
                     "fournisseurs-ecrire", "fournisseurs_ecrire",
                     "prix/fournisseurs", "prix\\fournisseurs",
                     "prix/historique", "prix\\historique",
                     "prix/taux", "prix\\taux",
                     # Lot 19-1 : activation d'un autre PC. SAM ne peut
                     # ni créer ni lire une activation, même en Godmode :
                     # commandes du pont réservées à l'appli, module et
                     # fichier .marexgen protégés, comme le coffre.
                     "activation_creer", "premier_lancement",
                     "activation.py", ".marexgen",
                     "creer_activation", "lire_activation",
                     "import activation", "from activation",
                     # Lot 19-2 : outils externes. SAM ne lance jamais
                     # MarexGen-Tools et n'écrit jamais l'état partagé,
                     # même en Godmode : fichier et programme protégés,
                     # toutes variantes d'écriture. Lire l'état passe
                     # par outils.py etat (lecture seule), sans nommer
                     # le fichier.
                     "outils.json", "marexgen-tools", "marexgen_tools",
                     "marexgen tools", "marexgentools",
                     # Lot 19-3 : licence. SAM ne peut ni lire la clé
                     # secrète, ni créer, modifier ou supprimer une
                     # licence, ni ouvrir « Donner une licence », même
                     # en Godmode : fichiers, dossier vendeur, script,
                     # module et commandes du pont protégés, comme le
                     # coffre. « licence.json » vise le fichier de
                     # l'appli ; la page « Licences des programmes »
                     # de Tools n'a pas de fichier de ce nom.
                     "cle-licence.enc", "licence.json",
                     "cle_publique.txt", "marexgen-licences",
                     "marexgen_licences", "creer-cle-licence",
                     "creer_cle_licence", "registre.enc",
                     "licence_vendeur",
                     "import licence", "from licence",
                     "licence.py", "creer_licence", "ecrire_licence",
                     "dechiffrer_cle_vendeur", "mgx1-",
                     # Lot 19-6 : choix d'installation et modules. SAM
                     # ne lit ni n'écrit le fichier de choix, n'allume
                     # ni n'éteint un module, même en Godmode : c'est
                     # le clic de l'utilisateur dans Paramètres >
                     # Modules. Le pont lit le fichier lui-même
                     # (src/modules.py), jamais par du code de SAM.
                     "choix-installation", "choix_installation",
                     "applis_a_installer",
                     # Lot 19-4 : mises à jour. SAM ne peut ni publier,
                     # ni signer, ni lancer ou fabriquer une mise à
                     # jour, ni modifier la version ou l'état, même en
                     # Godmode : script de publication, fichiers signés,
                     # installateurs, état, ancienne version gardée et
                     # préfixe de signature protégés, comme la licence
                     # (la clé secrète l'est déjà ci-dessus). Noms de
                     # fichiers et de commandes seulement : la phrase
                     # « mise à jour » (devis, rapports) n'est jamais
                     # visée ; le fichier VERSION l'est par _RE_MAJ.
                     "publier.ps1", "scripts/publier", "scripts\\publier",
                     "mise-a-jour.json", "mise-a-jour.sig",
                     "mise_a_jour.json", "mise_a_jour.sig",
                     "mise-a-jour-etat", "etat-mise-a-jour",
                     "mise_a_jour_etat", "etat_mise_a_jour",
                     "marexgen-mise-a-jour", "marexgen_mise_a_jour",
                     "marexgen-installation", "marexgen_installation",
                     "marexgen-maj-v1", "marexgen_maj_v1",
                     "signer-mise-a-jour", "signer_mise_a_jour",
                     "publier-mise-a-jour", "publier_mise_a_jour",
                     # Option interne de l'ancien exe qui applique la
                     # mise à jour, marqueur de santé, dossier provisoire
                     # et empreinte des composants lourds.
                     "appliquer-maj", "appliquer_maj", "reprendre-maj",
                     "maj-saine",
                     ".tmp-maj", "composants-lourds")
# Lot 19-4 : formes que les noms exacts ci-dessus ne couvrent pas. Toujours
# un fichier ou une commande de MarexGen : une colonne « Version » dans un
# tableau, ou l'adresse d'une page web « /mise-a-jour/ », doivent passer.
_RE_MAJ = re.compile(
    r"mise[-_]a[-_]jour(?:[-_][\w-]+)?\.(?:json|sig|exe|ps1|tmp|part)\b"
    r"|marexgen[^\n'\"]{0,80}[/\\]+version(?:[-_]precedente)?(?![\w.-])"
    r"|\bgh\s+release\s+(?:create|upload|edit|delete)\b"
    r"|(?:open|path|copy|move|remove|unlink)\(\s*r?['\"]version['\"]"
    r"|\bset-content\s+(?:-path\s+)?['\"]?version\b(?![.\w-])"
    r"|(?:applique|reprendre)r?[-_]maj\b",
    re.IGNORECASE)
# Valeurs exactes de secrets connus (clé de recherche web, lot 13).
SECRETS_CONNUS = []


def enregistrer_secret_connu(valeur):
    if valeur and valeur not in SECRETS_CONNUS:
        SECRETS_CONNUS.append(valeur)


def code_touche_fichier_protege(code):
    bas = code.lower()
    if any(nom in bas for nom in FICHIERS_PROTEGES):
        return True
    if _RE_MAJ.search(bas):
        return True
    if re.search(r"os\.environ\s*(?:\)|$|\n|;)", bas) or "dict(os.environ" in bas \
            or "os.environ.items" in bas or re.search(r"(?m)^\s*set\s*$", bas):
        return True
    return bool(re.search(r"[\w./\\-]+\.(?:key|pem)\b", bas))
