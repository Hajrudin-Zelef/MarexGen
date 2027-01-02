"""Lot 19-51 partie A : moteur des agents, consignes et réglages.
Faux modèle, fausse horloge, aucun réseau, exemples inventés."""
import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import agents_consignes as consignes  # noqa: E402
import agents_moteur as moteur_mod  # noqa: E402
import agents_outils as outils  # noqa: E402
import agents_reglages as reglages_mod  # noqa: E402


# ── consignes (parties 11 et 12) ─────────────────────────────────────────────
def test_dix_agents_ordre_sources_mots():
    assert [a["id"] for a in consignes.AGENTS] == [
        "web", "corpus", "lecteur", "logs", "acheteur", "reseau",
        "energie", "copieurs", "appels_offres", "verificateur"]
    par_id = {a["id"]: a for a in consignes.AGENTS}
    assert par_id["web"]["mots_max"] == 150
    assert par_id["appels_offres"]["mots_max"] == 800
    assert par_id["verificateur"]["sources"] == ()
    assert par_id["lecteur"]["sources"] == ("documents", "internet")
    for agent in consignes.AGENTS:
        assert agent["nom"] and agent["quand"] and agent["instructions"]


def test_consigne_agent_partie_fixe_d_abord():
    reglage = reglages_mod.resoudre({})["agents"]["web"]
    texte = consignes.consigne_agent(reglage, "2 janvier 2027", "XOF")
    assert texte.startswith("RÈGLES DE L'APPLICATION")
    assert "lecture" in texte or "lis et tu cherches seulement" in texte
    assert "2 janvier 2027" in texte and "150 mots" in texte
    assert texte.index("RÈGLES") < texte.index("chercheur web")


def test_consigne_chef_forme_et_agents_allumes():
    resolus = reglages_mod.resoudre({})
    allumes = [resolus["agents"][a["id"]] for a in consignes.AGENTS
               if a["id"] != "logs"]
    texte = consignes.consigne_chef(allumes)
    assert "agents_lancer([" in texte
    assert "- acheteur (Acheteur)" in texte
    assert "logs" not in texte
    assert texte == consignes.consigne_chef(allumes)   # stable (cache)


def test_couper_resume():
    texte = " ".join(f"mot{i}" for i in range(200))
    coupe = consignes.couper_resume(texte, 150)
    assert coupe.endswith("(coupé)")
    assert len(coupe.split()) == 181        # 150, un cinquième de marge
    assert consignes.couper_resume(" ".join(["mot"] * 170), 150).count("mot") == 170
    assert consignes.couper_resume("court", 150) == "court"
    reseau = " ".join(["mot"] * 10) + "\n```\n" + " ".join(["cmd"] * 100) \
        + "\n```\n" + " ".join(["fin"] * 10)
    garde = consignes.couper_resume(reseau, 15, hors_commandes=True)
    assert "cmd" in garde and garde.endswith("(coupé)")
    # La prose est coupée, jamais les commandes qui suivent ; lignes gardées.
    long = "SOLUTION\n" + "mot " * 50 + "\n```\nexport fichier\n```"
    garde = consignes.couper_resume(long, 20, hors_commandes=True)
    assert garde.startswith("SOLUTION\nmot") and "export fichier" in garde


# ── réglages (partie 10) ─────────────────────────────────────────────────────
def test_reglages_defauts_et_changements_seulement():
    assert reglages_mod.valider({}) == {}
    changements = reglages_mod.valider({
        "actifs": True,                       # défaut : pas gardé
        "monnaie": "EUR",
        "agents": {"web": {"nom": "Chercheur", "mots_max": 150}}})
    assert changements == {"monnaie": "EUR",
                           "agents": {"web": {"nom": "Chercheur"}}}
    resolus = reglages_mod.resoudre(changements)
    assert resolus["monnaie"] == "EUR"
    assert resolus["agents"]["web"]["nom"] == "Chercheur"
    assert resolus["agents"]["web"]["mots_max"] == 150


