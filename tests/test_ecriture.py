"""Lot 19-45 : une seule façon d'écrire, et rien ne reste après l'app."""
import json
import os
import subprocess
import sys
import time

import pytest

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
sys.path.insert(0, SRC)
import ecriture  # noqa: E402


def test_ecrit_remplace_et_cree_le_dossier(tmp_path):
    chemin = tmp_path / "neuf" / "a.json"
    ecriture.ecrire_atomique(chemin, b"un")
    ecriture.ecrire_json(chemin, {"é": 1})
    assert json.loads(chemin.read_text("utf-8")) == {"é": 1}
    assert os.listdir(chemin.parent) == ["a.json"]


def test_fichier_tenu_un_instant_puis_trop_longtemps(tmp_path, monkeypatch):
    chemin = tmp_path / "a.txt"
    chemin.write_text("ancien")
    vrai, refus = os.replace, [2]

    def replace(source, cible):
        if refus[0]:
            refus[0] -= 1
            raise PermissionError(5, "Accès refusé")
        vrai(source, cible)

    monkeypatch.setattr(ecriture.os, "replace", replace)
    monkeypatch.setattr(ecriture, "PAUSE", 0)
    ecriture.ecrire_atomique(chemin, "nouveau")
    assert chemin.read_text() == "nouveau"
    refus[0] = 99
    with pytest.raises(PermissionError):
        ecriture.ecrire_atomique(chemin, "perdu")
    with pytest.raises(TypeError):
        ecriture.ecrire_json(chemin, object())
    assert chemin.read_text() == "nouveau" and os.listdir(tmp_path) == ["a.txt"]


def test_le_python_rapide_s_arrete_avec_l_app_meme_si_stdin_reste_ouvert(tmp_path):
    app = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    service = subprocess.Popen(
        [sys.executable, os.path.join(SRC, "service_rapide.py")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        env={**os.environ, "MAREXGEN_APP": str(tmp_path), "MAREXGEN_PID": str(app.pid)})
    try:
        assert json.loads(service.stdout.readline()) == {"pret": True}
        time.sleep(1.2)
        assert service.poll() is None
        app.kill()
        app.wait(5)
        assert service.wait(5) == 0     # notre bout de stdin est encore ouvert
    finally:
        service.kill()
