# creer-installateur.ps1 -- fabrique Installation\MarexGen-Installation.exe
# en une seule commande (lot 19-1).
#
# A executer SUR la machine Windows qui fabrique (Inno Setup 6.7.3 installe) :
#   powershell -ExecutionPolicy Bypass -File scripts\creer-installateur.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\creer-installateur.ps1 -SansConstruction
#
# Enchaine : liste des choix generee depuis modules.json (racine) et
# tools\outils.json (lot 19-6, une seule liste pour l'installateur, le
# Go, le pont et l'ecran), construction (build-windows.ps1, sauf
# -SansConstruction), dossier autonome (assembler-portable.ps1,
# controle du contenu inclus), bootstrapper WebView2 officiel
# Microsoft (signature verifiee), nouveau controle du contenu, puis
# Inno Setup. Chromium n'est plus colle dans l'installateur : il se
# telecharge seulement si la personne le choisit. Affiche chemin,
# taille (avant/apres si un ancien installateur etait la) et SHA-256
# de l'installateur produit. Relancable.
#
# ASCII pur, comme les autres scripts (PowerShell 5.1 sans BOM).

param(
    [switch]$SansConstruction,
    [switch]$LegerSeul,
    [switch]$CompletSeul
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
# Hors modules tiers pour data\, .git\, Docs Prive, *.log et
# AGENTS.md, qui y ont des homonymes legitimes. ms-playwright present
# = refus (lot 19-6) : Chromium ne doit plus etre colle.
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
        Echec "controle du paquet refuse avant Inno : $($trouves.Count) element(s) interdit(s) ci-dessus."
    }
    if (Test-Path (Join-Path $Dossier "ms-playwright")) {
        Echec "controle du paquet refuse avant Inno : ms-playwright dans le paquet. Chromium n'est plus colle dans l'installateur (lot 19-6)."
    }
    foreach ($requis in @("MarexGen.exe", "MarexGen-Tools.exe", "VERSION",
                         "composants-lourds.txt", "modules.json",
                         "agent_chat.py", "navigateur.py",
                         "src\bridge.py", "src\cle_publique.txt", ".agent\skills",
                         "$NomPython\python.exe")) {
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

# -- liste des choix de l'installateur (lot 19-6) ----------------------------
# Une seule liste : modules.json a la racine (fonctions + Chromium) et
# tools\outils.json (applis externes). Ce script les lit et genere deux
# fichiers que MarexGen.iss inclut, dans Installation\cache :
#   choix-code.iss     les lignes de la page Choix (donnees Pascal) ;
#   choix-fichiers.iss les icones .bmp en dontcopy (extraites a
#                      l'execution, une par ligne et par echelle).
# Rien n'est recopie a la main dans le .iss : changer modules.json ou
# outils.json suffit, la fabrication suivante suit.

function EchapperPascal {
    param([string]$Texte)
    return $Texte.Replace("'", "''")
}

# Place d'une ligne, en octets. modules.json et outils.json donnent un
# nombre d'octets ; une chaine "180 Mo" / "1,2 Go" est aussi acceptee.
function LirePlaceOctets {
    param($Valeur, [string]$Id)
    if ($null -eq $Valeur) {
        Echec "place absente pour '$Id' dans la liste des choix."
    }
    if ($Valeur -is [string]) {
        $texte = $Valeur.Trim().Replace(",", ".")
        if ($texte -match "^([0-9]+(\.[0-9]+)?)\s*(o|ko|mo|go)?$") {
            $nombre = [double]$Matches[1]
            $unite = $Matches[3]
            if ($unite -eq "ko") { return [int64]($nombre * 1024) }
            if ($unite -eq "mo") { return [int64]($nombre * 1048576) }
            if ($unite -eq "go") { return [int64]($nombre * 1073741824) }
            return [int64]$nombre
        }
        Echec "place illisible pour '$Id' : '$Valeur' (nombre d'octets attendu)."
    }
    return [int64]$Valeur
}

# Place affichee a droite de la ligne : "inclus" si presque rien (les
# fonctions sont dans l'exe), sinon Mo ou Go, virgule francaise.
function FormaterPlace {
    param([int64]$Octets)
    if ($Octets -lt 524288) { return "inclus" }
    if ($Octets -ge 1073741824) {
        $go = [math]::Round($Octets / 1073741824, 1)
        return (($go.ToString("0.0",
            [System.Globalization.CultureInfo]::InvariantCulture)).Replace(".", ",") + " Go")
    }
    $mo = [math]::Round($Octets / 1048576)
    if ($mo -lt 1) { $mo = 1 }
    return "$mo Mo"
}

function GenererChoixInstallateur {
    param([string]$RacineProjet, [string]$DossierCache)
    $cheminModules = Join-Path $RacineProjet "modules.json"
    if (-not (Test-Path $cheminModules)) {
        Echec "modules.json absent a la racine : c'est la liste unique des modules (lot 19-6), l'installateur ne peut pas etre fabrique sans elle."
    }
    $cheminOutils = Join-Path $RacineProjet "tools\outils.json"
    if (-not (Test-Path $cheminOutils)) {
        Echec "tools\outils.json absent : liste des applis externes introuvable."
    }
    $dossierIcones = Join-Path $PSScriptRoot "installateur\icones"
    $modules = (Get-Content -Raw -Encoding UTF8 $cheminModules |
        ConvertFrom-Json).modules
    $outils = (Get-Content -Raw -Encoding UTF8 $cheminOutils |
        ConvertFrom-Json).outils
    if (-not $modules) { Echec "modules.json illisible : cle 'modules' absente." }
    if (-not $outils) { Echec "tools\outils.json illisible : cle 'outils' absente." }
    $idsModules = @($modules | ForEach-Object { [string]$_.id })
    foreach ($attendu in @("documents", "agenda", "actualites", "monpc", "chromium")) {
        if ($idsModules -notcontains $attendu) {
            Echec "modules.json incomplet : module '$attendu' absent (lot 19-6)."
        }
    }
    # Lignes : fonctions d'abord (groupe 0), applis ensuite (groupe 1).
    $lignes = @()
    foreach ($module in @($modules)) {
        $lignes += [ordered]@{
            Id = [string]$module.id; Nom = [string]$module.nom
            Phrase = [string]$module.phrase; Groupe = 0
            Place = (LirePlaceOctets $module.place ([string]$module.id))
            Defaut = $true
        }
    }
    foreach ($outil in @($outils)) {
        $lignes += [ordered]@{
            Id = [string]$outil.id; Nom = [string]$outil.nom
            Phrase = [string]$outil.usage; Groupe = 1
            Place = (LirePlaceOctets $outil.place ([string]$outil.id))
            Defaut = [bool]$outil.coche
        }
    }
    foreach ($ligne in $lignes) {
        if ($ligne.Id -notmatch "^[a-z0-9][a-z0-9-]*$") {
            Echec "identifiant illisible dans la liste des choix : '$($ligne.Id)'."
        }
        if (($ligne.Nom -eq "") -or ($ligne.Phrase -eq "")) {
            Echec "nom ou phrase absent pour '$($ligne.Id)' dans la liste des choix."
        }
        foreach ($taille in @(20, 25, 30, 40)) {
            $icone = Join-Path $dossierIcones "$($ligne.Id)-$taille.bmp"
            if (-not (Test-Path $icone)) {
                Echec "icone absente pour la ligne '$($ligne.Id)' : $icone (relancez scripts\installateur\icones\generer-icones.py)."
            }
        }
    }
    $code = @()
    $code += "// Genere par creer-installateur.ps1 depuis modules.json et"
    $code += "// tools\outils.json (lot 19-6). Ne pas modifier a la main."
    $code += "const"
    $code += "  NbLignesChoix = $($lignes.Count);"
    $code += ""
    $code += "procedure RemplirLignesChoix();"
    $code += "begin"
    $code += "  SetArrayLength(LignesChoix, NbLignesChoix);"
    for ($i = 0; $i -lt $lignes.Count; $i++) {
        $ligne = $lignes[$i]
        $defaut = "False"
        if ($ligne.Defaut) { $defaut = "True" }
        $code += "  LignesChoix[$i].Id := '$(EchapperPascal $ligne.Id)';"
        $code += "  LignesChoix[$i].Nom := '$(EchapperPascal $ligne.Nom)';"
        $code += "  LignesChoix[$i].Phrase := '$(EchapperPascal $ligne.Phrase)';"
        $code += "  LignesChoix[$i].PlaceTexte := '$(FormaterPlace $ligne.Place)';"
        $code += "  LignesChoix[$i].PlaceOctets := $($ligne.Place);"
        $code += "  LignesChoix[$i].Groupe := $($ligne.Groupe);"
        $code += "  LignesChoix[$i].DefautComplet := $defaut;"
        $code += "  LignesChoix[$i].Icone := '$(EchapperPascal $ligne.Id)';"
    }
    $code += "end;"
    $fichiers = @()
    $fichiers += "; Genere par creer-installateur.ps1 (lot 19-6) : icones de la"
    $fichiers += "; page Choix, extraites seulement a l'execution (dontcopy)."
    foreach ($ligne in $lignes) {
        foreach ($taille in @(20, 25, 30, 40)) {
            $icone = Join-Path $dossierIcones "$($ligne.Id)-$taille.bmp"
            $fichiers += "Source: `"$icone`"; DestDir: `"{tmp}`"; Flags: dontcopy"
        }
    }
    # UTF-8 avec BOM : Inno Setup lit ainsi les accents.
    Set-Content -Path (Join-Path $DossierCache "choix-code.iss") `
        -Encoding utf8 -Value $code
    Set-Content -Path (Join-Path $DossierCache "choix-fichiers.iss") `
        -Encoding utf8 -Value $fichiers
    Ok "Liste des choix generee : $($lignes.Count) lignes ($($idsModules.Count) modules, $(@($outils).Count) applis), icones verifiees."
}

# -- etape 0 : chemins -----------------------------------------------------------
$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
VerifierClePubliqueLicence $Racine
. (Join-Path $PSScriptRoot "commun-version.ps1")
$VersionApp = LireVersionMarexGen $Racine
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
$Conditions = Join-Path $PSScriptRoot "installateur\conditions.txt"
if (-not (Test-Path $Conditions)) {
    Echec "scripts\installateur\conditions.txt absent : page Conditions impossible."
}
New-Item -ItemType Directory -Force -Path $Cache | Out-Null
# Liste des choix tout de suite : si modules.json ou une icone manque,
# on le sait avant la longue construction, pas apres.
GenererChoixInstallateur $Racine $Cache
$premiereLigne = (Get-Content -Encoding UTF8 $Conditions |
    Where-Object { $_.Trim() -ne "" } | Select-Object -First 1)
if ($premiereLigne -match "PROJET") {
    Write-Host "   [attention] conditions.txt est encore marque PROJET : fabrication possible, mais publier.ps1 refusera de publier." -ForegroundColor Yellow
}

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

# -- etape 2b : MarexGen-Tools leger dans le dossier appli (lot 19-4) ------
# Les deux installateurs le posent : le bouton Ouvrir MarexGen-Tools
# marche toujours, meme sans cle USB. Sans paquets (~12 Mo).
Etape "2b/6 - MarexGen-Tools leger"
$ToolsLeger = Join-Path $Installation "MarexGen-Tools-leger.exe"
if ((-not $SansConstruction) -or (-not (Test-Path $ToolsLeger))) {
    & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "creer-outils.ps1") -LegerSeul
    if ($LASTEXITCODE -ne 0) { Echec "creer-outils.ps1 -LegerSeul a echoue." }
}
if (-not (Test-Path $ToolsLeger)) { Echec "MarexGen-Tools leger absent : $ToolsLeger" }
Copy-Item -Force $ToolsLeger (Join-Path $Portable "MarexGen-Tools.exe")
Copy-Item -Force (Join-Path $Racine "VERSION") (Join-Path $Portable "VERSION")
Ok "MarexGen-Tools.exe (leger) et VERSION poses dans le paquet."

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

