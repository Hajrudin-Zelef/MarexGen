package gardien

// Lot 16E, partie A : scripts PowerShell FIXES de lecture, un par
// domaine, embarqués tels quels. Aucune valeur extérieure n'est
// jamais collée dedans (ni nom, ni chemin, ni date venue d'ailleurs) :
// ce sont des constantes, lancées avec -NoProfile -NonInteractive,
// fenêtre cachée, délai maximal et sortie bornée (diag_source_*).
//
// Lecture seule : aucune commande ici ne modifie Windows, aucune ne
// demande de droits d'administrateur. Sortie JSON en UTF-8, dates en
// ISO 8601 (ToString('o')), états en codes numériques ou en noms
// d'énumération anglais : rien ne dépend de la langue du PC.
//
// Vie privée : le nom du Wi-Fi, les adresses IP et MAC, le titre des
// documents imprimés et les chemins personnels ne sortent jamais de
// ces scripts. Les mesures réseau rendent des oui/non, le test de
// port d'imprimante se fait dans le script, et le XML des événements
// est nettoyé des champs qui peuvent contenir un chemin ou un nom
// de machine avant d'arriver à Go.

// prefixeDiagPS : encodage de sortie UTF-8 forcé (les accents des
// noms d'appareils et d'imprimantes doivent arriver intacts).
const prefixeDiagPS = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" +
	"$OutputEncoding=[Text.Encoding]::UTF8;" +
	"$ErrorActionPreference='Stop';"

