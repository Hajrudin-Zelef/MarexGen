"""Lot 14j-2 : outil unique de SAM pour lire et créer des fichiers locaux.

    python fichiers.py lire "<chemin>" [--debut N]
    python fichiers.py creer "<nom>" [--dossier "<dossier>"]

- lire : 5 500 caractères au plus par appel ; s'il en reste, dernière ligne
  « Suite : --debut N (sur TOTAL) ». Texte/code (UTF-8, UTF-16 avec BOM, Windows-1252),
  PDF (pypdf via corpus.lire_pdf, pages numérotées, pages scannées signalées,
  PDF protégé signalé), Word .docx (corpus.lire_docx). Jamais de traceback.
- creer : contenu lu sur stdin ; dossier par défaut <données>/fichiers/ ;
  n'écrase jamais (nom (2), (3)…) ; CSV en UTF-8 BOM avec « ; » ; PDF via
  src/pdf.py (processus séparé sans console), repli .md + note si PDF
  impossible. Sortie : une seule ligne JSON {"chemin", "taille"} ou
  {"erreur"}.
"""

import argparse
import csv
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

RACINE = os.path.dirname(os.path.abspath(__file__))
# Sous agent_chat.MAX_SORTIE_MODELE (6 000) : au-delà, Open Interpreter ne montre
# au modèle que la FIN de la sortie, le début du morceau serait perdu.
MORCEAU = 5500
TAILLE_MAX = 50 * 1024 * 1024
MAX_FICHIERS_CARTE = 10
CREATE_NO_WINDOW = 0x08000000

EXT_TEXTE = {
    "txt", "md", "markdown", "csv", "tsv", "json", "xml", "yaml", "yml", "py",
    "js", "ts", "tsx", "jsx", "css", "html", "htm", "svg", "go", "rs", "c",
    "h", "cpp", "hpp", "hh", "java", "kt", "rb", "php", "sh", "bash", "zsh",
    "ps1", "bat", "cmd", "log", "ini", "cfg", "conf", "toml", "sql", "patch",
    "diff", "tex", "rst", "vue", "svelte",
}
EXT_CREATION = EXT_TEXTE | {"pdf"}
EXT_IMAGES = {"png", "jpg", "jpeg", "webp", "gif", "bmp"}
EXT_LISTES_LECTURE = {"m3u", "m3u8", "pls", "xspf", "asx", "wpl", "cue"}
EXT_EXECUTABLES = {
    "exe", "msi", "bat", "cmd", "ps1", "vbs", "js", "lnk", "scr", "reg", "com",
    "cpl", "hta", "jar", "msp", "pif", "vbe", "jse", "ws", "wsf", "wsh", "msc",
    "chm", "url", "scf", "inf", "appref-ms", "application", "msix", "appx", "psm1",
}
RESERVES = {"CON", "PRN", "AUX", "NUL", "CLOCK$"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}


class Erreur(Exception):
    """Erreur courte en français (jamais de traceback vers SAM)."""


# ── chemins / protections (mêmes règles que win/fichiers) ───────────────────
def _base(chemin):
    morceaux = re.split(r"[\\/]", chemin.rstrip("\\/"))
    return morceaux[-1] if morceaux else ""


def _segments(chemin):
    return [s for s in re.split(r"[\\/]+", chemin.lower()) if s]


def est_protege(chemin):
    """Règles de win/fichiers : .env seulement comme nom, .key/.pem bloqués,
    commandes (printenv, get-childitem env:) ignorées, secrets bloqués,
    « facture.envoi.pdf » reste lisible."""
    if not chemin:
        return False
    # Windows ignore les points et espaces de fin : « coffre.enc. » ouvre coffre.enc.
    base = _base(chemin).lower().rstrip(". ")
    if base in (".env",) or base.startswith(".env."):
        return True
    ext = os.path.splitext(base.rstrip(". "))[1].lower()
    if ext in (".key", ".pem"):
        return True
    if base in ("coffre.enc", "securite.json", "prompt_systeme.txt", "marexgen_nws_cle"):
        return True
    if base.startswith("marexgen_cle_"):
        return True
    if "secrets" in _segments(chemin):
        return True
    return False


