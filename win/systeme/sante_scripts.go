package systeme

// Lot 16A : scripts PowerShell FIXES, embarqués tels quels. Aucune
// valeur extérieure n'est jamais collée dedans (ni nom, ni chemin, ni
// date venue d'ailleurs) : ce sont des constantes, lancées avec
// -NoProfile -NonInteractive, fenêtre cachée, priorité basse, un seul
// à la fois, délai maximal par section (sante_source_windows.go).
// Lecture seule : aucune commande ici ne modifie Windows, aucune ne
// demande de droits d'administrateur. Sortie JSON en UTF-8, dates en
// ISO 8601 (ToString('o')) pour ne jamais dépendre de la langue du PC.
// Aucun numéro de série, aucun nom d'utilisateur, aucun chemin
// personnel complet ne sort de ces scripts (noms de fichiers seuls).

// prefixePS : encodage de sortie UTF-8 forcé (les accents des titres
// et des noms d'applis doivent arriver intacts).
const prefixePS = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" +
	"$OutputEncoding=[Text.Encoding]::UTF8;" +
	"$ErrorActionPreference='Stop';"

// scriptMajWindows : COM Microsoft.Update.Session, recherche locale
// seulement (Online=false : aucun appel réseau), IsInstalled=0 et
// IsHidden=0. Redémarrage en attente : présence des clés registre
// RebootRequired / RebootPending (lecture seule). Mesuré sur le PC
// cible : 9,7 s, 18 mises à jour, toutes des pilotes.
const scriptMajWindows = prefixePS + `
$session = New-Object -ComObject Microsoft.Update.Session
$chercheur = $session.CreateUpdateSearcher()
$chercheur.Online = $false
$resultat = $chercheur.Search("IsInstalled=0 and IsHidden=0")
$liste = @()
foreach ($u in $resultat.Updates) {
  $date = ''
  try { $date = $u.LastDeploymentChangeTime.ToString('o') } catch {}
  $liste += [PSCustomObject]@{
    titre = [string]$u.Title
    type = [int]$u.Type
    categories = @($u.Categories | ForEach-Object { [string]$_.Name })
    severite = [string]$u.MsrcSeverity
    date = $date
    kb = @($u.KBArticleIDs | ForEach-Object { [string]$_ })
  }
}
[PSCustomObject]@{
  misesAJour = $liste
  redemarrageRequis = Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired'
  redemarrageEnAttente = Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending'
} | ConvertTo-Json -Depth 5 -Compress`

// scriptSecurite : antivirus déclarés (SecurityCenter2), état Defender
// (Get-MpComputerStatus, absent si un autre antivirus l'a remplacé)
// et profils du pare-feu (ActiveStore). Chaque lecture rend son
// drapeau d'erreur : « illisible » n'est pas « rien » — une erreur
// avalée ne doit jamais devenir « aucun antivirus » en rouge.
const scriptSecurite = prefixePS + `
$antivirus = @()
$antivirusErreur = $false
try {
  $antivirus = @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction Stop |
    ForEach-Object { [PSCustomObject]@{ nom = [string]$_.displayName; etatBrut = [int64]$_.productState } })
} catch { $antivirusErreur = $true }
$defender = $null
$defenderErreur = $false
try {
  $mp = Get-MpComputerStatus -ErrorAction Stop
  $sig = ''
  try { if ($mp.AntivirusSignatureLastUpdated) { $sig = $mp.AntivirusSignatureLastUpdated.ToString('o') } } catch {}
  $defender = [PSCustomObject]@{
    actif = [bool]$mp.AntivirusEnabled
    tempsReel = [bool]$mp.RealTimeProtectionEnabled
    signaturesDate = $sig
  }
} catch { $defenderErreur = $true }
$pareFeu = @()
$pareFeuErreur = $false
try {
  $pareFeu = @(Get-NetFirewallProfile -PolicyStore ActiveStore -ErrorAction Stop |
    ForEach-Object { [PSCustomObject]@{ nom = [string]$_.Name; actif = ([string]$_.Enabled -eq 'True') } })
} catch { $pareFeuErreur = $true }
[PSCustomObject]@{
  antivirus = $antivirus; antivirusErreur = $antivirusErreur
  defender = $defender; defenderErreur = $defenderErreur
  pareFeu = $pareFeu; pareFeuErreur = $pareFeuErreur
} | ConvertTo-Json -Depth 5 -Compress`

