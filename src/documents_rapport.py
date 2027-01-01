# Lot 19-48 (découpage de documents.py) : rapport de la semaine et bilan. Code déplacé
# sans changement depuis documents.py ; ne pas importer documents ici (chargement en
# double).

import calendar
import copy
import datetime
import json
import os
import re
import tableur_xlsx
from documents_base import (
    Erreur, JOURS_FR, MOIS_FR, _VerrouFichier, _cle_registre,
    _ecrire_atomique, _lire_json_magasin, analyser_date, assurer_dossiers,
    date_fr, dossier_donnees, formater_montant)
from documents_themes import lire_reglages
from documents_preparation import _texte
from documents_types import _bloc, _entete_titre_pied, _infos, _tableau
from documents_rendu import couleur_etat, generer_html
from documents_word import _pdf_une_page, generer_docx
from documents_modeles import lire_modele
from documents_suivi import (
    SUIVI_CHAMPS, SUIVI_LIBELLES, _chemin_suivi, _ecrire_suivi,
    _lire_suivi, _valider_ligne_suivi, dossier_suivi, resume_suivi)
from documents_volet import _dossier_brouillons, brouillon_ecrire


# ── lot 18-4 B : rapport de la semaine et bilan ─────────────────────────────
# « Rapport hebdomadaire » et « rapport de semaine » : le même document,
# un seul par semaine. Le code rassemble la semaine (lundi–dimanche) et
# ouvre un brouillon ; rien ne se prépare tout seul. Chiffres et lignes
# viennent du code, sans doublon ; SAM reformule seulement sur demande,
# texte montré avant acceptation (mécanisme existant du volet).

def _lundi_de(jour):
    return jour - datetime.timedelta(days=jour.weekday())


def _jour_ligne(jour):
    return f"{JOURS_FR[jour.weekday()].capitalize()} {jour.day}"




def _statut_fiche(donnees):
    resultat = donnees.get("resultat") \
        if isinstance(donnees.get("resultat"), dict) else {}
    etat = _texte(resultat.get("etat") or donnees.get("resultat_etat"))
    couleur = couleur_etat(etat)
    if couleur == "#1e7a34":
        return "Terminé"
    if couleur == "#b3261e":
        return "Bloqué"
    return "En cours"


