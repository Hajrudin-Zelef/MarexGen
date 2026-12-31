"""Tests lot 15 — fournisseurs et modèles d'IA (côté Python du pont).

Faux serveurs locaux seulement, aucune vraie clé, aucun appel payant.
litellm n'est pas installé sur la machine de dev : un faux module fait de
vrais appels HTTP vers le faux serveur en retirant le préfixe fournisseur
(comportement documenté de litellm) — l'identifiant complet doit arriver
intact au serveur. Le client Tester, lui, est le vrai code du pont.
"""

import json
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import agent_chat  # noqa: E402
import bridge_fournisseurs as bf  # noqa: E402
from bridge_patches import appliquer_patches  # noqa: E402
from bridge_settings import Parametres, parametres_defaut, valider_parametres  # noqa: E402

CLE_FAUSSE = "sk-fausse-cle-lot15-0123456789abcdef"


# ── Faux serveur OpenAI-compatible ───────────────────────────────────────────
class FauxServeur:
    def __init__(self):
        self.requetes = []            # {methode, chemin, modele, auth}
        self.statuts_modele = {}      # modele -> code HTTP
        self.delais_modele = {}       # modele -> secondes
        self.statut_models = 200
        self.catalogue = []
        self.modele_reel = ""         # champ model renvoyé (auto)
        self.route_via = ""           # en-tête x-routed-via
        self.echo_cle_erreur = False  # renvoie la clé dans l'erreur (fuite ?)
        self.redirection = ""         # URL de redirection (chat + models)
        serveur = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _repondre(self, code, charge, entetes=None, flux=False):
                corps = charge if isinstance(charge, bytes) else \
                    json.dumps(charge).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type",
                                 "text/event-stream" if flux else "application/json")
                for nom, valeur in (entetes or {}).items():
                    self.send_header(nom, valeur)
                self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            def do_GET(self):
                serveur.requetes.append({
                    "methode": "GET", "chemin": self.path, "modele": "",
                    "auth": self.headers.get("Authorization", "")})
                if serveur.redirection:
                    self._repondre(302, b"", {"Location": serveur.redirection})
                    return
                if serveur.statut_models != 200:
                    self._repondre(serveur.statut_models,
                                   {"error": {"message": "refus catalogue"}})
                    return
                self._repondre(200, {"data": [{"id": m} for m in serveur.catalogue]})

            def do_POST(self):
                longueur = int(self.headers.get("Content-Length") or 0)
                brut = self.rfile.read(longueur)
                try:
                    charge = json.loads(brut.decode("utf-8"))
                except ValueError:
                    charge = {}
                modele = charge.get("model", "")
                serveur.requetes.append({
                    "methode": "POST", "chemin": self.path, "modele": modele,
                    "auth": self.headers.get("Authorization", ""),
                    "corps": charge})
                if serveur.redirection:
                    self._repondre(302, b"", {"Location": serveur.redirection})
                    return
                delai = serveur.delais_modele.get(modele, 0)
                if delai:
                    time.sleep(delai)
                code = serveur.statuts_modele.get(modele, 200)
                if code != 200:
                    message = f"échec simulé {code}"
                    if serveur.echo_cle_erreur:
                        message += " clé reçue : " + self.headers.get("Authorization", "")
                    self._repondre(code, {"error": {"message": message}})
                    return
                reel = serveur.modele_reel or modele
                entetes = {"x-routed-via": serveur.route_via} if serveur.route_via else {}
                if charge.get("stream"):
                    morceaux = [
                        {"model": reel, "choices": [{"delta": {"content": "Bonjour"}}]},
                        {"model": reel, "choices": [{"delta": {"content": " !"}}],
                         "usage": {"prompt_tokens": 10, "completion_tokens": 2}},
                    ]
                    corps = "".join(f"data: {json.dumps(m)}\n\n" for m in morceaux)
                    corps += "data: [DONE]\n\n"
                    self._repondre(200, corps.encode("utf-8"), entetes, flux=True)
                else:
                    self._repondre(200, {
                        "model": reel,
                        "choices": [{"message": {"content": "ok"}}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 2},
                    }, entetes)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def fermer(self):
        self.httpd.shutdown()

    def appels_chat(self):
        return [r for r in self.requetes if r["methode"] == "POST"]


@pytest.fixture()
def serveur():
    s = FauxServeur()
    yield s
    s.fermer()


# ── Faux litellm : vrais appels HTTP, préfixe fournisseur retiré ─────────────
class ErreurHTTP(Exception):
    def __init__(self, code):
        super().__init__(f"HTTP {code}")
        self.status_code = code


def faux_litellm():
    def completion(**params):
        modele_complet = params["model"]
        modele = modele_complet.split("/", 1)[1] if "/" in modele_complet else modele_complet
        base = params.get("api_base")
        assert base, f"api_base manquante pour {modele_complet}"
        corps = {
            "model": modele,
            "messages": params.get("messages") or [],
            "max_tokens": params.get("max_tokens") or 16,
            "stream": bool(params.get("stream")),
        }
        entetes = {"Content-Type": "application/json",
                   "Authorization": "Bearer " + str(params.get("api_key") or "")}
        entetes.update(params.get("extra_headers") or {})
        requete = urllib.request.Request(
            base.rstrip("/") + "/chat/completions",
            data=json.dumps(corps).encode("utf-8"), headers=entetes, method="POST")
        try:
            reponse = urllib.request.urlopen(requete, timeout=params.get("timeout") or 30)
        except urllib.error.HTTPError as e:
            raise ErreurHTTP(e.code) from None
        route = reponse.headers.get("x-routed-via") or ""
        if corps["stream"]:
            def flux():
                for ligne in reponse:
                    texte = ligne.decode("utf-8").strip()
                    if not texte.startswith("data:") or texte == "data: [DONE]":
                        continue
                    chunk = json.loads(texte[5:])
                    if route:
                        # Simulation de l'exposition d'en-têtes par litellm.
                        chunk["_hidden_params"] = {
                            "additional_headers": {"x-routed-via": route}}
                    yield chunk
            return flux()
        charge = json.loads(reponse.read().decode("utf-8"))
        if route:
            charge["_hidden_params"] = {"additional_headers": {"x-routed-via": route}}
        return charge

    def get_model_info(nom):
        raise Exception("modèle inconnu du faux litellm")

    return SimpleNamespace(drop_params=True, completion=completion,
                           get_model_info=get_model_info)


