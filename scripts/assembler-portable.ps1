# assembler-portable.ps1 -- assemble un bundle portable MarexGen (Task 3,
# complete au lot 19-1 : skills, compilation a l'avance, allegement,
# controle bloquant du contenu, SHA-256 du Python telecharge).
#
# A executer SUR la machine Windows 11, apres scripts\build-windows.ps1 :
#   powershell -ExecutionPolicy Bypass -File scripts\assembler-portable.ps1
#
# Produit un dossier autonome (MarexGen-portable\) : exe, pont Python,
# .agent\skills, Python 3.12.10 embarque. Chromium n'est plus colle
# dans le paquet (lot 19-6) : il se telecharge seulement si la personne
# le choisit a l'installation. Le PC
# destinataire n'a besoin d'aucun outil : double-clic sur MarexGen.exe.
# Ce dossier est aussi la matiere premiere de l'installateur
# (scripts\creer-installateur.ps1).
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
# La barre de telechargement ralentit beaucoup PowerShell 5.1.
$ProgressPreference = "SilentlyContinue"

# SHA-256 officielle attendue de python-3.12.10-embed-amd64.zip.
# python.org ne publie qu'un MD5 pour ce zip : valeur relevee et recoupee
# sur plusieurs sources independantes le 2026-12-28 (voir rapport lot 19-1).
# Toute difference = arret, rien n'est extrait.
$Sha256PythonZip = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"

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

# Verifie la SHA-256 du zip Python contre la valeur ecrite ci-dessus.
function VerifierSha256Python {
    param([string]$ZipPython)
    $hash = (Get-FileHash -Path $ZipPython -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hash -ne $Sha256PythonZip) {
        Echec "SHA-256 du zip Python inattendue pour $ZipPython : $hash (attendue : $Sha256PythonZip). Fichier refuse, rien n'a ete extrait. Supprimez-le et relancez pour le retelecharger depuis python.org."
    }
    Ok "SHA-256 du zip Python verifiee."
}

