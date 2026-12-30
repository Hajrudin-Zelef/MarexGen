"""Contrôle statique de l'installation au choix (lot 19-6, section 4).

Aucun Windows ni Inno Setup ici, aucune vraie installation : on vérifie
le texte de MarexGen.iss et des scripts, les conditions, et que chaque
ligne de la page Choix a son icône .bmp 32 bits aux 4 échelles.
"""

import json
import re
import struct
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SCRIPTS = RACINE / "scripts"
ISS = SCRIPTS / "installateur" / "MarexGen.iss"
CONDITIONS = SCRIPTS / "installateur" / "conditions.txt"
ICONES = SCRIPTS / "installateur" / "icones"
ASSEMBLER = SCRIPTS / "assembler-portable.ps1"
CREER = SCRIPTS / "creer-installateur.ps1"
COMMUN = SCRIPTS / "commun-version.ps1"
PUBLIER = SCRIPTS / "publier.ps1"

MODULES = ["documents", "agenda", "actualites", "monpc", "chromium"]
TAILLES = (20, 25, 30, 40)          # 100, 125, 150, 200 %


def lire(chemin):
    return chemin.read_text(encoding="utf-8-sig")


def sans_commentaires_iss(texte):
    return "\n".join(
        ligne for ligne in texte.splitlines()
        if not ligne.lstrip().startswith(";"))


def applis():
    catalogue = json.loads(lire(RACINE / "tools" / "outils.json"))
    return [o["id"] for o in catalogue["outils"]]


# ── pages de l'assistant ─────────────────────────────────────────────────────

def test_assistant_classique_petit_clair_robot():
    texte = lire(ISS)
    assert "WizardStyle=classic" in texte
    assert "WizardSizePercent=100" in texte
    # Robot en grand à gauche (Bienvenue/Fin), petit en haut à droite,
    # une image par échelle pour rester net.
    for echelle in (100, 125, 150, 200):
        assert f"robot-grand-{echelle}.bmp" in texte
        assert f"robot-petit-{echelle}.bmp" in texte
        assert (ICONES / f"robot-grand-{echelle}.bmp").exists()
        assert (ICONES / f"robot-petit-{echelle}.bmp").exists()
    assert "WelcomeLabel1=Bienvenue dans l'installation de MarexGen" in texte
    assert "Version {#VersionApp}" in texte        # version sur Bienvenue


def test_pages_bienvenue_conditions_dossier_choix_pret_fin():
    texte = lire(ISS)
    assert "DisableWelcomePage=no" in texte
    assert "LicenseFile=conditions.txt" in texte
    assert "CaseAccepte.Caption := 'J''accepte'" in texte
    # Suivant bloqué tant que « J'accepte » n'est pas coché.
    assert "WizardForm.NextButton.Enabled := CaseAccepte.Checked" in texte
    assert "DisableDirPage=no" in texte
    assert "ButtonBrowse=Changer..." in texte
    assert "{localappdata}\\Programs\\MarexGen" in texte
    # Choix et Prêt en [Code], liste standard d'Inno écartée (pas d'icônes).
    assert "CreateCustomPage(wpSelectDir" in texte
    assert "CreateCustomPage(PageChoix.ID" in texte
    assert "[Components]" not in texte
    # Prêt : résumé, bureau coché, démarrage décoché, bouton Installer.
    assert "MemoResume" in texte and "ResumeTexte()" in texte
    assert "CaseBureau.Caption := 'Icône sur le bureau'" in texte
    assert "CaseDemarrage.Caption := 'Démarrer avec Windows'" in texte
    assert "WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall)" in texte
    assert 'Name: "bureau"' in texte
    assert 'Name: "demarrage"; Description: "Démarrer avec Windows"; Flags: unchecked' in texte
    # Fin : « Ouvrir MarexGen » coché (postinstall), pas en silence.
    assert 'Description: "Ouvrir MarexGen"' in texte
    assert "postinstall skipifsilent" in texte


def test_conditions_projet_court_francais_simple():
    octets = CONDITIONS.read_bytes()
    assert octets.startswith(b"\xef\xbb\xbf")        # UTF-8 avec BOM
    texte = lire(CONDITIONS)
    premiere = next(l for l in texte.splitlines() if l.strip())
    assert premiere.startswith("PROJET")
    for attendu in ("Une licence sert à une personne, sur un seul ordinateur",
                    "annuelle ou à vie",
                    "gardés sur ton", "service d'intelligence\nartificielle",
                    "SAM, l'assistant de MarexGen, peut faire des erreurs",
                    "propre licence"):
        assert attendu in texte, attendu
    # Aucune adresse, société ni tribunal inventés.
    for interdit in ("tribunal", "SARL", "SAS", "rue ", "avenue",
                     "code postal", "@"):
        assert interdit not in texte, interdit
    assert len(texte.splitlines()) < 60              # court