// scriptDisques : Get-PhysicalDisk (état). L'usure
// (Get-StorageReliabilityCounter) est refusée sans administrateur sur
// le PC cible : refus noté par disque, jamais une erreur de section.
// La liste elle-même illisible rend son drapeau d'erreur. Aucun
// numéro de série n'est lu.
const scriptDisques = prefixePS + `
$liste = @()
$erreur = $false
try {
  foreach ($d in @(Get-PhysicalDisk -ErrorAction Stop)) {
    $usure = $null
    $refusee = $false
    try {
      $c = $d | Get-StorageReliabilityCounter -ErrorAction Stop
      if ($null -ne $c.Wear) { $usure = [int]$c.Wear }
    } catch { $refusee = $true }
    $liste += [PSCustomObject]@{
      nom = [string]$d.FriendlyName
      media = [string]$d.MediaType
      etat = [string]$d.HealthStatus
      fonctionnement = (@($d.OperationalStatus) -join ',')
      tailleOctets = [int64]$d.Size
      usure = $usure
      usureRefusee = $refusee
    }
  }
} catch { $erreur = $true }
[PSCustomObject]@{ disques = @($liste); erreur = $erreur } |
  ConvertTo-Json -Depth 4 -Compress`

// scriptBatterie : présence et capacité pleine actuelle
// (BatteryFullChargedCapacity marche sans administrateur ;
// BatteryStaticData échoue, on ne l'appelle pas). La capacité
// d'origine vient de powercfg, côté Go (fichier temporaire à nous,
// lu puis effacé). Drapeaux d'erreur par lecture : présence
// illisible ≠ pas de batterie.
const scriptBatterie = prefixePS + `
$batteries = @()
$presenteErreur = $false
try { $batteries = @(Get-CimInstance Win32_Battery -ErrorAction Stop) }
catch { $presenteErreur = $true }
$capacite = 0
$capaciteErreur = $false
try {
  foreach ($f in @(Get-CimInstance -Namespace root\wmi -ClassName BatteryFullChargedCapacity -ErrorAction Stop)) {
    $capacite += [int]$f.FullChargedCapacity
  }
} catch { $capaciteErreur = $true }
[PSCustomObject]@{
  presente = ($batteries.Count -gt 0); presenteErreur = $presenteErreur
  capaciteActuelle = $capacite; capaciteErreur = $capaciteErreur
} | ConvertTo-Json -Compress`

