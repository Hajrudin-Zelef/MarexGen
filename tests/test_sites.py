"""Lot 14k-ter : src/sites.py (YouTube sans navigateur, sites directs)."""

import json
import os
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import sites  # noqa: E402


def page_youtube(*cartes):
    return "<script>var ytInitialData = " + json.dumps({"contents": {"liste": list(cartes)}}) + ";</script>"


def ancienne(identifiant, titre, chaine="Chaîne", duree="4:05"):
    return {"videoRenderer": {"videoId": identifiant, "title": {"runs": [{"text": titre}]},
                              "ownerText": {"runs": [{"text": chaine}]}, "lengthText": {"simpleText": duree}}}


def nouvelle(identifiant, titre):
    return {"lockupViewModel": {
        "contentId": identifiant, "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
        "contentImage": {"thumbnailViewModel": {"overlays": [{"thumbnailBadgeViewModel": {"text": "3:20"}}]}},
        "metadata": {"lockupMetadataViewModel": {
            "title": {"content": titre},
            "metadata": {"rows": [{"metadataParts": [{"text": {"content": "Artiste"}}]}]}}}}}


def test_adresses_directes():
    assert sites.adresse("YouTube", "premier gaou & co") == \
        "https://www.youtube.com/results?search_query=premier%20gaou%20%26%20co"
    assert sites.adresse("Hugging Face") == "https://huggingface.co/"
    assert sites.adresse("youtube.com", "a") == sites.adresse("youtube", "a")
    assert sites.adresse("claude.ai") == "https://claude.ai/new"
    assert sites.adresse("Google Agenda") == sites.adresse("agenda")
    assert sites.adresse("LDLC", "rtx 5090") == "https://www.ldlc.com/recherche/rtx%205090/"
    assert sites.adresse("https://exemple.com/a?b=1") == "https://exemple.com/a?b=1"
    for alias, cible in sites.ALIAS.items():
        assert cible in sites._PAR_CLE, alias
    for nom, (base, recherche) in sites.SITES.items():
        assert base.startswith("https://"), nom
        assert recherche is None or recherche.count("{q}") == 1, nom


@pytest.mark.parametrize("site,mots", [
    ("file:///C:/a", ""), ("javascript:alert(1)", ""), ("truc", ""), ("claude", "bonjour"),
    ("pornhub.com", ""), ("youtube", "film porno"), ("", "")])
def test_adresses_refusees(site, mots):
    with pytest.raises(sites.Erreur):
        sites.adresse(site, mots)


def test_youtube_lit_les_deux_formats(monkeypatch):
    page = page_youtube(
        {"adSlotRenderer": ancienne("ADADADADADA", "Publicité")},
        ancienne("dQw4w9WgXcQ", "Premier Gaou", "Magic System"),
        nouvelle("abcdefghijk", "Premier Gaou live"),
        ancienne("dQw4w9WgXcQ", "doublon"), ancienne("trop-court", "x"),
        ancienne("zzzzzzzzzzz", "clip porno"))
    demandes = []

    def telecharger(url, delai):
        demandes.append(url)
        if "oembed" in url:
            if "abcdefghijk" in url:
                raise urllib.error.HTTPError(url, 401, "", {}, None)
            return "{}"
        return page
    monkeypatch.setattr(sites, "_telecharger", telecharger)
    assert sites.youtube("premier gaou") == [
        {"id": "dQw4w9WgXcQ", "titre": "Premier Gaou", "chaine": "Magic System", "duree": "4:05", "integrable": True},
        {"id": "abcdefghijk", "titre": "Premier Gaou live", "chaine": "Artiste", "duree": "3:20", "integrable": False}]
    assert len(demandes) == 3


def test_youtube_en_panne(monkeypatch):
    def panne(url, delai):
        raise OSError("réseau")
    monkeypatch.setattr(sites, "_telecharger", panne)
    with pytest.raises(sites.Erreur, match="ne répond pas"):
        sites.youtube("a")
    monkeypatch.setattr(sites, "_telecharger", lambda u, d: "<html>consentement</html>")
    with pytest.raises(sites.Erreur, match="illisible"):
        sites.youtube("a")


def faux_browse(dossier, corps):
    chemin = dossier / "browse"
    chemin.write_text(f"#!{sys.executable}\nimport json, sys, time\n" + corps, encoding="utf-8")
    chemin.chmod(0o755)
    return {**os.environ, "PATH": f"{dossier}{os.pathsep}{os.environ['PATH']}", "PYTHONIOENCODING": "utf-8"}


def lancer(args, env):
    return subprocess.run([sys.executable, str(RACINE / "src" / "sites.py"), *args],
                          capture_output=True, timeout=30, env=env)


@pytest.mark.skipif(os.name == "nt", reason="faux programme POSIX")
def test_ouvrir_borne_et_lit(tmp_path):
    journal = tmp_path / "journal"
    env = faux_browse(tmp_path, f"""
open({str(journal)!r}, "a").write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1] == "navigate":
    print(json.dumps({{"tab": 42, "url": "https://github.com/", "title": "GitHub"}}))
else:
    print("- lien é " * 900)
""")
    r = lancer(["ouvrir", "GitHub", "--lire", "--onglet", "7"], env)
    lignes = r.stdout.decode("utf-8").splitlines()
    assert json.loads(lignes[0]) == {"tab": 42, "url": "https://github.com/", "titre": "GitHub"}
    assert len(r.stdout.decode("utf-8")) < 5500
    appels = [json.loads(l) for l in journal.read_text().splitlines()]
    assert appels[0][:2] == ["navigate", "--json"]
    assert json.loads(appels[0][2]) == {"url": "https://github.com/", "waitUntil": "domcontentloaded",
                                        "timeout": 12000, "tab": 7}
    assert appels[1] == ["snapshot", "--tab", "42"]


@pytest.mark.skipif(os.name == "nt", reason="faux programme POSIX")
def test_navigateur_bloque_coupe(tmp_path, monkeypatch):
    env = faux_browse(tmp_path, "time.sleep(30)\n")
    monkeypatch.setenv("PATH", env["PATH"])
    monkeypatch.setattr(sites, "DELAI_OUVRIR", 1)
    with pytest.raises(sites.Erreur, match="pas répondu en 1 s"):
        sites.ouvrir("youtube")


def test_browse_absent(tmp_path):
    r = lancer(["ouvrir", "gmail"], {**os.environ, "PATH": str(tmp_path)})
    assert "pas installé" in json.loads(r.stdout)["erreur"]
