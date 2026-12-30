"""Contrôle statique de l'installateur (lots 19-1 et 19-6).

Aucun Windows ni Inno Setup ici : on vérifie le texte des scripts et du
.iss — ASCII pur, pas de droits administrateur, données de l'utilisateur
jamais touchées, contrôle du paquet présent, WebView2, AppId fixe.
La page Choix du lot 19-6 est couverte par test_lot19_6_installateur.py.
"""

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
ASSEMBLER = RACINE / "scripts" / "assembler-portable.ps1"
CREER = RACINE / "scripts" / "creer-installateur.ps1"
ISS = RACINE / "scripts" / "installateur" / "MarexGen.iss"
GITIGNORE = RACINE / ".gitignore"

SHA256_PYTHON = (
    "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
)
GUID_WEBVIEW2 = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"

INTERDITS_PAQUET = [
    "coffre.enc", "parametres.json", "securite.json", "prompt_systeme.txt",
    "memoire.txt", "*.log", "AGENTS.md", "data", ".git", "Docs Priv",
]


def lire(chemin):
    return chemin.read_text(encoding="utf-8-sig")


def sans_commentaires_iss(texte):
    """Le .iss sans ses lignes de commentaire (;) : seuls les ordres comptent."""
    return "\n".join(
        ligne for ligne in texte.splitlines()
        if not ligne.lstrip().startswith(";"))


# ── ASCII pur ────────────────────────────────────────────────────────────────

def test_scripts_ascii_pur():
    for chemin in (ASSEMBLER, CREER):
        octets = chemin.read_bytes()
        fautifs = sorted({o for o in octets if o >= 128})
        assert not fautifs, f"{chemin.name} : octets non ASCII {fautifs}"
    # Accents du .iss : Inno Setup demande l'UTF-8 avec BOM.
    assert ISS.read_bytes().startswith(b"\xef\xbb\xbf")


# ── assembler-portable.ps1 (section 3) ───────────────────────────────────────

def test_assembler_skills_et_lancement():
    texte = lire(ASSEMBLER)
    assert ".agent\\skills" in texte
    assert "SKILL.md" in texte
    for requis in ("MarexGen.exe", "agent_chat.py", "navigateur.py",
                   "src\\bridge.py", "modules.json"):
        assert requis in texte


def test_assembler_sha256_python_ecrite_et_verifiee():
    texte = lire(ASSEMBLER)
    assert SHA256_PYTHON in texte
    assert re.fullmatch(r"[0-9a-f]{64}", SHA256_PYTHON)
    assert "Get-FileHash" in texte
    assert "VerifierSha256Python" in texte


def test_assembler_sans_noms_confondus():
    """PowerShell ignore la casse : $zip et $Zip sont la même variable."""
    for chemin in (ASSEMBLER, CREER):
        code = "\n".join(l for l in lire(chemin).splitlines()
                         if not l.lstrip().startswith("#"))
        options = set(re.findall(r"\[switch\]\$(\w+)", code))
        noms = set(re.findall(r"\$(\w+)", code))
        for option in options:
            assert {n for n in noms if n.lower() == option.lower()} == {option}


def test_python_embarque_voit_marexgen():
    texte = lire(ASSEMBLER)
    assert '"..", "..\\src", "import site"' in texte
    assert "sitecustomize.py" in texte and "encoding='utf-8'" in texte
    assert '"name":"ping"' in texte      # vrai démarrage avant de livrer


def test_assembler_compilation_et_allegement():
    texte = lire(ASSEMBLER)
    assert "compileall" in texte
    # Seulement ce qui ne sert jamais : tests des modules, __pycache__
    # tiers en double, pip retiré du site-packages embarqué.
    assert '"tests"' in texte
    assert '"__pycache__"' in texte
    assert 'Join-Path $site "pip"' in texte
    assert "pip-*.dist-info" in texte
    assert "unchecked-hash" in texte     # dates arrondies par Inno Setup
    # Lot 19-6 : Chromium n'est plus collé dans le paquet.
    assert "playwright install chromium" not in texte
    assert "ms-playwright" in texte      # retiré/refusé, jamais embarqué


def test_controle_paquet_bloquant_dans_les_deux_scripts():
    for chemin in (ASSEMBLER, CREER):
        texte = lire(chemin)
        assert "function ControlePaquet" in texte, chemin.name
        for interdit in INTERDITS_PAQUET:
            assert interdit in texte, f"{chemin.name} : {interdit} absent"
        # Un élément trouvé = arrêt avec erreur.
        assert "Echec" in texte


# ── creer-installateur.ps1 (section 4) ───────────────────────────────────────

def test_creer_enchaine_tout():
    texte = lire(CREER)
    assert "SansConstruction" in texte
    assert "build-windows.ps1" in texte
    assert "assembler-portable.ps1" in texte
    assert "MarexGen-Installation.exe" in texte
    assert "SHA256:" in texte
    assert "Get-FileHash" in texte


def test_creer_webview2_officiel_signe_microsoft():
    texte = lire(CREER)
    assert "https://go.microsoft.com/fwlink/p/?LinkId=2124703" in texte
    assert "Get-AuthenticodeSignature" in texte
    assert "Microsoft Corporation" in texte
    assert "MicrosoftEdgeWebview2Setup.exe" in texte


def test_creer_cherche_inno_aux_trois_endroits():
    texte = lire(CREER)
    assert "ProgramFiles(x86)" in texte
    assert "$env:ProgramFiles" in texte
    assert "$env:LOCALAPPDATA" in texte
    assert "Inno Setup 6\\ISCC.exe" in texte