@pytest.fixture()
def pont_patche(monkeypatch):
    """Patches du pont appliqués + faux litellm ; événements collectés."""
    emis = []
    monkeypatch.setitem(sys.modules, "litellm", faux_litellm())
    patches = appliquer_patches(agent_chat, emis.append, {})
    yield emis
    patches["desappliquer"]()


def config_test(serveur, actifs, modeles=None):
    """Configuration : seuls les fournisseurs demandés, URL du faux serveur."""
    config = bf.fournisseurs_defaut()
    for fid in bf.FOURNISSEURS:
        config[fid]["actif"] = fid in actifs
        config[fid]["url"] = serveur.url if fid == "deepseek" else serveur.url + "/v1"
    for fid, liste in (modeles or {}).items():
        config[fid]["modeles"] = liste
    return config


def etat_test(slots, emis, relais_mode="relais", derniers=None):
    etat = bf.classe_etat_pont(agent_chat)(
        slots, None, relais_mode=relais_mode, emettre=emis.append,
        derniers_etats=derniers if derniers is not None else {})
    etat.nouveau_tour()
    return etat


def appeler(etat, messages=None):
    completions = agent_chat.fabriquer_completions(etat, SimpleNamespace(
        ligne_propre=lambda texte: None))
    chunks = list(completions(
        messages=messages or [{"role": "user", "content": "bonjour"}],
        stream=True))
    texte = "".join(
        (c["choices"][0]["delta"].get("content") or "")
        for c in chunks if isinstance(c, dict) and c.get("choices"))
    return texte


def mettre_en_tete(slots, label):
    for i, slot in enumerate(slots):
        if slot.label == label:
            slots.insert(0, slots.pop(i))
            return slot
    raise AssertionError(f"slot {label} absent")


# ── Réglages : défauts et validation ─────────────────────────────────────────
def test_defauts_fournisseurs_conformes_au_brief():
    defauts = parametres_defaut()
    assert defauts["relais_modele"] == "relais"
    assert defauts["modele_documents"] == ""
    config = defauts["fournisseurs"]
    assert list(config) == list(bf.FOURNISSEURS)
    assert config["deepseek"] == {
        "actif": True, "url": "https://api.deepseek.com",
        "modeles": ["deepseek-flash", "deepseek-v4-pro"],
        "contexte": 0, "delai": 0}
    assert config["openrouter"]["url"] == "https://openrouter.ai/api/v1"
    assert config["openrouter"]["modeles"] == [
        "~deepseek/deepseek-flash-latest", "z-ai/glm-5.3-flash"]
    assert config["opencode"]["url"] == "https://opencode.ai/zen/go/v1"
    assert config["opencode"]["modeles"] == ["mimo-v2.6-flash", "glm-5.3-flash"]
    assert config["freeai"]["url"] == "https://www.freeai.com/api/v1"
    assert config["freeai"]["modeles"] == ["auto/chat:free", "auto/coding:free"]
    assert config["freellmapi"]["url"] == "https://nevallm.neva-ci.pro/v1"
    assert config["freellmapi"]["modeles"] == ["auto", ""]
    for fid, url, modeles in (
            ("llamacpp", "http://127.0.0.1:8080/v1", ["", ""]),
            ("ollama", "http://127.0.0.1:11434/v1", ["llama3.2:3b", ""]),
            ("lmstudio", "http://127.0.0.1:1234/v1", ["", ""]),
            ("strata", "http://127.0.0.1:8080/v1", ["strata", ""]),
            ("basalt", "http://127.0.0.1:8080/v1", ["", ""])):
        assert config[fid] == {"actif": False, "url": url, "modeles": modeles,
                               "contexte": 8192, "delai": 180}


def test_validation_bornes_et_url_nettoyee():
    valeurs = valider_parametres({
        "relais_modele": "nimporte",
        "modele_documents": "  " + "x" * 300,
        "fournisseurs": {
            "ollama": {"actif": True, "url": "http://127.0.0.1:11434/chat/completions/",
                       "modeles": ["llama3.2:3b", "qwen", "troisieme"],
                       "contexte": 10, "delai": 99999},
            "freeai": {"actif": "oui", "url": "http://exemple-public.com/api",
                       "modeles": "pas-une-liste", "contexte": -5, "delai": "x"},
            "inconnu": {"actif": True},
        },
    })
    assert valeurs["relais_modele"] == "relais"
    assert len(valeurs["modele_documents"]) == 200
    ollama = valeurs["fournisseurs"]["ollama"]
    assert ollama["url"] == "http://127.0.0.1:11434/v1"   # /v1 ajouté, suffixe retiré
    assert ollama["modeles"] == ["llama3.2:3b", "qwen"]   # exactement 2
    assert ollama["contexte"] == 1024                      # borne basse
    assert ollama["delai"] == 3600                         # borne haute
    freeai = valeurs["fournisseurs"]["freeai"]
    assert freeai["actif"] is True                         # défaut en ligne
    assert freeai["url"] == "https://www.freeai.com/api/v1"  # http public refusé → défaut
    assert freeai["modeles"] == ["auto/chat:free", "auto/coding:free"]
    assert "inconnu" not in valeurs["fournisseurs"]


def test_nettoyer_url_regles():
    assert bf.nettoyer_url("https://nevallm.neva-ci.pro./v1", "freellmapi") == \
        "https://nevallm.neva-ci.pro/v1"                   # hôte sans point final
    assert bf.nettoyer_url("http://192.168.1.20:11434", "ollama") == \
        "http://192.168.1.20:11434/v1"                     # réseau privé : http permis
    assert bf.nettoyer_url("http://exemple.com/v1", "ollama") == ""
    assert bf.nettoyer_url("https://user:pass@exemple.com/v1", "freeai") == ""
    assert bf.nettoyer_url("https://api.deepseek.com/", "deepseek") == \
        "https://api.deepseek.com"                         # base historique sans /v1
    assert bf.nettoyer_url("ftp://127.0.0.1/v1", "ollama") == ""


