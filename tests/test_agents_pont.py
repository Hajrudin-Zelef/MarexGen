"""Lot 19-51 partie B : pont des agents.

Faux modèle d'agents, faux SAM, aucun réseau, exemples inventés.
Couvre l'appel dans la garde, le mode Chat en attente, l'arrière-plan
mode Agent (autre discussion, tour discret, message pendant, boutons,
discussion supprimée, fermée/rouverte), le contrôle des chiffres,
les non-lus et les réglages.
"""
import json
import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import agent_chat  # noqa: E402
import bridge_pont_agents as pont_agents  # noqa: E402
import preuves as controle_preuves  # noqa: E402
from bridge import Pont  # noqa: E402
from bridge_sessions import Sessions  # noqa: E402
from bridge_settings import Parametres, valider_parametres  # noqa: E402
from tests.bridge_boucle import Pont as Harnais, authentifier  # noqa: E402


# ── faux modèle d'agents et faux slots ──────────────────────────────────────
def slots_agents():
    def slot(label, litellm, fournisseur, fid):
        s = agent_chat.Slot(label, litellm, fournisseur, "cle-exemple")
        s.fournisseur_id = fid
        s.fenetre = 100000
        return s
    return [
        slot("deepseek-v4.1-flash", "opencode/deepseek-v4.1-flash",
             "OpenCodeGo", "opencode"),
        slot("minimax-m3", "opencode/minimax-m3", "OpenCodeGo", "opencode"),
        slot("deepseek-flash", "deepseek/deepseek-flash",
             "DeepSeek", "deepseek"),
        slot("deepseek/deepseek-v4.1-flash-1214",
             "openrouter/deepseek/deepseek-v4.1-flash-1214",
             "OpenRouter", "openrouter"),
        slot("minimax/minimax-m3", "openrouter/minimax/minimax-m3",
             "OpenRouter", "openrouter"),
    ]


class FauxModeleAgents:
    """Répond selon la mission : BLOQUE attend, sinon résumé inventé
    avec un prix connu. Enregistre les appels."""

    def __init__(self, contenu=None, bloquer=False):
        self.contenu = contenu or (
            "RÉPONSE : le modèle EXEMPLE-10K coûte 1 250 000 FCFA, "
            "livraison le 12/03/2027.\n"
            "PREUVES : https://exemple.invalid/prix du 01/03/2027.\n"
            "CONFIANCE : forte.\nMANQUE : rien.")
        self.bloquer = bloquer
        self.relacher = threading.Event()
        self.appels = []

    def __call__(self, slot, messages, outils, delai_s, catalogue=None):
        texte = "\n".join(str(m.get("content") or "") for m in messages)
        self.appels.append((slot.label, texte))
        if self.bloquer or "BLOQUE" in texte:
            self.relacher.wait(timeout=10)
        contenu = self.contenu
        if "vérificateur" in texte.lower() or "verificateur" in texte.lower():
            contenu = "RIEN À CORRIGER"
        return {"contenu": contenu, "appels_outils": [],
                "usage": {"entree": 100, "sortie": 50, "cache": 0,
                          "cout_api": 0.01}}


class FauxComputer:
    def __init__(self):
        self.executes = []

    def run(self, langage, code, stream=False, display=False):
        self.executes.append((langage, code))
        sortie = [{"type": "console", "format": "output",
                   "content": "fait\n"}]
        return iter(sortie) if stream else sortie

    def stop(self):
        pass

    def terminate(self):
        pass


def faire_pont(tmp_path, mode="agent", demande="Trouve un prix",
               agents=None, modele=None, parametres_agents=None):
    emis = []
    computer = FauxComputer()
    interpreter = SimpleNamespace(messages=[], system_message="",
                                  computer=computer)
    pont = Pont(lambda: None, emis.append, {
        "interpreter": interpreter,
        "sessions": Sessions(str(tmp_path / "sessions")),
        "parametres": Parametres(str(tmp_path / "parametres.json")),
        "dossier_app": str(tmp_path / "app"),
        "planificateur": False,
        "configurer": False,
        "agents_appel_modele": modele or FauxModeleAgents(),
    })
    pont.authentifie = True
    pont.parametres["mode_agent"] = mode
    if parametres_agents is not None:
        pont.parametres["agents"] = parametres_agents
    pont.mode_tour = mode
    pont.tour_actif = True
    slots = slots_agents()
    pont.etat = SimpleNamespace(
        slots=slots, fournisseurs_off={}, annule=threading.Event(),
        chaine=lambda: slots, appels=[], utilises=[],
        code_execute=False, t_tour=time.time())
    session = pont.sessions.creer()
    session["titre"] = "Discussion exemple"
    pont.sessions.sauver(session)
    pont.session_active = session
    pont.historique = []
    pont._agents_tour_debut(demande)
    pont.emis = emis
    return pont


def attendre(condition, delai=5):
    fin = time.time() + delai
    while time.time() < fin:
        if condition():
            return True
        time.sleep(0.01)
    return False


