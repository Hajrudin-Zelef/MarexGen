# Lot 19-48 (découpage de documents.py) : résolution, blocs de la fiche technique et
# rendu HTML. Code déplacé sans changement depuis documents.py ; ne pas importer
# documents ici (chargement en double).

import base64
import html
import re
from documents_base import (
    Erreur, LOGO_DEFAUT, _cle_registre, _eclaircir, formater_montant,
    formater_nombre, montant_en_lettres)
from documents_themes import _placement_signature_cachet, lire_logo
from documents_preparation import _texte
from documents_contrats import _RE_CHAMP_ARTICLE, _RE_RENVOI, _texte_renvoi
from documents_types import TYPES


# ── résolution : modèle + valeurs → structure commune HTML/Word ─────────────
def couleur_etat(texte):
    """État : couleur ET mot. Vert terminé/résolu, orange en cours, rouge
    bloqué/panne."""
    t = _cle_registre(texte)
    if re.match(r"(aucune?|sans|pas de|pas d.) ?(panne|anomalie|probleme|"
                r"defaut|fuite)", t):
        return "#1e7a34"
    # « Ne fonctionne pas », « non résolu », « pas terminé » : jamais vert.
    negation = re.search(r"\b(ne|n|non|pas|plus|jamais|defaut)\b", t)
    if not negation and re.search(
            r"\b(termin|resolu|fonctionne|marche|ok\b|fait(e|s|es)?\b|livre|"
            r"valide)", t):
        return "#1e7a34"
    if re.search(r"bloqu|(demarre|fonctionne|marche|allume|repond) (pas|plus)|"
                 r"fuite|panne|hors service|arret|refus|echec|defaut|"
                 r"defectueu|casse", t):
        return "#b3261e"
    if t:
        return "#9a6206"
    return None


def _resoudre_gabarit(texte, reglages):
    """{service}, {fonction|défaut}, {email_responsable}… Ligne vide si la
    valeur est vide et sans défaut : elle disparaît proprement."""
    valeurs = {
        "service": reglages["service"]["nom"],
        "email_service": reglages["service"]["email"],
        "responsable": reglages["responsable"]["nom"],
        "fonction": reglages["responsable"]["fonction"],
        "email_responsable": reglages["responsable"]["email"],
        "societe": reglages["societe"]["nom"],
    }

    def remplacer(m):
        cle, _, defaut = m.group(1).partition("|")
        return valeurs.get(cle.strip(), "") or defaut

    return re.sub(r"\{([a-z_]+(?:\|[^}]*)?)\}", remplacer, texte or "").strip()


def ligne_entete(reglages):
    societe, service = reglages["societe"], reglages["service"]
    morceaux = [societe["activite"], societe["telephone"], service["email"]]
    return " · ".join(m for m in morceaux if m)


def lignes_entete(reglages):
    """Une ligne si elle tient, sinon l'activité puis téléphone et e-mail :
    jamais une adresse coupée au milieu."""
    entiere = ligne_entete(reglages)
    activite = reglages["societe"]["activite"]
    if len(entiere) <= 64 or not activite:
        return [entiere] if entiere else []
    suite = " · ".join(m for m in (reglages["societe"]["telephone"],
                                   reglages["service"]["email"]) if m)
    return [ligne for ligne in (activite, suite) if ligne]


def ligne_pied(reglages):
    societe = reglages["societe"]
    morceaux = [societe["adresse"], societe["rc"], societe["compte"],
                societe["email"], societe["site"]]
    return " · ".join(m for m in morceaux if m)


def _cellule(segments, fond=None, align="gauche", span=1, liste=False,
             numero=None):
    if isinstance(segments, str):
        segments = [(segments, "")]
    return {"segments": [(str(t), s) for t, s in segments], "fond": fond,
            "align": align, "span": span, "liste": liste, "numero": numero}


def _cellule_valeur(valeur, champ):
    fmt = champ.get("format", "texte")
    align = champ.get("alignement", "gauche")
    if isinstance(valeur, list):            # segments (désignation + détail)
        return _cellule(valeur, align=align)
    if valeur in (None, ""):
        return _cellule("", align=align)
    if fmt == "montant":
        return _cellule(formater_montant(int(valeur)), align=align)
    if fmt == "nombre":
        try:
            return _cellule(formater_nombre(valeur), align=align)
        except Erreur:
            return _cellule(_texte(valeur), align=align)
    if fmt == "etat":
        texte = _texte(valeur)
        return _cellule([("● " + texte, "etat")], align=align) \
            if texte else _cellule("", align=align)
    if fmt == "case":
        return _cellule([("☑" if valeur else "☐", "case")], align="centre")
    return _cellule(_texte(valeur), align=align)


_RE_CASE_AUTRE = re.compile(
    r"client|bon pour accord|direction|vu par|destinataire|ma[iî]tre d.ouvrage"
    r"|re[cç]u par|r[eé]ceptionn", re.IGNORECASE)


def _notre_case(champs):
    """Rang de la case où signer : la première qui n'est pas celle du client
    ou d'un autre, quel que soit l'ordre du modèle ; None s'il n'y en a pas."""
    # cle « autre » : posée par l'éditeur quand une case du client est
    # renommée ; son nouveau titre ne la rend jamais nôtre.
    return next((i for i, champ in enumerate(champs)
                 if champ.get("cle") != "autre"
                 and not _RE_CASE_AUTRE.search(" ".join(
                     [str(champ.get("libelle") or "")]
                     + [str(x) for x in champ.get("lignes") or []]))), None)