# ── Construction des slots ───────────────────────────────────────────────────
def test_slots_ordre_cles_et_prefixes():
    config = bf.fournisseurs_defaut()
    config["ollama"]["actif"] = True
    slots, _config, migre = bf.construire_slots(
        config,
        cles_coffre={"deepseek": "cle-coffre-ds", "openrouter": "cle-coffre-or"},
        cles_appli={"deepseek": "cle-appli-ds", "freeai": "cle-appli-free"})
    assert not migre
    assert [(s.fournisseur_id, s.label) for s in slots] == [
        ("deepseek", "deepseek-flash"), ("deepseek", "deepseek-v4-pro"),
        ("openrouter", "~deepseek/deepseek-flash-latest"),
        ("openrouter", "z-ai/glm-5.3-flash"),
        ("freeai", "auto/chat:free"), ("freeai", "auto/coding:free"),
        ("ollama", "llama3.2:3b"),
    ]  # opencode/freellmapi sans clé : absents ; locales éteintes : absentes
    par_id = {}
    for s in slots:
        par_id.setdefault(s.fournisseur_id, s)
    assert par_id["deepseek"].api_key == "cle-appli-ds"     # appli avant coffre
    assert par_id["deepseek"].litellm_model == "deepseek/deepseek-flash"
    assert par_id["deepseek"].api_base == "https://api.deepseek.com"
    assert par_id["openrouter"].litellm_model == \
        "openrouter/~deepseek/deepseek-flash-latest"
    assert par_id["openrouter"].api_base is None            # URL par défaut
    assert par_id["freeai"].litellm_model == "openai/auto/chat:free"
    assert par_id["freeai"].api_base == "https://www.freeai.com/api/v1"
    ollama = par_id["ollama"]
    assert ollama.local is True and ollama.api_key == "locale"  # factice
    assert ollama.litellm_model == "openai/llama3.2:3b"
    assert ollama.fenetre == 8192 and ollama.delai_regle == 180


def test_slots_openrouter_url_modifiee_et_cle_coffre_ignoree_pour_freeai():
    config = bf.fournisseurs_defaut()
    config["openrouter"]["url"] = "https://proxy.exemple.fr/v1"
    slots, _c, _m = bf.construire_slots(
        config, cles_coffre={"openrouter": "k-or", "freeai": "k-interdite"},
        cles_appli={})
    assert slots == []          # la clé du coffre ne suit jamais une autre adresse
    slots, _c, _m = bf.construire_slots(
        config, cles_coffre={"openrouter": "k-or"},
        cles_appli={"openrouter": bf.CleLiee("k-proxy", "proxy.exemple.fr")})
    assert {s.api_key for s in slots} == {"k-proxy"}
    assert slots[0].api_base == "https://proxy.exemple.fr/v1"


def test_migration_modele_prioritaire_sans_perte():
    config = bf.fournisseurs_defaut()
    slots, effective, migre = bf.construire_slots(
        config, {"openrouter": "k"}, {}, modele_prioritaire="qwen/qwen3.7-flash")
    assert migre
    assert effective["openrouter"]["modeles"] == [
        "~deepseek/deepseek-flash-latest", "qwen/qwen3.7-flash"]
    assert "qwen/qwen3.7-flash" in [s.label for s in slots]
    # Déjà configuré : rien ne bouge. Inconnu : rien ne bouge.
    _s, _e, migre2 = bf.construire_slots(
        config, {"openrouter": "k"}, {}, modele_prioritaire="z-ai/glm-5.3-flash")
    assert not migre2
    _s, _e, migre3 = bf.construire_slots(
        config, {"openrouter": "k"}, {}, modele_prioritaire="modele-disparu")
    assert not migre3


# ── Chaîne : relais, arrêt, locales ──────────────────────────────────────────
def test_chaine_locale_non_choisie_jamais_dans_le_relais(serveur):
    config = config_test(serveur, {"deepseek", "ollama"})
    slots, _c, _m = bf.construire_slots(config, {}, {"deepseek": "k"})
    emis = []
    etat = etat_test(slots, emis)
    assert [s.fournisseur_id for s in etat.chaine()] == ["deepseek", "deepseek"]
    mettre_en_tete(slots, "llama3.2:3b")
    assert [s.label for s in etat.chaine()] == ["llama3.2:3b"]  # choisie : elle seule


def test_chaine_mode_arret_tete_seule(serveur):
    config = config_test(serveur, {"deepseek", "opencode"})
    slots, _c, _m = bf.construire_slots(config, {}, {"deepseek": "k", "opencode": "k"})
    etat = etat_test(slots, [], relais_mode="arret")
    assert [s.label for s in etat.chaine()] == ["deepseek-flash"]


# ── Test brief 1 : échec du modèle choisi, relais visible ────────────────────
@pytest.mark.parametrize("code,raison", [
    (401, "clé refusée"), (402, "solde insuffisant"),
    (404, "modèle introuvable"), (429, "limite de débit"),
    (500, "serveur en erreur"),
])
def test_relais_apres_echec_message_et_vrai_nom(serveur, pont_patche, code, raison):
    serveur.statuts_modele["glm-5.3-flash"] = code
    config = config_test(serveur, {"deepseek", "opencode"})
    slots, _c, _m = bf.construire_slots(
        config, {}, {"deepseek": CLE_FAUSSE, "opencode": CLE_FAUSSE})
    mettre_en_tete(slots, "glm-5.3-flash")
    emis = pont_patche
    etat = etat_test(slots, emis)
    texte = appeler(etat)
    assert texte == "Bonjour !"
    relais = [e for e in emis if e.get("name") == "modele_relais"]
    assert len(relais) == 1
    assert relais[0]["texte"] == (
        f"GLM 5.3 Flash n'a pas répondu ({raison}). "
        "DeepSeek Flash prend le relais.")
    assert etat.fournisseur_reel == "DeepSeek"
    assert etat.modele_reel == "deepseek-flash"
    assert slots[0].label == "glm-5.3-flash"      # sélection inchangée
    assert [r["modele"] for r in serveur.appels_chat()] == [
        "glm-5.3-flash", "deepseek-flash"]
    assert CLE_FAUSSE not in json.dumps(emis)     # fuite de clé : aucune


def test_relais_apres_delai_depasse(serveur, pont_patche, monkeypatch):
    monkeypatch.setattr(agent_chat, "DELAI_PREMIER_TOKEN", 0.3)
    serveur.delais_modele["glm-5.3-flash"] = 2.0
    config = config_test(serveur, {"deepseek", "opencode"})
    slots, _c, _m = bf.construire_slots(
        config, {}, {"deepseek": "k", "opencode": "k"})
    mettre_en_tete(slots, "glm-5.3-flash")
    etat = etat_test(slots, pont_patche)
    assert appeler(etat) == "Bonjour !"
    relais = [e for e in pont_patche if e.get("name") == "modele_relais"]
    assert relais and "délai dépassé" in relais[0]["texte"]


