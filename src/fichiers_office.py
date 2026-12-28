"""Lots 18-3 A/B : SAM lit et modifie Word, Excel, PowerPoint, PDF et textes.

Un seul contrat pour tous les formats :
inspecter -> proposer -> copier -> modifier -> vérifier -> rendre.

    python fichiers_office.py inspecter "<fichier>"
    python fichiers_office.py lire "<fichier>" [--debut N]
    python fichiers_office.py proposer   (JSON sur stdin, n'écrit rien)
    python fichiers_office.py modifier   (JSON sur stdin, carte d'accord)
    python fichiers_office.py annuler    (JSON sur stdin, corbeille)
    python fichiers_office.py office     (Microsoft Office trouvé ?)
    python fichiers_office.py convertir  (JSON sur stdin, Filee)
    python fichiers_office.py filee      (Filee trouvé ?)
    python fichiers_office.py annuler-visible / enregistrer-visible
        (JSON {proposition} ; clic appli seulement, clé Go)

Lot 18-3 B : fichier déjà ouvert dans Office = mode Visible (devant
l'utilisateur, jamais fermé, jamais enregistré sans son clic
Enregistrer, Annuler sur la carte de fin) selon Réglages > Documents ;
conversion Filee (nouveau fichier, original intact, rien téléchargé).

Demande JSON : {"fichier": chemin, "remplacer_original": false,
"actions": [{"type": "remplacer_texte", "avant": "2026", "apres": "2027"}]}.
« proposer » rend les changements (avant/après), l'empreinte du fichier,
un numéro de proposition, son empreinte de contrôle et la carte à montrer
(« Modifier ce fichier ? »). « modifier » reçoit la même demande plus
"proposition", "hash" et "empreinte" : fichier changé, proposition
différente ou accord absent = refus, rien n'est écrit. L'accord est la
preuve écrite par l'appli quand l'utilisateur clique « Modifier » sur la
carte (data/documents/accord-modification-<id>.json), consommée une fois ;
sans elle — Godmode compris — aucune modification, remplacement de
l'original compris.

Choix du moteur, fait par le code : action simple et sûre = modification
directe (zipfile + XML, même si Office est là, rien n'est perdu) ; action
que le direct ne sait pas faire proprement = Microsoft Office caché par
PowerShell COM (instance neuve, macros coupées, 60 s au plus) ; ni l'un
ni l'autre = refus clair, jamais de résultat à moitié fait.

Chaque moteur suit le même contrat (disponible, inspecter, modifier,
enregistrer, fermer) pour ajouter ceux du 18-3 B sans toucher au chat
ni aux consignes de SAM.

Ne jamais abîmer un fichier : travail sur une copie, résultat
« nom_modifié.ext » dans data/fichiers (jamais par-dessus un fichier
existant), relecture et comparaison avant de rendre (le changement est
là, aucun compteur n'a baissé sans demande), sinon le résultat est jeté
et l'utilisateur prévenu. Remplacer l'original seulement si demandé,
avec sauvegarde dans data/sauvegardes/ avant. 100 Mo au plus, archives
piégées refusées. Aucun envoi à l'extérieur.
"""

import argparse
import copy
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
import xml.etree.ElementTree as ET

import fichiers
import outils
import suppression

TAILLE_MAX = 100 * 1024 * 1024
ENTREES_MAX = 5000
DECOMPRESSE_MAX = 500 * 1024 * 1024
DELAI_COM = 60
CREATE_NO_WINDOW = 0x08000000

EXT_WORD = {"docx", "docm"}
EXT_EXCEL = {"xlsx", "xlsm"}
EXT_PPT = {"pptx", "pptm"}
EXT_ANCIENS = {"doc": "docx", "xls": "xlsx", "ppt": "pptx"}
EXT_TEXTE = {"txt", "md", "csv", "json", "xml", "html", "yaml", "yml",
             "ini", "log"}

NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_X = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
for _prefixe, _ns in (("w", NS_W), ("a", NS_A), ("p", NS_P), ("", NS_X),
                      ("r", NS_R)):
    ET.register_namespace(_prefixe, _ns)


class Erreur(Exception):
    """Erreur courte en français (jamais de traceback vers SAM)."""


def _declarations(brut):
    """{préfixe: uri} déclarés dans un XML, à tous les niveaux."""
    prefixes = {}
    if brut:
        for _, (prefixe, uri) in ET.iterparse(io.BytesIO(brut),
                                              events=("start-ns",)):
            prefixes.setdefault(prefixe or "", uri)
    return prefixes


def _serialiser(racine, origine=None):
    """ET.tostring perd les déclarations inutilisées et renomme les
    préfixes ; or mc:Ignorable="w14 w15" et mc:Choice Requires="wps" les
    citent par leur nom : sans elles, Word, Excel et PowerPoint refusent le
    fichier. Ici, préfixes et déclarations d'origine sont tous gardés."""
    declares = _declarations(origine)
    uris, uris_attributs = [], set()
    for el in racine.iter():
        if isinstance(el.tag, str) and el.tag[:1] == "{":
            uris.append(el.tag[1:].split("}")[0])
        for cle in el.attrib:
            if cle[:1] == "{":
                uri = cle[1:].split("}")[0]
                uris.append(uri)
                uris_attributs.add(uri)
    base = dict(ET._namespace_map)
    base.pop(NS_X, None)
    carte = {"http://www.w3.org/XML/1998/namespace": "xml"}
    for uri in dict.fromkeys(uris):
        if uri in carte:
            continue
        # Un attribut ne peut pas suivre l'espace de noms par défaut.
        connus = [p for p, u in declares.items() if u == uri
                  and (p or uri not in uris_attributs)]
        pris = set(declares) | set(carte.values())
        if connus:
            carte[uri] = connus[0]
        elif uri in (NS_X, NS_REL, NS_CT) and "" not in pris:
            carte[uri] = ""
        elif base.get(uri) and base[uri] not in pris:
            carte[uri] = base[uri]
        else:
            n = 1
            while f"mg{n}" in pris:
                n += 1
            carte[uri] = f"mg{n}"
    ancien = dict(ET._namespace_map)
    try:
        ET._namespace_map.clear()
        ET._namespace_map.update(carte)
        texte = ET.tostring(racine, encoding="unicode")
    finally:
        ET._namespace_map.clear()
        ET._namespace_map.update(ancien)
    ecrits = set(carte.values())
    manquants = "".join(
        f' xmlns{":" + p if p else ""}="{_echapper_attribut(u)}"'
        for p, u in declares.items() if p not in ecrits)
    m = re.match(r"<[^\s/>]+", texte)
    texte = texte[:m.end()] + manquants + texte[m.end():]
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
            + texte).encode("utf-8")


def _echapper_attribut(valeur):
    return valeur.replace("&", "&amp;").replace("<", "&lt;") \
        .replace('"', "&quot;")


def dossier_donnees():
    base = os.environ.get("MAREXGEN_APP", "").strip() \
        or os.environ.get("MAREXGEN_DATA", "").strip() or "data"
    return os.path.abspath(base)


# ── chemins, taille, état du fichier ────────────────────────────────────────
def _chemin_sur(brut):
    """est_protege + verifier_chemin_brut + résolution des liens, comme
    fichiers.py. Rend le chemin absolu résolu."""
    try:
        return fichiers._resoudre_et_verifier(str(brut))
    except fichiers.Erreur as e:
        raise Erreur(str(e)) from e


def _lire_octets(chemin, pour_modifier=False, ignorer_ouvert=False):
    chemin = _chemin_sur(chemin)
    try:
        st = os.stat(chemin)
    except FileNotFoundError:
        raise Erreur("fichier introuvable : vérifie le chemin, puis réessaie")
    except OSError:
        raise Erreur("fichier illisible")
    if stat.S_ISDIR(st.st_mode):
        raise Erreur("dossier refusé : indique un fichier")
    if not stat.S_ISREG(st.st_mode):
        raise Erreur("périphérique ou fichier spécial refusé")
    if st.st_size > TAILLE_MAX:
        raise Erreur("fichier trop grand (100 Mo au plus)")
    if pour_modifier:
        if not st.st_mode & stat.S_IWRITE:
            raise Erreur("fichier en lecture seule : je ne le modifie pas. "
                         "Retire la lecture seule, puis redemande-moi.")
        dossier, nom = os.path.split(chemin)
        # Excel et PowerPoint gardent le nom entier ; Word retire 0, 1 ou 2
        # lettres selon la longueur du nom.
        ouvert = any(os.path.exists(os.path.join(dossier, "~$" + nom[n:]))
                     for n in range(3) if nom[n:])
        if ouvert and not ignorer_ouvert:
            raise Erreur("fichier ouvert ailleurs : ferme-le dans son "
                         "logiciel, puis redemande-moi.")
    try:
        with open(chemin, "rb") as f:
            return chemin, f.read()
    except PermissionError:
        raise Erreur("fichier illisible (droits insuffisants, ou ouvert "
                     "ailleurs : ferme-le, puis réessaie)")
    except OSError:
        raise Erreur("fichier illisible")


def _extension(chemin):
    return os.path.splitext(chemin)[1].lower().lstrip(".").rstrip(". ")


def _format(chemin):
    ext = _extension(chemin)
    if ext in EXT_WORD:
        return "word"
    if ext in EXT_EXCEL:
        return "excel"
    if ext in EXT_PPT:
        return "powerpoint"
    if ext == "pdf":
        return "pdf"
    if ext in EXT_TEXTE:
        return "texte"
    if ext in EXT_ANCIENS:
        return "ancien"
    raise Erreur("format non pris en charge : Word, Excel, PowerPoint, "
                 "PDF et textes (.txt .md .csv .json .xml .html .yaml "
                 ".ini .log) seulement")


def _empreinte(octets):
    return hashlib.sha256(octets).hexdigest()


def _court(texte, limite=120):
    texte = " ".join(str(texte).split())
    return texte if len(texte) <= limite else texte[:limite - 1] + "…"


# ── archives Office (zip) protégées ─────────────────────────────────────────
class Archive:
    """Parties d'un .docx/.xlsx/.pptx en mémoire, ordre et métadonnées
    gardés : les parties non touchées ressortent octet pour octet."""

    def __init__(self, octets, genre):
        self.genre = genre
        try:
            z = zipfile.ZipFile(io.BytesIO(octets))
        except zipfile.BadZipFile:
            raise Erreur(f"fichier {genre} abîmé (archive illisible) : "
                         "je ne le modifie pas")
        self.infos = []
        self.parties = {}
        total = 0
        vus = set()
        for info in z.infolist():
            nom = info.filename
            if len(self.infos) >= ENTREES_MAX:
                raise Erreur("archive piégée refusée (trop de fichiers)")
            if (nom.startswith(("/", "\\")) or ".." in nom.split("/")
                    or re.match(r"^[A-Za-z]:", nom) or "\\" in nom):
                raise Erreur("archive piégée refusée (chemin interdit)")
            if nom in vus:
                raise Erreur("archive piégée refusée (fichier en double)")
            vus.add(nom)
            if info.flag_bits & 0x1:
                raise Erreur("fichier protégé par un mot de passe : je ne "
                             "peux pas le lire, et je ne te demanderai "
                             "jamais le mot de passe ici")
            total += info.file_size
            if total > DECOMPRESSE_MAX:
                raise Erreur("archive piégée refusée (taille décompressée)")
            if info.file_size > 10 * 1024 * 1024 and info.compress_size \
                    and info.file_size / info.compress_size > 200:
                raise Erreur("archive piégée refusée (compression suspecte)")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise Erreur("archive piégée refusée (lien symbolique)")
            self.infos.append(info)
            if not nom.endswith("/"):
                try:
                    self.parties[nom] = z.read(info)
                except Exception:
                    raise Erreur(f"fichier {genre} abîmé (partie "
                                 "illisible) : je ne le modifie pas")

    def noms(self):
        return list(self.parties)

    def a(self, nom):
        return nom in self.parties

    def lire(self, nom):
        return self.parties.get(nom)

    def xml(self, nom, requis=True):
        brut = self.parties.get(nom)
        if brut is None:
            if requis:
                raise Erreur(f"fichier {self.genre} abîmé ({nom} absent)")
            return None
        return _xml_sur(brut, nom)

    def poser_xml(self, nom, racine):
        self.parties[nom] = _serialiser(racine, self.parties.get(nom))

    def poser(self, nom, octets):
        self.parties[nom] = octets

    def retirer(self, nom):
        self.parties.pop(nom, None)

    def octets(self):
        sortie = io.BytesIO()
        noms = [i.filename for i in self.infos]
        with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
            for info in self.infos:
                if info.filename.endswith("/"):
                    continue
                if info.filename not in self.parties:
                    continue            # partie retirée (diapositive…)
                nouveau = zipfile.ZipInfo(info.filename, info.date_time)
                nouveau.compress_type = info.compress_type \
                    if info.compress_type in (zipfile.ZIP_STORED,
                                              zipfile.ZIP_DEFLATED) \
                    else zipfile.ZIP_DEFLATED
                nouveau.external_attr = info.external_attr
                nouveau.create_system = info.create_system
                z.writestr(nouveau, self.parties[info.filename])
            for nom, brut in self.parties.items():
                if nom not in noms:
                    nouveau = zipfile.ZipInfo(nom, (1980, 1, 1, 0, 0, 0))
                    nouveau.compress_type = zipfile.ZIP_DEFLATED
                    nouveau.external_attr = 0o600 << 16
                    z.writestr(nouveau, brut)
        return sortie.getvalue()


def _xml_sur(brut, nom):
    if b"<!DOCTYPE" in brut or b"<!ENTITY" in brut:
        raise Erreur("archive piégée refusée (entité XML)")
    try:
        return ET.fromstring(brut)
    except ET.ParseError:
        raise Erreur(f"fichier abîmé ({nom} illisible)")


def _relations(archive, chemin_partie):
    """{Id: (Type, Target)} des relations d'une partie (ou du paquet)."""
    if chemin_partie:
        dossier, base = os.path.split(chemin_partie)
        nom = f"{dossier}/_rels/{base}.rels" if dossier else f"_rels/{base}.rels"
    else:
        nom = "_rels/.rels"
    racine = archive.xml(nom, requis=False)
    if racine is None:
        return {}
    return {rel.get("Id"): (rel.get("Type") or "", rel.get("Target") or "")
            for rel in racine}


def _cible(partie, cible):
    """Cible de relation -> nom de partie dans l'archive."""
    if cible.startswith("/"):
        return cible.lstrip("/")
    dossier = os.path.dirname(partie)
    joint = os.path.normpath(os.path.join(dossier, cible)) if dossier else cible
    return joint.replace(os.sep, "/")


def _ajouter_relation(archive, partie, type_rel, cible):
    """Ajoute une relation à une partie, rend son nouvel Id."""
    dossier, base = os.path.split(partie)
    nom = f"{dossier}/_rels/{base}.rels" if dossier else f"_rels/{base}.rels"
    racine = archive.xml(nom, requis=False)
    if racine is None:
        racine = ET.Element(f"{{{NS_REL}}}Relationships")
    ids = {rel.get("Id") for rel in racine}
    n = 1
    while f"rId{n}" in ids:
        n += 1
    rel = ET.SubElement(racine, f"{{{NS_REL}}}Relationship")
    rel.set("Id", f"rId{n}")
    rel.set("Type", type_rel)
    rel.set("Target", cible)
    archive.poser_xml(nom, racine)
    return f"rId{n}"


def _retirer_relation(archive, partie, rid):
    dossier, base = os.path.split(partie)
    nom = f"{dossier}/_rels/{base}.rels" if dossier else f"_rels/{base}.rels"
    racine = archive.xml(nom, requis=False)
    if racine is None:
        return
    for rel in list(racine):
        if rel.get("Id") == rid:
            racine.remove(rel)
    archive.poser_xml(nom, racine)


def _type_contenu(archive, partie, type_mime):
    racine = archive.xml("[Content_Types].xml")
    for override in racine:
        if override.get("PartName") == "/" + partie:
            override.set("ContentType", type_mime)
            break
    else:
        override = ET.SubElement(racine, f"{{{NS_CT}}}Override")
        override.set("PartName", "/" + partie)
        override.set("ContentType", type_mime)
    archive.poser_xml("[Content_Types].xml", racine)


def _retirer_type_contenu(archive, partie):
    racine = archive.xml("[Content_Types].xml", requis=False)
    if racine is None:
        return
    for override in list(racine):
        if override.get("PartName") == "/" + partie:
            racine.remove(override)
    archive.poser_xml("[Content_Types].xml", racine)


# ── texte coupé en morceaux dans le XML (Word, PowerPoint) ──────────────────
def _remplacer_dans_paragraphe(paragraphe, balise_texte, avant, apres,
                               exclusions=()):
    """Remplace avant->apres dans le texte concaténé des nœuds balise_texte
    d'un paragraphe, même coupé en plusieurs morceaux. Le remplacement
    prend le style du premier morceau. Rend le nombre de remplacements."""
    # Un paragraphe imbriqué (zone de texte) est traité à son tour : le
    # compter ici remplacerait deux fois (« SA » -> « SARL » -> « SARLRL »).
    imbriques = {id(n) for p in paragraphe.iter(paragraphe.tag)
                 if p is not paragraphe for n in p.iter()}
    noeuds = [el for el in paragraphe.iter(balise_texte)
              if id(el) not in imbriques]
    # Exclure les nœuds sous un ancêtre exclu (suivi des modifications).
    if exclusions:
        exclus = set()
        for el in paragraphe.iter():
            if el.tag in exclusions:
                exclus.update(id(n) for n in el.iter())
        noeuds = [n for n in noeuds if id(n) not in exclus]
    textes = [n.text or "" for n in noeuds]
    joint = "".join(textes)
    positions = []
    debut = 0
    while True:
        i = joint.find(avant, debut)
        if i < 0:
            break
        positions.append(i)
        debut = i + max(1, len(avant))
    if not positions:
        return 0
    # Reconstruire les textes des nœuds, remplacements de droite à gauche.
    bornes = []
    pos = 0
    for texte in textes:
        bornes.append((pos, pos + len(texte)))
        pos += len(texte)
    nouveaux = list(textes)
    for i in reversed(positions):
        fin = i + len(avant)
        premier = next(k for k, (a, b) in enumerate(bornes) if a <= i < b
                       or (a == b == i))
        dernier = next(k for k, (a, b) in enumerate(bornes)
                       if a < fin <= b or (fin == a == b))
        for k in range(premier, dernier + 1):
            a, b = bornes[k]
            morceau = nouveaux[k]
            # Positions dans le texte actuel du nœud (les remplacements à
            # droite ont pu changer les longueurs après fin : sans effet
            # sur les préfixes avant i).
            if k == premier and k == dernier:
                nouveaux[k] = morceau[:i - a] + apres + morceau[fin - a:]
            elif k == premier:
                nouveaux[k] = morceau[:i - a] + apres
            elif k == dernier:
                nouveaux[k] = morceau[fin - a:]
            else:
                nouveaux[k] = ""
    for noeud, texte in zip(noeuds, nouveaux):
        noeud.text = texte
        if texte[:1].isspace() or texte[-1:].isspace():
            noeud.set("{http://www.w3.org/XML/1998/namespace}space",
                      "preserve")
    return len(positions)


def _texte_noeuds(element, balise):
    return "".join(el.text or "" for el in element.iter(balise))


def _compter(noms, prefixe):
    return sum(1 for n in noms if n.startswith(prefixe)
               and not n.endswith(".rels"))


def _inspection_base(format_, chemin, octets):
    return {"format": format_, "nom": os.path.basename(chemin),
            "taille": len(octets), "pages": None, "feuilles": [],
            "titres": [], "tableaux": 0, "images": 0, "commentaires": 0,
            "notes": 0, "graphiques": 0, "objets": 0, "diapositives": 0,
            "paragraphes": 0, "macros": False, "suivi_modifications": False,
            "protection": "", "formulaire": [], "apercu": ""}


# ── Word ────────────────────────────────────────────────────────────────────
W = "{%s}" % NS_W


def _word_paragraphes(corps):
    """Paragraphes du corps, hors tableaux, dans l'ordre."""
    resultat = []
    for enfant in corps:
        if enfant.tag == W + "p":
            resultat.append(enfant)
        elif enfant.tag == W + "sdt":
            contenu = enfant.find(W + "sdtContent")
            if contenu is not None:
                resultat.extend(_word_paragraphes(contenu))
    return resultat


def _word_texte_paragraphe(p):
    morceaux = []
    for el in p.iter():
        if el.tag == W + "del":
            continue
        if el.tag == W + "t" and el.text:
            # Un w:t sous w:del est un texte supprimé : écarté ci-dessous.
            morceaux.append(el)
    exclus = set()
    for el in p.iter(W + "del"):
        exclus.update(id(n) for n in el.iter())
    return "".join(el.text or "" for el in morceaux if id(el) not in exclus)


def _word_style_titre(p):
    style = p.find(f"{W}pPr/{W}pStyle")
    if style is None:
        return 0
    valeur = (style.get(W + "val") or "").lower()
    m = re.match(r"(?:heading|titre)\s*([1-6])", valeur)
    return int(m.group(1)) if m else 0


def inspecter_word(chemin, octets):
    archive = Archive(octets, "Word")
    doc = archive.xml("word/document.xml")
    corps = doc.find(W + "body")
    if corps is None:
        raise Erreur("fichier Word abîmé (corps absent)")
    info = _inspection_base("word", chemin, octets)
    paragraphes = _word_paragraphes(corps)
    info["paragraphes"] = len(paragraphes)
    info["titres"] = [_court(_word_texte_paragraphe(p), 80)
                      for p in paragraphes if _word_style_titre(p)
                      and _word_texte_paragraphe(p).strip()][:50]
    info["tableaux"] = len(list(corps.iter(W + "tbl")))
    noms = archive.noms()
    info["images"] = _compter(noms, "word/media/")
    info["graphiques"] = _compter(noms, "word/charts/")
    info["objets"] = _compter(noms, "word/embeddings/")
    info["macros"] = any(n.endswith("vbaProject.bin") for n in noms)
    commentaires = archive.xml("word/comments.xml", requis=False)
    info["commentaires"] = len(list(commentaires.iter(W + "comment"))) \
        if commentaires is not None else 0
    info["notes"] = sum(
        len(list(archive.xml(n, requis=False).iter(
            W + ("footnote" if "footnotes" in n else "endnote"))))
        for n in ("word/footnotes.xml", "word/endnotes.xml")
        if archive.a(n))
    brut = archive.lire("word/document.xml") or b""
    info["suivi_modifications"] = b"<w:ins" in brut or b"<w:del" in brut
    reglages = archive.xml("word/settings.xml", requis=False)
    if reglages is not None:
        protection = reglages.find(W + "documentProtection")
        if protection is not None and protection.get(W + "enforcement") \
                in ("1", "true", "on"):
            info["protection"] = protection.get(W + "edit") or "protégé"
    app = archive.xml("docProps/app.xml", requis=False)
    if app is not None:
        for el in app.iter():
            if el.tag.endswith("}Pages") and (el.text or "").isdigit():
                info["pages"] = int(el.text)
    textes = [_word_texte_paragraphe(p) for p in paragraphes]
    for tbl in corps.iter(W + "tbl"):
        for tr in tbl.findall(W + "tr"):
            cellules = [" ".join(_word_texte_paragraphe(p)
                                 for p in tc.iter(W + "p")).strip()
                        for tc in tr.findall(W + "tc")]
            textes.append(" | ".join(c for c in cellules if c))
    info["apercu"] = _court(" ".join(t for t in textes if t.strip()), 600)
    info["_texte"] = "\n\n".join(t for t in textes if t.strip())
    return info


def _word_style_id(archive, niveau):
    """Identifiant du style de titre : « Titre1 » dans un Word français."""
    styles = archive.xml("word/styles.xml", requis=False) \
        if archive is not None else None
    for style in styles.iter(W + "style") if styles is not None else ():
        nom = style.find(W + "name")
        valeur = (nom.get(W + "val") or "").lower() if nom is not None else ""
        if valeur in (f"heading {niveau}", f"titre {niveau}"):
            return style.get(W + "styleId") or f"Heading{niveau}"
    return f"Heading{niveau}"


def _word_nouveau_paragraphe(texte, niveau=0, archive=None):
    p = ET.Element(W + "p")
    if niveau:
        style_id = _word_style_id(archive, niveau)
        ppr = ET.SubElement(p, W + "pPr")
        pstyle = ET.SubElement(ppr, W + "pStyle")
        pstyle.set(W + "val", style_id)
    r = ET.SubElement(p, W + "r")
    t = ET.SubElement(r, W + "t")
    t.text = texte
    if texte[:1].isspace() or texte[-1:].isspace():
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return p


def _word_poser_texte_paragraphe(p, texte):
    noeuds = [el for el in p.iter(W + "t")]
    if not noeuds:
        r = ET.SubElement(p, W + "r")
        t = ET.SubElement(r, W + "t")
        t.text = texte
        return
    noeuds[0].text = texte
    for noeud in noeuds[1:]:
        noeud.text = ""


def _word_trouver_paragraphe(paragraphes, action, titres_seulement=False):
    candidats = [p for p in paragraphes
                 if not titres_seulement or _word_style_titre(p)]
    avant = action.get("avant")
    if avant:
        for p in candidats:
            if avant in _word_texte_paragraphe(p):
                return p
        raise Erreur(f"texte introuvable dans le document : « {_court(avant, 60)} »")
    index = action.get("index") or action.get("paragraphe") or action.get("titre")
    if not isinstance(index, int) or not 1 <= index <= len(candidats):
        raise Erreur("indique quel paragraphe modifier (index ou texte avant)")
    return candidats[index - 1]


def _word_entete_pied(archive, doc, genre, texte):
    """genre : header/footer. Modifie la première partie existante, ou en
    crée une propre (partie + relation + type de contenu + référence)."""
    corps = doc.find(W + "body")
    sect = corps.find(W + "sectPr")
    if sect is None:
        sect = ET.SubElement(corps, W + "sectPr")
    references = sect.findall(W + genre + "Reference")
    reference = next((x for x in references
                      if x.get(W + "type") in (None, "default")), None)
    partie = None
    if reference is not None:
        rid = reference.get(f"{{{NS_R}}}id")
        rel = _relations(archive, "word/document.xml").get(rid)
        if rel:
            partie = _cible("word/document.xml", rel[1])
    if partie and archive.a(partie):
        racine = archive.xml(partie)
        paragraphes = list(racine.iter(W + "p"))
        avant = _word_texte_paragraphe(paragraphes[0]) if paragraphes else ""
        if paragraphes:
            _word_poser_texte_paragraphe(paragraphes[0], texte)
        else:
            racine.append(_word_nouveau_paragraphe(texte))
        archive.poser_xml(partie, racine)
        return avant
    n = 1
    while archive.a(f"word/{genre}{n}.xml"):
        n += 1
    partie = f"word/{genre}{n}.xml"
    racine = ET.Element(W + ("hdr" if genre == "header" else "ftr"))
    racine.append(_word_nouveau_paragraphe(texte))
    archive.poser_xml(partie, racine)
    _type_contenu(
        archive, partie,
        "application/vnd.openxmlformats-officedocument.wordprocessingml."
        + genre + "+xml")
    rid = _ajouter_relation(
        archive, "word/document.xml",
        "http://schemas.openxmlformats.org/officeDocument/2006/"
        f"relationships/{genre}", f"{genre}{n}.xml")
    reference = ET.Element(W + genre + "Reference")
    reference.set(W + "type", "default")
    reference.set(f"{{{NS_R}}}id", rid)
    sect.insert(0, reference)
    return ""