def test_publier_refuse_conditions_projet():
    texte = lire(PUBLIER)
    assert "installateur\\conditions.txt" in texte
    assert 'if ($premiereLigneConditions -match "PROJET")' in texte
    assert "Publication refusee" in texte
    # Le contrôle passe avant la construction, même -SansConstruction.
    assert texte.index("PROJET") < texte.index("etape 2 : construction")


# ── dossier ──────────────────────────────────────────────────────────────────

def test_dossier_refus_phrases_simples():
    texte = lire(ISS)
    assert "function ValiderDossier" in texte
    # Racine d'un disque ou d'un partage.
    assert "à la racine d''un disque" in texte
    assert "EstRacine" in texte
    # Program Files / Windows : sans administrateur, refus.
    assert "ExpandConstant('{pf}')" in texte
    assert "ExpandConstant('{pf32}')" in texte
    assert "sans administrateur" in texte
    # Dossier non vide qui n'est pas MarexGen.
    assert "contient déjà des fichiers qui ne sont pas à" in texte
    assert "MarexGen.exe" in texte
    # Espaces et accents acceptés : aucun contrôle de caractères.
    assert "Espaces et" in texte and "accents" in texte


def test_reinstallation_dossier_saute_choix_proposes():
    texte = lire(ISS)
    assert "if (PageID = wpSelectDir) and DejaInstalle" in texte
    assert "CleDesinstallation" in texte
    assert "InstallLocation" in texte
    # Les choix précédents sont relus et proposés.
    assert "LireChoixExistant()" in texte
    assert "ProfilInitial" in texte


# ── page Choix ───────────────────────────────────────────────────────────────

def test_choix_trois_profils_deux_groupes_totaux():
    texte = lire(ISS)
    for profil in ("'Complet (conseillé)'", "'Rapide'", "'Personnaliser'"):
        assert profil in texte
    assert "csDropDownList" in texte                 # liste déroulante
    assert "ComboProfil.ItemIndex := ProfilComplet" in texte   # départ
    assert "'Fonctions de MarexGen'" in texte
    assert "'Applis en plus'" in texte
    assert "Place demandée : " in texte
    assert "— à télécharger : " in texte
    assert "EtiquettePhrase" in texte                # phrase ligne choisie
    assert "EtiquettePlace" in texte                 # place à droite
    # Rapide : aucune fonction, aucune appli. Complet : défauts de la liste.
    assert "ProfilRapide" in texte and "Checked := False" in texte
    assert "DefautComplet" in texte
    # Une case changée à la main passe seule sur Personnaliser.
    assert "ComboProfil.ItemIndex := ProfilPersonnaliser" in texte


def test_choix_ligne_cliquable_clavier_lecteur_ecran():
    texte = lire(ISS)
    # Toute la ligne cliquable : panneau, icône, place.
    assert texte.count("OnClick := @LigneClick") >= 3
    # Case native : Tab, Espace, nom + état lus par le lecteur d'écran.
    assert "TNewCheckBox" in texte
    assert "CaseACocher.Caption := LignesChoix[i].Nom" in texte
    assert "OnEnter := @CaseChoixEnter" in texte
    # Icône qui ne se charge pas : la ligne reste utilisable.
    assert "ExtractTemporaryFile" in texte
    assert "Image.Visible := False" in texte


def test_liste_unique_modules_et_outils():
    # L'installateur lit modules.json + tools/outils.json à la
    # fabrication, il ne recopie pas la liste dans le .iss.
    creer = lire(CREER)
    assert "modules.json" in creer and "tools\\outils.json" in creer
    assert "GenererChoixInstallateur" in creer
    assert "choix-code.iss" in creer and "choix-fichiers.iss" in creer
    iss = lire(ISS)
    assert '#include "..\\..\\Installation\\cache\\choix-code.iss"' in iss
    assert '#include "..\\..\\Installation\\cache\\choix-fichiers.iss"' in iss
    for nom in ("Documents", "Agenda", "Hex", "VLC"):
        assert f"'{nom}'" not in sans_commentaires_iss(iss)
    # modules.json voyage dans le paquet, à côté de l'exe.
    assert "modules.json" in lire(ASSEMBLER)
    assert "{app}\\modules.json" in iss


