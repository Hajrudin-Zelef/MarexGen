# creer-outils.ps1 -- fabrique MarexGen-Tools.exe (lot 19-2, partie A).
#
# Une commande, relancable :
#   powershell -ExecutionPolicy Bypass -File scripts\creer-outils.ps1
# Option : -Sans vlc,mpc-hc   laisse ces outils de cote (id ou nom).
#
# Ce que fait le script :
#   1. lit tools\outils.json (nom, version, adresse officielle, SHA-256,
#      licence, programme attendu) ;
#   2. telecharge chaque outil chez son editeur, controle la SHA-256,
#      garde en cache dans Installation\cache (jamais rien pris dans le
#      dossier des outils du PC qui fabrique : pas de reglages personnels) ;
#   3. compresse chaque outil en zstd niveau le plus fort, longue fenetre,
#      par le petit programme Go tools\cmd\paquets (la licence de l'outil
#      est ajoutee dans le paquet, copiee a cote a l'installation) ;
#   4. construit l'appli (frontend puis Wails) et colle les paquets a la
#      fin de l'exe : un seul fichier, Installation\MarexGen-Tools.exe ;
#   5. affiche la taille avant et apres de chaque outil, la taille finale
#      et la SHA-256 du fichier produit.
#
# NOTE : ASCII pur volontaire (PowerShell 5.1 lit les .ps1 sans BOM en ANSI).
# Jamais deux variables qui ne different que par la casse (PowerShell
# l'ignore). Aucune redirection d'erreur d'un programme externe : sous
# ErrorActionPreference=Stop, elle arreterait PowerShell 5.1.

param(
    [string[]]$Sans = @(),
    [switch]$LegerSeul
)