def sortie_bloc(pont, code):
    pont.garde_ecriture(code, "python")
    morceaux = list(pont.interpreter.computer.run(
        "python", code, stream=True))
    return "".join(str(m.get("content") or "") for m in morceaux)


APPEL = ('agents_lancer([{"agent": "acheteur", "titre": "Prix exemple",'
         ' "mission": "Trouve le prix de EXEMPLE-10K."}])')


# ── fonctions pures ─────────────────────────────────────────────────────────
def test_demande_claire_et_faux_positifs():
    for texte in ("Utilise les agents pour comparer",
                  "lance l'agent prix sur ce modèle",
                  "Fais vérifier ce devis",
                  "demande au vérificateur de relire",
                  "cherche avec les agents en parallèle"):
        assert pont_agents.demande_claire_agents(texte), texte
    for texte in ("L'agent commercial passe demain",
                  "un agent de sécurité est à l'entrée",
                  "l'agent antivirus est à jour",
                  "qu'est-ce qu'un agent immobilier ?",
                  "le prix de cet onduleur ?"):
        assert not pont_agents.demande_claire_agents(texte), texte


def test_controle_auto_requis():
    assert pont_agents.controle_auto_requis("Prépare un devis")
    assert pont_agents.controle_auto_requis(
        "calcul d'énergie pour l'onduleur")
    assert pont_agents.controle_auto_requis("étudie cet appel d'offres")
    assert pont_agents.controle_auto_requis(
        "configuration réseau du routeur")
    assert not pont_agents.controle_auto_requis("quel temps fait-il ?")


def test_analyser_appel_bloc_seul_et_pieges():
    ok = pont_agents.analyser_appel_agents(APPEL)
    assert ok["demandes"][0]["agent"] == "acheteur"
    assert pont_agents.analyser_appel_agents("print('bonjour')") is None
    melange = pont_agents.analyser_appel_agents(
        "print(1)\n" + APPEL)
    assert "seul dans son bloc" in melange["erreur"]
    piege = pont_agents.analyser_appel_agents(
        'agents_lancer([{"agent": "web", "titre": "x",'
        ' "mission": __import__("os").getcwd()}])')
    assert "erreur" in piege
    variable = pont_agents.analyser_appel_agents(
        'agents_lancer([{"agent": "web", "titre": "x",'
        ' "mission": question}])')
    assert "erreur" in variable
    champ = pont_agents.analyser_appel_agents(
        'agents_lancer([{"agent": "web", "titre": "x",'
        ' "mission": "y", "commande": "rm"}])')
    assert "Champ inconnu" in champ["erreur"]
    long = pont_agents.analyser_appel_agents(
        'agents_lancer([{"agent": "web", "titre": "' + "x" * 61
        + '", "mission": "y"}])')
    assert "Titre trop long" in long["erreur"]


def test_ecarts_chiffres_formats_totaux_dates():
    preuves = ["Prix : 1 250 000 FCFA pour 2 pièces, "
               "soit 625000 XOF pièce. Livraison le 12/03/2027. "
               "Autre : 100 EUR."]
    # Mêmes écritures, total simple, quantité × prix : rien.
    assert controle_preuves.ecarts_chiffres(
        "Total 1.250.000 F CFA, livraison le 12 mars 2027.", preuves) == []
    assert controle_preuves.ecarts_chiffres(
        "2 × 625 000 FCFA = 1 250 000 FCFA.", preuves) == []
    # Inventés : signalés. Espace insécable comprise.
    ecarts = controle_preuves.ecarts_chiffres(
        "Prix 999\u00a0000 FCFA, livraison le 20/03/2027.", preuves)
    assert len(ecarts) == 2
    # Doute : montant sans monnaie, pourcentage, année seule.
    assert controle_preuves.ecarts_chiffres(
        "Environ 999000, soit 20 % de plus en 2027.", preuves) == []


# ── garde : bloc correct, mélangé, inconnu, éteint, piégé ───────────────────
def test_garde_bloc_correct_arriere_plan_jamais_execute(tmp_path):
    modele = FauxModeleAgents(bloquer=True)
    pont = faire_pont(tmp_path, modele=modele)
    sortie = sortie_bloc(pont, APPEL)
    assert sortie.startswith("Agents lancés : Acheteur")
    assert pont.interpreter.computer.executes == []   # jamais exécuté
    assert not [e for e in pont.emis
                if e.get("name") == "autorisation_demandee"]
    modele.relacher.set()
    groupe = pont.agents_groupe_courant
    resultat = groupe["groupe"].attendre(5)
    assert resultat["etat"] == "fini"
    # Groupe fini en arrière-plan : tour d'annonce en file.
    genre, charge, _ = pont.file_tours.get(timeout=5)
    assert genre == "agents_resultat"


