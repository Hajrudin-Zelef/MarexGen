# assembler-portable.ps1 -- assemble un bundle portable MarexGen (Task 3).
#
# A executer SUR la machine Windows 11, apres scripts\build-windows.ps1 :
#   powershell -ExecutionPolicy Bypass -File scripts\assembler-portable.ps1
#
# Produit un dossier autonome (MarexGen-portable\) : exe + pont Python +
# Python 3.12.10 embarque + Chromium embarque. Le PC destinataire n'a besoin
# d'aucun outil : double-clic sur MarexGen.exe.
#
# Idempotent : relancable, garde Python/Chromium deja presents, refait les
# copies applicatives. NOTE : script en ASCII pur (cf. build-windows.ps1) --
# l'accent du dossier "python-embarque" est construit via [char]0xE9.
#
# Options :
#   -DossierSortie <chemin>  destination (defaut : <racine>\MarexGen-portable)
#   -Zip                     produit aussi MarexGen-portable.zip
#   -PythonZip <chemin>      zip Python 3.12.10 deja telecharge (sinon: dl)

param(
    [string]$DossierSortie = "",
    [switch]$Zip,
    [string]$PythonZip = ""
)

$ErrorActionPreference = "Stop"

function Echec {
    param([string]$Message)
    Write-Host ""
    Write-Host "ERREUR : $Message" -ForegroundColor Red
    Write-Host "Assemblage interrompu -- corrigez le point ci-dessus puis relancez." -ForegroundColor Yellow
    exit 1
}

function Etape { param([string]$Message) Write-Host ""; Write-Host "== $Message" -ForegroundColor Cyan }
function Ok { param([string]$Message) Write-Host "   [ok] $Message" -ForegroundColor Green }

function Exec {
    param([string]$Nom, [scriptblock]$Action)
    & $Action
    if ($LASTEXITCODE -ne 0) {
        Echec "$Nom a echoue (code de sortie $LASTEXITCODE). Voir les messages ci-dessus."
    }
}

# -- etape 0 : racine + dossier de sortie --------------------------------------
$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Racine
if ($DossierSortie -eq "") { $DossierSortie = Join-Path $Racine "MarexGen-portable" }
Etape "0/8 - Racine : $Racine"
Etape "0/8 - Sortie : $DossierSortie"

$NomPython = "python-embarqu$([char]0xE9)"   # nom exact exige par win/main.go
$exeSource = Join-Path $Racine "win\build\bin\MarexGen.exe"
if (-not (Test-Path $exeSource)) {
    Echec "MarexGen.exe absent ($exeSource). Lancez d'abord scripts\build-windows.ps1."
}
foreach ($f in @("agent_chat.py", "navigateur.py", "requirements.txt")) {
    if (-not (Test-Path (Join-Path $Racine $f))) { Echec "$f absent a la racine." }
}
if (-not (Test-Path (Join-Path $Racine "src\bridge.py"))) { Echec "src\bridge.py absent." }
Ok "Sources et exe de build trouves."

# -- etape 1 : creer / rafraichir le dossier de sortie -------------------------
Etape "1/8 - Dossier de sortie + fichiers applicatifs"
New-Item -ItemType Directory -Force -Path $DossierSortie | Out-Null
$pythonDir = Join-Path $DossierSortie $NomPython

Copy-Item -Force $exeSource (Join-Path $DossierSortie "MarexGen.exe")
Copy-Item -Force (Join-Path $Racine "agent_chat.py") $DossierSortie
Copy-Item -Force (Join-Path $Racine "navigateur.py") $DossierSortie
Copy-Item -Force (Join-Path $Racine "requirements.txt") $DossierSortie
$srcDest = Join-Path $DossierSortie "src"
New-Item -ItemType Directory -Force -Path $srcDest | Out-Null
Get-ChildItem (Join-Path $Racine "src") -Filter "*.py" | ForEach-Object {
    Copy-Item -Force $_.FullName $srcDest
}
Ok "Exe, src\*.py, agent_chat.py, navigateur.py, requirements.txt copies."