# -- etape 5 : Inno Setup (complet et leger, lot 19-4) ---------------------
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

# Dossier leger : le portable sans Python embarque. Chromium n'est
# dans aucun des deux (lot 19-6) : le complet contient Python, le
# leger ne contient que l'appli.
$PortableLeger = Join-Path $Racine "MarexGen-portable-leger"
if (-not $CompletSeul) {
    if (Test-Path $PortableLeger) { Remove-Item -Recurse -Force $PortableLeger }
    New-Item -ItemType Directory -Force -Path $PortableLeger | Out-Null
    Get-ChildItem $Portable -Force | Where-Object {
        $_.Name -ne $NomPython
    } | ForEach-Object { Copy-Item -Recurse -Force $_.FullName $PortableLeger }
    foreach ($requisLeger in @("MarexGen.exe", "MarexGen-Tools.exe", "VERSION",
                               "composants-lourds.txt", "src\bridge.py")) {
        if (-not (Test-Path (Join-Path $PortableLeger $requisLeger))) {
            Echec "dossier leger incomplet : $requisLeger manquant."
        }
    }
    if ((Test-Path (Join-Path $PortableLeger $NomPython)) -or
        (Test-Path (Join-Path $PortableLeger "ms-playwright"))) {
        Echec "dossier leger refuse : Python ou Chromium dedans."
    }
    Ok "Dossier leger pret (sans Python, Chromium dans aucun des deux)."
}

