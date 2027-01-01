"""Lot 19-44 : le Python gardé en mémoire répond comme la ligne de commande."""
import json
import os
import subprocess
import sys

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")


def _service(dossier, demandes):
    env = {**os.environ, "MAREXGEN_APP": str(dossier), "PYTHONIOENCODING": "utf-8"}
    env.pop("MAREXGEN_CLE_APPLI", None)
    res = subprocess.run([sys.executable, os.path.join(SRC, "service_rapide.py")],
                         input="".join(json.dumps(d) + "\n" for d in demandes).encode(),
                         capture_output=True, env=env, timeout=60)
    lignes = [json.loads(x) for x in res.stdout.splitlines()]
    assert res.returncode == 0 and lignes[0] == {"pret": True}
    return lignes[1:]


def test_memes_reponses_que_la_ligne_de_commande(tmp_path):
    demandes = [("documents", ["liste"], ""), ("documents", ["types"], ""),
                ("documents", ["formulaire", "devis"], ""), ("agenda", ["lister"], "{}"),
                ("notes", ["lister"], "{}"), ("prix", ["fournisseurs-lire"], ""),
                ("tableur_service", ["liste"], "{}"), ("documents", ["inconnue"], "")]
    reponses = _service(tmp_path, [{"module": m, "args": a, "entree": e} for m, a, e in demandes])
    for (module, args, entree), rep in zip(demandes, reponses, strict=True):
        seul = subprocess.run([sys.executable, os.path.join(SRC, f"{module}.py"), *args],
                              input=entree.encode(), capture_output=True, timeout=60,
                              env={**os.environ, "MAREXGEN_APP": str(tmp_path),
                                   "PYTHONIOENCODING": "utf-8"})
        assert rep["code"] == seul.returncode, (module, args)
        attendu = seul.stdout.decode("utf-8").strip()
        assert (json.loads(rep["sortie"]) if attendu else rep["sortie"]) == \
            (json.loads(attendu) if attendu else "")


def test_la_cle_ne_reste_pas_et_une_panne_n_arrete_rien(monkeypatch):
    sys.path.insert(0, SRC)
    import service_rapide
    vues = []

    class Faux:
        @staticmethod
        def main(_args):
            vues.append((os.environ.get("MAREXGEN_CLE_APPLI"),
                         os.popen("echo $MAREXGEN_CLE_APPLI").read().strip()))
            raise SystemExit(3)

    monkeypatch.delenv("MAREXGEN_CLE_APPLI", raising=False)
    monkeypatch.setattr(service_rapide.importlib, "import_module", lambda _n: Faux)
    rep = service_rapide.executer({"module": "notes", "args": [], "env": {"MAREXGEN_CLE_APPLI": "secret"}})
    assert rep == {"code": 3, "sortie": ""}
    assert vues[0][0] == "secret"
    if os.name != "nt":
        assert vues[0][1] == ""     # invisible hors de Python
    assert "MAREXGEN_CLE_APPLI" not in os.environ
    assert service_rapide.executer({"module": "os", "args": []})["code"] == 2