def test_tete_en_pause_relais_annonce(serveur, pont_patche):
    config = config_test(serveur, {"deepseek", "opencode"})
    slots, _c, _m = bf.construire_slots(
        config, {}, {"deepseek": "k", "opencode": "k"})
    tete = mettre_en_tete(slots, "glm-5.3-flash")
    tete.pause_jusqua = time.time() + 60
    tete.raison = "limite de débit"
    etat = etat_test(slots, pont_patche)
    assert appeler(etat) == "Bonjour !"
    relais = [e for e in pont_patche if e.get("name") == "modele_relais"]
    assert len(relais) == 1 and "DeepSeek Flash prend le relais" in relais[0]["texte"]
    assert [r["modele"] for r in serveur.appels_chat()] == ["deepseek-flash"]


# ── Test brief 2 : mode arrêt ────────────────────────────────────────────────
def test_mode_arret_aucun_autre_modele_appele(serveur, pont_patche):
    serveur.statuts_modele["glm-5.3-flash"] = 429
    config = config_test(serveur, {"deepseek", "opencode"})
    slots, _c, _m = bf.construire_slots(
        config, {}, {"deepseek": "k", "opencode": "k"})
    mettre_en_tete(slots, "glm-5.3-flash")
    etat = etat_test(slots, pont_patche, relais_mode="arret")
    with pytest.raises(agent_chat.AucunModele):
        appeler(etat)
    assert [r["modele"] for r in serveur.appels_chat()] == ["glm-5.3-flash"]
    relais = [e for e in pont_patche if e.get("name") == "modele_relais"]
    assert len(relais) == 1
    assert relais[0]["texte"] == (
        "GLM 5.3 Flash n'a pas répondu (limite de débit). "
        "Je m'arrête, comme demandé.")


# ── Test brief 3 : identifiants intacts, flux et sans flux, vrai modèle ──────
def test_identifiants_intacts_flux_et_sans_flux(serveur, pont_patche, monkeypatch):
    config = config_test(serveur, {"freeai", "ollama", "freellmapi"})
    slots, _c, _m = bf.construire_slots(
        config, {}, {"freeai": CLE_FAUSSE, "freellmapi": CLE_FAUSSE})
    emis = pont_patche
    # auto/chat:free en flux
    mettre_en_tete(slots, "auto/chat:free")
    etat = etat_test(slots, emis)
    assert appeler(etat) == "Bonjour !"
    assert serveur.appels_chat()[-1]["modele"] == "auto/chat:free"
    assert serveur.appels_chat()[-1]["auth"] == "Bearer " + CLE_FAUSSE
    # llama3.2:3b en flux (locale choisie)
    mettre_en_tete(slots, "llama3.2:3b")
    etat = etat_test(slots, emis)
    assert appeler(etat) == "Bonjour !"
    assert serveur.appels_chat()[-1]["modele"] == "llama3.2:3b"
    assert serveur.appels_chat()[-1]["auth"] == "Bearer locale"  # factice
    # Sans flux via le faux litellm (même chemin parametres_slot)
    import litellm
    slot = mettre_en_tete(slots, "auto")
    params = agent_chat.parametres_slot(slot)
    reponse = litellm.completion(
        messages=[{"role": "user", "content": "ok"}], stream=False, **params)
    assert serveur.appels_chat()[-1]["modele"] == "auto"
    assert reponse["choices"][0]["message"]["content"] == "ok"


def test_vrai_modele_auto_champ_model_et_en_tete(serveur, pont_patche):
    config = config_test(serveur, {"freellmapi"})
    slots, _c, _m = bf.construire_slots(config, {}, {"freellmapi": "k"})
    # Champ model de la réponse
    serveur.modele_reel = "qwen/qwen3.7-flash"
    etat = etat_test(slots, pont_patche)
    appeler(etat)
    assert etat.modele_reel == "qwen/qwen3.7-flash"
    assert etat.fournisseur_reel == "FreeLLMAPI"
    # En-tête x-routed-via (exposé par litellm en _hidden_params, simulé)
    serveur.modele_reel = ""
    serveur.route_via = "z-ai/glm-5.3-flash"
    etat = etat_test(slots, pont_patche)
    appeler(etat)
    assert etat.modele_reel == "z-ai/glm-5.3-flash"
    # Ni l'un ni l'autre : « auto », sans inventer
    serveur.route_via = ""
    serveur.modele_reel = "auto"
    etat = etat_test(slots, pont_patche)
    appeler(etat)
    assert etat.modele_reel == "auto"


# ── Test brief 5 : locale activée non choisie, zéro appel ────────────────────
def test_locale_non_choisie_zero_appel_meme_si_tout_echoue(pont_patche):
    serveur_local = FauxServeur()
    serveur_ligne = FauxServeur()
    try:
        serveur_ligne.statuts_modele = {"deepseek-flash": 500,
                                        "deepseek-v4-pro": 500}
        config = bf.fournisseurs_defaut()
        for fid in bf.FOURNISSEURS:
            config[fid]["actif"] = fid in ("deepseek", "ollama")
        config["deepseek"]["url"] = serveur_ligne.url
        config["ollama"]["url"] = serveur_local.url + "/v1"
        slots, _c, _m = bf.construire_slots(config, {}, {"deepseek": "k"})
        etat = etat_test(slots, pont_patche)
        with pytest.raises(agent_chat.AucunModele):
            appeler(etat)
        assert serveur_local.requetes == []          # zéro appel local
        relais = [e for e in pont_patche if e.get("name") == "modele_relais"]
        assert relais and "aucun autre modèle" in relais[0]["texte"]
    finally:
        serveur_local.fermer()
        serveur_ligne.fermer()


# ── IA locale choisie : éteinte, contexte trop petit ─────────────────────────
def test_locale_choisie_eteinte_message_clair(pont_patche):
    config = bf.fournisseurs_defaut()
    for fid in bf.FOURNISSEURS:
        config[fid]["actif"] = fid == "ollama"
    config["ollama"]["url"] = "http://127.0.0.1:9/v1"   # port fermé
    slots, _c, _m = bf.construire_slots(config, {}, {})
    etat = etat_test(slots, pont_patche)
    with pytest.raises(agent_chat.AucunModele):
        appeler(etat)
    relais = [e for e in pont_patche if e.get("name") == "modele_relais"]
    assert len(relais) == 1
    assert relais[0]["texte"] == (
        "Ollama ne répond pas sur 127.0.0.1:9. Démarre-le, puis réessaie.")


