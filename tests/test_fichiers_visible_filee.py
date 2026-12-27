"""Lot 18-3 B : mode Visible (fichier ouvert) et conversion Filee.

Tests du brief 1 à 8 : faux Office (chemin exact, deux même nom, aucun,
occupé), document changé entre carte et clic, Arrêter puis Annuler
(Excel valeur/formule/format), script Visible sans Quit/Close/création,
sauvegarde impossible, accord absent/utilisé/autre même en Godmode,
Filee absent/erreur/délai/sortie vide/nom piégé, carte et masquer.
Aucun nom réel.
"""

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))
sys.path.insert(0, str(RACINE / "tests"))

import fichiers_office as fo  # noqa: E402


@pytest.fixture()
def donnees(tmp_path, monkeypatch):
    dossier = tmp_path / "data"
    dossier.mkdir()
    monkeypatch.setenv("MAREXGEN_APP", str(dossier))
    monkeypatch.delenv("MAREXGEN_CLE_APPLI", raising=False)
    monkeypatch.setattr(fo, "_executeur_visible", None)
    monkeypatch.setattr(fo, "_executeur_filee", None)
    return dossier


def accorder(donnees, proposition):
    dossier = donnees / "documents"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / f"accord-modification-{proposition['proposition']}.json") \
        .write_text(json.dumps({"hash": proposition["hash"]}),
                    encoding="utf-8")


def contenu_word(texte="Contrat 2026"):
    return {"paragraphes": [{"texte": texte, "niveau": 1},
                            {"texte": "Signé en 2026.", "niveau": 0}],
            "tableaux": [[["Article", "Prix"], ["Prestation", "100"]]],
            "texte": texte + "\nSigné en 2026."}


def contenu_excel():
    return {"feuilles": [{
        "nom": "Ventes", "visible": True, "protegee": False,
        "cellules": [
            {"ref": "A1", "genre": "texte", "valeur": "Année 2026",
             "formule": "", "format": "General", "gras": True,
             "italique": False, "couleur": None, "fond": None,
             "motif": None, "taille": 11},
            {"ref": "B2", "genre": "nombre", "valeur": "2026",
             "formule": "", "format": "0", "gras": False,
             "italique": False, "couleur": None, "fond": None,
             "motif": None, "taille": 11},
            {"ref": "B3", "genre": "date", "valeur": "46023",
             "formule": "", "format": "dd/mm/yyyy", "gras": False,
             "italique": False, "couleur": None, "fond": None,
             "motif": None, "taille": 11},
            {"ref": "B4", "genre": "formule", "valeur": "100",
             "formule": "=SUM(B2:B2)", "format": "General",
             "gras": False, "italique": False, "couleur": None,
             "fond": None, "motif": None, "taille": 11},
        ]}]}


class FauxOffice:
    """Faux Office : documents ouverts par chemin complet exact."""

    def __init__(self, documents=None, etat=None, faits=None,
                 sauvegarde_echec=False):
        self.documents = documents or {}      # chemin -> contenu
        self.etat = etat                      # état forcé (occupe…)
        self.faits = faits                    # arrêt simulé
        self.sauvegarde_echec = sauvegarde_echec
        self.appels = []
        self.enregistrements = 0

    def __call__(self, demande):
        self.appels.append(demande)
        if self.etat:
            return {"etat": self.etat}
        chemin = demande["chemin"]
        if chemin not in self.documents:
            return {"etat": "introuvable"}
        if demande["operation"] == "lire":
            return {"etat": "trouve", "chemin_office": chemin,
                    "lecture_seule": False, "protege": False,
                    "enregistre": False,
                    "contenu": self.documents[chemin]}
        if demande["operation"] == "enregistrer":
            self.enregistrements += 1
            return {"etat": "fait"}
        if demande.get("sauvegarde") and self.sauvegarde_echec:
            return {"etat": "sauvegarde_echec"}
        if demande.get("sauvegarde"):
            Path(demande["sauvegarde"]).write_bytes(b"sauvegarde")
        total = len(demande["etapes"])
        faits = total if self.faits is None else min(self.faits, total)
        return {"etat": "fait" if faits == total else "arrete",
                "faits": faits, "total": total}


def fichier_ouvert(tmp_path, nom="contrat.docx", octets=b"disque"):
    fichier = tmp_path / nom
    fichier.write_bytes(octets)
    (tmp_path / ("~$" + nom)).write_bytes(b"verrou")
    return fichier