def modifier_word(octets, actions):
    archive = Archive(octets, "Word")
    doc = archive.xml("word/document.xml")
    corps = doc.find(W + "body")
    if corps is None:
        raise Erreur("fichier Word abîmé (corps absent)")
    reglages = archive.xml("word/settings.xml", requis=False)
    if reglages is not None:
        protection = reglages.find(W + "documentProtection")
        if protection is not None and protection.get(W + "enforcement") \
                in ("1", "true", "on"):
            raise Erreur("document Word protégé : je ne le modifie pas")
    changements, baisses = [], {}
    for action in actions:
        genre = action.get("type")
        if genre == "remplacer_texte":
            avant, apres = _avant_apres(action)
            total = 0
            parties = ["word/document.xml"] + [
                n for n in archive.noms()
                if re.fullmatch(r"word/(header|footer|footnotes|endnotes)"
                                r"\d*\.xml", n)]
            for partie in parties:
                racine = doc if partie == "word/document.xml" \
                    else archive.xml(partie)
                for p in racine.iter(W + "p"):
                    total += _remplacer_dans_paragraphe(
                        p, W + "t", avant, apres, exclusions=(W + "del",))
                if partie != "word/document.xml":
                    archive.poser_xml(partie, racine)
            if not total:
                raise Erreur(f"texte introuvable : « {_court(avant, 60)} »")
            changements.extend(
                {"avant": avant, "apres": apres} for _ in range(total))
        elif genre in ("ajouter_paragraphe", "ajouter_titre"):
            texte = _texte_action(action)
            niveau = int(action.get("niveau") or (1 if genre == "ajouter_titre" else 0))
            if not 0 <= niveau <= 6:
                raise Erreur("niveau de titre entre 1 et 6")
            nouveau = _word_nouveau_paragraphe(texte, niveau, archive)
            position = action.get("position")
            paragraphes = _word_paragraphes(corps)
            if isinstance(position, int) and 1 <= position <= len(paragraphes):
                cible = paragraphes[position - 1]
                parent = _parent(corps, cible)
                parent.insert(list(parent).index(cible), nouveau)
            else:
                sect = corps.find(W + "sectPr")
                if sect is not None:
                    corps.insert(list(corps).index(sect), nouveau)
                else:
                    corps.append(nouveau)
            changements.append({"avant": "", "apres": _court(texte)})
        elif genre in ("modifier_paragraphe", "modifier_titre"):
            texte = _texte_action(action)
            p = _word_trouver_paragraphe(
                _word_paragraphes(corps), action,
                titres_seulement=genre == "modifier_titre")
            avant = _word_texte_paragraphe(p)
            _word_poser_texte_paragraphe(p, texte)
            if genre == "modifier_titre" and action.get("niveau"):
                niveau = int(action["niveau"])
                ppr = p.find(W + "pPr")
                if ppr is None:
                    ppr = ET.Element(W + "pPr")
                    p.insert(0, ppr)
                pstyle = ppr.find(W + "pStyle")
                if pstyle is None:
                    pstyle = ET.Element(W + "pStyle")
                    ppr.insert(0, pstyle)       # toujours en premier
                pstyle.set(W + "val", _word_style_id(archive, niveau))
            changements.append({"avant": _court(avant), "apres": _court(texte)})
        elif genre in ("ajouter_ligne_tableau", "modifier_ligne_tableau"):
            tableaux = list(corps.iter(W + "tbl"))
            numero = int(action.get("tableau") or 1)
            if not 1 <= numero <= len(tableaux):
                raise Erreur("tableau introuvable dans le document")
            tbl = tableaux[numero - 1]
            lignes = tbl.findall(W + "tr")
            cellules = action.get("cellules")
            if not isinstance(cellules, list) or not cellules:
                raise Erreur("indique les cellules de la ligne (liste)")
            cellules = [str(c) for c in cellules]
            if genre == "ajouter_ligne_tableau":
                if not lignes:
                    raise Erreur("tableau sans ligne à copier")
                nouvelle = copy.deepcopy(lignes[-1])
                manque = len(nouvelle.findall(W + "tc")) - len(cellules)
                _word_remplir_ligne(nouvelle, cellules + [""] * manque)
                tbl.append(nouvelle)
                changements.append({"avant": "",
                                    "apres": " | ".join(cellules)})
            else:
                numero_ligne = int(action.get("ligne") or 0)
                if not 1 <= numero_ligne <= len(lignes):
                    raise Erreur("ligne de tableau introuvable")
                avant = " | ".join(
                    " ".join(_word_texte_paragraphe(p)
                             for p in tc.iter(W + "p")).strip()
                    for tc in lignes[numero_ligne - 1].findall(W + "tc"))
                _word_remplir_ligne(lignes[numero_ligne - 1], cellules)
                changements.append({"avant": _court(avant),
                                    "apres": " | ".join(cellules)})
        elif genre in ("entete", "pied"):
            texte = _texte_action(action)
            avant = _word_entete_pied(
                archive, doc, "header" if genre == "entete" else "footer",
                texte)
            changements.append({"avant": _court(avant),
                                "apres": _court(texte)})
        else:
            raise Erreur(f"action Word non prise en charge : {genre}")
    archive.poser_xml("word/document.xml", doc)
    return archive.octets(), changements, baisses


def _word_remplir_ligne(tr, cellules):
    # Autant de cases que la ligne d'origine : en ajouter ou en retirer
    # casserait la grille du tableau.
    colonnes = len(tr.findall(W + "tc"))
    if len(cellules) > colonnes:
        raise Erreur(f"cette ligne a {colonnes} colonne(s), pas "
                     f"{len(cellules)}")
    for tc, texte in zip(tr.findall(W + "tc"), cellules):
        paragraphes = list(tc.iter(W + "p"))
        if paragraphes:
            _word_poser_texte_paragraphe(paragraphes[0], texte)
            for p in paragraphes[1:]:
                _word_poser_texte_paragraphe(p, "")
        else:
            tc.append(_word_nouveau_paragraphe(texte))


def _parent(racine, enfant):
    for el in racine.iter():
        if enfant in list(el):
            return el
    return racine


def _avant_apres(action):
    avant, apres = action.get("avant"), action.get("apres")
    if not isinstance(avant, str) or not avant:
        raise Erreur("indique le texte à remplacer (avant)")
    if not isinstance(apres, str):
        raise Erreur("indique le nouveau texte (apres)")
    return avant, apres


def _texte_action(action):
    texte = action.get("texte")
    if not isinstance(texte, str) or not texte.strip():
        raise Erreur("indique le texte à écrire")
    return texte


# ── Excel ───────────────────────────────────────────────────────────────────
X = "{%s}" % NS_X


def _col_lettres(n):
    lettres = ""
    while n > 0:
        n, reste = divmod(n - 1, 26)
        lettres = chr(65 + reste) + lettres
    return lettres


def _col_numero(lettres):
    n = 0
    for c in lettres.upper():
        n = n * 26 + ord(c) - 64
    return n


def _ref_cellule(ref):
    m = re.fullmatch(r"\$?([A-Za-z]{1,3})\$?([0-9]{1,7})", str(ref or ""))
    if not m:
        raise Erreur(f"cellule illisible : {ref} (exemple : B2)")
    return _col_numero(m.group(1)), int(m.group(2))


def _excel_feuilles(archive):
    """[(nom, état, chemin partie, élément sheet)] dans l'ordre du classeur."""
    classeur = archive.xml("xl/workbook.xml")
    relations = _relations(archive, "xl/workbook.xml")
    feuilles = []
    for sheet in classeur.iter(X + "sheet"):
        rid = sheet.get(f"{{{NS_R}}}id")
        rel = relations.get(rid)
        chemin = _cible("xl/workbook.xml", rel[1]) if rel else ""
        feuilles.append((sheet.get("name") or "Feuille",
                         sheet.get("state") or "visible", chemin, sheet))
    return classeur, feuilles


def _excel_chaines(archive):
    racine = archive.xml("xl/sharedStrings.xml", requis=False)
    if racine is None:
        return []
    return ["".join(t.text or "" for t in si.iter(X + "t"))
            for si in racine.findall(X + "si")]


def _excel_valeur(cellule, chaines):
    formule = cellule.find(X + "f")
    if formule is not None:
        return "=" + (formule.text or "")
    genre = cellule.get("t")
    if genre == "inlineStr":
        is_el = cellule.find(X + "is")
        return "".join(t.text or "" for t in is_el.iter(X + "t")) \
            if is_el is not None else ""
    v = cellule.find(X + "v")
    if v is None or v.text is None:
        return ""
    if genre == "s":
        try:
            return chaines[int(v.text)]
        except (ValueError, IndexError):
            return ""
    if genre == "b":
        return "VRAI" if v.text in ("1", "true") else "FAUX"
    return v.text


def inspecter_excel(chemin, octets):
    archive = Archive(octets, "Excel")
    classeur, feuilles = _excel_feuilles(archive)
    chaines = _excel_chaines(archive)
    info = _inspection_base("excel", chemin, octets)
    info["feuilles"] = [{"nom": nom, "etat": etat}
                        for nom, etat, _, _ in feuilles]
    noms = archive.noms()
    info["images"] = _compter(noms, "xl/media/")
    info["graphiques"] = _compter(noms, "xl/charts/")
    info["objets"] = _compter(noms, "xl/embeddings/")
    info["tableaux"] = _compter(noms, "xl/tables/") \
        + _compter(noms, "xl/pivotTables/")
    info["macros"] = any(n.endswith("vbaProject.bin") for n in noms)
    info["commentaires"] = sum(
        len(list(archive.xml(n, requis=False).iter(X + "comment")))
        for n in noms if re.fullmatch(r"xl/comments\d*\.xml", n))
    protection = classeur.find(X + "workbookProtection")
    if protection is not None and any(
            protection.get(a) in ("1", "true")
            for a in ("lockStructure", "lockWindows", "workbookPassword")):
        info["protection"] = "classeur protégé"
    lignes_texte, formules = [], 0
    for nom, etat, partie, _ in feuilles:
        racine = archive.xml(partie, requis=False)
        if racine is None:
            continue
        if racine.find(X + "sheetProtection") is not None:
            info.setdefault("feuilles_protegees", []).append(nom)
        for ligne in racine.iter(X + "row"):
            valeurs = []
            for cellule in ligne.findall(X + "c"):
                valeur = _excel_valeur(cellule, chaines)
                if valeur.startswith("="):
                    formules += 1
                valeurs.append(valeur)
            if any(v != "" for v in valeurs):
                lignes_texte.append(f"{nom} : " + " | ".join(valeurs))
    info["formules"] = formules
    info["apercu"] = _court(" ".join(lignes_texte), 600)
    info["_texte"] = "\n".join(lignes_texte)
    return info


def _excel_feuille_cible(feuilles, action):
    nom = action.get("feuille")
    if nom:
        for feuille in feuilles:
            if feuille[0].lower() == str(nom).lower():
                return feuille
        raise Erreur(f"feuille introuvable : {nom}")
    visibles = [f for f in feuilles if f[1] == "visible"]
    if not visibles:
        raise Erreur("aucune feuille visible dans le classeur")
    return visibles[0]


def _excel_ligne(racine, numero, creer=True):
    donnees = racine.find(X + "sheetData")
    if donnees is None:
        donnees = ET.SubElement(racine, X + "sheetData")
    for ligne in donnees.findall(X + "row"):
        if ligne.get("r") == str(numero):
            return ligne
    if not creer:
        return None
    ligne = ET.Element(X + "row")
    ligne.set("r", str(numero))
    rang = 0
    for i, autre in enumerate(donnees.findall(X + "row")):
        try:
            if int(autre.get("r") or 0) < numero:
                rang = i + 1
        except ValueError:
            pass
    donnees.insert(rang, ligne)
    return ligne


def _excel_cellule(racine, colonne, numero, creer=True):
    ligne = _excel_ligne(racine, numero, creer=creer)
    if ligne is None:
        return None
    if creer:
        ligne.attrib.pop("spans", None)     # facultatif, faux si on élargit
    ref = f"{_col_lettres(colonne)}{numero}"
    for cellule in ligne.findall(X + "c"):
        if cellule.get("r") == ref:
            return cellule
    if not creer:
        return None
    cellule = ET.Element(X + "c")
    cellule.set("r", ref)
    rang = 0
    for i, autre in enumerate(ligne.findall(X + "c")):
        try:
            if _ref_cellule(autre.get("r"))[0] < colonne:
                rang = i + 1
        except Erreur:
            pass
    ligne.insert(rang, cellule)
    return cellule


def _excel_poser_valeur(cellule, valeur, formule=False):
    ancienne = cellule.find(X + "f")
    if ancienne is not None and ancienne.get("ref") \
            and ancienne.get("t") in ("shared", "array"):
        # Première cellule d'une formule recopiée : l'effacer viderait les
        # autres. Excel sait la séparer.
        raise _BesoinOffice("cellule qui porte la formule des voisines")
    for enfant in list(cellule):
        if enfant.tag in (X + "v", X + "f", X + "is"):
            cellule.remove(enfant)
    if formule:
        texte = str(valeur).lstrip("=")
        try:
            import tableur_service
            texte = tableur_service.formule_fr_vers_excel(texte)
        except Exception:
            pass
        f = ET.SubElement(cellule, X + "f")
        f.text = texte
        cellule.attrib.pop("t", None)
        return "=" + texte
    if isinstance(valeur, bool):
        cellule.set("t", "b")
        v = ET.SubElement(cellule, X + "v")
        v.text = "1" if valeur else "0"
        return "VRAI" if valeur else "FAUX"
    if isinstance(valeur, (int, float)):
        cellule.attrib.pop("t", None)
        v = ET.SubElement(cellule, X + "v")
        v.text = repr(valeur)
        return str(valeur)
    texte = "" if valeur is None else str(valeur)
    if texte.startswith("="):
        return _excel_poser_valeur(cellule, texte, formule=True)
    if not texte:
        cellule.attrib.pop("t", None)       # vraie cellule vide
        return ""
    cellule.set("t", "inlineStr")
    is_el = ET.SubElement(cellule, X + "is")
    t = ET.SubElement(is_el, X + "t")
    t.text = texte
    if texte[:1].isspace() or texte[-1:].isspace():
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return texte


def _excel_decaler_refs(racine, ligne_depuis=None, colonne_depuis=None,
                        dl=0, dc=0):
    """Décale lignes/colonnes (insertion) : refs de cellules, fusions,
    dimension. Les formules ne sont décalées que si la feuille n'en a pas
    (contrôlé par l'appelant) ; sinon Office s'en charge."""
    donnees = racine.find(X + "sheetData")
    if donnees is not None:
        lignes = donnees.findall(X + "row")
        for ligne in lignes:
            try:
                numero = int(ligne.get("r") or 0)
            except ValueError:
                continue
            if ligne_depuis and numero >= ligne_depuis:
                ligne.set("r", str(numero + dl))
            for cellule in ligne.findall(X + "c"):
                try:
                    colonne, num = _ref_cellule(cellule.get("r"))
                except Erreur:
                    continue
                if ligne_depuis and num >= ligne_depuis:
                    num += dl
                if colonne_depuis and colonne >= colonne_depuis:
                    colonne += dc
                cellule.set("r", f"{_col_lettres(colonne)}{num}")
        lignes.sort(key=lambda l: int(l.get("r") or 0))
        for ligne in lignes:
            donnees.remove(ligne)
            donnees.append(ligne)
    fusions = racine.find(X + "mergeCells")
    if fusions is not None:
        for fusion in fusions.findall(X + "mergeCell"):
            ref = fusion.get("ref") or ""
            if ":" in ref:
                debut, fin = ref.split(":", 1)
                fusion.set("ref", ":".join(
                    _decaler_ref(r, ligne_depuis, colonne_depuis, dl, dc)
                    for r in (debut, fin)))
    dimension = racine.find(X + "dimension")
    if dimension is not None and ":" in (dimension.get("ref") or ""):
        debut, fin = dimension.get("ref").split(":", 1)
        dimension.set("ref", debut + ":" + _decaler_ref(
            fin, ligne_depuis, colonne_depuis, dl, dc, borne=True))


def _decaler_ref(ref, ligne_depuis, colonne_depuis, dl, dc, borne=False):
    colonne, numero = _ref_cellule(ref)
    if ligne_depuis and (numero >= ligne_depuis or borne):
        numero += dl
    if colonne_depuis and (colonne >= colonne_depuis or borne):
        colonne += dc
    return f"{_col_lettres(colonne)}{numero}"


def _excel_insertion_simple(archive, classeur, feuilles, touchees):
    """Insérer au milieu décale des adresses citées partout (formules des
    autres feuilles, graphiques, filtres, listes, liens…). Le direct ne le
    fait que si rien de tout cela n'existe ; sinon Excel s'en charge."""
    if classeur.find(X + "definedNames") is not None or any(
            n.startswith(("xl/charts/", "xl/pivotTables/"))
            for n in archive.noms()):
        return False
    simples = {X + n for n in (
        "sheetPr", "dimension", "sheetViews", "sheetFormatPr", "cols",
        "sheetData", "mergeCells", "printOptions", "pageMargins",
        "pageSetup", "headerFooter", "ignoredErrors", "phoneticPr")}
    for _, _, partie, _ in feuilles:
        racine = touchees.get(partie)
        if racine is None:
            racine = archive.xml(partie, requis=False)
        if racine is None:
            continue
        if racine.find(f".//{X}f") is not None:
            return False
        if partie in touchees and any(e.tag not in simples for e in racine):
            return False
    return True


def _excel_oublier_calcul(archive):
    """calcChain.xml liste les cellules à formule ; une seule en trop et
    Excel annonce un fichier à réparer. Il le refait tout seul."""
    if not archive.a("xl/calcChain.xml"):
        return
    for rid, (type_rel, _) in _relations(archive, "xl/workbook.xml").items():
        if type_rel.endswith("/calcChain"):
            _retirer_relation(archive, "xl/workbook.xml", rid)
    archive.retirer("xl/calcChain.xml")
    _retirer_type_contenu(archive, "xl/calcChain.xml")


def _excel_formules(racine):
    return {c.get("r") for c in racine.iter(X + "c")
            if c.find(X + "f") is not None}


_CLASSEUR_AVANT_CALC = (
    "fileVersion", "fileSharing", "workbookPr", "workbookProtection",
    "bookViews", "sheets", "functionGroups", "externalReferences",
    "definedNames")


def _excel_remplacer_dans_cellule(cellule, si_partages, avant, apres):
    """Texte seulement : un nombre ou une date (nombre caché) n'est touché
    que s'il vaut exactement « avant ». Rend le nombre de remplacements."""
    genre = cellule.get("t")
    if cellule.find(X + "f") is not None or genre in ("b", "e"):
        return 0
    v = cellule.find(X + "v")
    if genre == "s":
        try:
            source = si_partages[int(v.text)]
        except (AttributeError, TypeError, ValueError, IndexError):
            return 0
        copie = copy.deepcopy(source)       # styles dans la cellule gardés
        copie.tag = X + "is"
        n = _remplacer_dans_paragraphe(copie, X + "t", avant, apres,
                                       exclusions=(X + "rPh",))
        if n:
            cellule.remove(v)
            cellule.set("t", "inlineStr")
            cellule.append(copie)
        return n
    if genre == "inlineStr":
        is_el = cellule.find(X + "is")
        return _remplacer_dans_paragraphe(is_el, X + "t", avant, apres) \
            if is_el is not None else 0
    if v is None or v.text != avant:
        return 0
    try:
        float(apres)
    except ValueError:
        return 0
    v.text = apres
    return 1


def _excel_styles(archive):
    racine = archive.xml("xl/styles.xml", requis=False)
    if racine is None:
        racine = ET.fromstring(
            f'<styleSheet xmlns="{NS_X}">'
            '<fonts count="1"><font><sz val="11"/><name val="Calibri"/>'
            '</font></fonts>'
            '<fills count="2"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill></fills>'
            '<borders count="1"><border/></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0"'
            ' borderId="0"/></cellStyleXfs>'
            '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0"'
            ' borderId="0" xfId="0"/></cellXfs></styleSheet>')
        archive.poser_xml("xl/styles.xml", racine)
        _type_contenu(archive, "xl/styles.xml",
                      "application/vnd.openxmlformats-officedocument."
                      "spreadsheetml.styles+xml")
        _ajouter_relation(
            archive, "xl/workbook.xml",
            "http://schemas.openxmlformats.org/officeDocument/2006/"
            "relationships/styles", "styles.xml")
    return racine


def _excel_mise_en_forme(archive, racine_feuille, action):
    plage = action.get("plage") or action.get("cellule")
    if not plage:
        raise Erreur("indique la cellule ou la plage à mettre en forme")
    if ":" in str(plage):
        debut, fin = str(plage).split(":", 1)
        c1, l1 = _ref_cellule(debut)
        c2, l2 = _ref_cellule(fin)
    else:
        c1, l1 = _ref_cellule(plage)
        c2, l2 = c1, l1
    if (c2 - c1 + 1) * (l2 - l1 + 1) > 10000:
        raise Erreur("plage trop grande pour une mise en forme simple")
    styles = _excel_styles(archive)
    polices = styles.find(X + "fonts")
    fonds = styles.find(X + "fills")
    xfs = styles.find(X + "cellXfs")

    def clone_avec(parent, element, modifier):
        nouveau = copy.deepcopy(element)
        modifier(nouveau)
        for i, existant in enumerate(parent):
            if ET.tostring(existant) == ET.tostring(nouveau):
                return i
        parent.append(nouveau)
        parent.set("count", str(len(list(parent))))
        return len(list(parent)) - 1

    def modifier_police(police):
        def poser(balise, actif):
            el = police.find(X + balise)
            if actif and el is None:
                police.insert(0, ET.Element(X + balise))
            elif actif is False and el is not None:
                police.remove(el)
        if "gras" in action:
            poser("b", bool(action["gras"]))
        if "italique" in action:
            poser("i", bool(action["italique"]))
        if action.get("couleur"):
            couleur = str(action["couleur"]).lstrip("#").upper()
            if not re.fullmatch(r"[0-9A-F]{6}", couleur):
                raise Erreur("couleur illisible (exemple : FF0000)")
            el = police.find(X + "color")
            if el is None:
                el = ET.SubElement(police, X + "color")
            el.attrib.clear()               # sinon la couleur du thème gagne
            el.set("rgb", "FF" + couleur)
        if action.get("taille"):
            el = police.find(X + "sz")
            if el is None:
                el = ET.SubElement(police, X + "sz")
            el.set("val", str(float(action["taille"])))

    def modifier_fond(fond):
        motif = fond.find(X + "patternFill")
        if motif is None:
            for ancien in list(fond):       # dégradé : un seul fond permis
                fond.remove(ancien)
            motif = ET.SubElement(fond, X + "patternFill")
        couleur = str(action["fond"]).lstrip("#").upper()
        if not re.fullmatch(r"[0-9A-F]{6}", couleur):
            raise Erreur("couleur de fond illisible (exemple : FFE699)")
        motif.set("patternType", "solid")
        for balise in ("fgColor", "bgColor"):
            el = motif.find(X + balise)
            if el is None:
                el = ET.SubElement(motif, X + balise)
            el.attrib.clear()
            el.set("rgb", "FF" + couleur)

    for numero in range(l1, l2 + 1):
        for colonne in range(c1, c2 + 1):
            cellule = _excel_cellule(racine_feuille, colonne, numero)
            try:
                index_xf = int(cellule.get("s") or 0)
            except ValueError:
                index_xf = 0
            xf = copy.deepcopy(xfs[index_xf]) if index_xf < len(xfs) \
                else copy.deepcopy(xfs[0])
            if any(k in action for k in ("gras", "italique", "couleur",
                                         "taille")):
                font_id = int(xf.get("fontId") or 0)
                xf.set("fontId", str(clone_avec(
                    polices, polices[font_id], modifier_police)))
                xf.set("applyFont", "1")
            if action.get("fond"):
                fill_id = int(xf.get("fillId") or 0)
                xf.set("fillId", str(clone_avec(
                    fonds, fonds[fill_id], modifier_fond)))
                xf.set("applyFill", "1")
            for i, existant in enumerate(xfs):
                if ET.tostring(existant) == ET.tostring(xf):
                    cellule.set("s", str(i))
                    break
            else:
                xfs.append(xf)
                xfs.set("count", str(len(list(xfs))))
                cellule.set("s", str(len(list(xfs)) - 1))
    archive.poser_xml("xl/styles.xml", styles)
    return f"{_col_lettres(c1)}{l1}:{_col_lettres(c2)}{l2}"


def _excel_trier(racine, action, chaines):
    plage = action.get("plage")
    if not plage or ":" not in str(plage):
        raise Erreur("indique la plage à trier (exemple : A2:C9)")
    debut, fin = str(plage).split(":", 1)
    c1, l1 = _ref_cellule(debut)
    c2, l2 = _ref_cellule(fin)
    if action.get("entete"):
        l1 += 1
    colonne_tri = action.get("colonne") or c1
    if isinstance(colonne_tri, str) and colonne_tri.isalpha():
        colonne_tri = _col_numero(colonne_tri)
    colonne_tri = int(colonne_tri)
    if not c1 <= colonne_tri <= c2:
        raise Erreur("la colonne de tri doit être dans la plage")
    if racine.find(X + "mergeCells") is not None:
        for fusion in racine.find(X + "mergeCells").findall(X + "mergeCell"):
            ref = fusion.get("ref") or ""
            if ":" in ref:
                a, b = ref.split(":", 1)
                ca, la = _ref_cellule(a)
                cb, lb = _ref_cellule(b)
                if not (lb < l1 or la > l2 or cb < c1 or ca > c2):
                    raise Erreur("plage avec cellules fusionnées : tri "
                                 "refusé pour ne rien casser")
    lignes = []
    for numero in range(l1, l2 + 1):
        cellules = []
        for colonne in range(c1, c2 + 1):
            cellule = _excel_cellule(racine, colonne, numero, creer=False)
            if cellule is not None and cellule.find(X + "f") is not None:
                raise _BesoinOffice("tri d'une plage avec formules")
            cellules.append(copy.deepcopy(cellule) if cellule is not None
                            else None)
        cle = _excel_valeur(cellules[colonne_tri - c1], chaines) \
            if cellules[colonne_tri - c1] is not None else ""
        lignes.append((cle, cellules))
    sens = str(action.get("sens") or "croissant").lower()
    vides = [x for x in lignes if x[0] == ""]       # en bas, comme Excel
    lignes = [x for x in lignes if x[0] != ""]

    def cle_tri(item):
        valeur = item[0]
        try:
            return (0, float(str(valeur).replace(",", ".")), "")
        except ValueError:
            return (1, 0.0, str(valeur).lower())
    lignes.sort(key=cle_tri, reverse=sens.startswith(("dec", "déc")))
    lignes += vides
    for rang, (_, cellules) in enumerate(lignes):
        numero = l1 + rang
        ligne = _excel_ligne(racine, numero)
        for colonne, modele in zip(range(c1, c2 + 1), cellules):
            ref = f"{_col_lettres(colonne)}{numero}"
            existante = None
            for cellule in ligne.findall(X + "c"):
                if cellule.get("r") == ref:
                    existante = cellule
            if existante is not None:
                ligne.remove(existante)
            if modele is not None:
                modele.set("r", ref)
                ligne.append(modele)
        ligne[:] = sorted(ligne, key=lambda c: _ref_cellule(c.get("r"))[0]
                          if c.tag == X + "c" else 10 ** 6)
    return f"{debut}:{fin}"


