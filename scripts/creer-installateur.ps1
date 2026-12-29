# creer-installateur.ps1 -- fabrique Installation\MarexGen-Installation.exe
# en une seule commande (lot 19-1).
#
# A executer SUR la machine Windows qui fabrique (Inno Setup 6.7.3 installe) :
#   powershell -ExecutionPolicy Bypass -File scripts\creer-installateur.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\creer-installateur.ps1 -SansConstruction
#
# Enchaine : construction (build-windows.ps1, sauf -SansConstruction),
# dossier autonome (assembler-portable.ps1, controle du contenu inclus),
# bootstrapper WebView2 officiel Microsoft (signature verifiee), nouveau
# controle du contenu, puis Inno Setup. Affiche chemin, taille et
# SHA-256 de l'installateur produit. Relancable.
#
# ASCII pur, comme les autres scripts (PowerShell 5.1 sans BOM).

param(
    [switch]$SansConstruction
)

$ErrorActionPreference = "Stop"
# La barre de telechargement ralentit beaucoup PowerShell 5.1.
$ProgressPreference = "SilentlyContinue"

function Echec {
    param([string]$Message)
    Write-Host ""
    Write-Host "ERREUR : $Message" -ForegroundColor Red
    Write-Host "Fabrication interrompue -- corrigez le point ci-dessus puis relancez." -ForegroundColor Yellow
    exit 1
}

function Etape { param([string]$Message) Write-Host ""; Write-Host "== $Message" -ForegroundColor Cyan }
function Ok { param([string]$Message) Write-Host "   [ok] $Message" -ForegroundColor Green }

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


# Lance un script du depot dans son propre PowerShell ; arret si echec.
function LancerScript {
    param([string]$Nom, [string]$Chemin)
    & powershell -ExecutionPolicy Bypass -File $Chemin
    if ($LASTEXITCODE -ne 0) {
        Echec "$Nom a echoue (code de sortie $LASTEXITCODE). Voir les messages ci-dessus."
    }
}

# Recontrole du contenu du paquet, avant Inno (meme liste que le controle
# final d'assembler-portable.ps1 : aucune donnee personnelle ne part).
# Hors modules tiers et hors Chromium pour data\, .git\, Docs Prive,
# *.log et AGENTS.md, qui y ont des homonymes legitimes.
function ControlePaquet {
    param([string]$Dossier, [string]$NomPython)
    $interditsPartout = @("coffre.enc", "parametres.json", "securite.json",
                          "prompt_systeme.txt", "memoire.txt",
                          "cle-licence.enc", "registre.enc", "licence.json")
    $prefixesTiers = @("$NomPython\Lib\site-packages\", "ms-playwright\")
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
        Echec "controle du paquet refuse avant Inno : $($trouves.Count) element(s) interdit(s) ci-dessus."
    }
    foreach ($requis in @("MarexGen.exe", "agent_chat.py", "navigateur.py",
                         "src\bridge.py", "src\cle_publique.txt", ".agent\skills",
                         "$NomPython\python.exe", "ms-playwright")) {
        if (-not (Test-Path (Join-Path $Dossier $requis))) {
            Echec "controle du paquet refuse avant Inno : $requis manquant dans $Dossier."
        }
    }
    Ok "Controle du contenu du paquet : aucun element interdit."
}

# Signature Microsoft du bootstrapper WebView2 : valide + emetteur Microsoft.
function SignatureMicrosoftValide {
    param([string]$Chemin)
    if (-not (Test-Path $Chemin)) { return $false }
    $signature = Get-AuthenticodeSignature -FilePath $Chemin
    if ($signature.Status -ne "Valid") { return $false }
    if ($null -eq $signature.SignerCertificate) { return $false }
    return ($signature.SignerCertificate.Subject -like "*Microsoft Corporation*")
}

# -- etape 0 : chemins -----------------------------------------------------------
$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
VerifierClePubliqueLicence $Racine
Set-Location $Racine
$Portable = Join-Path $Racine "MarexGen-portable"
$Installation = Join-Path $Racine "Installation"
$Cache = Join-Path $Installation "cache"
$WebView2 = Join-Path $Cache "MicrosoftEdgeWebview2Setup.exe"
$Iss = Join-Path $PSScriptRoot "installateur\MarexGen.iss"
$Icone = Join-Path $Racine "win\build\windows\icon.ico"
$NomPython = "python-embarqu$([char]0xE9)"   # nom exact exige par win/main.go
Etape "0/6 - Racine : $Racine"
if (-not (Test-Path $Iss)) { Echec "scripts\installateur\MarexGen.iss absent." }
if (-not (Test-Path $Icone)) { Echec "win\build\windows\icon.ico absent." }
New-Item -ItemType Directory -Force -Path $Cache | Out-Null

