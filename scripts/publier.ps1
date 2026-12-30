# publier.ps1 -- publie une mise a jour MarexGen (lot 19-4).
#
# Sur le PC du vendeur, une seule commande :
#   powershell -ExecutionPolicy Bypass -File scripts\publier.ps1
# Options : -SansConstruction (reutilise les installateurs deja faits)
#
# Les paquets des outils (650 Mo) vivent dans leur propre publication,
# etiquette "outils" : seuls les nouveaux partent, jamais les memes deux
# fois. Ceux deja publies sont repris du dernier manifeste SIGNE.
#
# Refuse de publier tant que les conditions d'utilisation sont marquees
# PROJET (lot 19-6). Verifie VERSION augmentee et depot propre,
# construit leger + complet
# + paquets outils, demande les nouveautes puis le mot de passe de la
# cle (invisible, jamais en argument), cree mise-a-jour.json, le signe
# (scripts\signer-mise-a-jour.py), reverifie tout avec la cle publique,
# affiche ce qui part et demande OUI. Publie avec gh si installe et
# connecte, sinon ouvre le dossier et la page GitHub a remplir.
# Depot public Hajrudin-Zelef/MarexGen-Installations : Releases
# seulement, aucun code, aucun jeton dans ce script.
#
# ASCII pur (PowerShell 5.1 sans BOM). Relancable.