// scriptWifiDiag : cartes physiques, service WlanSvc, radio Wi-Fi
// (lecture seule, même accès WinRT que le plan radio existant, sans
// jamais changer l'état), adresse de la connexion présente et
// mesures box/internet/DNS/HTTPS en oui/non. Le nom du réseau, les
// adresses et les MAC ne sont jamais rendus.
const scriptWifiDiag = prefixeDiagPS + `
function MesurePingDiag($cible) {
  $vals = @()
  for ($i = 0; $i -lt 4; $i++) {
    $p = New-Object System.Net.NetworkInformation.Ping
    try {
      $r = $p.Send($cible, 1500)
      if ($r.Status -eq 'Success') { $vals += [double]$r.RoundtripTime }
    } catch {}
    $p.Dispose()
  }
  return ($vals.Count -gt 0)
}
$serviceWlan = 'Inconnu'
try { $serviceWlan = [string](Get-Service -Name WlanSvc -ErrorAction Stop).Status } catch {}
$cartes = @()
$erreur = $false
$connectee = $null
$wifiPresent = $false
$wifiConnecte = $false
$cableConnecte = $false
try {
  $codesPnp = @{}
  try {
    foreach ($d in @(Get-CimInstance Win32_PnPEntity -ErrorAction Stop)) {
      if ($d.DeviceID) { $codesPnp[[string]$d.DeviceID] = [int]$d.ConfigManagerErrorCode }
    }
  } catch {}
  foreach ($a in @(Get-NetAdapter -Physical -ErrorAction Stop)) {
    $genre = 'autre'
    $desc = [string]$a.InterfaceDescription
    $media = [string]$a.PhysicalMediaType
    if ($media -eq 'Native 802.11' -or $desc -match 'Wi-?Fi|Wireless|WLAN|802\.11') { $genre = 'wifi' }
    elseif ($media -match '802\.3' -or $desc -match 'Ethernet') { $genre = 'cable' }
    $code = 0
    $id = [string]$a.PnPDeviceID
    if ($id -and $codesPnp.ContainsKey($id)) { $code = $codesPnp[$id] }
    $cartes += [PSCustomObject]@{
      genre = $genre; etat = [string]$a.Status; admin = [string]$a.AdminStatus
      codeErreur = $code; instanceId = $id; nom = [string]$a.Name
    }
    if ($genre -eq 'wifi') {
      $wifiPresent = $true
      if ([string]$a.Status -eq 'Up') { $wifiConnecte = $true; $connectee = $a }
    }
    if ($genre -eq 'cable' -and [string]$a.Status -eq 'Up') {
      $cableConnecte = $true
      if ($null -eq $connectee) { $connectee = $a }
    }
  }
} catch { $erreur = $true }
$radio = $null
if ($wifiPresent -and -not $wifiConnecte -and -not $cableConnecte -and -not $erreur) {
  try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime -ErrorAction Stop
    $null = [Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType=WindowsRuntime]
    $null = [Windows.Devices.Radios.RadioKind, Windows.System.Devices, ContentType=WindowsRuntime]
    $asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation` + "`" + `1' })[0]
    function AttendreRadioDiag($op) {
      $t = $asTask.MakeGenericMethod($op.GetType().GenericTypeArguments[0]).Invoke($null, @($op))
      if (-not $t.Wait(5000)) { throw 'delai radio' }
      return $t.Result
    }
    $null = AttendreRadioDiag ([Windows.Devices.Radios.Radio]::RequestAccessAsync())
    $radios = AttendreRadioDiag ([Windows.Devices.Radios.Radio]::GetRadiosAsync())
    foreach ($r in $radios) {
      if ($r.Kind -eq [Windows.Devices.Radios.RadioKind]::WiFi) { $radio = [string]$r.State; break }
    }
  } catch { $radio = $null }
}
$adresseValable = $false
$adresseApipa = $false
$passerellePresente = $false
if ($null -ne $connectee) {
  try {
    $conf = Get-NetIPConfiguration -InterfaceIndex $connectee.ifIndex -ErrorAction Stop
    foreach ($ip in @($conf.IPv4Address)) {
      $adresse = [string]$ip.IPAddress
      if ($adresse -like '169.254.*') { $adresseApipa = $true }
      elseif ($adresse -and $adresse -ne '0.0.0.0') { $adresseValable = $true }
    }
    if ($conf.IPv4DefaultGateway) { $passerellePresente = $true }
  } catch {}
}
$mesuresFaites = $false
$boxRepond = $null
$internetRepond = $false
$dnsOk = $false
$httpsOk = $false
if ($adresseValable -and $passerellePresente) {
  $mesuresFaites = $true
  $gateway = ''
  try {
    $route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop |
      Where-Object { $_.NextHop -and $_.NextHop -ne '0.0.0.0' } |
      ForEach-Object {
        $ifM = 0
        try { $ifM = [int](Get-NetIPInterface -InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4 -ErrorAction Stop).InterfaceMetric } catch {}
        [PSCustomObject]@{ NextHop = [string]$_.NextHop; Metrique = [int]$_.RouteMetric + $ifM }
      } | Sort-Object Metrique | Select-Object -First 1
    if ($route) { $gateway = [string]$route.NextHop }
  } catch {}
  if ($gateway) { try { $boxRepond = [bool](MesurePingDiag $gateway) } catch {} }
  try { $internetRepond = [bool](MesurePingDiag '1.1.1.1') } catch {}
  try {
    [void][System.Net.Dns]::GetHostAddresses('example.com')
    $dnsOk = $true
  } catch {}
  try {
    $tcp = New-Object System.Net.Sockets.TcpClient
    $ar = $tcp.BeginConnect('1.1.1.1', 443, $null, $null)
    if ($ar.AsyncWaitHandle.WaitOne(2000)) { $tcp.EndConnect($ar); $httpsOk = $true }
    $tcp.Close()
  } catch {}
}
[PSCustomObject]@{
  serviceWlan = $serviceWlan; cartes = @($cartes); radio = $radio
  adresseValable = $adresseValable; adresseApipa = $adresseApipa
  passerellePresente = $passerellePresente; mesuresFaites = $mesuresFaites
  boxRepond = $boxRepond; internetRepond = $internetRepond
  dnsOk = $dnsOk; httpsOk = $httpsOk; erreur = $erreur
} | ConvertTo-Json -Depth 5 -Compress`