def _lignes_semaine(lundi):
    """Lignes du rapport de la semaine, sources comprises. Seuls les
    éléments de travail comptent : Intervention, Visite, ou élément
    avec un client — un rendez-vous personnel n'apparaît jamais."""
    import agenda as module_agenda
    dimanche = lundi + datetime.timedelta(days=6)
    dossier = dossier_donnees()
    lignes = {}

    def ajouter(cle, jour, client, travail, statut, source):
        if cle in lignes:
            if source not in lignes[cle]["source"]:
                lignes[cle]["source"] += " + " + source
            return lignes[cle]
        ligne = {"jour": _jour_ligne(jour), "client": client,
                 "travail": travail, "statut": statut,
                 "source": source, "_cle": cle, "_jour": jour.isoformat()}
        lignes[cle] = ligne
        return ligne

    # Rendez-vous de travail et tâches faites (agenda, même lecture).
    occurrences = module_agenda.Agenda(dossier).lister(
        lundi.isoformat(), (dimanche + datetime.timedelta(days=1)).isoformat())
    rdvs = []
    maintenant = module_agenda.maintenant_local()
    clients = [c for c in (_cle_registre(n) for n in
                           module_agenda.Agenda(dossier).clients()) if c]
    for occ in occurrences:
        jour = datetime.date.fromisoformat(occ["debut"][:10])
        if occ.get("source") == "tache":
            # Une tâche n'a pas de client : elle compte si elle en cite un,
            # sinon elle peut être personnelle.
            if occ["statut"] == "fait" and any(
                    c in _cle_registre(occ["titre"]) for c in clients):
                ajouter(f"tache:{occ['id']}", jour, "", occ["titre"],
                        "Terminé", "Tâche faite")
            continue
        if occ["genre"] != "rendez-vous" or occ["statut"] == "annule":
            continue
        if occ.get("type_rdv") not in ("intervention", "visite") \
                and not occ["client"].strip():
            continue    # personnel : jamais dans un rapport
        rdvs.append(occ)
        ajouter(f"rdv:{occ['id']}|{occ['occurrence']}", jour,
                occ["client"], occ["titre"],
                "Terminé" if occ["statut"] == "fait" else
                "En cours" if module_agenda._rdv_passe(occ, maintenant)
                else "À faire",
                "Rendez-vous " + (
                    "intervention" if occ.get("type_rdv") == "intervention"
                    else "visite" if occ.get("type_rdv") == "visite"
                    else "client"))
    # Fiches et visites créées : une intervention et sa fiche = une ligne.
    # Une fiche ne va qu'à un rendez-vous, comme pour les échéances.
    pris = set()
    docs = module_agenda.documents_crees(
        dossier, ("intervention", "visite"), depuis=lundi)
    for doc in docs:
        if doc["agenda"].get("element_id"):
            pris.add((doc["type"], f"rdv:{doc['agenda']['element_id']}|"
                      f"{doc['agenda'].get('occurrence')}"))
    for doc in docs:
        if not doc["date"] or not lundi <= doc["date"] <= dimanche:
            continue
        donnees = doc["donnees"]
        travail = _texte(donnees.get("objet")) or ", ".join(
            _texte(t.get("texte") if isinstance(t, dict) else t)
            for t in donnees.get("travaux") or []) \
            or _texte(donnees.get("probleme")) \
            or ("Fiche d'intervention" if doc["type"] == "intervention"
                else "Rapport de visite")
        statut = _statut_fiche(donnees) \
            if doc["type"] == "intervention" else "Terminé"
        source = ("Fiche d'intervention" if doc["type"] == "intervention"
                  else "Rapport de visite") \
            + f" du {date_fr(doc['date'])}"
        cle = f"doc:{os.path.relpath(doc['chemin'], dossier)}"
        lien = doc["agenda"]
        cle_rdv = f"rdv:{lien.get('element_id')}|{lien.get('occurrence')}"
        if lien.get("element_id") and cle_rdv in lignes:
            ligne = lignes[cle_rdv]
            ligne["travail"] = travail or ligne["travail"]
            ligne["statut"] = statut
            if source not in ligne["source"]:
                ligne["source"] += " + " + source
            lignes[cle] = ligne
            continue
        # Sans lien : même client, fiche datée du rendez-vous ou des
        # 7 jours suivants (même règle que l'échéance) — une seule ligne.
        fusion = None
        for occ in rdvs:
            besoin = {"sorte": "fiche" if doc["type"] == "intervention"
                      else "visite", "rdv": occ,
                      "jour": module_agenda._jour_occurrence(occ)}
            cle_occ = f"rdv:{occ['id']}|{occ['occurrence']}"
            if cle_occ in lignes and not lien.get("element_id") \
                    and (doc["type"], cle_occ) not in pris \
                    and module_agenda._document_regle(besoin, doc):
                fusion = lignes[cle_occ]
                pris.add((doc["type"], cle_occ))
                break
        if fusion is not None:
            fusion["travail"] = travail or fusion["travail"]
            fusion["statut"] = statut
            if source not in fusion["source"]:
                fusion["source"] += " + " + source
            lignes[cle] = fusion
        else:
            ajouter(cle, doc["date"], doc["client"], travail, statut,
                    source)
    # Suivi : travaux datés de la semaine, sans doublon avec la fiche.
    magasin, _ = _lire_suivi()
    for travail in magasin["travaux"]:
        try:
            jour = datetime.date.fromisoformat(
                str(travail.get("date"))[:10])
        except ValueError:
            continue
        if not lundi <= jour <= dimanche:
            continue
        source_doc = _texte(travail.get("source_document"))
        nom_doc = _texte(travail.get("document"))
        fusion = None
        for cle, ligne in lignes.items():
            if cle.startswith("doc:") and (
                    source_doc.endswith(cle[4:].replace(os.sep, "/"))
                    or source_doc == os.path.join(dossier, cle[4:])
                    or (nom_doc and os.path.basename(cle[4:]) == nom_doc)):
                fusion = ligne
                break
        if fusion is None:
            # Même jour, même client, même travail qu'un rendez-vous ou
            # une fiche déjà en ligne : une seule ligne, pas de doublon.
            signature = (jour.isoformat(),
                         _texte(travail.get("client")).lower(),
                         _texte(travail.get("travail")).lower())
            for ligne in lignes.values():
                if (ligne["_jour"], ligne["client"].lower(),
                        ligne["travail"].lower()) == signature:
                    fusion = ligne
                    break
        if fusion is not None:
            if travail.get("statut"):
                fusion["statut"] = travail["statut"]
            if "Suivi" not in fusion["source"]:
                fusion["source"] += " + Suivi"
            continue
        ajouter(f"suivi:{travail.get('id')}", jour,
                _texte(travail.get("client")),
                _texte(travail.get("travail")),
                _texte(travail.get("statut")) or "En cours", "Suivi")
    uniques = []
    vus = set()
    for ligne in lignes.values():
        if id(ligne) in vus:
            continue
        vus.add(id(ligne))
        uniques.append(ligne)
    uniques.sort(key=lambda l: (l["_jour"], l["client"], l["travail"]))
    return uniques, magasin