def test_installation_dans_gitignore():
    assert "Installation/" in lire(GITIGNORE)


# ── MarexGen.iss (section 4) ─────────────────────────────────────────────────

def test_iss_par_utilisateur_sans_admin():
    texte = lire(ISS)
    assert "PrivilegesRequired=lowest" in texte
    assert "PrivilegesRequired=admin" not in texte
    assert "PrivilegesRequired=poweruser" not in texte
    assert "DefaultDirName={localappdata}\\Programs\\MarexGen" in texte


def test_iss_64_bits_et_windows_minimum():
    texte = lire(ISS)
    assert "ArchitecturesAllowed=x64compatible" in texte
    assert "ArchitecturesInstallIn64BitMode=x64compatible" in texte
    assert "MinVersion=10.0.17763" in texte


def test_iss_francais_pages_classiques():
    # Lot 19-6 : Bienvenue, Conditions, Dossier, Choix, Prêt, Fin.
    texte = lire(ISS)
    assert "compiler:Languages\\French.isl" in texte
    assert "DisableWelcomePage=no" in texte
    assert "DisableDirPage=no" in texte
    assert "DisableProgramGroupPage=yes" in texte
    assert "LicenseFile=conditions.txt" in texte
    assert "[Components]" not in texte
    assert "Ouvrir MarexGen" in texte
    assert "postinstall" in texte


def test_iss_appid_fixe_et_version_lue_dans_exe():
    texte = lire(ISS)
    assert re.search(
        r"AppId=\{\{[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-"
        r"[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\}", texte)
    assert "GetVersionNumbersString" in texte
    assert "MarexGen.exe" in texte


def test_iss_raccourcis_et_demarrage_windows():
    texte = lire(ISS)
    assert "{autodesktop}\\MarexGen" in texte
    assert "{group}\\MarexGen" in texte
    # Case décochée, même mécanisme que poserAuto : Run HKCU, "MarexGen",
    # "<exe>" --cache.
    assert "Flags: unchecked" in texte
    assert "Software\\Microsoft\\Windows\\CurrentVersion\\Run" in texte
    assert 'ValueName: "MarexGen"' in texte
    assert "--cache" in texte
    assert "Root: HKCU" in texte
    # Seulement la nôtre : un autre MarexGen du PC garde la sienne.
    assert "uninsdeletevalue" not in texte
    assert "RegQueryStringValue(HKCU, CleRun" in texte
    assert "RegDeleteValue(HKCU" in texte


def test_iss_webview2_detecte_puis_installe_silencieusement():
    texte = lire(ISS)
    assert GUID_WEBVIEW2 in texte
    assert "EdgeUpdate\\Clients" in texte
    assert "'pv'" in texte
    assert "MicrosoftEdgeWebview2Setup.exe" in texte
    assert "/silent /install" in texte
    assert "dontcopy" in texte
    # Échec : phrase claire, installation conservée.
    assert "MarexGen est installé, mais il manque un composant de Microsoft" in texte


def test_iss_mise_a_jour_sans_melange():
    texte = lire(ISS)
    # MarexGen se cache au lieu de quitter : fermeture demandée, puis restes
    # sans fenêtre (Python, Chromium) arrêtés avant de remplacer les fichiers.
    assert "CloseApplications=no" in texte
    assert "AttendreFermeture()" in texte and "MB_RETRYCANCEL" in texte
    assert "[InstallDelete]" in texte
    for element in ("{app}\\src", "{app}\\.agent", "{app}\\modules.json",
                    "{app}\\python-embarqu*"):
        assert element in texte
    # Lot 19-6 : l'installateur ne retire jamais Chromium (un Chromium
    # déjà là reste, mise à jour silencieuse comprise).
    bloc = sans_commentaires_iss(texte).split(
        "[InstallDelete]", 1)[1].split("\n[", 1)[0]
    assert "ms-playwright" not in bloc


def test_iss_donnees_jamais_touchees():
    texte = sans_commentaires_iss(lire(ISS))
    # Aucune écriture/suppression vers le dossier de données : %APPDATA%
    # n'apparaît que dans la phrase de désinstallation.
    for section in ("[Files]", "[InstallDelete]", "[UninstallDelete]",
                    "[Dirs]", "[Registry]"):
        if section in texte:
            bloc = texte.split(section, 1)[1].split("\n[", 1)[0]
            assert "userappdata" not in bloc, section
            assert "APPDATA" not in bloc, section
    assert "UninstallDisplayName=MarexGen" in texte
    assert "%APPDATA%\\MarexGen" in texte
    assert "conservées" in texte


def test_iss_place_disque_et_aucune_securite_modifiee():
    texte = sans_commentaires_iss(lire(ISS))
    # Place vérifiée sur le disque du dossier choisi (lot 19-6).
    assert "GetSpaceOnDisk64(Disque, Libre, Total)" in texte
    assert "ExtractFileDrive(WizardDirValue)" in texte
    assert "PrepareToInstall" in texte
    for interdit in ("netsh", "Add-MpPreference", "ExclusionPath",
                     "firewall", "pare-feu"):
        assert interdit not in texte
    for chemin in (ASSEMBLER, CREER):
        texte_script = lire(chemin)
        for interdit in ("netsh", "Add-MpPreference", "ExclusionPath"):
            assert interdit not in texte_script