def test_garde_melange_inconnu_eteint_piege(tmp_path):
    pont = faire_pont(tmp_path / "a")
    assert "seul dans son bloc" in sortie_bloc(pont, "print(1)\n" + APPEL)
    inconnu = ('agents_lancer([{"agent": "inconnu", "titre": "x",'
               ' "mission": "y"}])')
    assert "Agent inconnu" in sortie_bloc(pont, inconnu)
    piege = ('agents_lancer([{"agent": "web", "titre": "x",'
             ' "mission": eval("1")}])')
    assert "illisible" in sortie_bloc(pont, piege)
    assert pont.interpreter.computer.executes == []

    pont2 = faire_pont(tmp_path / "b",
                       parametres_agents={"agents": {
                           "acheteur": {"actif": False}}})
    assert "éteint" in sortie_bloc(pont2, APPEL)
    # Agent éteint : absent de la liste des allumés (l'exemple de
    # forme, lui, garde son texte).
    assert "Acheteur (acheteur)" not in pont2._agents_consigne_chef()


def test_garde_fichier_mission_verifie(tmp_path):
    pont = faire_pont(tmp_path, demande="Lis ce dossier")
    code = ('agents_lancer([{"agent": "lecteur", "titre": "Lecture",'
            ' "mission": "Lis le fichier.",'
            ' "fichier": "invente-exemple.pdf"}])')
    assert "Fichier refusé" in sortie_bloc(pont, code)
    # Chemin déjà cité par l'utilisateur : accepté.
    pont.interpreter.messages.append(
        {"role": "user", "content": "voici dossier-exemple.pdf"})
    code2 = code.replace("invente-exemple.pdf", "dossier-exemple.pdf")
    sortie = sortie_bloc(pont, code2)
    assert sortie.startswith(("Agents lancés", "[Résultats des agents"))


def test_interdits_resume_souris_licence(tmp_path):
    pont = faire_pont(tmp_path / "a")
    pont.souris_tour = True
    assert "souris" in sortie_bloc(pont, APPEL)
    pont.souris_tour = False
    # Synthèse et résumé du matin : refus définitif existant (Annule)
    # avant même la garde agents.
    pont.synthese_en_cours = True
    with pytest.raises(agent_chat.Annule):
        pont.garde_ecriture(APPEL, "python")
    pont.synthese_en_cours = False
    pont.tour_resume = True
    with pytest.raises(agent_chat.Annule):
        pont.garde_ecriture(APPEL, "python")
    pont.tour_resume = False
    pont.refus_licence = lambda categorie: "licence finie"
    assert "licence" in sortie_bloc(pont, APPEL)


# ── mode Chat : attente, limites, réglage demande ───────────────────────────
def test_chat_attente_resultat_et_notes(tmp_path):
    pont = faire_pont(tmp_path, mode="chat",
                      demande="Utilise les agents pour le prix")
    pont.messages_pendant_travail.append(
        {"texte": "et en TTC ?", "vocal": False, "id": 1,
         "injecte": False})
    sortie = sortie_bloc(pont, APPEL)
    assert "Résultats des agents" in sortie
    assert "1 250 000 FCFA" in sortie
    assert "et en TTC ?" in sortie      # message pendant l'attente lu
    assert pont.interpreter.computer.executes == []


def test_chat_sans_demande_deux_max_pas_verificateur(tmp_path):
    pont = faire_pont(tmp_path, mode="chat", demande="Quel prix ?")
    trois = ('agents_lancer(['
             '{"agent": "web", "titre": "a", "mission": "x"},'
             '{"agent": "corpus", "titre": "b", "mission": "y"},'
             '{"agent": "acheteur", "titre": "c", "mission": "z"}])')
    assert "2 agents au plus" in sortie_bloc(pont, trois)
    verif = ('agents_lancer([{"agent": "verificateur", "titre": "v",'
             ' "mission": "relis", "reponse_prevue": "brouillon",'
             ' "preuves": "preuves"}])')
    assert "pas de Vérificateur" in sortie_bloc(pont, verif)


def test_chat_reglage_seulement_demande(tmp_path):
    pont = faire_pont(tmp_path, mode="chat", demande="Quel prix ?",
                      parametres_agents={"mode_chat": "demande"})
    assert pont._agents_consigne_chef() == ""   # consigne absente
    assert "Seulement si je le demande" in sortie_bloc(pont, APPEL)
    pont._agents_tour_debut("Utilise les agents pour le prix")
    assert "AGENTS :" in pont._agents_consigne_chef()


def test_verificateur_attendu_sur_place_mode_agent(tmp_path):
    pont = faire_pont(tmp_path, demande="Prépare un devis")
    code = ('agents_lancer([{"agent": "verificateur", "titre": "Relire",'
            ' "mission": "Relis le devis.",'
            ' "reponse_prevue": "Total 1 250 000 FCFA.",'
            ' "preuves": "Prix 1 250 000 FCFA."}])')
    sortie = sortie_bloc(pont, code)
    assert "RIEN À CORRIGER" in sortie
    assert "corrections GRAVES" in sortie
    assert pont.file_tours.empty()       # pas de tour d'annonce en plus