class _BesoinOffice(Exception):
    """Action que le direct ne sait pas faire proprement : Office ou refus."""


def modifier_excel(octets, actions):
    archive = Archive(octets, "Excel")
    classeur, feuilles = _excel_feuilles(archive)
    chaines = _excel_chaines(archive)
    partages = archive.xml("xl/sharedStrings.xml", requis=False)
    si_partages = partages.findall(X + "si") if partages is not None else []
    changements, baisses, feuilles_touchees = [], {}, {}
    formules_avant = {}
    for action in actions:
        genre = action.get("type")
        if genre == "remplacer_texte" and not action.get("feuille"):
            # Sans feuille précisée : toutes les feuilles visibles.
            avant, apres = _avant_apres(action)
            total, protegees = 0, []
            for nom, etat, partie, _ in feuilles:
                racine = feuilles_touchees.get(partie)
                if racine is None:
                    racine = archive.xml(partie, requis=False)
                if etat != "visible" or racine is None:
                    continue
                if racine.find(X + "sheetProtection") is not None:
                    protegees.append(nom)
                    continue
                n = sum(_excel_remplacer_dans_cellule(
                    c, si_partages, avant, apres)
                    for c in racine.iter(X + "c"))
                if n:
                    feuilles_touchees[partie] = racine
                    formules_avant.setdefault(partie, _excel_formules(racine))
                total += n
            if not total:
                raise Erreur(
                    f"texte introuvable : « {_court(avant, 60)} »"
                    + (" (feuilles protégées non lues : "
                       + ", ".join(protegees) + ")" if protegees else ""))
            changements.extend({"avant": avant, "apres": apres}
                               for _ in range(total))
            continue
        if genre == "ajouter_feuille":
            nom = str(action.get("nom") or "").strip()
            if not nom or len(nom) > 31 or any(c in nom for c in "[]:*?/\\"):
                raise Erreur("nom de feuille invalide (31 caractères au "
                             "plus, sans []:*?/\\)")
            if any(f[0].lower() == nom.lower() for f in feuilles):
                raise Erreur(f"la feuille « {nom} » existe déjà")
            n = 1
            while archive.a(f"xl/worksheets/sheet{n}.xml"):
                n += 1
            partie = f"xl/worksheets/sheet{n}.xml"
            racine = ET.fromstring(
                f'<worksheet xmlns="{NS_X}"><sheetData/></worksheet>')
            lignes = action.get("lignes") or []
            for i, valeurs in enumerate(lignes, start=1):
                for j, valeur in enumerate(valeurs, start=1):
                    _excel_poser_valeur(
                        _excel_cellule(racine, j, i), valeur)
            archive.poser_xml(partie, racine)
            _type_contenu(archive, partie,
                          "application/vnd.openxmlformats-officedocument."
                          "spreadsheetml.worksheet+xml")
            rid = _ajouter_relation(
                archive, "xl/workbook.xml",
                "http://schemas.openxmlformats.org/officeDocument/2006/"
                "relationships/worksheet", f"worksheets/sheet{n}.xml")
            bloc = classeur.find(X + "sheets")
            sheet = ET.SubElement(bloc, X + "sheet")
            sheet.set("name", nom)
            sheet.set("sheetId", str(max(
                [int(s.get("sheetId") or 0) for s in bloc] + [0]) + 1))
            sheet.set(f"{{{NS_R}}}id", rid)
            feuilles.append((nom, "visible", partie, sheet))
            changements.append({"avant": "", "apres": f"feuille « {nom} »"})
            continue
        nom, etat, partie, _ = _excel_feuille_cible(feuilles, action)
        if partie not in feuilles_touchees:
            racine = archive.xml(partie)
            if racine.find(X + "sheetProtection") is not None:
                raise Erreur(f"feuille « {nom} » protégée : je ne la "
                             "modifie pas")
            feuilles_touchees[partie] = racine
            formules_avant[partie] = _excel_formules(racine)
        racine = feuilles_touchees[partie]
        if genre == "modifier_cellule":
            colonne, numero = _ref_cellule(action.get("cellule"))
            cellule = _excel_cellule(racine, colonne, numero, creer=False)
            avant = _excel_valeur(cellule, chaines) if cellule is not None else ""
            cellule = _excel_cellule(racine, colonne, numero)
            formule = action.get("formule")
            if formule:
                apres = _excel_poser_valeur(cellule, formule, formule=True)
            elif "valeur" in action:
                apres = _excel_poser_valeur(cellule, action["valeur"])
            else:
                raise Erreur("indique la nouvelle valeur de la cellule")
            changements.append({
                "avant": f"{nom}!{action.get('cellule')} = {_court(avant, 60)}",
                "apres": f"{nom}!{action.get('cellule')} = {_court(apres, 60)}"})
        elif genre == "ajouter_lignes":
            lignes = action.get("lignes")
            if not isinstance(lignes, list) or not lignes:
                raise Erreur("indique les lignes à ajouter (liste de listes)")
            donnees = racine.find(X + "sheetData")
            # Dernière ligne écrite : une ligne vide mais colorée ne compte pas.
            derniere = max([int(l.get("r") or 0)
                            for l in donnees.findall(X + "row")
                            if any(len(c) for c in l.findall(X + "c"))]
                           + [0]) if donnees is not None else 0
            apres_ligne = action.get("apres")
            debut = int(apres_ligne) + 1 if apres_ligne else derniere + 1
            if debut <= derniere:
                if not _excel_insertion_simple(
                        archive, classeur, feuilles, feuilles_touchees):
                    raise _BesoinOffice("insertion de lignes au milieu")
                _excel_decaler_refs(racine, ligne_depuis=debut,
                                    dl=len(lignes))
            for i, valeurs in enumerate(lignes):
                for j, valeur in enumerate(valeurs, start=1):
                    cellule = _excel_cellule(racine, j, debut + i)
                    # Même présentation que la ligne du dessus.
                    modele = _excel_cellule(racine, j, debut - 1, creer=False)
                    if modele is not None and modele.get("s") \
                            and not cellule.get("s"):
                        cellule.set("s", modele.get("s"))
                    _excel_poser_valeur(cellule, valeur)
            changements.append({
                "avant": "", "apres": f"{len(lignes)} ligne(s) dans {nom} "
                f"à partir de la ligne {debut}"})
        elif genre == "ajouter_colonnes":
            colonnes = action.get("colonnes")
            if not isinstance(colonnes, list) or not colonnes:
                raise Erreur("indique les colonnes à ajouter")
            derniere = 0
            for cellule in racine.iter(X + "c"):
                try:
                    derniere = max(derniere, _ref_cellule(cellule.get("r"))[0])
                except Erreur:
                    pass
            apres_col = action.get("apres")
            if isinstance(apres_col, str) and apres_col.isalpha():
                debut = _col_numero(apres_col) + 1
            elif apres_col:
                debut = int(apres_col) + 1
            else:
                debut = derniere + 1
            if debut <= derniere:
                if not _excel_insertion_simple(
                        archive, classeur, feuilles, feuilles_touchees):
                    raise _BesoinOffice("insertion de colonnes au milieu")
                _excel_decaler_refs(racine, colonne_depuis=debut,
                                    dc=len(colonnes))
            for j, valeurs in enumerate(colonnes):
                for i, valeur in enumerate(valeurs, start=1):
                    _excel_poser_valeur(
                        _excel_cellule(racine, debut + j, i), valeur)
            changements.append({
                "avant": "", "apres": f"{len(colonnes)} colonne(s) dans "
                f"{nom} à partir de {_col_lettres(debut)}"})
        elif genre == "trier_plage":
            plage = _excel_trier(racine, action, chaines)
            changements.append({"avant": f"{nom}!{plage} non triée",
                                "apres": f"{nom}!{plage} triée"})
        elif genre == "mise_en_forme":
            plage = _excel_mise_en_forme(archive, racine, action)
            changements.append({"avant": f"{nom}!{plage}",
                                "apres": f"{nom}!{plage} mise en forme"})
        elif genre == "remplacer_texte":
            avant, apres = _avant_apres(action)
            total = 0
            for cellule in racine.iter(X + "c"):
                total += _excel_remplacer_dans_cellule(
                    cellule, si_partages, avant, apres)
            if not total:
                raise Erreur(f"texte introuvable dans {nom} : "
                             f"« {_court(avant, 60)} »")
            changements.extend({"avant": avant, "apres": apres}
                               for _ in range(total))
        else:
            raise Erreur(f"action Excel non prise en charge : {genre}")
    for partie, racine in feuilles_touchees.items():
        archive.poser_xml(partie, racine)
        if formules_avant.get(partie, set()) - _excel_formules(racine):
            _excel_oublier_calcul(archive)
    # Excel recalcule à l'ouverture : les formules gardent leur résultat.
    calc = classeur.find(X + "calcPr")
    if calc is None:
        calc = ET.Element(X + "calcPr")
        # Ordre imposé : juste après ces éléments, jamais tout à la fin.
        avant_calc = {X + n for n in _CLASSEUR_AVANT_CALC}
        rang = max([i + 1 for i, e in enumerate(classeur)
                    if e.tag in avant_calc] + [0])
        classeur.insert(rang, calc)
    calc.set("fullCalcOnLoad", "1")
    archive.poser_xml("xl/workbook.xml", classeur)
    return archive.octets(), changements, baisses


# ── PowerPoint ──────────────────────────────────────────────────────────────
P = "{%s}" % NS_P
A = "{%s}" % NS_A


def _ppt_diapos(archive):
    """[(sldId élément, chemin partie)] dans l'ordre de présentation."""
    presentation = archive.xml("ppt/presentation.xml")
    relations = _relations(archive, "ppt/presentation.xml")
    liste = presentation.find(P + "sldIdLst")
    diapos = []
    if liste is not None:
        for sld in liste.findall(P + "sldId"):
            rid = sld.get(f"{{{NS_R}}}id")
            rel = relations.get(rid)
            chemin = _cible("ppt/presentation.xml", rel[1]) if rel else ""
            diapos.append((sld, chemin))
    return presentation, diapos


def _ppt_texte_diapo(archive, partie):
    racine = archive.xml(partie, requis=False)
    if racine is None:
        return "", ""
    titre = ""
    for sp in racine.iter(P + "sp"):
        ph = sp.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
        if ph is not None and ph.get("type") in ("title", "ctrTitle"):
            titre = _texte_noeuds(sp, A + "t")
            break
    return titre, _texte_noeuds(racine, A + "t")


def inspecter_ppt(chemin, octets):
    archive = Archive(octets, "PowerPoint")
    _, diapos = _ppt_diapos(archive)
    info = _inspection_base("powerpoint", chemin, octets)
    info["diapositives"] = len(diapos)
    noms = archive.noms()
    info["images"] = _compter(noms, "ppt/media/")
    info["graphiques"] = _compter(noms, "ppt/charts/")
    info["objets"] = _compter(noms, "ppt/embeddings/")
    info["notes"] = _compter(noms, "ppt/notesSlides/")
    info["commentaires"] = _compter(noms, "ppt/comments/")
    info["macros"] = any(n.endswith("vbaProject.bin") for n in noms)
    presentation = archive.xml("ppt/presentation.xml")
    if presentation.find(P + "modifyVerifier") is not None:
        info["protection"] = "présentation protégée"
    textes = []
    for i, (_, partie) in enumerate(diapos, start=1):
        titre, texte = _ppt_texte_diapo(archive, partie)
        if titre:
            info["titres"].append(_court(titre, 80))
        textes.append(f"diapositive {i} : {texte}")
    info["apercu"] = _court(" ".join(textes), 600)
    info["_texte"] = "\n\n".join(textes)
    return info


def _ppt_numero(action, total, cle="diapo"):
    numero = action.get(cle) or action.get("diapositive")
    if not isinstance(numero, int) or not 1 <= numero <= total:
        raise Erreur(f"diapositive introuvable (1 à {total})")
    return numero


def _ppt_orphelins(archive, parties_retirees):
    """Retire les parties devenues orphelines (notes, médias, graphiques)
    après le retrait d'une diapositive, si plus rien ne les référence."""
    candidates = set()
    for partie in parties_retirees:
        for rid, (_, cible) in _relations(archive, partie).items():
            if cible and "://" not in cible:
                candidates.add(_cible(partie, cible))
    for partie in parties_retirees:
        dossier, base = os.path.split(partie)
        archive.retirer(f"{dossier}/_rels/{base}.rels")
        archive.retirer(partie)
        _retirer_type_contenu(archive, partie)
    # Cibles encore référencées par une relation restante ?
    referencees = set()
    for nom in archive.noms():
        if nom.endswith(".rels"):
            proprietaire = nom.replace("/_rels/", "/")[:-5] \
                if "/_rels/" in nom else ""
            racine = archive.xml(nom, requis=False)
            if racine is None:
                continue
            for rel in racine:
                cible = rel.get("Target") or ""
                if cible and "://" not in cible:
                    referencees.add(_cible(proprietaire, cible))
    for candidate in candidates:
        if candidate not in referencees and archive.a(candidate) \
                and not candidate.startswith(
                    ("ppt/slideLayouts/", "ppt/slideMasters/",
                     "ppt/notesMasters/", "ppt/theme/")):
            _ppt_orphelins(archive, [candidate])


def _ppt_note(archive, partie_diapo, texte):
    relations = _relations(archive, partie_diapo)
    partie_note = None
    for rid, (type_rel, cible) in relations.items():
        if type_rel.endswith("/notesSlide"):
            partie_note = _cible(partie_diapo, cible)
    if partie_note and archive.a(partie_note):
        racine = archive.xml(partie_note)
        avant = []
        for sp in racine.iter(P + "sp"):
            ph = sp.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
            if ph is not None and ph.get("type") == "sldNum":
                continue
            if ph is not None and ph.get("type") in ("body", None) \
                    or ph is None:
                avant.append(_texte_noeuds(sp, A + "t"))
        # Écrire dans la zone de texte de la note (placeholder body).
        cible_sp = None
        for sp in racine.iter(P + "sp"):
            ph = sp.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
            if ph is not None and ph.get("type") == "body":
                cible_sp = sp
                break
        if cible_sp is None:
            raise _BesoinOffice("note sans zone de texte")
        paragraphes = list(cible_sp.iter(A + "p"))
        if not paragraphes:
            raise _BesoinOffice("note sans paragraphe")
        premier = paragraphes[0]
        noeuds = list(premier.iter(A + "t"))
        if noeuds:
            noeuds[0].text = texte
            for noeud in noeuds[1:]:
                noeud.text = ""
        else:
            r = ET.SubElement(premier, A + "r")
            t = ET.SubElement(r, A + "t")
            t.text = texte
        for p in paragraphes[1:]:
            for noeud in p.iter(A + "t"):
                noeud.text = ""
        archive.poser_xml(partie_note, racine)
        return " ".join(a for a in avant if a)
    # Pas encore de note : créer la partie et ses relations.
    presentation_rels = _relations(archive, "ppt/presentation.xml")
    notes_master = None
    for rid, (type_rel, cible) in presentation_rels.items():
        if type_rel.endswith("/notesMaster"):
            notes_master = _cible("ppt/presentation.xml", cible)
    if not notes_master:
        raise _BesoinOffice("création d'une note sans modèle de notes")
    n = 1
    while archive.a(f"ppt/notesSlides/notesSlide{n}.xml"):
        n += 1
    partie_note = f"ppt/notesSlides/notesSlide{n}.xml"
    racine = ET.fromstring(
        f'<p:notes xmlns:p="{NS_P}" xmlns:a="{NS_A}" xmlns:r="{NS_R}">'
        '<p:cSld><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/>'
        '</p:nvGrpSpPr><p:grpSpPr/>'
        '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes"/>'
        '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
        '<p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>'
        '<p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r>'
        '<a:t></a:t></a:r></a:p></p:txBody></p:sp>'
        '</p:spTree></p:cSld></p:notes>')
    racine.find(f".//{A}t").text = texte
    archive.poser_xml(partie_note, racine)
    _type_contenu(archive, partie_note,
                  "application/vnd.openxmlformats-officedocument."
                  "presentationml.notesSlide+xml")
    _ajouter_relation(
        archive, partie_note,
        "http://schemas.openxmlformats.org/officeDocument/2006/"
        "relationships/notesMaster",
        "../notesMasters/" + os.path.basename(notes_master))
    _ajouter_relation(
        archive, partie_note,
        "http://schemas.openxmlformats.org/officeDocument/2006/"
        "relationships/slide", "../slides/" + os.path.basename(partie_diapo))
    _ajouter_relation(
        archive, partie_diapo,
        "http://schemas.openxmlformats.org/officeDocument/2006/"
        "relationships/notesSlide", f"../notesSlides/notesSlide{n}.xml")
    return ""


_P14 = "{http://schemas.microsoft.com/office/powerpoint/2010/main}"


def _ppt_sections(presentation, id_, nouveau=None):
    """Sections de la présentation : retire la diapositive id_, ou ajoute
    « nouveau » après elle. Une section qui cite une diapositive absente
    fait afficher « réparer » par PowerPoint."""
    for liste in presentation.iter(_P14 + "sldIdLst"):
        for i, el in enumerate(list(liste)):
            if el.get("id") == id_:
                if nouveau is None:
                    liste.remove(el)
                else:
                    ajout = ET.Element(_P14 + "sldId")
                    ajout.set("id", nouveau)
                    liste.insert(i + 1, ajout)
                break


def _ppt_diaporamas(presentation, rid):
    """Diaporamas personnalisés : retire la diapositive disparue."""
    for liste in presentation.iter(P + "sldLst"):
        for el in list(liste):
            if el.get(f"{{{NS_R}}}id") == rid:
                liste.remove(el)


def modifier_ppt(octets, actions):
    archive = Archive(octets, "PowerPoint")
    presentation, diapos = _ppt_diapos(archive)
    if presentation.find(P + "modifyVerifier") is not None:
        raise Erreur("présentation protégée : je ne la modifie pas")
    changements, baisses = [], {}
    for action in actions:
        genre = action.get("type")
        presentation, diapos = _ppt_diapos(archive)
        if genre in ("remplacer_texte", "modifier_texte"):
            avant, apres = _avant_apres(action)
            cibles = diapos
            if action.get("diapo") or action.get("diapositive"):
                numero = _ppt_numero(action, len(diapos))
                cibles = [diapos[numero - 1]]
            total = 0
            for _, partie in cibles:
                racine = archive.xml(partie)
                for p in racine.iter(A + "p"):
                    total += _remplacer_dans_paragraphe(p, A + "t",
                                                        avant, apres)
                archive.poser_xml(partie, racine)
            if not total:
                raise Erreur(f"texte introuvable : « {_court(avant, 60)} »")
            changements.extend({"avant": avant, "apres": apres}
                               for _ in range(total))
        elif genre == "modifier_note":
            numero = _ppt_numero(action, len(diapos))
            texte = _texte_action(action)
            avant = _ppt_note(archive, diapos[numero - 1][1], texte)
            changements.append({
                "avant": f"note diapo {numero} : {_court(avant, 60)}",
                "apres": f"note diapo {numero} : {_court(texte, 60)}"})
        elif genre == "deplacer_diapo":
            de = _ppt_numero(action, len(diapos), "de")
            vers = _ppt_numero(action, len(diapos), "vers")
            liste = presentation.find(P + "sldIdLst")
            element = diapos[de - 1][0]
            liste.remove(element)
            liste.insert(vers - 1, element)
            archive.poser_xml("ppt/presentation.xml", presentation)
            changements.append({"avant": f"diapositive {de}",
                                "apres": f"diapositive en position {vers}"})
        elif genre == "dupliquer_diapo":
            numero = _ppt_numero(action, len(diapos))
            _, partie = diapos[numero - 1]
            n = 1
            while archive.a(f"ppt/slides/slide{n}.xml"):
                n += 1
            nouvelle = f"ppt/slides/slide{n}.xml"
            archive.poser(nouvelle, archive.lire(partie))
            _type_contenu(archive, nouvelle,
                          "application/vnd.openxmlformats-officedocument."
                          "presentationml.slide+xml")
            # Relations de la copie : mêmes cibles, sauf la note (copiée).
            dossier, base = os.path.split(partie)
            rels_source = archive.xml(f"{dossier}/_rels/{base}.rels",
                                      requis=False)
            if rels_source is not None:
                rels = copy.deepcopy(rels_source)
                for rel in list(rels):
                    if (rel.get("Type") or "").endswith("/comments"):
                        rels.remove(rel)    # commentaires : une seule diapo
                        continue
                    if (rel.get("Type") or "").endswith("/notesSlide"):
                        note_source = _cible(partie, rel.get("Target") or "")
                        m = 1
                        while archive.a(f"ppt/notesSlides/notesSlide{m}.xml"):
                            m += 1
                        note_copie = f"ppt/notesSlides/notesSlide{m}.xml"
                        archive.poser(note_copie, archive.lire(note_source))
                        _type_contenu(
                            archive, note_copie,
                            "application/vnd.openxmlformats-officedocument."
                            "presentationml.notesSlide+xml")
                        rel.set("Target", f"../notesSlides/notesSlide{m}.xml")
                        # Relations de la note copiée (modèle + diapo).
                        nd, nb = os.path.split(note_source)
                        nrels = archive.xml(f"{nd}/_rels/{nb}.rels",
                                            requis=False)
                        if nrels is not None:
                            nrels = copy.deepcopy(nrels)
                            for nrel in nrels:
                                if (nrel.get("Type") or "").endswith("/slide"):
                                    nrel.set("Target",
                                             f"../slides/slide{n}.xml")
                            archive.poser(
                                f"ppt/notesSlides/_rels/notesSlide{m}.xml.rels",
                                _serialiser(nrels))
                archive.poser(f"ppt/slides/_rels/slide{n}.xml.rels",
                              _serialiser(rels))
            rid = _ajouter_relation(
                archive, "ppt/presentation.xml",
                "http://schemas.openxmlformats.org/officeDocument/2006/"
                "relationships/slide", f"slides/slide{n}.xml")
            liste = presentation.find(P + "sldIdLst")
            nouvel_id = max([int(s.get("id") or 255) for s in liste]
                            + [255]) + 1
            sld = ET.Element(P + "sldId")
            sld.set("id", str(nouvel_id))
            sld.set(f"{{{NS_R}}}id", rid)
            liste.insert(numero, sld)
            _ppt_sections(presentation, diapos[numero - 1][0].get("id"),
                          str(nouvel_id))
            archive.poser_xml("ppt/presentation.xml", presentation)
            changements.append({"avant": f"diapositive {numero}",
                                "apres": f"diapositive {numero} dupliquée"})
        elif genre == "retirer_diapo":
            numero = _ppt_numero(action, len(diapos))
            if len(diapos) <= 1:
                raise Erreur("impossible de retirer la seule diapositive")
            element, partie = diapos[numero - 1]
            rid = element.get(f"{{{NS_R}}}id")
            liste = presentation.find(P + "sldIdLst")
            liste.remove(element)
            _ppt_sections(presentation, element.get("id"))
            _ppt_diaporamas(presentation, rid)
            archive.poser_xml("ppt/presentation.xml", presentation)
            _retirer_relation(archive, "ppt/presentation.xml", rid)
            avant_noms = archive.noms()
            _ppt_orphelins(archive, [partie])
            for nom in archive.noms():
                if re.fullmatch(r"ppt/slides/_rels/[^/]+\.rels", nom) and any(
                        _cible("ppt/slides/x", rel.get("Target") or "")
                        == partie for rel in archive.xml(nom)):
                    raise Erreur(
                        f"une autre diapositive a un lien vers la {numero} : "
                        "retire ce lien d'abord dans PowerPoint")
            baisses["diapositives"] = baisses.get("diapositives", 0) + 1
            for compteur, prefixe in (
                    ("images", "ppt/media/"), ("notes", "ppt/notesSlides/"),
                    ("graphiques", "ppt/charts/"),
                    ("objets", "ppt/embeddings/"),
                    ("commentaires", "ppt/comments/")):
                baisse = _compter(avant_noms, prefixe) \
                    - _compter(archive.noms(), prefixe)
                if baisse > 0:
                    baisses[compteur] = baisses.get(compteur, 0) + baisse
            changements.append({"avant": f"diapositive {numero}",
                                "apres": "diapositive retirée"})
        else:
            raise Erreur(f"action PowerPoint non prise en charge : {genre}")
    return archive.octets(), changements, baisses


# ── PDF ─────────────────────────────────────────────────────────────────────
def _pdf_lecteur(octets):
    try:
        import pypdf
    except ImportError:
        raise Erreur("pypdf absent : PDF indisponible")
    try:
        lecteur = pypdf.PdfReader(io.BytesIO(octets))
    except Exception:
        raise Erreur("PDF abîmé ou illisible : je ne le modifie pas")
    if lecteur.is_encrypted:
        try:
            ouvert = lecteur.decrypt("")
        except Exception:
            ouvert = 0
        if not ouvert:
            raise Erreur("PDF protégé par un mot de passe : je ne peux pas "
                         "le lire, et je ne te demanderai jamais le mot de "
                         "passe ici")
    if len(lecteur.pages) > 5000:
        raise Erreur("PDF trop gros (5000 pages au plus)")
    return lecteur


def inspecter_pdf(chemin, octets):
    lecteur = _pdf_lecteur(octets)
    info = _inspection_base("pdf", chemin, octets)
    info["pages"] = len(lecteur.pages)
    textes, images, commentaires = [], 0, 0
    for i, page in enumerate(lecteur.pages, start=1):
        try:
            texte = page.extract_text() or ""
        except Exception:
            texte = ""
        textes.append(f"page {i} :\n{texte}" if texte.strip()
                      else f"page {i} : scannée, sans texte")
        try:
            images += len(page.images)
        except Exception:
            pass
        annotations = page.get("/Annots")
        if annotations:
            commentaires += len(annotations)
    info["images"] = images
    info["commentaires"] = commentaires
    try:
        champs = lecteur.get_fields() or {}
    except Exception:
        champs = {}
    info["formulaire"] = sorted(champs)
    try:
        titres = []
        def parcourir(elements):
            for el in elements:
                if isinstance(el, list):
                    parcourir(el)
                elif getattr(el, "title", None):
                    titres.append(str(el.title))
        parcourir(lecteur.outline)
        info["titres"] = titres[:50]
    except Exception:
        pass
    info["apercu"] = _court(" ".join(textes), 600)
    info["_texte"] = "\n\n".join(textes)
    return info


def _pdf_pages(action, total, cle="pages"):
    brut = action.get(cle)
    pages = []
    if isinstance(brut, str):
        for morceau in brut.split(","):
            morceau = morceau.strip()
            if "-" in morceau:
                debut, fin = morceau.split("-", 1)
                pages.extend(range(int(debut), int(fin) + 1))
            elif morceau:
                pages.append(int(morceau))
    elif isinstance(brut, list):
        pages = [int(p) for p in brut]
    elif isinstance(brut, int):
        pages = [brut]
    if not pages or any(not 1 <= p <= total for p in pages):
        raise Erreur(f"pages introuvables (le PDF en a {total})")
    return pages


