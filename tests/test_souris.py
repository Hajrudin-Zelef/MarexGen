"""Souris de SAM : gestes, arrêts et accords, sans Windows."""
import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import bridge_autorisations as ba  # noqa: E402
import pc  # noqa: E402
import souris  # noqa: E402

PAGE = [["Button", "Fichier", 10, 10, 60, 20], ["Button", "Envoyer", 300, 400, 80, 30],
        ["Edit", "Rechercher", 100, 50, 200, 24], ["Edit", "Message", 100, 380, 200, 24]]


class Main:
    def __init__(self):
        self.pos, self.actions, self.elements = (900, 700), [], list(PAGE)
        self.titre, self.proc, self.adresse, self.mdp = "Notes", "notes.exe", "", False
        self.sous_noms, self.gene, self.dessus = None, None, 7

    def position(self): return self.pos
    def placer(self, x, y):
        self.pos = (x, y) if not self.gene else (x + self.gene, y)
    def echap(self): return False
    def pid(self, h): return 7
    perdu = 0  # nombre de lettres après lesquelles une autre fenêtre passe devant
    def inactif(self): return 99
    def sous(self, x, y, h): return self.dessus == 7, self.proc
    def devant(self, h): return not (self.perdu and len(self.actions) >= self.perdu)
    def cible(self, h, pid): return dict(self.fenetres(7)[0], dialogue=self.dialogue)
    dialogue = False
    def fenetres(self, pid): return [{"id": "1", "titre": self.titre, "processus": self.proc}]
    def activer(self, h):
        self.actions.append(("devant", h)) if self.perdu else None
        self.perdu = 0
        return True
    def bouton(self, droit=False): self.actions.append(("clic", self.pos))
    def molette(self, n): self.actions.append(("molette", n))
    def touche(self, n): self.actions.append(("touche", n))
    def raccourci(self, n): self.actions.append(("raccourci", n))
    def tout_selectionner(self): pass
    def fin_du_texte(self): pass
    def preparer(self): pass
    def cadre(self, h): return 0, 0, 1000, 800
    def tenir(self, b): self.actions.append(("tenir" if b else "lacher", self.pos))
    def caractere(self, c, editeur=False): self.actions.append(("car", c))
    def chemins(self, h, nom): return ["C:\\x\\setup.exe|fichier"]
    def lire(self, h):
        return {"motDePasse": self.mdp, "champs": 1, "adresse": self.adresse, "elements": self.elements}
    def relire(self, x, y):
        if self.sous_noms is not None:
            return {"noms": self.sous_noms}
        return {"noms": [e[1] for e in self.elements if e[2] <= x <= e[2] + e[4] and e[3] <= y <= e[3] + e[5]]}


class Faux(pc.Backend):
    main = None
    fermee = False
    neuve = None
    def _fenetres_brutes(self): return [] if self.fermee else self.main.fenetres(7)
    def fenetre_cible(self, c=None):
        if self.fermee:
            raise pc.ErreurPC("fenêtre introuvable")
        return self.main.fenetres(7)[0]
    def lancer(self, nom):
        self.fermee = False
        return {"lance": nom}
    def fenetre_est_interdite(self, f): return pc.fenetre_interdite(f["titre"], f["processus"])