# -- etape 1 : construction --------------------------------------------------------
if ($SansConstruction) {
    Etape "1/6 - Construction sautee (-SansConstruction)"
    if (-not (Test-Path (Join-Path $Racine "win\build\bin\MarexGen.exe"))) {
        Echec "win\build\bin\MarexGen.exe absent : relancez sans -SansConstruction."
    }
    Ok "Exe deja construit reutilise."
} else {
    Etape "1/6 - Construction (build-windows.ps1)"
    LancerScript "build-windows.ps1" (Join-Path $PSScriptRoot "build-windows.ps1")
}

# -- etape 2 : dossier autonome -----------------------------------------------------
Etape "2/6 - Dossier autonome (assembler-portable.ps1)"
LancerScript "assembler-portable.ps1" (Join-Path $PSScriptRoot "assembler-portable.ps1")
if (-not (Test-Path (Join-Path $Portable "MarexGen.exe"))) {
    Echec "MarexGen-portable\MarexGen.exe absent apres assemblage."
}

# -- etape 3 : bootstrapper WebView2 officiel Microsoft ------------------------------
Etape "3/6 - Bootstrapper WebView2 (Microsoft, signature verifiee)"
$UrlWebView2 = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
$Telecharge = Join-Path $Cache "MicrosoftEdgeWebview2Setup.telechargement.exe"
$telechargementOk = $false
try {
    Invoke-WebRequest -Uri $UrlWebView2 -OutFile $Telecharge
    if (SignatureMicrosoftValide $Telecharge) {
        Move-Item -Force $Telecharge $WebView2
        $telechargementOk = $true
        Ok "Telecharge chez Microsoft, signature Microsoft valide."
    } else {
        Write-Host "   [attention] Telechargement recu mais signature Microsoft invalide : refuse." -ForegroundColor Yellow
        Remove-Item -Force $Telecharge -ErrorAction SilentlyContinue
    }
} catch {
    Write-Host "   [attention] Telechargement WebView2 impossible : $($_.Exception.Message)" -ForegroundColor Yellow
    Remove-Item -Force $Telecharge -ErrorAction SilentlyContinue
}
if (-not $telechargementOk) {
    if (SignatureMicrosoftValide $WebView2) {
        Write-Host "   [attention] Reutilisation du bootstrapper deja en cache (signature Microsoft valide)." -ForegroundColor Yellow
    } else {
        Echec "bootstrapper WebView2 indisponible ou signature Microsoft invalide. Verifiez la connexion puis relancez."
    }
}

# -- etape 4 : controle du contenu + place requise -----------------------------------
Etape "4/6 - Controle du contenu du paquet"
ControlePaquet $Portable $NomPython
$TaillePaquet = (Get-ChildItem $Portable -Recurse -File |
    Measure-Object -Property Length -Sum).Sum
# Plus que le strict necessaire : paquet decompresse + marge de mise a jour.
$RequisOctets = [int64]($TaillePaquet * 1.2) + 314572800
$RequisMo = [int64][math]::Ceiling($RequisOctets / 1048576)
Ok "Paquet : $([math]::Round($TaillePaquet / 1048576, 1)) Mo ; place demandee a l'installation : $RequisMo Mo."

# -- etape 5 : Inno Setup --------------------------------------------------------------
Etape "5/6 - Inno Setup"
$Iscc = $null
$candidatsIscc = @()
if (${env:ProgramFiles(x86)}) {
    $candidatsIscc += Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"
}
if ($env:ProgramFiles) {
    $candidatsIscc += Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"
}
if ($env:LOCALAPPDATA) {
    $candidatsIscc += Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"
}
foreach ($candidat in $candidatsIscc) {
    if (Test-Path $candidat) { $Iscc = $candidat; break }
}
if (-not $Iscc) {
    Echec "Inno Setup 6 introuvable (cherche dans Program Files (x86), Program Files et %LOCALAPPDATA%\Programs). Installez Inno Setup 6.7.3 puis relancez."
}
Ok "ISCC : $Iscc"
$ArgumentsIscc = @(
    "/DDossierPortable=$Portable",
    "/DWebView2Setup=$WebView2",
    "/DSortie=$Installation",
    "/DIcone=$Icone",
    "/DTailleRequiseMo=$RequisMo",
    $Iss
)
& $Iscc @ArgumentsIscc
if ($LASTEXITCODE -ne 0) {
    Echec "Inno Setup a echoue (code de sortie $LASTEXITCODE). Voir les messages ci-dessus."
}

# -- etape 6 : resultat ------------------------------------------------------------------
Etape "6/6 - Termine"
$Installeur = Join-Path $Installation "MarexGen-Installation.exe"
if (-not (Test-Path $Installeur)) {
    Echec "Inno Setup termine sans erreur mais $Installeur est introuvable."
}
$Fichier = Get-Item $Installeur
$Sha256 = (Get-FileHash -Path $Installeur -Algorithm SHA256).Hash.ToLowerInvariant()
Write-Host ""
Write-Host "Installateur pret : $Installeur" -ForegroundColor White
Write-Host "  Taille : $([math]::Round($Fichier.Length / 1048576, 1)) Mo ($($Fichier.Length) octets)"
Write-Host "SHA256: $Sha256"
Write-Host "  A donner tel quel : double-clic, Installer, Terminer." -ForegroundColor White