param(
    [switch]$SansConstruction
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Echec {
    param([string]$Message)
    Write-Host ""
    Write-Host "ERREUR : $Message" -ForegroundColor Red
    Write-Host "Publication interrompue -- rien n'est parti. Corrigez puis relancez." -ForegroundColor Yellow
    exit 1
}
function Etape { param([string]$Message) Write-Host ""; Write-Host "== $Message" -ForegroundColor Cyan }
function Ok { param([string]$Message) Write-Host "   [ok] $Message" -ForegroundColor Green }
function TailleLisible {
    param([long]$Octets)
    if ($Octets -ge 1GB) { return ("{0:N1} Go" -f ($Octets / 1GB)) }
    if ($Octets -ge 1MB) { return ("{0:N1} Mo" -f ($Octets / 1MB)) }
    return ("{0:N0} octets" -f $Octets)
}
# Comparaison par nombres : 1.10.0 est apres 1.9.0.
function ComparerVersions {
    param([string]$A, [string]$B)
    $pa = $A.Split("."); $pb = $B.Split(".")
    for ($i = 0; $i -lt 3; $i++) {
        $na = [int]$pa[$i]; $nb = [int]$pb[$i]
        if ($na -ne $nb) { return ($na - $nb) }
    }
    return 0
}

$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
. (Join-Path $PSScriptRoot "commun-version.ps1")
$VersionApp = LireVersionMarexGen $Racine
Set-Location $Racine
$DepotReleases = "Hajrudin-Zelef/MarexGen-Installations"
$EtiquetteOutils = "outils"
$UrlDerniere = "https://github.com/$DepotReleases/releases/latest/download"
$pythonCmd = Join-Path "$env:LOCALAPPDATA" "Programs\Python\Python312\python.exe"
if (-not (Test-Path $pythonCmd)) { $pythonCmd = "python" }
if (-not (Get-Command $pythonCmd -ErrorAction SilentlyContinue)) {
    Echec "Python introuvable : il faut signer avec la cle de licence."
}
$Signeur = Join-Path $PSScriptRoot "signer-mise-a-jour.py"
$Installation = Join-Path $Racine "Installation"
$Publication = Join-Path $Installation "publication"
New-Item -ItemType Directory -Force -Path $Publication | Out-Null
Etape "0/7 - Version a publier : $VersionApp"

# Conditions d'utilisation : tant que la premiere ligne dit PROJET, le
# texte n'est pas valide et rien ne part (lot 19-6). Controle avant
# tout le reste, meme avec -SansConstruction.
$cheminConditions = Join-Path $PSScriptRoot "installateur\conditions.txt"
if (-not (Test-Path $cheminConditions)) {
    Echec "scripts\installateur\conditions.txt absent : publication refusee."
}
$premiereLigneConditions = (Get-Content -Encoding UTF8 $cheminConditions |
    Where-Object { $_.Trim() -ne "" } | Select-Object -First 1)
if ($premiereLigneConditions -match "PROJET") {
    Echec "les conditions d'utilisation sont encore marquees PROJET (scripts\installateur\conditions.txt, premiere ligne). Relisez et validez le texte, retirez la mention PROJET, puis relancez. Publication refusee, rien n'est parti."
}
Ok "Conditions d'utilisation validees (plus de mention PROJET)."

# -- etape 1 : depot propre + VERSION augmentee --------------------------------
Etape "1/7 - Depot propre et version augmentee"
# Une construction reecrit toujours ces fichiers : ils ne comptent pas.
$etatGit = @(git status --porcelain --untracked-files=no)
if ($LASTEXITCODE -ne 0) { Echec "git status a echoue : ce dossier est-il bien le depot MarexGen ?" }
$etatGit = @($etatGit | Where-Object {
    $_ -and ($_ -notmatch '^.. "?(win/frontend/dist/|win/go\.(mod|sum)$)') })
if ($etatGit.Count -gt 0) {
    Write-Host "   Fichiers modifies :" -ForegroundColor Yellow
    $etatGit | ForEach-Object { Write-Host "     $_" }
    Echec "le depot a des fichiers modifies. Envoyez cette liste avant de publier."
}
Ok "Depot propre."
$dernier = $null
$versionPubliee = ""
$dernierJson = Join-Path $Installation "derniere-publiee.json"
$dernierSig = Join-Path $Installation "derniere-publiee.sig"
try {
    # Par fichier : GitHub sert le .json en binaire, PowerShell ne le lirait
    # pas comme un objet, et la signature porte sur les octets exacts.
    Invoke-WebRequest -UseBasicParsing -Uri "$UrlDerniere/mise-a-jour.json" -OutFile $dernierJson -TimeoutSec 30
    Invoke-WebRequest -UseBasicParsing -Uri "$UrlDerniere/mise-a-jour.sig" -OutFile $dernierSig -TimeoutSec 30
} catch {
    $code = 0
    if ($_.Exception.Response) { $code = [int]$_.Exception.Response.StatusCode }
    if ($code -ne 404) {
        Echec "derniere version publiee illisible : $($_.Exception.Message). Verifiez internet."
    }
    $dernierJson = ""
}
if ($dernierJson -ne "") {
    & $pythonCmd $Signeur --verifier $dernierJson $dernierSig
    if ($LASTEXITCODE -ne 0) { Echec "la derniere publication n'a pas une signature valable." }
    $dernier = [System.IO.File]::ReadAllText($dernierJson) | ConvertFrom-Json
    $versionPubliee = [string]$dernier.version
}
if ($versionPubliee -ne "") {
    if ($versionPubliee -notmatch "^[0-9]+\.[0-9]+\.[0-9]+$") {
        Echec "version deja publiee illisible : '$versionPubliee'."
    }
    if ((ComparerVersions $VersionApp $versionPubliee) -le 0) {
        Echec "VERSION ($VersionApp) n'a pas augmente par rapport a la derniere publiee ($versionPubliee). Augmentez VERSION, commitez, relancez."
    }
    Ok "Version $VersionApp apres $versionPubliee."
} else {
    Ok "Premiere publication."
}

# Paquets d'outils deja publies et signes : repris tels quels.
$catalogue = Get-Content -Raw -Encoding UTF8 (Join-Path $Racine "tools\outils.json") | ConvertFrom-Json
$dejaPublies = @{}
if ($dernier) {
    foreach ($f in @($dernier.fichiers)) {
        if ($f.etiquette -eq $EtiquetteOutils) { $dejaPublies[[string]$f.nom] = $f }
    }
}
$outilsAEnvoyer = @($catalogue.outils | ForEach-Object { "$($_.id)-$($_.version).tar.zst" } |
    Where-Object { -not $dejaPublies.ContainsKey($_) })
Ok "$($outilsAEnvoyer.Count) paquet(s) d'outil a envoyer, $($dejaPublies.Count) deja en ligne."

# -- etape 2 : construction ------------------------------------------------------
if ($SansConstruction) {
    Etape "2/7 - Construction sautee (-SansConstruction)"
    foreach ($requis in @("MarexGen-Installation.exe", "MarexGen-Mise-a-jour.exe")) {
        if (-not (Test-Path (Join-Path $Installation $requis))) {
            Echec "Installation\$requis absent : relancez sans -SansConstruction."
        }
    }
    $cheminVersion = Join-Path $Racine "MarexGen-portable\VERSION"
    if ((-not (Test-Path $cheminVersion)) -or ((Get-Content -Raw $cheminVersion).Trim() -ne $VersionApp)) {
        Echec "les installateurs deja faits ne sont pas en version $VersionApp : relancez sans -SansConstruction."
    }
    Ok "Installateurs deja construits reutilises."
} else {
    Etape "2/7 - Construction (leger + complet)"
    & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "creer-installateur.ps1")
    if ($LASTEXITCODE -ne 0) { Echec "creer-installateur.ps1 a echoue." }
    if ($outilsAEnvoyer.Count -gt 0) {
        & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "creer-outils.ps1")
        if ($LASTEXITCODE -ne 0) { Echec "creer-outils.ps1 a echoue." }
    }
}

