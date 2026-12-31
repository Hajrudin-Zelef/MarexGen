"""Lot 14m : raisonnement par modèle (extra_body, catalogue OpenRouter)."""
import json
import os
import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import agent_chat  # noqa: E402
import bridge_raisonnement as br  # noqa: E402
from bridge_patches import appliquer_patches  # noqa: E402


def slot(label, fournisseur, **kw):
    s = agent_chat.Slot(label, "x/" + label, fournisseur, "sk-test", **kw)
    return s


def test_extra_body_par_fournisseur_et_reglage_absent():
    ds = slot("deepseek-flash", "DeepSeek")
    assert br.appliquer_extra_body({"model": "deepseek/deepseek-flash"}, ds, {}) == {
        "model": "deepseek/deepseek-flash", "extra_body": {"thinking": {"type": "disabled"}}}
    assert br.appliquer_extra_body({"model": "m"}, ds, {"DeepSeek|deepseek-flash": True})["extra_body"] == {
        "thinking": {"type": "enabled"}}
    assert br.appliquer_extra_body({"model": "m"}, ds, {"DeepSeek|deepseek-flash": False})["extra_body"] == {
        "thinking": {"type": "disabled"}}

    or_slot = slot("deepseek/deepseek-v4.1-flash-1214", "OpenRouter")
    cat = {"deepseek/deepseek-v4.1-flash-1214": {"mandatory": False, "default_enabled": True}}
    assert br.appliquer_extra_body({"model": "openrouter/x"}, or_slot, {}, cat) == {
        "model": "openrouter/x", "extra_body": {"reasoning": {"effort": "none"}}}
    assert br.appliquer_extra_body({"model": "m"}, or_slot,
                                   {"OpenRouter|deepseek/deepseek-v4.1-flash-1214": True}, cat)["extra_body"] == {
        "reasoning": {"enabled": True}}
    assert br.appliquer_extra_body({"model": "m"}, or_slot,
                                   {"OpenRouter|deepseek/deepseek-v4.1-flash-1214": False}, cat)["extra_body"] == {
        "reasoning": {"effort": "none"}}
    # extra_body existant complété, jamais écrasé
    p = {"model": "m", "extra_body": {"foo": 1, "reasoning": {"exclude": True}}}
    out = br.appliquer_extra_body(p, or_slot,
                                  {"OpenRouter|deepseek/deepseek-v4.1-flash-1214": True}, cat)
    assert out["extra_body"] == {"foo": 1, "reasoning": {"exclude": True, "enabled": True}}
    assert p["extra_body"] == {"foo": 1, "reasoning": {"exclude": True}}

    # mandatory : jamais de "none"
    mand = slot("modele/mandatory", "OpenRouter")
    cat_m = {"modele/mandatory": {"mandatory": True, "default_enabled": True}}
    for valeur in (True, False):
        res = br.appliquer_extra_body({"model": "m"}, mand,
                                      {"OpenRouter|modele/mandatory": valeur}, cat_m)
        assert "effort" not in json.dumps(res)
    # absent / inconnu : rien envoyé
    absent = slot("modele/non", "OpenRouter")
    assert "extra_body" not in br.appliquer_extra_body(
        {"model": "m"}, absent, {"OpenRouter|modele/non": True}, {"autre/modele": None})
    assert "extra_body" not in br.appliquer_extra_body(
        {"model": "m"}, absent, {"OpenRouter|modele/non": True}, None)
    # OpenCode Go : rien envoyé, en-têtes inchangés
    ogg = slot("hy3", "OpenCodeGo")
    p_ogg = agent_chat.parametres_slot(ogg)
    assert "extra_body" not in p_ogg and p_ogg["extra_headers"]["x-opencode-session"]
    assert "extra_body" not in br.appliquer_extra_body(p_ogg, ogg, {"OpenCodeGo|hy3": True}, cat)


