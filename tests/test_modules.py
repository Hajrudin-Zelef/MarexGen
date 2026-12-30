"""Lot 19-6 : modules au choix, côté pont.

Liste unique (modules.json racine), choix persistés lus seulement,
consignes retirées quand un module est éteint, protections inchangées,
résumé du matin arrêté sans Agenda, Chromium absent jamais cité.
"""

import hashlib
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import bridge
import modules
from bridge_browse import consignes_browse

IDS = ["documents", "agenda", "actualites", "monpc", "chromium"]


def ecrire_choix(monkeypatch, tmp_path, reglages, profil="personnaliser"):
    """PC installé : MAREXGEN_DATA posé, choix dans LOCALAPPDATA."""
    monkeypatch.setenv("MAREXGEN_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    dossier = tmp_path / "local" / "MarexGen"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "choix-installation.json").write_text(json.dumps({
        "version": 1, "profil": profil, "modules": reglages,
        "applis": [], "applis_a_installer": [], "dossier": "",
    }), encoding="utf-8")


def pont_minimal(tmp_path):
    """Pont sans boucle : juste de quoi produire les consignes."""
    pont = object.__new__(bridge.Pont)
    pont.parametres = {}
    pont.godmode_actif = False
    pont.tour_resume = False
    pont.authentifie = True
    pont.taches = SimpleNamespace(chemin=str(tmp_path / "taches.json"))
    pont.dossier_app = str(tmp_path)
    pont.corpus_nb = 0
    pont.corpus_sous_dossiers = []
    pont.corpus_base = str(tmp_path / "corpus.db")
    pont.cles_moteurs = {}
    # Relevé système présent : la consigne Mon PC existe en Complet.
    systeme = tmp_path / "systeme"
    systeme.mkdir(exist_ok=True)
    (systeme / "instantane.json").write_text("{}", encoding="utf-8")
    return pont


def texte_consignes(pont):
    return "\n".join(pont.consignes_app())


# ── liste unique ─────────────────────────────────────────────────────

def test_liste_unique_cinq_modules():
    liste = modules.liste()
    assert [m["id"] for m in liste] == IDS
    for m in liste:
        assert m["nom"] and m["phrase"] and m["contient"]
        assert isinstance(m["place"], int)
    assert liste[0]["phrase"] == "Devis, fiches, rapports, tableaux et prix"
    assert liste[-1]["place"] > 0          # Chromium se télécharge


# ── choix : absent, dev, rapide, partiel ─────────────────────────────

def test_sans_choix_tout_allume(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_DATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "vide"))
    assert modules.etat() == {i: True for i in IDS}


def test_dev_tout_allume_meme_avec_choix_rapide(monkeypatch, tmp_path):
    ecrire_choix(monkeypatch, tmp_path, {i: False for i in IDS}, "rapide")
    monkeypatch.delenv("MAREXGEN_DATA")    # dossier de développement
    assert modules.en_dev()
    assert modules.etat() == {i: True for i in IDS}
    assert modules.chromium_present()      # aucun fichier touché en dev


def test_choix_rapide_tout_eteint(monkeypatch, tmp_path):
    ecrire_choix(monkeypatch, tmp_path, {i: False for i in IDS}, "rapide")
    assert modules.etat() == {i: False for i in IDS}


def test_module_absent_du_choix_reste_allume(monkeypatch, tmp_path):
    ecrire_choix(monkeypatch, tmp_path, {"documents": False})
    etat = modules.etat()
    assert etat["documents"] is False
    assert all(etat[i] for i in IDS if i != "documents")


def test_choix_illisible_tout_allume(monkeypatch, tmp_path):
    ecrire_choix(monkeypatch, tmp_path, {})
    chemin = tmp_path / "local" / "MarexGen" / "choix-installation.json"
    chemin.write_text("{pas du json", encoding="utf-8")
    assert modules.etat() == {i: True for i in IDS}


def test_chromium_present_ou_absent(monkeypatch, tmp_path):
    ecrire_choix(monkeypatch, tmp_path, {})
    navigateurs = tmp_path / "ms-playwright"
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(navigateurs))
    assert not modules.chromium_present()
    assert not modules.chromium_utilisable()
    (navigateurs / "chromium-1148").mkdir(parents=True)
    assert not modules.chromium_present()       # téléchargement coupé
    (navigateurs / "chromium-1148" / "INSTALLATION_COMPLETE").touch()
    assert modules.chromium_present()
    assert modules.chromium_utilisable()
    ecrire_choix(monkeypatch, tmp_path, {"chromium": False})
    assert modules.chromium_present()
    assert not modules.chromium_utilisable()   # éteint : pas cité


# ── consignes ────────────────────────────────────────────────────────

def test_consignes_complet_contient_les_modules(monkeypatch, tmp_path):
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    texte = texte_consignes(pont_minimal(tmp_path))
    for marqueur in ("DOCUMENTS PRO", "PRIX FOURNISSEURS", "TABLEUR",
                     "AGENDA (Agenda", "RAPPELS (Agenda",
                     "LIENS DU JOUR", "ÉTAT DU PC", "TÂCHES :"):
        assert marqueur in texte, marqueur


