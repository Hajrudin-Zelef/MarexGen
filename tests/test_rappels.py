"""Lot 12 : rappels (src/rappels.py)."""

import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

import rappels  # noqa: E402
from rappels import ErreurRappel, Rappels, lire_quand  # noqa: E402


def maintenant():
    return datetime.now().astimezone().replace(microsecond=0)


def test_lire_quand_formats_et_refus():
    m = datetime(2026, 12, 22, 14, 0).astimezone()
    assert lire_quand("2026-12-22 15:00", m).strftime("%Y-%m-%d %H:%M") == "2026-12-22 15:00"
    assert lire_quand("2026-12-23T08:30:15", m).strftime("%d %H:%M:%S") == "23 08:30:15"
    assert lire_quand("15h", m).strftime("%H:%M") == "15:00"
    assert lire_quand("15h30", m).strftime("%H:%M") == "15:30"
    assert lire_quand("16:05", m).strftime("%H:%M") == "16:05"
    for mauvais in ("13:00", "2026-12-22 13:59", "demain", "", "25:00", "2026-02-30 10:00", None):
        with pytest.raises(ErreurRappel):
            lire_quand(mauvais, m)


def test_ajouter_lister_supprimer_et_faits(tmp_path):
    store = Rappels(str(tmp_path))
    plus_tard = maintenant() + timedelta(hours=2)
    r1 = store.ajouter(plus_tard.strftime("%Y-%m-%d %H:%M"), "  Appeler\nAwa  ")
    r2 = store.ajouter(plus_tard - timedelta(hours=1), "Fiche Mediatec")
    liste = store.lister()
    assert [r["texte"] for r in liste] == ["Fiche Mediatec", "Appeler Awa"]
    assert all(r["fait"] is False for r in liste)
    (tmp_path / "rappels-faits.json").write_text(json.dumps([r2["id"]]), encoding="utf-8")
    assert [r["fait"] for r in store.lister()] == [True, False]
    store.supprimer(r1["id"])
    assert [r["id"] for r in store.lister()] == [r2["id"]]
    with pytest.raises(ErreurRappel):
        store.supprimer("inconnu")
    with pytest.raises(ErreurRappel):
        store.ajouter(plus_tard, "   ")


def test_vieux_rappels_repris_sans_perte_et_fichier_abime_mis_de_cote(tmp_path):
    # Lot 18-4 A : les anciens rappels sont repris dans l'agenda sans
    # perte (plus de purge à 7 jours) ; rappels.json abîmé est mis de
    # côté et dit, l'agenda garde ses éléments.
    store = Rappels(str(tmp_path))
    vieux = (maintenant() - timedelta(days=10)).isoformat()
    (tmp_path / "rappels.json").write_text(json.dumps([{"id": "v", "quand": vieux, "texte": "vieux"}]),
                                          encoding="utf-8")
    store.ajouter(maintenant() + timedelta(hours=1), "neuf")
    assert [r["texte"] for r in store.lister()] == ["vieux", "neuf"]
    (tmp_path / "rappels.json").write_text("{abîmé", encoding="utf-8")
    with pytest.raises(ErreurRappel, match="mis de côté"):
        store.lister()
    assert [r["texte"] for r in store.lister()] == ["vieux", "neuf"]
    assert any(n.startswith("rappels.json.illisible-") for n in os.listdir(tmp_path))


def test_ecritures_concurrentes_sans_perte(tmp_path):
    store = Rappels(str(tmp_path))
    base = maintenant() + timedelta(hours=1)
    erreurs = []

    def ajouter(i):
        try:
            Rappels(str(tmp_path)).ajouter(base + timedelta(minutes=i), f"r{i}")
        except Exception as e:      # noqa
            erreurs.append(e)
    fils = [threading.Thread(target=ajouter, args=(i,)) for i in range(20)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert erreurs == []
    assert len(store.lister()) == 20
    assert not (tmp_path / "rappels.json.lock").exists()


def test_verrou_perime_repris(tmp_path):
    verrou = tmp_path / "rappels.json.lock"
    verrou.write_text("999999", encoding="utf-8")
    vieux = os.path.getmtime(verrou) - 60
    os.utime(verrou, (vieux, vieux))
    Rappels(str(tmp_path)).ajouter(maintenant() + timedelta(hours=1), "après un crash")
    assert len(Rappels(str(tmp_path)).lister()) == 1


def test_du_jour(tmp_path):
    store = Rappels(str(tmp_path))
    m = maintenant()
    demain = (m + timedelta(days=1)).replace(hour=9, minute=0)
    store.ajouter(demain, "Réunion Sotaserv")
    store.ajouter(demain + timedelta(days=1), "plus tard")
    assert store.du_jour(demain.replace(hour=6)) == ["09:00 Réunion Sotaserv"]


def test_cli_ajouter_lister(tmp_path):
    script = os.path.join(RACINE, "src", "rappels.py")
    quand = (maintenant() + timedelta(days=1)).strftime("%Y-%m-%d 15:00")
    sortie = subprocess.run([sys.executable, script, "ajouter", quand, "Appeler le client été",
                             "--dossier", str(tmp_path)], capture_output=True, timeout=60)
    assert sortie.returncode == 0, sortie
    assert "Rappel enregistré pour le" in sortie.stdout.decode("utf-8")
    liste = subprocess.run([sys.executable, script, "lister", "--dossier", str(tmp_path)],
                           capture_output=True, timeout=60)
    assert "Appeler le client été" in liste.stdout.decode("utf-8")
    passe = subprocess.run([sys.executable, script, "ajouter", "2000-01-01 10:00", "x",
                            "--dossier", str(tmp_path)], capture_output=True, timeout=60)
    assert passe.returncode == 2 and "déjà passée" in passe.stdout.decode("utf-8")