@pytest.fixture
def poste(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    monkeypatch.setattr(souris.time, "sleep", lambda s: None)
    m, b = Main(), Faux()
    b.main = m
    def faire(*mots): return souris.executer(list(mots), b, pc, main=m)
    faire.main, faire.backend, faire.dossier = m, b, tmp_path / "pc"
    return faire


def test_trajet_doux_et_exact():
    points, duree = souris.trajet((0, 0), (1000, 400))
    assert points[-1] == (1000, 400) and 0.3 < duree <= 0.85
    pas = [abs(b[0] - a[0]) for a, b in zip(points, points[1:])]
    assert max(pas) == max(pas[len(pas) // 4: -len(pas) // 4]) and pas[0] < 3 > pas[-1]


def test_clic_apres_accord_et_bouton_sensible_a_part(poste):
    with pytest.raises(pc.Erreur, match="demarrer"):
        poste("cliquer", "1")
    r = poste("demarrer", "Notes", "Ouvrir le menu")
    assert r["elements"][0] == "1 bouton : Fichier" and "accord" in r["elements"][1]
    poste("cliquer", "Fichier")
    assert poste.main.actions == [("clic", (40, 20))]
    with pytest.raises(pc.Erreur, match="valider"):
        poste("cliquer", "2")
    assert len(poste.main.actions) == 1
    poste("valider", "Envoyer")
    assert poste.main.actions[-1] == ("clic", (340, 415))
    with pytest.raises(pc.Erreur, match="Entrée"):
        poste("touche", "entree")
    poste("valider", "Entrée")
    assert poste.main.actions[-1] == ("touche", "entree")
    poste("finir", "C'est prêt")
    etat = json.loads((poste.dossier / "souris.json").read_text("utf-8"))
    assert etat["actif"] is False and etat["etape"] == "C'est prêt"


def test_ecrire_et_entree(poste):
    poste("demarrer", "Notes", "Chercher")
    with pytest.raises(pc.Erreur, match="où écrire"):
        poste("ecrire", " a")
    poste("ecrire", "devis", "--dans", "3", "--entree")
    assert poste.main.actions[-1] == ("touche", "entree")
    assert "".join(a[1] for a in poste.main.actions if a[0] == "car") == "devis"
    avant = len(poste.main.actions)
    with pytest.raises(pc.Erreur, match="envoyer"):
        poste("ecrire", "bonjour", "--dans", "4", "--entree")
    assert len(poste.main.actions) == avant


def test_message_lu_une_fois(poste):
    poste("demarrer", "Notes", "Test")
    prise = json.loads((poste.dossier / "souris.json").read_text("utf-8"))["prise"]
    (poste.dossier / "souris-ordre.json").write_text(
        json.dumps({"prise": prise, "message": "plutôt l'autre", "numero": 1}), "utf-8")
    assert poste("cliquer", "1")["message_utilisateur"] == "plutôt l'autre"
    assert not poste.main.actions
    poste("cliquer", "1")
    assert len(poste.main.actions) == 1


def test_souris_bousculee_puis_reprise(poste):
    poste("demarrer", "Notes", "Test")
    vrai, coups = poste.main.placer, []
    def bouscule(x, y):
        coups.append(1)
        vrai(x + (60 if len(coups) == 3 else 0), y)
    poste.main.placer = bouscule
    poste("cliquer", "1")
    assert poste.main.actions == [("clic", (40, 20))]


def test_autre_fenetre_devant_la_frappe_reprend_a_la_lettre(poste):
    poste("demarrer", "Notes", "Test")
    poste.main.perdu = 6
    poste("ecrire", "bonjour tout le monde", "--dans", "4")
    assert ("devant", "1") in poste.main.actions
    assert "".join(a[1] for a in poste.main.actions if a[0] == "car") == "bonjour tout le monde"


def test_demarrer_libre_prise_interne(poste, monkeypatch):
    # Lot 19-5 : demarrer est libre (B), la prise interne expire toujours.
    assert pc.classer_commande(["souris", "demarrer", "Notes", "x"]) == "B"
    poste("demarrer", "Notes", "Test")
    poste("finir", "ok")
    assert pc.classer_commande(["souris", "demarrer", "notes", "suite"]) == "B"
    assert pc.classer_commande(["souris", "demarrer", "Word", "x"]) == "B"
    poste("cliquer", "1")  # la prise se rouvre seule
    poste.main.proc = "word.exe"  # le même nom désigne maintenant une autre appli
    with pytest.raises(pc.Erreur, match="autre appli"):
        poste("demarrer", "Notes", "x")
    poste.main.proc = "notes.exe"
    vrai = souris.time.time
    monkeypatch.setattr(souris.time, "time", lambda: vrai() + 1900)
    assert pc.classer_commande(["souris", "demarrer", "Notes", "x"]) == "B"
    with pytest.raises(pc.Erreur, match="demarrer"):
        poste("cliquer", "1")


def test_stop(poste):
    poste("demarrer", "Notes", "Test")
    prise = json.loads((poste.dossier / "souris.json").read_text("utf-8"))["prise"]
    (poste.dossier / "souris-ordre.json").write_text(json.dumps({"prise": prise, "stop": True}), "utf-8")
    assert pc.classer_commande(["souris", "demarrer", "Notes", "x"]) == "B"
    with pytest.raises(souris.SourisReprise):
        poste("cliquer", "1")
    # Stop bloque aussi la reprise : demarrer libre ne contourne pas.
    with pytest.raises(souris.SourisReprise):
        poste("demarrer", "Notes", "x")


@pytest.mark.parametrize("changer", [
    lambda m: setattr(m, "titre", "Ma banque"), lambda m: setattr(m, "mdp", True),
    lambda m: m.__dict__.update(adresse="https://www.paypal.com/x", proc="chrome.exe"), lambda m: setattr(m, "sous_noms", ["Supprimer"]),
    lambda m: setattr(m, "dessus", 99), lambda m: setattr(m, "proc", "powershell.exe"),
])
def test_refus_sans_clic(poste, changer):
    poste("demarrer", "Notes", "Test")
    changer(poste.main)
    with pytest.raises(pc.Erreur):
        poste("cliquer", "1")
        poste("voir")
        assert False
    if poste.main.mdp or poste.main.adresse:
        assert len(poste.main.actions) <= 1  # vu à la lecture suivante
    else:
        assert not poste.main.actions


def test_programme_dans_l_explorateur(poste):
    poste.main.proc, poste.main.elements = "explorer.exe", [["ListItem", "setup", 10, 10, 60, 20]]
    poste("demarrer", "Notes", "Test")
    with pytest.raises(pc.Erreur, match="programme"):
        poste("cliquer", "1", "--double")
    assert not poste.main.actions


def test_accords():
    outil = str((RACINE / "src" / "pc.py").resolve())
    def code(*mots):
        return (f'import subprocess, sys\nPC = r"{outil}"\n'
                f'r = subprocess.run([sys.executable, PC, {", ".join(map(repr, mots))}], '
                'capture_output=True, text=True, encoding="utf-8")\nprint(r.stdout)')
    # Lot 19-5 : demarrer libre, valider demande à chaque fois, une
    # commande inconnue passe (pc.py la refuse lui-même).
    for libre in ("voir", "cliquer", "ecrire", "finir", "demarrer",
                  "inconnu"):
        assert ba.analyser_action_sensible(code("souris", libre, "1")) == ("", "")
    assert ba.analyser_action_sensible(code("souris", "valider", "1"))[0]
    assert ba.analyser_action_sensible("import souris")[0]
    assert ba.analyser_action_sensible("open('data/pc/souris.json', 'w')")[0]


OUTIL = str((RACINE / "src" / "pc.py").resolve())
TETE = f'import subprocess, sys, time\nPC = r"{OUTIL}"\n'
APPEL = 'subprocess.run([sys.executable, PC, "souris", {}], capture_output=True, text=True, encoding="utf-8")'
CLIC, VALIDER = APPEL.format('"cliquer", "3"'), APPEL.format('"valider", "Envoyer"')


@pytest.mark.parametrize("corps", [
    f"r = {CLIC}\nprint(r.stdout, r.stderr)", f"print({CLIC}.stdout)", f"print({CLIC}.stdout.strip())",
    f"r = {CLIC}\nprint(r.stdout)\ntime.sleep(1)\nr = {CLIC}\nprint(r.stdout or r.stderr)",
    f'# je clique\nr = {CLIC}\nprint("ok", r.returncode)',
])
def test_variantes_de_sam_sans_question(corps):
    assert ba.analyser_action_sensible(TETE + corps) == ("", "")
    assert not ba.semble_ecriture(TETE + corps, "python") and ba.geste_souris(TETE + corps)


@pytest.mark.parametrize("code", [
    TETE + f"r = {CLIC}\nr = {VALIDER}", TETE + f"r = {CLIC}\nos.remove('x')",
    f"r = {VALIDER}\nprint(r.stdout)",  # PC d'un bloc précédent
    'subprocess.run([sys.executable, PC, "arreter", "10m"])',
])
def test_le_reste_demande_toujours(code):
    assert ba.analyser_action_sensible(code)[0]


@pytest.mark.parametrize("code", [
    # Lot 19-5 : forme inhabituelle sans effet, passe la garde ; le
    # contrôle du vrai bouton se fait à l'action (raison_accord).
    TETE + f"PC = 'autre.py'\nr = {CLIC}",
    TETE + f"r = {CLIC}\nprint(open('x').read())",
    TETE + "sys = 3\n" + f"r = {CLIC}",
])
def test_forme_inhabituelle_sans_effet_passe(code):
    assert ba.analyser_action_sensible(code) == ("", "")


def test_phrase_en_clair():
    assert ba.phrase_souris(TETE + f"r = {VALIDER}\nprint(r.stdout)") == "Je clique sur « Envoyer » ?"
    assert "« Word »" in ba.phrase_souris(TETE + APPEL.format('"demarrer", "Word", "Ouvrir le devis"'))
    assert ba.phrase_souris(TETE + f"r = {VALIDER}\nos.remove('x')") == ""


def test_frappe_visible_meme_longue():
    court, long = sum(souris.rythme("Bonjour, ça va ?")), sum(souris.rythme("Un proverbe de plus.\n" * 120))
    assert 0.15 < court < 0.7
    assert 10 < long < 45


def test_appli_fermee_ouverte_puis_ecrite(poste):
    poste.backend.fermee = True
    poste.main.proc = "Notepad.exe"
    poste.main.elements = [["Document", "Éditeur de texte", 10, 40, 600, 400], ["Button", "Fichier", 10, 10, 60, 20]]
    poste("demarrer", "Bloc-notes", "Écrire")
    r = poste("suite", json.dumps([["ecrire", "Un\nDeux"], ["finir", "C'est écrit"]]))
    assert r["gestes_faits"] == 2
    assert poste.main.actions[0][0] == "clic"
    assert [a[1] for a in poste.main.actions if a[0] == "car"] == list("Un\nDeux")


def test_suite_garde_les_accords(poste):
    poste("demarrer", "Notes", "Test")
    with pytest.raises(pc.Erreur, match="geste 2.*valider"):
        poste("suite", json.dumps([["cliquer", "Fichier"], ["cliquer", "Envoyer"], ["cliquer", "Fichier"]]))
    assert len(poste.main.actions) == 1
    with pytest.raises(pc.Erreur, match="suite"):
        poste("suite", json.dumps([["valider", "Envoyer"]]))


def test_glisser_relache_toujours(poste):
    poste("demarrer", "Notes", "Test")
    poste("glisser", "fenetre", "10,10", "50,50")
    assert poste.main.actions == [("tenir", (100, 80)), ("lacher", (500, 400))]
    poste.main.proc = "explorer.exe"
    with pytest.raises(pc.Erreur, match="Explorateur"):
        poste("glisser", "fenetre", "10,10", "50,50")


def test_message_pendant_la_frappe(poste):
    poste("demarrer", "Notes", "Test")
    prise = json.loads((poste.dossier / "souris.json").read_text("utf-8"))["prise"]
    origine = poste.main.caractere
    def caractere(c, editeur=False):
        origine(c)
        if len(poste.main.actions) == 5:
            (poste.dossier / "souris-ordre.json").write_text(
                json.dumps({"prise": prise, "message": "stop, en anglais", "numero": 1}), "utf-8")
    poste.main.caractere = caractere
    r = poste("ecrire", "bonjour tout le monde", "--dans", "4")
    assert r["message_utilisateur"] == "stop, en anglais"
    i = r["interrompu"]
    assert i["deja"] + i["reste"] == "bonjour tout le monde" and i["deja"]
    assert poste("demarrer", "Notes", "suite")["interrompu"]["reste"] == i["reste"]


def test_quand_agir_a_la_souris():
    assert ba.demande_souris("prends ma souris et ouvre Word")
    assert ba.demande_souris("écris-moi un proverbe de 50 lignes", recente=True)
    assert not ba.demande_souris("écris-moi un proverbe de 50 lignes")
    assert not ba.demande_souris("prix d'une souris Logitech", recente=True)


def test_oui_n_engage_que_dans_un_dialogue(poste):
    poste.main.elements = [["Button", "OK", 10, 10, 60, 20]]
    poste("demarrer", "Notes", "Test")
    poste("cliquer", "OK")
    poste.main.dialogue = True
    with pytest.raises(pc.Erreur, match="valider"):
        poste("cliquer", "OK")


FIN_APPEL = '], capture_output=True, text=True, encoding="utf-8")'
LISTER = 'out = subprocess.run([sys.executable, PC, "fenetres", "lister"' + FIN_APPEL + '.stdout\n'


@pytest.mark.parametrize("corps", [  # blocs réellement écrits par SAM
    LISTER + 'for f in json.loads(out).get("fenetres", []):\n'
    '    if "notepad" in f["processus"].lower() and "sans titre" in f["titre"].lower():\n'
    '        print(f["id"], "|", f["titre"], "| reduite:", f["reduite"])',
    'texte = "La patience est un arbre. - Un seul doigt ne lave pas le visage."\n'
    'print(subprocess.run([sys.executable, PC, "souris", "ecrire", texte, "--dans", "1"' + FIN_APPEL + '.stdout)',
    'gestes = [["ecrire", "Un\\nDeux"], ["finir", "ok"]]\n'
    'r = subprocess.run([sys.executable, PC, "souris", "suite", json.dumps(gestes, ensure_ascii=False)' + FIN_APPEL
    + '\nprint(r.stdout or r.stderr)',
    'lignes = ["a", "b"]\ntexte = "\\n".join(lignes)\n'
    'print(subprocess.run([sys.executable, PC, "souris", "suite", json.dumps([["ecrire", texte]])' + FIN_APPEL + '.stdout)',
])
def test_blocs_de_sam_sans_question(corps):
    code = TETE.replace("sys, time", "sys, json") + corps
    assert ba.analyser_action_sensible(code) == ("", "") and not ba.semble_ecriture(code, "python")


@pytest.mark.parametrize("corps", [
    LISTER + "os.replace('a', 'b')", LISTER + "print(out, file=open('x', 'w'))",
    'mot = "voir"\nfor mot in ["valider"]:\n    pass\n' + APPEL.replace('{}', 'mot, "Envoyer"'),
    'mot = "valider"\n' + APPEL.replace('{}', 'mot, "Envoyer"'),
])
def test_variables_sans_breche(corps):
    # Valeurs connues suivies (boucle comprise) : valider demande.
    assert ba.analyser_action_sensible(TETE.replace("sys, time", "sys, json, os") + corps)[0]


@pytest.mark.parametrize("corps", [
    # Lot 19-5 : boucle de gestes libres, lecture, cible inconnue
    # contrôlée à l'action par raison_accord.
    LISTER + "for f in [1]:\n    " + CLIC, LISTER + "print(sys.modules)",
    LISTER + "len = 3",
    'nom = input()\n' + APPEL.replace('{}', '"cliquer", nom'),
    LISTER + "().__class__",
])
def test_variables_libres_sans_effet(corps):
    assert ba.analyser_action_sensible(
        TETE.replace("sys, time", "sys, json, os") + corps) == ("", "")


def test_bloc_notes_jamais_notepad_plus_plus(poste, monkeypatch):
    """« notepad » est dans le titre de Notepad++ : ne jamais écrire dedans."""
    for nom in ("Bloc-notes", "bloc note", "notepad", "Notepad.exe", "Bloc-notes Windows"):
        assert pc.est_bloc_notes(nom), nom
    for nom in ("Notepad++", "notepad++.exe", "Notes", "Mon bloc-notes de devis"):
        assert not pc.est_bloc_notes(nom), nom
    b = poste.backend
    plus = {"id": "5", "titre": "D:\\clients.txt - Notepad++", "processus": "notepad++.exe"}
    ancien = {"id": "6", "titre": "courses.txt - Bloc-notes", "processus": "Notepad.exe"}
    fenetres, lances = [plus, ancien], []
    monkeypatch.setattr(Faux, "_fenetres_brutes", lambda self: list(fenetres))
    monkeypatch.setattr(b, "lancer", lambda nom: lances.append(nom) or {"lance": nom}, raising=False)
    horloge = iter(range(0, 100000, 5))
    monkeypatch.setattr(souris.time, "time", lambda: next(horloge))
    agent = type("A", (), {"b": b, "n": pc})()
    with pytest.raises(pc.Erreur, match="fenêtre neuve"):
        souris.Souris._ouvrir(agent, "notepad", True)
    assert lances == ["notepad"]
    neuve = {"id": "9", "titre": "Sans titre - Bloc-notes", "processus": "Notepad.exe"}
    monkeypatch.setattr(b, "lancer", lambda nom: fenetres.insert(0, neuve) or {"lance": nom}, raising=False)
    assert souris.Souris._ouvrir(agent, "Bloc-notes", True)["id"] == "9"


def test_raccourcis_reconnus():
    for texte, nom in (("Ctrl+C", "ctrl+c"), ("shift + Ctrl+Tab", "ctrl+maj+tab"), ("Ctrl++", "ctrl+plus"),
                       ("Début", "debut"), ("Delete", "suppr"), ("Win+Left", "win+gauche")):
        assert souris.raccourci(texte) == nom, texte
    for texte in ("Win+R", "Win+X", "Alt+Tab", "Ctrl+Entrée", "Ctrl+D", "Espace", "Ctrl+Alt+Suppr", "a", "", "+", "Ctrl+"):
        assert souris.raccourci(texte) == "", texte
    for nom in souris.RACCOURCIS_LIBRES | souris.RACCOURCIS_ACCORD:
        assert souris.raccourci(nom) == nom and nom.split("+")[-1] in souris._TOUCHES, nom
    assert not souris.RACCOURCIS_LIBRES & souris.RACCOURCIS_ACCORD


def test_raccourci_libre_ou_avec_accord(poste):
    poste("demarrer", "Notes", "Test")
    poste("raccourci", "Ctrl+A")
    for engage in ("Ctrl+S", "Ctrl+V", "Ctrl+W", "Alt+F4", "Suppr"):
        with pytest.raises(pc.Erreur, match="valider"):
            poste("raccourci", engage)
    with pytest.raises(pc.Erreur, match="non prévu"):
        poste("raccourci", "Win+R")
    assert poste.main.actions == [("raccourci", "ctrl+a")]
    poste("valider", "Ctrl+S")
    poste("raccourci", "Ctrl+C")
    poste("raccourci", "Ctrl+V")            # ce qu'il vient de copier lui-même
    assert [a[1] for a in poste.main.actions] == ["ctrl+a", "ctrl+s", "ctrl+c", "ctrl+v"]


def test_ctrl_s_libre_seulement_sur_un_texte_neuf(poste):
    poste.main.titre = "*Sans titre - Bloc-notes"
    poste("demarrer", "Notes", "Test")
    poste("raccourci", "Ctrl+S")
    poste.main.titre = "sans titre.txt - Bloc-notes"
    poste("demarrer", "Notes", "Test")
    with pytest.raises(pc.Erreur, match="valider"):
        poste("raccourci", "Ctrl+S")


def test_explorateur_raccourcis_de_deplacement_seulement(poste):
    poste.main.proc = "explorer.exe"
    poste("demarrer", "Notes", "Test")
    poste("raccourci", "Bas")
    for nom in ("Ctrl+X", "Ctrl+Z"):
        with pytest.raises(pc.Erreur, match="fichiers"):
            poste("raccourci", nom)
    with pytest.raises(pc.Erreur, match="fichiers"):
        poste("valider", "Suppr")


def test_demarrer_et_suite_en_une_commande(poste):
    poste.main.elements = [["Document", "Éditeur de texte", 10, 40, 600, 400]]
    r = poste("demarrer", "Notes", "Écrire", "--suite", json.dumps([["ecrire", "Un"], ["finir", "C'est écrit"]]))
    assert r["gestes_faits"] == 2 and r["fenetre"] == "Notes"
    assert [a[1] for a in poste.main.actions if a[0] == "car"] == list("Un")
    avant = len(poste.main.actions)
    for mauvaise in ("pas du json", json.dumps([["valider", "Envoyer"]])):
        with pytest.raises(pc.Erreur, match="suite"):
            poste("demarrer", "Notes", "Écrire", "--suite", mauvaise)
    assert len(poste.main.actions) == avant


def test_carte_d_un_raccourci_et_erreur_claire():
    def bloc(*mots):
        return ("import subprocess, sys\nPC = r'C:\\M\\src\\pc.py'\n"
                f"subprocess.run([sys.executable, PC, {', '.join(map(repr, mots))}])")
    effets = ba.analyser_bloc(bloc("souris", "valider", "Ctrl+S"), "python")
    assert len(effets) == 1 and "Ctrl+S : enregistrer" in effets[0]["phrase"] and effets[0]["a_chaque_fois"]
    assert not ba.analyser_bloc(bloc("souris", "raccourci", "Ctrl+C"), "python")
    assert ba.geste_souris(bloc("souris", "raccourci", "Ctrl+C"))
    assert not ba.analyser_bloc(bloc("souris", "demarrer", "Bloc-notes", "Écrire", "--suite", "[]"), "python")
    with pytest.raises(pc.ErreurPC, match="élément séparé"):
        pc.executer(["souris", "demarrer APPLI BUT Bloc-notes --nouvelle"], backend=Faux())