# ── boutons : répondre maintenant, arrêter, tard ────────────────────────────
def test_boutons_repondre_arreter_tard(tmp_path):
    modele = FauxModeleAgents(bloquer=True)
    pont = faire_pont(tmp_path / "a", modele=modele)
    sortie_bloc(pont, APPEL)
    pont.commande_agents_repondre_maintenant(
        {"name": "agents_repondre_maintenant", "id": 1})
    genre, charge, _ = pont.file_tours.get(timeout=5)
    assert genre == "agents_resultat"
    contexte = pont.agents_groupes[charge]
    assert contexte["etat"] == "repondre_maintenant"
    # Tard : rien ne se passe.
    pont.commande_agents_arreter({"name": "agents_arreter", "id": 2})
    assert pont.emis[-1].get("deja_fini") is True
    modele.relacher.set()

    modele2 = FauxModeleAgents(bloquer=True)
    pont2 = faire_pont(tmp_path / "b", modele=modele2)
    sortie_bloc(pont2, APPEL)
    pont2.commande_agents_arreter({"name": "agents_arreter", "id": 3})
    assert attendre(lambda: any(
        e.get("name") == "agents_info"
        and e.get("texte") == "Agents arrêtés" for e in pont2.emis))
    assert pont2.file_tours.empty()      # aucun résultat annoncé
    modele2.relacher.set()


def test_chat_arreter_pendant_attente(tmp_path):
    modele = FauxModeleAgents(bloquer=True)
    pont = faire_pont(tmp_path, mode="chat",
                      demande="Utilise les agents", modele=modele)
    pont.garde_ecriture(APPEL, "python")
    resultat = {}
    fil = threading.Thread(
        target=lambda: resultat.setdefault(
            "sortie", pont._agents_attendre_sortie()), daemon=True)
    fil.start()
    time.sleep(0.2)
    pont.commande_agents_arreter({"name": "agents_arreter", "id": 1})
    fil.join(5)
    assert "Agents arrêtés" in resultat["sortie"]
    modele.relacher.set()


# ── non-lus ─────────────────────────────────────────────────────────────────
def test_non_lus_compteur_lecture_suppression_abime(tmp_path):
    pont = faire_pont(tmp_path)
    sid = pont.session_active["id"]
    pont.agents_fenetre = {"premier_plan": False, "page": "chat",
                           "discussion": sid}
    for attendu in (1, 2, 3):
        pont._non_lus_apres_reponse(sid)
        assert pont.non_lus_nombre(sid) == attendu
    entrees = pont._agents_liste_sessions(
        [{"id": sid, "titre": "x"}, {"id": "autre", "titre": "y"}])
    assert [e["non_lus"] for e in entrees] == [3, 0]   # ordre inchangé
    # Fenêtre au premier plan, discussion ouverte : lu.
    pont.commande_fenetre_etat({"name": "fenetre_etat", "id": 1,
                                "premier_plan": True, "page": "chat",
                                "discussion": sid})
    assert pont.non_lus_nombre(sid) == 0
    # Autre page affichée : non lu.
    pont.commande_fenetre_etat({"name": "fenetre_etat", "id": 2,
                                "premier_plan": True,
                                "page": "parametres", "discussion": sid})
    pont._non_lus_apres_reponse(sid)
    assert pont.non_lus_nombre(sid) == 1
    # Redémarrage : le nombre est gardé dans non_lus.json.
    pont2 = faire_pont(tmp_path)
    assert pont2.non_lus_nombre(sid) == 1
    pont2._agents_discussion_supprimee(sid)
    assert pont2.non_lus_nombre(sid) == 0
    # Fichier abîmé : zéro, sans erreur.
    (tmp_path / "app" / "non_lus.json").write_text("{ pas du json")
    pont3 = faire_pont(tmp_path)
    assert pont3.non_lus_nombre(sid) == 0


# ── réglages ────────────────────────────────────────────────────────────────
def test_reglages_agents_dans_parametres():
    valeurs = valider_parametres({"agents": {
        "monnaie": "EUR",
        "agents": {"acheteur": {"actif": False, "nom": "Prix"}},
        "pirate": 1}})
    assert valeurs["agents"] == {
        "monnaie": "EUR",
        "agents": {"acheteur": {"actif": False, "nom": "Prix"}}}
    assert valider_parametres({})["agents"] == {}
    assert valider_parametres({"agents": "nimporte"})["agents"] == {}


# ── fermée puis rouverte ────────────────────────────────────────────────────
def test_fermee_rouverte_ligne_et_note(tmp_path):
    modele = FauxModeleAgents(bloquer=True)
    pont = faire_pont(tmp_path, modele=modele)
    sid = pont.session_active["id"]
    sortie_bloc(pont, APPEL)
    assert (tmp_path / "app" / "agents_en_cours.json").exists()
    # Fermeture : le processus meurt, le fichier reste. Réouverture :
    pont2 = faire_pont(tmp_path)
    pont2.session_active = pont2.sessions.lire(sid)
    pont2.interpreter.messages = list(
        pont2.session_active.get("messages") or [])
    pont2._agents_retour_fermeture()
    assert not (tmp_path / "app" / "agents_en_cours.json").exists()
    session = pont2.sessions.lire(sid)
    assert any("arrêtés avec MarexGen" in str(m.get("content") or "")
               for m in session["messages"])
    assert pont2.agents_en_attente[sid]     # SAM le sait au prochain message
    assert pont2.agents_moteur.groupe_en_cours is None  # pas relancé
    modele.relacher.set()