# -- etape 2 : Python embarque 3.12.10 -----------------------------------------
Etape "2/8 - Python embarque 3.12.10 ($NomPython)"
if (-not (Test-Path (Join-Path $pythonDir "python.exe"))) {
    $zip = $PythonZip
    if ($zip -eq "" -or -not (Test-Path $zip)) {
        $zip = Join-Path $Racine "python-3.12.10-embed-amd64.zip"
        if (-not (Test-Path $zip)) {
            $url = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
            $tmp = Join-Path $env:TEMP "python-3.12.10-embed-amd64.zip"
            Write-Host "   Telechargement Python 3.12.10 embed (~10 Mo)..."
            Invoke-WebRequest -Uri $url -OutFile $tmp
            $zip = $tmp
        }
    }
    $dezip = Join-Path $env:TEMP "python-embed-marexgen"
    if (Test-Path $dezip) { Remove-Item -Recurse -Force $dezip }
    Expand-Archive -Path $zip -DestinationPath $dezip -Force
    if (Test-Path $pythonDir) { Remove-Item -Recurse -Force $pythonDir }
    Move-Item $dezip $pythonDir
    Ok "Python embarque extrait dans $pythonDir"
} else {
    Ok "Python embarque deja present."
}

# Activer "import site" dans python312._pth (requis pour pip/site-packages).
$pth = Join-Path $pythonDir "python312._pth"
if (Test-Path $pth) {
    $lignes = Get-Content $pth
    $modifie = $false
    $lignes = $lignes | ForEach-Object {
        if ($_ -eq "#import site") { $modifie = $true; "import site" } else { $_ }
    }
    if ($modifie) { Set-Content -Path $pth -Value $lignes -Encoding ascii; Ok "import site active dans python312._pth" }
}

$python = Join-Path $pythonDir "python.exe"

# -- etape 3 : pip -------------------------------------------------------------
Etape "3/8 - pip"
$pipOk = $false
& $python -m pip --version 2>$null
if ($LASTEXITCODE -eq 0) { $pipOk = $true }
if (-not $pipOk) {
    $getPip = Join-Path $Racine "get-pip.py"
    if (-not (Test-Path $getPip)) {
        Write-Host "   Telechargement get-pip.py..."
        Invoke-WebRequest -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile $getPip
    }
    Exec "get-pip.py" { & $python $getPip }
}
& $python -m pip --version
if ($LASTEXITCODE -ne 0) { Echec "pip toujours absent dans le Python embarque." }
Ok "pip operationnel."

# -- etape 4 : dependances Python (target = site-packages du bundle) ----------
Etape "4/8 - Dependances Python (requirements.txt epingle)"
$site = Join-Path $pythonDir "Lib\site-packages"
New-Item -ItemType Directory -Force -Path $site | Out-Null
Exec "pip install --target" { & $python -m pip install --target $site -r (Join-Path $Racine "requirements.txt") }
Ok "Dependances installees dans $site"

# -- etape 5 : Chromium portable ----------------------------------------------
Etape "5/8 - Chromium pour Playwright (ms-playwright)"
$playwright = Join-Path $DossierSortie "ms-playwright"
New-Item -ItemType Directory -Force -Path $playwright | Out-Null
$env:PLAYWRIGHT_BROWSERS_PATH = $playwright
Exec "playwright install chromium" { & $python -m playwright install chromium }
if (-not (Get-ChildItem $playwright -Directory -Filter "chromium-*" -ErrorAction SilentlyContinue)) {
    Echec "Chromium absent dans $playwright apres installation."
}
Ok "Chromium embarque dans $playwright"

# -- etape 6 : smoke test Python ----------------------------------------------
Etape "6/8 - Smoke test des dependances"
$code = "import interpreter, litellm, playwright, cryptography; print('ok')"
Exec "smoke test imports" { & $python -c $code }
if (-not (Test-Path (Join-Path $DossierSortie "MarexGen.exe"))) { Echec "MarexGen.exe manquant dans la sortie." }
if (-not (Test-Path (Join-Path $DossierSortie "src\bridge.py"))) { Echec "src\bridge.py manquant dans la sortie." }
Ok "Imports + arborescence valides."

# -- etape 7 : zip optionnel ---------------------------------------------------
if ($Zip) {
    Etape "7/8 - Archive zip"
    $archive = Join-Path $Racine "MarexGen-portable.zip"
    Compress-Archive -Path (Join-Path $DossierSortie "*") -DestinationPath $archive -Force
    Ok "Archive produite : $archive"
}

# -- etape 8 : resume ----------------------------------------------------------
Etape "8/8 - Termine"
Write-Host ""
Write-Host "Bundle pret : $DossierSortie" -ForegroundColor White
Write-Host "  - Copiez le dossier sur le PC destinataire et double-cliquez MarexGen.exe." -ForegroundColor White
Write-Host "  - Aucun Python/Go/Node requis sur la cible ; donnees dans %APPDATA%\MarexGen." -ForegroundColor White
Write-Host "  - Premier lancement : creation du coffre dans l'UI + saisie des cles API." -ForegroundColor White
Write-Host "  - Reassemblez apres chaque nouveau build pour mettre a jour." -ForegroundColor White