// scriptImprimantesDiag : service Spooler, imprimantes (états en
// codes numériques), travaux sans titre de document, test du port
// réseau fait dans le script (l'adresse ne sort jamais).
const scriptImprimantesDiag = prefixeDiagPS + `
$etatService = 'Inconnu'
try { $etatService = [string](Get-Service -Name Spooler -ErrorAction Stop).Status } catch {}
$travaux = @()
$travauxErreur = $false
try {
  $travaux = @(Get-CimInstance Win32_PrintJob -ErrorAction Stop | ForEach-Object {
    $soumis = ''
    try { if ($null -ne $_.TimeSubmitted) { $soumis = $_.TimeSubmitted.ToString('o') } } catch {}
    $nomImprimante = [string]$_.Name
    $idx = $nomImprimante.LastIndexOf(',')
    if ($idx -ge 0) { $nomImprimante = $nomImprimante.Substring(0, $idx).Trim() }
    [PSCustomObject]@{
      imprimante = $nomImprimante; id = [int]$_.JobId
      soumis = $soumis; statutMasque = [int]$_.StatusMask
    }
  })
} catch { $travauxErreur = $true }
$portsTcp = @{}
try {
  foreach ($tp in @(Get-CimInstance Win32_TCPIPPrinterPort -ErrorAction Stop)) {
    $portsTcp[[string]$tp.Name] = $tp
  }
} catch {}
$liste = @()
$erreur = $false
$testsPort = 0
try {
  foreach ($p in @(Get-CimInstance Win32_Printer -ErrorAction Stop)) {
    $reseau = $false
    $portTeste = $false
    $portRepond = $null
    $tp = $portsTcp[[string]$p.PortName]
    if ($null -ne $tp -and [string]$tp.HostAddress) {
      $reseau = $true
      if ($testsPort -lt 10) {
        $testsPort++
        $portTeste = $true
        $portRepond = $false
        $tcp = New-Object System.Net.Sockets.TcpClient
        try {
          $portNum = 9100
          if ($tp.PortNumber) { $portNum = [int]$tp.PortNumber }
          $ar = $tcp.BeginConnect([string]$tp.HostAddress, $portNum, $null, $null)
          if ($ar.AsyncWaitHandle.WaitOne(1500)) { $tcp.EndConnect($ar); $portRepond = $true }
        } catch { $portRepond = $false }
        $tcp.Close()
      }
    }
    $liste += [PSCustomObject]@{
      nom = [string]$p.Name; port = [string]$p.PortName; pilote = [string]$p.DriverName
      parDefaut = [bool]$p.Default; printerStatus = [int]$p.PrinterStatus
      detectedErrorState = [int]$p.DetectedErrorState; etatImprimante = [int]$p.PrinterState
      workOffline = [bool]$p.WorkOffline; reseau = $reseau
      portTeste = $portTeste; portRepond = $portRepond
    }
  }
} catch { $erreur = $true }
[PSCustomObject]@{
  service = [PSCustomObject]@{ nom = 'Spooler'; etat = $etatService }
  imprimantes = @($liste); travaux = @($travaux)
  travauxErreur = $travauxErreur; erreur = $erreur
} | ConvertTo-Json -Depth 5 -Compress`

// scriptPilotesDiag : appareils en erreur (code, classe, ClassGuid),
// version et date du pilote, et présence du fichier de pilote dans
// Windows (oui/non seulement, le nom du fichier .inf ne sort pas).
const scriptPilotesDiag = prefixeDiagPS + `
$liste = @()
$erreur = $false
try {
  $enErreur = @(Get-CimInstance Win32_PnPEntity -ErrorAction Stop |
    Where-Object { $_.ConfigManagerErrorCode -ne 0 } | Select-Object -First 100)
  $pilotes = @{}
  if ($enErreur.Count -gt 0) {
    try {
      foreach ($s in @(Get-CimInstance Win32_PnPSignedDriver -ErrorAction Stop)) {
        if ($s.DeviceID) { $pilotes[[string]$s.DeviceID] = $s }
      }
    } catch {}
  }
  foreach ($d in $enErreur) {
    $version = ''
    $date = ''
    $present = $false
    $s = $pilotes[[string]$d.DeviceID]
    if ($null -ne $s) {
      $version = [string]$s.DriverVersion
      try { if ($s.DriverDate) { $date = $s.DriverDate.ToString('o') } } catch {}
      $inf = [string]$s.InfName
      if ($inf -match '^[A-Za-z0-9_.-]+\.inf$') {
        $present = Test-Path (Join-Path $env:SystemRoot ('INF\' + $inf))
      }
    }
    $liste += [PSCustomObject]@{
      nom = [string]$d.Name; instanceId = [string]$d.DeviceID
      classe = [string]$d.PNPClass; classGuid = [string]$d.ClassGuid
      code = [int]$d.ConfigManagerErrorCode
      piloteVersion = $version; piloteDate = $date; pilotePresent = [bool]$present
    }
  }
} catch { $erreur = $true }
[PSCustomObject]@{ appareils = @($liste); erreur = $erreur } |
  ConvertTo-Json -Depth 4 -Compress`