def test_discussion_supprimee_groupe_arrete_jete(tmp_path):
    modele = FauxModeleAgents(bloquer=True)
    pont = faire_pont(tmp_path, modele=modele)
    sid = pont.session_active["id"]
    sortie_bloc(pont, APPEL)
    pont._agents_discussion_supprimee(sid)
    pont.sessions.supprimer(sid)
    modele.relacher.set()
    time.sleep(0.3)
    assert pont.file_tours.empty()
    assert pont.sessions.lire(sid) is None   # pas recréée
    assert pont._agents_blocs_discussion(sid) == []


# ── intégration boucle : faux SAM scripté ───────────────────────────────────
class FauxSAM:
    """SAM de test : scénario(texte, sam) rend des actions
    ("message", texte), ("code", code), ("attendre", événement)."""

    def __init__(self, scenario):
        self.messages = []
        self.system_message = ""
        self.computer = FauxComputer()
        self.scenario = scenario
        self.journal = []

    def liberer(self):
        pass

    def chat(self, texte, display=False, stream=True):
        self.messages.append({"role": "user", "type": "message",
                              "content": texte})
        self.journal.append(texte)
        final = []
        for action in self.scenario(texte, self):
            genre, valeur = action
            if genre == "attendre":
                valeur.wait(timeout=10)
            elif genre == "message":
                final.append(valeur)
                yield {"type": "message", "role": "assistant",
                       "start": True}
                yield {"type": "message", "role": "assistant",
                       "content": valeur}
                yield {"type": "message", "role": "assistant",
                       "end": True}
            elif genre == "code":
                yield {"type": "code", "format": "python", "start": True}
                yield {"type": "code", "format": "python",
                       "content": valeur}
                yield {"type": "code", "format": "python", "end": True}
                for morceau in self.computer.run(
                        "python", valeur, stream=True):
                    yield {"type": "console", "format": "output",
                           "content": morceau.get("content") or ""}
                    self.messages.append(
                        {"role": "computer", "type": "console",
                         "format": "output",
                         "content": morceau.get("content") or ""})
        self.messages.append({"role": "assistant", "type": "message",
                              "content": "\n".join(final)})


def demarrer_boucle(tmp_path, scenario, modele):
    sam = FauxSAM(scenario)
    p = Harnais(tmp_path / "sessions", interpreter=sam,
                slots=slots_agents(), agents_appel_modele=modele)
    p.demarrer()
    authentifier(p, 1)
    return p, sam


def test_arriere_plan_autre_discussion_tour_discret(tmp_path):
    modele = FauxModeleAgents(bloquer=True)
    retenir = threading.Event()

    def scenario(texte, sam):
        if texte.startswith(pont_agents.MARQUE_RESULTAT):
            return [("attendre", retenir),
                    ("message", "Résultat : Prix exemple\n"
                     "Le prix est 1 250 000 FCFA "
                     "(https://exemple.invalid/prix).")]
        if "devis" in texte:
            return [("code", APPEL),
                    ("message", "Je lance l'agent prix et je continue.")]
        return [("message", "Réponse à : " + texte)]

    p, sam = demarrer_boucle(tmp_path, scenario, modele)
    try:
        p.push({"name": "send", "id": 10,
                "texte": "Prépare un devis, utilise les agents"})
        fin = p.nom("tour_fin")
        discussion_a = fin["session"]
        p.nom("agents_etat", session=discussion_a)
        # L'utilisateur passe à une autre discussion.
        p.push({"name": "new_session", "id": 11})
        p.reponse(11)
        p.push({"name": "send", "id": 12, "texte": "autre question"})
        fin_b = p.attendre(
            lambda e: e.get("name") == "tour_fin"
            and e.get("session") != discussion_a)[0]
        discussion_b = fin_b["session"]
        p.push({"name": "fenetre_etat", "id": 13,
                "premier_plan": False, "page": "chat",
                "discussion": discussion_b})
        p.reponse(13)
        tours_fin_avant = sum(1 for e in p.evenements()
                              if e.get("name") == "tour_fin")
        modele.relacher.set()
        # Tour d'annonce discret : il démarre sans événement de tour.
        echeance = time.monotonic() + 5
        while not any(t.startswith(pont_agents.MARQUE_RESULTAT)
                      for t in sam.journal):
            assert time.monotonic() < echeance
            time.sleep(0.005)
        texte_resultat = [t for t in sam.journal
                          if t.startswith(pont_agents.MARQUE_RESULTAT)][0]
        # Contrôle automatique (devis) : instruction Vérificateur.
        assert "Vérificateur" in texte_resultat
        assert "1 250 000 FCFA" in texte_resultat
        # Message envoyé pendant le tour discret : file normale.
        p.push({"name": "send", "id": 14,
                "texte": "question pendant le résultat"})
        time.sleep(0.3)
        assert not any("question pendant" in t for t in sam.journal)
        retenir.set()
        pret = p.nom("agents_resultat_pret", session=discussion_a)
        assert pret["texte"] == "Résultat prêt : Prix exemple"
        # Le message en file est ensuite traité dans sa discussion.
        p.attendre(lambda e: e.get("name") == "tour_fin"
                   and e.get("session") == discussion_b
                   and e is not fin_b)
        # Aucun tour_fin pour le tour discret, non-lus +1 sur A.
        assert sum(1 for e in p.evenements()
                   if e.get("name") == "tour_fin") \
            == tours_fin_avant + 1
        p.push({"name": "list_sessions", "id": 15})
        liste = p.reponse(15)["sessions"]
        par_id = {s["id"]: s for s in liste}
        assert par_id[discussion_a]["non_lus"] == 1
        # Coût compté dans la discussion d'origine.
        session_a = p.injection["sessions"].lire(discussion_a)
        assert session_a["compteur"]["cout"] == pytest.approx(0.03)  # correction + relecture
        # Réouverture : bloc persistant + réponse Résultat.
        p.push({"name": "open_session", "id": 16,
                "session": discussion_a})
        chargee = p.nom("session_chargee", session=discussion_a)
        assert len(chargee["agents_blocs"]) == 1
        assert chargee["agents_blocs"][0]["etat"] == "fini"
        assert sam.computer.executes == []   # jamais exécuté
    finally:
        modele.relacher.set()
        retenir.set()
        p.fermer()