# ── lot 18-6 : déploiement des blocs de la fiche technique ──────────────────
# Même structure commune que les autres blocs : tableaux et paragraphes
# lus par le HTML et le Word. Une photo garde ses proportions : sa taille
# d'affichage tient dans la case, jamais étirée ni coupée.
def _cellule_photo(photo, max_largeur_mm, max_hauteur_mm, segments=None):
    ratio = photo["largeur"] / photo["hauteur"]
    largeur = min(max_largeur_mm, max_hauteur_mm * ratio)
    cellule = _cellule(segments or [])
    cellule["photo"] = {**photo, "largeur_mm": round(largeur, 2),
                        "hauteur_mm": round(largeur / ratio, 2)}
    return cellule


def _bloc_fiche(bloc, rang, titre_section=None, table=None,
                paragraphes=None):
    resolu = {"id": bloc["id"] if rang == 0 else f"{bloc['id']}-{rang + 1}",
              "genre": bloc["genre"], "largeur": "pleine",
              "alignement": "gauche", "titre": bloc.get("titre", "")}
    if titre_section:
        resolu["titre_section"] = titre_section
    if table is not None:
        resolu["table"] = table
    if paragraphes is not None:
        resolu["paragraphes"] = paragraphes
    return resolu


def _paragraphe(segments, style=""):
    if isinstance(segments, str):
        segments = [(segments, "")]
    return {"segments": [(str(t), s) for t, s in segments if t],
            "style": style, "fond": None}


def _produits_resolus(produits, bloc, contenu_mm, titre_section=None):
    resolus, rang = [], 0

    def ajouter(**kw):
        nonlocal rang
        titre = titre_section if rang == 0 else None
        resolus.append(_bloc_fiche(bloc, rang, titre_section=titre, **kw))
        rang += 1

    i = 0
    while i < len(produits):
        produit = produits[i]
        if produit["taille"] == "ligne":
            groupe = []
            while i < len(produits) and produits[i]["taille"] == "ligne":
                groupe.append(produits[i])
                i += 1
            avec_photo = any(p["photos"] for p in groupe)
            entetes = (["Photo"] if avec_photo else []) + [
                "Produit", "Quantité", "L'essentiel"]
            colonnes = [18, 34, 12, 36] if avec_photo else [40, 14, 46]
            lignes = [{"cellules": [_cellule(t, fond="bandeau")
                                    for t in entetes], "entete": True}]
            for p in groupe:
                detail = " · ".join(x for x in (
                    p["marque"],
                    f"Référence : {p['reference']}" if p["reference"] else "")
                    if x)
                cellules = []
                if avec_photo:
                    cellules.append(
                        _cellule_photo(p["photos"][0], 30, 24)
                        if p["photos"] else _cellule(""))
                cellules.append(_cellule(
                    [(p["nom"], "gras")]
                    + ([(detail, "gris")] if detail else [])))
                cellules.append(_cellule(p["quantite"], align="centre"))
                cellules.append(_cellule(p["essentiel"]))
                lignes.append({"cellules": cellules})
            ajouter(table={"colonnes": colonnes, "lignes": lignes})
            continue
        i += 1
        detail = " · ".join(x for x in (
            produit["marque"],
            f"Référence : {produit['reference']}"
            if produit["reference"] else "",
            f"Quantité : {produit['quantite']}"
            if produit["quantite"] else "") if x)
        paragraphes = [_paragraphe(produit["nom"], "sous-titre")]
        if detail:
            paragraphes.append(_paragraphe([(detail, "gris")], "detail"))
        ajouter(paragraphes=paragraphes)
        if produit["photos"]:
            nombre = len(produit["photos"])
            ajouter(table={
                "colonnes": [100 / nombre] * nombre, "sans_bordures": True,
                "lignes": [{"cellules": [
                    _cellule_photo(photo, contenu_mm / nombre - 4, 52)
                    for photo in produit["photos"]]}]})
        if produit["description"]:
            ajouter(paragraphes=[_paragraphe(produit["description"])])
        if produit["caracteristiques"]:
            lignes = [{"cellules": [_cellule("Caractéristique",
                                             fond="bandeau"),
                                    _cellule("Valeur", fond="bandeau")],
                       "entete": True}]
            lignes += [{"cellules": [_cellule(c["libelle"]),
                                     _cellule(c["valeur"])]}
                       for c in produit["caracteristiques"]]
            ajouter(table={"colonnes": [40, 60], "lignes": lignes})
        if produit["remarque"]:
            ajouter(paragraphes=[_paragraphe(
                [("Remarque : " + produit["remarque"], "italique")])])
    return resolus


def _options_resolues(fiche, bloc, contenu_mm):
    options = fiche["options"]
    resolus, rang = [], 0

    def ajouter(**kw):
        nonlocal rang
        titre = bloc.get("titre", "Options") if rang == 0 else None
        resolus.append(_bloc_fiche(bloc, rang, titre_section=titre, **kw))
        rang += 1

    for i, option in enumerate(options):
        lettre = chr(65 + i) if i < 26 else str(i + 1)
        titre = f"Option {lettre}" + (
            f" — {option['titre']}" if option["titre"] else "")
        paragraphes = [_paragraphe(titre, "sous-titre")]
        if option["texte"]:
            paragraphes.append(_paragraphe(option["texte"]))
        ajouter(paragraphes=paragraphes)
        for sous in _produits_resolus(option["produits"], bloc, contenu_mm):
            sous["id"] = f"{bloc['id']}-{rang + 1}"
            rang += 1
            resolus.append(sous)
        if option["remarque"]:
            ajouter(paragraphes=[_paragraphe(
                [("Remarque : " + option["remarque"], "italique")])])
    if fiche["comparaison"]:
        ajouter(paragraphes=[_paragraphe("Les options en bref",
                                         "sous-titre")])
        entetes = ["Critère"] + [
            f"Option {chr(65 + i) if i < 26 else i + 1}"
            for i in range(len(options))]
        reste = 66 / max(1, len(options))
        lignes = [{"cellules": [_cellule(t, fond="bandeau")
                                for t in entetes], "entete": True}]
        for ligne in fiche["comparaison"]:
            lignes.append({"cellules": [_cellule(ligne["critere"])] + [
                _cellule(v) for v in ligne["valeurs"]]})
        ajouter(table={"colonnes": [34] + [reste] * len(options),
                       "lignes": lignes})
    if fiche["choisir"]:
        ajouter(paragraphes=[_paragraphe("Comment choisir", "sous-titre"),
                             _paragraphe(fiche["choisir"])])
    return resolus


