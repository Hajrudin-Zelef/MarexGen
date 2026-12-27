"""Lot 18-3 A : SAM lit et modifie Word, Excel, PowerPoint, PDF et textes.

Un seul contrat pour tous les formats :
inspecter -> proposer -> copier -> modifier -> vérifier -> rendre.

    python fichiers_office.py inspecter "<fichier>"
    python fichiers_office.py lire "<fichier>" [--debut N]
    python fichiers_office.py proposer   (JSON sur stdin, n'écrit rien)
    python fichiers_office.py modifier   (JSON sur stdin, carte d'accord)
    python fichiers_office.py annuler    (JSON sur stdin, corbeille)
    python fichiers_office.py office     (Microsoft Office trouvé ?)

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
« nom_modifié.ext » à côté de l'original (jamais par-dessus un fichier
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


def _lire_octets(chemin, pour_modifier=False):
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
        if not ouvert and os.name == "nt":
            try:
                with open(chemin, "r+b"):
                    pass
            except PermissionError:
                ouvert = True
        if ouvert:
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


def _preparer(demande, executer=True):
    """Inspecte, choisit le moteur, essaie la modification en mémoire
    (proposer n'écrit rien ; modifier réutilise exactement ce résultat)."""
    chemin, octets = _lire_octets(demande["fichier"], pour_modifier=True)
    format_ = _format(chemin)
    demande["fichier"] = chemin
    demande["_ext_sortie"] = _ext_sortie(demande, format_)
    if demande["remplacer_original"] \
            and demande["_ext_sortie"] != _extension(chemin):
        raise Erreur("le résultat change de format : je te rends un "
                     "nouveau fichier à côté, l'original reste")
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
                "hash": garde["hash"], "empreinte": garde["empreinte"]}
    return brut


def proposer(brut):
    """Les changements en français simple, avant/après. N'écrit rien."""
    demande = _valider_demande(brut)
    preparation = _preparer(demande, executer=False)
    changements = preparation["changements"]
    if not changements:
        raise Erreur("aucun changement à faire")
    empreinte = preparation["empreinte"]
    hash_ = _hash_proposition(demande, changements, empreinte)
    proposition = hash_[:16]
    nom = os.path.basename(demande["fichier"])
    notes = []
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
    """« nom_modifié.ext » à côté de l'original, jamais par-dessus un
    fichier existant. Dossier non inscriptible : dossier de MarexGen."""
    dossier, nom = os.path.split(chemin_original)
    tige = os.path.splitext(nom)[0]
    dossiers = [dossier, os.path.join(dossier_donnees(), "fichiers")]
    refus = ""
    for rang, cible_dossier in enumerate(dossiers):
        try:
            os.makedirs(cible_dossier, exist_ok=True)
        except OSError:
            continue
        n = 1
        while True:
            suffixe = "_modifié" if n == 1 else f"_modifié_{n}"
            candidat = os.path.join(cible_dossier,
                                    f"{tige}{suffixe}.{ext_sortie}")
            candidat = _chemin_sur(candidat)
            try:
                fd = os.open(candidat, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                             0o644)
            except FileExistsError:
                n += 1
                continue
            except OSError as e:    # dossier non inscriptible : suivant
                refus = refus or _raison_refus(e)
                break
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(octets)
                    f.flush()
                    os.fsync(f.fileno())
            except OSError as e:
                refus = refus or _raison_refus(e)
                try:
                    os.unlink(candidat)
                except OSError:
                    pass
                break
            return candidat, refus
    raise Erreur("impossible d'écrire le fichier modifié (dossiers non "
                 "inscriptibles) : ton fichier n'a pas bougé")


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
    proposition = brut.get("proposition") or demande.get("proposition")
    hash_attendu = brut.get("hash") or demande.get("hash")
    empreinte_attendue = brut.get("empreinte") or demande.get("empreinte")
    if not proposition or not hash_attendu or not empreinte_attendue:
        raise Erreur("proposition manquante : propose d'abord les "
                     "changements, puis demande l'accord sur la carte")
    _nettoyer_temporaires()
    preparation = _preparer(demande)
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
    notes = []
    sauvegarde = None
    if demande["remplacer_original"]:
        sauvegarde = _sauvegarder_original(preparation["chemin"],
                                           preparation["octets"])
        dossier = os.path.dirname(preparation["chemin"]) or "."
        fd, tmp = tempfile.mkstemp(prefix=".marexgen-office-", dir=dossier)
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
                        raise Erreur("fichier ouvert ailleurs : ferme-le, "
                                     "puis redemande-moi. L'original n'a "
                                     "pas bougé")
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
        resultat, refus = _publier_copie(
            preparation["chemin"], demande["_ext_sortie"], nouveaux)
        if refus:
            notes.append("Windows a refusé la copie à côté de l'original "
                         f"({refus}) : le résultat est dans "
                         f"{os.path.dirname(resultat)}.")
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
    if notes:
        reponse["notes"] = notes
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
    for nom in ("proposer", "modifier", "annuler", "office"):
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
        else:
            brut = json.loads(sys.stdin.buffer.read().decode("utf-8"))
            fonction = {"proposer": proposer, "modifier": modifier,
                        "annuler": annuler}[args.commande]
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