def _reserve(base):
    nom = base.rstrip(". ").upper()
    if "." in nom:
        nom = nom.split(".", 1)[0]
    return nom in RESERVES


def est_liste_lecture(nom):
    """Listes de lecture refusées partout (elles peuvent ouvrir des adresses)."""
    base = _base(nom).lower().rstrip(". ")
    ext = os.path.splitext(base)[1].lstrip(".")
    return ext in EXT_LISTES_LECTURE


def verifier_chemin_brut(chemin):
    """Tous les refus SANS aucun accès disque. Réseau (\\ ou //) d'abord."""
    if chemin is None or str(chemin).strip() == "":
        raise Erreur("chemin vide")
    chemin = str(chemin)
    if "\x00" in chemin:
        raise Erreur("chemin invalide")
    if chemin.startswith("\\\\") or chemin.startswith("//"):
        raise Erreur("chemin réseau refusé")
    if chemin.startswith("\\\\?\\") or chemin.startswith("\\\\.\\"):
        raise Erreur("chemin de périphérique refusé")
    for i, c in enumerate(chemin):
        if c == ":":
            if i == 1 and chemin[0].isalpha():
                continue
            raise Erreur("flux de fichier refusé")
    if chemin in ("/dev", "/proc") or chemin.startswith("/dev/") or chemin.startswith("/proc/"):
        raise Erreur("périphérique refusé")
    base = _base(chemin)
    if base and _reserve(base):
        raise Erreur("périphérique réservé refusé")
    if est_liste_lecture(chemin):
        raise Erreur("liste de lecture refusée")
    if est_protege(chemin):
        raise Erreur("fichier protégé refusé")
    return chemin


def _reel(chemin):
    """realpath ; un lecteur réseau à lettre (Z:) est accepté (règle 14j-1)
    alors que Windows le résout en \\\\serveur\\partage."""
    reel = os.path.realpath(chemin)
    lecteur = os.path.splitdrive(chemin)[0]
    if reel.startswith("\\\\") and len(lecteur) == 2 \
            and os.path.realpath(lecteur + "\\").startswith("\\\\"):
        return chemin
    return reel


def _resoudre_et_verifier(chemin):
    verifier_chemin_brut(chemin)
    propre = os.path.abspath(os.path.expanduser(chemin))
    verifier_chemin_brut(propre)
    if os.path.lexists(propre):
        reel = _reel(propre)
        verifier_chemin_brut(reel)
        return reel
    # Chemin absent : vérifier le parent résolu pour les liens.
    parent = os.path.dirname(propre) or "."
    if os.path.exists(parent):
        reel_parent = _reel(parent)
        verifier_chemin_brut(reel_parent)
        return os.path.join(reel_parent, os.path.basename(propre))
    return propre


def _dossier_donnees():
    base = os.environ.get("MAREXGEN_APP", "").strip() or os.environ.get("MAREXGEN_DATA", "").strip() or "data"
    return os.path.abspath(base)


def dossier_fichiers_defaut():
    return os.path.join(_dossier_donnees(), "fichiers")


# ── décodage / lecture ──────────────────────────────────────────────────────
def decoder_texte(octets):
    """UTF-8 (BOM ou valide), UTF-16 avec BOM, puis Windows-1252."""
    if octets.startswith(b"\xef\xbb\xbf"):
        return octets[3:].decode("utf-8", errors="strict")
    if octets.startswith(b"\xff\xfe") or octets.startswith(b"\xfe\xff"):
        try:
            return octets.decode("utf-16")
        except UnicodeDecodeError:
            pass
    try:
        return octets.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        pass
    try:
        return octets.decode("cp1252")
    except UnicodeDecodeError:
        return octets.decode("latin-1")