def rapport_preparer(brut=None):
    """Préparer le rapport de la semaine (bouton ou demande à SAM) :
    brouillon du type rapport existant, lignes du code avec leur
    source. Brouillon déjà commencé : on ajoute ce qui manque, on ne
    remplace jamais ce qui a été écrit à la main. Semaine vide : dit,
    rien d'inventé. Un seul rapport par semaine."""
    brut = brut or {}
    if brut.get("semaine_debut"):
        lundi = _lundi_de(analyser_date(brut["semaine_debut"],
                                        "début de semaine"))
    else:
        lundi = _lundi_de(datetime.date.today())
    dimanche = lundi + datetime.timedelta(days=6)
    assurer_dossiers()
    # Rapport déjà créé pour cette semaine : un seul, on le dit.
    import agenda as module_agenda
    existant = module_agenda._rapport_semaine_existe(
        module_agenda.documents_crees(dossier_donnees(), ("rapport",),
                                      depuis=lundi), lundi)
    if existant:
        return {"existe": True, "semaine_debut": lundi.isoformat(),
                "chemin_json": existant["chemin"],
                "message": "Le rapport de cette semaine existe déjà : "
                           "un seul par semaine."}
    try:
        lignes, magasin = _lignes_semaine(lundi)
    except module_agenda.ErreurAgenda as e:
        raise Erreur(str(e)) from e
    blocages = [{"point": _texte(t.get("travail")) or "Point bloqué",
                 "besoin": _texte(t.get("probleme")),
                 "qui": _texte(t.get("client"))}
                for t in magasin["travaux"]
                if t.get("statut") == "Bloqué"
                and lundi.isoformat() <= str(t.get("date"))[:10]
                <= dimanche.isoformat()]
    # Brouillon de la même semaine déjà commencé ?
    brouillon_id, donnees, version = "", None, None
    dossier_brouillons = _dossier_brouillons()
    for nom in sorted(os.listdir(dossier_brouillons)) \
            if os.path.isdir(dossier_brouillons) else []:
        if not nom.endswith(".json") or nom.startswith("Exemple_"):
            continue
        lu, _ = _lire_json_magasin(
            os.path.join(dossier_brouillons, nom), {}, "du brouillon")
        if lu.get("type") != "rapport":
            continue
        debut = _texte((lu.get("donnees") or {}).get("semaine_debut"))
        try:
            if _lundi_de(datetime.date.fromisoformat(debut[:10])) == lundi:
                brouillon_id = lu["id"]
                donnees = copy.deepcopy(lu.get("donnees") or {})
                version = lu.get("version")
                break
        except ValueError:
            continue
    if donnees is None and not lignes and not blocages:
        return {"brouillon": None, "semaine_debut": lundi.isoformat(),
                "semaine_fin": dimanche.isoformat(), "lignes": [],
                "ajoutees": 0, "vide": True, "avertissements": [],
                "message": "Semaine vide : aucun travail trouvé du "
                           f"{date_fr(lundi)} au {date_fr(dimanche)}. "
                           "Je n'invente rien."}
    if donnees is None:
        donnees = {"semaine_debut": lundi.isoformat(),
                   "semaine_fin": dimanche.isoformat(), "lignes": []}
    donnees.setdefault("semaine_debut", lundi.isoformat())
    donnees.setdefault("semaine_fin", dimanche.isoformat())
    presentes = {_texte(l.get("_cle")) for l in donnees.get("lignes") or []
                 if isinstance(l, dict)}
    presentes |= {(_cle_registre(l.get("jour")), _cle_registre(l.get("client")),
                   _cle_registre(l.get("travail")))
                  for l in donnees.get("lignes") or []
                  if isinstance(l, dict)}
    # Ligne préparée et jamais retouchée : remise à jour (un « En cours »
    # devient « Terminé »). Retouchée à la main : gardée telle quelle.
    a_jour = {l["_cle"]: l for l in lignes}
    champs = ("jour", "client", "travail", "statut")
    for ligne in donnees.get("lignes") or []:
        neuve = a_jour.get(ligne.get("_cle")) \
            if isinstance(ligne, dict) else None
        if neuve and ligne.get("_auto") == [
                _texte(ligne.get(c)) for c in champs]:
            ligne.update({c: neuve[c] for c in champs + ("source",)})
            ligne["_auto"] = [neuve[c] for c in champs]
    ajoutees = 0
    for ligne in lignes:
        signature = (_cle_registre(ligne["jour"]),
                     _cle_registre(ligne["client"]),
                     _cle_registre(ligne["travail"]))
        if ligne["_cle"] in presentes or signature in presentes:
            continue
        donnees.setdefault("lignes", []).append(dict(
            {k: ligne[k] for k in champs + ("source", "_cle")},
            _auto=[ligne[c] for c in champs]))
        ajoutees += 1
    points = {_cle_registre(b.get("point"))
              for b in donnees.get("blocages") or [] if isinstance(b, dict)}
    for blocage in blocages:
        if _cle_registre(blocage["point"]) not in points:
            donnees.setdefault("blocages", []).append(blocage)
    resultat = brouillon_ecrire({
        "id": brouillon_id or None, "type": "rapport",
        "donnees": donnees, "version_connue": version})
    if resultat.get("conflit"):
        raise Erreur("le brouillon du rapport a changé entre-temps : "
                     "rouvre-le puis réessaie")
    vide = not lignes
    return {
        "brouillon": resultat["brouillon"],
        "semaine_debut": lundi.isoformat(),
        "semaine_fin": dimanche.isoformat(),
        "lignes": [{k: l[k] for k in
                    ("jour", "client", "travail", "statut", "source")}
                   for l in lignes],
        "ajoutees": ajoutees, "vide": vide,
        "message": ("Semaine vide : aucun travail trouvé du "
                    f"{date_fr(lundi)} au {date_fr(dimanche)}. "
                    "Je n'invente rien." if vide else
                    f"Rapport de la semaine préparé : {len(lignes)} "
                    f"ligne(s), {ajoutees} ajoutée(s) au brouillon."),
        "avertissements": resultat.get("avertissements") or [],
    }