def _pdf_numeroter(writer, format_texte="{page} / {total}"):
    """Numéro en bas de chaque page, sans dépendance : petit contenu PDF
    dessiné à la main, fusionné par pypdf."""
    import pypdf
    from pypdf.generic import (DecodedStreamObject, DictionaryObject,
                               NameObject, NumberObject, TextStringObject)
    total = len(writer.pages)
    for i, page in enumerate(writer.pages, start=1):
        texte = format_texte.replace("{page}", str(i)) \
            .replace("{total}", str(total))
        largeur = float(page.mediabox.width)
        x = max(24.0, largeur / 2 - 3 * len(texte))
        contenu = (f"BT /F1 9 Tf {x:.1f} 24 Td "
                   f"({texte.replace(chr(92), chr(92) * 2).replace('(', chr(92) + '(').replace(')', chr(92) + ')')}) Tj ET")
        vierge = pypdf.PageObject.create_blank_page(
            width=float(page.mediabox.width),
            height=float(page.mediabox.height))
        flux = DecodedStreamObject()
        flux.set_data(contenu.encode("latin-1", errors="replace"))
        police = DictionaryObject()
        police.update({NameObject("/Type"): NameObject("/Font"),
                       NameObject("/Subtype"): NameObject("/Type1"),
                       NameObject("/BaseFont"): NameObject("/Helvetica")})
        ressources = DictionaryObject()
        polices = DictionaryObject()
        polices[NameObject("/F1")] = writer._add_object(police)
        ressources[NameObject("/Font")] = polices
        vierge[NameObject("/Resources")] = ressources
        vierge[NameObject("/Contents")] = writer._add_object(flux)
        page.merge_page(vierge)


def modifier_pdf(octets, actions, autres_fichiers=()):
    import pypdf
    lecteur = _pdf_lecteur(octets)
    total = len(lecteur.pages)
    writer = pypdf.PdfWriter()
    writer.clone_document_from_reader(lecteur)
    changements, baisses = [], {}
    for action in actions:
        genre = action.get("type")
        if genre == "remplacer_texte":
            raise Erreur("on ne réécrit pas les phrases d'un PDF : "
                         "repars du Word d'origine s'il existe, je le "
                         "modifierai puis je le rendrai en PDF")
        elif genre == "fusionner":
            ajoutees = 0
            for autre in autres_fichiers:
                lecteur2 = _pdf_lecteur(autre)
                writer.append_pages_from_reader(lecteur2)
                ajoutees += len(lecteur2.pages)
            if not ajoutees:
                raise Erreur("indique les PDF à fusionner (fichiers)")
            changements.append({"avant": f"{total} page(s)",
                                "apres": f"{total + ajoutees} page(s) "
                                         "après fusion"})
            total += ajoutees
        elif genre == "extraire_pages":
            pages = _pdf_pages(action, len(writer.pages))
            baisses["pages"] = len(writer.pages) - len(pages)
            baisses["images"] = baisses["commentaires"] = 10 ** 9
            for p in sorted(set(range(1, len(writer.pages) + 1))
                            - set(pages), reverse=True):
                writer.remove_page(p - 1)
            if pages != sorted(pages):
                ordre = [writer.pages[sorted(pages).index(p)]
                         for p in pages]
                for i in range(len(writer.pages) - 1, -1, -1):
                    writer.remove_page(i)
                for page in ordre:
                    writer.add_page(page)
            changements.append({"avant": f"{total} page(s)",
                                "apres": f"pages {pages} extraites"})
            total = len(pages)
        elif genre == "tourner_pages":
            pages = _pdf_pages(action, len(writer.pages))
            degres = int(action.get("degres") or 90) % 360
            if degres not in (90, 180, 270):
                raise Erreur("rotation de 90, 180 ou 270 degrés")
            for p in pages:
                writer.pages[p - 1].rotate(degres)
            changements.append({"avant": f"pages {pages}",
                                "apres": f"pages {pages} tournées de "
                                         f"{degres}°"})
        elif genre == "deplacer_page":
            de = _pdf_pages(action, len(writer.pages), "de")[0]
            vers = _pdf_pages(action, len(writer.pages), "vers")[0]
            page = writer.pages[de - 1]
            writer.remove_page(de - 1)
            writer.insert_page(page, vers - 1)
            changements.append({"avant": f"page {de}",
                                "apres": f"page en position {vers}"})
        elif genre == "retirer_pages":
            pages = set(_pdf_pages(action, len(writer.pages)))
            if len(pages) >= len(writer.pages):
                raise Erreur("impossible de retirer toutes les pages")
            baisses["pages"] = baisses.get("pages", 0) + len(pages)
            baisses["images"] = baisses["commentaires"] = 10 ** 9
            for p in sorted(pages, reverse=True):
                writer.remove_page(p - 1)
            changements.append({"avant": f"{total} page(s)",
                                "apres": f"pages {sorted(pages)} retirées"})
            total -= len(pages)
        elif genre == "remplir_formulaire":
            champs = action.get("champs")
            if not isinstance(champs, dict) or not champs:
                raise Erreur("indique les champs du formulaire à remplir")
            connus = set((lecteur.get_fields() or {}).keys())
            inconnus = [c for c in champs if c not in connus]
            if inconnus:
                raise Erreur("champ(s) introuvable(s) dans le formulaire : "
                             + ", ".join(inconnus)
                             + (" ; champs présents : "
                                + ", ".join(sorted(connus)) if connus
                                else " ; ce PDF n'a pas de formulaire"))
            for page in writer.pages:
                writer.update_page_form_field_values(
                    page, {k: str(v) for k, v in champs.items()},
                    auto_regenerate=False)
            try:
                writer.set_need_appearances_writer(True)
            except Exception:
                pass
            for nom_champ, valeur in champs.items():
                changements.append({"avant": f"{nom_champ} : (vide)",
                                    "apres": f"{nom_champ} : {_court(valeur, 60)}"})
        elif genre == "numeroter":
            _pdf_numeroter(writer, str(action.get("format")
                                       or "{page} / {total}"))
            changements.append({"avant": "pages sans numéro",
                                "apres": "pages numérotées"})
        else:
            raise Erreur(f"action PDF non prise en charge : {genre}")
    sortie = io.BytesIO()
    writer.write(sortie)
    return sortie.getvalue(), changements, baisses


# ── Textes ──────────────────────────────────────────────────────────────────
def _decoder_texte(octets):
    """(texte, encodage, BOM) : UTF-8, UTF-8 BOM, UTF-16 BOM, Windows-1252."""
    if octets.startswith(b"\xef\xbb\xbf"):
        try:
            return octets[3:].decode("utf-8"), "utf-8", b"\xef\xbb\xbf"
        except UnicodeDecodeError:
            raise Erreur("fichier texte abîmé (UTF-8 illisible)")
    if octets.startswith(b"\xff\xfe") or octets.startswith(b"\xfe\xff"):
        try:
            return octets.decode("utf-16"), "utf-16", b""
        except UnicodeDecodeError:
            raise Erreur("fichier texte abîmé (UTF-16 illisible)")
    try:
        return octets.decode("utf-8"), "utf-8", b""
    except UnicodeDecodeError:
        pass
    try:
        return octets.decode("cp1252"), "cp1252", b""
    except UnicodeDecodeError:
        raise Erreur("fichier texte illisible (encodage inconnu)")


def _fin_de_ligne(texte):
    if "\r\n" in texte:
        return "\r\n"
    if "\r" in texte:
        return "\r"
    return "\n"


def inspecter_texte(chemin, octets):
    if b"\x00" in octets and not octets.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise Erreur("fichier binaire inconnu : je ne le modifie pas")
    texte, encodage, _ = _decoder_texte(octets)
    info = _inspection_base("texte", chemin, octets)
    info["encodage"] = encodage
    info["lignes"] = len(texte.splitlines())
    info["paragraphes"] = len([p for p in texte.split("\n\n") if p.strip()])
    info["titres"] = [_court(l.lstrip("# ").strip(), 80)
                      for l in texte.splitlines()
                      if l.lstrip().startswith("#")][:50]
    info["apercu"] = _court(texte, 600)
    info["_texte"] = texte
    return info


def modifier_texte(octets, actions, extension="txt"):
    texte, encodage, bom = _decoder_texte(octets)
    fin = _fin_de_ligne(texte)
    changements = []
    for action in actions:
        genre = action.get("type")
        if genre == "remplacer_texte":
            avant, apres = _avant_apres(action)
            # Les fins de ligne du texte cherché suivent celles du fichier.
            avant_f = avant.replace("\r\n", "\n").replace("\n", fin)
            apres_f = apres.replace("\r\n", "\n").replace("\n", fin)
            total = texte.count(avant_f)
            if not total:
                raise Erreur(f"texte introuvable : « {_court(avant, 60)} »")
            texte = texte.replace(avant_f, apres_f)
            changements.extend({"avant": avant, "apres": apres}
                               for _ in range(total))
        elif genre in ("ajouter_texte", "ajouter_paragraphe", "ajouter_ligne"):
            ajout = _texte_action(action).replace("\r\n", "\n") \
                .replace("\n", fin)
            if action.get("position") == "debut":
                texte = ajout + fin + texte
            else:
                if texte and not texte.endswith(("\n", "\r")):
                    texte += fin
                texte += ajout + fin
            changements.append({"avant": "", "apres": _court(ajout)})
        elif genre == "modifier_ligne":
            numero = action.get("ligne")
            nouveau = _texte_action(action)
            lignes = texte.split(fin) if fin in texte else texte.split("\n")
            if not isinstance(numero, int) or not 1 <= numero <= len(lignes):
                raise Erreur(f"ligne introuvable (le fichier en a "
                             f"{len(lignes)})")
            avant = lignes[numero - 1]
            lignes[numero - 1] = nouveau
            texte = fin.join(lignes)
            changements.append({"avant": _court(avant),
                                "apres": _court(nouveau)})
        else:
            raise Erreur(f"action texte non prise en charge : {genre}")
    if extension == "json":
        try:
            json.loads(texte)
        except ValueError:
            raise Erreur("le résultat ne serait plus du JSON valide : "
                         "rien n'est écrit")
    if extension == "xml":
        _xml_sur(texte.encode("utf-8"), "fichier XML")
    try:
        return bom + texte.encode(encodage), changements, {}
    except UnicodeEncodeError:
        raise Erreur(f"un caractère nouveau ne tient pas dans l'encodage "
                     f"du fichier ({encodage}) : rien n'est écrit")


# ── Microsoft Office caché (COM par PowerShell) ─────────────────────────────
# Cherché seulement au moment du besoin, jamais au démarrage. Chemins et
# textes passent par un fichier JSON temporaire, jamais collés dans la
# commande PowerShell (un nom avec $(...) ou une apostrophe n'exécute rien).
_APPS_OFFICE = {"word": "Word", "excel": "Excel", "powerpoint": "PowerPoint"}
_PROGIDS = {"word": "Word.Application", "excel": "Excel.Application",
            "powerpoint": "PowerPoint.Application"}
_detecteur_office = None      # injectable par les tests (faux Office)
_executeur_com = None         # injectable par les tests (faux moteur COM)


def office_disponible():
    """{word, excel, powerpoint} : Office installé ? (registre Windows)."""
    if _detecteur_office is not None:
        return _detecteur_office()
    resultat = {cle: False for cle in _APPS_OFFICE}
    if os.name != "nt":
        return resultat
    try:
        import winreg
    except ImportError:
        return resultat
    for cle, progid in _PROGIDS.items():
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,
                                progid + r"\CLSID"):
                resultat[cle] = True
        except OSError:
            pass
    return resultat


_SCRIPT_COM = r"""
$ErrorActionPreference = 'Stop'
$demande = Get-Content -LiteralPath $args[0] -Raw -Encoding UTF8 | ConvertFrom-Json
$app = $null; $doc = $null
$manque = [System.Type]::Missing
$notre = $false; $liens = $null
$processus = @{word='WINWORD'; excel='EXCEL'; powerpoint='POWERPNT'}[$demande.application]
function Lire-Pids { @(Get-Process -Name $processus -ErrorAction SilentlyContinue | ForEach-Object { $_.Id }) }
$pidsAvant = Lire-Pids
# Seule une instance nee ici est pilotee puis fermee, jamais celle de l'utilisateur.
function Noter-Pid {
  $nes = @(Lire-Pids | Where-Object { $pidsAvant -notcontains $_ })
  if ($nes.Count -lt 1) { throw 'INSTANCE_UTILISATEUR' }
  $script:notre = $true
  [System.IO.File]::WriteAllText($demande.fichier_pid, [string]$nes[0])
}
function Trouver-Feuille($action) {
  if ($action.feuille) { return $doc.Worksheets.Item([string]$action.feuille) }
  foreach ($f in $doc.Worksheets) { if ($f.Visible -eq -1) { return $f } }
}
function Lire-Colonne($feuille, $valeur) {
  if ([string]$valeur -match '^[A-Za-z]+$') { return $feuille.Range([string]$valeur + '1').Column }
  return [int]$valeur
}
try {
  if ($demande.application -eq 'word') {
    $app = New-Object -ComObject Word.Application
    Noter-Pid
    $app.Visible = $false
    $app.DisplayAlerts = 0
    $app.AutomationSecurity = 3
    try { $liens = $app.Options.UpdateLinksAtOpen; $app.Options.UpdateLinksAtOpen = $false } catch { }
    # Mot de passe factice : ignore si le fichier est libre, erreur claire
    # sinon, au lieu d'une fenetre cachee qui attend.
    $doc = $app.Documents.Open($demande.source, $false, $false, $false, 'x')
    foreach ($action in $demande.actions) {
      if ($action.type -eq 'remplacer_texte') {
        $cherche = $doc.Content.Find
        $cherche.ClearFormatting()
        [void]$cherche.Execute($action.avant, $false, $false, $false, $false,
          $false, $true, 1, $false, $action.apres, 2)
      }
    }
    if ($demande.format_sortie -eq 'pdf') {
      $doc.SaveAs2($demande.cible, 17)
    } elseif ($demande.macro) {
      $doc.SaveAs2($demande.cible, 13)
    } else {
      $doc.SaveAs2($demande.cible, 12)
    }
  } elseif ($demande.application -eq 'excel') {
    $app = New-Object -ComObject Excel.Application
    Noter-Pid
    $app.Visible = $false
    $app.DisplayAlerts = $false
    $app.AutomationSecurity = 3
    $doc = $app.Workbooks.Open($demande.source, 0, $false, $manque, 'x')
    foreach ($action in $demande.actions) {
      if ($action.type -eq 'remplacer_texte') {
        foreach ($feuille in $doc.Worksheets) {
          [void]$feuille.Cells.Replace($action.avant, $action.apres, 2)
        }
      } elseif ($action.type -eq 'modifier_cellule') {
        $case = (Trouver-Feuille $action).Range([string]$action.cellule)
        if ($action.formule_excel) { $case.Formula = [string]$action.formule_excel }
        else { $case.Value2 = $action.valeur }
      } elseif ($action.type -eq 'trier_plage') {
        $feuille = Trouver-Feuille $action
        $plage = $feuille.Range([string]$action.plage)
        $rang = $plage.Column
        if ($action.colonne) { $rang = Lire-Colonne $feuille $action.colonne }
        $cle = $feuille.Cells.Item($plage.Row, $rang)
        $ordre = 1; if ([string]$action.sens -like 'd*c*') { $ordre = 2 }
        $entete = 2; if ($action.entete) { $entete = 1 }
        [void]$plage.Sort($cle, $ordre, $manque, $manque, 1, $manque, 1, $entete)
      } elseif ($action.type -eq 'ajouter_lignes') {
        $feuille = Trouver-Feuille $action
        $zone = $feuille.UsedRange
        $apres = $zone.Row + $zone.Rows.Count - 1
        if ($action.apres) {
          $apres = [int]$action.apres
          for ($i = 0; $i -lt $action.lignes.Count; $i++) { [void]$feuille.Rows.Item($apres + 1).Insert() }
        }
        for ($i = 0; $i -lt $action.lignes.Count; $i++) {
          for ($j = 0; $j -lt $action.lignes[$i].Count; $j++) {
            $feuille.Cells.Item($apres + 1 + $i, $j + 1).Value2 = $action.lignes[$i][$j]
          }
        }
      } elseif ($action.type -eq 'ajouter_colonnes') {
        $feuille = Trouver-Feuille $action
        $zone = $feuille.UsedRange
        $apres = $zone.Column + $zone.Columns.Count - 1
        if ($action.apres) {
          $apres = Lire-Colonne $feuille $action.apres
          for ($j = 0; $j -lt $action.colonnes.Count; $j++) { [void]$feuille.Columns.Item($apres + 1).Insert() }
        }
        for ($j = 0; $j -lt $action.colonnes.Count; $j++) {
          for ($i = 0; $i -lt $action.colonnes[$j].Count; $i++) {
            $feuille.Cells.Item($i + 1, $apres + 1 + $j).Value2 = $action.colonnes[$j][$i]
          }
        }
      }
    }
    if ($demande.macro) { $doc.SaveAs($demande.cible, 52) }
    else { $doc.SaveAs($demande.cible, 51) }
  } else {
    # PowerPoint n'a qu'une instance : ouvert, ce serait celle de l'utilisateur.
    if ($pidsAvant.Count -gt 0) { throw 'POWERPOINT_OUVERT' }
    $app = New-Object -ComObject PowerPoint.Application
    Noter-Pid
    $app.DisplayAlerts = 1
    try { $app.AutomationSecurity = 3 } catch { }
    $doc = $app.Presentations.Open($demande.source, 0, 0, 0)
    foreach ($action in $demande.actions) {
      if ($action.type -eq 'remplacer_texte') {
        foreach ($diapo in $doc.Slides) {
          foreach ($forme in $diapo.Shapes) {
            if ($forme.HasTextFrame -and $forme.TextFrame.HasText) {
              $texte = $forme.TextFrame.TextRange
              $position = 0
              while ($true) {
                $fait = $texte.Replace([string]$action.avant, [string]$action.apres, $position, -1, 0)
                if ($fait -eq $null) { break }
                $position = $fait.Start + $fait.Length - 1
              }
            }
          }
        }
      } elseif ($action.type -eq 'modifier_note') {
        $diapo = $doc.Slides.Item([int]$action.diapo)
        foreach ($forme in $diapo.NotesPage.Shapes) {
          if ($forme.HasTextFrame -and $forme.PlaceholderFormat.Type -eq 2) {
            $forme.TextFrame.TextRange.Text = $action.texte
          }
        }
      }
    }
    if ($demande.macro) { $doc.SaveAs($demande.cible, 25) }
    else { $doc.SaveAs($demande.cible, 24) }
  }
  [System.IO.File]::WriteAllText($demande.fichier_resultat, '{"ok":true}')
} catch {
  $message = $_.Exception.Message
  [System.IO.File]::WriteAllText($demande.fichier_resultat,
    (@{ok=$false; erreur=$message} | ConvertTo-Json -Compress))
} finally {
  if ($doc -ne $null) {
    try { $doc.Close($false) } catch { }
    try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($doc) } catch { }
  }
  if ($app -ne $null) {
    if ($liens -ne $null) { try { $app.Options.UpdateLinksAtOpen = $liens } catch { } }
    if ($notre) { try { $app.Quit() } catch { } }
    try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) } catch { }
  }
}
"""


def _tuer_pid(pid):
    """Ferme la seule instance Office ouverte par nous (son PID)."""
    if not pid:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(int(pid)), "/F"],
                           capture_output=True, timeout=10,
                           creationflags=CREATE_NO_WINDOW)
        else:
            os.kill(int(pid), 9)
    except Exception:
        pass


def _executer_com(demande_com, delai=DELAI_COM):
    """Lance PowerShell caché ; 60 s au plus, puis fermeture de la seule
    instance Office ouverte (PID écrit par le script)."""
    if _executeur_com is not None:
        return _executeur_com(demande_com, delai)
    dossier = os.path.join(dossier_donnees(), "fichiers-office-tmp")
    os.makedirs(dossier, exist_ok=True)
    fd, fichier_json = tempfile.mkstemp(prefix="com-", suffix=".json",
                                        dir=dossier)
    fd2, fichier_script = tempfile.mkstemp(prefix="com-", suffix=".ps1",
                                           dir=dossier)
    demande_com = dict(demande_com)
    demande_com["fichier_pid"] = fichier_json + ".pid"
    demande_com["fichier_resultat"] = fichier_json + ".resultat"
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(demande_com, f, ensure_ascii=False)
        with os.fdopen(fd2, "w", encoding="utf-8") as f:
            f.write(_SCRIPT_COM)
        powershell = shutil.which("powershell.exe") or "powershell.exe"
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = CREATE_NO_WINDOW
        try:
            subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive",
                 "-ExecutionPolicy", "Bypass", "-File", fichier_script,
                 fichier_json],
                capture_output=True, timeout=delai, **kwargs)
        except subprocess.TimeoutExpired:
            pid = _lire_pid(demande_com["fichier_pid"])
            _tuer_pid(pid)
            raise Erreur("Microsoft Office n'a pas répondu en 60 secondes : "
                         "je l'ai fermé, ton fichier n'a pas bougé")
        except OSError:
            raise Erreur("Microsoft Office introuvable sur ce PC")
        resultat = {}
        try:
            with open(demande_com["fichier_resultat"], encoding="utf-8") as f:
                resultat = json.load(f)
        except (OSError, ValueError):
            pass
        if not resultat.get("ok"):
            _tuer_pid(_lire_pid(demande_com["fichier_pid"]))
            motif = str(resultat.get("erreur") or "")
            if "POWERPOINT_OUVERT" in motif \
                    or "INSTANCE_UTILISATEUR" in motif:
                raise Erreur("ferme d'abord Word, Excel ou PowerPoint : je "
                             "ne touche pas à la fenêtre que tu utilises. "
                             "Ton fichier n'a pas bougé")
            raise Erreur("Microsoft Office n'a pas pu faire cette "
                         "modification : ton fichier n'a pas bougé")
    finally:
        for chemin in (fichier_json, fichier_script,
                       demande_com["fichier_pid"],
                       demande_com["fichier_resultat"]):
            try:
                os.unlink(chemin)
            except OSError:
                pass


def _lire_pid(chemin):
    try:
        with open(chemin, encoding="ascii") as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


# ── Moteurs : même contrat pour tous (18-3 B s'ajoutera ici) ────────────────
class Moteur:
    nom = ""
    formats = ()

    def disponible(self):
        return True

    def inspecter(self, chemin, octets):
        raise NotImplementedError

    def modifier(self, demande, octets, autres=()):
        """-> (nouveaux octets, changements, baisses demandées)"""
        raise NotImplementedError

    def enregistrer(self, chemin, octets):
        """Écrit le résultat vérifié (temporaire puis publication)."""
        dossier = os.path.dirname(chemin) or "."
        fd, tmp = tempfile.mkstemp(prefix=".marexgen-office-", dir=dossier)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(octets)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, chemin)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def fermer(self):
        pass


class MoteurDirect(Moteur):
    def __init__(self, nom, inspecter_fn, modifier_fn):
        self.nom = nom
        self._inspecter = inspecter_fn
        self._modifier = modifier_fn

    def inspecter(self, chemin, octets):
        return self._inspecter(chemin, octets)

    def modifier(self, demande, octets, autres=()):
        if self.nom == "pdf":
            return modifier_pdf(octets, demande["actions"], autres)
        if self.nom == "texte":
            return modifier_texte(octets, demande["actions"],
                                  _extension(demande["fichier"]))
        return self._modifier(octets, demande["actions"])


class MoteurOffice(Moteur):
    """Microsoft Office caché (COM) : anciens formats, PDF depuis Word,
    et les actions que le direct ne sait pas faire proprement."""
    nom = "office"
    ACTIONS = {"remplacer_texte", "convertir", "exporter_pdf",
               "trier_plage", "ajouter_lignes", "ajouter_colonnes",
               "modifier_note", "modifier_cellule"}

    def disponible(self, application=None):
        etat = office_disponible()
        return etat.get(application, False) if application \
            else any(etat.values())

    def inspecter(self, chemin, octets):
        ext = _extension(chemin)
        info = _inspection_base("ancien", chemin, octets)
        info["format"] = {"doc": "word (ancien .doc)",
                          "xls": "excel (ancien .xls)",
                          "ppt": "powerpoint (ancien .ppt)"}.get(ext, ext)
        info["apercu"] = ("Ancien format : Microsoft Office est nécessaire "
                          "pour le lire et le modifier ; le résultat "
                          "sortira en ." + EXT_ANCIENS.get(ext, ""))
        return info

    @staticmethod
    def _sans_direct(demande, octets):
        """« Change ceci et rends-moi un PDF » : le direct modifie d'abord,
        Word n'a plus qu'à enregistrer. Rend (actions, octets, faits)."""
        actions = demande["actions"]
        if _extension(demande["fichier"]) in EXT_WORD:
            autres = [a for a in actions
                      if a.get("type") not in ("exporter_pdf", "convertir")]
            if autres:
                octets, faits, _ = modifier_word(octets, autres)
                return [a for a in actions if a not in autres], octets, faits
        return actions, octets, []

    def changements_descriptifs(self, demande, octets):
        """Avant/après sans lancer Office : proposer n'écrit rien et ne
        démarre pas Office. Vérifie quand même disponibilité et actions."""
        chemin = demande["fichier"]
        ext = _extension(chemin)
        application = {"doc": "word", "docx": "word", "docm": "word",
                       "xls": "excel", "xlsx": "excel", "xlsm": "excel",
                       "ppt": "powerpoint", "pptx": "powerpoint",
                       "pptm": "powerpoint"}[ext]
        if not self.disponible(application):
            raise Erreur(
                f"{_APPS_OFFICE[application]} n'est pas installé sur ce "
                "PC : je ne peux pas faire cette modification, et je ne "
                "te rends pas un résultat à moitié fait")
        a_faire, _, faits = self._sans_direct(demande, octets)
        for action in a_faire:
            if action.get("type") not in self.ACTIONS:
                raise Erreur("je ne sais pas faire cette action proprement "
                             "dans ce fichier : rien n'est écrit")
        ext_sortie = demande.get("_ext_sortie") or ext
        changements = list(faits)
        for action in a_faire:
            genre = action.get("type")
            if genre == "remplacer_texte":
                changements.append({"avant": action.get("avant", ""),
                                    "apres": action.get("apres", "")})
            elif genre == "convertir":
                changements.append({"avant": "." + ext,
                                    "apres": "." + ext_sortie})
            elif genre == "exporter_pdf":
                changements.append({"avant": "." + ext, "apres": ".pdf"})
            elif genre == "trier_plage":
                changements.append({"avant": action.get("plage", ""),
                                    "apres": "plage triée"})
            elif genre == "modifier_cellule":
                changements.append({
                    "avant": str(action.get("cellule") or ""),
                    "apres": f"{action.get('cellule')} = " + _court(
                        action.get("formule") or action.get("valeur"), 60)})
            elif genre == "modifier_note":
                changements.append({
                    "avant": f"note diapo {action.get('diapo')}",
                    "apres": _court(action.get("texte", ""), 60)})
            else:
                changements.append({"avant": "",
                                    "apres": genre.replace("_", " ")})
        return changements

    def modifier(self, demande, octets, autres=()):
        chemin = demande["fichier"]
        ext = _extension(chemin)
        application = {"doc": "word", "docx": "word", "docm": "word",
                       "xls": "excel", "xlsx": "excel", "xlsm": "excel",
                       "ppt": "powerpoint", "pptx": "powerpoint",
                       "pptm": "powerpoint"}[ext]
        if not self.disponible(application):
            raise Erreur(
                f"{_APPS_OFFICE[application]} n'est pas installé sur ce "
                "PC : je ne peux pas faire cette modification, et je ne "
                "te rends pas un résultat à moitié fait")
        changements = self.changements_descriptifs(demande, octets)
        a_faire, octets, _ = self._sans_direct(demande, octets)
        actions = [dict(a) for a in a_faire
                   if a.get("type") not in ("convertir", "exporter_pdf")]
        for action in actions:
            formule = action.get("formule") or (
                action.get("valeur")
                if str(action.get("valeur") or "").startswith("=") else None)
            if action.get("type") == "modifier_cellule" and formule:
                action["formule_excel"] = _excel_poser_valeur(
                    ET.Element(X + "c"), formule, formule=True)
        for action in actions:
            if action.get("type") not in self.ACTIONS:
                raise Erreur("je ne sais pas faire cette action proprement "
                             "dans ce fichier : rien n'est écrit")
        dossier = os.path.join(dossier_donnees(), "fichiers-office-tmp")
        os.makedirs(dossier, exist_ok=True)
        fd, source = tempfile.mkstemp(prefix="source-", suffix="." + ext,
                                      dir=dossier)
        ext_sortie = demande.get("_ext_sortie") or ext
        fd2, cible = tempfile.mkstemp(prefix="cible-",
                                      suffix="." + ext_sortie, dir=dossier)
        os.close(fd2)
        os.unlink(cible)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(octets)
            _executer_com({
                "application": application, "source": source,
                "cible": cible, "actions": actions,
                "format_sortie": "pdf" if ext_sortie == "pdf" else "",
                "macro": ext_sortie in ("docm", "xlsm", "pptm")})
            if not os.path.isfile(cible) or os.path.getsize(cible) == 0:
                raise Erreur("Microsoft Office n'a rien produit : ton "
                             "fichier n'a pas bougé")
            with open(cible, "rb") as f:
                nouveaux = f.read()
        finally:
            for temporaire in (source, cible):
                try:
                    os.unlink(temporaire)
                except OSError:
                    pass
        return nouveaux, changements, {}