// codeAudioDiag : lecture du muet et du volume de la sortie par
// défaut par l'interface audio de Windows (Core Audio). Les méthodes
// d'écriture de l'interface sont déclarées pour respecter sa forme,
// mais jamais appelées : lecture seule.
const codeAudioDiag = `
using System;
using System.Runtime.InteropServices;
namespace GardienDiag {
  [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6")]
  interface IMMDeviceEnumerator {
    [PreserveSig] int EnumAudioEndpoints(int dataFlow, int stateMask, out IntPtr devices);
    [PreserveSig] int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice device);
    [PreserveSig] int GetDevice(string id, out IMMDevice device);
    [PreserveSig] int RegisterEndpointNotificationCallback(IntPtr client);
    [PreserveSig] int UnregisterEndpointNotificationCallback(IntPtr client);
  }
  [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F")]
  interface IMMDevice {
    [PreserveSig] int Activate(ref Guid iid, int clsCtx, IntPtr activationParams,
      [MarshalAs(UnmanagedType.IUnknown)] out object iface);
    [PreserveSig] int OpenPropertyStore(int access, out IntPtr properties);
    [PreserveSig] int GetId([MarshalAs(UnmanagedType.LPWStr)] out string id);
    [PreserveSig] int GetState(out int state);
  }
  [ComImport, Guid("5CDF2C82-841E-4546-9722-0CF74078229A")]
  interface IAudioEndpointVolume {
    [PreserveSig] int RegisterControlChangeNotify(IntPtr notify);
    [PreserveSig] int UnregisterControlChangeNotify(IntPtr notify);
    [PreserveSig] int GetChannelCount(out int count);
    [PreserveSig] int SetMasterVolumeLevel(float levelDb, Guid eventContext);
    [PreserveSig] int SetMasterVolumeLevelScalar(float level, Guid eventContext);
    [PreserveSig] int GetMasterVolumeLevel(out float levelDb);
    [PreserveSig] int GetMasterVolumeLevelScalar(out float level);
    [PreserveSig] int SetChannelVolumeLevel(int channel, float levelDb, Guid eventContext);
    [PreserveSig] int SetChannelVolumeLevelScalar(int channel, float level, Guid eventContext);
    [PreserveSig] int GetChannelVolumeLevel(int channel, out float levelDb);
    [PreserveSig] int GetChannelVolumeLevelScalar(int channel, out float level);
    [PreserveSig] int SetMute([MarshalAs(UnmanagedType.Bool)] bool mute, Guid eventContext);
    [PreserveSig] int GetMute([MarshalAs(UnmanagedType.Bool)] out bool mute);
    [PreserveSig] int GetVolumeStepInfo(out int step, out int stepCount);
    [PreserveSig] int VolumeStepUp(Guid eventContext);
    [PreserveSig] int VolumeStepDown(Guid eventContext);
    [PreserveSig] int QueryHardwareSupport(out int mask);
    [PreserveSig] int GetVolumeRange(out float minDb, out float maxDb, out float incrementDb);
  }
  [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
  class MMDeviceEnumeratorComObject { }
  public static class AudioLecture {
    public static string Lire() {
      var enumerateur = (IMMDeviceEnumerator)(new MMDeviceEnumeratorComObject());
      IMMDevice appareil;
      int hr = enumerateur.GetDefaultAudioEndpoint(0, 1, out appareil);
      if (hr != 0 || appareil == null) throw new Exception("aucune sortie par defaut");
      Guid iid = typeof(IAudioEndpointVolume).GUID;
      object volumeObj;
      hr = appareil.Activate(ref iid, 1, IntPtr.Zero, out volumeObj);
      if (hr != 0 || volumeObj == null) throw new Exception("volume illisible");
      var volume = (IAudioEndpointVolume)volumeObj;
      bool muet;
      float niveau;
      if (volume.GetMute(out muet) != 0) throw new Exception("muet illisible");
      if (volume.GetMasterVolumeLevelScalar(out niveau) != 0) throw new Exception("volume illisible");
      int pourcent = (int)Math.Round(niveau * 100.0);
      if (pourcent < 0) pourcent = 0;
      if (pourcent > 100) pourcent = 100;
      return (muet ? "1" : "0") + ";" + pourcent.ToString();
    }
  }
}
`