def test_reglages_valeur_fausse_reprend_defaut():
    resolus = reglages_mod.resoudre({
        "mode_chat": "autre", "monnaie": "XXX",
        "agents": {"web": {"nom": "x" * 41, "quand": "y" * 201,
                           "instructions": "z" * 6001, "mots_max": 49,
                           "sources": ["internet", "mars"],
                           "modele": "sans-barre"},
                   "inconnu": {"nom": "Personne"}}})
    assert resolus["mode_chat"] == "necessaire"
    assert resolus["monnaie"] == "XOF"
    web = resolus["agents"]["web"]
    assert web["nom"] == "Chercheur web" and web["mots_max"] == 150
    assert web["sources"] == ["internet"]
    assert web["modele"] == "automatique"
    assert reglages_mod.resoudre(
        {"agents": {"web": {"mots_max": 1501}}})["agents"]["web"][
            "mots_max"] == 150


def test_reglages_retour_original_efface():
    changements = reglages_mod.appliquer({}, ("agents", "web", "nom"),
                                         "Mon chercheur")
    assert changements == {"agents": {"web": {"nom": "Mon chercheur"}}}
    changements = reglages_mod.appliquer(
        changements, ("agents", "web", "nom"), "Chercheur web")
    assert changements == {}                    # retour = effacer
    changements = reglages_mod.appliquer(
        {"monnaie": "EUR", "agents": {"web": {"actif": False}}},
        "mode_chat", "demande")
    assert reglages_mod.revenir_original(changements, "web") == {
        "monnaie": "EUR", "mode_chat": "demande"}


# ── faux modèle, fausse horloge, faux slots ──────────────────────────────────
class Horloge:
    def __init__(self):
        self.t = 1000.0
        self.verrou = threading.Lock()

    def __call__(self):
        with self.verrou:
            return self.t

    def avancer(self, secondes):
        with self.verrou:
            self.t += secondes


class Slot:
    def __init__(self, fournisseur_id, label, fournisseur, cle="cle-exemple",
                 local=False):
        self.fournisseur_id = fournisseur_id
        self.label = label
        self.fournisseur = fournisseur
        self.api_key = cle
        self.api_base = None
        self.litellm_model = f"{fournisseur_id}/{label}"
        self.local = local


def slots_tous():
    return [
        Slot("opencode", "deepseek-v4.1-flash", "OpenCodeGo"),
        Slot("opencode", "minimax-m3", "OpenCodeGo"),
        Slot("deepseek", "deepseek-flash", "DeepSeek"),
        Slot("openrouter", "deepseek/deepseek-v4.1-flash-1214",
             "OpenRouter"),
        Slot("openrouter", "minimax/minimax-m3", "OpenRouter"),
    ]


def reponse(contenu="RÉPONSE : exemple.\nPREUVES : lien exemple.",
            appels=(), usage=None):
    return {"contenu": contenu, "appels_outils": list(appels),
            "usage": {"entree": 100, "sortie": 50, "cache": 0,
                      "cout_api": 0.01} if usage is None else usage}


class FauxModele:
    """Enregistre les appels ; le comportement est une fonction
    (slot, messages, outils) -> réponse, ou lève."""

    def __init__(self, comportement=None):
        self.appels = []
        self.verrou = threading.Lock()
        self.comportement = comportement or (
            lambda slot, messages, outils: reponse())

    def __call__(self, slot, messages, outils, delai_s, catalogue=None):
        with self.verrou:
            self.appels.append({
                "ref": moteur_mod.ref_de_slot(slot),
                "messages": [dict(m) for m in messages],
                "outils": [o["function"]["name"] for o in outils],
                "delai": delai_s})
        return self.comportement(slot, messages, outils)


def moteur(faux, horloge=None, evenements=None):
    return moteur_mod.MoteurAgents(
        appel_modele=faux, horloge=horloge or Horloge(),
        date_jour=lambda: "2 janvier 2027",
        sur_evenement=evenements.append if evenements is not None else None)


def demande(agent="web", mission="Question exemple ?", titre="Exemple"):
    return {"agent": agent, "titre": titre, "mission": mission}


