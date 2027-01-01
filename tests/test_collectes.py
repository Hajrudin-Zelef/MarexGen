"""Lot 19-50 : les collectes de l'utilisateur, cherchées sur ce PC."""
import json
import os
import subprocess
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import bridge_pont_collectes  # noqa: E402
import collectes  # noqa: E402
import web  # noqa: E402

FICHES = {
    "collect-261218-urls/fibre.md": (
        "Single-mode vs multimode fiber",
        "Single-mode fiber has a 9 micron core and is used for long distance links.",
        ("Fibre monomode et multimode", "fibre optique, monomode, multimode",
         "Le guide compare la fibre monomode et la fibre multimode.")),
    "collect-240926-misc/raid.md": (
        "RAID levels", "RAID 6 survives two failed disks, RAID 5 only one disk.",
        ("", "", "")),
    "livraison-261231/recent.md": (
        "DeepSeek news", "DeepSeek released a new model with a larger context window.",
        ("DeepSeek : nouveau modèle", "deepseek", "DeepSeek publie un modèle.")),
}


def ecrire(dossier, chemin, titre, corps, source="https://exemple.org/a"):
    complet = os.path.join(dossier, *chemin.split("/"))
    os.makedirs(os.path.dirname(complet), exist_ok=True)
    with open(complet, "w", encoding="utf-8") as f:
        f.write(f'---\ntitle: "{titre}"\nsource: "{source}"\n---\n\n# {titre}\n\n{corps}\n')


def lister(dossier, chemins):
    with open(os.path.join(dossier, collectes.LISTE), "w", encoding="utf-8") as f:
        for chemin in chemins:
            fr = FICHES.get(chemin, ("", "", ("", "", "")))[2]
            f.write(json.dumps({"chemin": chemin, "titre_fr": fr[0],
                                "mots_cles_fr": fr[1], "resume_fr": fr[2]}) + "\n")


@pytest.fixture
def copie(tmp_path):
    dossier = str(tmp_path / "corpus-nws")
    for chemin, (titre, corps, _) in FICHES.items():
        ecrire(dossier, chemin, titre, corps)
    lister(dossier, FICHES)
    base = str(tmp_path / "collectes.db")
    collectes.actualiser(dossier, base, git=False)
    return dossier, base


def test_question_francaise_trouve_la_fiche_anglaise(copie):
    r = collectes.chercher("quelle différence entre fibre monomode et multimode ?", base=copie[1])
    assert [x["titre"] for x in r] == ["Fibre monomode et multimode"]
    assert "9 micron" in r[0]["extrait"] and r[0]["date"] == "2026-12-18"


def test_chiffres_gardes_et_dates_des_dossiers(copie):
    r = collectes.chercher("RAID 6", base=copie[1])
    assert r[0]["titre"] == "RAID levels" and r[0]["date"] == "2026-09-24"
    assert collectes.termes_de("Claude Opus 5.6") == ["claud", "opus", "5v6"]


def test_politesse_et_sujet_absent_ne_rendent_rien(copie):
    for question in ("bonjour merci", "", "recette du poulet yassa"):
        assert collectes.chercher(question, base=copie[1]) == []


def test_mise_a_jour_changee_retiree_et_liste_hostile(copie):
    dossier, base = copie
    ecrire(dossier, "collect-240926-misc/raid.md", "ZFS pools",
           "A ZFS pool groups several virtual devices together safely.")
    garder = ["collect-240926-misc/raid.md", "livraison-261231/recent.md",
              "../secret.md", "/etc/passwd", "C:/x.md", "_subjects/zfs.md"]
    lister(dossier, garder)
    with open(os.path.join(dossier, collectes.LISTE), "a", encoding="utf-8") as f:
        f.write("{abimee\n")
    bilan = collectes.actualiser(dossier, base, git=False)
    assert (bilan["fiches"], bilan["nouvelles"], bilan["retirees"]) == (2, 1, 1)
    assert collectes.chercher("RAID 6", base=base) == []
    assert collectes.chercher("fibre monomode", base=base) == []
    assert collectes.chercher("ZFS pool", base=base)[0]["titre"] == "ZFS pools"


