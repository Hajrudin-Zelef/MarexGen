# build-windows.ps1 -- build de l'app Windows MarexGen (Task 12).
#
# A executer SUR la machine Windows 11, depuis n'importe ou :
#   powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1
#   (ou clic droit -> Executer avec PowerShell depuis le dossier scripts)
#
# Idempotent : peut etre relance autant de fois que necessaire -- chaque etape
# saute ou refait proprement ce qui est deja en place.
#
# NOTE : ce script est volontairement SANS accents (ASCII pur) -- Windows
# PowerShell 5.1 lit les fichiers .ps1 sans BOM en ANSI, ce qui transformerait
# les accents en caracteres moisis dans les messages.
#
# Option : -Venv  -> cree/utilise un venv Python a la racine du projet (.venv)
# au lieu d'installer les dependances dans le Python du systeme. Recommande :
# voir doc\2026-12-01-marexgen-notes-build.md (lancement avec -python).

param(
    [switch]$Venv
)

$ErrorActionPreference = "Stop"

# -- helpers d'affichage ------------------------------------------------------
function Echec {
    # Message d'erreur en rouge + arret propre (jamais de crash silencieux).
    param([string]$Message)
    Write-Host ""
    Write-Host "ERREUR : $Message" -ForegroundColor Red
    Write-Host "Build interrompu -- corrigez le point ci-dessus puis relancez le script." -ForegroundColor Yellow
    exit 1
}

function Etape {
    param([string]$Message)
    Write-Host ""
    Write-Host "== $Message" -ForegroundColor Cyan
}

function Ok {
    param([string]$Message)
    Write-Host "   [ok] $Message" -ForegroundColor Green
}

# Lot 19-3 : sans la vraie cle publique de licence, construction
# refusee. Les trois copies (win, tools, src) doivent etre identiques
# et contenir une cle Ed25519 en base64 (32 octets), pas l'emplacement
# vide livre A_REMPLACER_PAR_LA_CLE_PUBLIQUE.
function VerifierClePubliqueLicence {
    param([string]$RacineProjet)
    $contenus = @()
    foreach ($dossier in @("win", "tools", "src")) {
        $chemin = Join-Path $RacineProjet "$dossier\cle_publique.txt"
        if (-not (Test-Path $chemin)) {
            Echec "Cle publique de licence absente ($dossier\cle_publique.txt) : lancez d'abord python scripts\creer-cle-licence.py sur le PC vendeur, puis relancez. Construction refusee."
        }
        $contenus += (Get-Content -Raw $chemin).Trim()
    }
    if (($contenus[0] -ne $contenus[1]) -or ($contenus[0] -ne $contenus[2])) {
        Echec "Les trois cle_publique.txt (win, tools, src) different : relancez python scripts\creer-cle-licence.py sur le PC vendeur. Construction refusee."
    }
    $valide = $false
    if ($contenus[0] -ne "A_REMPLACER_PAR_LA_CLE_PUBLIQUE") {
        try {
            $valide = ([Convert]::FromBase64String($contenus[0]).Length -eq 32)
        } catch {
            $valide = $false
        }
    }
    if (-not $valide) {
        Echec "Cle publique de licence pas encore creee : lancez d'abord python scripts\creer-cle-licence.py sur le PC vendeur, puis relancez. Construction refusee."
    }
    Ok "Cle publique de licence en place (win, tools, src identiques)."
}


# Execute une commande externe ; arret immediat si code de sortie != 0.
function Exec {
    param([string]$Nom, [scriptblock]$Action)
    & $Action
    if ($LASTEXITCODE -ne 0) {
        Echec "$Nom a echoue (code de sortie $LASTEXITCODE). Voir les messages ci-dessus."
    }
}