def attendre_condition(condition, delai=5.0):
    fin = time.time() + delai
    while time.time() < fin:
        if condition():
            return True
        time.sleep(0.005)
    return condition()


# ── rapide, messages, coût ───────────────────────────────────────────────────
def test_agent_rapide_rendu_tout_de_suite():
    horloge = Horloge()
    faux = FauxModele()
    groupe = moteur(faux, horloge).lancer(
        [demande()], reglages_mod.resoudre({}), slots_tous(),
        mode="agent", fournisseur_sam="OpenCodeGo")
    resultat = groupe.attendre(5)
    assert resultat["etat"] == "fini"
    agent = resultat["resultats"][0]
    assert agent["etat"] == "fini" and "RÉPONSE" in agent["resume"]
    assert agent["duree_s"] == 0.0          # aucune attente ajoutée
    assert agent["modele"] == "opencode/deepseek-v4.1-flash"
    assert agent["cout"] == pytest.approx(0.01)
    messages = faux.appels[0]["messages"]
    assert messages[0]["role"] == "system"
    assert "RÈGLES DE L'APPLICATION" in messages[0]["content"]
    assert messages[-1] == {"role": "user",
                            "content": "Question exemple ?"}


def test_cout_inconnu_jamais_zero():
    faux = FauxModele(lambda s, m, o: reponse(usage={}))
    # usage vide mais présent : cout_api absent, pas de fonction de coût
    faux2 = FauxModele(lambda s, m, o: {"contenu": "RÉPONSE : x.",
                                        "appels_outils": [],
                                        "usage": None})
    groupe = moteur(faux2).lancer([demande()], reglages_mod.resoudre({}),
                                  slots_tous())
    assert groupe.attendre(5)["resultats"][0]["cout"] is None


def test_resume_trop_long_coupe():
    faux = FauxModele(lambda s, m, o: reponse(" ".join(["mot"] * 300)))
    groupe = moteur(faux).lancer([demande()], reglages_mod.resoudre({}),
                                 slots_tous())
    resume = groupe.attendre(5)["resultats"][0]["resume"]
    assert resume.endswith("(coupé)") and len(resume.split()) == 181


def test_verificateur_recoit_reponse_et_preuves():
    faux = FauxModele(lambda s, m, o: reponse("RIEN À CORRIGER"))
    groupe = moteur(faux).lancer(
        [{"agent": "verificateur", "titre": "Contrôle",
          "mission": "Question exemple ?",
          "reponse_prevue": "Total : 100 exemple.",
          "preuves": "Prix exemple : 100."}],
        reglages_mod.resoudre({}), slots_tous())
    resultat = groupe.attendre(5)
    assert resultat["resultats"][0]["modele"] == "opencode/minimax-m3"
    assert faux.appels[0]["outils"] == ["calculer", "calcul_batteries"]
    mission = faux.appels[0]["messages"][-1]["content"]
    assert "RÉPONSE PRÉVUE" in mission and "PREUVES" in mission


# ── places chez les fournisseurs ─────────────────────────────────────────────
def _bloques(noms):
    """Modèle qui bloque chaque mission jusqu'à son événement."""
    evenements = {nom: threading.Event() for nom in noms}
    demarres = []

    def comportement(slot, messages, outils):
        mission = messages[-1]["content"]
        for nom, evenement in evenements.items():
            if nom in mission:
                demarres.append(nom)
                evenement.wait(10)
        return reponse()

    return FauxModele(comportement), evenements, demarres


def test_places_mode_agent_sam_compte():
    faux, evenements, _ = _bloques(["A", "B", "C"])
    groupe = moteur(faux).lancer(
        [demande(mission=f"Mission {n}", titre=n) for n in "ABC"],
        reglages_mod.resoudre({}), slots_tous(), mode="agent",
        fournisseur_sam="OpenCodeGo")
    assert attendre_condition(lambda: len(faux.appels) == 3)
    refs = sorted(a["ref"] for a in faux.appels)
    # SAM compte chez OpenCode : 1 agent là, les 2 autres chez DeepSeek.
    assert refs == ["deepseek/deepseek-flash"] * 2 + \
        ["opencode/deepseek-v4.1-flash"]
    for evenement in evenements.values():
        evenement.set()
    assert groupe.attendre(5)["etat"] == "fini"