MOTEURS = {
    "word": MoteurDirect("word", inspecter_word, modifier_word),
    "excel": MoteurDirect("excel", inspecter_excel, modifier_excel),
    "powerpoint": MoteurDirect("powerpoint", inspecter_ppt, modifier_ppt),
    "pdf": MoteurDirect("pdf", inspecter_pdf, None),
    "texte": MoteurDirect("texte", inspecter_texte, None),
    "office": MoteurOffice(),
}


_SCRIPT_VISIBLE = r"""
$ErrorActionPreference = 'Stop'
$demande = Get-Content -LiteralPath $args[0] -Raw -Encoding UTF8 | ConvertFrom-Json
$progids = @{word='Word.Application'; excel='Excel.Application'; powerpoint='PowerPoint.Application'}
$invariant = [System.Globalization.CultureInfo]::InvariantCulture

function Ecrire-Resultat($objet) {
  $json = $objet | ConvertTo-Json -Depth 12 -Compress
  [System.IO.File]::WriteAllText($demande.fichier_resultat, $json,
    [System.Text.Encoding]::UTF8)
}
function Est-Occupe($erreur) {
  $e = $erreur.Exception
  while ($e -ne $null) {
    # RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER, VBA_E_IGNORE (Excel
    # en cours de saisie) : codes sans rapport avec la langue de Windows.
    if (@(-2147418111, -2147417846, -2146777998) -contains $e.HResult) { return $true }
    $e = $e.InnerException
  }
  return $false
}
function Trouver-Document {
  # Branchement sur la fenetre de l'utilisateur seulement : aucune
  # instance creee, rien ferme, aucun reglage touche.
  try {
    $app = [System.Runtime.InteropServices.Marshal]::GetActiveObject(
      $progids[$demande.application])
  } catch { return @{etat='absent'} }
  $cible = [System.IO.Path]::GetFullPath([string]$demande.chemin)
  $nomCible = [System.IO.Path]::GetFileName($cible)
  $collection = $null
  try {
    if ($demande.application -eq 'word') { $collection = $app.Documents }
    elseif ($demande.application -eq 'excel') { $collection = $app.Workbooks }
    else { $collection = $app.Presentations }
    foreach ($doc in $collection) {
      $complet = ''
      try { $complet = [string]$doc.FullName } catch { continue }
      if ($complet -match '^https?://') {
        if ([System.IO.Path]::GetFileName(
            ($complet -split '\?')[0]) -eq $nomCible) {
          return @{etat='https'}
        }
        continue
      }
      if ($complet -and [string]::Equals(
          [System.IO.Path]::GetFullPath($complet), $cible,
          [System.StringComparison]::OrdinalIgnoreCase)) {
        return @{etat='trouve'; app=$app; doc=$doc; chemin_office=$complet}
      }
    }
  } catch {
    if (Est-Occupe $_) { return @{etat='occupe'} }
    return @{etat='introuvable'}
  }
  return @{etat='introuvable'}
}
function Lire-Word($doc) {
  # Le texte suffit pour remplacer ; paragraphes et tableaux sont lents a
  # lire un par un, donc seulement si l'action en a besoin.
  $texte = [string]$doc.Content.Text
  $paragraphes = New-Object System.Collections.ArrayList
  $tableaux = New-Object System.Collections.ArrayList
  if ($demande.detail) {
    if ($doc.Paragraphs.Count -gt 5000) { return $null }
    foreach ($p in $doc.Paragraphs) {
      $plage = $p.Range
      if ($plage.Information(12)) { continue }
      $niveau = 0
      $plan = [int]$p.OutlineLevel
      if ($plan -ge 1 -and $plan -le 6) { $niveau = $plan }
      [void]$paragraphes.Add(@{
        texte=([string]$plage.Text).TrimEnd("`r", "`a"); niveau=$niveau})
    }
    foreach ($tbl in $doc.Tables) {
      # Par cellule : Rows echoue des qu'un tableau a des cases fusionnees.
      $lignes = New-Object System.Collections.ArrayList
      $rang = 0; $courante = $null
      foreach ($cellule in $tbl.Range.Cells) {
        if ($cellule.RowIndex -ne $rang) {
          $rang = $cellule.RowIndex
          $courante = New-Object System.Collections.ArrayList
          [void]$lignes.Add($courante)
        }
        [void]$courante.Add(([string]$cellule.Range.Text).TrimEnd("`r", "`a"))
      }
      [void]$tableaux.Add($lignes)
    }
  }
  return @{paragraphes=$paragraphes; tableaux=$tableaux; texte=$texte}
}
function Lire-Excel($doc) {
  # Feuille lue d'un bloc (une case a la fois prendrait des minutes).
  # Une ligne par case : rang, colonne, genre, valeur, formule.
  $feuilles = New-Object System.Collections.ArrayList
  $fs = [string][char]31; $rs = [string][char]30
  $total = 0
  foreach ($feuille in $doc.Worksheets) {
    $zone = $feuille.UsedRange
    $l0 = [int]$zone.Row; $c0 = [int]$zone.Column
    $nl = [int]$zone.Rows.Count; $nc = [int]$zone.Columns.Count
    $total += [double]$nl * $nc
    if ($total -gt 200000) { return $null }
    $valeurs = $zone.Value2; $formules = $zone.Formula
    $seule = ($nl -eq 1 -and $nc -eq 1)
    $sortie = New-Object System.Text.StringBuilder
    for ($i = 1; $i -le $nl; $i++) {
      for ($j = 1; $j -le $nc; $j++) {
        if ($seule) { $v = $valeurs; $f = $formules }
        else { $v = $valeurs[$i, $j]; $f = $formules[$i, $j] }
        $estFormule = ($f -is [string] -and $f.StartsWith('='))
        if ($v -eq $null -and -not $estFormule) { continue }
        if ($v -is [double]) { $genre = 'nombre'; $t = $v.ToString('R', $invariant) }
        elseif ($v -is [bool]) { $genre = 'booleen'; $t = [string]$v }
        elseif ($v -is [int]) { $genre = 'erreur'; $t = [string]$v }
        else { $genre = 'texte'; $t = [string]$v }
        if ($estFormule) { $genre = 'formule' } else { $f = '' }
        [void]$sortie.Append([string]($l0 + $i - 1) + $fs + ($c0 + $j - 1) + $fs + $genre + $fs + $t + $fs + $f + $rs)
      }
    }
    [void]$feuilles.Add(@{nom=[string]$feuille.Name;
      visible=([int]$feuille.Visible -eq -1);
      protegee=[bool]$feuille.ProtectContents; donnees=$sortie.ToString()})
  }
  return @{feuilles=$feuilles}
}
function Photo-Cellule($cellule) {
  # Etat exact juste avant de toucher la case, pour Annuler.
  $v = $cellule.Value2; $f = ''
  if ($cellule.HasFormula) { $f = [string]$cellule.Formula }
  $genre = 'texte'; $t = [string]$v
  if ($v -eq $null) { $genre = 'vide' }
  elseif ($v -is [double]) { $genre = 'nombre'; $t = $v.ToString('R', $invariant) }
  elseif ($v -is [bool]) { $genre = 'booleen' }
  $motif = [int]$cellule.Interior.Pattern; $fond = $null
  if ($motif -ne -4142) { $fond = [int]$cellule.Interior.Color }
  return @{genre=$genre; valeur=$t; formule=$f;
    format=[string]$cellule.NumberFormat; gras=[bool]$cellule.Font.Bold;
    italique=[bool]$cellule.Font.Italic; couleur=[int]$cellule.Font.Color;
    fond=$fond; motif=$motif; taille=[double]$cellule.Font.Size;
    prefixe=[string]$cellule.PrefixCharacter}
}
function Lire-Ppt($doc) {
  $diapos = @()
  foreach ($diapo in $doc.Slides) {
    $textes = @()
    foreach ($forme in $diapo.Shapes) {
      try {
        if ($forme.HasTextFrame -and $forme.TextFrame.HasText) {
          $textes += [string]$forme.TextFrame.TextRange.Text
        }
      } catch { }
    }
    $note = ''
    try {
      foreach ($forme in $diapo.NotesPage.Shapes) {
        try {
          if ($forme.HasTextFrame -and
              $forme.PlaceholderFormat.Type -eq 2) {
            $note = [string]$forme.TextFrame.TextRange.Text
          }
        } catch { }
      }
    } catch { }
    $diapos += @{textes=$textes; note=$note}
    if ($diapos.Count -gt 500) { return $null }
  }
  return @{diapos=$diapos}
}
function Lire-Document($trouve) {
  $doc = $trouve.doc; $app = $trouve.app
  $lectureSeule = $false; $protege = $false; $enregistre = $true
  if ($demande.application -eq 'word') {
    $lectureSeule = [bool]$doc.ReadOnly
    try { $protege = ([int]$doc.ProtectionType -ne -1) } catch { }
    $enregistre = [bool]$doc.Saved
    $contenu = Lire-Word $doc
  } elseif ($demande.application -eq 'excel') {
    if (-not $app.Ready) { return @{etat='occupe'} }
    $lectureSeule = [bool]$doc.ReadOnly
    try { $protege = [bool]$doc.ProtectStructure } catch { }
    $enregistre = [bool]$doc.Saved
    $contenu = Lire-Excel $doc
  } else {
    $lectureSeule = ([int]$doc.ReadOnly -eq -1)
    $enregistre = ([int]$doc.Saved -eq -1)
    $contenu = Lire-Ppt $doc
  }
  if ($contenu -eq $null) { return @{etat='trop_grand'} }
  return @{etat='trouve'; chemin_office=$trouve.chemin_office;
           lecture_seule=$lectureSeule; protege=$protege;
           enregistre=$enregistre; contenu=$contenu}
}
function Voir-Word($doc, $plage) {
  try { $doc.ActiveWindow.ScrollIntoView($plage) } catch { }
}
function Poser-Texte($cellule, $texte) {
  # Sans l'apostrophe, Excel changerait << 0123 >>, une date ou << =a >>.
  if ($texte -match '^\s*[-+=@.,\d]' -or $texte -match '^(true|false|vrai|faux)$') {
    $cellule.Value2 = "'" + $texte
  } else { $cellule.Value2 = $texte }
}
function Poser-Cellule($cellule, $etape) {
  if ($etape.formule) { $cellule.Formula = [string]$etape.formule }
  elseif ($etape.genre -eq 'nombre') {
    $cellule.Value2 = [double]::Parse([string]$etape.valeur, $invariant)
  } elseif ($etape.genre -eq 'booleen') {
    $cellule.Value2 = ([string]$etape.valeur -eq 'True')
  } else { Poser-Texte $cellule ([string]$etape.valeur) }
}
function Restaurer-Cellule($cellule, $avant) {
  if ($avant.formule) { $cellule.Formula = [string]$avant.formule }
  elseif ($avant.genre -eq 'vide' -or $avant.valeur -eq '') {
    $cellule.ClearContents()
  } elseif ($avant.genre -eq 'nombre' -or $avant.genre -eq 'date') {
    $cellule.Value2 = [double]::Parse([string]$avant.valeur, $invariant)
  } elseif ($avant.genre -eq 'booleen') {
    $cellule.Value2 = ($avant.valeur -eq 'True')
  } elseif ($avant.prefixe) {
    $cellule.Value2 = [string]$avant.prefixe + [string]$avant.valeur
  } else { Poser-Texte $cellule ([string]$avant.valeur) }
  if ($avant.format) { $cellule.NumberFormat = [string]$avant.format }
  $cellule.Font.Bold = [bool]$avant.gras
  $cellule.Font.Italic = [bool]$avant.italique
  if ($avant.couleur -ne $null) {
    $cellule.Font.Color = [int]$avant.couleur }
  if ($avant.taille -ne $null) {
    $cellule.Font.Size = [double]$avant.taille }
  if ($avant.fond -ne $null) {
    $cellule.Interior.Pattern = 1
    $cellule.Interior.Color = [int]$avant.fond
  } elseif ($avant.motif -ne $null) {
    $cellule.Interior.Pattern = [int]$avant.motif
  }
}
function Couleur-Rgb($hexa) {
  $r = [Convert]::ToInt32($hexa.Substring(0, 2), 16)
  $g = [Convert]::ToInt32($hexa.Substring(2, 2), 16)
  $b = [Convert]::ToInt32($hexa.Substring(4, 2), 16)
  return $r + ($g * 256) + ($b * 65536)
}
function Faire-Etape($app, $doc, $etape, $etat) {
  $genre = [string]$etape.type
  if ($genre -eq 'word_remplacer') {
    $quoi = [string]$etape.avant + [char]31 + [string]$etape.apres
    if ($etat.quoi -cne $quoi) { $etat.curseur = 0; $etat.quoi = $quoi }
    $plage = $doc.Range([int]$etat.curseur, $doc.Content.End)
    $cherche = $plage.Find
    $cherche.ClearFormatting()
    $cherche.Text = ([string]$etape.avant).Replace('^', '^^')
    $cherche.MatchCase = $true
    $cherche.MatchWholeWord = $false
    $cherche.MatchWildcards = $false
    $cherche.Forward = $true
    $cherche.Wrap = 0
    if (-not $cherche.Execute()) { throw 'INTROUVABLE' }
    # Un remplacement mal place serait pire que rien.
    if ([string]$plage.Text -cne [string]$etape.avant) { throw 'INTROUVABLE' }
    $plage.Text = [string]$etape.apres
    $etat.curseur = $plage.End
    Voir-Word $doc $plage
  } elseif ($genre -eq 'word_ajouter') {
    $etat.curseur = 0
    if ($etape.position) {
      $compteur = 0; $cible = $null
      foreach ($p in $doc.Paragraphs) {
        if ($p.Range.Information(12)) { continue }
        $compteur++
        if ($compteur -eq [int]$etape.position) { $cible = $p; break }
      }
      if ($cible -eq $null) { throw 'INTROUVABLE' }
      $plage = $doc.Range($cible.Range.Start, $cible.Range.Start)
      $plage.InsertBefore([string]$etape.texte + "`r")
      $nouveau = $doc.Range($plage.Start, $plage.Start)
    } else {
      $fin = $doc.Content.End - 1
      $plage = $doc.Range($fin, $fin)
      $plage.InsertBefore("`r" + [string]$etape.texte)
      $nouveau = $doc.Range($fin + 1, $fin + 1)
    }
    if ([int]$etape.niveau -gt 0) {
      $nouveau.Paragraphs.Item(1).Style =
        $doc.Styles.Item(-1 - [int]$etape.niveau)
    }
    Voir-Word $doc $nouveau
  } elseif ($genre -eq 'word_modifier_paragraphe') {
    $etat.curseur = 0
    $compteur = 0; $cible = $null
    foreach ($p in $doc.Paragraphs) {
      if ($p.Range.Information(12)) { continue }
      $compteur++
      if ($compteur -eq [int]$etape.index) { $cible = $p; break }
    }
    if ($cible -eq $null) { throw 'INTROUVABLE' }
    $plage = $cible.Range
    $plage.End = $plage.End - 1
    $plage.Text = [string]$etape.texte
    if ($etape.niveau) {
      $cible.Style = $doc.Styles.Item(-1 - [int]$etape.niveau)
    }
    Voir-Word $doc $cible.Range
  } elseif ($genre -eq 'word_ajouter_ligne_tableau') {
    $etat.curseur = 0
    $tbl = $doc.Tables.Item([int]$etape.tableau)
    $ligne = $tbl.Rows.Add()
    for ($j = 0; $j -lt $etape.cellules.Count; $j++) {
      $cellule = $ligne.Cells.Item($j + 1)
      $plage = $cellule.Range
      $plage.End = $plage.End - 1
      $plage.Text = [string]$etape.cellules[$j]
    }
    Voir-Word $doc $ligne.Range
  } elseif ($genre -eq 'word_modifier_ligne_tableau') {
    $etat.curseur = 0
    $tbl = $doc.Tables.Item([int]$etape.tableau)
    $j = 0
    foreach ($cellule in $tbl.Range.Cells) {
      if ($cellule.RowIndex -ne [int]$etape.ligne) { continue }
      if ($j -ge $etape.cellules.Count) { break }
      $plage = $cellule.Range
      $plage.End = $plage.End - 1
      $plage.Text = [string]$etape.cellules[$j]
      $j++
    }
    if ($j -eq 0) { throw 'INTROUVABLE' }
    Voir-Word $doc $plage
  } elseif ($genre -like 'excel_*') {
    $feuille = $doc.Worksheets.Item([string]$etape.feuille)
    try {
      if ($app.ActiveSheet.Name -ne $feuille.Name) {
        $feuille.Activate() }
    } catch { }
    if ($genre -eq 'excel_cellule') {
      $cellule = $feuille.Range([string]$etape.cellule)
      $etat.photo = Photo-Cellule $cellule
      Poser-Cellule $cellule $etape
      if ($demande.montrer) { try { [void]$cellule.Select() } catch { } }
    } elseif ($genre -eq 'excel_restaurer_cellule') {
      $cellule = $feuille.Range([string]$etape.cellule)
      Restaurer-Cellule $cellule $etape.avant
      try { $cellule.Select() } catch { }
    } elseif ($genre -eq 'excel_ajouter_ligne') {
      if ($etape.insertion) {
        for ($i = 0; $i -lt [int]$etape.nombre_insertion; $i++) {
          [void]$feuille.Rows.Item([int]$etape.ligne).Insert()
        }
      }
      for ($j = 0; $j -lt $etape.valeurs.Count; $j++) {
        $cellule = $feuille.Cells.Item([int]$etape.ligne, $j + 1)
        Poser-Cellule $cellule $etape.valeurs[$j]
      }
      try {
        $feuille.Cells.Item([int]$etape.ligne, 1).Select() } catch { }
    } elseif ($genre -eq 'excel_retirer_ligne') {
      if ($etape.insertion) {
        for ($i = 0; $i -lt [int]$etape.nombre_insertion; $i++) {
          [void]$feuille.Rows.Item([int]$etape.ligne).Delete()
        }
      } else {
        for ($j = 0; $j -lt $etape.valeurs.Count; $j++) {
          $feuille.Cells.Item([int]$etape.ligne, $j + 1
            ).ClearContents()
        }
      }
    } elseif ($genre -eq 'excel_mise_en_forme') {
      $plage = $feuille.Range([string]$etape.plage)
      $etat.photo = @{}
      foreach ($c in $plage.Cells) {
        $etat.photo[[string]$c.Address($false, $false)] = Photo-Cellule $c
      }
      if ($etape.gras -ne $null) {
        $plage.Font.Bold = [bool]$etape.gras }
      if ($etape.italique -ne $null) {
        $plage.Font.Italic = [bool]$etape.italique }
      if ($etape.couleur) {
        $plage.Font.Color = Couleur-Rgb ([string]$etape.couleur) }
      if ($etape.taille) {
        $plage.Font.Size = [double]$etape.taille }
      if ($etape.fond) {
        $plage.Interior.Pattern = 1
        $plage.Interior.Color = Couleur-Rgb ([string]$etape.fond)
      }
      try { $plage.Select() } catch { }
    } elseif ($genre -eq 'excel_restaurer_forme') {
      foreach ($ref in $etape.avant.PSObject.Properties.Name) {
        Restaurer-Cellule ($feuille.Range($ref)) $etape.avant.$ref
      }
    }
  } elseif ($genre -eq 'ppt_remplacer') {
    $diapo = $doc.Slides.Item([int]$etape.diapo)
    try { $app.ActiveWindow.View.GotoSlide([int]$etape.diapo) } catch { }
    $fait = $false
    $cle = 'ppt' + [string]$etape.diapo + [char]31 + [string]$etape.avant + [char]31 + [string]$etape.apres
    $departForme = 0; $departPos = 0
    if ($etat.ContainsKey($cle)) {
      $departForme = [int]$etat[$cle][0]; $departPos = [int]$etat[$cle][1]
    }
    $indexForme = -1
    foreach ($forme in $diapo.Shapes) {
      $indexForme++
      if ($fait -or $indexForme -lt $departForme) { continue }
      try {
        if ($forme.HasTextFrame -and $forme.TextFrame.HasText) {
          $texte = $forme.TextFrame.TextRange
          $apres = 0
          if ($indexForme -eq $departForme) { $apres = $departPos }
          $remplace = $texte.Replace([string]$etape.avant,
            [string]$etape.apres, $apres, -1, 0)
          if ($remplace -ne $null) {
            $fait = $true
            $etat[$cle] = @($indexForme,
              ($remplace.Start + $remplace.Length - 1))
            $etat.photo = @{forme=($indexForme + 1); debut=$remplace.Start}
          }
        }
      } catch { }
    }
    if (-not $fait) { throw 'INTROUVABLE' }
  } elseif ($genre -eq 'ppt_restaurer') {
    $forme = $doc.Slides.Item([int]$etape.diapo).Shapes.Item([int]$etape.forme)
    $longueur = ([string]$etape.apres).Length
    if ($longueur -eq 0) {
      [void]$forme.TextFrame.TextRange.Characters([int]$etape.debut, 0).InsertBefore([string]$etape.avant)
    } else {
      $bout = $forme.TextFrame.TextRange.Characters([int]$etape.debut, $longueur)
      if ([string]$bout.Text -cne [string]$etape.apres) { throw 'INTROUVABLE' }
      $bout.Text = [string]$etape.avant
    }
  } elseif ($genre -eq 'ppt_note') {
    $diapo = $doc.Slides.Item([int]$etape.diapo)
    try { $app.ActiveWindow.View.GotoSlide([int]$etape.diapo) } catch { }
    $fait = $false
    foreach ($forme in $diapo.NotesPage.Shapes) {
      try {
        if ($forme.HasTextFrame -and
            $forme.PlaceholderFormat.Type -eq 2) {
          $forme.TextFrame.TextRange.Text = [string]$etape.texte
          $fait = $true
        }
      } catch { }
    }
    if (-not $fait) { throw 'INTROUVABLE' }
  } else { throw 'ETAPE_INCONNUE' }
}
try {
  $trouve = Trouver-Document
  if ($trouve.etat -ne 'trouve') { Ecrire-Resultat $trouve; exit }
  $app = $trouve.app; $doc = $trouve.doc
  if ($demande.operation -eq 'lire') {
    Ecrire-Resultat (Lire-Document $trouve); exit
  }
  if ($demande.operation -eq 'enregistrer') {
    # Seulement sur le clic Enregistrer de l'utilisateur : Save, jamais
    # enregistrer sous un autre fichier.
    $doc.Save()
    Ecrire-Resultat @{etat='fait'}; exit
  }
  if ($demande.operation -eq 'annuler_word') {
    # Tout tient dans une seule annulation de Word. On compare apres : si
    # ce n'etait pas la notre (mise en forme faite depuis), on la remet.
    [void]$doc.Undo(1)
    if ([string]$doc.Content.Text -cne [string]$demande.texte_avant) {
      [void]$doc.Redo(1)
      Ecrire-Resultat @{etat='autre'}; exit
    }
    Ecrire-Resultat @{etat='fait'}; exit
  }
  # modifier : sauvegarde d'abord (Excel/PowerPoint), aucun changement
  # si elle echoue. Word : sauvegarde faite par Python avant l'appel.
  if ($demande.sauvegarde) {
    try { $doc.SaveCopyAs([string]$demande.sauvegarde) }
    catch {
      Ecrire-Resultat @{etat='sauvegarde_echec'}; exit
    }
  }
  $record = $null
  if ($demande.application -eq 'word') {
    try {
      $record = $app.UndoRecord
      $record.StartCustomRecord('MarexGen')
    } catch { $record = $null }
  } elseif ($demande.application -eq 'powerpoint') {
    try { $app.StartNewUndoEntry() } catch { }
  }
  $etat = @{curseur=0; quoi=''; photo=$null}
  $photos = New-Object System.Collections.ArrayList
  $faits = 0; $arrete = $false; $panne = ''
  $montre = [System.Diagnostics.Stopwatch]::StartNew()
  try {
    foreach ($etape in $demande.etapes) {
      if ($demande.fichier_arret -and
          [System.IO.File]::Exists([string]$demande.fichier_arret)) {
        $arrete = $true; break
      }
      # S'arreter soi-meme avant le delai : la carte Annuler existe toujours.
      if ($montre.Elapsed.TotalSeconds -gt 90) {
        $arrete = $true; $panne = 'trop long'; break
      }
      $etat.photo = $null
      try { Faire-Etape $app $doc $etape $etat | Out-Null }
      catch {
        if ($faits -eq 0 -and $etat.photo -eq $null) { throw }
        # Deja des changements : le dire et permettre d'annuler, ne pas
        # finir en erreur sans carte.
        if ($etat.photo -ne $null) { [void]$photos.Add($etat.photo); $faits++ }
        $arrete = $true; $panne = [string]$_.Exception.Message; break
      }
      [void]$photos.Add($etat.photo)
      $faits++
      if ([int]$demande.pause_ms -gt 0 -and
          $faits -lt $demande.etapes.Count) {
        Start-Sleep -Milliseconds ([int]$demande.pause_ms)
      }
    }
  } finally {
    if ($record -ne $null) {
      try { $record.EndCustomRecord() } catch { }
    }
  }
  Ecrire-Resultat @{etat=$(if ($arrete) { 'arrete' } else { 'fait' });
                    faits=$faits; total=$demande.etapes.Count; photos=$photos;
                    panne=$panne; annulation=($record -ne $null)}
} catch {
  if (Est-Occupe $_) { Ecrire-Resultat @{etat='occupe'} }
  else {
    Ecrire-Resultat @{etat='erreur';
                      erreur=[string]$_.Exception.Message}
  }
}
"""