def _periode_bilan(brut):
    """Mois, trimestre, année ou deux dates → (début, fin, libellé)."""
    periode = _texte(brut.get("periode")) or "mois"
    aujourdhui = datetime.date.today()
    if periode == "dates":
        debut = analyser_date(brut.get("debut"), "début de période")
        fin = analyser_date(brut.get("fin"), "fin de période")
        if fin < debut:
            raise Erreur("la fin de période est avant le début")
        return debut, fin, f"du {date_fr(debut)} au {date_fr(fin)}"
    if brut.get("debut"):
        reference = analyser_date(brut["debut"], "période")
    else:
        reference = aujourdhui
    if periode == "mois":
        debut = reference.replace(day=1)
        fin = debut.replace(day=calendar.monthrange(
            debut.year, debut.month)[1])
        return debut, fin, f"{MOIS_FR[debut.month - 1]} {debut.year}"
    if periode == "trimestre":
        mois = (reference.month - 1) // 3 * 3 + 1
        debut = datetime.date(reference.year, mois, 1)
        fin_mois = mois + 2
        fin = datetime.date(reference.year, fin_mois,
                            calendar.monthrange(reference.year,
                                                fin_mois)[1])
        rang = (mois - 1) // 3 + 1
        return debut, fin, (f"{rang}{'er' if rang == 1 else 'e'} trimestre "
                            f"{debut.year}")
    if periode == "annee":
        annee = int(brut.get("annee") or reference.year)
        return (datetime.date(annee, 1, 1), datetime.date(annee, 12, 31),
                f"année {annee}")
    raise Erreur("période inconnue : mois, trimestre, année ou deux dates")