def test_locale_contexte_trop_petit_refus_avant_envoi(serveur, pont_patche):
    config = config_test(serveur, {"ollama"})
    config["ollama"]["contexte"] = 1024
    slots, _c, _m = bf.construire_slots(config, {}, {})
    etat = etat_test(slots, pont_patche)
    messages = [{"role": "system", "content": "consigne " * 4000},
                {"role": "user", "content": "bonjour"}]
    with pytest.raises(agent_chat.AucunModele):
        appeler(etat, messages=messages)
    assert serveur.requetes == []                    # rien envoyé
    relais = [e for e in pont_patche if e.get("name") == "modele_relais"]
    assert relais and "ne tient pas dans la fenêtre" in relais[0]["texte"]


def test_parametres_slot_delai_local(serveur, pont_patche):
    config = config_test(serveur, {"ollama", "opencode"})
    slots, _c, _m = bf.construire_slots(config, {}, {"opencode": "k"})
    par_label = {s.label: s for s in slots}
    params = agent_chat.parametres_slot(par_label["llama3.2:3b"])
    assert params["timeout"] == 180
    assert params["api_key"] == "locale"
    params_og = agent_chat.parametres_slot(par_label["mimo-v2.6-flash"])
    assert "timeout" not in params_og
    assert params_og["extra_headers"]["x-opencode-session"]  # inchangé


# ── Tester (vrai client du pont) ─────────────────────────────────────────────
def entree_test(serveur, fid="ollama", modeles=("llama3.2:3b", "")):
    return {"actif": True, "url": serveur.url + "/v1",
            "modeles": list(modeles), "contexte": 8192, "delai": 180}


def test_tester_catalogue_puis_une_demande_courte(serveur):
    serveur.catalogue = ["llama3.2:3b", "qwen3:8b"]
    resultat = bf.tester_fournisseur("ollama", entree_test(serveur), "")
    assert resultat["etat"] == "Prêt"
    assert resultat["modele"] == "llama3.2:3b"
    assert resultat["catalogue"] == ["llama3.2:3b", "qwen3:8b"]
    assert isinstance(resultat["duree_ms"], int)
    assert [(r["methode"], r["chemin"]) for r in serveur.requetes] == [
        ("GET", "/v1/models"), ("POST", "/v1/chat/completions")]
    corps = serveur.appels_chat()[0]["corps"]
    assert corps["model"] == "llama3.2:3b" and corps["max_tokens"] <= 16
    assert serveur.appels_chat()[0]["auth"] == ""        # sans clé : rien envoyé


def test_tester_avec_cle_bearer_seulement_chez_le_fournisseur(serveur):
    resultat = bf.tester_fournisseur("llamacpp", entree_test(serveur), CLE_FAUSSE)
    assert resultat["etat"] == "Prêt"
    assert all(r["auth"] == "Bearer " + CLE_FAUSSE for r in serveur.requetes)
    assert CLE_FAUSSE not in json.dumps(resultat)


@pytest.mark.parametrize("code,etat", [
    (401, "Clé refusée"), (402, "Solde insuffisant"),
    (429, "Limite atteinte"), (500, "Injoignable"), (404, "Injoignable"),
])
def test_tester_erreurs_classees_sans_fuite(serveur, code, etat):
    serveur.statuts_modele["llama3.2:3b"] = code
    serveur.echo_cle_erreur = True      # le serveur renvoie la clé : jamais relayée
    resultat = bf.tester_fournisseur("ollama", entree_test(serveur), CLE_FAUSSE)
    assert resultat["etat"] == etat
    assert CLE_FAUSSE not in json.dumps(resultat)
    assert "Bearer" not in resultat["message"]


def test_tester_basalt_sans_models_pas_bloquant(serveur):
    serveur.statut_models = 404
    resultat = bf.tester_fournisseur(
        "basalt", entree_test(serveur, "basalt", ("qwen4", "")), "")
    assert resultat["etat"] == "Prêt"
    assert resultat["catalogue"] == []
    assert resultat["modele"] == "qwen4"


def test_tester_cinq_locales_pretes(serveur):
    modeles = {"llamacpp": "modele-local", "ollama": "llama3.2:3b",
               "lmstudio": "modele-lm", "strata": "strata", "basalt": "qwen4"}
    for fid, modele in modeles.items():
        resultat = bf.tester_fournisseur(
            fid, entree_test(serveur, fid, (modele, "")), "")
        assert resultat["etat"] == "Prêt", fid
        assert resultat["modele"] == modele


def test_tester_locale_lente_et_delai(serveur):
    serveur.delais_modele["llama3.2:3b"] = 0.4
    resultat = bf.tester_fournisseur("ollama", entree_test(serveur), "")
    assert resultat["etat"] == "Prêt" and resultat["duree_ms"] >= 350
    resultat = bf.tester_fournisseur(
        "ollama", entree_test(serveur), "", delai_test=0.2)
    assert resultat["etat"] == "Injoignable"
    assert "ne répond pas sur 127.0.0.1" in resultat["message"]


def test_tester_en_ligne_sans_cle_aucun_appel(serveur):
    resultat = bf.tester_fournisseur(
        "freeai", entree_test(serveur, "freeai", ("auto/chat:free", "")), "")
    assert resultat["etat"] == "Clé absente"
    assert serveur.requetes == []


def test_tester_redirection_autre_hote_cle_non_envoyee(serveur):
    autre = FauxServeur()
    try:
        serveur.redirection = autre.url + "/v1/models"
        resultat = bf.tester_fournisseur("ollama", entree_test(serveur), CLE_FAUSSE)
        assert resultat["etat"] == "Injoignable"
        assert "autre hôte" in resultat["message"]
        assert autre.requetes == []       # la clé n'est jamais partie là-bas
        assert CLE_FAUSSE not in json.dumps(resultat)
    finally:
        autre.fermer()


def test_tester_vrai_modele_auto(serveur):
    serveur.modele_reel = "deepseek/deepseek-flash-latest"
    resultat = bf.tester_fournisseur(
        "freellmapi", entree_test(serveur, "freellmapi", ("auto", "")), CLE_FAUSSE)
    assert resultat["modele"] == "deepseek/deepseek-flash-latest"
    serveur.modele_reel = ""
    serveur.route_via = "z-ai/glm-5.3-flash"
    resultat = bf.tester_fournisseur(
        "freellmapi", entree_test(serveur, "freellmapi", ("auto", "")), CLE_FAUSSE)
    assert resultat["modele"] == "z-ai/glm-5.3-flash"


