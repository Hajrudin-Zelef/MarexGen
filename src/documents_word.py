# Lot 19-48 (découpage de documents.py) : rendu Word .docx et PDF (Chromium via
# src/pdf.py). Code déplacé sans changement depuis documents.py ; ne pas importer
# documents ici (chargement en double).

import hashlib
import html
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from documents_base import CREATE_NO_WINDOW, Erreur, RACINE, _eclaircir
from documents_themes import analyser_logo, lire_logo
from documents_types import TYPES
from documents_rendu import (
    _logo_effectif, couleur_etat, generer_html, grouper_rangees,
    ligne_pied, lignes_entete, resoudre_blocs)


# ── rendu Word .docx (bibliothèque standard : zipfile + XML) ────────────────
def _x(texte):
    # Un caractère de contrôle rend le fichier illisible pour Word.
    propre = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]",
                    "", str(texte))
    return html.escape(propre, quote=True)


def _hex(couleur):
    return couleur.lstrip("#").upper()


class _Docx:
    def __init__(self, modele, reglages, compactage=0, images=None,
                 orientation=None):
        # Mêmes réglages que le PDF retenu (point 7) : 1 espaces,
        # 2 marges intérieures des tableaux, 3 texte à 10 pt minimum.
        self.compactage = compactage
        self.theme = modele["theme"]
        self.taille_texte = min(self.theme["taille"], 10) \
            if compactage >= 3 else self.theme["taille"]
        self.reglages = reglages
        self.marges_twips = int(self.theme["marges"] * 56.7)
        self.paysage = orientation == "paysage"
        self.largeur_contenu = (16838 if self.paysage else 11906) \
            - 2 * self.marges_twips
        self.logo_reglage = _logo_effectif(modele, reglages)
        self.logo_octets, self.logo_ext = lire_logo(
            reglages, self.logo_reglage["fichier"])
        # Lot 18-2 F : signature/cachet à poser (mêmes poses que le PDF).
        self.images = images or {}
        self.numerotations = 0
        self.corps = []
        # Lot 18-6 : photos de la fiche, intégrées au fichier (une
        # copie par empreinte, relations dans _paquet).
        self.photos = {}
        self.photo_rang = 0
        self.image_rang = 0

    def _image_ancree(self, pose, x_mm, y_mm):
        """Image flottante ancrée au paragraphe courant : x depuis la
        marge, y depuis le paragraphe. Cachet derrière (behindDoc),
        signature devant ; aucune hauteur ajoutée au texte."""
        genre = pose["genre"]
        cx = int(pose["largeur_mm"] * 36000)
        cy = int(pose["hauteur_mm"] * 36000)
        derriere = 1 if genre == "cachet" else 0
        rang = 1 if genre == "cachet" else 2
        nom = "Signature" if genre == "signature" else "Cachet"
        rid = "rIdSignature" if genre == "signature" else "rIdCachet"
        return (
            '<w:r><w:drawing>'
            f'<wp:anchor distT="0" distB="0" distL="0" distR="0" '
            f'simplePos="0" relativeHeight="{rang}" '
            f'behindDoc="{derriere}" locked="0" layoutInCell="1" '
            f'allowOverlap="1" '
            f'xmlns:wp="http://schemas.openxmlformats.org/'
            f'drawingml/2006/wordprocessingDrawing">'
            '<wp:simplePos x="0" y="0"/>'
            f'<wp:positionH relativeFrom="margin">'
            f'<wp:posOffset>{int(x_mm * 36000)}</wp:posOffset>'
            f'</wp:positionH>'
            f'<wp:positionV relativeFrom="paragraph">'
            f'<wp:posOffset>{int(y_mm * 36000)}</wp:posOffset>'
            f'</wp:positionV>'
            f'<wp:extent cx="{cx}" cy="{cy}"/>'
            '<wp:effectExtent l="0" t="0" r="0" b="0"/>'
            '<wp:wrapNone/>'
            f'<wp:docPr id="{10 + rang}" name="{nom}"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/'
            'drawingml/2006/main"><a:graphicData uri="http://schemas.'
            'openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/'
            'drawingml/2006/picture"><pic:nvPicPr>'
            f'<pic:cNvPr id="{10 + rang}" name="{genre}"/>'
            '<pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/>'
            '<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/>'
            f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"/></pic:spPr></pic:pic>'
            '</a:graphicData></a:graphic></wp:anchor>'
            '</w:drawing></w:r>')

    def _run(self, texte, gras=False, couleur=None, taille=None, italique=False):
        police = _x(self.theme["police"])
        sz = int((taille or self.taille_texte) * 2)
        props = [f'<w:rFonts w:ascii="{police}" w:hAnsi="{police}" '
                 f'w:cs="{police}"/>']      # ordre imposé par le format
        if gras:
            props.append("<w:b/>")
        if italique:
            props.append("<w:i/>")
        if couleur:
            props.append(f'<w:color w:val="{_hex(couleur)}"/>')
        props += [f'<w:sz w:val="{sz}"/>', f'<w:szCs w:val="{sz}"/>']
        lignes = "<w:br/>".join(
            f'<w:t xml:space="preserve">{_x(ligne)}</w:t>'
            for ligne in str(texte).replace("\r\n", "\n").split("\n"))
        return f"<w:r><w:rPr>{''.join(props)}</w:rPr>{lignes}</w:r>"

    def _paragraphe(self, runs, align=None, style=None, avant=0, apres=0,
                    numerotation=None, garder_suivant=False, exact=False):
        props = []
        if style:
            props.append(f'<w:pStyle w:val="{style}"/>')
        if garder_suivant:
            props.append("<w:keepNext/>")
        if numerotation:
            props.append(
                f"<w:numPr><w:ilvl w:val=\"0\"/>"
                f'<w:numId w:val="{numerotation}"/></w:numPr>')
        props.append("<w:wordWrap/>")
        ligne = 'w:line="20" w:lineRule="exact"' if exact \
            else 'w:line="276" w:lineRule="auto"'
        props.append(f'<w:spacing w:before="{avant}" w:after="{apres}" '
                     f'{ligne}/>')
        if align:
            props.append(f'<w:jc w:val="{align}"/>')
        return f"<w:p><w:pPr>{''.join(props)}</w:pPr>{''.join(runs)}</w:p>"

    def _runs_cellule(self, cellule):
        runs = []
        for i, (texte, style) in enumerate(cellule["segments"]):
            if not texte:
                continue
            if runs:
                runs.append("<w:r><w:br/></w:r>")
            if style == "gras":
                couleur_gras = self.theme["couleur_texte"] \
                    if cellule["fond"] == "bandeau" else None
                runs.append(self._run(texte, gras=True,
                                      couleur=couleur_gras))
            elif style == "gris":
                runs.append(self._run(texte, couleur="#66757d"))
            elif style == "note":
                runs.append(self._run(
                    texte, couleur=self.theme["couleur_texte"], taille=9))
            elif style == "italique":
                runs.append(self._run(texte, italique=True))
            elif style == "titre-article":
                runs.append(self._run(
                    texte, gras=True,
                    couleur=self.theme["couleur_principale"]))
            elif style == "libelle-signature":
                runs.append(self._run(
                    texte, gras=True,
                    couleur=self.theme["couleur_principale"]))
            elif style == "etat":
                mot = texte[2:] if texte.startswith("● ") else texte
                runs.append(self._run(texte, gras=True,
                                      couleur=couleur_etat(mot)))
            elif style == "case":
                runs.append(self._run(
                    texte, couleur=self.theme["couleur_principale"],
                    taille=12))
            else:
                gras = cellule["fond"] in ("bandeau", "libelle")
                couleur = None
                if cellule["fond"] == "bandeau":
                    couleur = self.theme["couleur_texte"]
                elif cellule["fond"] == "libelle":
                    couleur = self.theme["couleur_principale"]
                runs.append(self._run(texte, gras=gras, couleur=couleur))
        return runs

    def _image_inline(self, photo):
        """Photo intégrée au Word, proportions gardées (extent en mm
        calculé à la résolution), texte alternatif = légende sinon
        nom du produit."""
        empreinte = hashlib.sha256(photo["octets"]).hexdigest()
        if empreinte not in self.photos:
            self.photo_rang += 1
            self.photos[empreinte] = {
                "rid": f"rIdPhoto{self.photo_rang}",
                "nom": f"photo{self.photo_rang}.{photo['ext']}",
                "ext": photo["ext"],
                "octets": photo.get("octets_word") or photo["octets"]}
        rid = self.photos[empreinte]["rid"]
        cx = int(photo["largeur_mm"] * 36000)
        cy = int(photo["hauteur_mm"] * 36000)
        # Photo de téléphone : on tourne l'image. Comme Word l'écrit
        # lui-même, sa taille est celle d'avant rotation, et effectExtent
        # réserve la place qu'elle prend en plus une fois debout.
        rotation = photo.get("rotation") or 0
        ax, ay = (cy, cx) if rotation in (90, 270) else (cx, cy)
        plus_l, plus_h = max(0, (cx - ax) // 2), max(0, (cy - ay) // 2)
        tourner = f' rot="{rotation * 60000}"' if rotation else ""
        self.image_rang += 1
        identifiant = 100 + self.image_rang  # unique, même photo répétée
        alt = _x(photo.get("alt") or "Photo")
        return (
            '<w:r><w:drawing>'
            '<wp:inline distT="0" distB="0" distL="0" distR="0" '
            'xmlns:wp="http://schemas.openxmlformats.org/'
            'drawingml/2006/wordprocessingDrawing">'
            f'<wp:extent cx="{ax}" cy="{ay}"/>'
            f'<wp:effectExtent l="{plus_l}" t="{plus_h}" r="{plus_l}" '
            f'b="{plus_h}"/>'
            f'<wp:docPr id="{identifiant}" name="Photo" descr="{alt}"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/'
            'drawingml/2006/main"><a:graphicData uri="http://schemas.'
            'openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/'
            'drawingml/2006/picture"><pic:nvPicPr>'
            f'<pic:cNvPr id="{identifiant}" name="photo" descr="{alt}"/>'
            '<pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/>'
            '<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm{tourner}><a:off x="0" y="0"/>'
            f'<a:ext cx="{ax}" cy="{ay}"/></a:xfrm>'
            '<a:prstGeom prst="rect"/></pic:spPr></pic:pic>'
            '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')

    def _paragraphes(self, bloc):
        morceaux = []
        for paragraphe in bloc.get("paragraphes") or []:
            style = paragraphe.get("style") or ""
            if style == "sous-titre":
                runs = [self._run(
                    texte, gras=True, taille=11.5,
                    couleur=self.theme["couleur_principale"])
                    for texte, _s in paragraphe["segments"]]
                morceaux.append(self._paragraphe(
                    runs, avant=120, apres=60, garder_suivant=True))
            elif style == "flux":
                runs = [self._run(texte, gras=True)
                        for texte, _s in paragraphe["segments"]]
                morceaux.append(self._paragraphe(
                    runs, align="center", avant=60, apres=60))
            else:
                morceaux.append(self._paragraphe(
                    self._runs_cellule(paragraphe), apres=60,
                    garder_suivant=style == "detail"))
        return "".join(morceaux)

    def _table(self, bloc, largeur_dxa):
        table = bloc["table"]
        total = sum(table["colonnes"]) or 100
        largeurs = [max(200, int(largeur_dxa * c / total))
                    for c in table["colonnes"]]
        # Somme exacte : ni dépassement ni retrait caché.
        largeurs[-1] = max(200, largeurs[-1]
                           + largeur_dxa - sum(largeurs))
        if table.get("sans_bordures"):
            bordure = ('<w:tblBorders>' + "".join(
                f'<w:{cote} w:val="nil" w:sz="0" w:space="0" '
                f'w:color="auto"/>'
                for cote in ("top", "left", "bottom", "right",
                             "insideH", "insideV")) + "</w:tblBorders>")
        else:
            bordure = (f'<w:tblBorders>'
                       + "".join(
                           f'<w:{cote} w:val="single" w:sz="4" w:space="0" '
                           f'w:color="{_hex(self.theme["couleur_vive"])}"/>'
                           for cote in ("top", "left", "bottom", "right",
                                        "insideH", "insideV"))
                       + "</w:tblBorders>")
        align_table = {"droite": "right", "centre": "center"}.get(
            bloc["alignement"], "left")
        marge_v, marge_h = (20, 60) if self.compactage >= 2 else (60, 110)
        props = (f'<w:tblPr><w:tblW w:w="{largeur_dxa}" w:type="dxa"/>'
                 f'<w:jc w:val="{align_table}"/>'
                 f'<w:tblInd w:w="0" w:type="dxa"/>'
                 f'{bordure}<w:tblLayout w:type="fixed"/>'
                 f'<w:tblCellMar><w:top w:w="{marge_v}" w:type="dxa"/>'
                 f'<w:left w:w="{marge_h}" w:type="dxa"/>'
                 f'<w:bottom w:w="{marge_v}" w:type="dxa"/>'
                 f'<w:right w:w="{marge_h}" w:type="dxa"/>'
                 f'</w:tblCellMar></w:tblPr>')
        grille = ("<w:tblGrid>" + "".join(
            f'<w:gridCol w:w="{w}"/>' for w in largeurs) + "</w:tblGrid>")
        numerotation = None
        if bloc["genre"] == "liste":
            self.numerotations += 1
            numerotation = self.numerotations
        lignes = []
        for rang, ligne in enumerate(table["lignes"]):
            row_props = ["<w:cantSplit/>"]
            if ligne.get("hauteur_mm"):
                row_props.append(
                    f'<w:trHeight w:val="{int(ligne["hauteur_mm"] * 56.7)}" '
                    f'w:hRule="atLeast"/>')
            if ligne.get("entete"):
                row_props.append("<w:tblHeader/>")
            cellules = []
            for j, cellule in enumerate(ligne["cellules"]):
                span = cellule["span"]
                largeur_cellule = sum(largeurs[j:j + span])
                cell_props = [f'<w:tcW w:w="{largeur_cellule}" w:type="dxa"/>']
                if span > 1:
                    cell_props.append(f'<w:gridSpan w:val="{span}"/>')
                if cellule["fond"] in ("bandeau", "encadre"):
                    cell_props.append(
                        f'<w:shd w:val="clear" w:fill="'
                        f'{_hex(self.theme["fond_encadre"])}"/>')
                elif cellule["fond"] == "libelle":
                    cell_props.append(
                        f'<w:shd w:val="clear" w:fill="'
                        f'{_hex(_eclaircir(self.theme["fond_encadre"]))}"/>')
                if cellule["fond"] == "aucun":
                    cell_props.append(
                        '<w:tcBorders>' + "".join(
                            f'<w:{c} w:val="nil" w:sz="0" w:space="0" '
                            f'w:color="auto"/>' for c in
                            ("top", "left", "bottom", "right"))
                        + '</w:tcBorders>')
                cell_props.append('<w:vAlign w:val="top"/>')
                align = {"centre": "center", "droite": "right"}.get(
                    cellule["align"])
                if cellule.get("numero") is not None and numerotation:
                    paragraphe = self._paragraphe(
                        [], align="center", numerotation=numerotation)
                elif cellule.get("numero") is not None:
                    paragraphe = self._paragraphe(
                        [self._run(str(cellule["numero"]))], align="center")
                else:
                    ancres = [self._image_ancree(
                        pose, pose["x_mm"], max(0.0, pose["y_mm"] - 1.0))
                        for pose in cellule.get("images") or []
                        if pose["genre"] in self.images]
                    paragraphe = self._paragraphe(
                        ancres + self._runs_cellule(cellule), align=align,
                        garder_suivant=bloc["genre"] in (
                            "totaux", "montant_lettres")
                        and rang < len(table["lignes"]) - 1)
                    if cellule.get("photo"):
                        # Lot 18-6 : photo, légende et texte dans la
                        # même cellule (ligne jamais coupée).
                        photo = cellule["photo"]
                        morceaux = [self._paragraphe(
                            [self._image_inline(photo)],
                            garder_suivant=bool(photo.get("legende")))]
                        if photo.get("legende"):
                            morceaux.append(self._paragraphe(
                                [self._run(
                                    photo["legende"],
                                    couleur=self.theme["couleur_texte"],
                                    taille=9)],
                                apres=40))
                        if any(t for t, _s in cellule["segments"]):
                            morceaux.append(paragraphe)
                        paragraphe = "".join(morceaux)
                cellules.append(
                    f"<w:tc><w:tcPr>{''.join(cell_props)}</w:tcPr>"
                    f"{paragraphe}</w:tc>")
            lignes.append(f"<w:tr><w:trPr>{''.join(row_props)}</w:trPr>"
                          f"{''.join(cellules)}</w:tr>")
        return f"<w:tbl>{props}{grille}{''.join(lignes)}</w:tbl>"

    def _entete(self):
        # Lot 18-1 B : taille et place du logo réglables (global ou
        # seulement ce modèle), même rendu que le HTML/PDF. Défaut
        # 52 mm à gauche = rendu historique.
        societe, service = self.reglages["societe"], self.reglages["service"]
        position = self.logo_reglage["position"]
        taille = float(self.logo_reglage["taille_mm"])
        align_logo = {"gauche": "left", "centre": "center",
                      "droite": "right"}[position]
        align_infos = {"gauche": "right", "centre": "center",
                       "droite": "left"}[position]
        if self.logo_octets:
            _, larg_px, haut_px = analyser_logo(self.logo_octets)
            ratio = larg_px / haut_px
            larg_mm = min(taille, taille * 19 / 52 * ratio)
            haut_mm = larg_mm / ratio
            cx, cy = int(larg_mm * 36000), int(haut_mm * 36000)
            cellule_logo = (
                f'<w:p><w:pPr><w:jc w:val="{align_logo}"/></w:pPr>'
                '<w:r><w:drawing>'
                f'<wp:inline distT="0" distB="0" distL="0" distR="0" '
                f'xmlns:wp="http://schemas.openxmlformats.org/'
                f'drawingml/2006/wordprocessingDrawing">'
                f'<wp:extent cx="{cx}" cy="{cy}"/>'
                '<wp:docPr id="1" name="Logo"/>'
                '<a:graphic xmlns:a="http://schemas.openxmlformats.org/'
                'drawingml/2006/main"><a:graphicData uri="http://schemas.'
                'openxmlformats.org/drawingml/2006/picture">'
                '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/'
                'drawingml/2006/picture"><pic:nvPicPr>'
                '<pic:cNvPr id="0" name="logo"/><pic:cNvPicPr/></pic:nvPicPr>'
                '<pic:blipFill><a:blip r:embed="rIdLogo"/>'
                '<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                f'<pic:spPr><a:xfrm><a:off x="0" y="0"/>'
                f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
                '<a:prstGeom prst="rect"/></pic:spPr></pic:pic>'
                '</a:graphicData></a:graphic></wp:inline></w:drawing>'
                '</w:r></w:p>')
            largeur_logo_mm = taille
        else:
            cellule_logo = self._paragraphe(
                [self._run("VOTRE LOGO", couleur="#66757d")],
                align="center", avant=int(260 * taille / 52),
                apres=int(260 * taille / 52))
            largeur_logo_mm = taille * 42 / 52
        infos = [self._paragraphe(
            [self._run(societe["nom"], gras=True, taille=13)],
            align=align_infos)]
        if service["nom"]:
            infos.append(self._paragraphe(
                [self._run(service["nom"], gras=True, taille=12,
                           couleur=self.theme["couleur_principale"])],
                align=align_infos))
        for ligne in lignes_entete(self.reglages):
            infos.append(self._paragraphe(
                [self._run(ligne, couleur="#66757d", taille=9.5)],
                align=align_infos))
        fond = (f'<w:shd w:val="clear" '
                f'w:fill="{_hex(self.theme["fond_encadre"])}"/>'
                if not self.logo_octets else "")
        bordures = (
            '<w:tblBorders>'
            + "".join(f'<w:{c} w:val="nil" w:sz="0" w:space="0" '
                      f'w:color="auto"/>' for c in
                      ("top", "left", "bottom", "right", "insideH",
                       "insideV"))
            + '</w:tblBorders><w:tblLayout w:type="fixed"/>'
              '<w:tblCellMar><w:left w:w="0" w:type="dxa"/>'
              '<w:right w:w="0" w:type="dxa"/></w:tblCellMar>')
        if position == "centre":
            return (
                f'<w:tbl><w:tblPr><w:tblW w:w="{self.largeur_contenu}" '
                f'w:type="dxa"/><w:tblInd w:w="0" w:type="dxa"/>'
                f'{bordures}</w:tblPr><w:tblGrid>'
                f'<w:gridCol w:w="{self.largeur_contenu}"/></w:tblGrid>'
                f'<w:tr><w:tc><w:tcPr><w:tcW '
                f'w:w="{self.largeur_contenu}" w:type="dxa"/>{fond}'
                f'<w:vAlign w:val="center"/></w:tcPr>{cellule_logo}'
                f'</w:tc></w:tr>'
                f'<w:tr><w:tc><w:tcPr><w:tcW '
                f'w:w="{self.largeur_contenu}" w:type="dxa"/>'
                f'<w:vAlign w:val="top"/></w:tcPr>{"".join(infos)}'
                f'</w:tc></w:tr></w:tbl>')
        demi = int(min(largeur_logo_mm * 56.7,
                       self.largeur_contenu - 40 * 56.7))
        reste = self.largeur_contenu - demi
        cellule_logo = (
            f'<w:tc><w:tcPr><w:tcW w:w="{demi}" w:type="dxa"/>{fond}'
            f'<w:vAlign w:val="center"/></w:tcPr>{cellule_logo}</w:tc>')
        cellule_infos = (
            f'<w:tc><w:tcPr><w:tcW w:w="{reste}" w:type="dxa"/>'
            f'<w:vAlign w:val="top"/></w:tcPr>{"".join(infos)}</w:tc>')
        cellules = (cellule_logo + cellule_infos if position == "gauche"
                    else cellule_infos + cellule_logo)
        colonnes = (f'<w:gridCol w:w="{demi}"/><w:gridCol w:w="{reste}"/>'
                    if position == "gauche" else
                    f'<w:gridCol w:w="{reste}"/><w:gridCol w:w="{demi}"/>')
        return (
            f'<w:tbl><w:tblPr><w:tblW w:w="{self.largeur_contenu}" '
            f'w:type="dxa"/><w:tblInd w:w="0" w:type="dxa"/>'
            f'{bordures}</w:tblPr><w:tblGrid>{colonnes}</w:tblGrid>'
            f'<w:tr>{cellules}</w:tr></w:tbl>')


    def _bloc(self, bloc, largeur_dxa):
        if bloc["genre"] == "entete":
            return self._entete()
        if bloc["genre"] == "titre":
            morceaux = [self._paragraphe(
                [self._run(bloc["titre"], gras=True, taille=26,
                           couleur=self.theme["couleur_principale"])],
                style="Heading1",
                avant=60 if self.compactage >= 1 else 140,
                garder_suivant=True)]
            if bloc.get("sous_titre"):
                morceaux.append(self._paragraphe(
                    [self._run(bloc["sous_titre"], couleur="#66757d",
                               taille=12)],
                    apres=40 if self.compactage >= 1 else 160,
                    garder_suivant=True))
            return "".join(morceaux)
        if bloc["genre"] == "pied":
            return ""           # pied de page Word (footer), avec numéros
        if bloc["genre"] == "signature-cachet":
            # Espace réservé en bas à droite : paragraphe de la hauteur
            # des images, ancres aux mêmes poses que le PDF.
            ancres = [self._image_ancree(pose, pose["x_mm"], pose["y_mm"])
                      for pose in bloc.get("images") or []
                      if pose["genre"] in self.images]
            hauteur = int(bloc["hauteur_mm"] * 56.7)
            return (f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" '
                    f'w:line="{hauteur}" w:lineRule="exact"/></w:pPr>'
                    f'{"".join(ancres)}</w:p>')
        morceaux = []
        if bloc.get("titre_section"):
            # Lot 18-6 : titre jamais séparé de son premier contenu.
            morceaux.append(self._paragraphe(
                [self._run(bloc["titre_section"], gras=True, taille=13,
                           couleur=self.theme["couleur_principale"])],
                avant=140, apres=80, garder_suivant=True))
        if bloc.get("paragraphes") is not None:
            morceaux.append(self._paragraphes(bloc))
        if bloc.get("table") is not None:
            morceaux.append(self._table(bloc, largeur_dxa))
        return "".join(morceaux)

    def construire(self, resolus, titre_doc):
        rangees = grouper_rangees(resolus)
        for i, rangee in enumerate(rangees):
            if len(rangee) == 2:
                ecart = int(4 * 56.7)
                demi = (self.largeur_contenu - ecart) // 2
                cellules = []
                for bloc in rangee:
                    cellules.append(
                        f'<w:tc><w:tcPr><w:tcW w:w="{demi}" w:type="dxa"/>'
                        f'<w:vAlign w:val="top"/></w:tcPr>'
                        # Une cellule finit toujours par un paragraphe,
                        # sinon Word déclare le fichier endommagé.
                        f'{self._bloc(bloc, demi)}'
                        '<w:p><w:pPr><w:spacing w:before="0" w:after="0" '
                        'w:line="20" w:lineRule="exact"/></w:pPr></w:p>'
                        '</w:tc>')
                self.corps.append(
                    f'<w:tbl><w:tblPr><w:tblW w:w="{self.largeur_contenu}" '
                    'w:type="dxa"/><w:tblInd w:w="0" w:type="dxa"/>'
                    '<w:tblBorders>'
                    + "".join(f'<w:{c} w:val="nil" w:sz="0" w:space="0" '
                              f'w:color="auto"/>' for c in
                              ("top", "left", "bottom", "right", "insideH",
                               "insideV"))
                    + f'</w:tblBorders><w:tblLayout w:type="fixed"/>'
                      '<w:tblCellMar><w:left w:w="0" w:type="dxa"/>'
                      '<w:right w:w="0" w:type="dxa"/></w:tblCellMar>'
                      '</w:tblPr><w:tblGrid>'
                      f'<w:gridCol w:w="{demi}"/>'
                      f'<w:gridCol w:w="{ecart}"/>'
                      f'<w:gridCol w:w="{demi}"/></w:tblGrid>'
                      f'<w:tr>{cellules[0]}'
                      f'<w:tc><w:tcPr><w:tcW w:w="{ecart}" w:type="dxa"/>'
                      f'</w:tcPr><w:p/></w:tc>{cellules[1]}</w:tr></w:tbl>')
            else:
                bloc = rangee[0]
                largeur = self.largeur_contenu // 2 \
                    if bloc["largeur"] == "demi" else self.largeur_contenu
                rendu = self._bloc(bloc, largeur)
                if rendu:
                    self.corps.append(rendu)
            if i < len(rangees) - 1:
                self.corps.append(self._paragraphe(
                    [self._run("", taille=4)],
                    apres=60,
                    exact=self.compactage >= 1))
        return self._paquet(titre_doc)

    def _pied_xml(self):
        pied = ligne_pied(self.reglages)
        police = _x(self.theme["police"])
        champ = lambda nom: (  # noqa: E731
            f'<w:r><w:rPr><w:rFonts w:ascii="{police}" w:hAnsi="{police}"/>'
            f'<w:color w:val="66757D"/><w:sz w:val="17"/></w:rPr>'
            f'<w:fldChar w:fldCharType="begin"/></w:r>'
            f'<w:r><w:instrText xml:space="preserve"> {nom} </w:instrText></w:r>'
            f'<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            f'<w:r><w:rPr><w:color w:val="66757D"/><w:sz w:val="17"/></w:rPr>'
            f'<w:t>1</w:t></w:r>'
            f'<w:r><w:fldChar w:fldCharType="end"/></w:r>')
        return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:p><w:pPr><w:pBdr><w:top w:val="single" w:sz="4" w:space="6" w:color="{_hex(self.theme['couleur_vive'])}"/></w:pBdr>
<w:tabs><w:tab w:val="right" w:pos="{self.largeur_contenu}"/></w:tabs></w:pPr>
<w:r><w:rPr><w:rFonts w:ascii="{police}" w:hAnsi="{police}"/><w:color w:val="66757D"/><w:sz w:val="17"/></w:rPr><w:t xml:space="preserve">{_x(pied)}</w:t></w:r>
<w:r><w:tab/></w:r>
<w:r><w:rPr><w:rFonts w:ascii="{police}" w:hAnsi="{police}"/><w:color w:val="66757D"/><w:sz w:val="17"/></w:rPr><w:t xml:space="preserve">Page </w:t></w:r>
{champ('PAGE')}
<w:r><w:rPr><w:color w:val="66757D"/><w:sz w:val="17"/></w:rPr><w:t xml:space="preserve"> / </w:t></w:r>
{champ('NUMPAGES')}
</w:p></w:ftr>"""

    def _paquet(self, titre_doc):
        police = _x(self.theme["police"])
        sz = int(self.taille_texte * 2)
        section = (
            f'<w:sectPr><w:footerReference w:type="default" r:id="rIdFooter"/>'
            + (f'<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
             if self.paysage else
             f'<w:pgSz w:w="11906" w:h="16838"/>')
            + f'<w:pgMar w:top="{self.marges_twips}" '
            f'w:bottom="{self.marges_twips}" w:left="{self.marges_twips}" '
            f'w:right="{self.marges_twips}" w:header="0" '
            f'w:footer="{max(200, self.marges_twips // 2)}" w:gutter="0"/>'
            f'</w:sectPr>')
        document = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<w:body>{''.join(self.corps)}{section}</w:body></w:document>"""
        styles = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{police}" w:hAnsi="{police}"/><w:color w:val="{_hex(self.theme['couleur_texte'])}"/><w:sz w:val="{sz}"/></w:rPr></w:rPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:color w:val="{_hex(self.theme['couleur_principale'])}"/><w:sz w:val="52"/></w:rPr></w:style>
</w:styles>"""
        nums = "".join(
            f'<w:num w:numId="{n}"><w:abstractNumId w:val="0"/></w:num>'
            for n in range(1, self.numerotations + 1))
        numbering = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1"/><w:lvlJc w:val="center"/><w:pPr><w:ind w:left="0" w:hanging="0"/></w:pPr></w:lvl></w:abstractNum>
{nums}</w:numbering>"""
        parametres_doc = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:defaultTabStop w:val="720"/>
<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>
</w:settings>"""
        rels_doc = [
            ('rIdSettings', 'settings.xml',
             'http://schemas.openxmlformats.org/officeDocument/2006/'
             'relationships/settings'),
            ('rIdStyles', 'styles.xml',
             'http://schemas.openxmlformats.org/officeDocument/2006/'
             'relationships/styles'),
            ('rIdNumbering', 'numbering.xml',
             'http://schemas.openxmlformats.org/officeDocument/2006/'
             'relationships/numbering'),
            ('rIdFooter', 'footer1.xml',
             'http://schemas.openxmlformats.org/officeDocument/2006/'
             'relationships/footer'),
        ]
        if self.logo_octets:
            rels_doc.append(('rIdLogo', f'media/logo.{self.logo_ext}',
                             'http://schemas.openxmlformats.org/officeDocument/'
                             '2006/relationships/image'))
        for genre, rid in (("signature", "rIdSignature"),
                           ("cachet", "rIdCachet")):
            if genre in self.images:
                rels_doc.append(
                    (rid, f'media/{genre}.png',
                     'http://schemas.openxmlformats.org/officeDocument/'
                     '2006/relationships/image'))
        for photo in self.photos.values():
            rels_doc.append(
                (photo["rid"], f'media/{photo["nom"]}',
                 'http://schemas.openxmlformats.org/officeDocument/'
                 '2006/relationships/image'))
        rels_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/'
                    'package/2006/relationships">'
                    + "".join(f'<Relationship Id="{i}" Type="{t}" '
                              f'Target="{cible}"/>'
                              for i, cible, t in rels_doc)
                    + "</Relationships>")
        types_contenu = [
            ('rels', 'application/vnd.openxmlformats-package.'
                     'relationships+xml'),
            ('xml', 'application/xml'),
        ]
        if self.logo_octets:
            types_contenu.append(
                (self.logo_ext, 'image/png' if self.logo_ext == 'png'
                 else 'image/jpeg'))
        if self.images and all(e != 'png' for e, _ in types_contenu):
            types_contenu.append(('png', 'image/png'))
        for photo in self.photos.values():
            if all(e != photo["ext"] for e, _ in types_contenu):
                types_contenu.append(
                    (photo["ext"], 'image/png' if photo["ext"] == 'png'
                     else 'image/jpeg'))
        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
            'content-types">'
            + "".join(f'<Default Extension="{e}" ContentType="{t}"/>'
                      for e, t in types_contenu)
            + '<Override PartName="/word/document.xml" ContentType="'
              'application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.document.main+xml"/>'
              '<Override PartName="/word/settings.xml" ContentType="'
              'application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.settings+xml"/>'
              '<Override PartName="/word/styles.xml" ContentType="'
              'application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.styles+xml"/>'
              '<Override PartName="/word/numbering.xml" ContentType="'
              'application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.numbering+xml"/>'
              '<Override PartName="/word/footer1.xml" ContentType="'
              'application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.footer+xml"/>'
              '<Override PartName="/docProps/core.xml" ContentType="'
              'application/vnd.openxmlformats-package.core-properties+xml"/>'
              '</Types>')
        core = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title>{_x(titre_doc)}</dc:title></cp:coreProperties>"""
        racine_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
            'officeDocument/2006/relationships/officeDocument" '
            'Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/'
            'package/2006/relationships/metadata/core-properties" '
            'Target="docProps/core.xml"/></Relationships>')
        import io
        tampon = io.BytesIO()
        with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", content_types)
            z.writestr("_rels/.rels", racine_rels)
            z.writestr("word/document.xml", document)
            z.writestr("word/settings.xml", parametres_doc)
            z.writestr("word/styles.xml", styles)
            z.writestr("word/numbering.xml", numbering)
            z.writestr("word/footer1.xml", self._pied_xml())
            z.writestr("word/_rels/document.xml.rels", rels_xml)
            z.writestr("docProps/core.xml", core)
            if self.logo_octets:
                z.writestr(f"word/media/logo.{self.logo_ext}",
                           self.logo_octets)
            for genre in ("signature", "cachet"):
                if genre in self.images:
                    z.writestr(f"word/media/{genre}.png",
                               self.images[genre]["octets"])
            for photo in self.photos.values():
                z.writestr(f'word/media/{photo["nom"]}', photo["octets"])
        return tampon.getvalue()