def _periode_precedente(periode, debut, fin):
    """Le mois, trimestre ou an d'avant en entier ; deux dates : la même
    durée juste avant."""
    veille = debut - datetime.timedelta(days=1)
    if periode == "dates":
        return debut - (fin - debut) - datetime.timedelta(days=1), veille
    recul = {"mois": 0, "trimestre": 2, "annee": 11}[periode]
    return datetime.date(veille.year, veille.month - recul, 1), veille


def bilan(brut=None):
    """Bilan pour la direction, à la demande seulement : une page A4 au
    thème des documents, chiffres de resume_suivi (pas de deuxième
    formule), export Word et PDF. Écraser demande l'accord."""
    brut = brut or {}
    debut, fin, libelle = _periode_bilan(brut)
    magasin, avertissements = _lire_suivi()
    resume = resume_suivi(magasin, debut.year, debut, fin)
    precedent = resume_suivi(magasin, debut.year, *_periode_precedente(
        _texte(brut.get("periode")) or "mois", debut, fin))
    comparaison = None
    if precedent["nombre_travaux"]:
        comparaison = {
            "termines": precedent["par_statut"].get("Terminé", 0),
            "montant_genere": precedent["montant_genere"],
            "taux_reussite": precedent["taux_reussite"],
            "nombre_travaux": precedent["nombre_travaux"],
        }
    bloquants = [t for t in magasin["travaux"]
                 if t.get("statut") == "Bloqué"
                 and debut.isoformat() <= str(t.get("date"))[:10]
                 <= fin.isoformat()]
    # Décisions attendues : celles notées dans les rapports de la période.
    import agenda as module_agenda
    decisions = []
    for doc in module_agenda.documents_crees(dossier_donnees(),
                                             ("rapport",), depuis=debut):
        if doc["date"] and debut <= doc["date"] <= fin:
            decision = _texte(doc["donnees"].get("decision_attendue"))
            if decision and decision not in decisions:
                decisions.append(decision)
            for blocage in doc["donnees"].get("blocages") or []:
                if isinstance(blocage, dict) and _texte(
                        blocage.get("qui")).lower().startswith("direction"):
                    texte = _texte(blocage.get("besoin")) \
                        or _texte(blocage.get("point"))
                    if texte and texte not in decisions:
                        decisions.append(texte)
    reglages, avert = lire_reglages()
    avertissements += avert
    modele, avert_modele = lire_modele("rapport", reglages)
    avertissements += avert_modele
    modele = copy.deepcopy(modele)
    par_statut = resume["par_statut"]
    taux = resume["taux_reussite"]
    lignes_resume = [{
        "termine": par_statut.get("Terminé", 0),
        "en_cours": par_statut.get("En cours", 0),
        "bloque": par_statut.get("Bloqué", 0),
        "decision": decisions[0] if decisions else "—",
    }]
    lignes_chiffres = [
        {"libelle": "Montant généré (travaux terminés)",
         "valeur": f"{formater_montant(resume['montant_genere'])} F CFA"},
        {"libelle": "Montant à venir",
         "valeur": f"{formater_montant(resume['montant_a_venir'])} F CFA"},
        {"libelle": "Taux de réussite",
         "valeur": f"{taux} %" if taux is not None else "—"},
    ]
    if comparaison:
        lignes_chiffres.append({
            "libelle": "Période précédente (terminés / généré / réussite)",
            "valeur": f"{comparaison['termines']} / "
                      f"{formater_montant(comparaison['montant_genere'])}"
                      f" F CFA / "
                      + (f"{comparaison['taux_reussite']} %"
                         if comparaison["taux_reussite"] is not None
                         else "—")})
    blocages = [{"point": _texte(t.get("travail")) or "Point bloqué",
                 "besoin": _texte(t.get("probleme")),
                 "qui": _texte(t.get("client"))}
                for t in bloquants[:8]]
    if len(bloquants) > 8:
        blocages.append({"point": f"… et {len(bloquants) - 8} de plus",
                         "besoin": "", "qui": ""})
    modele["blocs"] = _entete_titre_pied("Bilan") + [
        _infos("informations", [("periode", "Période"),
                                ("service", "Service"),
                                ("redige_par", "Rédigé par")]),
        _tableau("resume", "resume", [
            ("termine", "Terminé", 14, "centre", "nombre"),
            ("en_cours", "En cours", 14, "centre", "nombre"),
            ("bloque", "Bloqué", 14, "centre", "nombre"),
            ("decision", "Décision attendue", 58)]),
        _tableau("chiffres", "chiffres", [
            ("libelle", "Chiffres", 62), ("valeur", "Valeur", 38)]),
        _tableau("blocages", "blocages", [
            ("point", "Point bloqué", 40), ("besoin", "Ce qu'il faut", 38),
            ("qui", "Qui", 22)], options={"cacher_si_vide": True}),
        _bloc("decisions", "liste", titre="Décisions attendues",
              source="decisions", options={"cacher_si_vide": True}),
        _bloc("pied", "pied"),
    ]
    responsable = reglages["responsable"]
    prepare = {
        "valeurs": {
            "sous_titre": libelle.capitalize(),
            "periode": libelle.capitalize(),
            "service": reglages["service"]["nom"],
            "redige_par": responsable["nom"],
        },
        "listes": {"resume": lignes_resume, "chiffres": lignes_chiffres,
                   "blocages": blocages,
                   "decisions": decisions[:5]},
        "calcule": None, "date_doc": fin, "client_nom": "",
    }
    ctx = {"reglages": reglages, "vierge": False, "exemple": False,
           "numero": None, "titre_doc": "Bilan"}
    dossier = os.path.join(dossier_suivi(), "exports")
    os.makedirs(dossier, exist_ok=True)
    nom = "Bilan-" + re.sub(r"[^A-Za-z0-9]+", "-",
                            f"{debut.isoformat()}-{fin.isoformat()}")
    chemin_word = os.path.join(dossier, nom + ".docx")
    chemin_pdf = os.path.join(dossier, nom + ".pdf")
    existants = [c for c in (chemin_word, chemin_pdf)
                 if os.path.exists(c)]
    if existants and not brut.get("confirme"):
        return {"existe": True,
                "fichiers": [os.path.basename(c) for c in existants],
                "resume": resume, "periode": libelle,
                "avertissements": avertissements}
    # Une page A4 : même réduction progressive que les documents.
    compactage, pdf_octets, pdf_erreur = 0, None, None
    try:
        compactage, pdf_octets = _pdf_une_page(
            modele, prepare, ctx, reglages, dossier)
    except Erreur as e:
        pdf_erreur = str(e)
    _ecrire_atomique(chemin_word,
                     generer_docx(modele, prepare, ctx, compactage))
    if pdf_octets:
        _ecrire_atomique(chemin_pdf, pdf_octets)
    else:
        chemin_pdf = None
    html_apercu = generer_html(modele, prepare, ctx, inclure_pied=True,
                               compactage=compactage)
    carte = {"type": "document", "titre": f"Bilan — {libelle}",
             "pdf": chemin_pdf or "", "word": chemin_word,
             "excel": "", "dossier": dossier}
    resultat = {
        "periode": libelle, "debut": debut.isoformat(),
        "fin": fin.isoformat(), "resume": resume,
        "comparaison": comparaison,
        "points_bloques": len(bloquants), "decisions": decisions[:5],
        "chemin_word": chemin_word, "chemin_pdf": chemin_pdf,
        "dossier": dossier, "html": html_apercu,
        "carte": ":::carte " + json.dumps(carte, ensure_ascii=False)
                 + " :::",
        "avertissements": avertissements,
    }
    if pdf_erreur:
        resultat["note"] = pdf_erreur + " Le Word est créé."
    return resultat