def test_choix_ecrits_contrat_partage():
    texte = lire(ISS)
    assert "{localappdata}\\MarexGen\\choix-installation.json" in texte
    for champ in ('"version": 1', '"profil": "', '"modules": {',
                  '"applis": [', '"applis_a_installer": [', '"dossier": "'):
        assert champ in texte, champ
    for profil in ("'complet'", "'rapide'", "'personnaliser'"):
        assert profil in texte


# ── Chromium : les trois cas ─────────────────────────────────────────────────

def test_chromium_detection_sans_lancer():
    texte = lire(ISS)
    assert "App Paths\\' + Exe" in texte
    assert "msedge.exe" in texte and "chrome.exe" in texte
    for racine in ("HKCU", "HKLM", "HKLM32"):
        assert f"RegQueryStringValue({racine}, Cle" in texte
    assert "Microsoft\\Edge\\Application" in texte
    assert "Google\\Chrome\\Application" in texte
    assert "FileExists" in texte
    # Détection sans rien lancer : aucun Exec sur les navigateurs.
    assert "Exec(ExpandConstant('{pf}" not in texte


def test_chromium_edge_ou_chrome_decoche_cochable():
    texte = lire(ISS)
    assert "Pas obligatoire : tu as déjà " in texte
    assert "NavigateurTrouve := DetecterNavigateur()" in texte
    # Dans les trois choix : complet décoche, rapide décoche tout,
    # personnaliser laisse la personne cocher.
    assert "(NavigateurTrouve = '')" in texte


def test_chromium_aucun_navigateur_coche_alerte_confirmation():
    texte = lire(ISS)
    assert "Aucun navigateur trouvé. Chromium est conseillé, " in texte
    # Aucun navigateur : coché dans les trois choix, Rapide compris.
    profil = texte[texte.index("procedure AppliquerProfil"):]
    assert profil.index("Id = 'chromium'") < profil.index("Profil = ProfilRapide")
    # Inno passe aussi par « Suivant » en silence : jamais de question.
    suivant = texte[texte.index("function NextButtonClick"):]
    assert suivant.index("if WizardSilent") < suivant.index("MsgBox(")
    # Refus : une seule confirmation, puis on continue.
    assert "Continuer sans Chromium ?" in texte
    assert "RefusChromiumConfirme" in texte
    assert texte.count("Continuer sans Chromium ?") == 1


def test_chromium_plus_colle_dans_installateur():
    assembler = lire(ASSEMBLER)
    assert "playwright install chromium" not in assembler
    assert "Remove-Item -Recurse -Force $playwright" in assembler
    assert "de moins a coller dans l'installateur" in assembler
    creer = lire(CREER)
    assert "ms-playwright dans le paquet" in creer   # contrôle bloquant
    # Léger = sans Python ; Chromium dans aucun des deux.
    assert "Chromium dans aucun des deux" in creer
    # L'installateur ne retire jamais un Chromium déjà là.
    bloc = sans_commentaires_iss(lire(ISS)).split(
        "[InstallDelete]", 1)[1].split("\n[", 1)[0]
    assert "ms-playwright" not in bloc


def test_empreinte_lourds_sans_chromium_transition_dite():
    commun = lire(COMMUN)
    fonction = commun.split("function EmpreinteComposantsLourds {", 1)[1]
    fonction = fonction.split("\n}\n", 1)[0]
    assert "chromium" not in fonction.lower()
    assert '"python=3.12.10`n"' in fonction
    # L'ancienne empreinte reste calculable pour reconnaître un PC
    # d'avant ce lot, et la transition est écrite noir sur blanc.
    assert "EmpreinteComposantsLourdsAncienne" in commun
    assert "telechargeront l'installateur complet" in commun
    # publier.ps1 prévient avant l'envoi.
    assert "telecharger l'installateur complet une fois" in lire(PUBLIER)


# ── icônes ───────────────────────────────────────────────────────────────────

def entete_bmp(chemin):
    donnees = chemin.read_bytes()
    assert donnees[:2] == b"BM", chemin.name
    largeur, hauteur = struct.unpack("<ii", donnees[18:26])
    bits = struct.unpack("<H", donnees[28:30])[0]
    return largeur, hauteur, bits


def test_une_icone_32bits_par_ligne_et_par_echelle():
    lignes = MODULES + applis()
    assert len(lignes) == 5 + len(applis())
    for identifiant in lignes:
        for taille in TAILLES:
            chemin = ICONES / f"{identifiant}-{taille}.bmp"
            assert chemin.exists(), f"icône absente : {chemin.name}"
            largeur, hauteur, bits = entete_bmp(chemin)
            assert (largeur, hauteur) == (taille, taille), chemin.name
            assert bits == 32, chemin.name       # transparence