def test_places_mode_chat_sam_ne_compte_pas():
    faux, evenements, _ = _bloques(["A", "B", "C"])
    groupe = moteur(faux).lancer(
        [demande(mission=f"Mission {n}", titre=n) for n in "ABC"],
        reglages_mod.resoudre({}), slots_tous(), mode="chat",
        fournisseur_sam="OpenCodeGo")
    assert attendre_condition(lambda: len(faux.appels) == 3)
    refs = sorted(a["ref"] for a in faux.appels)
    assert refs == ["deepseek/deepseek-flash"] + \
        ["opencode/deepseek-v4.1-flash"] * 2
    for evenement in evenements.values():
        evenement.set()
    assert groupe.attendre(5)["etat"] == "fini"


def test_un_seul_fournisseur_troisieme_attend_et_garde_ses_5_minutes():
    horloge = Horloge()
    faux, evenements, demarres = _bloques(["A", "B", "C"])
    slots = [Slot("opencode", "deepseek-v4.1-flash", "OpenCodeGo")]
    groupe = moteur(faux, horloge).lancer(
        [demande(mission=f"Mission {n}", titre=n) for n in "ABC"],
        reglages_mod.resoudre({}), slots, mode="chat")
    assert attendre_condition(lambda: len(faux.appels) == 2)
    etats = sorted(l["etat"] for l in groupe.etat()["lignes"])
    assert etats == ["en_attente", "travaille", "travaille"]
    evenements["A"].set()
    evenements["B"].set()
    assert attendre_condition(lambda: len(faux.appels) == 3)
    # Il attendait sa place : la règle des 30 s du dernier ne le vise pas.
    horloge.avancer(100)
    time.sleep(0.1)
    ligne_c = [l for l in groupe.etat()["lignes"]
               if l["titre"] == "C"][0]
    assert ligne_c["etat"] == "travaille"
    evenements["C"].set()
    assert groupe.attendre(5)["etat"] == "fini"


def test_3_simultanes_sur_un_groupe_de_4():
    faux, evenements, _ = _bloques(["A", "B", "C", "D"])
    groupe = moteur(faux).lancer(
        [demande(mission=f"Mission {n}", titre=n) for n in "ABCD"],
        reglages_mod.resoudre({}), slots_tous(), mode="chat")
    assert attendre_condition(lambda: len(faux.appels) == 3)
    etats = sorted(l["etat"] for l in groupe.etat()["lignes"])
    assert etats == ["en_attente", "travaille", "travaille", "travaille"]
    for evenement in evenements.values():
        evenement.set()
    resultat = groupe.attendre(5)
    assert [r["etat"] for r in resultat["resultats"]] == ["fini"] * 4


def test_sans_cle_ignore_et_modele_choisi_local():
    slots = slots_tous()
    slots[0].api_key = ""                       # OpenCode sans clé
    faux = FauxModele()
    groupe = moteur(faux).lancer([demande()], reglages_mod.resoudre({}),
                                 slots)
    assert groupe.attendre(5)["resultats"][0]["modele"] == \
        "deepseek/deepseek-flash"
    # Modèle local : seulement si l'utilisateur l'a choisi.
    resolus = reglages_mod.resoudre(
        {"agents": {"web": {"modele": "ollama/modele-exemple"}}})
    slots = slots_tous() + [Slot("ollama", "modele-exemple", "Ollama",
                                 cle="", local=True)]
    groupe = moteur(FauxModele()).lancer([demande()], resolus, slots)
    assert groupe.attendre(5)["resultats"][0]["modele"] == \
        "ollama/modele-exemple"