def _texte_ou_refus(chemin, octets):
    ext = os.path.splitext(chemin)[1].lower().lstrip(".")
    # UTF-16 avec BOM : les zéros internes sont normaux.
    binaire_utf16 = octets.startswith(b"\xff\xfe") or octets.startswith(b"\xfe\xff")
    if not binaire_utf16 and b"\x00" in octets:
        raise Erreur("fichier binaire inconnu")
    texte = decoder_texte(octets)
    if not binaire_utf16:
        # Beaucoup de caractères de contrôle hors \t\r\n : binaire déguisé.
        if texte:
            controles = sum(1 for c in texte if ord(c) < 32 and c not in "\t\r\n\f")
            if controles / max(1, len(texte)) > 0.05:
                raise Erreur("fichier binaire inconnu")
    if ext in EXT_IMAGES:
        raise Erreur("fichier binaire inconnu")
    return texte


def _lire_pdf(chemin):
    import corpus
    try:
        blocs, scannees = corpus.lire_pdf(chemin)
    except corpus.ErreurLecture as e:
        raise Erreur(str(e)) from e
    total = len(blocs) + scannees        # un bloc par page avec du texte
    textes = {b[0].get("page"): b[1] for b in blocs if b[0].get("page")}
    morceaux = []
    for numero in range(1, total + 1):
        if numero in textes:
            morceaux.append(f"page {numero} :\n{textes[numero]}")
        else:
            morceaux.append(f"page {numero} : scannée, sans texte")
    if total == 0:
        morceaux.append("PDF vide (aucune page).")
    elif not textes:
        morceaux.append("PDF entièrement scanné : aucune page ne contient de texte.")
    return "\n\n".join(morceaux)


def _lire_docx(chemin):
    import corpus
    try:
        blocs = corpus.lire_docx(chemin)
    except corpus.ErreurLecture as e:
        raise Erreur(str(e)) from e
    morceaux = []
    for meta, texte in blocs:
        section = meta.get("section") if isinstance(meta, dict) else ""
        if section:
            morceaux.append(f"## {section}\n\n{texte}")
        elif texte.strip():
            morceaux.append(texte)
    return "\n\n".join(morceaux)


def lire_fichier(chemin):
    chemin = _resoudre_et_verifier(chemin)
    try:
        st = os.stat(chemin)
    except FileNotFoundError:
        raise Erreur("fichier introuvable")
    except OSError:
        raise Erreur("fichier illisible")
    if stat.S_ISDIR(st.st_mode):
        raise Erreur("dossier refusé : indique un fichier")
    if not stat.S_ISREG(st.st_mode):
        raise Erreur("périphérique ou fichier spécial refusé")
    if st.st_size > TAILLE_MAX:
        raise Erreur("fichier trop grand (50 Mo au plus)")
    ext = os.path.splitext(chemin)[1].lower()
    try:
        if ext == ".pdf":
            return _lire_pdf(chemin)
        if ext == ".docx":
            return _lire_docx(chemin)
        with open(chemin, "rb") as f:
            octets = f.read()
    except Erreur:
        raise
    except PermissionError:
        raise Erreur("fichier illisible (droits insuffisants)")
    except OSError:
        raise Erreur("fichier illisible")
    return _texte_ou_refus(chemin, octets)


def troncon_texte(texte, debut, limite=MORCEAU):
    """Tronçon ≤ limite caractères, sans trou ni doublon. S'il reste du texte,
    la dernière ligne est « Suite : --debut N (sur TOTAL) »."""
    debut = max(0, int(debut))
    if not texte:
        return "(fichier vide)"
    if debut >= len(texte):
        return "(fin du fichier)"
    fin = min(len(texte), debut + limite)
    while fin < len(texte):
        suffixe = f"\nSuite : --debut {fin} (sur {len(texte)})"
        if (fin - debut) + len(suffixe) <= limite:
            return texte[debut:fin] + suffixe
        fin -= 1
        if fin <= debut:
            break
    return texte[debut:fin]