def generer_docx(modele, prepare, ctx, compactage=0):
    resolus = resoudre_blocs(modele, prepare, ctx)
    return _Docx(modele, ctx["reglages"], compactage,
                 ctx.get("signature_cachet"),
                 orientation=ctx.get("orientation") or TYPES.get(
                     modele.get("type"), {}).get("orientation")).construire(
        resolus, ctx.get("titre_doc") or "Document")


# ── PDF : Chromium de Playwright via src/pdf.py (mêmes protections) ─────────
def generer_pdf_document(page_html, sortie, marges_mm, pied, paysage=False):
    script = os.path.join(RACINE, "pdf.py")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NO_WINDOW
    try:
        res = subprocess.run(
            [sys.executable, script, "--html", "--marge", str(marges_mm),
             f"--pied={pied}"] + (["--paysage"] if paysage else [])
            + [sortie],
            input=page_html.encode("utf-8"), capture_output=True,
            timeout=32, env=env, **kwargs)
    except subprocess.TimeoutExpired:
        raise Erreur("PDF impossible : délai dépassé")
    except Exception:
        raise Erreur("PDF impossible : génération impossible")
    if res.returncode != 0 or not os.path.isfile(sortie) \
            or os.path.getsize(sortie) == 0:
        sortie_texte = res.stdout.decode("utf-8", errors="replace")
        raison = "génération impossible"
        for ligne in reversed(sortie_texte.splitlines()):
            if ligne.lower().startswith("pdf impossible"):
                raison = ligne.split(":", 1)[-1].strip() or raison
                break
        raise Erreur(f"PDF impossible : {raison}")