def test_raisonnement_modele_etats():
    ds = slot("deepseek-flash", "DeepSeek")
    assert br.raisonnement_modele(ds, None) == {"etat": "reglable", "defaut": False}
    ogg = slot("hy3", "OpenCodeGo")
    assert br.raisonnement_modele(ogg, {}) == {"etat": "inconnu", "defaut": False}
    orr = slot("a/b", "OpenRouter")
    assert br.raisonnement_modele(orr, None) == {"etat": "inconnu", "defaut": False}
    assert br.raisonnement_modele(orr, {}) == {"etat": "inconnu", "defaut": False}
    assert br.raisonnement_modele(orr, {"a/b": None}) == {"etat": "aucun", "defaut": False}
    assert br.raisonnement_modele(orr, {"a/b": {"mandatory": True, "default_enabled": True}}) == {
        "etat": "toujours", "defaut": True}
    assert br.raisonnement_modele(orr, {"a/b": {"mandatory": False, "default_enabled": True}}) == {
        "etat": "reglable", "defaut": False}
    assert br.raisonnement_modele(orr, {"a/b": {"mandatory": False, "default_enabled": False}}) == {
        "etat": "reglable", "defaut": False}


def test_parametres_slot_patche_et_restaure_garde_en_tetes():
    etat_pont = {"raisonnement": {"DeepSeek|deepseek-flash": False}, "catalogue_openrouter": None}
    patches = appliquer_patches(agent_chat, lambda _: None, etat_pont)
    try:
        ds = slot("deepseek-flash", "DeepSeek")
        p = agent_chat.parametres_slot(ds)
        assert p["extra_body"] == {"thinking": {"type": "disabled"}}
        ogg = slot("hy3", "OpenCodeGo")
        p2 = agent_chat.parametres_slot(ogg)
        assert "extra_body" not in p2
        assert p2["extra_headers"] == {"x-opencode-session": agent_chat.SESSION_OPENCODE,
                                       "User-Agent": "sam-agent/2.0"}
        # Un réglage booléen non concerné ne change rien.
        orr = slot("a/b", "OpenRouter")
        assert "extra_body" not in agent_chat.parametres_slot(orr)
    finally:
        patches["desappliquer"]()
    assert "extra_body" not in agent_chat.parametres_slot(slot("deepseek-flash", "DeepSeek"))


def test_demander_resume_et_flux_modele_utilisent_extra_body(monkeypatch):
    """Les deux appels passent par parametres_slot patché (y compris repli)."""
    etat_pont = {"raisonnement": {"DeepSeek|deepseek-flash": False}, "catalogue_openrouter": None}
    patches = appliquer_patches(agent_chat, lambda _: None, etat_pont)
    vus = []
    faux = types.ModuleType("litellm")
    faux.drop_params = False

    class Rep:
        def __getitem__(self, k):
            return {"choices": [{"message": {"content": "résumé " * 20}}]}[k]

    def completion(**params):
        vus.append(params)
        return Rep()

    faux.completion = completion
    monkeypatch.setitem(sys.modules, "litellm", faux)
    try:
        etat = agent_chat.Etat([agent_chat.Slot("deepseek-flash", "deepseek/deepseek-flash",
                                                 "DeepSeek", "sk", "http://local")])
        resume = agent_chat.demander_resume(etat, "historique")
        assert resume and vus[-1]["extra_body"] == {"thinking": {"type": "disabled"}}
        monkeypatch.setattr(agent_chat, "fenetre_utile", lambda s: 128000)
        slot_ds = etat.slots[0]
        # _flux_modele passe aussi par parametres_slot
        def flux_completion(**params):
            vus.append(params)
            yield {"choices": [{"delta": {"content": "ok"}}]}
        faux.completion = flux_completion
        p = {"model": "m", "messages": [{"role": "user", "content": "x"}]}
        list(agent_chat._flux_modele(faux, p, slot_ds, etat, tokens_prompt=10))
        assert vus[-1]["extra_body"] == {"thinking": {"type": "disabled"}}
    finally:
        patches["desappliquer"]()