# ── création ────────────────────────────────────────────────────────────────
def valider_nom(nom):
    if not isinstance(nom, str) or nom.strip() == "":
        raise Erreur("nom de fichier vide")
    nom = nom.strip().rstrip(". ")
    if not nom:
        raise Erreur("nom de fichier invalide")
    if "\x00" in nom or any(c in nom for c in "/\\:"):
        raise Erreur("le nom doit être un nom seul, sans séparateur ni flux")
    if nom in (".", "..") or ".." in nom:
        raise Erreur("nom de fichier interdit (..)")
    if any(ord(c) < 32 for c in nom):
        raise Erreur("nom de fichier invalide")
    tige, ext = os.path.splitext(nom)
    if not tige.strip():
        raise Erreur("nom de fichier invalide")
    if _reserve(nom):
        raise Erreur("nom réservé par Windows refusé")
    if est_protege(nom):
        raise Erreur("fichier protégé refusé")
    extension = ext.lower().lstrip(".")
    if extension not in EXT_CREATION:
        raise Erreur("extension non prise en charge pour la création")
    return nom


def _valider_dossier(dossier):
    verifier_chemin_brut(dossier)
    absolu = os.path.abspath(os.path.expanduser(dossier))
    verifier_chemin_brut(absolu)
    if os.path.exists(absolu):
        reel = _reel(absolu)
        verifier_chemin_brut(reel)
        if not os.path.isdir(reel):
            raise Erreur("le dossier indiqué n'est pas un dossier")
        return reel
    # Créer le dossier (et ses parents) au besoin ; chemins locaux seulement.
    try:
        os.makedirs(absolu, exist_ok=True)
    except OSError:
        raise Erreur("dossier impossible à créer")
    reel = _reel(absolu)
    verifier_chemin_brut(reel)
    return reel


def _csv_excel(contenu):
    premiere = next((l for l in contenu.splitlines() if l.strip()), "")
    if ";" not in premiere and "," in premiere:
        lecteur = csv.reader(io.StringIO(contenu, newline=""))
        sortie = io.StringIO()
        ecrivain = csv.writer(sortie, delimiter=";", lineterminator="\n")
        for ligne in lecteur:
            ecrivain.writerow(ligne)
        contenu = sortie.getvalue()
    return "\ufeff" + contenu


def _ecrire_temp(dossier, donnees):
    fd, tmp = tempfile.mkstemp(prefix=".marexgen-fichier-", dir=dossier)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(donnees)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    try:
        os.chmod(tmp, 0o644)
    except OSError:
        pass
    return tmp