# ── État des fournisseurs (payload volet) ────────────────────────────────────
def test_etat_fournisseurs_payload_complet():
    config = bf.fournisseurs_defaut()
    config["llamacpp"]["actif"] = True
    config["strata"]["actif"] = True     # même URL 8080 que llamacpp/basalt
    etats = bf.etat_fournisseurs(
        config,
        cles_coffre={"deepseek": "cle-coffre-1234"},
        cles_appli={"deepseek": "cle-appli-9876", "freeai": "cle-free-5555"},
        derniers_etats={"openrouter": {"etat": "Limite atteinte",
                                       "message": "quota"}})
    par_id = {e["id"]: e for e in etats}
    assert [e["id"] for e in etats] == list(bf.FOURNISSEURS)
    ds = par_id["deepseek"]
    assert ds["etat"] == "Prêt" and ds["source_cle"] == "appli"
    assert ds["indice_cle"] == "9876" and len(ds["indice_cle"]) <= 4
    assert par_id["openrouter"]["etat"] == "Clé absente"   # sans clé d'abord
    assert par_id["opencode"]["etat"] == "Clé absente"
    assert par_id["freeai"]["etat"] == "Prêt"
    assert par_id["freellmapi"]["etat"] == "Clé absente"
    assert par_id["ollama"]["etat"] == "Éteint" and par_id["ollama"]["groupe"] == "pc"
    assert par_id["llamacpp"]["etat"] == "Prêt"
    assert par_id["llamacpp"]["meme_url"] is True
    assert par_id["strata"]["meme_url"] is True
    assert par_id["basalt"]["meme_url"] is False           # éteinte
    assert "cle-appli" not in json.dumps(etats)
    assert "cle-coffre" not in json.dumps(etats)


# ── Pont : commandes fournisseurs, reconstruction, méta, coffre ───────────────
def pont_direct(tmp_path, **injection):
    from bridge import Pont
    from bridge_sessions import Sessions
    emis = []
    params = {
        "interpreter": SimpleNamespace(messages=[], system_message=""),
        "configurer": False,
        "planificateur": False,
        "dossier_app": str(tmp_path / "app"),
        "sessions": Sessions(str(tmp_path / "sessions")),
        "parametres": Parametres(str(tmp_path / "app" / "parametres.json")),
        "catalogue_openrouter": None,
    }
    params.update(injection)
    return Pont(lambda: None, emis.append, params), emis


def reponse_id(emis, identifiant, delai=5.0):
    fin = time.time() + delai
    while time.time() < fin:
        for e in emis:
            if e.get("id") == identifiant:
                return e
        time.sleep(0.02)
    raise AssertionError(f"pas de réponse id={identifiant} : {emis}")


def test_pont_commandes_fournisseurs_et_reconstruction(tmp_path, serveur):
    config = config_test(serveur, {"deepseek", "opencode", "ollama"})
    pont, emis = pont_direct(
        tmp_path,
        load_coffre=lambda mdp: {"deepseek_api_key": "cle-coffre-ds-1111"})
    config["deepseek"]["url"] = "https://api.deepseek.com"
    pont.parametres["fournisseurs"] = config
    pont.traiter_commande({"name": "authenticate", "id": 1, "password": "x"})
    assert reponse_id(emis, 1)["name"] == "auth_ok"
    # Coffre seul : deepseek + ollama (locale), pas opencode.
    assert [s.fournisseur_id for s in pont.etat.slots] == [
        "deepseek", "deepseek", "ollama"]
    # Choix manuel en tête, puis clé appli opencode : tête conservée.
    pont.traiter_commande({"name": "set_model", "id": 2, "index": 2})
    assert pont.etat.slots[0].label == "llama3.2:3b"
    # Gardé au prochain démarrage.
    assert pont.parametres_store.charger()["modele_prioritaire"] == "llama3.2:3b"
    pont.traiter_commande({"name": "fournisseurs_cles", "id": 3,
                           "cles": {"opencode": CLE_FAUSSE}})
    rep = reponse_id(emis, 3)
    assert pont.etat.slots[0].label == "llama3.2:3b"
    assert "opencode" in [s.fournisseur_id for s in pont.etat.slots]
    assert CLE_FAUSSE not in json.dumps(emis)
    payload = {m["label"]: m for m in rep["modeles"]}
    assert payload["llama3.2:3b"]["fournisseur_id"] == "ollama"
    assert payload["llama3.2:3b"]["local"] is True
    assert payload["mimo-v2.6-flash"]["local"] is False
    # État : source et indice, jamais la clé.
    pont.traiter_commande({"name": "fournisseurs_etat", "id": 4})
    etats = {e["id"]: e for e in reponse_id(emis, 4)["fournisseurs"]}
    assert etats["opencode"]["source_cle"] == "appli"
    assert etats["opencode"]["indice_cle"] == CLE_FAUSSE[-4:]
    assert etats["deepseek"]["source_cle"] == "coffre"
    assert CLE_FAUSSE not in json.dumps(emis)
    # Retrait de la clé appli : retour au coffre / disparition des slots.
    pont.traiter_commande({"name": "fournisseurs_cles", "id": 5,
                           "cles": {"opencode": ""}})
    reponse_id(emis, 5)
    assert "opencode" not in [s.fournisseur_id for s in pont.etat.slots]
    # Tester via la commande (thread) : réponse complète sans clé.
    serveur.catalogue = ["llama3.2:3b"]
    pont.traiter_commande({"name": "fournisseur_tester", "id": 6,
                           "fournisseur": "ollama"})
    rep = reponse_id(emis, 6)
    assert rep["etat"] == "Prêt" and rep["modele"] == "llama3.2:3b"
    assert rep["catalogue"] == ["llama3.2:3b"] and rep["duree_ms"] >= 0
    pont.traiter_commande({"name": "fournisseur_tester", "id": 7,
                           "fournisseur": "inconnu"})
    assert reponse_id(emis, 7)["name"] == "erreur"