# -- etape 3 : rassembler les fichiers -------------------------------------------
Etape "3/7 - Fichiers a publier"
foreach ($nom in @("MarexGen-Installation.exe", "MarexGen-Mise-a-jour.exe")) {
    Copy-Item -Force (Join-Path $Installation $nom) (Join-Path $Publication $nom)
}
$outilsJson = @()
foreach ($outil in @($catalogue.outils)) {
    $nomPaquet = "$($outil.id)-$($outil.version).tar.zst"
    if ($outilsAEnvoyer -contains $nomPaquet) {
        $sourcePaquet = Join-Path $Installation "paquets\$nomPaquet"
        if (-not (Test-Path $sourcePaquet)) {
            Echec "paquet outil absent : $sourcePaquet. Relancez sans -SansConstruction."
        }
        Copy-Item -Force $sourcePaquet (Join-Path $Publication $nomPaquet)
    }
    $outilsJson += [ordered]@{
        id = [string]$outil.id
        version = [string]$outil.version
        fichier = $nomPaquet
    }
}
Ok "Fichiers rassembles."

# -- etape 4 : nouveautes ----------------------------------------------------------
Etape "4/7 - Nouveautes (francais simple, 5 lignes au plus, ligne vide pour finir)"
$nouveautes = @()
while ($nouveautes.Count -lt 5) {
    $ligne = Read-Host "  -"
    if ($ligne.Trim() -eq "") { break }
    $nouveautes += $ligne.Trim()
}
if ($nouveautes.Count -eq 0) {
    Echec "aucune nouveaute ecrite : les personnes doivent savoir ce qui change."
}

# -- etape 5 : mise-a-jour.json + signature -----------------------------------------
Etape "5/7 - mise-a-jour.json et signature"
$portable = Join-Path $Racine "MarexGen-portable"
if (-not (Test-Path (Join-Path $portable "composants-lourds.txt"))) {
    Echec "MarexGen-portable\composants-lourds.txt absent : relancez sans -SansConstruction."
}
$empreinte = EmpreinteComposantsLourds $Racine $portable
$empreintePosee = (Get-Content -Raw (Join-Path $portable "composants-lourds.txt")).Trim()
if ($empreinte -ne $empreintePosee) {
    Echec "empreinte des composants lourds differente de celle du paquet : relancez sans -SansConstruction."
}
# Transition lot 19-6 : l'empreinte ne tient plus compte de Chromium,
# donc elle change meme si Python n'a pas bouge. Les PC installes
# avant ce lot ont l'ancienne empreinte : ils telechargeront
# l'installateur complet une fois (sans Chromium dedans), sauf si
# l'appli accepte aussi l'ancienne empreinte. On le dit avant l'envoi.
if ($dernier -and ([string]$dernier.composants_lourds -ne $empreinte)) {
    Write-Host "   [attention] Empreinte des composants lourds differente de la derniere publication." -ForegroundColor Yellow
    Write-Host "   Les PC deja installes peuvent telecharger l'installateur complet une fois." -ForegroundColor Yellow
    Write-Host "   Depuis le lot 19-6, Chromium n'est plus dans l'installateur : ce complet reste borne." -ForegroundColor Yellow
}
$fichiersJson = @()
$nomsPrincipaux = @("MarexGen-Mise-a-jour.exe", "MarexGen-Installation.exe")
foreach ($nom in ($nomsPrincipaux + @($outilsJson | ForEach-Object { $_.fichier }))) {
    if ($dejaPublies.ContainsKey($nom)) {
        $publie = $dejaPublies[$nom]
        $fichier = [ordered]@{
            nom = $nom; taille = [long]$publie.taille; sha256 = [string]$publie.sha256
        }
    } else {
        $chemin = Join-Path $Publication $nom
        $fichier = [ordered]@{
            nom = $nom
            taille = (Get-Item $chemin).Length
            sha256 = (Get-FileHash -Path $chemin -Algorithm SHA256).Hash.ToLowerInvariant()
        }
    }
    if ($nomsPrincipaux -notcontains $nom) { $fichier.etiquette = $EtiquetteOutils }
    $fichiersJson += $fichier
}
$manifeste = [ordered]@{
    version = $VersionApp
    date = (Get-Date -Format "yyyy-MM-dd")
    nouveautes = $nouveautes
    composants_lourds = $empreinte
    fichiers = $fichiersJson
    outils = $outilsJson
}
$cheminJson = Join-Path $Publication "mise-a-jour.json"
$cheminSig = Join-Path $Publication "mise-a-jour.sig"
$texteJson = $manifeste | ConvertTo-Json -Depth 5
# UTF-8 sans BOM : les applis signent/verifient les octets exacts.
[System.IO.File]::WriteAllText($cheminJson, $texteJson + "`n",
    (New-Object System.Text.UTF8Encoding($false)))