def _accessoires_resolus(accessoires, bloc, contenu_mm):
    lignes = []
    for i in range(0, len(accessoires), 2):
        cellules = []
        for accessoire in accessoires[i:i + 2]:
            segments = [(accessoire["nom"], "gras")]
            if accessoire["quantite"]:
                segments.append((f"Quantité : {accessoire['quantite']}",
                                 "gris"))
            if accessoire["usage"]:
                segments.append((accessoire["usage"], ""))
            cellules.append(
                _cellule_photo(accessoire["photo"], 36, 28, segments)
                if accessoire["photo"] else _cellule(segments))
        if len(cellules) == 1:
            vide = _cellule("")
            vide["fond"] = "aucun"
            cellules.append(vide)
        lignes.append({"cellules": cellules})
    return [_bloc_fiche(bloc, 0, titre_section=bloc.get("titre",
                                                        "Accessoires"),
                        table={"colonnes": [50, 50], "lignes": lignes})]


def _sections_resolues(sections, bloc, options):
    resolus = []
    for i, section in enumerate(sections):
        titre = bloc.get("titre", "") if options.get("titre_bloc") \
            and i == 0 else section.get("titre", "")
        paragraphes = []
        if section.get("texte"):
            paragraphes.append(_paragraphe(
                [(section["texte"], "note" if section.get("note") else "")],
                "flux" if section.get("flux") else ""))
        paragraphes += [_paragraphe("• " + point)
                        for point in section.get("points") or []]
        resolus.append(_bloc_fiche(bloc, i, titre_section=titre or None,
                                   paragraphes=paragraphes))
    return resolus