# Une variante : ne reconstruit pas si rien n'a change (empreinte de
# VERSION + exe + .iss + taille du dossier source). Version simple.
function FabriquerInstallateur {
    param([string]$NomSortie, [string]$DossierSource, [int64]$RequisMoVariante,
          [bool]$EstLeger)
    $sortieExe = Join-Path $Installation "$NomSortie.exe"
    $empreinteFichier = Join-Path $Installation ".empreinte-$NomSortie.txt"
    $tailleSource = (Get-ChildItem $DossierSource -Recurse -File |
        Measure-Object -Property Length -Sum).Sum
    $graine = "$VersionApp|$NomSortie|$tailleSource|" +
        (Get-FileHash (Join-Path $DossierSource "MarexGen.exe") -Algorithm SHA256).Hash +
        (Get-FileHash $Iss -Algorithm SHA256).Hash +
        (Get-FileHash (Join-Path $Cache "choix-code.iss") -Algorithm SHA256).Hash +
        (Get-FileHash $Conditions -Algorithm SHA256).Hash
    $shaGraine = [System.Security.Cryptography.SHA256]::Create()
    try {
        $empreinte = ([System.BitConverter]::ToString(
            $shaGraine.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($graine))) -replace "-", "")
    } finally { $shaGraine.Dispose() }
    if ((Test-Path $sortieExe) -and (Test-Path $empreinteFichier) -and
        ((Get-Content -Raw $empreinteFichier).Trim() -eq $empreinte)) {
        Ok "$NomSortie.exe inchange : pas reconstruit."
        return
    }
    $arguments = @(
        "/DDossierPortable=$DossierSource",
        "/DWebView2Setup=$WebView2",
        "/DSortie=$Installation",
        "/DIcone=$Icone",
        "/DTailleRequiseMo=$RequisMoVariante",
        "/DTaillePaquetMo=$([int64][math]::Ceiling($tailleSource / 1048576))",
        "/DVersionApp=$VersionApp",
        "/DNomSortie=$NomSortie"
    )
    if ($EstLeger) { $arguments += "/DLeger=1" }
    $arguments += $Iss
    & $Iscc @arguments
    if ($LASTEXITCODE -ne 0) {
        Echec "Inno Setup a echoue pour $NomSortie (code de sortie $LASTEXITCODE)."
    }
    if (-not (Test-Path $sortieExe)) {
        Echec "Inno Setup termine sans erreur mais $sortieExe est introuvable."
    }
    Set-Content -Path $empreinteFichier -Encoding ascii -Value $empreinte
    Ok "$NomSortie.exe fabrique."
}