& $pythonCmd $Signeur $cheminJson $cheminSig
if ($LASTEXITCODE -ne 0) { Echec "signature refusee : rien n'est publie." }
& $pythonCmd $Signeur --verifier $cheminJson $cheminSig
if ($LASTEXITCODE -ne 0) { Echec "reverification de la signature echouee : rien n'est publie." }
Ok "Manifeste signe et reverifie."

# -- etape 6 : ce qui part, demande OUI ----------------------------------------------
Etape "6/7 - Ce qui va partir (version $VersionApp)"
$tousFichiers = @("mise-a-jour.json", "mise-a-jour.sig") + $nomsPrincipaux
$total = 0
foreach ($nom in ($tousFichiers + $outilsAEnvoyer)) {
    $taille = (Get-Item (Join-Path $Publication $nom)).Length
    $total += $taille
    Write-Host ("  {0,-40} {1}" -f $nom, (TailleLisible $taille))
}
Write-Host "  Total : $(TailleLisible $total) vers $DepotReleases (tag v$VersionApp)."
$reponse = Read-Host "Publier ? Tapez OUI pour envoyer"
if ($reponse -cne "OUI") {
    Write-Host "Publication annulee. Les fichiers restent dans $Publication." -ForegroundColor Yellow
    exit 0
}

# -- etape 7 : envoi -------------------------------------------------------------------
Etape "7/7 - Envoi"
$ghOk = $false
if (Get-Command gh -ErrorAction SilentlyContinue) {
    $ErrorActionPreference = "Continue"
    gh auth status 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $ghOk = $true }
    $ErrorActionPreference = "Stop"
}
if ($ghOk) {
    # Notes par fichier : PowerShell 5.1 abime les guillemets en argument.
    $notes = Join-Path $Installation "nouveautes.txt"
    [System.IO.File]::WriteAllLines($notes, [string[]]@($nouveautes | ForEach-Object { "- $_" }),
        (New-Object System.Text.UTF8Encoding($false)))
    # Les outils d'abord : le manifeste ne doit jamais annoncer un fichier absent.
    if ($outilsAEnvoyer.Count -gt 0) {
        $cheminsOutils = @($outilsAEnvoyer | ForEach-Object { Join-Path $Publication $_ })
        $ErrorActionPreference = "Continue"
        gh release view $EtiquetteOutils --repo $DepotReleases 2>$null | Out-Null
        $outilsExiste = ($LASTEXITCODE -eq 0)
        $ErrorActionPreference = "Stop"
        if ($outilsExiste) {
            & gh release upload $EtiquetteOutils --repo $DepotReleases --clobber @cheminsOutils
        } else {
            & gh release create $EtiquetteOutils --repo $DepotReleases --latest=false `
                --title "Outils de MarexGen" --notes "Outils telecharges par MarexGen-Tools." @cheminsOutils
        }
        if ($LASTEXITCODE -ne 0) { Echec "l'envoi des outils a echoue. Relancez : la version n'est pas encore annoncee." }
    }
    $chemins = @($tousFichiers | ForEach-Object { Join-Path $Publication $_ })
    $ErrorActionPreference = "Continue"
    gh release view "v$VersionApp" --repo $DepotReleases 2>$null | Out-Null
    $existe = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = "Stop"
    if ($existe) {
        & gh release upload "v$VersionApp" --repo $DepotReleases --clobber @chemins
    } else {
        & gh release create "v$VersionApp" --repo $DepotReleases `
            --title "MarexGen $VersionApp" --notes-file $notes --latest @chemins
    }
    if ($LASTEXITCODE -ne 0) {
        Echec "gh a echoue : rien n'est peut-etre parti. Verifiez la page des releases, puis relancez (relancable)."
    }
    Ok "Publie : https://github.com/$DepotReleases/releases/tag/v$VersionApp"
} else {
    Write-Host "   gh absent ou pas connecte : envoi a la main." -ForegroundColor Yellow
    if ($outilsAEnvoyer.Count -gt 0) {
        Write-Host "   D'ABORD, les outils : https://github.com/$DepotReleases/releases"
        Write-Host "   Release '$EtiquetteOutils' (tag $EtiquetteOutils, case 'latest' decochee), glissez :"
        $outilsAEnvoyer | ForEach-Object { Write-Host "      - $_" }
    }
    Write-Host "   ENSUITE, la release v$VersionApp (la page qui s'ouvre), glissez :"
    $tousFichiers | ForEach-Object { Write-Host "      - $_" }
    Write-Host "   Attendez la fin des envois, puis publiez."
    Start-Process $Publication
    Start-Process "https://github.com/$DepotReleases/releases/new?tag=v$VersionApp"
}
Write-Host ""
Write-Host "Termine. Les PC verront la mise a jour a leur prochaine verification." -ForegroundColor Green