def resoudre_blocs(modele, prepare, ctx, inclure_caches=False):
    """Structure commune : le HTML et le Word lisent exactement ceci.
    inclure_caches (aperçu de l'éditeur seulement, jamais PDF/Word) :
    les blocs cachés ou vides reviennent comme repères à leur place,
    pour pouvoir les choisir et les remontrer."""
    reglages = ctx["reglages"]
    valeurs, listes = prepare["valeurs"], prepare["listes"]
    # Numérotation des blocs article/annexe du modèle (renvois
    # {article:id} / {annexe:id} résolus depuis les ids stables).
    rangs_article, rangs_annexe = {}, {}
    for b in modele["blocs"]:
        if b["genre"] == "article" and b.get("visible", True):
            rangs_article[b["id"]] = len(rangs_article) + 1
        elif b["genre"] == "annexe" and b.get("visible", True):
            cle = b["id"][len("annexe-"):] if b["id"].startswith(
                "annexe-") else b["id"]
            rangs_annexe[cle] = len(rangs_annexe) + 1
    valeurs_articles = prepare.get("valeurs_articles") or {}

    def substituer(texte):
        def renvoi(m):
            table = rangs_article if m.group(1) == "article" \
                else rangs_annexe
            if m.group(2) in table:
                return _texte_renvoi(m, table[m.group(2)])
            return f"[{m.group(1)} introuvable : {m.group(2)}]"
        texte = _RE_RENVOI.sub(renvoi, texte or "")
        return _RE_CHAMP_ARTICLE.sub(
            lambda m: valeurs_articles.get(m.group(1), m.group(0)), texte)

    resolus = []
    pose_faite = False
    for bloc in modele["blocs"]:
        genre, options = bloc["genre"], bloc.get("options") or {}
        source = bloc.get("source")
        cache = not bloc.get("visible", True)
        if not cache and options.get("cacher_si_vide") and (
                not ctx["vierge"]
                or modele.get("type") == "fiche_technique"):
            # Lot 18-6 : un bloc sans donnée n'apparaît pas, même sur
            # le modèle vierge (ni titre, ni tableau vide).
            contenu = listes.get(source, valeurs.get(source)) if source else None
            if genre == "options":
                fiche = prepare.get("fiche") or {}
                contenu = contenu or fiche.get("comparaison") \
                    or fiche.get("choisir")
            cache = not contenu
        if cache:
            if inclure_caches:
                resolus.append({
                    "id": bloc["id"], "genre": genre,
                    "largeur": bloc.get("largeur", "pleine"),
                    "alignement": bloc.get("alignement", "gauche"),
                    "titre": bloc.get("titre", ""), "cache": True,
                    "visible": bool(bloc.get("visible", True))})
            continue
        resolu = {"id": bloc["id"], "genre": genre,
                  "largeur": bloc.get("largeur", "pleine"),
                  "alignement": bloc.get("alignement", "gauche"),
                  "titre": bloc.get("titre", "")}
        if genre == "entete":
            resolu["entete"] = True
        elif genre == "titre":
            # Lot 18-6 : le titre de la fiche vient des données.
            if valeurs.get("titre_fiche"):
                resolu["titre"] = valeurs["titre_fiche"]
            resolu["sous_titre"] = valeurs.get("sous_titre", "")
        elif genre == "pied":
            resolu["pied"] = ligne_pied(reglages)
        elif genre == "informations":
            champs = bloc.get("champs") or []
            if not ctx["vierge"]:
                champs = [c for c in champs
                          if _texte(valeurs.get(c.get("cle")))
                          or _texte(options.get("texte"))]
            lignes = []
            for i in range(0, len(champs), 2):
                paire = champs[i:i + 2]
                cellules = []
                for champ in paire:
                    cellules.append(_cellule(champ["libelle"], fond="libelle"))
                    cellules.append(_cellule(
                        _texte(valeurs.get(champ.get("cle")))
                        or _texte(options.get("texte")),
                        span=3 if len(paire) == 1 and len(champs) > 1 else 1))
                lignes.append({"cellules": cellules})
            resolu["table"] = {"colonnes": [17, 33, 17, 33], "lignes": lignes}
        elif genre in ("texte", "encadre"):
            contenu = _texte(valeurs.get(source)) or _texte(
                options.get("texte"))
            resolu["table"] = {"colonnes": [100], "lignes": [
                {"cellules": [_cellule(bloc.get("titre", ""), fond="bandeau")],
                 "entete": True},
                {"cellules": [_cellule(
                    contenu, fond="encadre" if genre == "encadre" else None)],
                 "hauteur_mm": 10 if not contenu else None},
            ]}
        elif genre in ("liste", "cases"):
            elements = listes.get(source) or [
                ligne for ligne in _texte(options.get("texte")).splitlines()
                if ligne.strip()]
            if genre == "liste":
                colonnes = [13, 87] if bloc.get("largeur") == "demi" \
                    else [7, 93]
                entetes = ["N°", bloc.get("titre", "")]
            else:
                colonnes = [7, 83, 10]
                entetes = ["N°", bloc.get("titre", ""), "Fait"]
            lignes = [{"cellules": [
                _cellule(t, fond="bandeau",
                         align="centre" if i != 1 else "gauche")
                for i, t in enumerate(entetes)], "entete": True}]
            for n, element in enumerate(elements, 1):
                if isinstance(element, dict):
                    texte, fait = _texte(element.get("texte")), \
                        bool(element.get("fait"))
                else:
                    texte, fait = _texte(element), False
                cellules = [_cellule("", align="centre", numero=n),
                            _cellule(texte, liste=(genre == "liste"))]
                if genre == "cases":
                    cellules.append(_cellule(
                        [("☑" if fait else "☐", "case")], align="centre"))
                lignes.append({"cellules": cellules})
            if not elements:
                lignes.append({"cellules": [_cellule("", align="centre",
                                                     numero=1), _cellule("")]
                               + ([_cellule("☐", align="centre")]
                                  if genre == "cases" else [])})
            resolu["table"] = {"colonnes": colonnes, "lignes": lignes}
        elif genre == "tableau":
            champs = bloc.get("champs") or []
            lignes = [{"cellules": [
                _cellule(c["libelle"], fond="bandeau",
                         align=c.get("alignement", "gauche")) for c in champs],
                "entete": True}]
            for rang in listes.get(source) or []:
                lignes.append({"cellules": [
                    _cellule_valeur(rang.get(c.get("cle")), c) for c in champs]})
            if len(lignes) == 1:
                lignes.append({"cellules": [_cellule("") for _ in champs]})
            # Lot 18-6 : titre de section numéroté et note en petit
            # sous le tableau (composition, performances, départs).
            if options.get("titre_section") and bloc.get("titre"):
                resolu["titre_section"] = bloc["titre"]
            note = _texte(valeurs.get(options.get("note_source")))
            if note and champs:
                lignes.append({"cellules": [
                    _cellule([(note, "note")], span=len(champs))]})
            resolu["table"] = {
                "colonnes": [c.get("largeur", 10) for c in champs],
                "lignes": lignes}
        elif genre in ("produits", "options", "accessoires", "sections"):
            # Lot 18-6 : déploiement comme les articles des contrats.
            contenu_mm = 210 - 2 * modele["theme"]["marges"]
            fiche = prepare.get("fiche") or {}
            if genre == "produits":
                resolus += _produits_resolus(
                    listes.get(source) or [], bloc, contenu_mm,
                    titre_section=bloc.get("titre", "Produits"))
            elif genre == "options":
                resolus += _options_resolues(fiche, bloc, contenu_mm)
            elif genre == "accessoires":
                resolus += _accessoires_resolus(
                    listes.get(source) or [], bloc, contenu_mm)
            else:
                resolus += _sections_resolues(
                    listes.get(source) or [], bloc, options)
            continue
        elif genre == "article":
            titre = substituer(bloc.get("titre", ""))
            rang = rangs_article.get(bloc["id"], 0)
            resolu["table"] = {"colonnes": [100], "lignes": [
                {"cellules": [_cellule([
                    (f"Article {rang}. {titre}" if titre
                     else f"Article {rang}.", "titre-article"),
                    (substituer(options.get("texte", "")), "")])]}]}
        elif genre == "annexe":
            cle = bloc["id"][len("annexe-"):] if bloc["id"].startswith(
                "annexe-") else bloc["id"]
            rang = rangs_annexe.get(cle, 0)
            lignes = [{"cellules": [_cellule(
                f"Annexe {rang}. {substituer(bloc.get('titre', ''))}",
                fond="bandeau")], "entete": True}]
            if _texte(options.get("texte")):
                lignes.append({"cellules": [_cellule(
                    substituer(options["texte"]))]})
            resolu["table"] = {"colonnes": [100], "lignes": lignes}
        elif genre == "articles":
            # Un article = une ligne (titre + texte) : le titre n'est
            # jamais seul en bas de page et la ligne n'est pas coupée
            # (tr break-inside avoid / cantSplit Word).
            lignes = [{"cellules": [_cellule(
                [(a["titre"], "titre-article"), (a["texte"], "")])]}
                for a in listes.get(source) or []]
            if not lignes:
                lignes = [{"cellules": [_cellule("")]}]
            resolu["table"] = {"colonnes": [100], "lignes": lignes}
        elif genre == "totaux":
            calcule = prepare.get("calcule")
            lignes = []
            if calcule and calcule.get("remise_totale"):
                lignes.append({"cellules": [
                    _cellule("Total avant remise"),
                    _cellule(formater_montant(calcule["total_brut"]),
                             align="droite")]})
                lignes.append({"cellules": [
                    _cellule("Remise"),
                    _cellule("- " + formater_montant(calcule["remise_totale"]),
                             align="droite")]})
            if calcule:
                lignes += [
                    {"cellules": [_cellule("Total HT"),
                                  _cellule([(formater_montant(
                                      calcule["total_ht"]), "gras")],
                                      align="droite")]},
                    {"cellules": [
                        _cellule(f"TVA {formater_nombre(calcule['tva_pct'])} %"),
                        _cellule([(formater_montant(
                            calcule["montant_tva"]), "gras")],
                            align="droite")]},
                    {"cellules": [
                        _cellule("Total TTC", fond="bandeau"),
                        _cellule(formater_montant(calcule["total_ttc"])
                                 + " F CFA", fond="bandeau", align="droite")]},
                ]
            else:
                lignes += [
                    {"cellules": [_cellule("Total HT"), _cellule("")]},
                    {"cellules": [_cellule("TVA 18 %"), _cellule("")]},
                    {"cellules": [_cellule("Total TTC", fond="bandeau"),
                                  _cellule("", fond="bandeau")]},
                ]
            resolu["table"] = {"colonnes": [46, 54], "lignes": lignes}
        elif genre == "montant_lettres":
            calcule = prepare.get("calcule")
            texte = montant_en_lettres(calcule["total_ttc"]) if calcule else ""
            resolu["table"] = {"colonnes": [100], "lignes": [
                {"cellules": [_cellule(bloc.get("titre", "Montant en lettres"),
                                       fond="bandeau")], "entete": True},
                {"cellules": [_cellule([(texte, "gras")])],
                 "hauteur_mm": 8 if not texte else None},
            ]}
        elif genre == "signatures":
            champs = bloc.get("champs") or []
            cellules = []
            for champ in champs:
                libelle = _resoudre_gabarit(champ.get("libelle", ""), reglages)
                segments = [(libelle, "libelle-signature")] if libelle else []
                for ligne in champ.get("lignes") or []:
                    texte = _resoudre_gabarit(ligne, reglages)
                    if texte:
                        segments.append((texte, "gris"))
                if cellules:
                    cellules.append({"segments": [], "fond": "aucun",
                                     "align": "gauche", "span": 1,
                                     "liste": False, "numero": None})
                cellules.append(_cellule(segments))
            ecarts = max(0, len(champs) - 1)
            largeur_cadre = (100 - 2.2 * ecarts) / max(1, len(champs))
            colonnes = []
            for i in range(len(champs)):
                if i:
                    colonnes.append(2.2)
                colonnes.append(largeur_cadre)
            hauteur_mm = 29
            images = ctx.get("signature_cachet") or {}
            notre_case = _notre_case(champs)
            # Une seule pose, même si le bloc signatures est dupliqué
            # dans l'éditeur : toujours notre case, jamais celle du
            # client, quel que soit l'ordre des blocs.
            if images and notre_case is not None and not pose_faite:
                contenu_mm = 210 - 2 * modele["theme"]["marges"]
                zone_mm = contenu_mm * largeur_cadre / 100 - 4
                case = cellules[2 * notre_case]      # une case d'écart entre deux
                lignes_texte = len(case["segments"])
                haut_texte = 2.0 + lignes_texte * 4.6
                poses, bas = _placement_signature_cachet(
                    images, zone_mm, haut_texte)
                case["images"] = poses
                pose_faite = True
                hauteur_mm = max(29, round(bas + 2, 2))
            resolu["table"] = {
                "colonnes": colonnes,
                "lignes": [{"cellules": cellules,
                            "hauteur_mm": hauteur_mm,
                            "sans_coupure": True}],
                "signatures": True}
        resolus.append(resolu)
    # Lot 18-6 : titres de blocs visibles numérotés par le code,
    # seulement s'il y en a au moins trois, sans trou (un bloc absent
    # ne compte pas).
    titres = [b for b in resolus if b.get("titre_section")]
    if len(titres) >= 3:
        for rang, b in enumerate(titres, 1):
            b["titre_section"] = f"{rang}. {b['titre_section']}"
    images = ctx.get("signature_cachet") or {}
    if images and not pose_faite:
        # Modèle sans case à nous : bas à droite du contenu, dans un
        # espace réservé (rien n'est recouvert), avant le pied.
        contenu_mm = 210 - 2 * modele["theme"]["marges"]
        poses, bas = _placement_signature_cachet(
            images, contenu_mm, 0, a_droite=True)
        bloc = {"id": "signature-cachet", "genre": "signature-cachet",
                "largeur": "pleine", "alignement": "droite", "titre": "",
                "images": poses, "hauteur_mm": round(bas + 2, 2)}
        rang = next((i for i, b in enumerate(resolus)
                     if b["genre"] == "pied"), len(resolus))
        resolus.insert(rang, bloc)
    return resolus


