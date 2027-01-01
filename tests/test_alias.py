"""Lot 19-33 : Samagent nano et pro, réflexion par niveau, réglages de discussion."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import agent_chat  # noqa: E402
import bridge  # noqa: E402
import bridge_alias as ba  # noqa: E402
import bridge_fournisseurs as bf  # noqa: E402
from bridge_patches import appliquer_patches  # noqa: E402
from bridge_settings import valider_parametres  # noqa: E402
from tests.test_chat_allege import affiche, ouvrir  # noqa: E402
from tests.test_classeur import send  # noqa: E402


@pytest.fixture(autouse=True)
def reglages_d_origine():
    noms = ("MAX_TOKENS", "SEUIL_COMPACTAGE", "CONTEXTE_MAX_UTILISE")
    avant = {n: getattr(agent_chat, n) for n in noms}
    yield
    for n, v in avant.items():
        setattr(agent_chat, n, v)


def slots(cles=("deepseek", "openrouter", "opencode")):
    return bf.construire_slots(bf.fournisseurs_defaut(), dict.fromkeys(cles, "k"), {})[0]


# ── listes et chaîne ─────────────────────────────────────────────────────────
def test_chaque_modele_des_alias_est_au_catalogue_et_se_coupe():
    par_ref = {ba.ref_slot(s): s for s in slots()}
    assert len(par_ref) == 14
    for mode in ba.MODES:
        for alias in ba.ALIAS:
            for ref in ba.defaut()[mode][alias]["modeles"]:
                assert ref in par_ref, ref
    for slot in par_ref.values():
        assert ba.niveaux(slot)[:2] == ["eteinte", "defaut"], slot.label
        assert ba.extra_body(slot, "eteinte"), slot.label


def test_agent_ne_passe_jamais_par_openrouter():
    etat = bf.classe_etat_pont(agent_chat)(slots())
    pont = SimpleNamespace(etat=etat, parametres={}, catalogue_openrouter=None,
                           interpreter=None)
    pont._samagent = lambda: ba.defaut()
    pont.appliquer_avance = lambda a: None
    bridge.Pont.appliquer_alias(pont, "agent")
    assert [ba.ref_slot(s) for s in etat.chaine()] == [
        "deepseek/deepseek-flash", "opencode/deepseek-v4.1-flash"]
    bridge.Pont.appliquer_alias(pont, "chat")
    assert [s.fournisseur_id for s in etat.chaine()] == [
        "deepseek", "opencode", "openrouter"]
    assert len(etat.slots) == 14 and etat.nom_alias == "Samagent nano"
    # PC préparé avec la seule clé OpenRouter : il doit quand même répondre.
    etat.slots[:] = slots(("openrouter",))
    bridge.Pont.appliquer_alias(pont, "agent")
    assert len(etat.chaine()) == 8 and etat.nom_alias == ""


def test_reglage_faux_reprend_son_defaut():
    assert ba.valider(None) == ba.defaut() == ba.valider({"chat": 3, "avance": []})
    v = ba.valider({"chat": {"choix": "geant", "nano": {"modeles": ["x", 3], "reflexion": "max"}},
                    "agent": {"nano": {"reflexion": "auto"}},
                    "avance": {"sortie_max": 9e9, "temperature": True, "contexte": 7,
                               "compact_seuil": 1}})
    assert v["chat"]["choix"] == "nano" and v["chat"]["nano"]["reflexion"] == "max"
    assert v["chat"]["nano"]["modeles"] == ba.defaut()["chat"]["nano"]["modeles"]
    assert v["agent"]["nano"]["reflexion"] == "eteinte"        # pas d'Auto en Agent
    assert v["avance"] == {"sortie_max": ba.SORTIE_MAX, "temperature": None,
                           "contexte": 0, "compact_auto": True, "compact_seuil": 30}


def test_ancien_fichier_recoit_les_nouvelles_listes_une_seule_fois():
    ancien = {"fournisseurs": {
        "openrouter": {"actif": True, "url": "", "modeles": ["a/b", "z-ai/glm-5.3-flash"]},
        "freeai": {"actif": True}, "deepseek": {"actif": False},
        "ollama": {"actif": True, "modeles": ["llama3.2:3b", ""]}}}
    v = valider_parametres(ancien)
    assert "freeai" not in v["fournisseurs"]
    assert len(v["fournisseurs"]["openrouter"]["modeles"]) == 8
    assert v["fournisseurs"]["deepseek"]["actif"] is False
    assert v["fournisseurs"]["ollama"]["modeles"] == ["llama3.2:3b", ""]
    v["fournisseurs"]["openrouter"]["modeles"] = ["a/b", ""]
    assert valider_parametres(v)["fournisseurs"]["openrouter"]["modeles"] == ["a/b", ""]


# ── ordres de réflexion ──────────────────────────────────────────────────────
@pytest.mark.parametrize("ref,niveau,attendu", [
    ("deepseek/deepseek-flash", "eteinte", {"thinking": {"type": "disabled"}}),
    ("deepseek/deepseek-flash", "low",
     {"thinking": {"type": "enabled"}, "reasoning_effort": "low"}),
    ("deepseek/deepseek-v4-pro", "low", {"thinking": {"type": "enabled"}}),
    ("opencode/hy4-flash", "auto", {"reasoning_effort": "none"}),
    ("opencode/hy4-flash", "max", {}),
    ("opencode/minimax-m3", "eteinte", {"thinking": {"type": "disabled"}}),
    ("openrouter/tencent/hy4", "eteinte", {"reasoning": {"effort": "none"}}),
    ("openrouter/tencent/hy4", "defaut", {"reasoning": {"enabled": True}}),
    ("openrouter/tencent/hy4", "high", {"reasoning": {"effort": "high"}}),
    ("openrouter/tencent/hy4", "max", {"reasoning": {"enabled": True}}),
])
def test_ordre_de_reflexion(ref, niveau, attendu):
    slot = next(s for s in slots() if ba.ref_slot(s) == ref)
    assert ba.extra_body(slot, niveau) == attendu
    etat_pont = {"niveau_reflexion": niveau}
    patches = appliquer_patches(agent_chat, lambda _: None, etat_pont)
    try:
        assert agent_chat.parametres_slot(slot).get("extra_body", {}) == attendu
        etat_pont["souris_tour"] = True
        assert agent_chat.parametres_slot(slot)["extra_body"] == ba.extra_body(slot, "eteinte")
    finally:
        patches["desappliquer"]()


@pytest.mark.parametrize("texte,reponse,mode,attendu", [
    ("Salut !", "", "agent", True), ("merci beaucoup", "Voulez-vous la suite ?", "agent", True),
    ("bonjour sam, ça va ?", "", "chat", True),
    ("ok", "Voilà le résultat.", "chat", True), ("ok", "Je lance la réparation ?", "chat", False),
    ("ok", "Voilà.", "agent", False), ("oui", "Voilà.", "chat", False),
    ("salut, mon serveur ne démarre plus", "", "chat", False), ("", "", "chat", False)])
def test_petit_mot(texte, reponse, mode, attendu):
    assert ba.petit_mot(texte, reponse, mode) is attendu


# ── Auto ─────────────────────────────────────────────────────────────────────
def ouvrir_auto(tmp_path, reflexion="auto", **options):
    p, modele = ouvrir(tmp_path, **options)
    label = p.pont.etat.slots[0].label if hasattr(p, "pont") else "a-mini"
    p.push({"name": "settings_set", "id": 95, "cle": "samagent", "valeur": {
        "chat": {"nano": {"modeles": ["/" + label], "reflexion": reflexion}}}})
    assert p.reponse(95)["name"] == "ok"
    return p, modele


@pytest.mark.parametrize("marque", [
    "[[REFLECHIR]]", "🤔 [[REFLECHIR]]\n", "[[REFLÉCHIR]]", "[[Réfléchir]]", "**[[ REFLE\u0301CHIR ]]**"])
def test_auto_relance_avec_reflexion_sans_rien_afficher(tmp_path, marque):
    question = "Pourquoi mon RAID 5 se reconstruit en boucle"
    p, modele = ouvrir_auto(tmp_path, reponses={question: [marque, "Voici pourquoi."]})
    send(p, question, 2)
    assert len(modele.systemes) == 2
    assert ba.CONSIGNE_REFLEXION in modele.systemes[0]
    assert ba.CONSIGNE_REFLEXION not in modele.systemes[1]
    assert "[[" not in affiche(p)
    assert [m["content"] for m in modele.messages] == [question, "Voici pourquoi."]
    p.fermer()


def test_auto_reponse_simple_un_seul_appel(tmp_path):
    p, modele = ouvrir_auto(tmp_path)
    send(p, "Quelle est la capitale du Ghana", 2)
    assert len(modele.systemes) == 1
    p.fermer()


def test_auto_debut_de_reponse_jamais_en_double(tmp_path):
    p, _ = ouvrir_auto(tmp_path, reponses={"Autonomie onduleur": ["🔋 **Environ 17 minutes**"]})
    send(p, "Autonomie onduleur", 2)
    assert "".join(e["texte"] for e in p.evenements()
                   if e.get("name") == "texte_delta") == "🔋 **Environ 17 minutes**"
    p.fermer()


def test_auto_et_outils_a_la_demande_ensemble(tmp_path):
    question = "Qui dirige cette entreprise"
    p, modele = ouvrir_auto(tmp_path, reponses={
        question: ["[[OUTILS]]", "[[REFLECHIR]]", "C'est lui."]})
    send(p, question, 2)
    assert len(modele.systemes) == 3
    assert "REFLECHIR]]" not in affiche(p) and "OUTILS]]" not in affiche(p)
    assert modele.messages[-1]["content"] == "C'est lui."
    assert ba.CONSIGNE_REFLEXION not in modele.systemes[2]
    p.fermer()


def test_petit_mot_ne_recoit_pas_la_consigne_auto(tmp_path):
    p, modele = ouvrir_auto(tmp_path)
    send(p, "Salut !", 2)
    assert ba.CONSIGNE_REFLEXION not in modele.systemes[0]
    p.fermer()


# ── pensées écrites dans la réponse ──────────────────────────────────────────
@pytest.mark.parametrize("pas", [1, 3, 7, 500])
@pytest.mark.parametrize("brut,pensee,reponse", [
    ("<think>je compte</think>\n\n391", "je compte", "391"),
    ("La balise <think> existe", "", "La balise <think> existe"),
    ("<b>gras</b>", "", "<b>gras</b>"), ("<think>coupé", "coupé", ""), ("<", "", "<")])
def test_filtre_pensees(brut, pensee, reponse, pas):
    f, p, r = ba.FiltrePensees(), "", ""
    for i in range(0, len(brut), pas):
        a, b = f.passer(brut[i:i + pas])
        p, r = p + a, r + b
    assert (p, r + f.reste()) == (pensee, reponse)


# ── cette discussion, réglages avancés ───────────────────────────────────────
def test_reglages_de_discussion_seulement_la_leur(tmp_path):
    p, modele = ouvrir(tmp_path)
    p.push({"name": "session_reglages", "id": 70, "reglages": {
        "instructions": " Réponds en tableau ", "longueur": "courte", "autre": 1}})
    assert p.reponse(70)["reglages_session"] == {
        "instructions": "Réponds en tableau", "longueur": "courte"}
    _, depuis = send(p, "Explique le RAID 5", 2)
    assert "Réponds en tableau" in modele.systemes[0]
    p.push({"name": "new_session", "id": 71})
    p.reponse(71)
    send(p, "Explique le RAID 6", 3, depuis=depuis)
    assert "Réponds en tableau" not in modele.systemes[1]
    p.fermer()


def test_reglages_avances_appliques_puis_rendus(tmp_path):
    p, _ = ouvrir(tmp_path)
    p.push({"name": "settings_set", "id": 80, "cle": "samagent", "valeur": {"avance": {
        "sortie_max": 2000, "contexte": 32000, "compact_auto": False}}})
    p.reponse(80)
    assert (agent_chat.MAX_TOKENS, agent_chat.CONTEXTE_MAX_UTILISE) == (2000, 32000)
    assert agent_chat.SEUIL_COMPACTAGE == bridge.SEUIL_JAMAIS
    p.push({"name": "settings_set", "id": 81, "cle": "samagent", "valeur": {}})
    p.reponse(81)
    assert (agent_chat.MAX_TOKENS, agent_chat.CONTEXTE_MAX_UTILISE,
            agent_chat.SEUIL_COMPACTAGE) == (8192, bridge.CONTEXTE_MAX_ORIGINE, 0.6)
    p.fermer()