# -- etape 0 : racine du projet -----------------------------------------------
$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
VerifierClePubliqueLicence $Racine
. (Join-Path $PSScriptRoot "commun-version.ps1")
$VersionApp = LireVersionMarexGen $Racine
Set-Location $Racine
Etape "0/8 - Racine du projet : $Racine"

# -- etape 1 : Go present ? ---------------------------------------------------
Etape "1/8 - Verification de Go"
if (-not (Get-Command go -ErrorAction SilentlyContinue)) {
    Echec "Go n'est pas trouve dans le PATH. Installez Go (https://go.dev/dl/, derniere version stable -- win/go.mod exige la ligne 1.27), rouvrez le terminal et relancez."
}
$goVersion = go version 2>$null
if ($LASTEXITCODE -ne 0) { Echec "Go est present mais 'go version' a echoue." }
Ok "$goVersion"

# -- etape 2 : CLI Wails presente ? -------------------------------------------
Etape "2/8 - Verification de la CLI Wails"
if (-not (Get-Command wails -ErrorAction SilentlyContinue)) {
    Write-Host ""
    Write-Host "La CLI Wails n'est pas installee. Pour l'installer, copiez-collez cette commande puis relancez le script :" -ForegroundColor Yellow
    Write-Host "    go install github.com/wailsapp/wails/v2/cmd/wails@latest" -ForegroundColor White
    Write-Host ""
    Echec "CLI Wails absente (installation ci-dessus)."
}
Ok "CLI Wails trouvee."

# Prerequis WebView2 (runtime Microsoft, preinstalle sur Windows 11 normalement) :
$webview2 = Get-ItemProperty "HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" -ErrorAction SilentlyContinue
if (-not $webview2) {
    $webview2 = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" -ErrorAction SilentlyContinue
}
if ($webview2) { Ok "Runtime WebView2 detecte." }
else { Write-Host "   [attention] Runtime WebView2 non detecte dans le registre -- Windows 11 l'embarque par defaut ; si l'app ne s'ouvre pas, installez-le : https://developer.microsoft.com/microsoft-edge/webview2/" -ForegroundColor Yellow }

# -- etape 3 : Python present + version ? -------------------------------------
Etape "3/8 - Verification de Python"
$pythonCmd = "python"
if ($Venv) {
    # Recommandation : venv isole a la racine du projet (dossier .venv).
    $venvDir = Join-Path $Racine ".venv"
    $venvPython = Join-Path $venvDir "Scripts\python.exe"
    if (-not (Test-Path $venvPython)) {
        if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
            Echec "Python n'est pas trouve dans le PATH : impossible de creer le venv. Installez Python 3.10+ (https://www.python.org/downloads/, cocher 'Add to PATH'), puis relancez."
        }
        Exec "python -m venv .venv" { python -m venv $venvDir }
        Ok "Venv cree dans $venvDir"
    } else {
        Ok "Venv existant : $venvDir"
    }
    $pythonCmd = $venvPython
} else {
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
        Write-Host ""
        Write-Host "Python n'est pas trouve dans le PATH. Deux options :" -ForegroundColor Yellow
        Write-Host "  a) Installez Python 3.10+ (https://www.python.org/downloads/, cocher 'Add to PATH'), relancez." -ForegroundColor White
        Write-Host "  b) Utilisez un venv isole :  powershell -File scripts\build-windows.ps1 -Venv" -ForegroundColor White
        Write-Host ""
        Echec "Python absent."
    }
}
$pyVersion = & $pythonCmd -c "import sys; print('%d.%d.%d' % sys.version_info[:3])"
if ($LASTEXITCODE -ne 0) { Echec "'python' repond mais plante -- verifiez l'installation." }
$pyMajeur = [int]($pyVersion.Split(".")[0])
$pyMineur = [int]($pyVersion.Split(".")[1])
if (($pyMajeur -lt 3) -or ($pyMajeur -eq 3 -and $pyMineur -lt 10)) {
    Echec "Python $pyVersion trop ancien : le pont requiert Python 3.10 ou plus recent (developpe et teste avec 3.13)."
}
Ok "Python $pyVersion (commande : $pythonCmd)"