def grouper_rangees(resolus):
    """Blocs demi-page côte à côte (grille pleine/demi, jamais au pixel)."""
    rangees, i = [], 0
    while i < len(resolus):
        bloc = resolus[i]
        if bloc["largeur"] == "demi" and i + 1 < len(resolus) \
                and resolus[i + 1]["largeur"] == "demi" \
                and resolus[i + 1]["genre"] not in ("entete", "titre", "pied"):
            rangees.append([bloc, resolus[i + 1]])
            i += 2
        else:
            rangees.append([bloc])
            i += 1
    return rangees


# ── rendu HTML (aperçu et PDF : un seul générateur) ─────────────────────────
def _segments_html(cellule):
    morceaux = []
    for texte, style in cellule["segments"]:
        if not texte:
            continue
        echappe = html.escape(texte).replace("\n", "<br>")
        if style == "gras":
            morceaux.append(f"<strong>{echappe}</strong>")
        elif style == "gris":
            morceaux.append(f'<span class="gris">{echappe}</span>')
        elif style == "note":
            morceaux.append(f'<span class="note-fiche">{echappe}</span>')
        elif style == "italique":
            morceaux.append(f'<span class="italique">{echappe}</span>')
        elif style == "titre-article":
            morceaux.append(
                f'<span class="article-titre">{echappe}</span>')
        elif style == "libelle-signature":
            morceaux.append(f'<span class="signature-titre">{echappe}</span>')
        elif style == "etat":
            couleur = couleur_etat(texte[2:] if texte.startswith("● ") else texte)
            morceaux.append(
                f'<span class="etat" style="color:{couleur}">{echappe}</span>')
        elif style == "case":
            morceaux.append(f'<span class="case">{echappe}</span>')
        else:
            morceaux.append(echappe)
    joint = "<br>".join(morceaux)
    return joint if joint else "&nbsp;"