def test_catalogue_analyse_cache_et_telechargement(tmp_path):
    bon = json.dumps({"data": [
        {"id": "a/b", "reasoning": {"mandatory": True, "default_enabled": True}},
        {"id": "c/d"},
        "ignore",
    ]}).encode()
    cat = br.analyser_reponse(bon)
    assert cat == {"a/b": {"mandatory": True, "default_enabled": True}, "c/d": None}
    assert br.analyser_reponse(b"") is None
    assert br.analyser_reponse(b"{pas du json") is None
    assert br.analyser_reponse(json.dumps({"data": "non"}).encode()) is None
    assert br.analyser_reponse(b"x" * (br.TAILLE_MAX + 1)) is None
    assert br.analyser_reponse(json.dumps({"data": []}).encode()) == {}

    dossier = tmp_path / "app"
    assert br.lire_cache(str(dossier)) is None
    assert br.ecrire_cache(str(dossier), cat, maintenant=1_000)
    assert br.lire_cache(str(dossier), maintenant=1_000 + 3600) == cat
    # Périmé (> 24 h) : chargé quand même (correction 14m), mais pas frais.
    assert br.lire_cache(str(dossier), maintenant=1_000 + br.DUREE_CACHE + 1) == cat
    assert br.cache_frais(str(dossier), maintenant=1_000 + 3600)
    assert not br.cache_frais(str(dossier), maintenant=1_000 + br.DUREE_CACHE + 1)
    # abîmé / trop gros
    (dossier / br.FICHIER_CACHE).write_text("{cassé", encoding="utf-8")
    assert br.lire_cache(str(dossier), maintenant=1_000) is None
    (dossier / br.FICHIER_CACHE).write_bytes(b"x" * (br.TAILLE_MAX + 1))
    assert br.lire_cache(str(dossier), maintenant=1_000) is None

    # Téléchargement factice : sans clé ni données utilisateur.
    vus = []

    class Rep:
        def __init__(self, octets):
            self.octets = octets
        def read(self, n=-1):
            return self.octets[:n] if n and n < len(self.octets) else self.octets
        def close(self):
            pass

    def ouvreur(req, timeout=None):
        vus.append((req.full_url, dict(req.header_items()), timeout))
        if "offline" in req.full_url:
            raise OSError("hors ligne")
        return Rep(bon)

    got = br.rafraichir_catalogue(str(dossier), url="http://local/models",
                                  ouvreur=ouvreur, maintenant=2_000)
    assert got == cat
    assert br.lire_cache(str(dossier), maintenant=2_100) == cat
    assert vus[0][0] == "http://local/models"
    assert vus[0][2] == br.DELAI_MAX
    assert not any(k.lower() == "authorization" for k in vus[0][1])
    assert "sk-" not in json.dumps(vus[0][1])

    # hors ligne, trop gros, vide, abîmé : None, jamais d'exception, cache intact
    for rep in (None, b"x" * (br.TAILLE_MAX + 1), b"", b"{cass\xc3\xa9"):
        def mauvais(req, timeout=None, rep=rep):
            if rep is None:
                raise OSError("hors ligne")
            return Rep(rep)
        assert br.telecharger_catalogue(url="http://local/models", ouvreur=mauvais) is None
    assert br.rafraichir_catalogue(str(dossier), url="http://local/models",
                                   ouvreur=lambda *a, **k: (_ for _ in ()).throw(OSError())) is None
    assert br.lire_cache(str(dossier), maintenant=2_100) == cat


def test_litellm_183_extra_body_a_la_racine_faux_serveur():
    litellm = pytest.importorskip("litellm")
    if getattr(litellm, "__version__", "") != "1.83.0":
        pytest.skip("litellm 1.83.0 absent de ce venv")
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    captures = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass
        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            corps = self.rfile.read(n)
            captures.append((self.path, json.loads(corps or b"{}")))
            rep = {"id": "x", "object": "chat.completion", "created": 1, "model": "m",
                   "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"},
                                "finish_reason": "stop"}],
                   "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
            octets = json.dumps(rep).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(octets)))
            self.end_headers()
            self.wfile.write(octets)

    serveur = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    try:
        base = f"http://127.0.0.1:{serveur.server_address[1]}"
        for modele, extra in (
            ("deepseek/deepseek-flash", {"thinking": {"type": "disabled"}}),
            ("openai/hy3", {"thinking": {"type": "disabled"}}),
            ("openrouter/a/b", {"reasoning": {"effort": "none"}}),
        ):
            captures.clear()
            litellm.completion(model=modele, api_base=base, api_key="sk-test",
                               messages=[{"role": "user", "content": "x"}],
                               max_tokens=1, stream=False, extra_body=extra)
            assert captures, modele
            corps = captures[-1][1]
            for cle, val in extra.items():
                assert corps.get(cle) == val, (modele, corps)
    finally:
        serveur.shutdown()
        serveur.server_close()


def _chunk(delta):
    return {"choices": [{"delta": delta}]}