def test_consignes_rapide_retire_les_modules(monkeypatch, tmp_path):
    ecrire_choix(monkeypatch, tmp_path, {i: False for i in IDS}, "rapide")
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "rien"))
    texte = texte_consignes(pont_minimal(tmp_path))
    for marqueur in ("DOCUMENTS PRO", "PRIX FOURNISSEURS", "TABLEUR",
                     "AGENDA (Agenda", "RAPPELS (Agenda", "LIENS DU JOUR",
                     "ÉTAT DU PC", "TÂCHES :", "navigateur.py",
                     "RAPPORT DE LA SEMAINE"):
        assert marqueur not in texte, marqueur
    # Une phrase + bouton Allumer par module éteint, devis compris.
    assert "Le module Documents est éteint." in texte
    assert '"type": "module-eteint", "module": "documents"' in texte
    assert "faux devis" in texte
    # Les protections ne dépendent d'aucun module.
    for marqueur in ("CONTENU INTERDIT", "VIE PRIVÉE ET LOI",
                     "ACTION SENSIBLE", "SÉCURITÉ"):
        assert marqueur in texte, marqueur


def test_consignes_rapide_plus_courtes_que_complet(monkeypatch, tmp_path):
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    complet = texte_consignes(pont_minimal(tmp_path))
    ecrire_choix(monkeypatch, tmp_path, {i: False for i in IDS}, "rapide")
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "rien"))
    rapide = texte_consignes(pont_minimal(tmp_path))
    assert len(rapide) < len(complet) - 5000


def test_documents_eteint_seul_agenda_reste(monkeypatch, tmp_path):
    ecrire_choix(monkeypatch, tmp_path, {"documents": False})
    texte = texte_consignes(pont_minimal(tmp_path))
    assert "DOCUMENTS PRO" not in texte
    assert "RAPPORT DE LA SEMAINE" not in texte   # rapport = Documents
    assert "AGENDA (Agenda" in texte
    assert "Le module Documents est éteint." in texte


def test_sans_chromium_browse_edge_ou_carte():
    lignes = consignes_browse(navigateur="edge", chromium=False,
                              browse={"installe": False})
    texte = "\n".join(lignes)
    assert "channel='msedge'" in texte
    assert "navigateur.py" not in texte
    lignes = consignes_browse(navigateur="", chromium=False,
                              browse={"installe": False})
    texte = "\n".join(lignes)
    assert "navigateur.py" not in texte
    assert '"module":"chromium"' in texte


# ── fond du pont ─────────────────────────────────────────────────────

def test_resume_matin_arrete_sans_agenda(monkeypatch, tmp_path):
    ecrire_choix(monkeypatch, tmp_path, {"agenda": False})
    pont = pont_minimal(tmp_path)
    assert pont.verifier_resume_matin(force=True) is False


def test_commandes_modules_eteints_refusees(monkeypatch, tmp_path):
    ecrire_choix(monkeypatch, tmp_path,
                 {"agenda": False, "actualites": False})
    pont = pont_minimal(tmp_path)
    reponses = []
    pont.repondre = lambda commande, nom="ok", **champs: reponses.append(
        (nom, champs))
    pont.commande_rappels({"name": "rappel_ajouter"})
    pont.commande_traduire({"texte": "hello"})
    assert [r[0] for r in reponses] == ["erreur", "erreur"]
    assert "Agenda est éteint" in reponses[0][1]["message"]
    assert "Actualités est éteint" in reponses[1][1]["message"]


def test_donnees_identiques_eteint_rallume(monkeypatch, tmp_path):
    donnees = tmp_path / "data"
    (donnees / "agenda").mkdir(parents=True)
    (donnees / "agenda" / "agenda.json").write_text(
        '{"elements": [{"titre": "Rendez-vous"}]}', encoding="utf-8")
    (donnees / "documents.json").write_text('{"devis": [1]}',
                                           encoding="utf-8")

    def empreintes():
        return {str(p.relative_to(donnees)):
                hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(donnees.rglob("*")) if p.is_file()}

    avant = empreintes()
    ecrire_choix(monkeypatch, tmp_path, {i: False for i in IDS}, "rapide")
    assert modules.etat() == {i: False for i in IDS}
    ecrire_choix(monkeypatch, tmp_path, {i: True for i in IDS}, "complet")
    assert modules.etat() == {i: True for i in IDS}
    assert empreintes() == avant
    assert os.path.isdir(donnees)


def test_choix_installation_protege_pour_sam():
    # Lot 19-6 : ni lecture ni écriture pour SAM, Godmode compris,
    # comme licence.json (motifs durs + verdict d'autorisation).
    from bridge_securite import code_touche_fichier_protege
    from bridge_autorisations import analyser_bloc
    for code in (
        "open(r'C:\\Users\\x\\AppData\\Local\\MarexGen\\"
        "choix-installation.json').read()",
        "json.dump({'modules': {}}, open('choix_installation.json', 'w'))",
        "print(open('applis_a_installer').read())",
    ):
        assert code_touche_fichier_protege(code), code
        effets = analyser_bloc(code, "python")
        assert any(e.get("genre") == "protege" for e in effets), code