// scriptSonDiag : services du son, cartes son en erreur, nombre de
// sorties actives (registre en lecture seule) et muet/volume de la
// sortie par défaut (null si illisibles, jamais devinés).
const scriptSonDiag = prefixeDiagPS + `
$codeAudioDiag = @'` + codeAudioDiag + `'@
$serviceAudio = 'Inconnu'
try { $serviceAudio = [string](Get-Service -Name Audiosrv -ErrorAction Stop).Status } catch {}
$servicePoints = 'Inconnu'
try { $servicePoints = [string](Get-Service -Name AudioEndpointBuilder -ErrorAction Stop).Status } catch {}
$appareils = @()
$erreur = $false
try {
  $appareils = @(Get-CimInstance Win32_SoundDevice -ErrorAction Stop | ForEach-Object {
    [PSCustomObject]@{
      nom = [string]$_.Name; code = [int]$_.ConfigManagerErrorCode
      instanceId = [string]$_.PNPDeviceID
    }
  })
} catch { $erreur = $true }
$sortiesActives = $null
try {
  $compte = 0
  foreach ($cle in @(Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render' -ErrorAction Stop)) {
    try {
      if (([int](Get-ItemProperty -Path $cle.PSPath -Name DeviceState -ErrorAction Stop).DeviceState -band 15) -eq 1) { $compte++ }
    } catch {}
  }
  $sortiesActives = $compte
} catch {}
$muet = $null
$volume = $null
try {
  Add-Type -TypeDefinition $codeAudioDiag -ErrorAction Stop
  $lu = [GardienDiag.AudioLecture]::Lire()
  $morceaux = $lu -split ';'
  if ($morceaux.Count -eq 2) {
    $muet = ($morceaux[0] -eq '1')
    $volume = [int]$morceaux[1]
  }
} catch { $muet = $null; $volume = $null }
[PSCustomObject]@{
  serviceAudio = $serviceAudio; servicePoints = $servicePoints
  sortiesActives = $sortiesActives; appareils = @($appareils)
  muet = $muet; volume = $volume; erreur = $erreur
} | ConvertTo-Json -Depth 4 -Compress`