def test_chiffres_correction_une_fois_sources_meta(tmp_path):
    def scenario(texte, sam):
        if "Contrôle de l'appli" in texte or \
                texte.startswith(pont_agents.MARQUE_RESULTAT):
            return [("message", "Le prix est 1 250 000 FCFA "
                     "(https://exemple.invalid/prix), "
                     "livraison le 12/03/2027.")]
        return [("code", APPEL),
                ("message", "Le prix est 999 000 FCFA.")]

    p, sam = demarrer_boucle(tmp_path, scenario, FauxModeleAgents())
    try:
        # Mode Chat : SAM attend les résultats sur place, le contrôle
        # des chiffres a ses preuves à coup sûr.
        p.push({"name": "settings_set", "id": 9,
                "cle": "mode_agent", "valeur": "chat"})
        p.reponse(9)
        p.push({"name": "send", "id": 10,
                "texte": "Utilise les agents : quel prix ?"})
        correction = p.nom("agents_correction")
        assert correction["raison"] == "chiffres"
        fin = p.nom("tour_fin")
        assert fin["meta"]["agents_cout_total"] == pytest.approx(0.02)   # une relecture par l'agent
        assert any("exemple.invalid" in str(s.get("url") or "")
                   for s in fin["meta"].get("sources") or [])
        session = p.injection["sessions"].lire(fin["session"])
        reponses = [m.get("content") or "" for m in session["messages"]
                    if m.get("role") == "assistant"]
        assert not any("999 000" in r for r in reponses)
        assert any("1 250 000" in r for r in reponses)
    finally:
        p.fermer()


def test_agents_dits_lances_sans_fait_corrige(tmp_path):
    def scenario(texte, sam):
        if "Contrôle de l'appli" in texte:
            return [("message", "Pardon : je n'ai rien lancé. "
                     "Le prix connu est 1 250 000 FCFA.")]
        return [("message", "J'ai lancé les agents, ils cherchent.")]

    p, sam = demarrer_boucle(tmp_path, scenario, FauxModeleAgents())
    try:
        p.push({"name": "send", "id": 10, "texte": "Quel prix ?"})
        correction = p.nom("agents_correction")
        assert correction["raison"] == "agents_inventes"
        fin = p.nom("tour_fin")
        session = p.injection["sessions"].lire(fin["session"])
        reponses = [m.get("content") or "" for m in session["messages"]
                    if m.get("role") == "assistant"]
        assert not any("ils cherchent" in r for r in reponses)
    finally:
        p.fermer()


def test_deux_missions_au_meme_agent_gardent_deux_resultats(tmp_path):
    modele = FauxModeleAgents()
    base = modele.__call__

    def appel(slot, messages, outils, delai_s, catalogue=None):
        rendu = base(slot, messages, outils, delai_s)
        rendu["contenu"] = "VU " + messages[-1]["content"]
        return rendu
    pont = faire_pont(tmp_path, mode="chat", modele=appel)
    sortie = sortie_bloc(pont, (
        'agents_lancer([{"agent": "web", "mission": "Alpha"},'
        ' {"agent": "web", "mission": "Beta"}])'))
    assert "VU Alpha" in sortie and "VU Beta" in sortie


def test_ecarts_devis_taxe_parite_millions():
    e = controle_preuves.ecarts_chiffres
    assert e("Total 3 500 000 FCFA : 10 x 150 000 FCFA = 1 500 000 FCFA, "
             "4 x 500 000 FCFA = 2 000 000 FCFA",
             ["a 150 000 FCFA, b 500 000 FCFA"]) == []
    assert e("TVA 18 %, TTC 118 000 FCFA", ["100 000 FCFA"]) == []
    assert e("655 957 FCFA", ["prix : 1 000 €."]) == []
    assert e("2 500 000 FCFA", ["2,5 millions de FCFA"]) == []
    assert e("Prix : 999 €", ["prix : 150 €"]) == ["999 €"]