def test_pont_settings_fournisseurs_hote_change_cle_oubliee(tmp_path, serveur):
    config = config_test(serveur, {"deepseek", "freeai"})
    pont, emis = pont_direct(
        tmp_path, load_coffre=lambda mdp: {"deepseek_api_key": "k-ds"})
    pont.parametres["fournisseurs"] = config
    pont.traiter_commande({"name": "fournisseurs_cles", "id": 1,
                           "cles": {"freeai": CLE_FAUSSE}})
    reponse_id(emis, 1)
    pont.traiter_commande({"name": "authenticate", "id": 2, "password": "x"})
    assert reponse_id(emis, 2)["name"] == "auth_ok"
    assert "freeai" in [s.fournisseur_id for s in pont.etat.slots]
    nouvelle = json.loads(json.dumps(config))
    nouvelle["freeai"]["url"] = "https://autre.exemple.fr/v1"
    pont.traiter_commande({"name": "settings_set", "id": 3,
                           "cle": "fournisseurs", "valeur": nouvelle})
    reponse_id(emis, 3)
    # Hôte changé : clé appli oubliée, slots freeai disparus.
    assert "freeai" not in pont.cles_fournisseurs_appli
    assert "freeai" not in [s.fournisseur_id for s in pont.etat.slots]
    # Mode arrêt via réglage : appliqué à l'état vivant.
    pont.traiter_commande({"name": "settings_set", "id": 4,
                           "cle": "relais_modele", "valeur": "arret"})
    reponse_id(emis, 4)
    assert pont.etat.relais_mode == "arret"
    assert CLE_FAUSSE not in json.dumps(emis)
    fichier = (tmp_path / "app" / "parametres.json").read_text(encoding="utf-8")
    assert CLE_FAUSSE not in fichier


def test_pont_meta_tour_fournisseur_et_modele_reel(tmp_path, serveur, pont_patche):
    config = config_test(serveur, {"freellmapi"})
    pont, emis = pont_direct(
        tmp_path, load_coffre=lambda mdp: {"deepseek_api_key": "k"})
    pont.parametres["fournisseurs"] = config
    pont.cles_fournisseurs_appli["freellmapi"] = "k-free"
    pont.traiter_commande({"name": "authenticate", "id": 1, "password": "x"})
    assert reponse_id(emis, 1)["name"] == "auth_ok"
    serveur.modele_reel = "qwen/qwen3.7-flash"
    pont.etat.nouveau_tour()
    assert appeler(pont.etat) == "Bonjour !"
    pont.etat.utilises = [pont.etat.slots[0]]
    meta = pont.meta_tour(True)
    assert meta["modele"] == "auto"                       # compat
    assert meta["modele_reel"] == "qwen/qwen3.7-flash"
    assert meta["fournisseur"] == "FreeLLMAPI"


def test_pont_migration_prioritaire_persistee(tmp_path):
    pont, emis = pont_direct(
        tmp_path,
        load_coffre=lambda mdp: {"openrouter_api_key": "k-or"})
    pont.parametres["modele_prioritaire"] = "qwen/qwen3.7-flash"
    pont.traiter_commande({"name": "authenticate", "id": 1, "password": "x"})
    assert reponse_id(emis, 1)["name"] == "auth_ok"
    assert pont.etat.slots[0].label == "qwen/qwen3.7-flash"   # sélection gardée
    relu = Parametres(str(tmp_path / "app" / "parametres.json")).charger()
    assert relu["fournisseurs"]["openrouter"]["modeles"][1] == "qwen/qwen3.7-flash"
    assert relu["modele_prioritaire"] == "qwen/qwen3.7-flash"


def test_coffre_v1_v2_inchanges_octet_pour_octet(tmp_path, serveur, monkeypatch):
    import bridge_coffre
    from cryptography.fernet import Fernet
    secrets = {"app_password": "op", "deepseek_api_key": "cle-coffre-ds-2222"}
    for nom, brut in (
            ("v1", Fernet(agent_chat.gen_key("mdp")).encrypt(
                json.dumps(secrets).encode("utf-8"))),
            ("v2", bridge_coffre.chiffrer_coffre(secrets, "mdp"))):
        chemin = tmp_path / f"coffre-{nom}.enc"
        chemin.write_bytes(brut)
        monkeypatch.setattr(agent_chat, "COFFRE", str(chemin))
        pont, emis = pont_direct(tmp_path / nom)
        pont.parametres["fournisseurs"] = config_test(serveur, {"deepseek", "ollama"})
        # Vrai load_coffre du pont (patché par appliquer_patches dans executer ;
        # ici on branche le même déchiffrement en lecture seule).
        from bridge_patches import load_coffre_pont
        pont.injection["load_coffre"] = load_coffre_pont
        pont.traiter_commande({"name": "authenticate", "id": 1, "password": "mdp"})
        assert reponse_id(emis, 1)["name"] == "auth_ok", nom
        pont.traiter_commande({"name": "fournisseurs_cles", "id": 2,
                               "cles": {"deepseek": CLE_FAUSSE}})
        reponse_id(emis, 2)
        pont.traiter_commande({"name": "fournisseurs_etat", "id": 3})
        reponse_id(emis, 3)
        pont.traiter_commande({"name": "fournisseur_tester", "id": 4,
                               "fournisseur": "ollama"})
        reponse_id(emis, 4)
        assert chemin.read_bytes() == brut, nom     # jamais réécrit
        assert CLE_FAUSSE not in json.dumps(emis)


def test_contrat_front_vides_historiques_valeurs_effectives():
    """Le front persiste deepseek/openrouter/opencode avec url "" et
    modeles ["", ""] (= inchangés) : la configuration effective et
    fournisseurs_etat renvoient les vraies URL/modèles du brief."""
    brut = {fid: {"actif": True, "url": "", "modeles": ["", ""],
                  "contexte": 0, "delai": 0}
            for fid in ("deepseek", "openrouter", "opencode")}
    config = bf.valider_fournisseurs(brut)
    assert config["deepseek"]["url"] == "https://api.deepseek.com"
    assert config["deepseek"]["modeles"] == ["deepseek-flash", "deepseek-v4-pro"]
    assert config["openrouter"]["url"] == "https://openrouter.ai/api/v1"
    assert config["openrouter"]["modeles"] == [
        "~deepseek/deepseek-flash-latest", "z-ai/glm-5.3-flash"]
    assert config["opencode"]["url"] == "https://opencode.ai/zen/go/v1"
    assert config["opencode"]["modeles"] == ["mimo-v2.6-flash", "glm-5.3-flash"]
    etats = {e["id"]: e for e in bf.etat_fournisseurs(brut, {}, {})}
    assert etats["deepseek"]["url"] == "https://api.deepseek.com"
    assert etats["deepseek"]["modeles"] == ["deepseek-flash", "deepseek-v4-pro"]
    # Un seul modèle saisi : conservé tel quel (pas de retour au défaut).
    config2 = bf.valider_fournisseurs(
        {"deepseek": {"actif": True, "url": "", "modeles": ["mon-modele", ""]}})
    assert config2["deepseek"]["modeles"] == ["mon-modele", ""]
    # Locale vidée volontairement : reste vide (pas de résurrection).
    config3 = bf.valider_fournisseurs(
        {"ollama": {"actif": True, "url": "", "modeles": ["", ""]}})
    assert config3["ollama"]["modeles"] == ["", ""]
    assert config3["ollama"]["url"] == "http://127.0.0.1:11434/v1"
    # modele_documents : format fournisseur_id/modèle, juste stocké.
    valeurs = valider_parametres({"modele_documents": "ollama/llama3.2:3b"})
    assert valeurs["modele_documents"] == "ollama/llama3.2:3b"


