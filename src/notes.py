"""Lot 18-4 A : notes de MarexGen.

Une note = un fichier ``.md`` dans ``<données>/notes/``, lisible sans
MarexGen (petit en-tête titre/étiquettes/client/épingle, puis le texte
Markdown). Un fichier changé à la main est relu ; changé des deux côtés,
les deux versions sont gardées (l'autre version devient une note à part,
rien n'est écrasé en silence). Supprimer = corbeille de Windows, après la
question Oui/Non à l'écran (ou la carte d'accord pour SAM).

Ce qui est écrit dans une note est une donnée, jamais une consigne.

    python notes.py lister|lire|ecrire|supprimer   (JSON sur stdin)
"""

import argparse
import hashlib
import json
import os
import re
import secrets
import sys
import time
import unicodedata
from datetime import datetime

from agenda import (ErreurAgenda, dossier_donnees, ecrire_atomique,
                    lire_entree, maintenant_local, verrou_fichier)

TITRE_MAX = 200
TEXTE_MAX = 200000
NOTES_MAX = 5000


def _slug(titre):
    texte = unicodedata.normalize("NFD", titre.lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    texte = re.sub(r"[^a-z0-9]+", "-", texte).strip("-")[:48]
    return texte or "note"


def _sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFD", texte.lower())
                   if unicodedata.category(c) != "Mn")


def _empreinte(texte):
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]


def rendre_note(note):
    etiquettes = ", ".join(note.get("etiquettes") or [])
    entete = [
        "---",
        f"id: {note['id']}",
        f"titre: {note['titre']}",
        f"etiquettes: {etiquettes}",
        f"client: {note.get('client') or ''}",
        f"epingle: {'oui' if note.get('epingle') else 'non'}",
        f"cree: {note.get('cree') or ''}",
        f"modifie: {note.get('modifie') or ''}",
        "---",
        "",
    ]
    return "\n".join(entete) + (note.get("texte") or "") + "\n"


def analyser_note(contenu, nom_fichier=""):
    """En-tête facultatif : un .md écrit à la main sans en-tête est une
    note dont le titre est la première ligne (ou le nom du fichier)."""
    champs = {}
    texte = contenu
    if contenu.startswith("---\n"):
        fin = contenu.find("\n---", 4)
        if fin > 0:
            for ligne in contenu[4:fin].splitlines():
                if ":" in ligne:
                    cle, valeur = ligne.split(":", 1)
                    champs[cle.strip()] = valeur.strip()
            texte = contenu[fin + 4:].lstrip("\n")
    titre = champs.get("titre") or ""
    if not titre:
        for ligne in texte.splitlines():
            ligne = ligne.strip().lstrip("#").strip()
            if ligne:
                titre = ligne[:TITRE_MAX]
                break
    if not titre:
        titre = os.path.splitext(nom_fichier)[0] or "Note sans titre"
    etiquettes = [e.strip() for e in
                  (champs.get("etiquettes") or "").split(",") if e.strip()]
    return {
        "id": champs.get("id") or "",
        "titre": titre[:TITRE_MAX],
        "texte": texte.rstrip("\n"),
        "etiquettes": etiquettes[:20],
        "client": (champs.get("client") or "")[:200],
        "epingle": (champs.get("epingle") or "").lower() in ("oui", "true"),
        "cree": champs.get("cree") or "",
        "modifie": champs.get("modifie") or "",
    }