// scriptPlantagesDiag : événements des 30 derniers jours, en XML
// brut nettoyé (champs pouvant contenir un chemin personnel, un nom
// de machine ou un identifiant de compte retirés avant la sortie).
// « Aucun événement trouvé » est normal et distinct d'un journal
// illisible : partiel/erreur le disent.
const scriptPlantagesDiag = prefixeDiagPS + `
$depuis = (Get-Date).AddDays(-30)
$requetes = @(
  @{ filtre = @{ LogName='System'; ProviderName='Microsoft-Windows-WER-SystemErrorReporting'; Id=1001; StartTime=$depuis }; max = 50 },
  @{ filtre = @{ LogName='System'; ProviderName='Microsoft-Windows-Kernel-Power'; Id=41; StartTime=$depuis }; max = 50 },
  @{ filtre = @{ LogName='System'; ProviderName='EventLog'; Id=6008; StartTime=$depuis }; max = 50 },
  @{ filtre = @{ LogName='System'; ProviderName='Display'; Id=4101; StartTime=$depuis }; max = 50 },
  @{ filtre = @{ LogName='System'; ProviderName='Microsoft-Windows-WHEA-Logger'; StartTime=$depuis }; max = 50 },
  @{ filtre = @{ LogName='Application'; ProviderName='Windows Error Reporting'; Id=1001; StartTime=$depuis }; max = 100 }
)
$evenements = @()
$lecturesOk = 0
$lecturesRatees = 0
foreach ($requete in $requetes) {
  try {
    $trouves = @(Get-WinEvent -FilterHashtable $requete.filtre -MaxEvents $requete.max -ErrorAction Stop)
    $lecturesOk++
    foreach ($e in $trouves) {
      try {
        $xml = [xml]$e.ToXml()
        foreach ($nom in @('AttachedFiles', 'StorePath')) {
          foreach ($n in @($xml.SelectNodes("//*[local-name()='Data' and @Name='" + $nom + "']"))) {
            [void]$n.ParentNode.RemoveChild($n)
          }
        }
        foreach ($nom in @('Security', 'Computer')) {
          foreach ($n in @($xml.SelectNodes("//*[local-name()='" + $nom + "']"))) {
            [void]$n.ParentNode.RemoveChild($n)
          }
        }
        $evenements += $xml.OuterXml
      } catch {}
    }
  } catch {
    if ($_.FullyQualifiedErrorId -like '*NoMatchingEventsFound*') { $lecturesOk++ }
    else { $lecturesRatees++ }
  }
}
[PSCustomObject]@{
  evenements = @($evenements)
  erreur = ($lecturesOk -eq 0)
  partiel = ($lecturesRatees -gt 0 -and $lecturesOk -gt 0)
} | ConvertTo-Json -Depth 4 -Compress`

// scriptMajDiag : pause des mises à jour en lecture seule. Dates de
// fin écrites par Windows (jamais modifiées), et présence de
// réglages d'entreprise (stratégies). Clé absente = jamais mis en
// pause, pas une erreur.
const scriptMajDiag = prefixeDiagPS + `
$pauseFins = @()
$erreur = $false
try {
  $reglages = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings' -ErrorAction Stop
  foreach ($nom in @('PauseFeatureUpdatesEndTime', 'PauseQualityUpdatesEndTime', 'PauseUpdatesExpiryTime')) {
    $valeur = [string]$reglages.$nom
    if ($valeur) { $pauseFins += $valeur }
  }
} catch {
  if ($_.Exception -isnot [System.Management.Automation.ItemNotFoundException]) { $erreur = $true }
}
$gereEntreprise = $false
try {
  $politiques = Get-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate' -ErrorAction Stop
  foreach ($nom in @('WUServer', 'UseWUServer', 'DeferFeatureUpdates', 'DeferQualityUpdates', 'SetDisableUXWUAccess')) {
    if ($null -ne $politiques.$nom) { $gereEntreprise = $true }
  }
} catch {}
try {
  $au = Get-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -ErrorAction Stop
  if ($null -ne $au.UseWUServer -and [int]$au.UseWUServer -eq 1) { $gereEntreprise = $true }
  if ($null -ne $au.NoAutoUpdate) { $gereEntreprise = $true }
} catch {}
[PSCustomObject]@{
  pauseFins = @($pauseFins); gereEntreprise = $gereEntreprise; erreur = $erreur
} | ConvertTo-Json -Depth 3 -Compress`

// scriptDuDomaine : script fixe de lecture du domaine, ou vide si le
// domaine est inconnu.
func scriptDuDomaine(domaine string) string {
	switch domaine {
	case DomaineWifi:
		return scriptWifiDiag
	case DomaineImprimante:
		return scriptImprimantesDiag
	case DomainePilote:
		return scriptPilotesDiag
	case DomaineSon:
		return scriptSonDiag
	case DomainePlantage:
		return scriptPlantagesDiag
	case DomaineMaj:
		return scriptMajDiag
	}
	return ""
}