# ── Relecture du lot 15 : clé liée à son hôte, connexion, choix gardé ─────────
def _auth(pont, emis, numero=1):
    pont.traiter_commande({"name": "authenticate", "id": numero, "password": "x"})
    return reponse_id(emis, numero)["name"]


def test_cle_appli_ne_suit_pas_un_autre_hote_apres_redemarrage(tmp_path):
    pont, emis = pont_direct(
        tmp_path, load_coffre=lambda mdp: {"deepseek_api_key": "k-ds"})
    config = bf.fournisseurs_defaut()
    config["freeai"]["url"] = "https://autre.exemple.fr/v1"
    pont.parametres["fournisseurs"] = config
    assert _auth(pont, emis) == "auth_ok"
    # Go renvoie la clé gardée sur disque, avec l'hôte de sa saisie.
    pont.traiter_commande({"name": "fournisseurs_cles", "id": 2, "cles": {
        "freeai": {"cle": CLE_FAUSSE, "hote": "www.freeai.com"}}})
    reponse_id(emis, 2)
    assert "freeai" not in [s.fournisseur_id for s in pont.etat.slots]
    etats = {e["id"]: e for e in pont._fournisseurs_etat()}
    assert etats["freeai"]["etat"] == "Clé absente"
    assert "adresse a changé" in etats["freeai"]["message"]


def test_cle_du_nouvel_hote_arrivee_avant_l_adresse_est_gardee(tmp_path):
    pont, emis = pont_direct(
        tmp_path, load_coffre=lambda mdp: {"deepseek_api_key": "k-ds"})
    assert _auth(pont, emis) == "auth_ok"
    pont.traiter_commande({"name": "fournisseurs_cles", "id": 2, "cles": {
        "freeai": {"cle": CLE_FAUSSE, "hote": "autre.exemple.fr"}}})
    assert "freeai" not in [s.fournisseur_id for s in pont.etat.slots]
    config = bf.fournisseurs_defaut()
    config["freeai"]["url"] = "https://autre.exemple.fr/v1"
    pont.traiter_commande({"name": "settings_set", "id": 3,
                           "cle": "fournisseurs", "valeur": config})
    reponse_id(emis, 3)
    assert "freeai" in [s.fournisseur_id for s in pont.etat.slots]


def test_connexion_possible_avec_les_seuls_nouveaux_fournisseurs(tmp_path):
    pont, emis = pont_direct(
        tmp_path, load_coffre=lambda mdp: {"deepseek_api_key": "k-ds"})
    config = bf.fournisseurs_defaut()
    for fid in bf.CLES_COFFRE:
        config[fid]["actif"] = False
    pont.parametres["fournisseurs"] = config
    pont.parametres["modele_prioritaire"] = "auto/coding:free"
    assert _auth(pont, emis) == "auth_ok" and pont.etat.slots == []
    pont.traiter_commande({"name": "fournisseurs_cles", "id": 2, "cles": {
        "freeai": {"cle": CLE_FAUSSE, "hote": "www.freeai.com"}}})
    assert pont.etat.slots[0].label == "auto/coding:free"


def test_modele_prioritaire_garde_quand_sa_cle_arrive_apres_l_auth(tmp_path):
    pont, emis = pont_direct(
        tmp_path, load_coffre=lambda mdp: {"deepseek_api_key": "k-ds"})
    pont.parametres["modele_prioritaire"] = "auto/chat:free"
    assert _auth(pont, emis) == "auth_ok"
    assert pont.etat.slots[0].fournisseur_id == "deepseek"
    pont.traiter_commande({"name": "fournisseurs_cles", "id": 2, "cles": {
        "freeai": {"cle": CLE_FAUSSE, "hote": "www.freeai.com"}}})
    assert pont.etat.slots[0].label == "auto/chat:free"
    # Écarté puis choisi à la main : il a de nouveau sa chance.
    slot = pont.etat.slots[0]
    slot.pause_jusqua = float("inf")
    pont.etat.fournisseurs_off["FreeAI"] = "clé refusée"
    assert pont.etat.chaine()[0] is not slot
    pont.traiter_commande({"name": "set_model", "id": 3, "index": 0})
    assert pont.etat.chaine()[0] is slot


def test_mode_arret_modele_deja_ecarte_le_dit(tmp_path):
    pont, emis = pont_direct(
        tmp_path, load_coffre=lambda mdp: {"deepseek_api_key": "k-ds"})
    pont.parametres["relais_modele"] = "arret"
    assert _auth(pont, emis) == "auth_ok"
    pont.etat.fournisseurs_off["DeepSeek"] = "solde insuffisant"
    pont.etat.nouveau_tour()
    assert pont.etat.chaine() == []
    pont.etat.noter_aucun_modele()
    textes = [e["texte"] for e in emis if e.get("name") == "modele_relais"]
    assert len(textes) == 1 and "solde insuffisant" in textes[0]


def test_url_ipv6_publique_et_adresse_sans_schema():
    assert bf.nettoyer_url("http://[2606:4700::1111]/v1") == ""
    assert bf.nettoyer_url("http://[::1]:8080") == "http://[::1]:8080/v1"
    assert bf.nettoyer_url("127.0.0.1:11434") == "http://127.0.0.1:11434/v1"
    assert bf.nettoyer_url("api.exemple.fr") == "https://api.exemple.fr/v1"


def test_ancien_nom_deepseek_latest_corrige():
    """Réglage enregistré sans le « ~ » : corrigé à la lecture, slot compris."""
    config = {"openrouter": {"actif": True, "url": "", "modeles": [
        "z-ai/glm-flash-latest", "deepseek/deepseek-flash-latest"]}}
    attendu = ["~z-ai/glm-flash-latest", "~deepseek/deepseek-flash-latest"]
    assert bf.valider_fournisseurs(config)["openrouter"]["modeles"] == attendu
    slots, _, migre = bf.construire_slots(
        config, {"openrouter": "x" * 20}, {}, "deepseek/deepseek-flash-latest")
    assert [s.label for s in slots if s.fournisseur_id == "openrouter"] == attendu
    assert not migre