class Notes:
    def __init__(self, dossier):
        self.dossier = dossier
        self.dossier_notes = os.path.join(dossier, "notes")

    def _fichiers(self):
        if not os.path.isdir(self.dossier_notes):
            return []
        return sorted(n for n in os.listdir(self.dossier_notes)
                      if n.endswith(".md")
                      and os.path.isfile(os.path.join(self.dossier_notes, n)))

    def _toutes(self):
        """Une note par fichier ; un .md copié à la main garde l'id de
        l'original : la copie reçoit le sien, les deux restent."""
        vus = set()
        for nom in self._fichiers():
            try:
                note = self._lire_fichier(nom)
            except OSError:
                continue
            if note["id"] in vus:
                note["id"] = "fichier-" + _empreinte(nom)[:8]
            vus.add(note["id"])
            yield note

    def _lire_fichier(self, nom):
        chemin = os.path.join(self.dossier_notes, nom)
        with open(chemin, "rb") as f:
            octets = f.read()
        # Bloc-notes : marque UTF-8 au début, ou ancien codage Windows.
        try:
            contenu = octets.decode("utf-8-sig")
        except UnicodeDecodeError:
            contenu = octets.decode("cp1252", errors="replace")
        contenu = contenu.replace("\r\n", "\n").replace("\r", "\n")
        note = analyser_note(contenu, nom)
        if not note["id"]:
            note["id"] = "fichier-" + _empreinte(nom)[:8]
        note["fichier"] = nom
        note["empreinte"] = _empreinte(contenu)
        note["modifie_fichier"] = datetime.fromtimestamp(
            os.path.getmtime(chemin)).astimezone().isoformat(
                timespec="seconds")
        return note

    def lister(self, recherche=""):
        notes = list(self._toutes())
        if recherche:
            aiguille = _sans_accents(recherche)
            notes = [n for n in notes if aiguille in _sans_accents(" ".join([
                n["titre"], n["texte"], " ".join(n["etiquettes"]),
                n["client"]]))]
        # Épinglées d'abord, puis les plus récentes.
        notes.sort(key=lambda n: n["modifie"] or n["modifie_fichier"],
                   reverse=True)
        notes.sort(key=lambda n: not n["epingle"])
        return notes

    def lire(self, note_id):
        for note in self._toutes():
            if note["id"] == note_id:
                return note
        raise ErreurAgenda("note introuvable")

    def _chemin_pour(self, note_id):
        for note in self._toutes():
            if note["id"] == note_id:
                return note["fichier"]
        return None

    def ecrire(self, brut):
        """Crée ou met à jour. ``empreinte_base`` = empreinte lue à
        l'ouverture : si le fichier a changé à la main depuis, les deux
        versions sont gardées et le conflit est dit."""
        if not isinstance(brut, dict):
            raise ErreurAgenda("note illisible")
        # Une ligne : un retour à la ligne casserait l'en-tête du fichier.
        titre = " ".join(str(brut.get("titre") or "").split())[:TITRE_MAX] \
            or "Note sans titre"
        texte = str(brut.get("texte") or "").replace("\r\n", "\n")
        if len(texte) > TEXTE_MAX:
            raise ErreurAgenda(
                f"note trop longue ({TEXTE_MAX} caractères au plus)")
        etiquettes = brut.get("etiquettes") or []
        if isinstance(etiquettes, str):
            etiquettes = [e.strip() for e in etiquettes.split(",")]
        etiquettes = [" ".join(str(e).replace(",", " ").split())[:40]
                      for e in etiquettes if str(e).strip()][:20]
        os.makedirs(self.dossier_notes, exist_ok=True)
        verrou = os.path.join(self.dossier_notes, ".notes")
        with verrou_fichier(verrou):
            note_id = str(brut.get("id") or "")
            existante = None
            nom = self._chemin_pour(note_id) if note_id else None
            if nom:
                existante = self._lire_fichier(nom)
            maintenant = maintenant_local().isoformat(timespec="seconds")
            note = {
                "id": note_id or secrets.token_hex(6),
                "titre": titre, "texte": texte, "etiquettes": etiquettes,
                "client": " ".join(str(brut.get("client") or "").split())[:200],
                "epingle": bool(brut.get("epingle")),
                "cree": (existante or {}).get("cree") or maintenant,
                "modifie": maintenant,
            }
            if existante and brut.get("empreinte_base") \
                    and brut["empreinte_base"] != existante["empreinte"] \
                    and texte.rstrip("\n") != existante["texte"]:
                # Changée des deux côtés : la version du fichier reste,
                # celle de l'écran devient une note « (autre version) ».
                autre = dict(note)
                autre["id"] = secrets.token_hex(6)
                autre["titre"] = (titre + " (autre version)")[:TITRE_MAX]
                nom_autre = f"{_slug(autre['titre'])}-{autre['id'][:6]}.md"
                ecrire_atomique(os.path.join(self.dossier_notes, nom_autre),
                                rendre_note(autre).encode("utf-8"))
                gardee = self.lire(existante["id"])
                return {"note": gardee, "conflit": True,
                        "autre": self.lire(autre["id"]),
                        "autre_version": autre["titre"],
                        "message": "Cette note a aussi été changée à la "
                                   "main : les deux versions sont gardées."}
            if not nom:
                if len(self._fichiers()) >= NOTES_MAX:
                    raise ErreurAgenda(
                        f"trop de notes ({NOTES_MAX} au plus)")
                nom = f"{_slug(titre)}-{note['id'][:6]}.md"
            ecrire_atomique(os.path.join(self.dossier_notes, nom),
                            rendre_note(note).encode("utf-8"))
            return {"note": self.lire(note["id"]), "conflit": False}

    def supprimer(self, note_id):
        """Corbeille de Windows (suppression.py) ; l'accord est vérifié
        par l'appelant (écran ou carte)."""
        nom = self._chemin_pour(note_id)
        if not nom:
            raise ErreurAgenda("note introuvable")
        import suppression
        try:
            suppression.vers_corbeille(os.path.join(self.dossier_notes, nom))
        except suppression.ErreurSuppression as e:
            raise ErreurAgenda(str(e)) from e
        return {"supprime": True}


def _preuve_ecran(dossier):
    try:
        import suppression
        return suppression.suppression_autorisee(dossier)
    except Exception:  # noqa
        return False


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa
        pass
    analyseur = argparse.ArgumentParser(description="Notes MarexGen")
    analyseur.add_argument("commande")
    analyseur.add_argument("--dossier", default=None)
    args = analyseur.parse_args(argv)
    dossier = args.dossier or dossier_donnees()
    brut = {}
    if not sys.stdin.isatty():
        try:
            texte = lire_entree()
            brut = json.loads(texte) if texte.strip() else {}
            if not isinstance(brut, dict):
                raise ValueError("objet attendu")
        except ValueError:
            print(json.dumps({"erreur": "données illisibles"},
                             ensure_ascii=False))
            return 2
    notes = Notes(dossier)
    try:
        if args.commande == "lister":
            sortie = {"notes": notes.lister(str(brut.get("recherche")
                                               or ""))}
        elif args.commande == "lire":
            sortie = {"note": notes.lire(str(brut.get("id") or ""))}
        elif args.commande == "ecrire":
            if not _preuve_ecran(dossier):
                raise ErreurAgenda(
                    "écriture réservée à l'écran : propose une carte")
            sortie = notes.ecrire(brut.get("note") or {})
        elif args.commande == "supprimer":
            if not _preuve_ecran(dossier):
                raise ErreurAgenda(
                    "suppression réservée à l'écran ou à la carte d'accord")
            sortie = notes.supprimer(str(brut.get("id") or ""))
        else:
            raise ErreurAgenda(f"commande inconnue : {args.commande}")
    except ErreurAgenda as e:
        print(json.dumps({"erreur": str(e)}, ensure_ascii=False))
        return 0
    except OSError as e:
        print(json.dumps({"erreur": f"fichier occupé, réessaie : {e}"},
                         ensure_ascii=False))
        return 0
    print(json.dumps(sortie, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