# ── 1. Faux Office : chemin, deux même nom, aucun, occupé ───────────────────
def test_visible_chemin_exact_deux_meme_nom(tmp_path, donnees, monkeypatch):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    fichier_a = fichier_ouvert(a)
    fichier_b = fichier_ouvert(b)
    faux = FauxOffice({str(fichier_a): contenu_word("Contrat A 2026"),
                       str(fichier_b): contenu_word("Contrat B 2026")})
    monkeypatch.setattr(fo, "_executeur_visible", faux)
    proposition = fo.proposer({
        "fichier": str(fichier_b), "mode": "visible",
        "actions": [{"type": "remplacer_texte", "avant": "2026",
                     "apres": "2027"}]})
    assert proposition["mode"] == "visible"
    assert "Ton fichier ouvert sera modifié directement." \
        in proposition["note"]
    assert proposition["total"] == 2      # lu à l'écran, pas le disque
    assert all(appel["chemin"] == str(fichier_b) for appel in faux.appels)


def test_visible_aucun_montre_moi_carte_ouvrir(tmp_path, donnees,
                                               monkeypatch):
    fichier = tmp_path / "contrat.docx"
    fichier.write_bytes(b"disque")
    monkeypatch.setattr(fo, "_executeur_visible",
                        FauxOffice(etat="absent"))
    rendu = fo.proposer({
        "fichier": str(fichier), "montre_moi": True,
        "actions": [{"type": "remplacer_texte", "avant": "2026",
                     "apres": "2027"}]})
    assert rendu["ouvrir"] is True
    assert '"ouvrir-fichier"' in rendu["carte"]


def test_visible_occupe_un_reessai_puis_copie(tmp_path, donnees,
                                              monkeypatch):
    fichier = fichier_ouvert(tmp_path)
    faux = FauxOffice(etat="occupe")
    monkeypatch.setattr(fo, "_executeur_visible", faux)
    # Copie impossible ici (fichier pas un vrai docx) : la raison Visible
    # doit être dans le message ou la note, et un seul réessai auto.
    with pytest.raises(fo.Erreur):
        fo.proposer({"fichier": str(fichier), "mode": "visible",
                     "actions": [{"type": "remplacer_texte",
                                  "avant": "2026", "apres": "2027"}]})
    assert len(faux.appels) == 2          # essai + un réessai au plus


def test_visible_demander_choix_copie(tmp_path, donnees, monkeypatch):
    from test_fichiers_office import docx_bytes
    fichier = fichier_ouvert(tmp_path, octets=docx_bytes())
    monkeypatch.setattr(fo, "_executeur_visible",
                        FauxOffice({str(fichier): contenu_word()}))
    proposition = fo.proposer({
        "fichier": str(fichier),
        "actions": [{"type": "remplacer_texte", "avant": "2026",
                     "apres": "2027"}]})
    assert proposition["mode"] == "visible"
    assert proposition["choix_copie"]["proposition"]
    garde = json.loads((donnees / "documents" / "propositions-fichiers"
                        / f"{proposition['proposition']}.json")
                       .read_text(encoding="utf-8"))
    assert garde["carte"]["choix_copie"]["hash"]


def test_visible_action_hors_liste_copie(tmp_path, donnees, monkeypatch):
    from test_fichiers_office import docx_bytes
    fichier = fichier_ouvert(tmp_path, octets=docx_bytes())
    monkeypatch.setattr(fo, "_executeur_visible",
                        FauxOffice({str(fichier): contenu_word()}))
    proposition = fo.proposer({
        "fichier": str(fichier), "mode": "visible",
        "actions": [{"type": "entete", "texte": "En-tête"}]})
    assert "en copie" in proposition["note"]


# ── 2. Changé entre carte et clic : refus, nouvelle proposition ─────────────
def test_visible_change_entre_carte_et_clic(tmp_path, donnees, monkeypatch):
    fichier = fichier_ouvert(tmp_path)
    faux = FauxOffice({str(fichier): contenu_word()})
    monkeypatch.setattr(fo, "_executeur_visible", faux)
    demande = {"fichier": str(fichier), "mode": "visible",
               "actions": [{"type": "remplacer_texte", "avant": "2026",
                            "apres": "2027"}]}
    proposition = fo.proposer(demande)
    accorder(donnees, proposition)
    faux.documents[str(fichier)] = contenu_word("Contrat 2026 revu")
    rendu = fo.modifier({"proposition": proposition["proposition"]})
    assert rendu["refus"] is True
    assert rendu["carte"] and rendu["proposition"] \
        != proposition["proposition"]
    assert not [a for a in faux.appels if a["operation"] == "modifier"]