# ── limites du groupe ────────────────────────────────────────────────────────
def test_limites_refusees():
    m = moteur(FauxModele())
    resolus = reglages_mod.resoudre({})
    with pytest.raises(moteur_mod.ErreurAgents):
        m.lancer([demande()] * 5, resolus, slots_tous())
    with pytest.raises(moteur_mod.ErreurAgents):
        m.lancer([demande()] * 3, resolus, slots_tous(), mode="chat",
                 demande_claire=False)
    with pytest.raises(moteur_mod.ErreurAgents):
        m.lancer([demande("verificateur")], resolus, slots_tous(),
                 mode="chat", demande_claire=False)
    demande_seule = reglages_mod.resoudre({"mode_chat": "demande"})
    with pytest.raises(moteur_mod.ErreurAgents):
        m.lancer([demande()], demande_seule, slots_tous(), mode="chat",
                 demande_claire=False)
    with pytest.raises(moteur_mod.ErreurAgents):
        m.lancer([demande("inconnu")], resolus, slots_tous())
    eteint = reglages_mod.resoudre(
        {"agents": {"web": {"actif": False}}})
    with pytest.raises(moteur_mod.ErreurAgents):
        m.lancer([demande()], eteint, slots_tous())
    with pytest.raises(moteur_mod.ErreurAgents):
        m.lancer([demande()], resolus, slots_tous(), tour_resultat=True)
    with pytest.raises(moteur_mod.ErreurAgents):
        m.lancer([demande("verificateur")], resolus, slots_tous(),
                 tour_resultat=True, deja_lances=4)
    groupe = m.lancer([demande("verificateur")], resolus, slots_tous(),
                      tour_resultat=True, deja_lances=3)
    assert groupe.attendre(5)["etat"] == "fini"


def test_un_seul_groupe_a_la_fois():
    faux, evenements, _ = _bloques(["A"])
    m = moteur(faux)
    groupe = m.lancer([demande(mission="Mission A")],
                      reglages_mod.resoudre({}), slots_tous())
    assert attendre_condition(lambda: len(faux.appels) == 1)
    with pytest.raises(moteur_mod.ErreurAgents):
        m.lancer([demande()], reglages_mod.resoudre({}), slots_tous())
    evenements["A"].set()
    assert groupe.attendre(5)["etat"] == "fini"
    groupe2 = m.lancer([demande()], reglages_mod.resoudre({}),
                       slots_tous())
    assert groupe2.attendre(5)["etat"] == "fini"


# ── délais : 4 min 15, 5 min, dernier 30 s ───────────────────────────────────
def test_a_4min15_resume_demande_sans_outil():
    horloge = Horloge()
    appels = []

    def comportement(slot, messages, outils):
        appels.append(([o["function"]["name"] for o in outils],
                       [m["content"] for m in messages]))
        if len(appels) == 1:
            horloge.avancer(260)        # passé 4 min 15
            return reponse("", appels=[{
                "id": "1", "nom": "calculer",
                "arguments": {"expression": "1+1"}}])
        return reponse("RÉPONSE : avec ce que j'ai.")

    groupe = moteur(FauxModele(comportement), horloge).lancer(
        [demande()], reglages_mod.resoudre({}), slots_tous())
    resultat = groupe.attendre(5)
    assert resultat["resultats"][0]["etat"] == "fini"
    assert appels[1][0] == []                       # plus aucun outil
    assert any("résumé maintenant" in c for c in appels[1][1] if c)


def test_a_5_minutes_coupe_avec_sources():
    horloge = Horloge()
    appels = []

    def comportement(slot, messages, outils):
        appels.append(1)
        if len(appels) == 1:
            return reponse("", appels=[{
                "id": "1", "nom": "documents_chercher",
                "arguments": {"question": "exemple"}}])
        horloge.avancer(301)            # passé 5 min pendant l'appel
        return reponse("RÉPONSE : trop tard.")

    def contexte(demande_, reglage):
        return outils.ContexteOutils(
            "corpus", ("documents",), noms_clients=[],
            injections={"documents_chercher": lambda q: [
                {"fichier": "manuel.txt", "page": 3, "section": "",
                 "extrait": "passage exemple"}]})

    groupe = moteur(FauxModele(comportement), horloge).lancer(
        [demande("corpus")], reglages_mod.resoudre({}), slots_tous(),
        contexte_par_agent=contexte)
    agent = groupe.attendre(5)["resultats"][0]
    assert agent["etat"] == "pas_fini"
    assert agent["resume"] == ""                    # réponse tardive jetée
    assert agent["sources"][0]["titre"] == "manuel.txt"