def _images_html(poses, images):
    """Signature/cachet posés en mm (mêmes poses que le Word)."""
    morceaux = []
    for pose in poses or []:
        image = (images or {}).get(pose["genre"])
        if not image:
            continue
        morceaux.append(
            f'<img class="img-signature-cachet" '
            f'data-genre="{pose["genre"]}" '
            f'alt="{"Signature" if pose["genre"] == "signature" else "Cachet"}" '
            f'style="left:{pose["x_mm"]}mm;top:{pose["y_mm"]}mm;'
            f'width:{pose["largeur_mm"]}mm;height:{pose["hauteur_mm"]}mm;'
            f'z-index:{2 if pose["genre"] == "signature" else 1}" '
            f'src="data:image/png;base64,'
            + base64.b64encode(image["octets"]).decode() + '">')
    return "".join(morceaux)


def _table_html(bloc, images=None):
    table = bloc["table"]
    total = sum(table["colonnes"]) or 100
    cols = "".join(f'<col style="width:{c / total * 100:.2f}%">'
                   for c in table["colonnes"])
    entetes, corps = [], []
    for ligne in table["lignes"]:
        cellules = []
        for cellule in ligne["cellules"]:
            balise = "th" if ligne.get("entete") else "td"
            classes = []
            if cellule["fond"] == "aucun":
                classes.append("sans-bordure")
            elif cellule["fond"]:
                classes.append("fond-" + cellule["fond"])
            if cellule["align"] != "gauche":
                classes.append("al-" + cellule["align"])
            if cellule.get("images"):
                classes.append("cellule-signatures")
            attributs = f' class="{" ".join(classes)}"' if classes else ""
            if cellule["span"] > 1:
                attributs += f' colspan="{cellule["span"]}"'
            contenu = _segments_html(cellule) \
                + _images_html(cellule.get("images"), images)
            if cellule.get("photo"):
                # Lot 18-6 : photo et légende dans la même cellule,
                # proportions gardées (largeur/hauteur en mm).
                photo = cellule["photo"]
                mime = "image/png" if photo["ext"] == "png" \
                    else "image/jpeg"
                figure = (
                    f'<figure class="photo-fiche">'
                    f'<img alt="{html.escape(photo["alt"], quote=True)}" '
                    f'style="width:{photo["largeur_mm"]}mm;'
                    f'height:{photo["hauteur_mm"]}mm" '
                    f'src="data:{mime};base64,'
                    + base64.b64encode(photo["octets"]).decode() + '">')
                if photo.get("legende"):
                    figure += (f'<figcaption>'
                               f'{html.escape(photo["legende"])}'
                               f'</figcaption>')
                figure += "</figure>"
                contenu = figure + (contenu if any(
                    t for t, _s in cellule["segments"]) else "")
            if cellule.get("numero") is not None:
                contenu = str(cellule["numero"])
            cellules.append(f"<{balise}{attributs}>{contenu}</{balise}>")
        style = ""
        if ligne.get("hauteur_mm"):
            style = f' style="height:{ligne["hauteur_mm"]}mm"'
        classe = ' class="sans-coupure"' if ligne.get("sans_coupure") else ""
        rendu = f"<tr{classe}{style}>{''.join(cellules)}</tr>"
        (entetes if ligne.get("entete") else corps).append(rendu)
    thead = f"<thead>{''.join(entetes)}</thead>" if entetes else ""
    classe = "bloc-table sans-bordures" if table.get("sans_bordures") \
        else "bloc-table"
    return (f'<table class="{classe}"><colgroup>{cols}</colgroup>{thead}'
            f"<tbody>{''.join(corps)}</tbody></table>")


def _logo_effectif(modele, reglages):
    """Logo effectif {fichier, taille_mm, position} : surcharge du
    modèle (lot 18-1 B) sinon réglages globaux, défauts historiques
    pour les anciens dictionnaires sans réglage de logo."""
    logo = {"fichier": (reglages.get("societe") or {}).get("logo") or "",
            "taille_mm": (reglages.get("logo") or {}).get(
                "taille_mm", LOGO_DEFAUT["taille_mm"]),
            "position": (reglages.get("logo") or {}).get(
                "position", LOGO_DEFAUT["position"])}
    logo.update(modele.get("logo") or {})
    return logo