def test_verificateur_arrete_avec_sam_et_attente_jamais_laissee(tmp_path):
    modele = FauxModeleAgents(bloquer=True)
    pont = faire_pont(tmp_path, modele=modele)
    pont.etat.annule.set()
    sortie_bloc(pont, (
        'agents_lancer([{"agent": "verificateur", "mission": "Relis",'
        ' "reponse_prevue": "x", "preuves": "y"}])'))
    assert attendre(lambda: pont.agents_moteur.groupe_en_cours is None)
    assert pont.file_tours.empty()
    # Attente posée puis tour coupé avant l'exécution : le tour suivant ne
    # lit pas ce résultat à la place de son propre bloc.
    pont.etat.annule.clear()
    pont2 = faire_pont(tmp_path / "b", mode="chat", modele=modele)
    pont2.garde_ecriture(APPEL, "python")
    assert pont2.agents_attente is not None
    pont2._agents_tour_debut("suite")
    assert pont2.agents_attente is None
    modele.relacher.set()
    assert pont2.file_tours.get(timeout=5)[0] == "agents_resultat"


def test_bloc_en_cours_dit_arrete_apres_redemarrage(tmp_path):
    modele = FauxModeleAgents(bloquer=True)
    pont = faire_pont(tmp_path, modele=modele)
    sortie_bloc(pont, APPEL)
    sid = pont.session_active["id"]
    pont.agents_groupes = {}            # comme après un redémarrage
    bloc = pont._agents_blocs_discussion(sid)[0]
    assert bloc["etat"] == "arrete"
    assert bloc["lignes"][0]["etat"] == "arrete"
    modele.relacher.set()


def test_correction_garde_ce_qui_a_ete_lu_sans_rejouer(tmp_path, monkeypatch):
    """Devis déjà créé : SAM réécrit sa réponse, l'action n'est pas refaite."""
    pont = faire_pont(tmp_path)
    pont.sortie = SimpleNamespace(ligne_propre=lambda t: None)
    pont.arret_raison = None
    pont.executions_tour = 1
    lus = [{"role": "user", "type": "message", "content": "devis"},
           {"role": "computer", "type": "console", "format": "output",
            "content": "Devis créé : total 100 000 FCFA"}]
    pont.interpreter.messages = lus + [
        {"role": "assistant", "type": "message", "content": "999 000 FCFA"}]
    pont.historique = [{"user": "devis", "agent": "Total : 999 000 FCFA"}]
    demandes = []

    def tour(interpreter, texte, etat, sortie, voyant, historique):
        demandes.append(texte)
        assert interpreter.messages == lus
        assert pont._agents_garde("print(1)", "python")     # aucun code
        interpreter.messages += [
            {"role": "user", "type": "message", "content": texte},
            {"role": "assistant", "type": "message",
             "content": "Total : 100 000 FCFA"}]
        historique.append({"user": texte, "agent": "Total : 100 000 FCFA"})

    monkeypatch.setattr(pont_agents.agent_chat, "executer_tour", tour)
    pont._controler_preuves("devis", 0, 0, pont.epoque_tour)
    assert "999 000 FCFA" in demandes[0] and len(demandes) == 1
    assert pont.historique == [{"user": "devis", "agent": "Total : 100 000 FCFA"}]
    assert [m["role"] for m in pont.interpreter.messages] == [
        "user", "computer", "assistant"]
    assert pont.agents_tour["non_verifie"] == []


def test_correction_en_panne_rend_la_reponse_avec_sa_mise_en_garde(
        tmp_path, monkeypatch):
    pont = faire_pont(tmp_path, demande="combien ?")
    pont.sortie = SimpleNamespace(ligne_propre=lambda t: None)
    pont.arret_raison, pont.executions_tour = None, 0
    pont.interpreter.messages = [
        {"role": "user", "type": "message", "content": "combien ?"},
        {"role": "assistant", "type": "message", "content": "450 000 FCFA"}]
    pont.historique = [{"user": "combien ?", "agent": "450 000 FCFA"}]
    monkeypatch.setattr(pont_agents.agent_chat, "executer_tour",
                        lambda *a: None)
    pont._controler_preuves("combien ?", 0, 0, pont.epoque_tour)
    assert pont.historique[0]["agent"] == "450 000 FCFA"
    assert pont.interpreter.messages[-1]["content"] == "450 000 FCFA"
    meta = {}
    pont._agents_preparer_meta(meta, "450 000 FCFA")
    assert meta["non_verifie"] == ["450 000 FCFA"]
    assert Pont._metas_valides({"a": {**meta, "temps": 1}})["a"][
        "non_verifie"] == ["450 000 FCFA"]