// scriptPlantages : 30 jours. Applis : Application Error / Hang,
// groupées côté Go (nombre, dernière date, module en cause — nom de
// fichier seul, jamais le chemin). Arrêts brutaux : System 6008
// (EventLog) et 41 (Kernel-Power, BugcheckCode lu par son nom dans le
// XML de l'événement) ; écran bleu aussi 1001 de la seule source
// Microsoft-Windows-WER-SystemErrorReporting (d'autres sources
// utilisent 1001). 6008 est écrit au démarrage suivant : l'heure de
// l'arrêt qu'il donne est relue ici, dans la culture du PC, et rendue
// en ISO si elle se lit. Chaque lecture rend son drapeau d'erreur :
// « aucun événement trouvé » (NoMatchingEventsFound) est normal et
// distinct d'un journal illisible — jamais « Aucun plantage » sur une
// erreur avalée.
const scriptPlantages = prefixePS + `
$depuis = (Get-Date).AddDays(-30)
function ErreurJournal($e) {
  return ($e.FullyQualifiedErrorId -notlike '*NoMatchingEventsFound*')
}
$applis = @()
$applisErreur = $false
try {
  $evenements = @(Get-WinEvent -FilterHashtable @{ LogName='Application'; ProviderName=@('Application Error','Application Hang'); StartTime=$depuis } -MaxEvents 1000 -ErrorAction Stop)
  foreach ($e in $evenements) {
    $p = @($e.Properties | ForEach-Object { [string]$_.Value })
    $nom = ''
    $module = ''
    $code = ''
    if ($p.Count -gt 0) { $nom = Split-Path -Leaf $p[0] }
    if ($e.ProviderName -eq 'Application Error') {
      if ($p.Count -gt 3) { $module = Split-Path -Leaf $p[3] }
      if ($p.Count -gt 6) { $code = $p[6] }
    }
    $applis += [PSCustomObject]@{
      nom = $nom; module = $module; code = $code
      genre = [string]$e.ProviderName; date = $e.TimeCreated.ToString('o')
    }
  }
} catch { $applisErreur = ErreurJournal $_ }
$systeme = @()
$systemeErreur = $false
try {
  $evenements = @(Get-WinEvent -FilterHashtable @{ LogName='System'; ProviderName='EventLog'; Id=6008; StartTime=$depuis } -MaxEvents 200 -ErrorAction Stop)
  foreach ($e in $evenements) {
    $p = @($e.Properties | ForEach-Object { [string]$_.Value })
    $heureArret = ''
    if ($p.Count -gt 1) {
      try { $heureArret = [datetime]::Parse($p[1] + ' ' + $p[0]).ToString('o') } catch {}
    }
    $systeme += [PSCustomObject]@{
      genre = '6008'; source = [string]$e.ProviderName
      date = $e.TimeCreated.ToString('o'); heureArret = $heureArret; bugcheck = 0
    }
  }
} catch { if (ErreurJournal $_) { $systemeErreur = $true } }
try {
  $evenements = @(Get-WinEvent -FilterHashtable @{ LogName='System'; ProviderName='Microsoft-Windows-Kernel-Power'; Id=41; StartTime=$depuis } -MaxEvents 200 -ErrorAction Stop)
  foreach ($e in $evenements) {
    $bugcheck = 0
    try {
      $xml = [xml]$e.ToXml()
      $noeud = $xml.Event.EventData.Data | Where-Object { $_.Name -eq 'BugcheckCode' } | Select-Object -First 1
      if ($noeud) { $bugcheck = [int64]$noeud.'#text' }
    } catch {}
    $systeme += [PSCustomObject]@{
      genre = '41'; source = [string]$e.ProviderName
      date = $e.TimeCreated.ToString('o'); heureArret = ''; bugcheck = $bugcheck
    }
  }
} catch { if (ErreurJournal $_) { $systemeErreur = $true } }
try {
  $evenements = @(Get-WinEvent -FilterHashtable @{ LogName='System'; ProviderName='Microsoft-Windows-WER-SystemErrorReporting'; Id=1001; StartTime=$depuis } -MaxEvents 200 -ErrorAction Stop)
  foreach ($e in $evenements) {
    $systeme += [PSCustomObject]@{
      genre = '1001'; source = [string]$e.ProviderName
      date = $e.TimeCreated.ToString('o'); heureArret = ''; bugcheck = 0
    }
  }
} catch { if (ErreurJournal $_) { $systemeErreur = $true } }
[PSCustomObject]@{
  applis = $applis; applisErreur = $applisErreur
  systeme = $systeme; systemeErreur = $systemeErreur
} | ConvertTo-Json -Depth 4 -Compress`

// Arguments winget, fixes : lecture seule. Jamais
// --accept-source-agreements : accepter des conditions est le geste
// de l'utilisateur, pas le nôtre. Si winget le demande, l'écran le
// dit (état "accord-demande").
var argumentsWinget = []string{"upgrade", "--disable-interactivity"}