def _lignes_depuis_classeur(feuilles):
    """Import : mêmes colonnes que l'export (en-têtes reconnus sans
    accents ni casse). Rend {genre: [lignes]}, erreurs par ligne."""
    resultat = {genre: [] for genre in SUIVI_CHAMPS}
    erreurs = []
    noms_feuilles = {"travaux": "travaux", "formations": "formations",
                     "certifications": "certifications"}
    for feuille in feuilles:
        genre = noms_feuilles.get(_cle_registre(feuille["nom"]))
        if not genre or not feuille["lignes"]:
            continue
        entetes = [_cle_registre(c) for c in feuille["lignes"][0]]
        attendues = [_cle_registre(lib) for lib in SUIVI_LIBELLES[genre]]
        positions = []
        for attendue in attendues:
            positions.append(entetes.index(attendue)
                             if attendue in entetes else None)
        if positions[0] is None and all(p is None for p in positions):
            erreurs.append(f"Feuille {feuille['nom']} : colonnes inconnues")
            continue
        for numero, rangee in enumerate(feuille["lignes"][1:], 2):
            if all(v in (None, "") for v in rangee):
                continue
            brut = {}
            for cle, position in zip(SUIVI_CHAMPS[genre], positions):
                valeur = rangee[position] if position is not None \
                    and position < len(rangee) else ""
                if isinstance(valeur, datetime.date):
                    valeur = valeur.isoformat()
                brut[cle] = valeur
            try:
                resultat[genre].append(_valider_ligne_suivi(genre, brut))
            except Erreur as e:
                erreurs.append(f"{feuille['nom']} ligne {numero} : {e}")
    return resultat, erreurs