def test_energie_relue_par_le_verificateur_sans_que_sam_le_demande(tmp_path):
    vus = []

    def modele(slot, messages, outils, delai_s, catalogue=None):
        vus.append(messages)
        relecture = "vérificateur" in messages[0]["content"].lower()
        return {"contenu": "ERREURS GRAVES : 48 V" if relecture else
                "RÉSULTAT : 8 batteries en 48 V", "appels_outils": [],
                "usage": {"entree": 1, "sortie": 1, "cache": 0, "cout_api": 0.0}}
    pont = faire_pont(tmp_path, demande="calcule l'autonomie pour 8 kW",
                      modele=modele)
    sortie_bloc(pont, 'agents_lancer([{"agent": "energie", "titre": "Autonomie",'
                      ' "mission": "Calcule pour 8 kW sur un bus 48 V"}])')
    contexte = next(iter(pont.agents_groupes.values()))
    assert attendre(lambda: contexte["fini"])
    assert contexte["agents"] == ["energie", "verificateur"]
    assert contexte["total_apres"] == 2
    # L'agent a été prévenu que 48 V vient de SAM, puis relancé une fois.
    assert "L'utilisateur n'a pas donné ces valeurs : 48 V" in vus[0][1]["content"]
    assert len(vus) == 3, [v[-1]["content"][:80] for v in vus]
    message = pont._agents_message_resultat(contexte, False)
    assert "NON VÉRIFIÉ" in message and "ERREURS GRAVES" in message
    assert not any("lu" in ligne for ligne in pont._agents_bloc(contexte)["lignes"])


def test_titre_court_jamais_coupe_dans_un_mot(tmp_path):
    pont = faire_pont(tmp_path)
    sortie_bloc(pont, (
        'agents_lancer([{"agent": "web", "mission": "a", "titre":'
        ' "Prix onduleur 10 kVA online double conversion tour Abidjan"},'
        ' {"agent": "web", "mission": "b", "titre": "Autonomie"}])'))
    titre = pont.agents_tour["groupes"] and next(
        iter(pont.agents_groupes.values()))["titre"]
    assert titre.endswith("… et 1 autre") and len(titre) <= 60
    assert titre.split("…")[0].split()[-1] in "Prix onduleur 10 kVA online double conversion tour Abidjan".split()


def test_page_neuve_ne_garde_pas_l_ancienne_discussion_pour_lue(tmp_path):
    pont = faire_pont(tmp_path)
    ancienne = pont.session_active["id"]
    for discussion in (ancienne, ""):
        pont.commande_fenetre_etat({
            "name": "fenetre_etat", "id": 1, "premier_plan": True,
            "page": "chat", "discussion": discussion})
    pont.session_active = pont.sessions.creer()
    pont._non_lus_apres_reponse(ancienne)
    assert pont.non_lus_nombre(ancienne) == 1


def test_discussion_ouverte_supprimee_puis_agents(tmp_path):
    """Le 2/01 : « Les agents ne se lancent que pendant un tour », et SAM se
    souvenait encore de la discussion supprimée."""
    vus = []

    def scenario(texte, sam):
        vus.append([m["content"] for m in sam.messages])
        if "agents" in texte and not texte.startswith(pont_agents.MARQUE_RESULTAT):
            return [("code", APPEL), ("message", "Lancé.")]
        return [("message", "ok")]
    p, _sam = demarrer_boucle(tmp_path, scenario, FauxModeleAgents())
    try:
        p.push({"name": "send", "id": 20, "texte": "ancienne question"})
        ancienne = p.nom("tour_fin")["session"]
        p.push({"name": "delete_session", "id": 21, "session": ancienne})
        p.reponse(21)
        p.push({"name": "send", "id": 22, "texte": "Utilise les agents : prix ?"})
        fin = p.attendre(lambda e: e.get("name") == "tour_fin"
                         and e.get("session") != ancienne)[0]
        assert fin["session"]
        assert vus[1] == ["Utilise les agents : prix ?"]
        assert p.nom("agents_etat", session=fin["session"])["lignes"]
        assert p.injection["sessions"].lire(fin["session"]) is not None
    finally:
        p.fermer()


def test_valeur_douteuse_le_reste_au_message_suivant(tmp_path):
    pont = faire_pont(tmp_path, demande="et la tension ?")
    pont.session_active["douteux"] = ["48 V", "4,82 M XOF"]
    lus = [{"role": "assistant", "type": "message",
            "content": "bus 48 V, 4,82 M XOF"},
           {"role": "user", "type": "message", "content": "et la tension ?"}]
    dit = "Bus 48 V, prix 4,82 M XOF"
    assert pont._valeurs_sans_preuve(dit, lus, True) == ["48 V", "4,82 M XOF"]
    # Lue sur une fiche depuis : plus douteuse.
    lus.append({"role": "computer", "type": "console", "format": "output",
                "content": "Fiche : batterie 48 V"})
    assert pont._valeurs_sans_preuve(dit, lus, True) == ["4,82 M XOF"]
    pont.agents_tour["non_verifie"] = ["4,82 M XOF"]
    pont._noter_douteux(lus)
    assert pont.session_active["douteux"] == ["4,82 M XOF"]