# ── Lot 18-3 B : mode Visible (fichier ouvert dans Office) ──────────────────
# On se branche sur la fenêtre de l'utilisateur (GetActiveObject), document
# par son chemin complet exact. Jamais d'instance créée, jamais Quit, jamais
# Close, jamais Visible/DisplayAlerts/réglages touchés, jamais d'enregistrement
# sans le clic « Enregistrer » de la carte de fin. Données par fichier JSON,
# script PowerShell en ASCII.
_executeur_visible = None     # injectable par les tests (faux Office)
_executeur_filee = None       # injectable par les tests (faux Filee)
_pause_visible = 0.15         # entre deux changements (200 ms au plus)


def _reglages_office():
    """Réglages > Documents lus dans parametres.json (défauts sûrs)."""
    brut = {}
    try:
        with open(os.path.join(dossier_donnees(), "parametres.json"),
                  encoding="utf-8") as f:
            brut = json.load(f)
    except (OSError, ValueError):
        brut = {}
    if not isinstance(brut, dict):
        brut = {}
    choix = brut.get("office_fichier_ouvert")
    return {
        "office_fichier_ouvert": choix if choix in ("demander", "visible",
                                                    "copie") else "demander",
        "filee_dossier": str(brut.get("filee_dossier") or ""),
        "filee_confirme": str(brut.get("filee_confirme") or ""),
    }


def _fichier_ouvert_verrou(chemin):
    """Fichier d'appui ~$ posé par Office quand le fichier est ouvert."""
    dossier, nom = os.path.split(chemin)
    return any(os.path.exists(os.path.join(dossier, "~$" + nom[n:]))
               for n in range(3) if nom[n:])


def _application_de(format_):
    return {"word": "word", "excel": "excel",
            "powerpoint": "powerpoint"}.get(format_)


_MESSAGES_VISIBLE = {
    "absent": "le fichier n'est pas ouvert dans {app}",
    "introuvable": ("je ne trouve pas ton fichier ouvert dans {app} "
                    "(plusieurs fenêtres, ou {app} lancé en "
                    "administrateur) : clique dans sa fenêtre, puis "
                    "redemande-moi"),
    "occupe": ("{app} est occupé (boîte de dialogue ouverte, ou cellule "
               "en cours de saisie) : termine ce que tu fais dans {app}, "
               "puis redemande-moi"),
    "protege": ("le document est protégé dans {app} : je ne le modifie "
                "pas en direct ; retire la protection toi-même si tu "
                "veux, puis redemande-moi"),
    "lecture_seule": ("le fichier est ouvert en lecture seule dans "
                      "{app} : rouvre-le en écriture, puis redemande-moi"),
    "https": ("ton fichier ouvert vient de OneDrive ou SharePoint "
              "(adresse https) : je ne le modifie pas en direct"),
    "coupe": ("ton fichier est ouvert, mais {app} ne me laisse pas m'y "
              "brancher ({app} lancé en administrateur, ou fichier en "
              "mode protégé : clique « Activer la modification »)"),
    "trop_grand": "le document ouvert est trop grand pour le mode direct",
}


def _raison_visible(etat, application):
    modele = _MESSAGES_VISIBLE.get(etat, "{app} ne répond pas")
    return modele.format(app=_APPS_OFFICE.get(application, "Office"))


def _visible_appeler(demande_ps):
    """Un appel au script Visible ; un nouvel essai automatique au plus
    quand Office est occupé. Rend le dict résultat du script."""
    for essai in range(2):
        resultat = _visible_executer(demande_ps)
        if not isinstance(resultat, dict):
            raise Erreur("Microsoft Office n'a pas répondu : ton fichier "
                         "n'a pas bougé")
        if resultat.get("etat") != "occupe" or essai == 1:
            return resultat
        time.sleep(0.5)
    return resultat  # pragma: no cover


def _visible_executer(demande_ps):
    if _executeur_visible is not None:
        return _executeur_visible(demande_ps)
    if os.name != "nt":
        return {"etat": "absent"}
    dossier = os.path.join(dossier_donnees(), "fichiers-office-tmp")
    os.makedirs(dossier, exist_ok=True)
    fd, fichier_json = tempfile.mkstemp(prefix="visible-", suffix=".json",
                                        dir=dossier)
    fd2, fichier_script = tempfile.mkstemp(prefix="visible-", suffix=".ps1",
                                           dir=dossier)
    demande_ps = dict(demande_ps)
    demande_ps["fichier_resultat"] = fichier_json + ".resultat"
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(demande_ps, f, ensure_ascii=False)
        with os.fdopen(fd2, "w", encoding="ascii") as f:
            f.write(_SCRIPT_VISIBLE)
        powershell = shutil.which("powershell.exe") or "powershell.exe"
        delai = 180 if demande_ps.get("operation") == "modifier" else 60
        try:
            subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive",
                 "-ExecutionPolicy", "Bypass", "-File", fichier_script,
                 fichier_json],
                capture_output=True, timeout=delai,
                creationflags=CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired:
            # Jamais fermer la fenêtre de l'utilisateur, même en délai
            # dépassé : on abandonne notre script, pas son Office.
            raise Erreur("Microsoft Office n'a pas répondu : je n'ai "
                         "rien fermé, vérifie ta fenêtre puis "
                         "redemande-moi")
        except OSError:
            return {"etat": "absent"}
        try:
            # utf-8-sig : PowerShell (.NET) écrit une marque au début.
            with open(demande_ps["fichier_resultat"],
                      encoding="utf-8-sig") as f:
                return json.load(f)
        except (OSError, ValueError):
            # Pas « occupé » : un nouvel essai pourrait tout faire deux fois.
            return {"etat": "muet"}
    finally:
        for chemin in (fichier_json, fichier_script,
                       demande_ps["fichier_resultat"]):
            try:
                os.unlink(chemin)
            except OSError:
                pass


def _empreinte_contenu(contenu, chemin_office):
    if isinstance(contenu.get("feuilles"), list):
        contenu = {**contenu, "feuilles": [
            {k: v for k, v in f.items() if k != "_index"}
            for f in contenu["feuilles"]]}
    canonique = json.dumps({"chemin": chemin_office, "contenu": contenu},
                           ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canonique.encode("utf-8")).hexdigest()


def _contenu_excel(contenu):
    """Feuilles lues d'un bloc -> cases {ref, genre, valeur, formule}."""
    for feuille in contenu.get("feuilles") or []:
        if "donnees" not in feuille:
            continue
        cellules = []
        for ligne in (feuille.pop("donnees") or "").split("\x1e"):
            if ligne:
                rang, colonne, genre, valeur, formule = \
                    ligne.split("\x1f", 4)
                cellules.append({
                    "ref": f"{_col_lettres(int(colonne))}{rang}",
                    "genre": genre, "valeur": valeur, "formule": formule})
        feuille["cellules"] = cellules
    return contenu


def _detail_word(actions):
    """Paragraphes et tableaux (lents à lire) utiles à ces actions ?"""
    return any(a.get("type") != "remplacer_texte" for a in actions)


def _lire_visible(application, chemin, detail=False):
    """Contenu tel qu'à l'écran (non-enregistrés compris), ou état clair."""
    resultat = _visible_appeler({"operation": "lire", "detail": detail,
                                 "application": application,
                                 "chemin": chemin})
    if application == "excel" and isinstance(resultat.get("contenu"), dict):
        _contenu_excel(resultat["contenu"])
    if resultat.get("etat") == "trouve":
        chemin_office = str(resultat.get("chemin_office") or "")
        # Le chemin rendu par Office passe les mêmes contrôles que les
        # autres : protégé, réseau, flux… refusés.
        if chemin_office.lower().startswith(("http://", "https://")):
            return {"etat": "https"}
        try:
            fichiers.verifier_chemin_brut(chemin_office)
            if fichiers.est_protege(chemin_office):
                return {"etat": "protege"}
        except fichiers.Erreur:
            return {"etat": "introuvable"}
        if os.path.normcase(os.path.abspath(chemin_office)) != \
                os.path.normcase(os.path.abspath(chemin)):
            return {"etat": "introuvable"}
    return resultat



# ── Plan Visible : actions -> changements un par un (pur, testable) ─────────
class _PasVisible(Exception):
    """Action hors mode Visible : mode copie, ou le dire."""


def _plan_word(contenu, actions):
    paragraphes = contenu.get("paragraphes") or []
    tableaux = contenu.get("tableaux") or []
    etapes, changements = [], []
    for action in actions:
        genre = action.get("type")
        if genre == "remplacer_texte":
            avant, apres = _avant_apres(action)
            if len(avant) > 255 or re.search(r"[\r\n]", avant):
                raise _PasVisible(genre)    # limite de la recherche de Word
            total = str(contenu.get("texte") or "").count(avant)
            if not total:
                raise Erreur(f"texte introuvable à l'écran : "
                             f"« {_court(avant, 60)} »")
            for _ in range(total):
                etapes.append({"type": "word_remplacer", "avant": avant,
                               "apres": apres})
                changements.append({"avant": avant, "apres": apres})
        elif genre in ("ajouter_paragraphe", "ajouter_titre"):
            texte = _texte_action(action)
            niveau = int(action.get("niveau")
                         or (1 if genre == "ajouter_titre" else 0))
            if not 0 <= niveau <= 6:
                raise Erreur("niveau de titre entre 1 et 6")
            etape = {"type": "word_ajouter", "texte": texte,
                     "niveau": niveau}
            if isinstance(action.get("position"), int):
                etape["position"] = action["position"]
            etapes.append(etape)
            changements.append({"avant": "", "apres": _court(texte)})
        elif genre in ("modifier_paragraphe", "modifier_titre"):
            texte = _texte_action(action)
            titres = genre == "modifier_titre"
            candidats = [(i, p) for i, p in enumerate(paragraphes)
                         if not titres or p.get("niveau")]
            avant_texte = action.get("avant")
            choisi = None
            if avant_texte:
                for i, p in candidats:
                    if avant_texte in p.get("texte", ""):
                        choisi = (i, p)
                        break
                if choisi is None:
                    raise Erreur("texte introuvable à l'écran : "
                                 f"« {_court(avant_texte, 60)} »")
            else:
                index = action.get("index") or action.get("paragraphe") \
                    or action.get("titre")
                if not isinstance(index, int) \
                        or not 1 <= index <= len(candidats):
                    raise Erreur("indique quel paragraphe modifier "
                                 "(index ou texte avant)")
                choisi = candidats[index - 1]
            i, p = choisi
            etape = {"type": "word_modifier_paragraphe", "index": i + 1,
                     "avant": p.get("texte", ""), "texte": texte}
            if genre == "modifier_titre" and action.get("niveau"):
                etape["niveau"] = int(action["niveau"])
            etapes.append(etape)
            changements.append({"avant": _court(p.get("texte", "")),
                                "apres": _court(texte)})
        elif genre in ("ajouter_ligne_tableau", "modifier_ligne_tableau"):
            numero = int(action.get("tableau") or 1)
            if not 1 <= numero <= len(tableaux):
                raise Erreur("tableau introuvable dans le document ouvert")
            cellules = action.get("cellules")
            if not isinstance(cellules, list) or not cellules:
                raise Erreur("indique les cellules de la ligne (liste)")
            cellules = [str(c) for c in cellules]
            lignes = tableaux[numero - 1]
            colonnes = len(lignes[0]) if lignes else len(cellules)
            if len(cellules) > colonnes:
                raise Erreur(f"cette ligne a {colonnes} colonne(s), "
                             f"pas {len(cellules)}")
            if genre == "ajouter_ligne_tableau":
                etapes.append({"type": "word_ajouter_ligne_tableau",
                               "tableau": numero, "cellules": cellules})
                changements.append({"avant": "",
                                    "apres": " | ".join(cellules)})
            else:
                numero_ligne = int(action.get("ligne") or 0)
                if not 1 <= numero_ligne <= len(lignes):
                    raise Erreur("ligne de tableau introuvable")
                avant = lignes[numero_ligne - 1]
                etapes.append({"type": "word_modifier_ligne_tableau",
                               "tableau": numero, "ligne": numero_ligne,
                               "avant": avant, "cellules": cellules})
                changements.append({"avant": _court(" | ".join(avant)),
                                    "apres": " | ".join(cellules)})
        else:
            raise _PasVisible(genre)
    return etapes, changements


def _cellule_snapshot(feuille, ref):
    if "_index" not in feuille:
        feuille["_index"] = {str(c.get("ref", "")).upper(): c
                             for c in feuille.get("cellules") or []}
    if ref.upper() in feuille["_index"]:
        return feuille["_index"][ref.upper()]
    return {"ref": ref.upper(), "genre": "vide", "valeur": "",
            "formule": "", "format": "General", "gras": False,
            "italique": False, "couleur": None, "fond": None,
            "motif": None, "taille": None}


def _feuille_snapshot(contenu, action):
    feuilles = contenu.get("feuilles") or []
    nom = action.get("feuille")
    if nom:
        for feuille in feuilles:
            if feuille.get("nom", "").lower() == str(nom).lower():
                return feuille
        raise Erreur(f"feuille introuvable à l'écran : {nom}")
    for feuille in feuilles:
        if feuille.get("visible", True):
            return feuille
    raise Erreur("aucune feuille visible dans le classeur ouvert")


def _avant_cellule(cellule):
    return {cle: cellule.get(cle) for cle in
            ("genre", "valeur", "formule", "format", "gras", "italique",
             "couleur", "fond", "motif", "taille")}


def _genre_valeur(valeur):
    if isinstance(valeur, bool):
        return "booleen"
    return "nombre" if isinstance(valeur, (int, float)) else "texte"


def _valeur_typee(valeur):
    """Texte + genre : PowerShell lit 1.5 comme un « decimal » et l'aurait
    écrit en texte ; les formules françaises passent en anglais."""
    if isinstance(valeur, str) and valeur.startswith("="):
        return {"formule": _excel_poser_valeur(
            ET.Element(X + "c"), valeur, formule=True)}
    return {"genre": _genre_valeur(valeur),
            "valeur": "" if valeur is None else str(valeur)}


def _plan_excel(contenu, actions):
    etapes, changements = [], []
    for action in actions:
        genre = action.get("type")
        if genre == "remplacer_texte":
            avant, apres = _avant_apres(action)
            if action.get("feuille"):
                feuilles = [_feuille_snapshot(contenu, action)]
            else:
                feuilles = [f for f in contenu.get("feuilles") or []
                            if f.get("visible", True)]
            total, protegees = 0, []
            for feuille in feuilles:
                if feuille.get("protegee"):
                    protegees.append(feuille.get("nom", ""))
                    continue
                for cellule in feuille.get("cellules") or []:
                    genre_c = cellule.get("genre")
                    valeur = str(cellule.get("valeur") or "")
                    if cellule.get("formule") or genre_c in ("booleen",
                                                             "erreur",
                                                             "vide"):
                        continue
                    if genre_c == "texte":
                        n = valeur.count(avant)
                        if not n:
                            continue
                        nouvelle = valeur.replace(avant, apres)
                        nouveau_genre = "texte"
                    elif genre_c in ("nombre", "date"):
                        # Même règle que la copie : nombre ou date touché
                        # seulement s'il vaut exactement le texte cherché,
                        # et seulement vers un nombre.
                        if valeur != avant:
                            continue
                        try:
                            float(apres)
                        except ValueError:
                            continue
                        n, nouvelle, nouveau_genre = 1, apres, "nombre"
                    else:
                        continue
                    etapes.append({
                        "type": "excel_cellule",
                        "feuille": feuille.get("nom", ""),
                        "cellule": cellule.get("ref", ""),
                        "avant": _avant_cellule(cellule),
                        "valeur": nouvelle, "genre": nouveau_genre})
                    changements.extend({"avant": avant, "apres": apres}
                                       for _ in range(n))
                    total += n
            if not total:
                raise Erreur(f"texte introuvable à l'écran : "
                             f"« {_court(avant, 60)} »"
                             + (" (feuilles protégées non lues : "
                                + ", ".join(protegees) + ")"
                                if protegees else ""))
        elif genre == "modifier_cellule":
            feuille = _feuille_snapshot(contenu, action)
            if feuille.get("protegee"):
                raise Erreur(f"feuille « {feuille.get('nom')} » protégée "
                             ": je ne la modifie pas")
            colonne, numero = _ref_cellule(action.get("cellule"))
            ref = f"{_col_lettres(colonne)}{numero}"
            cellule = _cellule_snapshot(feuille, ref)
            formule = action.get("formule") or (
                action.get("valeur")
                if str(action.get("valeur") or "").startswith("=")
                else None)
            etape = {"type": "excel_cellule",
                     "feuille": feuille.get("nom", ""), "cellule": ref,
                     "avant": _avant_cellule(cellule)}
            if formule:
                etape["formule"] = _excel_poser_valeur(
                    ET.Element(X + "c"), formule, formule=True)
                apres = etape["formule"]
            elif "valeur" in action:
                valeur = action["valeur"]
                etape["valeur"] = "" if valeur is None else str(valeur)
                etape["genre"] = _genre_valeur(valeur)
                apres = str(valeur)
            else:
                raise Erreur("indique la nouvelle valeur de la cellule")
            etapes.append(etape)
            avant_affiche = cellule.get("formule") or cellule.get("valeur") \
                or ""
            changements.append({
                "avant": f"{feuille.get('nom')}!{ref} = "
                         f"{_court(avant_affiche, 60)}",
                "apres": f"{feuille.get('nom')}!{ref} = {_court(apres, 60)}"})
        elif genre == "ajouter_lignes":
            feuille = _feuille_snapshot(contenu, action)
            if feuille.get("protegee"):
                raise Erreur(f"feuille « {feuille.get('nom')} » protégée "
                             ": je ne la modifie pas")
            lignes = action.get("lignes")
            if not isinstance(lignes, list) or not lignes:
                raise Erreur("indique les lignes à ajouter (liste de listes)")
            derniere = 0
            for cellule in feuille.get("cellules") or []:
                if cellule.get("genre") != "vide" \
                        and str(cellule.get("valeur") or "") != "":
                    try:
                        derniere = max(derniere,
                                       _ref_cellule(cellule.get("ref"))[1])
                    except Erreur:
                        pass
            apres_ligne = action.get("apres")
            debut = int(apres_ligne) + 1 if apres_ligne else derniere + 1
            insertion = debut <= derniere
            for i, valeurs in enumerate(lignes):
                etapes.append({
                    "type": "excel_ajouter_ligne",
                    "feuille": feuille.get("nom", ""),
                    "ligne": debut + i, "valeurs": [_valeur_typee(v) for v in valeurs],
                    "insertion": insertion and i == 0,
                    "nombre_insertion": len(lignes) if i == 0 else 0})
            changements.append({
                "avant": "", "apres": f"{len(lignes)} ligne(s) dans "
                f"{feuille.get('nom')} à partir de la ligne {debut}"})
        elif genre == "mise_en_forme":
            feuille = _feuille_snapshot(contenu, action)
            if feuille.get("protegee"):
                raise Erreur(f"feuille « {feuille.get('nom')} » protégée "
                             ": je ne la modifie pas")
            plage = action.get("plage") or action.get("cellule")
            if not plage:
                raise Erreur("indique la cellule ou la plage à mettre "
                             "en forme")
            if ":" in str(plage):
                debut_ref, fin_ref = str(plage).split(":", 1)
                c1, l1 = _ref_cellule(debut_ref)
                c2, l2 = _ref_cellule(fin_ref)
            else:
                c1, l1 = _ref_cellule(plage)
                c2, l2 = c1, l1
            if (c2 - c1 + 1) * (l2 - l1 + 1) > 500:
                raise _PasVisible(genre)    # trop lent en direct : copie
            for cle in ("couleur", "fond"):
                if action.get(cle):
                    couleur = str(action[cle]).lstrip("#").upper()
                    if not re.fullmatch(r"[0-9A-F]{6}", couleur):
                        raise Erreur("couleur illisible (exemple : FF0000)")
            avant = {}
            for numero in range(l1, l2 + 1):
                for colonne in range(c1, c2 + 1):
                    ref = f"{_col_lettres(colonne)}{numero}"
                    avant[ref] = _avant_cellule(
                        _cellule_snapshot(feuille, ref))
            etapes.append({
                "type": "excel_mise_en_forme",
                "feuille": feuille.get("nom", ""),
                "plage": f"{_col_lettres(c1)}{l1}:{_col_lettres(c2)}{l2}",
                "avant": avant,
                "gras": action.get("gras"), "italique": action.get("italique"),
                "couleur": (str(action["couleur"]).lstrip("#").upper()
                            if action.get("couleur") else None),
                "fond": (str(action["fond"]).lstrip("#").upper()
                         if action.get("fond") else None),
                "taille": action.get("taille")})
            changements.append({
                "avant": f"{feuille.get('nom')}!{_col_lettres(c1)}{l1}:"
                         f"{_col_lettres(c2)}{l2}",
                "apres": f"{feuille.get('nom')}!{_col_lettres(c1)}{l1}:"
                         f"{_col_lettres(c2)}{l2} mise en forme"})
        else:
            raise _PasVisible(genre)
    return etapes, changements


def _plan_ppt(contenu, actions):
    diapos = contenu.get("diapos") or []
    etapes, changements = [], []
    for action in actions:
        genre = action.get("type")
        if genre in ("remplacer_texte", "modifier_texte"):
            avant, apres = _avant_apres(action)
            numeros = range(1, len(diapos) + 1)
            if action.get("diapo") or action.get("diapositive"):
                numeros = [_ppt_numero(action, len(diapos))]
            total = 0
            for numero in numeros:
                for texte in diapos[numero - 1].get("textes") or []:
                    n = texte.count(avant)
                    for _ in range(n):
                        etapes.append({"type": "ppt_remplacer",
                                       "diapo": numero, "avant": avant,
                                       "apres": apres})
                        changements.append({"avant": avant, "apres": apres})
                    total += n
            if not total:
                raise Erreur(f"texte introuvable à l'écran : "
                             f"« {_court(avant, 60)} »")
        elif genre == "modifier_note":
            numero = _ppt_numero(action, len(diapos))
            texte = _texte_action(action)
            avant = diapos[numero - 1].get("note", "")
            etapes.append({"type": "ppt_note", "diapo": numero,
                           "avant": avant, "texte": texte})
            changements.append({
                "avant": f"note diapo {numero} : {_court(avant, 60)}",
                "apres": f"note diapo {numero} : {_court(texte, 60)}"})
        else:
            raise _PasVisible(genre)
    return etapes, changements


def _plan_visible(format_, contenu, actions):
    if format_ == "word":
        return _plan_word(contenu, actions)
    if format_ == "excel":
        return _plan_excel(contenu, actions)
    if format_ == "powerpoint":
        return _plan_ppt(contenu, actions)
    raise _PasVisible(format_)


def _plan_inverse(etapes):
    """Annuler = commandes inverses, jamais un Ctrl+Z à l'aveugle qui
    déferait aussi le travail de l'utilisateur fait entre-temps."""
    inverses = []
    for etape in reversed(etapes):
        genre = etape.get("type")
        if genre == "excel_cellule":
            inverses.append({"type": "excel_restaurer_cellule",
                             "feuille": etape["feuille"],
                             "cellule": etape["cellule"],
                             "avant": etape["avant"]})
        elif genre == "excel_ajouter_ligne":
            inverses.append({"type": "excel_retirer_ligne",
                             "feuille": etape["feuille"],
                             "ligne": etape["ligne"],
                             "valeurs": etape["valeurs"],
                             "insertion": etape.get("insertion", False),
                             "nombre_insertion":
                                 etape.get("nombre_insertion", 0)})
        elif genre == "excel_mise_en_forme":
            inverses.append({"type": "excel_restaurer_forme",
                             "feuille": etape["feuille"],
                             "plage": etape["plage"],
                             "avant": etape["avant"]})
        elif genre == "ppt_remplacer":
            # À sa place exacte : chercher « 2027 » pourrait changer un
            # 2027 qui était déjà là.
            inverses.append({"type": "ppt_restaurer",
                             "diapo": etape["diapo"],
                             "forme": etape.get("forme"),
                             "debut": etape.get("debut"),
                             "avant": etape["avant"],
                             "apres": etape["apres"]})
        elif genre == "ppt_note":
            inverses.append({"type": "ppt_note", "diapo": etape["diapo"],
                             "avant": etape["texte"],
                             "texte": etape["avant"]})
    return inverses



def _carte_courte(proposition, nom):
    courte = {"type": "modifier-fichier", "proposition": proposition,
              "nom": nom}
    return ":::carte " + json.dumps(courte, ensure_ascii=False) + " :::"


def _proposer_visible(demande, format_, lecture, choix_copie=None):
    """Carte Visible : même carte, ligne claire, empreinte du contenu
    à l'écran gardée (changé entre carte et clic = refus)."""
    application = _application_de(format_)
    contenu = lecture.get("contenu") or {}
    etapes, changements = _plan_visible(format_, contenu,
                                        demande["actions"])
    if not changements:
        raise Erreur("aucun changement à faire")
    chemin_office = str(lecture.get("chemin_office") or demande["fichier"])
    empreinte = _empreinte_contenu(contenu, chemin_office)
    demande_propre = {k: v for k, v in demande.items()
                      if not k.startswith("_")}
    demande_propre["mode"] = "visible"
    hash_ = _hash_proposition(demande_propre, changements, empreinte)
    proposition = hash_[:16]
    nom = os.path.basename(demande["fichier"])
    notes = ["Ton fichier ouvert sera modifié directement.",
             "Je n'enregistrerai pas : tu cliqueras Enregistrer si ça "
             "te convient, ou Annuler pour tout remettre."]
    if format_ == "excel":
        notes.append("Attention : les anciens Ctrl+Z de ce classeur "
                     "seront perdus (Excel les efface quand un autre "
                     "programme écrit) ; le bouton Annuler de la carte "
                     "de fin remettra les cellules touchées.")
    if format_ == "word" and any(a.get("type") == "remplacer_texte"
                                 for a in demande["actions"]):
        notes.append("En-têtes et pieds de page ne sont pas touchés en "
                     "direct.")
    if not lecture.get("enregistre", True):
        notes.append("Tes changements pas encore enregistrés sont "
                     "compris, et une sauvegarde sera gardée avant.")
    carte = {
        "type": "modifier-fichier", "proposition": proposition,
        "hash": hash_, "nom": nom, "total": len(changements),
        "remplacer_original": False, "visible": True,
        "changements": [{"avant": _court(c["avant"], 80),
                         "apres": _court(c["apres"], 80)}
                        for c in changements[:20]],
        "note": " ".join(notes)}
    if choix_copie:
        carte["choix_copie"] = choix_copie
    _nettoyer_temporaires()
    _garder_proposition(proposition, {
        "carte": carte, "hash": hash_, "empreinte": empreinte,
        "demande": demande_propre,
        "visible": {"application": application, "format": format_,
                    "chemin_office": chemin_office, "etapes": etapes,
                    "changements": changements}})
    return {"proposition": proposition, "hash": hash_,
            "empreinte": empreinte, "nom": nom,
            "total": len(changements),
            "changements": carte["changements"],
            "remplacer_original": False, "note": carte["note"],
            "moteur": "visible", "mode": "visible",
            "carte": _carte_courte(proposition, nom)}