# ── 3. Arrêter puis Annuler ; Excel valeur/formule/format ───────────────────
def test_excel_plan_nombre_date_exact_formule_intacte():
    etapes, changements = fo._plan_excel(contenu_excel(), [
        {"type": "remplacer_texte", "avant": "2026", "apres": "2027"}])
    refs = [e["cellule"] for e in etapes]
    assert refs == ["A1", "B2"]           # date et formule non touchées
    assert len(changements) == 2
    etapes, _ = fo._plan_excel(contenu_excel(), [
        {"type": "remplacer_texte", "avant": "46023", "apres": "46388"}])
    assert [e["cellule"] for e in etapes] == ["B3"]   # date exacte seule
    etapes, _ = fo._plan_excel(contenu_excel(), [
        {"type": "remplacer_texte", "avant": "202", "apres": "203"}])
    assert [e["cellule"] for e in etapes] == ["A1"]   # nombre partiel non


def test_visible_arreter_puis_annuler_excel(tmp_path, donnees, monkeypatch):
    fichier = fichier_ouvert(tmp_path, nom="ventes.xlsx")
    faux = FauxOffice({str(fichier): contenu_excel()}, faits=1)
    monkeypatch.setattr(fo, "_executeur_visible", faux)
    proposition = fo.proposer({
        "fichier": str(fichier), "mode": "visible",
        "actions": [
            {"type": "modifier_cellule", "feuille": "Ventes",
             "cellule": "B4", "formule": "=SUM(B2:B3)"},
            {"type": "mise_en_forme", "feuille": "Ventes",
             "cellule": "A1", "gras": False, "fond": "FFE699"}]})
    assert "Ctrl+Z" in proposition["note"]
    accorder(donnees, proposition)
    rendu = fo.modifier({"proposition": proposition["proposition"]})
    assert rendu["changements"] == 1 and rendu["total"] == 2
    assert "Arrêté : 1" in rendu["phrase"]
    assert faux.enregistrements == 0      # jamais enregistré sans clic
    # Annuler : clic appli seulement (clé Go simulée).
    with pytest.raises(fo.Erreur, match="depuis l'appli"):
        fo._action_visible({"proposition": proposition["proposition"]},
                           "annuler")
    dossier_cle = donnees / "documents" / "signature-cachet"
    dossier_cle.mkdir(parents=True)
    (dossier_cle / "appli.sha256").write_text(
        hashlib.sha256(b"cle-test").hexdigest(), encoding="ascii")
    monkeypatch.setenv("MAREXGEN_CLE_APPLI", "cle-test")
    faux.faits = None
    # L'écran reflète notre changement fait (B4), sinon zone changée.
    contenu = contenu_excel()
    contenu["feuilles"][0]["cellules"][3]["formule"] = "=SUM(B2:B3)"
    faux.documents[str(fichier)] = contenu
    rendu = fo._action_visible(
        {"proposition": proposition["proposition"]}, "annuler")
    assert rendu["ok"]
    inverses = [a for a in faux.appels if a["operation"] == "modifier"][-1]
    assert inverses["etapes"][0]["type"] == "excel_restaurer_cellule"
    avant = inverses["etapes"][0]["avant"]
    assert avant["formule"] == "=SUM(B2:B2)"     # formule remise
    assert avant["format"] == "General"          # format remis
    assert avant["valeur"] == "100"              # valeur remise