$ErrorActionPreference = "Stop"
# Sans cela, PowerShell 5.1 telecharge plusieurs fois moins vite.
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Echec {
    param([string]$Message)
    Write-Host ""
    Write-Host "ERREUR : $Message" -ForegroundColor Red
    Write-Host "Fabrication interrompue -- corrigez le point ci-dessus puis relancez le script." -ForegroundColor Yellow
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


function Exec {
    param([string]$Nom, [scriptblock]$Action)
    & $Action
    if ($LASTEXITCODE -ne 0) {
        Echec "$Nom a echoue (code de sortie $LASTEXITCODE). Voir les messages ci-dessus."
    }
}

function TailleLisible {
    param([long]$Octets)
    if ($Octets -ge 1GB) { return ("{0:N1} Go" -f ($Octets / 1GB)) }
    if ($Octets -ge 1MB) { return ("{0:N1} Mo" -f ($Octets / 1MB)) }
    return ("{0:N0} octets" -f $Octets)
}

# -- etape 0 : chemins ---------------------------------------------------------
$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
VerifierClePubliqueLicence $Racine
. (Join-Path $PSScriptRoot "commun-version.ps1")
$VersionApp = LireVersionMarexGen $Racine
$DossierTools = Join-Path $Racine "tools"
$CheminCatalogue = Join-Path $DossierTools "outils.json"
$DossierInstallation = Join-Path $Racine "Installation"
$DossierCache = Join-Path $DossierInstallation "cache"
$DossierPaquets = Join-Path $DossierInstallation "paquets"
foreach ($dossierCree in @($DossierInstallation, $DossierCache, $DossierPaquets)) {
    if (-not (Test-Path $dossierCree)) {
        New-Item -ItemType Directory -Path $dossierCree | Out-Null
    }
}
Etape "0/6 - Racine du projet : $Racine"
if (-not (Test-Path $CheminCatalogue)) { Echec "Catalogue introuvable : $CheminCatalogue" }
$catalogueLu = Get-Content -Raw -Encoding UTF8 $CheminCatalogue | ConvertFrom-Json
$listeOutils = @($catalogueLu.outils)
Ok "$($listeOutils.Count) outils dans le catalogue."

# Outils laisses de cote par -Sans (id ou nom, casse ignoree).
$exclus = @()
foreach ($nomExclu in $Sans) {
    foreach ($morceau in ($nomExclu -split ",")) {
        if ($morceau.Trim() -ne "") { $exclus += $morceau.Trim().ToLower() }
    }
}
$outilsRetenus = @()
foreach ($outilCatalogue in $listeOutils) {
    if (($exclus -contains $outilCatalogue.id.ToLower()) -or ($exclus -contains $outilCatalogue.nom.ToLower())) {
        Write-Host "   [sans] $($outilCatalogue.nom) laisse de cote (-Sans)." -ForegroundColor Yellow
    } else {
        $outilsRetenus += $outilCatalogue
    }
}
if (($outilsRetenus.Count -eq 0) -and (-not $LegerSeul)) { Echec "Aucun outil retenu : verifiez l'option -Sans." }

# -- etape 1 : Go present ? ----------------------------------------------------
Etape "1/6 - Verification de Go"
if (-not (Get-Command go -ErrorAction SilentlyContinue)) {
    Echec "Go n'est pas trouve dans le PATH. Installez Go (https://go.dev/dl/, tools/go.mod exige la ligne 1.27), rouvrez le terminal et relancez."
}
$versionGo = go version
if ($LASTEXITCODE -ne 0) { Echec "Go est present mais 'go version' a echoue." }
Ok "$versionGo"

# -LegerSeul (lot 19-4) : appli sans paquets seulement, aucun
# telechargement. Posee par les installateurs dans le dossier appli.
if (-not $LegerSeul) {
# -- etape 2 : petit programme de paquets --------------------------------------
Etape "2/6 - Construction du programme de paquets (tools\cmd\paquets)"
$exePaquets = Join-Path $DossierInstallation "paquets.exe"
Push-Location $DossierTools
try {
    Exec "go build cmd/paquets" { go build -o $exePaquets ./cmd/paquets }
} finally {
    Pop-Location
}
Ok "Programme de paquets : $exePaquets"

# -- etape 3 : telechargement, controle, compression ---------------------------
Etape "3/6 - Outils : telechargement chez l'editeur, SHA-256, compression"
$argumentsPaquets = @()
foreach ($outil in $outilsRetenus) {
    $extension = [IO.Path]::GetExtension(([Uri]$outil.adresse).AbsolutePath)
    if ($outil.adresse.EndsWith(".tar.gz")) { $extension = ".tar.gz" }
    $fichierCache = Join-Path $DossierCache ("{0}-{1}{2}" -f $outil.id, $outil.version, $extension)
    $aTelecharger = $true
    if (Test-Path $fichierCache) {
        $empreinteCache = (Get-FileHash -Algorithm SHA256 $fichierCache).Hash.ToLower()
        if ($empreinteCache -eq $outil.sha256.ToLower()) {
            $aTelecharger = $false
            Ok "$($outil.nom) $($outil.version) : deja en cache, empreinte bonne."
        } else {
            Write-Host "   [cache] $($outil.nom) : empreinte differente, nouveau telechargement." -ForegroundColor Yellow
            Remove-Item $fichierCache -Force
        }
    }
    if ($aTelecharger) {
        Write-Host "   Telechargement de $($outil.nom) $($outil.version) chez l'editeur..."
        Write-Host "     $($outil.adresse)"
        Invoke-WebRequest -Uri $outil.adresse -OutFile $fichierCache -UseBasicParsing
        $empreinteTelechargee = (Get-FileHash -Algorithm SHA256 $fichierCache).Hash.ToLower()
        if ($empreinteTelechargee -ne $outil.sha256.ToLower()) {
            Remove-Item $fichierCache -Force
            Echec "$($outil.nom) : SHA-256 differente du catalogue (recue $empreinteTelechargee, attendue $($outil.sha256)). Fichier supprime, rien n'est fabrique avec."
        }
        Ok "$($outil.nom) : SHA-256 conforme au catalogue."
    }
    $fichierPaquet = Join-Path $DossierPaquets ("{0}-{1}.tar.zst" -f $outil.id, $outil.version)
    Exec "paquets compresser $($outil.id)" {
        & $exePaquets compresser -catalogue $CheminCatalogue -id $outil.id -entree $fichierCache -sortie $fichierPaquet
    }
    $tailleAvant = (Get-Item $fichierCache).Length
    $tailleApres = (Get-Item $fichierPaquet).Length
    Write-Host ("   {0} {1} : {2} chez l'editeur -> {3} dans l'exe (licence {4})" -f `
        $outil.nom, $outil.version, (TailleLisible $tailleAvant), (TailleLisible $tailleApres), $outil.licence)
    $argumentsPaquets += "-paquet"
    $argumentsPaquets += ("{0}={1}" -f $outil.id, $fichierPaquet)
}

} # fin -not $LegerSeul (etapes paquets)

# -- etape 4 : ecran (frontend) ------------------------------------------------
Etape "4/6 - Ecran (tools\frontend : npm ci + npm run build)"
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Echec "npm n'est pas trouve dans le PATH. Installez Node.js LTS (https://nodejs.org/) puis relancez."
}
Push-Location (Join-Path $DossierTools "frontend")
try {
    Exec "npm ci" { npm ci }
    Exec "npm run build" { npm run build }
} finally {
    Pop-Location
}
Ok "Ecran construit dans tools\frontend\dist."

# -- etape 5 : appli -----------------------------------------------------------
Etape "5/6 - Construction de l'appli"
$exeSansPaquets = Join-Path $DossierInstallation "app-sans-paquets.exe"
Push-Location $DossierTools
try {
    # Icone de MarexGen, sinon Wails met la sienne.
    $dossierIcone = Join-Path $DossierTools "build\windows"
    New-Item -ItemType Directory -Path $dossierIcone -Force | Out-Null
    Copy-Item (Join-Path $Racine "win\build\windows\icon.ico") (Join-Path $dossierIcone "icon.ico") -Force
    if (Get-Command wails -ErrorAction SilentlyContinue) {
        Exec "wails build" { wails build -s -m -skipbindings -ldflags "-X main.versionApp=$VersionApp" }
        $exeWails = Join-Path $DossierTools "build\bin\MarexGen-Tools.exe"
        if (-not (Test-Path $exeWails)) {
            Echec "wails build termine mais $exeWails est introuvable."
        }
        Copy-Item $exeWails $exeSansPaquets -Force
    } else {
        Write-Host "   CLI Wails absente : go build avec les tags desktop,production (meme resultat)."
        Exec "go build appli" {
            go build -tags "desktop,production" -ldflags "-s -w -H windowsgui -X main.versionApp=$VersionApp" -o $exeSansPaquets .
        }
    }
} finally {
    Pop-Location
}
Ok "Appli sans paquets : $exeSansPaquets ($(TailleLisible (Get-Item $exeSansPaquets).Length))"

if ($LegerSeul) {
    $exeLeger = Join-Path $DossierInstallation "MarexGen-Tools-leger.exe"
    Copy-Item $exeSansPaquets $exeLeger -Force
    Write-Host ""
    Write-Host "Tools leger pret : $exeLeger" -ForegroundColor Green
    Write-Host "  Taille : $(TailleLisible (Get-Item $exeLeger).Length) ; version $VersionApp."
    Write-Host "  Sans paquets : les outils se telechargent un par un, avec accord."
    exit 0
}

# -- etape 6 : collage des paquets + verification ------------------------------
Etape "6/6 - Collage des paquets a la fin de l'exe"
$exeFinal = Join-Path $DossierInstallation "MarexGen-Tools.exe"
Exec "paquets coller" {
    & $exePaquets coller -catalogue $CheminCatalogue -exe $exeSansPaquets -sortie $exeFinal @argumentsPaquets
}
Exec "paquets verifier" {
    & $exePaquets verifier -exe $exeFinal -catalogue $CheminCatalogue
}
$tailleFinale = (Get-Item $exeFinal).Length
$empreinteFinale = (Get-FileHash -Algorithm SHA256 $exeFinal).Hash.ToLower()
Write-Host ""
Write-Host "Termine : un seul fichier, sans internet a l'usage." -ForegroundColor Green
Write-Host "  Fichier      : $exeFinal"
Write-Host "  Taille finale: $(TailleLisible $tailleFinale) ($tailleFinale octets)"
Write-Host "  SHA-256      : $empreinteFinale"
Write-Host "  Outils dedans: $($outilsRetenus.Count) sur $($listeOutils.Count)"