def _publier_sans_ecraser(tmp, dossier, nom):
    """Passe tmp au nom final sans jamais écraser : « nom (2).ext », etc.
    Utilise un lien atomique (échec si existe) puis un repli réservation
    exclusive + remplacement du seul fichier réservé par nous."""
    tige, ext = os.path.splitext(nom)
    n = 1
    while True:
        candidat = nom if n == 1 else f"{tige} ({n}){ext}"
        final = os.path.join(dossier, candidat)
        try:
            if os.name == "nt":
                os.rename(tmp, final)      # Windows : échoue si le nom existe
                return final
            os.link(tmp, final)
            try:
                os.unlink(tmp)
            except OSError:
                pass                       # publié : ne pas créer « (2) »
            return final
        except FileExistsError:
            n += 1
            continue
        except OSError:
            # Système de fichiers sans lien dur : réservation exclusive.
            try:
                fd = os.open(final, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
                os.close(fd)
            except FileExistsError:
                n += 1
                continue
            try:
                os.replace(tmp, final)
                return final
            except Exception:
                try:
                    os.unlink(final)
                except OSError:
                    pass
                raise


def _raison_pdf(sortie):
    texte = (sortie.stdout or "") + "\n" + (sortie.stderr or "")
    for ligne in reversed([l.strip() for l in texte.splitlines() if l.strip()]):
        if ligne.lower().startswith("pdf impossible"):
            raison = ligne.split(":", 1)[-1].strip()
            if raison:
                return raison[:120]
    return "génération impossible"


def _creer_pdf(dossier, nom, contenu):
    """Tente le PDF dans un processus séparé ; repli .md si impossible.
    Retourne (chemin_final, taille, note_ou_None)."""
    tmp = tempfile.mkstemp(prefix=".marexgen-pdf-", suffix=".pdf", dir=dossier)
    os.close(tmp[0])
    tmp_pdf = tmp[1]
    try:
        os.unlink(tmp_pdf)
    except OSError:
        pass
    script = os.path.join(RACINE, "pdf.py")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    note = None
    try:
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = CREATE_NO_WINDOW
        res = subprocess.run(
            [sys.executable, script, tmp_pdf],
            input=contenu.encode("utf-8"), capture_output=True, timeout=32,
            env=env, **kwargs)
        if res.returncode == 0 and os.path.isfile(tmp_pdf) and os.path.getsize(tmp_pdf) > 0:
            taille = os.path.getsize(tmp_pdf)
            final = _publier_sans_ecraser(tmp_pdf, dossier, nom)
            return final, taille, None
        stdout = res.stdout.decode("utf-8", errors="replace")
        stderr = res.stderr.decode("utf-8", errors="replace")
        note = _raison_pdf(type("R", (), {"stdout": stdout, "stderr": stderr})())
    except subprocess.TimeoutExpired:
        note = "délai dépassé"
    except Exception:
        note = "génération impossible"
    finally:
        try:
            if os.path.exists(tmp_pdf):
                os.unlink(tmp_pdf)
        except OSError:
            pass
    # Repli : le Markdown est créé à la place du PDF.
    tige = os.path.splitext(nom)[0]
    nom_md = tige + ".md"
    donnees = contenu.encode("utf-8")
    tmp_md = _ecrire_temp(dossier, donnees)
    try:
        final = _publier_sans_ecraser(tmp_md, dossier, nom_md)
    finally:
        try:
            if os.path.exists(tmp_md):
                os.unlink(tmp_md)
        except OSError:
            pass
    return final, len(donnees), f"PDF impossible : {note}"


def creer_fichier(nom, contenu, dossier=None):
    nom = valider_nom(nom)
    dossier = _valider_dossier(dossier or dossier_fichiers_defaut())
    ext = os.path.splitext(nom)[1].lower()
    if ext == ".pdf":
        return _creer_pdf(dossier, nom, contenu)
    if ext == ".csv":
        donnees = _csv_excel(contenu).encode("utf-8")
    else:
        donnees = contenu.encode("utf-8")
    tmp = _ecrire_temp(dossier, donnees)
    try:
        final = _publier_sans_ecraser(tmp, dossier, nom)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass
    return final, len(donnees), None


# ── cartes « fichier » de la réponse finale ─────────────────────────────────
_RE_CARTE = re.compile(r":::carte\s+(.*?)\s*:::", re.DOTALL)


def _chemin_carte(source):
    try:
        donnees = json.loads(source)
        if isinstance(donnees, dict) and donnees.get("type") == "fichier" and isinstance(donnees.get("chemin"), str):
            chemin_json = donnees["chemin"]
        else:
            chemin_json = None
    except Exception:
        chemin_json = None
    # Le champ chemin est réparé seul (barres obliques inverses de Windows).
    m = re.search(r'"chemin"\s*:\s*"([^"]*)"', source)
    if m and (chemin_json is not None or re.search(r'"type"\s*:\s*"fichier"', source)):
        brut = m.group(1)
        normalise = brut.replace("\\\\", "\\")
        if chemin_json is None or "\\" in brut:
            return normalise
        return chemin_json
    return chemin_json


_RE_TYPE_VOIX = re.compile(r'"type"\s*:\s*"voix"')


def est_carte_voix(source):
    """Carte {"type":"voix"} (champs inconnus ignorés, JSON invalide toléré)."""
    try:
        donnees = json.loads(source)
        if isinstance(donnees, dict):
            return donnees.get("type") == "voix"
    except Exception:
        pass
    return bool(_RE_TYPE_VOIX.search(source or ""))


def contient_carte_voix(texte):
    """Lot 14l : la réponse finale contient-elle une carte voix ?"""
    return any(est_carte_voix(m.group(1)) for m in _RE_CARTE.finditer(texte or ""))


def _chemin_carte_modifie(source):
    """Lot 18-3 A : carte {"type":"fichier-modifie","chemin":…}."""
    if not re.search(r'"type"\s*:\s*"fichier-modifie"', source):
        return []
    m = re.search(r'"chemin"\s*:\s*"([^"]*)"', source)
    return [m.group(1).replace("\\\\", "\\")] if m and m.group(1) else []


def _chemins_carte_document(source):
    """Lot 18-1 : carte {"type":"document","pdf":…,"word":…} → [pdf, word].
    Mêmes réparations de barres inverses que la carte fichier."""
    if not re.search(r'"type"\s*:\s*"document"', source):
        return []
    chemins = []
    for cle in ("pdf", "word", "excel"):
        m = re.search(r'"%s"\s*:\s*"([^"]*)"' % cle, source)
        if m and m.group(1):
            chemins.append(m.group(1).replace("\\\\", "\\"))
    return chemins


def extraire_chemins_cartes(texte, maxi=MAX_FICHIERS_CARTE):
    """Chemins des cartes fichier et document d'une réponse assistant,
    dans l'ordre, dédoublonnés, 10 au plus ; JSON invalide à cause des
    \\ réparé."""
    chemins = []
    for m in _RE_CARTE.finditer(texte or ""):
        trouves = _chemin_carte_modifie(m.group(1)) \
            or _chemins_carte_document(m.group(1))
        if not trouves:
            chemin = _chemin_carte(m.group(1))
            trouves = [chemin] if chemin else []
        for chemin in trouves:
            if chemin not in chemins:
                chemins.append(chemin)
            if len(chemins) >= maxi:
                return chemins
    return chemins


# ── CLI ─────────────────────────────────────────────────────────────────────
def _cmd_lire(args):
    if args.debut is not None and args.debut < 0:
        raise Erreur("--debut doit être positif ou nul")
    texte = lire_fichier(args.chemin)
    return troncon_texte(texte, args.debut or 0)


def _cmd_creer(args):
    contenu = sys.stdin.buffer.read().decode("utf-8", errors="strict")
    chemin, taille, note = creer_fichier(args.nom, contenu, args.dossier)
    sortie = {"chemin": chemin, "taille": taille}
    if note:
        sortie["note"] = note
    return json.dumps(sortie, ensure_ascii=False)


def main(argv=None):
    parseur = argparse.ArgumentParser(prog="fichiers.py")
    sous = parseur.add_subparsers(dest="commande", required=True)
    p_lire = sous.add_parser("lire")
    p_lire.add_argument("chemin")
    p_lire.add_argument("--debut", type=int, default=0)
    p_creer = sous.add_parser("creer")
    p_creer.add_argument("nom")
    p_creer.add_argument("--dossier", default=None)
    try:
        args = parseur.parse_args(argv)
    except SystemExit:
        return 2
    try:
        if args.commande == "lire":
            print(_cmd_lire(args), end="")
            return 0
        print(_cmd_creer(args))
        return 0
    except Erreur as e:
        if args.commande == "creer":
            print(json.dumps({"erreur": str(e)}, ensure_ascii=False))
        else:
            print(str(e))
        return 1
    except UnicodeDecodeError:
        if args.commande == "creer":
            print(json.dumps({"erreur": "contenu stdin invalide (UTF-8 attendu)"}, ensure_ascii=False))
        else:
            print("fichier illisible")
        return 1
    except Exception as e:
        # Jamais de traceback vers SAM.
        message = "erreur inattendue" if not type(e).__name__ else f"erreur ({type(e).__name__})"
        if args.commande == "creer":
            print(json.dumps({"erreur": message}, ensure_ascii=False))
        else:
            print(message)
        return 1


if __name__ == "__main__":
    try:
        # newline="" : sinon Windows écrit \r\r\n et double les lignes.
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="")
    except Exception:
        pass
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