def test_visible_annuler_refuse_zone_changee(tmp_path, donnees, monkeypatch):
    fichier = fichier_ouvert(tmp_path, nom="ventes.xlsx")
    faux = FauxOffice({str(fichier): contenu_excel()})
    monkeypatch.setattr(fo, "_executeur_visible", faux)
    proposition = fo.proposer({
        "fichier": str(fichier), "mode": "visible",
        "actions": [{"type": "modifier_cellule", "feuille": "Ventes",
                     "cellule": "B2", "valeur": 2027}]})
    accorder(donnees, proposition)
    fo.modifier({"proposition": proposition["proposition"]})
    contenu = contenu_excel()
    contenu["feuilles"][0]["cellules"][1]["valeur"] = "9999"
    faux.documents[str(fichier)] = contenu       # l'utilisateur a retouché
    dossier_cle = donnees / "documents" / "signature-cachet"
    dossier_cle.mkdir(parents=True)
    (dossier_cle / "appli.sha256").write_text(
        hashlib.sha256(b"cle-test").hexdigest(), encoding="ascii")
    monkeypatch.setenv("MAREXGEN_CLE_APPLI", "cle-test")
    with pytest.raises(fo.Erreur, match="même zone"):
        fo._action_visible({"proposition": proposition["proposition"]},
                           "annuler")


# ── 4. Script Visible : ni Quit, ni Close, ni création d'instance ───────────
def test_script_visible_priorite_fenetre_utilisateur():
    script = fo._SCRIPT_VISIBLE
    assert "GetActiveObject" in script
    for interdit in ("Quit", ".Close", "New-Object -ComObject",
                     ".Visible =", "DisplayAlerts", "SaveAs",
                     "AutomationSecurity"):
        assert interdit not in script, interdit
    assert script.isascii()
    assert "UndoRecord" in script and "StartNewUndoEntry" in script
    assert "SaveCopyAs" in script
    # Sauvegarde avant les étapes.
    assert script.index("SaveCopyAs") < script.index("Faire-Etape $app")


# ── 5. Sauvegarde impossible : aucune modification ──────────────────────────
def test_visible_sauvegarde_impossible_excel(tmp_path, donnees, monkeypatch):
    fichier = fichier_ouvert(tmp_path, nom="ventes.xlsx")
    faux = FauxOffice({str(fichier): contenu_excel()},
                      sauvegarde_echec=True)
    monkeypatch.setattr(fo, "_executeur_visible", faux)
    proposition = fo.proposer({
        "fichier": str(fichier), "mode": "visible",
        "actions": [{"type": "modifier_cellule", "cellule": "B2",
                     "valeur": 2027}]})
    accorder(donnees, proposition)
    with pytest.raises(fo.Erreur, match="sauvegarde impossible"):
        fo.modifier({"proposition": proposition["proposition"]})


def test_visible_sauvegarde_word_disque_et_texte_ecran(tmp_path, donnees,
                                                       monkeypatch):
    fichier = fichier_ouvert(tmp_path, octets=b"docx-disque")
    faux = FauxOffice({str(fichier): contenu_word()})
    monkeypatch.setattr(fo, "_executeur_visible", faux)
    proposition = fo.proposer({
        "fichier": str(fichier), "mode": "visible",
        "actions": [{"type": "remplacer_texte", "avant": "2026",
                     "apres": "2027"}]})
    accorder(donnees, proposition)
    rendu = fo.modifier({"proposition": proposition["proposition"]})
    sauvegarde = Path(rendu["sauvegarde"])
    assert sauvegarde.parent == donnees / "sauvegardes"
    assert sauvegarde.read_bytes() == b"docx-disque"
    texte = Path(str(sauvegarde) + ".texte-ecran.txt")
    assert "Signé en 2026" in texte.read_text(encoding="utf-8")


# ── 6. Accord absent, utilisé, autre proposition : refus (Godmode compris) ──
def test_visible_accord_obligatoire(tmp_path, donnees, monkeypatch):
    fichier = fichier_ouvert(tmp_path)
    faux = FauxOffice({str(fichier): contenu_word()})
    monkeypatch.setattr(fo, "_executeur_visible", faux)
    demande = {"fichier": str(fichier), "mode": "visible",
               "actions": [{"type": "remplacer_texte", "avant": "2026",
                            "apres": "2027"}]}
    proposition = fo.proposer(demande)
    with pytest.raises(fo.Erreur, match="accord manquant"):
        fo.modifier({"proposition": proposition["proposition"]})
    # Accord d'une autre proposition.
    dossier = donnees / "documents"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / f"accord-modification-{proposition['proposition']}.json") \
        .write_text(json.dumps({"hash": "0" * 64}), encoding="utf-8")
    with pytest.raises(fo.Erreur, match="accord manquant"):
        fo.modifier({"proposition": proposition["proposition"]})
    # Accord valable, consommé une fois : le second essai refuse.
    accorder(donnees, proposition)
    fo.modifier({"proposition": proposition["proposition"]})
    with pytest.raises(fo.Erreur, match="accord manquant"):
        fo.modifier({"proposition": proposition["proposition"]})