def test_index_abime_refait(copie):
    dossier, base = copie
    with open(base, "wb") as f:
        f.write(b"pas une base" * 400)
    assert collectes.chercher("fibre", base=base) == []
    assert collectes.statut(base)["prete"] is False
    assert collectes.actualiser(dossier, base, git=False)["fiches"] == 3


def test_git_pull_recupere_et_panne_gardee_lisible(tmp_path):
    def git(*args, cwd):
        subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", *args],
                       cwd=cwd, check=True, capture_output=True)
    serveur = str(tmp_path / "serveur")
    chemins = list(FICHES)
    for chemin in chemins[:1]:
        ecrire(serveur, chemin, *FICHES[chemin][:2])
    lister(serveur, chemins[:1])
    git("init", "-q", cwd=serveur)
    git("add", "-A", cwd=serveur)
    git("commit", "-qm", "a", cwd=serveur)
    dossier, base = str(tmp_path / "copie"), str(tmp_path / "c.db")
    git("clone", "-q", serveur, dossier, cwd=str(tmp_path))
    assert collectes.actualiser(dossier, base)["fiches"] == 1
    ecrire(serveur, chemins[2], *FICHES[chemins[2]][:2])
    lister(serveur, [chemins[0], chemins[2]])
    git("add", "-A", cwd=serveur)
    git("commit", "-qm", "b", cwd=serveur)
    bilan = collectes.actualiser(dossier, base)
    assert (bilan["fiches"], bilan["nouvelles"], bilan["erreur"]) == (2, 1, "")
    os.rename(serveur, serveur + "-parti")
    bilan = collectes.actualiser(dossier, base)
    assert bilan["fiches"] == 2 and "mise à jour impossible" in bilan["erreur"]
    assert collectes.chercher("DeepSeek", base=base)


def test_commande_corpus_pc_puis_serveur(copie, monkeypatch, capsys):
    monkeypatch.setenv(collectes.VARIABLE, copie[1])
    monkeypatch.delenv("MAREXGEN_NWS_CLE", raising=False)
    monkeypatch.delenv("MAREXGEN_CACHE", raising=False)
    assert web.main(["corpus", "fibre monomode"]) == 0
    sortie = capsys.readouterr().out
    assert "Fibre monomode et multimode (2026-12-18) — exemple.org" in sortie
    assert web.main(["corpus", "poulet yassa"]) == 0
    appels = []
    monkeypatch.setenv("MAREXGEN_NWS_CLE", "cle-de-test")
    monkeypatch.setattr(web, "_requete", lambda *a, **k: appels.append(a[0]) or {"results": []})
    web._chercher_une("corpus", "fibre monomode", 5, False)
    assert appels == []
    web._chercher_une("corpus", "poulet yassa", 5, False)
    assert appels == ["/rag/search"]


class Pont(bridge_pont_collectes.PontCollectes):
    def __init__(self, dossier_app):
        self.dossier_app = dossier_app
        self.parametres = {}
        self.collectes_en_cours = self.auth_en_cours = False
        self.collectes_essai = None
        self.arret_planificateur = threading.Event()
        self.evenements = []
        self.noter_collectes()

    def refus_licence(self, _):
        return ""

    def web_rapide_actif(self):
        return False

    def statut_corpus(self):
        return {"collectes": self.statut_collectes()}

    def emettre(self, e):
        self.evenements.append(e)


def test_pont_prepare_une_fois_par_jour(copie, tmp_path):
    os.remove(copie[1])
    pont = Pont(str(tmp_path))
    assert not pont.corpus_externe_actif()
    assert pont.verifier_collectes() is True
    limite = time.monotonic() + 30
    while pont.collectes_en_cours and time.monotonic() < limite:
        time.sleep(0.05)
    time.sleep(0.2)
    assert pont.corpus_externe_actif()
    assert pont.evenements[-1]["corpus"]["collectes"]["fiches"] == 3
    pont.collectes_essai = None
    assert pont.verifier_collectes() is False       # déjà fait aujourd'hui
    pont.parametres["collectes_actives"] = False
    assert not pont.corpus_externe_actif()


def test_pont_sans_copie_ne_fait_rien(tmp_path):
    pont = Pont(str(tmp_path))
    assert pont.verifier_collectes() is False
    assert pont.statut_collectes() == {"presentes": False}
    assert not os.path.exists(pont.collectes_base())