def test_dernier_du_groupe_30_secondes_puis_coupe():
    horloge = Horloge()
    evenements = []
    bloque = threading.Event()

    def comportement(slot, messages, outils):
        if "Mission B" in messages[-1]["content"]:
            bloque.wait(10)
            return reponse("RÉPONSE : trop tard.")
        return reponse()

    groupe = moteur(FauxModele(comportement), horloge,
                    evenements).lancer(
        [demande(mission="Mission A", titre="A"),
         demande(mission="Mission B", titre="B")],
        reglages_mod.resoudre({}), slots_tous(), mode="chat")
    assert attendre_condition(
        lambda: [l["etat"] for l in groupe.etat()["lignes"]]
        == ["fini", "travaille"])
    time.sleep(0.3)                     # la règle du dernier s'applique
    horloge.avancer(31)                 # 30 s du dernier écoulées
    time.sleep(0.05)
    assert groupe.etat()["lignes"][1]["etat"] == "travaille"
    horloge.avancer(45)                 # résumé demandé, puis coupe
    resultat = groupe.attendre(5)
    assert resultat["resultats"][1]["etat"] == "pas_fini"
    nb_evenements = len(evenements)
    bloque.set()                        # réponse tardive : rien ne rend
    time.sleep(0.2)
    assert len(evenements) == nb_evenements


# ── panne, secours, forfait ──────────────────────────────────────────────────
def test_panne_bascule_secours_et_ligne_forfait_une_fois():
    def comportement(slot, messages, outils):
        if slot.fournisseur == "OpenCodeGo":
            raise RuntimeError("insufficient balance, quota exceeded")
        return reponse()

    faux = FauxModele(comportement)
    m = moteur(faux)
    off_sam = set()
    groupe = m.lancer([demande()], reglages_mod.resoudre({}),
                      slots_tous(), fournisseurs_off=off_sam)
    resultat = groupe.attendre(5)
    agent = resultat["resultats"][0]
    assert agent["etat"] == "fini"
    assert agent["modele"] == "deepseek/deepseek-flash"
    assert resultat["ligne_forfait"] == \
        "Forfait OpenCode épuisé, les agents passent sur DeepSeek."
    assert off_sam == set()             # SAM n'est pas désactivé
    # État des agents à part : le groupe suivant saute OpenCode.
    groupe2 = m.lancer([demande()], reglages_mod.resoudre({}),
                       slots_tous())
    assert groupe2.attendre(5)["resultats"][0]["modele"] == \
        "deepseek/deepseek-flash"


def test_reponse_vide_deuxieme_essai_meme_modele():
    appels = []

    def comportement(slot, messages, outils):
        appels.append(moteur_mod.ref_de_slot(slot))
        return reponse("") if len(appels) == 1 else reponse()

    groupe = moteur(FauxModele(comportement)).lancer(
        [demande()], reglages_mod.resoudre({}), slots_tous())
    assert groupe.attendre(5)["resultats"][0]["etat"] == "fini"
    assert appels == ["opencode/deepseek-v4.1-flash"] * 2


def test_aucun_modele_disponible_echoue_clairement():
    groupe = moteur(FauxModele()).lancer(
        [demande()], reglages_mod.resoudre({}), [])
    agent = groupe.attendre(5)["resultats"][0]
    assert agent["etat"] == "echoue"
    assert "aucun modèle" in agent["raison"]
    assert agent["cout"] == 0.0         # aucun appel : zéro connu