$taillesAvant = @{}
foreach ($nomAvant in @("MarexGen-Installation", "MarexGen-Mise-a-jour")) {
    $cheminAvant = Join-Path $Installation "$nomAvant.exe"
    if (Test-Path $cheminAvant) {
        $taillesAvant[$nomAvant] = (Get-Item $cheminAvant).Length
    }
}
if (-not $LegerSeul) {
    FabriquerInstallateur "MarexGen-Installation" $Portable $RequisMo $false
}
if (-not $CompletSeul) {
    $tailleLeger = (Get-ChildItem $PortableLeger -Recurse -File |
        Measure-Object -Property Length -Sum).Sum
    $requisLegerMo = [int64][math]::Ceiling(($tailleLeger * 1.2 + 104857600) / 1048576)
    FabriquerInstallateur "MarexGen-Mise-a-jour" $PortableLeger $requisLegerMo $true
}

# -- etape 6 : resultat ------------------------------------------------------------------
Etape "6/6 - Termine"
foreach ($nomResultat in @("MarexGen-Installation", "MarexGen-Mise-a-jour")) {
    $cheminResultat = Join-Path $Installation "$nomResultat.exe"
    if (Test-Path $cheminResultat) {
        $fichierResultat = Get-Item $cheminResultat
        $shaResultat = (Get-FileHash -Path $cheminResultat -Algorithm SHA256).Hash.ToLowerInvariant()
        Write-Host ""
        Write-Host "Installateur pret : $cheminResultat" -ForegroundColor White
        Write-Host "  Version $VersionApp ; taille : $([math]::Round($fichierResultat.Length / 1048576, 1)) Mo ($($fichierResultat.Length) octets)"
        Write-Host "SHA256: $shaResultat"
        if ($taillesAvant.ContainsKey($nomResultat)) {
            $avantMo = [math]::Round($taillesAvant[$nomResultat] / 1048576, 1)
            $apresMo = [math]::Round($fichierResultat.Length / 1048576, 1)
            Write-Host "  Taille avant : $avantMo Mo ; apres : $apresMo Mo."
        }
    }
}
Write-Host "  Complet : a donner tel quel (Suivant jusqu'au bout, ou choix des fonctions et applis)." -ForegroundColor White
Write-Host "  Chromium n'est dans aucun installateur : il se telecharge seulement si la personne le choisit." -ForegroundColor White
Write-Host "  Leger : pour les mises a jour, publie par scripts\publier.ps1." -ForegroundColor White