def suivi_importer_apercu(chemin):
    """Aperçu avant d'accepter : rien n'est écrit."""
    if ".." in re.split(r"[\\/]", str(chemin or "")):
        raise Erreur("chemin refusé (..)")
    try:
        with open(chemin, "rb") as f:
            octets = f.read(tableur_xlsx.TAILLE_MAX + 1)
    except OSError:
        raise Erreur("fichier Excel introuvable")
    try:
        feuilles = tableur_xlsx.lire_classeur(octets)
    except tableur_xlsx.ErreurXlsx as e:
        raise Erreur(str(e))
    lignes, erreurs = _lignes_depuis_classeur(feuilles)
    return {"lignes": lignes, "erreurs": erreurs,
            "comptes": {g: len(l) for g, l in lignes.items()}}


def suivi_importer_accepter(brut):
    """Fusionne les lignes importées (pas de doublon : même date, client
    et travail / même formation / même certification = mise à jour)."""
    if not isinstance(brut, dict) or not isinstance(brut.get("lignes"), dict):
        raise Erreur("import du suivi : lignes attendues")
    ajoutees = mises_a_jour = 0
    with _VerrouFichier(_chemin_suivi()):
        magasin, _ = _lire_suivi()
        cles_doublon = {
            "travaux": lambda l: (_texte(l.get("date")),
                                  _cle_registre(l.get("client")),
                                  _cle_registre(l.get("travail"))),
            "formations": lambda l: (_texte(l.get("date")),
                                     _cle_registre(l.get("formation"))),
            "certifications": lambda l: (_cle_registre(l.get("nom")),
                                         _texte(l.get("date_obtenue"))),
        }
        for genre in SUIVI_CHAMPS:
            index = {cles_doublon[genre](l): i
                     for i, l in enumerate(magasin[genre])}
            for brut_ligne in brut["lignes"].get(genre) or []:
                ligne = _valider_ligne_suivi(genre, brut_ligne)
                cle = cles_doublon[genre](ligne)
                if cle in index:
                    ancienne = magasin[genre][index[cle]]
                    ligne["id"] = ancienne.get("id") or ligne["id"]
                    # Colonne absente ou vide : l'ancienne valeur reste.
                    for champ in SUIVI_CHAMPS[genre]:
                        if ligne[champ] == "":
                            ligne[champ] = ancienne.get(champ, "")
                    ligne["par_sam"] = bool(ancienne.get("par_sam"))
                    ligne["source_document"] = \
                        ancienne.get("source_document") or ""
                    magasin[genre][index[cle]] = ligne
                    mises_a_jour += 1
                else:
                    index[cle] = len(magasin[genre])
                    magasin[genre].append(ligne)
                    ajoutees += 1
        _ecrire_suivi(magasin)
    return {"ajoutees": ajoutees, "mises_a_jour": mises_a_jour}