def test_icones_vrais_logos_et_menu_gauche():
    generateur = lire(ICONES / "generer-icones.py")
    # Applis : vrais logos de MarexGen-Tools, jamais redessinés.
    assert "tools" in generateur and "outils" in generateur
    # Fonctions : chemins SVG du menu de gauche, lus dans Sidebar.tsx.
    assert "Sidebar.tsx" in generateur
    # Chromium : pas de logo dans le projet -> neutre, jamais un faux.
    assert "neutre" in generateur and "jamais un faux logo" in generateur
    # Robot : les images existantes du projet.
    assert "robot-tete.webp" in generateur
    assert "robot-corps.webp" in generateur
    # La fabrication refuse si une icône manque.
    assert "icone absente pour la ligne" in lire(CREER)


def test_robot_bienvenue_et_entete_tailles():
    for echelle, (largeur, hauteur) in {
            100: (164, 314), 125: (205, 392),
            150: (246, 471), 200: (328, 628)}.items():
        l, h, _ = entete_bmp(ICONES / f"robot-grand-{echelle}.bmp")
        assert (l, h) == (largeur, hauteur)
    l, h, _ = entete_bmp(ICONES / "robot-petit-100.bmp")
    assert (l, h) == (55, 58)


# ── mise à jour silencieuse, désinstallation ─────────────────────────────────

def test_mise_a_jour_silencieuse_aucune_question_choix_gardes():
    texte = lire(ISS)
    assert "WizardSilent" in texte
    # Choix déjà enregistrés : fichier intact, applis pas relancées.
    assert "if not ChoixExistant then" in texte
    assert "EcrireChoix(False)" in texte
    # Sans choix enregistré : tout allumé (Complet), rien ne disparaît.
    assert "AppliquerProfil(ProfilComplet, DejaInstalle)" in texte
    assert "GarderChromiumPresent" in texte
    # Bureau/démarrage non touchés en silence : la synchro des tâches
    # n'a lieu qu'au clic sur Installer (page Prêt).
    assert "WizardSelectTasks('bureau')" in texte
    assert "UsePreviousAppDir=yes" in texte        # dossier gardé
    assert "UsePreviousTasks=yes" in texte
    # Aucune question en silence : les MsgBox de choix sont interactives.
    assert "if not WizardSilent then" in texte


def test_desinstallation_dossier_change_fichiers_marexgen_seulement():
    texte = sans_commentaires_iss(lire(ISS))
    bloc = texte.split("[UninstallDelete]", 1)[1].split("\n[", 1)[0]
    # Jamais le dossier entier : {app} seulement en dirifempty (vide).
    assert 'filesandordirs; Name: "{app}"' not in bloc
    assert 'Type: files; Name: "{app}"' not in bloc
    assert "dirifempty" in bloc
    assert "userappdata" not in bloc               # données conservées


def test_scripts_ascii_pur_et_casse_variables():
    for chemin in (ASSEMBLER, CREER, COMMUN, PUBLIER):
        octets = chemin.read_bytes()
        fautifs = sorted({o for o in octets if o >= 128})
        assert not fautifs, f"{chemin.name} : octets non ASCII {fautifs}"
        code = "\n".join(l for l in lire(chemin).splitlines()
                         if not l.lstrip().startswith("#"))
        options = set(re.findall(r"\[switch\]\$(\w+)", code))
        noms = set(re.findall(r"\$(\w+)", code))
        for option in options:
            assert {n for n in noms if n.lower() == option.lower()} == {option}
    # Piège PowerShell 5.1 : 2>$null seulement avec ErrorActionPreference
    # baissé autour (déjà le cas dans les scripts existants).
    for chemin in (ASSEMBLER, CREER, PUBLIER):
        lignes = lire(chemin).splitlines()
        for i, ligne in enumerate(lignes):
            if "2>$null" in ligne and not ligne.lstrip().startswith("#"):
                contexte = "\n".join(lignes[max(0, i - 3):i + 1])
                assert '"Continue"' in contexte, f"{chemin.name}:{i + 1}"


def test_rien_que_inno_ne_sait_pas_compiler():
    """Vu a la compilation reelle (Inno Setup 6.7.3)."""
    texte = lire(ISS)
    for inconnu in ("TScrollBox", ".SetFocus", "SaveStringToFile("):
        assert inconnu not in texte, inconnu
    # Dans [Code], « ; » n'ouvre pas un commentaire.
    script = (RACINE / "scripts" / "creer-installateur.ps1").read_text(encoding="utf-8")
    assert '$code += "; ' not in script