# ── 7. Filee ─────────────────────────────────────────────────────────────────
def faux_filee_installe(tmp_path, donnees, monkeypatch, comportement):
    dossier = tmp_path / "filee"
    dossier.mkdir()
    exe = dossier / "filee-cli.exe"
    exe.write_bytes(b"faux")
    (donnees / "parametres.json").write_text(json.dumps({
        "filee_dossier": str(dossier), "filee_confirme": str(exe)}),
        encoding="utf-8")
    monkeypatch.setattr(fo, "_version_filee", lambda e: "filee 1.0")
    monkeypatch.setattr(fo, "_executeur_filee", comportement)
    return exe


def test_filee_absent_lien_officiel(tmp_path, donnees, monkeypatch):
    monkeypatch.setattr(fo, "_trouver_filee", lambda: None)
    etat = fo.filee_etat()
    assert etat["trouve"] is False and "https://filee.sh/cli/" \
        in etat["phrase"]
    fichier = tmp_path / "doc.pdf"
    fichier.write_bytes(b"%PDF")
    with pytest.raises(fo.Erreur, match="absent"):
        fo.convertir({"fichiers": [str(fichier)], "format": "docx"})


def test_filee_non_confirme_refuse(tmp_path, donnees, monkeypatch):
    dossier = tmp_path / "filee"
    dossier.mkdir()
    (dossier / "filee-cli.exe").write_bytes(b"faux")
    (donnees / "parametres.json").write_text(json.dumps(
        {"filee_dossier": str(dossier)}), encoding="utf-8")
    monkeypatch.setattr(fo, "_version_filee", lambda e: "filee 1.0")
    fichier = tmp_path / "doc.pdf"
    fichier.write_bytes(b"%PDF")
    with pytest.raises(fo.Erreur, match="confirme-le"):
        fo.convertir({"fichiers": [str(fichier)], "format": "docx"})


def test_filee_conversion_nom_piege_original_intact(tmp_path, donnees,
                                                    monkeypatch):
    nom = "rapport été & l'annexe.pdf"
    fichier = tmp_path / nom
    fichier.write_bytes(b"%PDF-original")
    avant = fichier.read_bytes()
    appels = []

    def comportement(args, delai):
        appels.append(args)
        sortie = Path(args[args.index("-o") + 1])
        produit = sortie / (Path(nom).stem + ".docx")
        produit.write_bytes(b"docx-converti")
        rapport = {"converted": 1, "skipped": 0, "failed": 0,
                   "files": [{"source": str(fichier), "state": "converted",
                              "outputs": [str(produit)], "error": None}]}
        return 0, json.dumps(rapport), ""

    faux_filee_installe(tmp_path, donnees, monkeypatch, comportement)
    rendu = fo.convertir({"fichiers": [str(fichier)], "format": "docx"})
    assert fichier.read_bytes() == avant
    chemin = Path(rendu["chemins"][0])
    assert chemin.parent == donnees / "fichiers"
    assert chemin.read_bytes() == b"docx-converti"
    assert "mise en page peut changer" in rendu["phrase"]
    args = appels[0]
    assert args[1] == "convert" and "--json" in args
    assert "--move-originals" not in args and "watch" not in args
    assert str(fichier) in args          # argument séparé, sans shell
    # Même nom déjà là : _2.
    rendu2 = fo.convertir({"fichiers": [str(fichier)], "format": "docx"})
    assert Path(rendu2["chemins"][0]).name.endswith("_2.docx")