# Controle final bloquant du paquet (lot 19-1, brief section 3) : aucune
# donnee personnelle ni fichier prive ne doit partir dans le bundle.
# - Partout, y compris dans les modules tiers et Chromium : coffre,
#   reglages, memoire, prompt personnel.
# - Hors modules tiers (site-packages), qui ont leurs propres dossiers
#   "data"/journaux legitimes : en plus data\, .git\, Docs Prive,
#   *.log et AGENTS.md.
# - ms-playwright present = refus (lot 19-6) : Chromium ne doit plus
#   etre colle dans le paquet, l'installateur deviendrait gros pour
#   tout le monde.
# Un seul element trouve : arret avec erreur, liste affichee.
function ControlePaquet {
    param([string]$Dossier, [string]$NomPython)
    $interditsPartout = @("coffre.enc", "parametres.json", "securite.json",
                          "prompt_systeme.txt", "memoire.txt",
                          "cle-licence.enc", "registre.enc", "licence.json")
    $prefixesTiers = @("$NomPython\Lib\site-packages\")
    $trouves = @()
    Get-ChildItem -Path $Dossier -Recurse -Force | ForEach-Object {
        $relatif = $_.FullName.Substring($Dossier.Length).TrimStart("\")
        $nom = $_.Name
        $tiers = $false
        foreach ($prefixe in $prefixesTiers) {
            if ($relatif.StartsWith($prefixe, [System.StringComparison]::OrdinalIgnoreCase)) {
                $tiers = $true
            }
        }
        if (-not $_.PSIsContainer) {
            if (($interditsPartout -contains $nom) -or ($nom -like "coffre.enc.*")) {
                $trouves += $relatif
            } elseif (-not $tiers -and (($nom -like "*.log") -or ($nom -eq "AGENTS.md"))) {
                $trouves += $relatif
            }
        } elseif (-not $tiers) {
            if (($nom -eq "data") -or ($nom -eq ".git") -or ($nom -like "Docs Priv*")) {
                $trouves += "$relatif\"
            }
        }
    }
    if ($trouves.Count -gt 0) {
        Write-Host "   Elements interdits trouves dans le paquet :" -ForegroundColor Red
        $trouves | ForEach-Object { Write-Host "     - $_" -ForegroundColor Red }
        Echec "controle du paquet refuse : $($trouves.Count) element(s) interdit(s) ci-dessus. Rien ne doit partir avec des donnees personnelles."
    }
    # Presence de tout ce que l'appli lit au lancement.
    if (Test-Path (Join-Path $Dossier "ms-playwright")) {
        Echec "controle du paquet refuse : ms-playwright dans le paquet. Chromium n'est plus colle dans l'installateur (lot 19-6), il se telecharge seulement si la personne le choisit."
    }
    foreach ($requis in @("MarexGen.exe", "agent_chat.py", "navigateur.py",
                         "VERSION", "composants-lourds.txt", "modules.json",
                         "src\bridge.py", ".agent\skills",
                         "$NomPython\python.exe")) {
        if (-not (Test-Path (Join-Path $Dossier $requis))) {
            Echec "controle du paquet refuse : $requis manquant dans $Dossier."
        }
    }
    $skills = Get-ChildItem (Join-Path $Dossier ".agent\skills") -Recurse -Filter "SKILL.md" -ErrorAction SilentlyContinue
    if (-not $skills) {
        Echec "controle du paquet refuse : aucun SKILL.md dans .agent\skills du paquet."
    }
    Ok "Controle du paquet : aucun element interdit, lancement complet."
}

# -- etape 0 : racine + dossier de sortie --------------------------------------
$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
. (Join-Path $PSScriptRoot "commun-version.ps1")
$VersionApp = LireVersionMarexGen $Racine
Set-Location $Racine
if ($DossierSortie -eq "") { $DossierSortie = Join-Path $Racine "MarexGen-portable" }
$DossierSortie = [System.IO.Path]::GetFullPath($DossierSortie)
Etape "0/10 - Racine : $Racine"
Etape "0/10 - Sortie : $DossierSortie"

$NomPython = "python-embarqu$([char]0xE9)"   # nom exact exige par win/main.go
$exeSource = Join-Path $Racine "win\build\bin\MarexGen.exe"
if (-not (Test-Path $exeSource)) {
    Echec "MarexGen.exe absent ($exeSource). Lancez d'abord scripts\build-windows.ps1."
}
foreach ($f in @("agent_chat.py", "navigateur.py", "requirements.txt",
                 "modules.json")) {
    if (-not (Test-Path (Join-Path $Racine $f))) { Echec "$f absent a la racine." }
}
if (-not (Test-Path (Join-Path $Racine "src\bridge.py"))) { Echec "src\bridge.py absent." }
# DOSSIER_SKILLS (src/bridge.py) : lu au lancement, a cote de l'exe.
$skillsSource = Join-Path $Racine ".agent\skills"
if (-not (Test-Path $skillsSource)) { Echec ".agent\skills absent a la racine." }
Ok "Sources et exe de build trouves."

# -- etape 1 : creer / rafraichir le dossier de sortie -------------------------
Etape "1/10 - Dossier de sortie + fichiers applicatifs"
New-Item -ItemType Directory -Force -Path $DossierSortie | Out-Null
$pythonDir = Join-Path $DossierSortie $NomPython

Copy-Item -Force $exeSource (Join-Path $DossierSortie "MarexGen.exe")
Copy-Item -Force (Join-Path $Racine "agent_chat.py") $DossierSortie
Copy-Item -Force (Join-Path $Racine "navigateur.py") $DossierSortie
Copy-Item -Force (Join-Path $Racine "requirements.txt") $DossierSortie
Copy-Item -Force (Join-Path $Racine "VERSION") $DossierSortie
# Lot 19-6 : la liste unique des modules, lue par l'installateur, le
# Go, le pont et l'ecran. Elle voyage a cote de l'exe, comme VERSION.
Copy-Item -Force (Join-Path $Racine "modules.json") $DossierSortie
$srcDest = Join-Path $DossierSortie "src"
New-Item -ItemType Directory -Force -Path $srcDest | Out-Null
# Repartir propre : un module supprime du depot ne doit pas survivre
# dans le paquet (pas de melange de deux versions).
Get-ChildItem $srcDest -Filter "*.py" -ErrorAction SilentlyContinue |
    Remove-Item -Force
$cacheSrc = Join-Path $srcDest "__pycache__"
if (Test-Path $cacheSrc) { Remove-Item -Recurse -Force $cacheSrc }
Get-ChildItem (Join-Path $Racine "src") -Filter "*.py" | ForEach-Object {
    Copy-Item -Force $_.FullName $srcDest
}
# Lot 19-3 : la cle publique de licence voyage avec src\licence.py.
Copy-Item -Force (Join-Path $Racine "src\cle_publique.txt") $srcDest
Ok "Exe, src\*.py, src\cle_publique.txt, agent_chat.py, navigateur.py, requirements.txt, modules.json copies."

# .agent\skills en entier (SKILL.md lus au lancement ; scripts, modeles et
# polices des skills utilises a l'activation), sauf AGENTS.md (interdit
# dans le paquet, cf. controle final) et les caches Python.
$skillsDest = Join-Path $DossierSortie ".agent\skills"
if (Test-Path $skillsDest) { Remove-Item -Recurse -Force $skillsDest }
New-Item -ItemType Directory -Force -Path $skillsDest | Out-Null
Get-ChildItem $skillsSource -Recurse -File | ForEach-Object {
    $relatif = $_.FullName.Substring($skillsSource.Length).TrimStart("\")
    if (($_.Name -eq "AGENTS.md") -or ($relatif -like "*\__pycache__\*") -or
        ($_.Extension -eq ".pyc")) {
        return
    }
    $cible = Join-Path $skillsDest $relatif
    New-Item -ItemType Directory -Force -Path (Split-Path $cible -Parent) | Out-Null
    Copy-Item -Force $_.FullName $cible
}
$nbSkills = (Get-ChildItem $skillsDest -Recurse -Filter "SKILL.md").Count
Ok ".agent\skills copie ($nbSkills skills, AGENTS.md exclus)."

# -- etape 2 : Python embarque 3.12.10 -----------------------------------------
Etape "2/10 - Python embarque 3.12.10 ($NomPython)"
$archivePython = $PythonZip
if ($archivePython -eq "" -or -not (Test-Path $archivePython)) {
    $archivePython = Join-Path $Racine "python-3.12.10-embed-amd64.zip"
}
if (-not (Test-Path (Join-Path $pythonDir "python.exe"))) {
    if (-not (Test-Path $archivePython)) {
        $url = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
        $tmp = Join-Path $env:TEMP "python-3.12.10-embed-amd64.zip"
        Write-Host "   Telechargement Python 3.12.10 embed (~10 Mo)..."
        Invoke-WebRequest -Uri $url -OutFile $tmp
        $archivePython = $tmp
    }
    VerifierSha256Python $archivePython
    $dezip = Join-Path $env:TEMP "python-embed-marexgen"
    if (Test-Path $dezip) { Remove-Item -Recurse -Force $dezip }
    Expand-Archive -Path $archivePython -DestinationPath $dezip -Force
    if (Test-Path $pythonDir) { Remove-Item -Recurse -Force $pythonDir }
    Move-Item $dezip $pythonDir
    Ok "Python embarque extrait dans $pythonDir"
} else {
    # Python deja extrait : si le zip est encore la, le verifier quand meme.
    if (Test-Path $archivePython) { VerifierSha256Python $archivePython }
    Ok "Python embarque deja present."
}

# Python embarque = isole : il ne voit ni le dossier du script lance, ni les
# variables PYTHON*. On lui donne donc le dossier de MarexGen et src\.
$pth = Join-Path $pythonDir "python312._pth"
Set-Content -Path $pth -Encoding ascii -Value @(
    "python312.zip", ".", "..", "..\src", "import site")
Ok "python312._pth : dossiers de MarexGen ajoutes, modules actives."

$python = Join-Path $pythonDir "python.exe"

# -- etape 3 : pip -------------------------------------------------------------
Etape "3/10 - pip"
$pipOk = $false
# PowerShell 5.1 : un message d'erreur redirige arreterait le script.
$ErrorActionPreference = "Continue"
& $python -m pip --version 2>$null
if ($LASTEXITCODE -eq 0) { $pipOk = $true }
$ErrorActionPreference = "Stop"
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
Etape "4/10 - Dependances Python (requirements.txt epingle)"
$site = Join-Path $pythonDir "Lib\site-packages"
New-Item -ItemType Directory -Force -Path $site | Out-Null
Exec "pip install --target" { & $python -m pip install --target $site -r (Join-Path $Racine "requirements.txt") }
# PYTHONIOENCODING est ignore par ce Python : UTF-8 pose ici, sinon les
# accents echanges avec l'appli seraient abimes.
Set-Content -Path (Join-Path $site "sitecustomize.py") -Encoding ascii -Value @(
    "import sys",
    "for _flux in (sys.stdin, sys.stdout, sys.stderr):",
    "    try:",
    "        _flux.reconfigure(encoding='utf-8')",
    "    except Exception:",
    "        pass")
Ok "Dependances installees dans $site"

# -- etape 5 : Chromium, plus colle dans le paquet (lot 19-6) -----------------
Etape "5/10 - Chromium : plus dans le paquet"
# Avant ce lot, ms-playwright etait telecharge ici et colle dans
# l'installateur pour tout le monde. Maintenant il se telecharge
# seulement si la personne le choisit a l'installation (ou plus tard
# dans Parametres -> Modules). Un ancien dossier d'assemblage peut
# encore le contenir : on le retire et on dit la place gagnee.
$playwright = Join-Path $DossierSortie "ms-playwright"
if (Test-Path $playwright) {
    $tailleChromium = (Get-ChildItem $playwright -Recurse -File |
        Measure-Object -Property Length -Sum).Sum
    Remove-Item -Recurse -Force $playwright
    Ok "Ancien ms-playwright retire du paquet : $([math]::Round($tailleChromium / 1048576, 1)) Mo de moins a coller dans l'installateur."
} else {
    Ok "Pas de ms-playwright dans le paquet : l'installateur reste petit pour tout le monde."
}

# -- etape 6 : smoke test Python ----------------------------------------------
Etape "6/10 - Smoke test des dependances"
# Sans ecriture de __pycache__ : l'allegement de l'etape 7 ne doit pas
# etre defait par le test lui-meme.
$env:PYTHONDONTWRITEBYTECODE = "1"
$code = "import interpreter, litellm, playwright, cryptography; print('ok')"
Exec "smoke test imports" { & $python -c $code }
Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue
if (-not (Test-Path (Join-Path $DossierSortie "MarexGen.exe"))) { Echec "MarexGen.exe manquant dans la sortie." }
if (-not (Test-Path (Join-Path $DossierSortie "src\bridge.py"))) { Echec "src\bridge.py manquant dans la sortie." }
Ok "Imports + arborescence valides."

# -- etape 7 : allegement (seulement ce qui ne sert jamais) --------------------
Etape "7/10 - Allegement du paquet"
# Tests des modules tiers.
$testsRetires = 0
Get-ChildItem $site -Recurse -Directory -Filter "tests" -ErrorAction SilentlyContinue |
    Sort-Object { $_.FullName.Length } -Descending | ForEach-Object {
        if (Test-Path $_.FullName) {
            Remove-Item -Recurse -Force $_.FullName
            $testsRetires++
        }
    }
# Resultats de mesures de litellm : jamais lus, et noms de fichiers trop longs
# pour Windows (260 caracteres au plus) chez quelqu'un au nom d'utilisateur long.
$mesures = Join-Path $site "litellm\proxy\guardrails\guardrail_hooks\litellm_content_filter\guardrail_benchmarks"
if (Test-Path $mesures) { Remove-Item -Recurse -Force $mesures }
# __pycache__ des modules tiers : refaits proprement a l'etape 8.
Get-ChildItem $site -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
    Sort-Object { $_.FullName.Length } -Descending | ForEach-Object {
        if (Test-Path $_.FullName) { Remove-Item -Recurse -Force $_.FullName }
    }
# pip : installe les dependances ici, jamais utilise sur le PC destinataire.
# (Relancer l'assemblage le reinstalle a l'etape 3, puis le retire ici.)
foreach ($pipChemin in @((Join-Path $site "pip"),
                         (Join-Path $pythonDir "Scripts\pip.exe"),
                         (Join-Path $pythonDir "Scripts\pip3.exe"),
                         (Join-Path $pythonDir "Scripts\pip3.12.exe"))) {
    if (Test-Path $pipChemin) { Remove-Item -Recurse -Force $pipChemin }
}
Get-ChildItem $site -Directory -Filter "pip-*.dist-info" -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force
$env:PYTHONDONTWRITEBYTECODE = "1"
Exec "verification apres allegement" { & $python -c $code }
Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue
Ok "Retires : $testsRetires dossier(s) tests de modules, pip. Les modules marchent encore."
# Vrai demarrage de l'agent, comme chez la personne : dossier de donnees
# neuf, une question ping, puis fin.
$essai = Join-Path $env:TEMP ("marexgen-essai-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $essai | Out-Null
$env:MAREXGEN_DATA = $essai
$env:MAREXGEN_APP = $essai
$env:MAREXGEN_COFFRE = Join-Path $essai "coffre.enc"
$reponse = '{"name":"ping","id":7}' | & $python (Join-Path $srcDest "bridge.py")
Remove-Item Env:MAREXGEN_DATA, Env:MAREXGEN_APP, Env:MAREXGEN_COFFRE -ErrorAction SilentlyContinue
if (-not (($reponse | Out-String) -match '"name": "ok", "id": 7')) {
    Echec "l'agent embarque ne demarre pas. Voir les messages ci-dessus."
}
Ok "L'agent demarre et repond avec le Python embarque."

# -- etape 8 : compilation a l'avance de notre code -----------------------------
Etape "8/10 - Compilation a l'avance (src, racine, modules)"
# unchecked-hash : Inno Setup arrondit les dates des fichiers ; avec le mode
# normal, Python recompilerait tout au premier demarrage (tres lent).
$modeCompil = @("-q", "-f", "--invalidation-mode", "unchecked-hash")
Exec "compileall src" { & $python -m compileall @modeCompil $srcDest }
Exec "compileall racine" {
    & $python -m compileall @modeCompil (Join-Path $DossierSortie "agent_chat.py") (Join-Path $DossierSortie "navigateur.py")
}
# Quelques modules contiennent des modeles qui ne se compilent pas : sans gravite.
$ErrorActionPreference = "Continue"
& $python -m compileall @modeCompil -j 0 $site 2>$null | Out-Null
$ErrorActionPreference = "Stop"
Ok "Bytecode pret dans le paquet (premier demarrage plus rapide)."

# Chez la personne : C:\Users\<20 lettres>\AppData\Local\Programs\MarexGen\ = 62.
$tropLongs = Get-ChildItem $DossierSortie -Recurse -File -Force |
    Where-Object { $_.FullName.Length - $DossierSortie.Length - 1 -gt 197 }
if ($tropLongs) {
    $tropLongs | Select-Object -First 5 | ForEach-Object { Write-Host "     - $($_.FullName)" -ForegroundColor Red }
    Echec "noms de fichiers trop longs pour Windows ($(@($tropLongs).Count)), liste ci-dessus."
}

# Empreinte des composants lourds (lot 19-4) : decide leger ou complet
# a la mise a jour. Ecrite a cote de MarexGen.exe.
$empreinteLourds = EmpreinteComposantsLourds $Racine $DossierSortie
Set-Content -Path (Join-Path $DossierSortie "composants-lourds.txt") -Encoding ascii -Value $empreinteLourds
Ok "VERSION $VersionApp et empreinte des composants lourds poses."

# -- etape 9 : controle final bloquant ------------------------------------------
Etape "9/10 - Controle du contenu du paquet"
ControlePaquet $DossierSortie $NomPython

# -- etape 10 : zip optionnel + resume -------------------------------------------
if ($Zip) {
    Etape "10/10 - Archive zip"
    $archive = Join-Path $Racine "MarexGen-portable.zip"
    Compress-Archive -Path (Join-Path $DossierSortie "*") -DestinationPath $archive -Force
    Ok "Archive produite : $archive"
}

Etape "10/10 - Termine"
Write-Host ""
Write-Host "Bundle pret : $DossierSortie" -ForegroundColor White
Write-Host "  - Copiez le dossier sur le PC destinataire et double-cliquez MarexGen.exe." -ForegroundColor White
Write-Host "  - Aucun Python/Go/Node requis sur la cible ; donnees dans %APPDATA%\MarexGen." -ForegroundColor White
Write-Host "  - Chromium n'est pas dans le paquet : il se telecharge seulement si la personne le choisit." -ForegroundColor White
Write-Host "  - Premier lancement : creation du coffre dans l'UI + saisie des cles API." -ForegroundColor White
Write-Host "  - Reassemblez apres chaque nouveau build pour mettre a jour." -ForegroundColor White
Write-Host "  - Installateur en un fichier : scripts\creer-installateur.ps1" -ForegroundColor White