# -- etape 4 : dependances Python (idempotent) --------------------------------
Etape "4/8 - Installation des dependances Python (requirements.txt)"
Exec "pip install -r requirements.txt" { & $pythonCmd -m pip install -r (Join-Path $Racine "requirements.txt") }
Ok "Dependances Python en place (open-interpreter, litellm, playwright, cryptography)."

# -- etape 5 : Chromium pour Playwright (saute si deja installe) --------------
Etape "5/8 - Navigateur Chromium pour Playwright"
# Detection : le cache des navigateurs Playwright (LOCALAPPDATA\ms-playwright)
# doit contenir un dossier chromium-*. S'il existe, l'install est deja faite.
$cachePw = Join-Path $env:LOCALAPPDATA "ms-playwright"
$chromiumExistant = $false
if (Test-Path $cachePw) {
    if (Get-ChildItem $cachePw -Directory -Filter "chromium-*" -ErrorAction SilentlyContinue) {
        $chromiumExistant = $true
    }
}
if ($chromiumExistant) {
    Ok "Chromium deja installe ($cachePw) -- installation sautee."
} else {
    Write-Host "   Chromium absent : telechargement (~150 Mo, une seule fois)..."
    Exec "playwright install chromium" { & $pythonCmd -m playwright install chromium }
    Ok "Chromium installe."
}

# -- etape 6 : frontend (npm install + build) ---------------------------------
Etape "6/8 - Frontend React (npm install + npm run build)"
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Echec "npm n'est pas trouve dans le PATH. Installez Node.js LTS (https://nodejs.org/) puis relancez."
}
Push-Location (Join-Path $Racine "win\frontend")
try {
    Exec "npm install" { npm install }
    Ok "Dependances npm en place."
    Exec "npm run build" { npm run build }
    Ok "Frontend construit dans win\frontend\dist."
} finally {
    Pop-Location
}

# -- etape 7 : build Wails (le .exe) ------------------------------------------
Etape "7/8 - Build Wails (MarexGen.exe)"
Push-Location (Join-Path $Racine "win")
try {
    # wails build pose les tags desktop,production (build reel -- sans eux, le
    # binaire n'est qu'un stub qui refuse de demarrer, comportement Wails v2).
    Exec "wails build" { wails build -ldflags "-X main.versionApp=$VersionApp" }
} finally {
    Pop-Location
}

$exe = Join-Path $Racine "win\build\bin\MarexGen.exe"
if (-not (Test-Path $exe)) {
    Echec "Le build s'est termine sans erreur mais $exe est introuvable -- verifiez la sortie de wails build ci-dessus."
}
Ok "Exe produit : $exe"

# -- etape 8 : rappel du contrat de lancement ---------------------------------
Etape "8/8 - Termine"
Write-Host ""
Write-Host "Build termine. RAPPEL DE LANCEMENT (details dans doc\2026-12-01-marexgen-notes-build.md) :" -ForegroundColor White
Write-Host "  - Lancer l'exe AVEC la racine du projet comme repertoire de travail (raccourci avec 'Demarrer dans' = $Racine), sinon le pont src\bridge.py est introuvable."
if ($Venv) {
    Write-Host "  - Venv utilise : lancer avec  -python `"$((Resolve-Path (Join-Path $Racine '.venv\Scripts\python.exe')).Path)`" src\bridge.py"
} else {
    Write-Host "  - Python du systeme : l'app lance 'python src\bridge.py' par defaut (chemin avec espaces -> forme quotee, cf. notes)."
}
Write-Host "  - coffre.enc doit etre present a la racine du projet (sinon : python setup_coffre.py)."
Write-Host "  - Pour voir les erreurs du pont (stderr), lancer l'exe depuis un terminal, pas par double-clic."