def test_filee_erreurs_delai_sortie_vide_moteur(tmp_path, donnees,
                                                monkeypatch):
    fichier = tmp_path / "doc.pdf"
    fichier.write_bytes(b"%PDF")

    def code2(args, delai):
        return 2, "", "bad arguments"
    faux_filee_installe(tmp_path, donnees, monkeypatch, code2)
    with pytest.raises(fo.Erreur, match="refuse ces arguments"):
        fo.convertir({"fichiers": [str(fichier)], "format": "docx"})

    def code3(args, delai):
        return 3, json.dumps({"converted": 0, "skipped": 0, "failed": 0,
                              "files": []}), ""
    monkeypatch.setattr(fo, "_executeur_filee", code3)
    with pytest.raises(fo.Erreur, match="rien à convertir"):
        fo.convertir({"fichiers": [str(fichier)], "format": "docx"})

    def sortie_vide(args, delai):
        sortie = Path(args[args.index("-o") + 1])
        produit = sortie / "doc.docx"
        produit.write_bytes(b"")
        return 0, json.dumps({"converted": 1, "skipped": 0, "failed": 0,
                              "files": [{"source": str(fichier),
                                         "state": "converted",
                                         "outputs": [str(produit)],
                                         "error": None}]}), ""
    monkeypatch.setattr(fo, "_executeur_filee", sortie_vide)
    with pytest.raises(fo.Erreur, match="rien produit de valable"):
        fo.convertir({"fichiers": [str(fichier)], "format": "docx"})

    def moteur_manquant(args, delai):
        return 1, json.dumps({"converted": 0, "skipped": 0, "failed": 1,
                              "files": [{"source": str(fichier),
                                         "state": "failed", "outputs": [],
                                         "error": "ffmpeg not found"}]}), ""
    monkeypatch.setattr(fo, "_executeur_filee", moteur_manquant)
    with pytest.raises(fo.Erreur, match="FFmpeg"):
        fo.convertir({"fichiers": [str(fichier)], "format": "mp3"})

    def delai_depasse(args, delai):
        raise fo.Erreur("conversion trop longue, je l'ai arrêtée : ton "
                        "fichier d'origine n'a pas bougé")
    monkeypatch.setattr(fo, "_executeur_filee", delai_depasse)
    with pytest.raises(fo.Erreur, match="trop longue"):
        fo.convertir({"fichiers": [str(fichier)], "format": "docx"})
    assert fichier.read_bytes() == b"%PDF"


def test_filee_plus_de_20_demander(tmp_path, donnees, monkeypatch):
    fichiers = []
    for i in range(21):
        f = tmp_path / f"photo{i}.png"
        f.write_bytes(b"png")
        fichiers.append(str(f))
    rendu = fo.convertir({"fichiers": fichiers, "format": "jpg"})
    assert rendu["demande_confirmation"] is True


# ── 8. Carte et masquer ──────────────────────────────────────────────────────
def test_carte_visible_passe_masquer(tmp_path, donnees, monkeypatch):
    import bridge_securite
    fichier = fichier_ouvert(tmp_path)
    monkeypatch.setattr(fo, "_executeur_visible",
                        FauxOffice({str(fichier): contenu_word()}))
    proposition = fo.proposer({
        "fichier": str(fichier), "mode": "visible",
        "actions": [{"type": "remplacer_texte", "avant": "2026",
                     "apres": "2027"}]})
    carte = proposition["carte"]
    assert bridge_securite.masquer(carte) == carte
    assert proposition["hash"] not in carte
    assert proposition["empreinte"] not in carte


def test_montre_moi_prime_sur_reglage_copie(tmp_path, donnees, monkeypatch):
    fichier = fichier_ouvert(tmp_path)
    (donnees / "parametres.json").write_text(json.dumps(
        {"office_fichier_ouvert": "copie"}), encoding="utf-8")
    monkeypatch.setattr(fo, "_executeur_visible",
                        FauxOffice({str(fichier): contenu_word()}))
    proposition = fo.proposer({
        "fichier": str(fichier), "montre_moi": True,
        "actions": [{"type": "remplacer_texte", "avant": "2026",
                     "apres": "2027"}]})
    assert proposition["mode"] == "visible"


# ── Cas du vrai Windows ─────────────────────────────────────────────────────
def _faux_powershell(monkeypatch, ecrire):
    monkeypatch.setattr(fo.os, "name", "nt")
    appels = []

    def lancer(commande, **kwargs):
        appels.append(commande)
        with open(commande[-1], encoding="utf-8") as f:
            ecrire(json.load(f)["fichier_resultat"])
    monkeypatch.setattr(fo.subprocess, "run", lancer)
    return appels


def test_reponse_avec_marque_utf8_lue(donnees, monkeypatch):
    def ecrire(chemin):
        with open(chemin, "wb") as f:
            f.write(b"\xef\xbb\xbf" + b'{"etat": "fait"}')
    _faux_powershell(monkeypatch, ecrire)
    assert fo._visible_executer({"operation": "lire"})["etat"] == "fait"