def compter_pages_pdf(octets):
    """Nombre de pages d'un PDF (Chromium/Skia : objets /Type /Page en
    clair, /Count de l'arbre des pages en secours). 0 = illisible."""
    if not octets or not octets.startswith(b"%PDF"):
        return 0
    pages = len(re.findall(rb"/Type\s*/Page(?![\w])", octets))
    if pages:
        return pages
    comptes = [int(n) for n in re.findall(rb"/Count\s+(\d+)", octets)]
    return max(comptes) if comptes else 0


def _pdf_une_page(modele, prepare, ctx, reglages, dossier):
    """Une page par défaut (point 7) : génère le PDF, compte ses pages,
    et si besoin réduit dans cet ordre — espaces entre blocs, marges
    intérieures des tableaux, texte à 10 pt au minimum. Si ça ne tient
    toujours pas, mise en page normale (2 pages ou plus). Aucun texte
    coupé ni raccourci. Rend (compactage retenu, octets du PDF) ; le
    Word utilise le même compactage."""
    niveaux = [0, 1, 2]
    if modele["theme"]["taille"] > 10:
        niveaux.append(3)
    normal = None
    for niveau in niveaux:
        page_html = generer_html(modele, prepare, ctx, inclure_pied=False,
                                 compactage=niveau)
        fd, tmp_pdf = tempfile.mkstemp(prefix=".marexgen-doc-",
                                       suffix=".pdf", dir=dossier)
        os.close(fd)
        try:
            _paysage = (ctx.get("orientation") or TYPES.get(
                modele.get("type"), {}).get("orientation")) == "paysage"
            generer_pdf_document(
                page_html, tmp_pdf, modele["theme"]["marges"],
                ligne_pied(reglages),
                **({"paysage": True} if _paysage else {}))
            with open(tmp_pdf, "rb") as f:
                octets = f.read()
        finally:
            if os.path.exists(tmp_pdf):
                os.unlink(tmp_pdf)
        if niveau == 0:
            normal = octets
        pages = compter_pages_pdf(octets)
        if pages == 1 or pages == 0:
            # 0 = comptage impossible : on garde ce PDF tel quel,
            # sans empiler des réductions à l'aveugle.
            return niveau, octets
        if niveau == 0 and pages > 2:
            break               # jamais sur une page : pas de PDF inutile
    return 0, normal