# ── outils dans la boucle ────────────────────────────────────────────────────
def test_12_outils_au_plus_puis_resume():
    appels = []

    def comportement(slot, messages, outils):
        appels.append([o["function"]["name"] for o in outils])
        if outils:
            return reponse("", appels=[{
                "id": str(len(appels)), "nom": "calculer",
                "arguments": {"expression": "1+1"}}])
        return reponse("RÉPONSE : fini.")

    groupe = moteur(FauxModele(comportement)).lancer(
        [demande("verificateur")], reglages_mod.resoudre({}),
        slots_tous())
    assert groupe.attendre(5)["resultats"][0]["etat"] == "fini"
    assert len(appels) == 13            # 12 outils + le résumé
    assert appels[-1] == []


def test_agent_ne_peut_pas_appeler_un_agent():
    appels = []

    def comportement(slot, messages, outils):
        appels.append(messages)
        if len(appels) == 1:
            return reponse("", appels=[{
                "id": "1", "nom": "agents_lancer",
                "arguments": {"demandes": []}}])
        return reponse("RÉPONSE : sans agent.")

    groupe = moteur(FauxModele(comportement)).lancer(
        [demande()], reglages_mod.resoudre({}), slots_tous())
    assert groupe.attendre(5)["resultats"][0]["etat"] == "fini"
    outil = [m for m in appels[1] if m["role"] == "tool"][0]
    assert outil["content"].startswith("Refusé")


# ── arrêter, répondre maintenant ─────────────────────────────────────────────
def test_arreter_puis_reponse_tardive_rien():
    evenements = []
    faux, blocages, _ = _bloques(["A"])
    groupe = moteur(faux, evenements=evenements).lancer(
        [demande(mission="Mission A")], reglages_mod.resoudre({}),
        slots_tous())
    assert attendre_condition(lambda: len(faux.appels) == 1)
    groupe.arreter()
    resultat = groupe.attendre(5)
    assert resultat["etat"] == "arrete"
    assert resultat["resultats"][0]["etat"] == "arrete"
    nb = len(evenements)
    blocages["A"].set()
    time.sleep(0.2)
    assert len(evenements) == nb


def test_repondre_maintenant_garde_ce_qui_est_pret():
    faux, blocages, _ = _bloques(["B"])

    def comportement(slot, messages, outils):
        if "Mission B" in messages[-1]["content"]:
            blocages["B"].wait(10)
        return reponse()

    groupe = moteur(FauxModele(comportement)).lancer(
        [demande(mission="Mission A", titre="A"),
         demande(mission="Mission B", titre="B")],
        reglages_mod.resoudre({}), slots_tous(), mode="chat")
    assert attendre_condition(
        lambda: groupe.etat()["lignes"][0]["etat"] == "fini")
    groupe.repondre_maintenant()
    resultat = groupe.attendre(5)
    assert resultat["etat"] == "repondre_maintenant"
    assert resultat["resultats"][0]["etat"] == "fini"
    assert resultat["resultats"][1]["etat"] == "pas_fini"
    blocages["B"].set()


def test_fournisseur_coupe_revient_apres_la_cle_ou_trente_minutes():
    """Défaut signalé le 2/01 : clé refusée ou solde épuisé écartait le
    fournisseur jusqu'au redémarrage."""
    class Refus(Exception):
        status_code = 402
    panne = [True]

    def comportement(slot, messages, outils):
        if panne[0] and slot.fournisseur == "OpenCodeGo":
            raise Refus("insufficient balance")
        return reponse()
    horloge = Horloge()
    m = moteur(FauxModele(comportement), horloge)

    def fournisseur():
        return m.lancer([demande()], reglages_mod.resoudre({}), slots_tous()
                        ).attendre(5)["resultats"][0]["fournisseur"]
    assert fournisseur() == "DeepSeek"
    panne[0] = False
    assert fournisseur() == "DeepSeek"          # pas réessayé tout de suite
    m.oublier_fournisseurs("OpenCodeGo")
    assert fournisseur() == "OpenCodeGo"
    panne[0] = True
    assert fournisseur() == "DeepSeek"
    panne[0] = False
    horloge.avancer(moteur_mod.PAUSE_COUPURE + 1)
    assert fournisseur() == "OpenCodeGo"