def test_reponse_absente_jamais_refaite(donnees, monkeypatch):
    appels = _faux_powershell(monkeypatch, lambda f: None)
    rendu = fo._visible_appeler({"operation": "modifier"})
    assert rendu["etat"] == "muet" and len(appels) == 1


def test_excel_lu_en_bloc_et_valeurs_typees():
    contenu = fo._contenu_excel({"feuilles": [{
        "nom": "V", "visible": True, "protegee": False,
        "donnees": "2\x1f28\x1fnombre\x1f1.5\x1f\x1e"
                   "3\x1f1\x1fformule\x1f3\x1f=AB2*2\x1e"}]})
    assert [c["ref"] for c in contenu["feuilles"][0]["cellules"]] \
        == ["AB2", "A3"]
    etapes, _ = fo._plan_excel(contenu, [{
        "type": "ajouter_lignes", "lignes": [[1.5, "a", "=SOMME(A1:A3)"]]}])
    assert etapes[0]["valeurs"][0] == {"genre": "nombre", "valeur": "1.5"}
    assert etapes[0]["valeurs"][2] == {"formule": "=SUM(A1:A3)"}


def test_word_texte_non_enregistre_modifiable_en_direct(
        tmp_path, donnees, monkeypatch):
    from test_fichiers_office import docx_bytes
    fichier = fichier_ouvert(tmp_path, octets=docx_bytes())
    monkeypatch.setattr(fo, "_executeur_visible", FauxOffice(
        {str(fichier): contenu_word("Tapé à l'instant")}))
    p = fo.proposer({"fichier": str(fichier), "actions": [
        {"type": "remplacer_texte", "avant": "instant", "apres": "x"}]})
    assert p["mode"] == "visible" and "choix_copie" not in p


def test_word_annuler_passe_par_word(tmp_path, donnees, monkeypatch):
    fichier = fichier_ouvert(tmp_path)
    faux = FauxOffice({str(fichier): contenu_word()})

    def office(demande):
        if demande["operation"] == "annuler_word":
            faux.appels.append(demande)
            return {"etat": "fait"}
        return {**faux(demande), "annulation": True}
    monkeypatch.setattr(fo, "_executeur_visible", office)
    p = fo.proposer({"fichier": str(fichier), "mode": "visible", "actions": [
        {"type": "remplacer_texte", "avant": "2026", "apres": "2027"}]})
    accorder(donnees, p)
    fo.modifier({"proposition": p["proposition"]})
    monkeypatch.setattr(fo.suppression, "_preuve_appli", lambda d: True)
    assert fo._action_visible({"proposition": p["proposition"]},
                              "annuler")["ok"]
    assert "Contrat 2026" in faux.appels[-1]["texte_avant"]


def test_filee_photos_en_un_seul_pdf(tmp_path, donnees, monkeypatch):
    import pypdf
    photos = []
    for nom in ("b.jpg", "a.jpg"):
        (tmp_path / nom).write_bytes(b"jpg")
        photos.append(str(tmp_path / nom))

    def comportement(args, delai):
        sorties = []
        for i, source in enumerate(photos):
            w = pypdf.PdfWriter()
            w.add_blank_page(100 + i, 100)
            cible = Path(args[args.index("-o") + 1]) / f"{i}.pdf"
            with open(cible, "wb") as f:
                w.write(f)
            sorties.append({"source": source, "state": "done",
                            "outputs": [str(cible)]})
        return 0, json.dumps({"failed": 0, "files": sorties}, indent=2), ""
    faux_filee_installe(tmp_path, donnees, monkeypatch, comportement)
    rendu = fo.convertir({"fichiers": photos, "format": "pdf",
                          "un_seul": True})
    assert len(rendu["chemins"]) == 1
    pages = pypdf.PdfReader(rendu["chemins"][0]).pages
    assert [int(p.mediabox.width) for p in pages] == [100, 101]


def test_filee_portable_jamais_la_fenetre(tmp_path, donnees):
    dossier = tmp_path / "Filee"
    dossier.mkdir()
    (dossier / "filee.exe").write_bytes(b"fenetre")
    (donnees / "parametres.json").write_text(json.dumps(
        {"filee_dossier": str(dossier)}), encoding="utf-8")
    assert fo._trouver_filee() is None
    (dossier / "filee-cli.exe").write_bytes(b"commande")
    assert fo._trouver_filee() == str(dossier / "filee-cli.exe")