def _chemin_sauvegarde_visible(chemin):
    dossier = os.path.join(dossier_donnees(), "sauvegardes")
    os.makedirs(dossier, exist_ok=True)
    tige, ext = os.path.splitext(os.path.basename(chemin))
    horodatage = time.strftime("%Y%m%d-%H%M%S")
    n = 1
    while True:
        suffixe = "" if n == 1 else f"-{n}"
        candidat = os.path.join(
            dossier, f"{tige}-{horodatage}{suffixe}{ext}")
        if not os.path.exists(candidat):
            return _chemin_sur(candidat)
        n += 1


def _sauvegarde_word(chemin, lecture):
    """Word n'a pas de SaveCopyAs sûr : copie du disque, et texte de
    l'écran à côté si des changements ne sont pas enregistrés.
    Échec = on ne modifie pas."""
    cible = _chemin_sauvegarde_visible(chemin)
    try:
        with open(chemin, "rb") as source:
            octets = source.read()
        fd = os.open(cible, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(octets)
        if not lecture.get("enregistre", True):
            texte = (lecture.get("contenu") or {}).get("texte", "")
            with open(cible + ".texte-ecran.txt", "w",
                      encoding="utf-8") as f:
                f.write(texte)
    except OSError as e:
        raise Erreur("sauvegarde impossible "
                     f"({_raison_refus(e)}) : je ne modifie rien")
    return cible


def _fichier_arret(proposition):
    return os.path.join(dossier_donnees(), "documents",
                        f"arret-visible-{proposition}.flag")


def _chemin_fin_visible(proposition):
    if not re.fullmatch(r"[0-9a-f]{16}", str(proposition or "")):
        raise Erreur("proposition illisible")
    return os.path.join(dossier_donnees(), "documents",
                        f"visible-fin-{proposition}.json")


def _modifier_visible(brut, demande):
    proposition = str(brut.get("proposition")
                      or demande.get("proposition") or "")
    hash_attendu = str(brut.get("hash") or demande.get("hash") or "")
    empreinte_attendue = str(brut.get("empreinte")
                             or demande.get("empreinte") or "")
    visible = demande.get("_visible") or {}
    if not proposition or not hash_attendu or not visible:
        raise Erreur("proposition manquante : propose d'abord les "
                     "changements, puis demande l'accord sur la carte")
    changements = visible.get("changements") or []
    demande_propre = {k: v for k, v in demande.items()
                      if not k.startswith("_")
                      and k not in ("proposition", "hash", "empreinte")}
    hash_ = _hash_proposition(demande_propre, changements,
                              empreinte_attendue)
    if not hmac.compare_digest(hash_, hash_attendu):
        raise Erreur("la proposition a changé : je ne modifie rien, "
                     "propose à nouveau les changements")
    if not _preuve_accord(proposition, hash_):
        raise Erreur("accord manquant : la carte « Modifier ce fichier ? » "
                     "doit être acceptée avant de modifier, même en "
                     "Godmode. Rien n'est écrit.")
    application = visible["application"]
    format_ = visible["format"]
    chemin = demande["fichier"]
    detail = format_ == "word" and _detail_word(demande["actions"])
    lecture = _lire_visible(application, chemin, detail)
    if lecture.get("etat") != "trouve":
        raise Erreur(_raison_visible(lecture.get("etat", ""),
                                     application)
                     + " : je ne modifie rien")
    if lecture.get("lecture_seule"):
        raise Erreur(_raison_visible("lecture_seule", application)
                     + " : je ne modifie rien")
    if lecture.get("protege"):
        raise Erreur(_raison_visible("protege", application)
                     + " : je ne modifie rien")
    empreinte = _empreinte_contenu(lecture.get("contenu") or {},
                                   str(lecture.get("chemin_office")
                                       or chemin))
    if empreinte != empreinte_attendue:
        # Changé entre la carte et le clic : refus, nouvelle proposition.
        nouvelle = _proposer_visible(demande_propre, format_, lecture)
        return {"refus": True,
                "phrase": "Tu as changé le document depuis la carte : "
                          "je n'ai rien écrit. Voici la nouvelle "
                          "proposition, à accepter si elle te convient.",
                "proposition": nouvelle["proposition"],
                "note": nouvelle["note"], "carte": nouvelle["carte"]}
    etapes = visible.get("etapes") or []
    sauvegarde = None
    demande_ps = {"operation": "modifier", "application": application,
                  "chemin": chemin, "etapes": etapes,
                  "pause_ms": int(_pause_visible * 1000)
                  if len(etapes) <= 20 else 0,
                  "montrer": len(etapes) <= 200,
                  "fichier_arret": _fichier_arret(proposition)}
    if format_ == "word":
        sauvegarde = _sauvegarde_word(chemin, lecture)
    else:
        sauvegarde = _chemin_sauvegarde_visible(chemin)
        demande_ps["sauvegarde"] = sauvegarde
    resultat = _visible_appeler(demande_ps)
    etat = resultat.get("etat")
    if etat == "sauvegarde_echec":
        raise Erreur("sauvegarde impossible : je n'ai rien modifié")
    if etat not in ("fait", "arrete"):
        raise Erreur(_raison_visible(etat or "occupe", application)
                     + " : vérifie ta fenêtre, une sauvegarde est "
                     "gardée dans le dossier de MarexGen")
    faits = int(resultat.get("faits") or 0)
    total = len(etapes)
    # État exact lu juste avant chaque changement, pour Annuler.
    for etape, photo in zip(etapes, resultat.get("photos") or []):
        if not isinstance(photo, dict):
            continue
        if etape["type"] == "ppt_remplacer":
            etape.update(photo)
        else:
            etape["avant"] = photo
    # Vérification : relire l'écran, empreinte d'après pour Annuler.
    empreinte_apres = None
    try:
        apres_lecture = _lire_visible(application, chemin, detail)
        if apres_lecture.get("etat") == "trouve":
            empreinte_apres = _empreinte_contenu(
                apres_lecture.get("contenu") or {},
                str(apres_lecture.get("chemin_office") or chemin))
    except Erreur:
        pass
    fin = {"application": application, "format": format_,
           "chemin": chemin, "etapes": etapes[:faits],
           "faits": faits, "total": total, "sauvegarde": sauvegarde,
           "empreinte_apres": empreinte_apres, "annule": False,
           "detail": detail,
           "annulation": bool(resultat.get("annulation")),
           "texte_avant": (lecture.get("contenu") or {}).get("texte", ""),
           "enregistre": False}
    chemin_fin = _chemin_fin_visible(proposition)
    os.makedirs(os.path.dirname(chemin_fin), exist_ok=True)
    Moteur().enregistrer(chemin_fin, json.dumps(
        fin, ensure_ascii=False).encode("utf-8"))
    try:
        os.unlink(_fichier_arret(proposition))
    except OSError:
        pass
    nom = os.path.basename(chemin)
    if etat == "arrete":
        phrase = (f"Arrêté : {faits} changement(s) sur {total} fait(s) "
                  f"dans {nom}. Rien n'est enregistré : Enregistrer ou "
                  "Annuler, à toi de choisir.")
        if resultat.get("panne") == "trop long":
            phrase += " C'était trop long pour tout faire en direct."
        elif resultat.get("panne"):
            phrase += " Office a refusé la suite."
    else:
        phrase = (f"C'est fait dans {nom} ({faits} changement(s)), "
                  "devant toi. Rien n'est enregistré : Enregistrer ou "
                  "Annuler, à toi de choisir.")
    carte_fin = {"type": "fichier-visible-modifie",
                 "proposition": proposition, "nom": nom,
                 "phrase": phrase, "faits": faits, "total": total}
    return {"chemin": chemin, "phrase": phrase, "changements": faits,
            "total": total, "mode": "visible", "sauvegarde": sauvegarde,
            "carte": ":::carte " + json.dumps(carte_fin,
                                              ensure_ascii=False) + " :::"}


def _lire_fin_visible(proposition):
    try:
        with open(_chemin_fin_visible(proposition), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        raise Erreur("rien à annuler ou enregistrer : proposition "
                     "introuvable ou trop ancienne")


def _zone_changee(fin, lecture):
    """Vrai si l'utilisateur a changé la même zone depuis nos changements
    (alors Annuler refuse plutôt que d'écraser son travail). Seules des
    cases Excel précises se remettent à côté d'autres changements ; pour le
    reste (texte, lignes ajoutées), le document doit être resté tel quel."""
    contenu = lecture.get("contenu") or {}
    empreinte = _empreinte_contenu(
        contenu, str(lecture.get("chemin_office") or fin["chemin"]))
    if fin.get("empreinte_apres") and empreinte == fin["empreinte_apres"]:
        return False
    etapes = fin.get("etapes") or []
    if fin["format"] != "excel" or any(
            e.get("type") not in ("excel_cellule", "excel_mise_en_forme")
            for e in etapes):
        return True
    attendus = {}
    for etape in etapes:                # la dernière écriture compte
        if etape["type"] == "excel_cellule":
            attendus[(etape["feuille"], etape["cellule"])] = \
                etape.get("formule") or str(etape.get("valeur", ""))
    for (nom, ref), attendu in attendus.items():
        feuille = next((f for f in contenu.get("feuilles") or []
                        if f.get("nom") == nom), None)
        if feuille is None:
            return True
        cellule = _cellule_snapshot(feuille, ref)
        actuel = cellule.get("formule") or str(cellule.get("valeur") or "")
        if actuel != attendu:
            try:
                if float(actuel) == float(attendu):     # 150 et 150.0
                    continue
            except ValueError:
                pass
            return True
    return False


def _action_visible(brut, action):
    """Enregistrer / Annuler de la carte de fin : clic de l'utilisateur
    dans l'appli seulement (clé Go), jamais SAM tout seul."""
    if not suppression._preuve_appli(dossier_donnees()):
        raise Erreur("ce bouton ne marche que depuis l'appli, après ton "
                     "clic")
    proposition = str((brut or {}).get("proposition") or "")
    fin = _lire_fin_visible(proposition)
    if fin.get("annule"):
        raise Erreur("déjà annulé : ton fichier est comme avant")
    application, chemin = fin["application"], fin["chemin"]
    lecture = _lire_visible(application, chemin, bool(fin.get("detail")))
    if lecture.get("etat") != "trouve":
        raise Erreur(_raison_visible(lecture.get("etat", ""), application))
    if action == "enregistrer":
        if lecture.get("lecture_seule"):
            raise Erreur(_raison_visible("lecture_seule", application))
        resultat = _visible_appeler({"operation": "enregistrer",
                                     "application": application,
                                     "chemin": chemin})
        if resultat.get("etat") != "fait":
            raise Erreur(_raison_visible(resultat.get("etat", "occupe"),
                                         application)
                         + " : rien n'a été enregistré par moi")
        fin["enregistre"] = True
        Moteur().enregistrer(_chemin_fin_visible(proposition), json.dumps(
            fin, ensure_ascii=False).encode("utf-8"))
        return {"ok": True,
                "phrase": f"Enregistré : {os.path.basename(chemin)} est "
                          "à jour sur le disque."}
    # annuler
    if _zone_changee(fin, lecture):
        raise Erreur("tu as changé la même zone depuis : je n'annule "
                     "pas par-dessus ton travail. Une sauvegarde "
                     "d'avant est gardée dans le dossier de MarexGen.")
    if fin["format"] == "word":
        resultat = {"etat": "autre"}
        if fin.get("annulation"):
            resultat = _visible_appeler({
                "operation": "annuler_word", "application": application,
                "chemin": chemin, "texte_avant": fin["texte_avant"]})
        if resultat.get("etat") == "autre":
            raise Erreur("tu as fait autre chose dans Word depuis : fais "
                         "Ctrl+Z dans Word jusqu'à retrouver ton texte. "
                         "Une sauvegarde d'avant est gardée.")
        if resultat.get("etat") != "fait":
            raise Erreur(_raison_visible(resultat.get("etat", "occupe"),
                                         application))
        return _fin_annulee(fin, proposition)
    inverses = _plan_inverse(fin.get("etapes") or [])
    demande_ps = {"operation": "modifier", "application": application,
                  "chemin": chemin, "etapes": inverses, "pause_ms": 0,
                  "fichier_arret": ""}
    demande_ps["sauvegarde"] = _chemin_sauvegarde_visible(chemin)
    resultat = _visible_appeler(demande_ps)
    if resultat.get("etat") == "sauvegarde_echec":
        raise Erreur("sauvegarde impossible : je n'ai rien annulé")
    if resultat.get("etat") != "fait":
        raise Erreur(_raison_visible(resultat.get("etat", "occupe"),
                                     application))
    return _fin_annulee(fin, proposition)


def _fin_annulee(fin, proposition):
    fin["annule"] = True
    Moteur().enregistrer(_chemin_fin_visible(proposition), json.dumps(
        fin, ensure_ascii=False).encode("utf-8"))
    return {"ok": True,
            "phrase": "Annulé : ton fichier ouvert est revenu comme "
                      "avant mes changements. Rien n'a été enregistré "
                      "par moi."}



# ── Lot 18-3 B : convertir avec Filee (jamais téléchargé ici) ───────────────
# Options vérifiées sur https://filee.sh/cli/ le 2026-12-27 :
#   filee convert <fichiers...> --to <format> -o <dossier> --json
#   [--overwrite/--skip] ; codes 0 ok, 1 échecs, 2 mauvais arguments,
#   3 rien à convertir ; JSON {converted, skipped, failed,
#   files[{source, state, outputs, error}]} ; filee version ;
#   portable = filee-cli.exe dans le dossier ou cli/ dans le PATH.
# Jamais watch, jamais --move-originals, original jamais touché.
LIEN_FILEE = "https://filee.sh/cli/"


def _trouver_filee():
    """Le programme en ligne de commande, jamais la fenêtre de Filee.

    Dans le dossier de la version portable, « Filee.exe » est la fenêtre et
    « filee-cli.exe » la commande ; « filee.exe » n'est la commande que dans
    le sous-dossier « cli ». Windows : .exe seulement, un .cmd passerait par
    l'interpréteur, où un nom de fichier avec « & » deviendrait un ordre."""
    dossier = _reglages_office()["filee_dossier"].strip()
    if dossier:
        lieux = [("", "filee-cli.exe"), ("cli", "filee-cli.exe"),
                 ("cli", "filee.exe")]
        if os.path.basename(os.path.normpath(dossier)).lower() == "cli":
            lieux.append(("", "filee.exe"))
        for sous, nom in lieux:
            candidat = os.path.join(dossier, sous, nom)
            if os.path.isfile(candidat):
                return candidat
        # Réglage prioritaire mais vide (dossier déplacé…) : on continue
        # ci-dessous au lieu de déclarer Filee absent.
    noms = ("filee-cli.exe", "filee.exe") if os.name == "nt" \
        else ("filee-cli", "filee")
    for nom in noms:
        trouve = shutil.which(nom)
        if trouve:
            voisin = os.path.join(os.path.dirname(trouve), "filee-cli.exe")
            return voisin if os.path.isfile(voisin) else trouve
    # Lot 19-2 : après la façon actuelle, l'état partagé et les dossiers
    # Outils (Filee installé par MarexGen-Tools). outils.chemin rend
    # Filee.exe, la fenêtre : la commande est à côté, jamais elle-même.
    trouve = outils.chemin("filee")
    if trouve:
        return _cli_filee_depuis(trouve)
    return None


def _cli_filee_depuis(chemin):
    """La commande Filee depuis le programme trouvé par outils.py."""
    base = os.path.basename(chemin).lower()
    if base in ("filee-cli.exe", "filee-cli"):
        return chemin
    dossier = os.path.dirname(chemin)
    if base == "filee.exe" and os.path.basename(dossier).lower() == "cli":
        return chemin
    for sous, nom in (("", "filee-cli.exe"), ("cli", "filee-cli.exe"),
                      ("cli", "filee.exe")):
        candidat = os.path.join(dossier, sous, nom)
        if os.path.isfile(candidat):
            return candidat
    # Filee.exe sans commande à côté = la fenêtre seule : jamais lancée.
    return chemin if base == "filee" else None


def _env_filee():
    """Environnement du seul processus Filee : le dossier de ffmpeg
    (trouvé par outils.py) ajouté au PATH, rien d'autre ne change.
    None si ffmpeg est absent : environnement actuel inchangé."""
    ffmpeg = outils.chemin("ffmpeg")
    if not ffmpeg:
        return None
    dossier = os.path.dirname(ffmpeg)
    if not dossier:
        return None
    env = dict(os.environ)
    actuel = env.get("PATH", "")
    parties = [p for p in actuel.split(os.pathsep) if p]
    if dossier.lower() not in [p.lower() for p in parties]:
        env["PATH"] = os.pathsep.join([dossier, *parties])
    return env


def _version_filee(exe):
    try:
        resultat = subprocess.run([exe, "version"], capture_output=True,
                                  text=True, encoding="utf-8",
                                  errors="replace", timeout=10,
                                  stdin=subprocess.DEVNULL,
                                  creationflags=CREATE_NO_WINDOW
                                  if os.name == "nt" else 0)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    lignes = (resultat.stdout or resultat.stderr or "").strip().splitlines()
    return lignes[0].strip()[:80] if lignes else ""


def filee_etat():
    exe = _trouver_filee()
    if not exe:
        return {"trouve": False, "chemin": "", "version": "",
                "confirme": False, "lien": LIEN_FILEE,
                "phrase": "Filee : absent. Je ne télécharge rien ; "
                          f"tu peux l'installer depuis {LIEN_FILEE} "
                          "puis choisir son dossier ici."}
    version = _version_filee(exe)
    confirme = _reglages_office()["filee_confirme"] == exe
    return {"trouve": True, "chemin": exe, "version": version,
            "confirme": confirme, "lien": LIEN_FILEE,
            "phrase": f"Filee : trouvé ({exe}"
                      + (f", {version}" if version else "") + ")"
                      + ("" if confirme else
                         " — confirme-le une première fois pour que "
                         "je l'utilise")}


def _tuer_arbre(pid):
    """Ferme notre seul processus Filee et ses enfants."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"],
                           capture_output=True, timeout=10,
                           creationflags=CREATE_NO_WINDOW)
        else:
            os.killpg(os.getpgid(int(pid)), 9)
    except Exception:
        try:
            os.kill(int(pid), 9)
        except Exception:
            pass


def _executer_filee(args, delai):
    """Arguments séparés, sans shell. Délai dépassé : notre processus et
    ses enfants sont fermés, rien d'autre."""
    if _executeur_filee is not None:
        return _executeur_filee(args, delai)
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    env = _env_filee()          # ffmpeg au PATH de ce seul processus
    if env is not None:
        kwargs["env"] = env
    processus = subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
        errors="replace", **kwargs)
    try:
        sortie, erreurs = processus.communicate(timeout=delai)
    except subprocess.TimeoutExpired:
        _tuer_arbre(processus.pid)
        try:
            processus.communicate(timeout=10)
        except Exception:
            pass
        raise Erreur("conversion trop longue, je l'ai arrêtée : ton "
                     "fichier d'origine n'a pas bougé")
    return processus.returncode, sortie or "", erreurs or ""


def _publier_converti(chemin_sortie, format_):
    """Range dans data/fichiers, jamais par-dessus : _2, _3…"""
    dossier = os.path.join(dossier_donnees(), "fichiers")
    os.makedirs(dossier, exist_ok=True)
    tige = os.path.splitext(os.path.basename(chemin_sortie))[0]
    ext = os.path.splitext(chemin_sortie)[1].lstrip(".") or format_
    n = 1
    while True:
        suffixe = "" if n == 1 else f"_{n}"
        candidat = _chemin_sur(os.path.join(
            dossier, f"{tige}{suffixe}.{ext}"))
        try:
            fd = os.open(candidat, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                         0o644)
            break
        except FileExistsError:
            n += 1
    try:
        with open(chemin_sortie, "rb") as source, \
                os.fdopen(fd, "wb") as cible:
            shutil.copyfileobj(source, cible)
    except OSError as e:
        try:
            os.unlink(candidat)
        except OSError:
            pass
        raise Erreur("impossible de ranger le fichier converti "
                     f"({_raison_refus(e)})")
    return candidat


def _un_seul_pdf(sorties, dossier, attendus):
    """« Mets ces photos en un seul PDF » : Filee en fait un par photo."""
    import pypdf
    if len(sorties) < attendus:
        raise Erreur("une des conversions a échoué : je ne te rends pas un "
                     "PDF incomplet, tes fichiers n'ont pas bougé")
    ecrivain = pypdf.PdfWriter()
    for produit in sorties:
        reel = os.path.realpath(produit)
        if os.path.dirname(reel) != os.path.realpath(dossier):
            raise Erreur("sortie de Filee inattendue : rien n'est gardé")
        with open(reel, "rb") as f:
            for page in _pdf_lecteur(f.read()).pages:
                ecrivain.add_page(page)
    tige = os.path.splitext(os.path.basename(sorties[0]))[0]
    sous = os.path.join(dossier, "ensemble")
    os.makedirs(sous, exist_ok=True)
    cible = os.path.join(sous, f"{tige}_ensemble.pdf")
    with open(cible, "wb") as f:
        ecrivain.write(f)
    return cible


def convertir(brut):
    """« Convertis ce PDF en Word » : nouveau fichier, original intact,
    donc pas de carte d'accord. Au-delà de 20 fichiers : demander."""
    brut = brut if isinstance(brut, dict) else {}
    fichiers_bruts = brut.get("fichiers") or (
        [brut["fichier"]] if brut.get("fichier") else [])
    format_ = str(brut.get("format") or "").strip().lower().lstrip(".")
    if not fichiers_bruts or not isinstance(fichiers_bruts, list):
        raise Erreur("indique le ou les fichiers à convertir")
    if not re.fullmatch(r"[a-z0-9]{1,10}", format_):
        raise Erreur("indique le format voulu (exemple : docx, pdf, jpg)")
    if len(fichiers_bruts) > 20 and not brut.get("confirme"):
        return {"demande_confirmation": True, "total": len(fichiers_bruts),
                "phrase": f"{len(fichiers_bruts)} fichiers à convertir "
                          f"en .{format_} : tu confirmes ?"}
    chemins = []
    for brut_chemin in fichiers_bruts:
        if str(brut_chemin).lower().startswith(("http://", "https://")):
            raise Erreur("ce fichier est sur OneDrive ou SharePoint "
                         "(adresse https) : enregistre-le sur ton PC, "
                         "puis redemande-moi")
        chemin = _chemin_sur(brut_chemin)
        if not os.path.isfile(chemin):
            raise Erreur("fichier introuvable : "
                         + os.path.basename(chemin))
        chemins.append(chemin)
    # Word -> PDF et documents MarexGen : ce qui existe est gardé
    # (carte d'accord comprise), Filee pour le reste.
    if format_ == "pdf" and len(chemins) == 1 \
            and _extension(chemins[0]) in EXT_WORD:
        proposition = proposer({"fichier": chemins[0],
                                "actions": [{"type": "exporter_pdf"}]})
        proposition["phrase"] = ("Je garde l'enregistrement PDF depuis "
                                 "Word qui existe déjà : accepte la "
                                 "carte si elle te convient.")
        return proposition
    etat = filee_etat()
    if not etat["trouve"]:
        raise Erreur(etat["phrase"])
    if not etat["confirme"]:
        raise Erreur(f"Filee trouvé ({etat['chemin']}"
                     + (f", {etat['version']}" if etat["version"] else "")
                     + ") : confirme-le une première fois dans "
                     "Réglages > Documents, puis redemande-moi. Je ne "
                     "lance rien sans ton accord.")
    notes = []
    if format_ in ("docx", "doc") and any(
            _extension(c) == "pdf" for c in chemins):
        notes.append("PDF vers Word : la mise en page peut changer, "
                     "relis le résultat.")
    taille = sum(os.path.getsize(c) for c in chemins)
    delai = min(1800, 120 + int(taille / (10 * 1024 * 1024)) * 30
                + len(chemins) * 10)
    dossier_travail = os.path.join(dossier_donnees(),
                                   "fichiers-office-tmp")
    os.makedirs(dossier_travail, exist_ok=True)
    sortie = tempfile.mkdtemp(prefix="filee-", dir=dossier_travail)
    try:
        args = [etat["chemin"], "convert", *chemins, "--to", format_,
                "-o", sortie, "--json"]     # même nom : Filee numérote
        code, texte_sortie, erreurs = _executer_filee(args, delai)
        rapport = {}
        for essai in [texte_sortie or ""] \
                + (texte_sortie or "").strip().splitlines()[::-1]:
            try:
                rapport = json.loads(essai.lstrip("\ufeff"))
            except ValueError:
                continue
            if isinstance(rapport, dict):
                break
            rapport = {}
        messages = " ".join(
            [erreurs or ""]
            + [str(f.get("error") or "") for f in rapport.get("files") or []
               if isinstance(f, dict)]).lower()
        for moteur in ("ffmpeg", "libreoffice"):
            if moteur in messages:
                nom = "FFmpeg" if moteur == "ffmpeg" else "LibreOffice"
                raise Erreur(f"cette conversion demande {nom} en plus, "
                             "absent ou introuvable : je m'arrête, je "
                             "ne télécharge rien. Installe-le toi-même "
                             "si tu veux, puis redemande-moi.")
        if code == 2:
            raise Erreur("Filee refuse ces arguments (format peut-être "
                         "non pris en charge) : rien n'est converti, "
                         "ton fichier n'a pas bougé")
        if code == 3:
            raise Erreur("Filee n'a rien à convertir (déjà dans ce "
                         "format ?) : ton fichier n'a pas bougé")
        sorties = []
        for entree in rapport.get("files") or []:
            if not isinstance(entree, dict):
                continue
            for produit in entree.get("outputs") or []:
                sorties.append(str(produit))
        if not sorties:
            # Repli : ce que Filee a réellement écrit dans le dossier
            # de travail contrôlé.
            sorties = [os.path.join(sortie, nom)
                       for nom in sorted(os.listdir(sortie))]
        equivalents = {format_, {"jpg": "jpeg", "jpeg": "jpg",
                                 "tif": "tiff", "tiff": "tif"}.get(
                                     format_, format_)}
        ranges, refuses = [], []
        if brut.get("un_seul") and format_ == "pdf" and len(sorties) > 1:
            sorties = [_un_seul_pdf(sorties, sortie, len(chemins))]
        for produit in sorties:
            try:
                fichiers.verifier_chemin_brut(produit)
                reel = os.path.realpath(produit)
                if os.path.commonpath([reel, os.path.realpath(sortie)]) \
                        != os.path.realpath(sortie):
                    refuses.append(produit)
                    continue
                if not os.path.isfile(reel) or os.path.getsize(reel) == 0:
                    refuses.append(produit)
                    continue
                if _extension(reel) not in equivalents:
                    refuses.append(produit)
                    continue
                ranges.append(_publier_converti(reel, format_))
            except (fichiers.Erreur, OSError, ValueError):
                refuses.append(produit)
        if not ranges:
            raise Erreur("Filee n'a rien produit de valable (sortie "
                         "absente, vide ou mauvais format) : ton "
                         "fichier d'origine n'a pas bougé")
        echecs = int(rapport.get("failed") or 0)
        phrase = (f"Converti en .{format_} : "
                  + ", ".join(os.path.basename(c) for c in ranges)
                  + ". Ton fichier d'origine n'a pas bougé.")
        if echecs or code == 1:
            phrase += (f" Attention : {echecs or 'des'} conversion(s) "
                       "en échec, les autres sont là.")
        if notes:
            phrase += " " + " ".join(notes)
        cartes = [":::carte " + json.dumps(
            {"type": "fichier", "chemin": chemin}, ensure_ascii=False)
            + " :::" for chemin in ranges[:10]]
        return {"chemins": ranges, "phrase": phrase, "notes": notes,
                "cartes": cartes, "carte": cartes[0] if cartes else ""}
    finally:
        shutil.rmtree(sortie, ignore_errors=True)


# ── Service : inspecter -> proposer -> copier -> modifier -> vérifier ──────
def _convertir_ancien(chemin, octets):
    """Ancien format lu par Office (temporaire, rien n'est gardé)."""
    demande = {"fichier": chemin, "actions": [{"type": "convertir"}],
               "_ext_sortie": EXT_ANCIENS[_extension(chemin)]}
    nouveaux, _, _ = MOTEURS["office"].modifier(demande, octets)
    return nouveaux


def inspecter(chemin):
    chemin, octets = _lire_octets(chemin)
    format_ = _format(chemin)
    if format_ == "ancien" and MOTEURS["office"].disponible(
            {"doc": "word", "xls": "excel", "ppt": "powerpoint"}[
                _extension(chemin)]):
        nouveaux = _convertir_ancien(chemin, octets)
        format_modern = {"docx": "word", "xlsx": "excel",
                         "pptx": "powerpoint"}[
                             EXT_ANCIENS[_extension(chemin)]]
        info = MOTEURS[format_modern].inspecter(chemin, nouveaux)
        info["format"] = info["format"] + " (ancien ." \
            + _extension(chemin) + ")"
    else:
        moteur = MOTEURS["office"] if format_ == "ancien" \
            else MOTEURS[format_]
        info = moteur.inspecter(chemin, octets)
    info.pop("_texte", None)
    info["chemin"] = chemin
    info["empreinte"] = _empreinte(octets)
    return info


def lire(chemin, debut=0):
    chemin, octets = _lire_octets(chemin)
    format_ = _format(chemin)
    if format_ == "ancien":
        application = {"doc": "word", "xls": "excel",
                       "ppt": "powerpoint"}[_extension(chemin)]
        if not MOTEURS["office"].disponible(application):
            raise Erreur("ancien format : il faut Microsoft Office pour "
                         "le lire, il est absent sur ce PC")
        nouveaux = _convertir_ancien(chemin, octets)
        format_modern = {"docx": "word", "xlsx": "excel",
                         "pptx": "powerpoint"}[
                             EXT_ANCIENS[_extension(chemin)]]
        info = MOTEURS[format_modern].inspecter(chemin, nouveaux)
        return fichiers.troncon_texte(info.get("_texte", ""), debut)
    info = MOTEURS[format_].inspecter(chemin, octets)
    return fichiers.troncon_texte(info.get("_texte", ""), debut)


def _valider_demande(brut):
    if not isinstance(brut, dict):
        raise Erreur("demande illisible (JSON attendu)")
    demande = brut.get("demande") if isinstance(brut.get("demande"), dict) \
        else brut
    if not demande.get("fichier"):
        raise Erreur("indique le fichier à modifier")
    actions = demande.get("actions")
    if not isinstance(actions, list) or not actions:
        raise Erreur("indique au moins une action")
    for action in actions:
        if not isinstance(action, dict) or not action.get("type"):
            raise Erreur("chaque action doit avoir un type")
    chemin = _chemin_sur(demande["fichier"])
    demande = dict(demande)
    demande["fichier"] = chemin
    demande["remplacer_original"] = bool(demande.get("remplacer_original"))
    if demande.get("fichiers"):
        demande["fichiers"] = [_chemin_sur(f) for f in demande["fichiers"]]
    return demande


def _ext_sortie(demande, format_):
    ext = _extension(demande["fichier"])
    types = [a.get("type") for a in demande["actions"]]
    if "exporter_pdf" in types:
        if format_ != "word":
            raise Erreur("l'enregistrement en PDF n'est prévu que depuis "
                         "Word")
        return "pdf"
    if format_ == "ancien":
        return EXT_ANCIENS[ext]
    return ext


def _choisir_moteur(demande, format_, octets):
    """Direct si simple et sûr, sinon Office, sinon refus clair."""
    types = [a.get("type") for a in demande["actions"]]
    if format_ == "ancien" or "exporter_pdf" in types \
            or "convertir" in types:
        return MOTEURS["office"]
    return MOTEURS[format_]


def _preparer(demande, executer=True, ignorer_ouvert=False):
    """Inspecte, choisit le moteur, essaie la modification en mémoire
    (proposer n'écrit rien ; modifier réutilise exactement ce résultat)."""
    chemin, octets = _lire_octets(demande["fichier"], pour_modifier=True,
                                  ignorer_ouvert=ignorer_ouvert)
    format_ = _format(chemin)
    demande["fichier"] = chemin
    demande["_ext_sortie"] = _ext_sortie(demande, format_)
    if demande["remplacer_original"] \
            and demande["_ext_sortie"] != _extension(chemin):
        raise Erreur("le résultat change de format : je te rends un "
                     "nouveau fichier, l'original reste")
    autres = []
    for autre in demande.get("fichiers") or []:
        _, octets_autre = _lire_octets(autre, pour_modifier=False)
        if _format(autre) != format_:
            raise Erreur("tous les fichiers à fusionner doivent être du "
                         "même format")
        autres.append(octets_autre)
    moteur = _choisir_moteur(demande, format_, octets)
    info_avant = None
    if format_ != "ancien":
        info_avant = MOTEURS[format_].inspecter(chemin, octets)
    try:
        if not executer and moteur.nom == "office":
            nouveaux, baisses = None, {}
            changements = moteur.changements_descriptifs(
                demande, octets)
        else:
            nouveaux, changements, baisses = moteur.modifier(
                demande, octets, autres)
    except _BesoinOffice as besoin:
        # Le direct ne sait pas faire proprement : Office, ou refus.
        office = MOTEURS["office"]
        application = format_
        if not office.disponible(application):
            raise Erreur(
                f"cette action ({besoin}) demande "
                f"{_APPS_OFFICE.get(application, 'Microsoft Office')}, "
                "absent sur ce PC : je ne te rends pas un résultat à "
                "moitié fait")
        if executer:
            nouveaux, changements, baisses = office.modifier(
                demande, octets, autres)
        else:
            nouveaux, baisses = None, {}
            changements = office.changements_descriptifs(demande, octets)
        moteur = office
    return {"chemin": chemin, "octets": octets, "format": format_,
            "moteur": moteur.nom, "info_avant": info_avant,
            "nouveaux": nouveaux, "changements": changements,
            "baisses": baisses,
            "empreinte": _empreinte(octets),
            "empreintes_autres": [_empreinte(o) for o in autres]}


def _hash_proposition(demande, changements, empreinte):
    propre = {k: v for k, v in demande.items()
              if not k.startswith("_")
              and k not in ("proposition", "hash", "empreinte")}
    canonique = json.dumps(
        {"demande": propre, "changements": changements,
         "empreinte": empreinte},
        ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canonique.encode("utf-8")).hexdigest()


def _chemin_proposition(proposition):
    if not re.fullmatch(r"[0-9a-f]{16}", str(proposition or "")):
        raise Erreur("proposition illisible : propose à nouveau")
    return os.path.join(dossier_donnees(), "documents",
                        "propositions-fichiers", f"{proposition}.json")


def _garder_proposition(proposition, contenu):
    """L'écran lit la carte ici, jamais dans le texte recopié par SAM : ce
    que l'utilisateur voit est toujours ce qui sera fait."""
    chemin = _chemin_proposition(proposition)
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    Moteur().enregistrer(chemin, json.dumps(
        contenu, ensure_ascii=False).encode("utf-8"))


def _relire_proposition(brut):
    if isinstance(brut, dict) and brut.get("proposition") \
            and not brut.get("fichier") and not brut.get("demande"):
        try:
            with open(_chemin_proposition(brut["proposition"]),
                      encoding="utf-8") as f:
                garde = json.load(f)
        except (OSError, ValueError):
            raise Erreur("proposition introuvable ou trop ancienne : "
                         "propose à nouveau les changements")
        return {**garde["demande"], "proposition": brut["proposition"],
                "hash": garde["hash"], "empreinte": garde["empreinte"],
                "_visible": garde.get("visible")}
    return brut


def proposer(brut, _note_prefixe="", _ignorer_ouvert=False):
    """Les changements en français simple, avant/après. N'écrit rien.

    Lot 18-3 B : fichier déjà ouvert dans Word/Excel/PowerPoint ->
    mode Visible selon Réglages > Documents (demander / devant moi /
    copie), carte d'accord obligatoire dans tous les cas."""
    demande = _valider_demande(brut)
    if str(demande["fichier"]).lower().startswith(("http://", "https://")):
        raise Erreur("ce fichier est sur OneDrive ou SharePoint "
                     "(adresse https) : enregistre-le sur ton PC, puis "
                     "redemande-moi ; je te proposerai une copie")
    format_ = _format(demande["fichier"])
    mode_demande = demande.get("mode") if demande.get("mode") in (
        "visible", "copie") else None
    montre_moi = bool(demande.get("montre_moi"))
    if format_ in ("word", "excel", "powerpoint") \
            and not demande.get("remplacer_original"):
        # « Montre-moi » explicite prime sur le réglage, sauf mode copie
        # demandé dans la même demande.
        choix = mode_demande or ("visible" if montre_moi else
                                 _reglages_office()["office_fichier_ouvert"])
        ouvert = _fichier_ouvert_verrou(demande["fichier"])
        if choix != "copie" and (ouvert or montre_moi
                                 or mode_demande == "visible"):
            application = _application_de(format_)
            lecture = _lire_visible(
                application, demande["fichier"],
                format_ == "word" and _detail_word(demande["actions"]))
            etat = lecture.get("etat")
            if etat in ("absent", "introuvable") and ouvert:
                etat = "coupe"
            if etat == "trouve" and not lecture.get("lecture_seule") \
                    and not lecture.get("protege"):
                try:
                    if choix == "demander" and not mode_demande \
                            and not montre_moi:
                        try:
                            copie = proposer(
                                {**demande, "mode": "copie"},
                                _ignorer_ouvert=True)
                        except Erreur:
                            # Texte tapé mais pas encore enregistré : absent
                            # du disque, seul le direct peut le changer.
                            return _proposer_visible(demande, format_,
                                                     lecture)
                        visible = _proposer_visible(
                            demande, format_, lecture,
                            choix_copie={
                                "proposition": copie["proposition"],
                                "hash": copie["hash"]})
                        visible["choix_copie"] = {
                            "proposition": copie["proposition"]}
                        return visible
                    return _proposer_visible(demande, format_, lecture)
                except _PasVisible:
                    return proposer(
                        {**demande, "mode": "copie"},
                        _note_prefixe="Cette action se fait en copie, "
                        "pas en direct dans ta fenêtre. ",
                        _ignorer_ouvert=True)
            if etat in ("absent", "introuvable") and not ouvert \
                    and (montre_moi or mode_demande == "visible"):
                nom = os.path.basename(demande["fichier"])
                carte = {"type": "ouvrir-fichier",
                         "chemin": demande["fichier"], "nom": nom,
                         "phrase": f"{nom} n'est pas ouvert : ouvre-le, "
                         "puis redemande-moi de le modifier devant toi."}
                return {"ouvrir": True, "nom": nom,
                        "phrase": carte["phrase"],
                        "carte": ":::carte " + json.dumps(
                            carte, ensure_ascii=False) + " :::"}
            if etat != "absent" or ouvert:
                raison = _raison_visible(
                    "lecture_seule" if lecture.get("lecture_seule")
                    else "protege" if lecture.get("protege") else etat,
                    application)
                return proposer(
                    {**demande, "mode": "copie"},
                    _note_prefixe=raison.capitalize()
                    + " ; je te propose une copie (tes changements pas "
                    "encore enregistrés n'y seront pas). ",
                    _ignorer_ouvert=True)
        elif choix == "copie" and ouvert:
            _ignorer_ouvert = True
            demande["mode"] = "copie"
            if not _note_prefixe:
                _note_prefixe = ("Ton fichier est ouvert : la copie "
                                 "part du fichier du disque, sans tes "
                                 "changements pas encore enregistrés. ")
    preparation = _preparer(demande, executer=False,
                            ignorer_ouvert=_ignorer_ouvert)
    changements = preparation["changements"]
    if not changements:
        raise Erreur("aucun changement à faire")
    empreinte = preparation["empreinte"]
    hash_ = _hash_proposition(demande, changements, empreinte)
    proposition = hash_[:16]
    nom = os.path.basename(demande["fichier"])
    notes = [_note_prefixe] if _note_prefixe else []
    if demande["_ext_sortie"] != _extension(demande["fichier"]):
        notes.append("Le résultat sortira en ."
                     + demande["_ext_sortie"] + ".")
    if demande["remplacer_original"]:
        notes.append("Attention : l'original sera remplacé (une "
                     "sauvegarde sera gardée).")
    else:
        notes.append("Ton fichier d'origine ne bougera pas : tu recevras "
                     "une copie modifiée.")
    if preparation["moteur"] == "office":
        notes.append("Microsoft Office fera ce travail en arrière-plan.")
    carte = {
        "type": "modifier-fichier", "proposition": proposition,
        "hash": hash_, "nom": nom, "total": len(changements),
        "remplacer_original": demande["remplacer_original"],
        "changements": [{"avant": _court(c["avant"], 80),
                         "apres": _court(c["apres"], 80)}
                        for c in changements[:20]],
        "note": " ".join(notes)}
    _nettoyer_temporaires()
    _garder_proposition(proposition, {
        "carte": carte, "hash": hash_, "empreinte": empreinte,
        "demande": {k: v for k, v in demande.items()
                    if not k.startswith("_")}})
    # Sans l'empreinte : le pont masque les longs codes (comme un secret)
    # avant que SAM les lise, et la carte recopiée serait illisible.
    courte = {"type": "modifier-fichier", "proposition": proposition,
              "nom": nom}
    return {"proposition": proposition, "hash": hash_,
            "empreinte": empreinte, "nom": nom,
            "total": len(changements),
            "changements": carte["changements"],
            "remplacer_original": demande["remplacer_original"],
            "note": carte["note"],
            "moteur": preparation["moteur"],
            "carte": ":::carte " + json.dumps(courte, ensure_ascii=False)
                     + " :::"}


def _preuve_accord(proposition, hash_):
    """Accord donné sur la carte (preuve écrite par l'appli, consommée une
    fois, 10 minutes), ou écran de l'appli (clé Go). Sans elle — Godmode
    compris — rien n'est modifié."""
    if suppression._preuve_appli(dossier_donnees()):
        return True
    if not re.fullmatch(r"[0-9a-f]{16}", proposition or ""):
        return False
    chemin = os.path.join(dossier_donnees(), "documents",
                          f"accord-modification-{proposition}.json")
    try:
        with open(chemin, encoding="utf-8") as f:
            preuve = json.load(f)
        age = time.time() - os.stat(chemin).st_mtime
        os.unlink(chemin)
    except (OSError, ValueError):
        return False
    return -5 <= age <= 600 and hmac.compare_digest(
        str(preuve.get("hash") or ""), hash_ or "")


def _verifier(preparation, demande):
    """Rouvrir le résultat et comparer : le changement est là (l'inspection
    réussit et le contenu diffère), aucun compteur n'a baissé sans demande.
    Sinon le résultat est jeté et l'utilisateur prévenu."""
    format_sortie = {"docx": "word", "docm": "word", "xlsx": "excel",
                     "xlsm": "excel", "pptx": "powerpoint",
                     "pptm": "powerpoint", "pdf": "pdf"}.get(
                         demande["_ext_sortie"], preparation["format"])
    if format_sortie == "ancien":
        raise Erreur("résultat illisible : je le jette, ton fichier n'a "
                     "pas bougé")
    moteur = MOTEURS[format_sortie]
    try:
        info_apres = moteur.inspecter(demande["fichier"],
                                      preparation["nouveaux"])
    except Erreur:
        raise Erreur("le résultat ne se rouvre pas : je le jette, ton "
                     "fichier n'a pas bougé")
    if preparation["moteur"] == "office" and format_sortie != "pdf":
        for action in demande["actions"]:
            apres = action.get("apres")
            if action.get("type") == "remplacer_texte" and apres \
                    and " ".join(str(apres).split()) not in " ".join(
                        info_apres.get("_texte", "").split()):
                raise Erreur("texte introuvable dans le fichier : « "
                             f"{_court(action.get('avant'), 60)} ». Rien "
                             "n'est écrit")
    info_avant = preparation["info_avant"]
    if info_avant is not None and info_avant.get("macros") \
            and format_sortie == preparation["format"] \
            and not info_apres.get("macros"):
        raise Erreur("vérification échouée (macros perdues) : je jette le "
                     "résultat, ton fichier n'a pas bougé")
    if info_avant is not None and format_sortie == preparation["format"]:
        for compteur in ("tableaux", "images", "notes", "commentaires",
                         "graphiques", "objets", "diapositives", "pages"):
            avant = info_avant.get(compteur) or 0
            apres = info_apres.get(compteur) or 0
            baisse_demandee = preparation["baisses"].get(compteur, 0)
            if apres < avant - baisse_demandee:
                raise Erreur(
                    f"vérification échouée ({compteur} : {avant} -> "
                    f"{apres}) : je jette le résultat, ton fichier n'a "
                    "pas bougé")
        if len(info_apres.get("feuilles") or []) \
                < len(info_avant.get("feuilles") or []):
            raise Erreur("vérification échouée (une feuille a disparu) : "
                         "je jette le résultat, ton fichier n'a pas bougé")
    if preparation["nouveaux"] == preparation["octets"]:
        raise Erreur("aucun changement dans le résultat : rien n'est écrit")
    return info_apres


def _raison_refus(erreur):
    """Raison donnée par Windows, avec son code, pour pouvoir chercher."""
    code = getattr(erreur, "winerror", None) or erreur.errno
    return f"{erreur.strerror or type(erreur).__name__}, code {code}"


def _publier_copie(chemin_original, ext_sortie, octets):
    """« nom_modifié.ext » dans le dossier de MarexGen (data/fichiers),
    jamais par-dessus un fichier existant. Rien n'est écrit dans Documents
    ou Bureau : Windows les protège contre les programmes comme Python."""
    dossier = os.path.join(dossier_donnees(), "fichiers")
    tige = os.path.splitext(os.path.basename(chemin_original))[0]
    candidat, n = "", 1
    try:
        os.makedirs(dossier, exist_ok=True)
        while True:
            suffixe = "_modifié" if n == 1 else f"_modifié_{n}"
            candidat = _chemin_sur(os.path.join(
                dossier, f"{tige}{suffixe}.{ext_sortie}"))
            try:
                fd = os.open(candidat, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                             0o644)
                break
            except FileExistsError:
                n += 1
    except OSError as e:
        raise Erreur("impossible d'écrire dans le dossier de MarexGen "
                     f"({_raison_refus(e)}) : ton fichier n'a pas bougé")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(octets)
            f.flush()
            os.fsync(f.fileno())
    except OSError as e:
        try:
            os.unlink(candidat)
        except OSError:
            pass
        raise Erreur("copie impossible à écrire "
                     f"({_raison_refus(e)}) : ton fichier n'a pas bougé")
    return candidat


def _sauvegarder_original(chemin, octets):
    dossier = os.path.join(dossier_donnees(), "sauvegardes")
    os.makedirs(dossier, exist_ok=True)
    tige, ext = os.path.splitext(os.path.basename(chemin))
    horodatage = time.strftime("%Y%m%d-%H%M%S")
    n = 1
    while True:
        suffixe = "" if n == 1 else f"-{n}"
        candidat = os.path.join(dossier, f"{tige}-{horodatage}{suffixe}{ext}")
        try:
            fd = os.open(candidat, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                         0o600)
        except FileExistsError:
            n += 1
            continue
        with os.fdopen(fd, "wb") as f:
            f.write(octets)
        return candidat


def _nettoyer_temporaires():
    for dossier, duree in (
            (os.path.join(dossier_donnees(), "fichiers-office-tmp"), 600),
            (os.path.join(dossier_donnees(), "documents",
                          "propositions-fichiers"), 86400)):
        try:
            noms = os.listdir(dossier)
        except OSError:
            continue
        for nom in noms:
            chemin = os.path.join(dossier, nom)
            try:
                if time.time() - os.stat(chemin).st_mtime > duree:
                    os.unlink(chemin)
            except OSError:
                pass


def modifier(brut):
    """Applique exactement ce qui a été proposé, après la carte d'accord."""
    brut = _relire_proposition(brut)
    demande = _valider_demande(brut)
    if demande.get("mode") == "visible" or brut.get("_visible"):
        demande["_visible"] = brut.get("_visible")
        return _modifier_visible(brut, demande)
    proposition = brut.get("proposition") or demande.get("proposition")
    hash_attendu = brut.get("hash") or demande.get("hash")
    empreinte_attendue = brut.get("empreinte") or demande.get("empreinte")
    if not proposition or not hash_attendu or not empreinte_attendue:
        raise Erreur("proposition manquante : propose d'abord les "
                     "changements, puis demande l'accord sur la carte")
    _nettoyer_temporaires()
    preparation = _preparer(
        demande, ignorer_ouvert=demande.get("mode") == "copie")
    if preparation["empreinte"] != empreinte_attendue:
        raise Erreur("le fichier a changé depuis la proposition : je ne "
                     "modifie rien, propose à nouveau les changements")
    hash_ = _hash_proposition(demande, preparation["changements"],
                              preparation["empreinte"])
    if not hmac.compare_digest(hash_, str(hash_attendu)):
        raise Erreur("la proposition a changé : je ne modifie rien, "
                     "propose à nouveau les changements")
    if not _preuve_accord(str(proposition), hash_):
        raise Erreur("accord manquant : la carte « Modifier ce fichier ? » "
                     "doit être acceptée avant de modifier, même en "
                     "Godmode. Rien n'est écrit.")
    _verifier(preparation, demande)
    nouveaux = preparation["nouveaux"]
    sauvegarde = None
    if demande["remplacer_original"]:
        sauvegarde = _sauvegarder_original(preparation["chemin"],
                                           preparation["octets"])
        dossier = os.path.dirname(preparation["chemin"]) or "."
        try:
            fd, tmp = tempfile.mkstemp(prefix=".marexgen-office-", dir=dossier)
        except OSError as e:
            raise Erreur("Windows protège ce dossier : je ne peux pas "
                         "remplacer l'original, il n'a pas bougé "
                         f"({_raison_refus(e)}). Redemande sans remplacer : "
                         "je te rends une copie")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(nouveaux)
                f.flush()
                os.fsync(f.fileno())
            for essai in range(20):
                try:
                    os.replace(tmp, preparation["chemin"])
                    break
                except PermissionError:
                    if essai == 19:
                        raise Erreur("fichier ouvert ailleurs, ou dossier "
                                     "protégé par Windows : l'original "
                                     "n'a pas bougé")
                    time.sleep(0.05)
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        resultat = preparation["chemin"]
        phrase = (f"J'ai modifié {os.path.basename(resultat)} "
                  f"({len(preparation['changements'])} changement(s)) ; "
                  "une sauvegarde de l'ancien est gardée.")
    else:
        resultat = _publier_copie(
            preparation["chemin"], demande["_ext_sortie"], nouveaux)
        phrase = (f"J'ai créé {os.path.basename(resultat)} "
                  f"({len(preparation['changements'])} changement(s)) ; "
                  "ton fichier d'origine n'a pas bougé.")
    carte = {"type": "fichier-modifie", "chemin": resultat,
             "phrase": phrase}
    reponse = {"chemin": resultat, "phrase": phrase,
               "changements": len(preparation["changements"]),
               "carte": ":::carte " + json.dumps(carte, ensure_ascii=False)
                        + " :::"}
    if sauvegarde:
        reponse["sauvegarde"] = sauvegarde
    return reponse


def annuler(brut):
    """« Annule » : le fichier modifié va dans la corbeille (carte d'accord
    comme toute suppression) ; l'original n'a jamais bougé."""
    chemin = _chemin_sur((brut or {}).get("chemin") or "")
    tige = os.path.splitext(os.path.basename(chemin))[0]
    if not re.search(r"_modifié(_\d+)?$", tige):
        raise Erreur("je ne mets à la corbeille que le fichier modifié "
                     "que je viens de créer (nom en _modifié)")
    if not os.path.isfile(chemin):
        raise Erreur("fichier modifié introuvable")
    if not suppression.suppression_autorisee(dossier_donnees()):
        raise Erreur("accord manquant : la carte d'accord doit être "
                     "acceptée avant la corbeille, même en Godmode")
    try:
        suppression.vers_corbeille(chemin)
    except suppression.ErreurSuppression as e:
        raise Erreur(str(e)) from e
    return {"ok": True, "phrase": "Le fichier modifié est dans la "
            "corbeille ; ton fichier d'origine n'a jamais bougé."}


def office():
    etat = office_disponible()
    trouves = [_APPS_OFFICE[cle] for cle in ("word", "excel", "powerpoint")
               if etat.get(cle)]
    return {"word": bool(etat.get("word")), "excel": bool(etat.get("excel")),
            "powerpoint": bool(etat.get("powerpoint")),
            "trouves": trouves,
            "phrase": ("Microsoft Office : trouvé ("
                       + ", ".join(trouves) + ")") if trouves
                      else "Microsoft Office : absent"}


# ── CLI ─────────────────────────────────────────────────────────────────────
def main(argv=None):
    parseur = argparse.ArgumentParser(prog="fichiers_office.py")
    sous = parseur.add_subparsers(dest="commande", required=True)
    p_inspecter = sous.add_parser("inspecter")
    p_inspecter.add_argument("chemin")
    p_lire = sous.add_parser("lire")
    p_lire.add_argument("chemin")
    p_lire.add_argument("--debut", type=int, default=0)
    for nom in ("proposer", "modifier", "annuler", "office", "filee",
                "convertir", "annuler-visible", "enregistrer-visible"):
        sous.add_parser(nom)
    try:
        args = parseur.parse_args(argv)
    except SystemExit:
        return 2
    try:
        if args.commande == "inspecter":
            print(json.dumps(inspecter(args.chemin), ensure_ascii=False))
        elif args.commande == "lire":
            print(lire(args.chemin, args.debut), end="")
        elif args.commande == "office":
            print(json.dumps(office(), ensure_ascii=False))
        elif args.commande == "filee":
            print(json.dumps(filee_etat(), ensure_ascii=False))
        else:
            brut = json.loads(sys.stdin.buffer.read().decode("utf-8"))
            fonction = {"proposer": proposer, "modifier": modifier,
                        "annuler": annuler, "convertir": convertir,
                        "annuler-visible": lambda b: _action_visible(
                            b, "annuler"),
                        "enregistrer-visible": lambda b: _action_visible(
                            b, "enregistrer")}[args.commande]
            rendu = fonction(brut)
            if args.commande == "proposer":
                rendu = {k: v for k, v in rendu.items()
                         if k not in ("hash", "empreinte")}
            print(json.dumps(rendu, ensure_ascii=False))
        return 0
    except Erreur as e:
        if args.commande == "lire":
            print(str(e))
        else:
            print(json.dumps({"erreur": str(e)}, ensure_ascii=False))
        return 1
    except (ValueError, UnicodeDecodeError):
        print(json.dumps({"erreur": "demande illisible (JSON UTF-8 "
                          "attendu)"}, ensure_ascii=False))
        return 1
    except Exception as e:
        print(json.dumps({"erreur": f"erreur inattendue "
                          f"({type(e).__name__}) : ton fichier n'a pas "
                          "bougé"}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace",
                               newline="")
    except Exception:
        pass
    sys.exit(main())