def generer_html(modele, prepare, ctx, inclure_pied=True, compactage=0,
                 reperes_caches=False):
    """HTML A4 complet, sans script ni réseau (CSP fermée, logo en data:).
    Sert à l'aperçu (cadre isolé) et au PDF. compactage (lot 18-2B
    point 7, une page par défaut) : 1 = espaces entre blocs réduits,
    2 = + marges intérieures des tableaux réduites, 3 = + texte à
    10 pt au minimum. Jamais de texte coupé ni raccourci.
    reperes_caches (éditeur seulement) : repères data-cache des blocs
    cachés/vides, jamais dans le PDF."""
    theme = modele["theme"]
    reglages = ctx["reglages"]
    societe, service = reglages["societe"], reglages["service"]
    logo = _logo_effectif(modele, reglages)
    logo_taille = float(logo["taille_mm"])
    logo_hauteur_max = round(logo_taille * 19 / 52, 2)
    logo_octets, logo_ext = lire_logo(reglages, logo["fichier"])
    if logo_octets:
        mime = "image/png" if logo_ext == "png" else "image/jpeg"
        logo_html = (f'<img class="logo" alt="Logo" '
                     f'style="max-width:{logo_taille}mm;'
                     f'max-height:{logo_hauteur_max}mm" '
                     f'src="data:{mime};base64,'
                     + base64.b64encode(logo_octets).decode() + '">')
    else:
        logo_html = (
            f'<div class="logo-vide" style="width:'
            f'{round(logo_taille * 42 / 52, 2)}mm;height:'
            f'{round(logo_taille * 18 / 52, 2)}mm">VOTRE LOGO</div>')
    marges = theme["marges"]
    taille = min(theme["taille"], 10) if compactage >= 3 else theme["taille"]
    espace_bloc = 1.5 if compactage >= 1 else 4
    padding_cellule = "0.6mm 1.2mm" if compactage >= 2 else "1.5mm 2mm"
    orientation = ctx.get("orientation") or TYPES.get(
        modele.get("type"), {}).get("orientation")
    paysage = orientation == "paysage"
    css = f"""
@page {{ size: A4{' landscape' if paysage else ''}; margin: {marges}mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: "{theme['police']}", Arial, sans-serif;
  font-size: {taille}pt; line-height: 1.35; color: {theme['couleur_texte']};
  margin: 0; }}
.rangee {{ display: flex; gap: 4mm; align-items: flex-start; }}
.bloc {{ margin-bottom: {espace_bloc}mm; }}
.bloc.demi {{ width: calc(50% - 2mm); flex: none; }}
.bloc.demi.droite-seul {{ margin-left: auto; }}
.entete {{ display: flex; justify-content: space-between; align-items: flex-start; }}
.entete-logo-droite {{ flex-direction: row-reverse; }}
.entete-logo-droite .entete-infos {{ text-align: left; }}
.entete-logo-centre {{ flex-direction: column; align-items: center; }}
.entete-logo-centre .entete-infos {{ text-align: center; }}
.logo {{ max-width: 52mm; max-height: 19mm; object-fit: contain; }}
.logo-vide {{ width: 42mm; height: 18mm; background: {theme['fond_encadre']};
  color: #66757d; display: flex; align-items: center; justify-content: center;
  letter-spacing: 1px; font-size: 10pt; }}
.entete-infos {{ text-align: right; }}
.bloc-cache {{ border: 0.6pt dashed {theme['couleur_vive']};
  color: #66757d; padding: 2mm; font-size: 9.5pt; }}
.entete-societe {{ font-weight: 700; font-size: 13pt; }}
.entete-service {{ font-weight: 700; font-size: 12pt;
  color: {theme['couleur_principale']}; }}
.entete-ligne {{ color: #66757d; font-size: 9.5pt; }}
h1.titre-doc {{ font-size: 26pt; line-height: 1.1; margin: {1 if compactage >= 1 else 2}mm 0 0;
  color: {theme['couleur_principale']}; font-weight: 700; }}
.sous-titre {{ color: #66757d; font-size: 12pt; margin-top: 0.5mm; }}
table.bloc-table {{ width: calc(100% - 1px); border-collapse: collapse;
  table-layout: fixed; }}
.bloc-table th, .bloc-table td {{ border: 0.6pt solid {theme['couleur_vive']};
  padding: {padding_cellule}; text-align: left; vertical-align: top;
  overflow-wrap: anywhere; }}
.bloc-table thead {{ display: table-header-group; }}
.bloc-table tr {{ break-inside: avoid; }}
.bloc-table tr.sans-coupure {{ break-inside: avoid; page-break-inside: avoid; }}
.bloc.garder-ensemble {{ break-inside: avoid; page-break-inside: avoid; }}
.fond-bandeau {{ background: {theme['fond_encadre']};
  color: {theme['couleur_texte']}; font-weight: 700; }}
.fond-libelle {{ background: {_eclaircir(theme['fond_encadre'])};
  color: {theme['couleur_principale']}; font-weight: 700; }}
.fond-encadre {{ background: {theme['fond_encadre']}; }}
.bloc-table td.sans-bordure {{ border: none; padding: 0; }}
.al-centre {{ text-align: center !important; }}
.al-droite {{ text-align: right !important; }}
.gris {{ color: #66757d; }}
.etat {{ font-weight: 700; }}
.case {{ color: {theme['couleur_principale']}; font-size: 12pt; }}
.signature-titre {{ color: {theme['couleur_principale']}; font-weight: 700; }}
.article-titre {{ color: {theme['couleur_principale']}; font-weight: 700; }}
.bloc-table td.cellule-signatures {{ position: relative; overflow: visible; }}
.zone-signature-cachet {{ position: relative; }}
.img-signature-cachet {{ position: absolute; object-fit: contain; }}
.pied {{ border-top: 0.6pt solid {theme['couleur_vive']}; padding-top: 2mm;
  display: flex; justify-content: space-between; color: #66757d;
  font-size: 8.5pt; }}
"""
    if modele.get("type") == "fiche_technique":
        # Lot 18-6 : couleurs du thème seulement, aucun trait sur le
        # bord gauche ; titre jamais séparé de son premier contenu,
        # photo et légende jamais séparées.
        css += f"""
h2.titre-section {{ font-size: 13pt; margin: 2mm 0 1.5mm;
  color: {theme['couleur_principale']}; break-after: avoid;
  page-break-after: avoid; }}
.paragraphes p {{ margin: 0 0 1.5mm; }}
.paragraphes p.sous-titre {{ font-weight: 700; font-size: 11.5pt;
  color: {theme['couleur_principale']}; margin-top: 2mm;
  break-after: avoid; page-break-after: avoid; }}
.paragraphes p.detail {{ break-after: avoid; page-break-after: avoid; }}
.paragraphes p.flux {{ font-weight: 700; text-align: center;
  background: {theme['fond_encadre']}; padding: 2mm; }}
.note-fiche {{ opacity: 0.75; font-size: 9pt; }}
.italique {{ font-style: italic; }}
figure.photo-fiche {{ margin: 0 0 1mm; break-inside: avoid;
  page-break-inside: avoid; }}
figure.photo-fiche img {{ display: block; object-fit: contain; }}
figure.photo-fiche figcaption {{ opacity: 0.75; font-size: 9pt;
  margin-top: 0.5mm; }}
table.bloc-table.sans-bordures th, table.bloc-table.sans-bordures td {{
  border: none; padding: 1mm 2mm 1mm 0; }}
"""
    morceaux = []
    for rangee in grouper_rangees(resoudre_blocs(
            modele, prepare, ctx, inclure_caches=reperes_caches)):
        rendus = []
        for bloc in rangee:
            classes = "bloc" + (" demi" if bloc["largeur"] == "demi" else "")
            if bloc["genre"] in ("totaux", "signatures", "montant_lettres"):
                classes += " garder-ensemble"
            if bloc["genre"] == "articles":
                classes += " articles"
            if bloc["largeur"] == "demi" and len(rangee) == 1 \
                    and bloc["alignement"] == "droite":
                classes += " droite-seul"
            if bloc.get("cache"):
                libelle = bloc["titre"] or bloc["genre"]
                etat = "caché" if not bloc.get("visible", True) \
                    else "vide avec l'exemple"
                contenu = (f'<div class="bloc-cache">Bloc {etat} : '
                           f'{html.escape(libelle)}</div>')
            elif bloc["genre"] == "entete":
                droite = [f'<div class="entete-societe">'
                          f'{html.escape(societe["nom"])}</div>']
                if service["nom"]:
                    droite.append(f'<div class="entete-service">'
                                  f'{html.escape(service["nom"])}</div>')
                for ligne in lignes_entete(reglages):
                    droite.append(f'<div class="entete-ligne">'
                                  f'{html.escape(ligne)}</div>')
                contenu = (f'<div class="entete entete-logo-'
                           f'{logo["position"]}">{logo_html}'
                           f'<div class="entete-infos">{"".join(droite)}'
                           f"</div></div>")
            elif bloc["genre"] == "titre":
                contenu = f'<h1 class="titre-doc">{html.escape(bloc["titre"])}</h1>'
                if bloc.get("sous_titre"):
                    contenu += (f'<div class="sous-titre">'
                                f'{html.escape(bloc["sous_titre"])}</div>')
            elif bloc["genre"] == "pied":
                if not inclure_pied:
                    continue
                pages = "Page … / …" if ctx.get("une_page") is False \
                    else "Page 1 / 1"
                contenu = (f'<div class="pied"><span>'
                           f'{html.escape(bloc["pied"])}</span>'
                           f"<span>{pages}</span></div>")
            elif bloc["genre"] == "signature-cachet":
                contenu = (
                    f'<div class="zone-signature-cachet" '
                    f'style="height:{bloc["hauteur_mm"]}mm">'
                    + _images_html(bloc.get("images"),
                                   ctx.get("signature_cachet"))
                    + "</div>")
            else:
                contenu = ""
                if bloc.get("titre_section"):
                    contenu += (f'<h2 class="titre-section">'
                                f'{html.escape(bloc["titre_section"])}'
                                f'</h2>')
                if bloc.get("paragraphes") is not None:
                    paragraphes = []
                    for paragraphe in bloc["paragraphes"]:
                        classe = paragraphe.get("style") or ""
                        attribut = f' class="{classe}"' if classe else ""
                        paragraphes.append(
                            f"<p{attribut}>"
                            + _segments_html(paragraphe) + "</p>")
                    contenu += ('<div class="paragraphes">'
                                + "".join(paragraphes) + "</div>")
                if bloc.get("table") is not None:
                    contenu += _table_html(bloc,
                                           ctx.get("signature_cachet"))
            attributs = f'data-bloc="{html.escape(bloc["id"], quote=True)}"'
            if bloc.get("cache"):
                attributs += ' data-cache="1"'
            if reperes_caches:
                genre = html.escape(bloc["genre"], quote=True)
                attributs += f' data-genre="{genre}"'
            rendus.append(f'<div class="{classes}" {attributs}>'
                          f"{contenu}</div>")
        if rendus:
            morceaux.append(f'<div class="rangee">{"".join(rendus)}</div>'
                            if len(rangee) > 1 else rendus[0])
    titre_doc = ctx.get("titre_doc") or "Document"
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>{html.escape(titre_doc)}</title><style>{css}</style></head>
<body>{''.join(morceaux)}</body></html>"""
