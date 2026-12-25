package systeme

// Lot 16B : scripts PowerShell FIXES pour le réseau (mesures), les
// imprimantes et les appareils. Aucune valeur extérieure n'est collée
// dedans ; lecture seule, fenêtre cachée, priorité basse (sante_exec.go).

const scriptReseauLot16b = prefixePS + `
function MesurePing($cible) {
  $vals = @()
  for ($i = 0; $i -lt 4; $i++) {
    $p = New-Object System.Net.NetworkInformation.Ping
    try {
      $r = $p.Send($cible, 1500)
      if ($r.Status -eq 'Success') { $vals += [double]$r.RoundtripTime }
    } catch {}
    $p.Dispose()
  }
  if ($vals.Count -eq 0) { return $null }
  return [PSCustomObject]@{
    moyenne = ($vals | Measure-Object -Average).Average
    max = ($vals | Measure-Object -Maximum).Maximum
  }
}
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
$box = $null
$internet = $null
if ($gateway) { try { $box = MesurePing $gateway } catch {} }
try { $internet = MesurePing '1.1.1.1' } catch {}
$dnsOk = $false
$dnsMs = $null
try {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  [void][System.Net.Dns]::GetHostAddresses('example.com')
  $sw.Stop()
  $dnsOk = $true
  $dnsMs = [double]$sw.Elapsed.TotalMilliseconds
} catch {}
$httpsOk = $false
try {
  $tcp = New-Object System.Net.Sockets.TcpClient
  $ar = $tcp.BeginConnect('1.1.1.1', 443, $null, $null)
  if ($ar.AsyncWaitHandle.WaitOne(2000)) {
    $tcp.EndConnect($ar)
    $httpsOk = $true
  }
  $tcp.Close()
} catch {}
$deconnexions = @()
$deconnexionsErreur = $false
try {
  $deconnexions = @(Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-WLAN-AutoConfig/Operational'; Id=8003; StartTime=(Get-Date).AddDays(-7)} -MaxEvents 500 -ErrorAction Stop |
    ForEach-Object { $_.TimeCreated.ToString('o') })
} catch {
  if ($_.FullyQualifiedErrorId -notlike '*NoMatchingEventsFound*') { $deconnexionsErreur = $true }
}
$veilles = @()
try {
  $veilles = @(Get-WinEvent -FilterHashtable @{LogName='System'; Id=@(42,107,6006,6008,1074); StartTime=(Get-Date).AddDays(-7)} -MaxEvents 300 -ErrorAction Stop |
    ForEach-Object { $_.TimeCreated.ToString('o') })
} catch {}
$cable = $null
try {
  $a = Get-NetAdapter -Physical -ErrorAction Stop |
    Where-Object { $_.Status -eq 'Up' -and $_.InterfaceDescription -notmatch 'Wi-?Fi|Wireless|WLAN' } |
    Select-Object -First 1
  if ($a) {
    $debit = 0
    try { $debit = [int][math]::Round([double]$a.Speed / 1000000) } catch {}
    $cable = [PSCustomObject]@{ type='cable'; connecte=$true; debitMbps=$debit }
  }
} catch {}
[PSCustomObject]@{
  boxMs = $(if ($null -ne $box) { $box.moyenne } else { $null })
  boxMaxMs = $(if ($null -ne $box) { $box.max } else { $null })
  internetMs = $(if ($null -ne $internet) { $internet.moyenne } else { $null })
  internetMaxMs = $(if ($null -ne $internet) { $internet.max } else { $null })
  dnsOk = $dnsOk; dnsMs = $dnsMs; httpsOk = $httpsOk
  pingBloque = ($null -eq $box -and $null -eq $internet)
  deconnexions = @($deconnexions); deconnexionsErreur = $deconnexionsErreur
  veilles = @($veilles); cable = $cable
} | ConvertTo-Json -Depth 5 -Compress`

const scriptImprimantesLot16b = prefixePS + `
$etatService = 'Inconnu'
try {
  $sp = Get-Service -Name Spooler -ErrorAction Stop
  $etatService = [string]$sp.Status
} catch {}
$travaux = @()
$travauxErreur = $false
try {
  $travaux = @(Get-CimInstance Win32_PrintJob -ErrorAction Stop | ForEach-Object {
    $soumis = ''
    try {
      if ($null -ne $_.TimeSubmitted) { $soumis = $_.TimeSubmitted.ToString('o') }
    } catch {}
    $nomTravail = [string]$_.Name
    $idxVirgule = $nomTravail.LastIndexOf(',')
    if ($idxVirgule -ge 0) { $nomTravail = $nomTravail.Substring(0, $idxVirgule).Trim() }
    [PSCustomObject]@{ nom = $nomTravail; soumis = $soumis }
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
try {
  $liste = @(Get-CimInstance Win32_Printer -ErrorAction Stop | ForEach-Object {
    $p = $_
    $hote = ''
    $portNum = 9100
    $reseau = $false
    try {
      $tp = $portsTcp[[string]$p.PortName]
      if ($null -ne $tp) {
        $hote = [string]$tp.HostAddress
        if ($tp.PortNumber) { $portNum = [int]$tp.PortNumber }
        if ($hote) { $reseau = $true }
      }
    } catch {}
    [PSCustomObject]@{
      nom = [string]$p.Name
      port = [string]$p.PortName
      pilote = [string]$p.DriverName
      parDefaut = [bool]$p.Default
      printerStatus = [int]$p.PrinterStatus
      detectedErrorState = [int]$p.DetectedErrorState
      workOffline = [bool]$p.WorkOffline
      jobs = @()
      reseau = $reseau
      hote = $hote
      portNum = $portNum
    }
  })
} catch { $erreur = $true }
[PSCustomObject]@{
  service = [PSCustomObject]@{ nom = 'Spooler'; etat = $etatService }
  imprimantes = @($liste)
  travaux = @($travaux)
  travauxErreur = $travauxErreur
  erreur = $erreur
} | ConvertTo-Json -Depth 5 -Compress`

const scriptAppareilsLot16b = prefixePS + `
$liste = @()
$erreur = $false
try {
  $liste = @(Get-CimInstance Win32_PnPEntity -ErrorAction Stop | Where-Object { $_.ConfigManagerErrorCode -ne 0 } |
    ForEach-Object { [PSCustomObject]@{ nom = [string]$_.Name; code = [int]$_.ConfigManagerErrorCode } })
} catch { $erreur = $true }
[PSCustomObject]@{ appareils = @($liste); erreur = $erreur } |
  ConvertTo-Json -Depth 4 -Compress`