def test_14mbis_flux_raisonnement_morceaux_inchanges_et_restauration():
    original = agent_chat._flux_modele
    chunks = [_chunk({"reasoning_content": "je réfléchis "}),
              _chunk({"reasoning": "encore"}),
              _chunk({"content": "Réponse"}),
              _chunk({}),
              {"pas": "un chunk"}]
    agent_chat._flux_modele = lambda *a, **k: iter(chunks)
    evenements = []
    etat_pont = {"raisonnement_cle": "d-x-1",
                 "raisonnement_tour": {"texte": "", "modele": None, "debut": None,
                                       "fin": None, "tronque": False}}
    patches = appliquer_patches(agent_chat, evenements.append, etat_pont)
    try:
        sortie = list(agent_chat._flux_modele(None, {}, slot("m1", "OpenRouter"), None))
        assert sortie == chunks  # morceaux inchangés, ordre gardé
        deltas = [e["texte"] for e in evenements if e["name"] == "raisonnement_delta"]
        assert "".join(deltas) == "je réfléchis encore"
        assert etat_pont["raisonnement_tour"]["texte"] == "je réfléchis encore"
        # Deuxième appel même modèle : séparé par une ligne.
        agent_chat._flux_modele.__wrapped__ if False else None
        list(agent_chat._flux_modele(None, {}, slot("m1", "OpenRouter"), None))
        assert "\n\nje réfléchis" in etat_pont["raisonnement_tour"]["texte"]
        # Changement de modèle : repart de zéro + reset émis.
        list(agent_chat._flux_modele(None, {}, slot("m2", "DeepSeek"), None))
        assert etat_pont["raisonnement_tour"]["texte"] == "je réfléchis encore"
        assert any(e["name"] == "raisonnement_reset" for e in evenements)
    finally:
        patches["desappliquer"]()
        agent_chat._flux_modele = original
    assert agent_chat._flux_modele is original


def test_14mbis_sans_raisonnement_rien_emis():
    original = agent_chat._flux_modele
    agent_chat._flux_modele = lambda *a, **k: iter([_chunk({"content": "R"})])
    evenements = []
    etat_pont = {"raisonnement_tour": {"texte": "", "modele": None, "debut": None,
                                       "fin": None, "tronque": False}}
    patches = appliquer_patches(agent_chat, evenements.append, etat_pont)
    try:
        list(agent_chat._flux_modele(None, {}, slot("m1", "OpenRouter"), None))
        assert evenements == []
        assert etat_pont["raisonnement_tour"]["texte"] == ""
    finally:
        patches["desappliquer"]()
        agent_chat._flux_modele = original


def test_14mbis_limite_200k():
    original = agent_chat._flux_modele
    gros = "x" * 150_000
    agent_chat._flux_modele = lambda *a, **k: iter(
        [_chunk({"reasoning_content": gros}), _chunk({"reasoning_content": gros})])
    evenements = []
    etat_pont = {"raisonnement_tour": {"texte": "", "modele": None, "debut": None,
                                       "fin": None, "tronque": False}}
    patches = appliquer_patches(agent_chat, evenements.append, etat_pont)
    try:
        list(agent_chat._flux_modele(None, {}, slot("m1", "OpenRouter"), None))
        texte = etat_pont["raisonnement_tour"]["texte"]
        assert len(texte) <= 200_000 + len("\n… suite non affichée")
        assert texte.endswith("suite non affichée")
    finally:
        patches["desappliquer"]()
        agent_chat._flux_modele = original


def test_14mbis_enregistrement_session_et_ancienne_session(tmp_path):
    from bridge import Pont
    assert Pont._raisonnements_valides(None) == {}
    assert Pont._raisonnements_valides({"d-a-1": {"texte": "t", "duree": 3}}) == {
        "d-a-1": {"texte": "t", "duree": 3.0}}
    beaucoup = {f"d-{i}-1": {"texte": "x" * 30_000} for i in range(60)}
    valides = Pont._raisonnements_valides(beaucoup)
    assert len(valides) == 50
    assert all(len(v["texte"]) == 20_000 for v in valides.values())
    assert "d-0-1" not in valides and "d-59-1" in valides
    # Même clé que côté app pour Q1/Q2.
    assert Pont._cle_demande("Q1", []) == "d-dd282c47d1cb95a1-1"
    assert Pont._cle_demande("Q1", ["Q1"]) == "d-dd282c47d1cb95a1-2"
