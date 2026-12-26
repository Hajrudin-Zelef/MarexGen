package gardien

// Réparations autorisées (section 4 du brief) : liste fermée, scripts
// constants par identifiant. L'écran envoie seulement les
// identifiants ; la cible vient du dernier diagnostic de Go.
//
// Interdits respectés : pas de réinitialisation réseau, pas de
// changement DNS, pas de pilote téléchargé, pas de BIOS/registre/
// antivirus/pare-feu, pas de redémarrage du PC, pnputil jamais avec
// /force, /delete-driver, /subtree ni /reboot, jamais de restauration
// système lancée, protection système jamais activée,
// SystemRestorePointCreationFrequency jamais touché.

import (
	"errors"
	"strings"
	"time"
)

// Identifiants du catalogue (contrat avec la partie A).
const (
	RepWifiRadio              = "wifi-radio"
	RepWifiService            = "wifi-service"
	RepWifiActiverCarte       = "wifi-activer-carte"
	RepWifiRedemarrerCarte    = "wifi-redemarrer-carte"
	RepWifiViderDNS           = "wifi-vider-dns"
	RepImprimanteSpooler      = "imprimante-spooler"
	RepImprimanteSupprTravail = "imprimante-supprimer-travail"
	RepImprimanteViderFile    = "imprimante-vider-file"
	RepImprimanteReprendre    = "imprimante-reprendre"
	RepImprimanteDefaut       = "imprimante-defaut"
	RepSonMuetVolume          = "son-muet-volume"
	RepSonServices            = "son-services"
	RepPiloteRedemarrer       = "pilote-redemarrer"
	RepPiloteReinstaller      = "pilote-reinstaller"
)

// genreReparation : comment la réparation se lance.
//   - admin : ShellExecuteExW runas (section 6)
//   - selon : direct d'abord, admin seulement si Windows refuse (11)
//   - direct : PowerShell sans droits, script constant encodé
//   - fixe : programme système + arguments constants
//   - pcpy : exception pont admise (radio, son), comme executerMedia
type genreReparation struct {
	genre     string
	annulable bool
	delai     time.Duration
}

var genresReparations = map[string]genreReparation{
	RepWifiRadio:              {"pcpy", true, 70 * time.Second},
	RepWifiService:            {"admin", true, 90 * time.Second},
	RepWifiActiverCarte:       {"admin", true, 90 * time.Second},
	RepWifiRedemarrerCarte:    {"admin", false, 90 * time.Second},
	RepWifiViderDNS:           {"fixe", false, 30 * time.Second},
	RepImprimanteSpooler:      {"admin", false, 90 * time.Second},
	RepImprimanteSupprTravail: {"selon", false, 60 * time.Second},
	RepImprimanteViderFile:    {"admin", false, 90 * time.Second},
	RepImprimanteReprendre:    {"selon", true, 60 * time.Second},
	RepImprimanteDefaut:       {"direct", true, 60 * time.Second},
	RepSonMuetVolume:          {"pcpy", true, 30 * time.Second},
	RepSonServices:            {"admin", false, 90 * time.Second},
	RepPiloteRedemarrer:       {"admin", false, 240 * time.Second},
	RepPiloteReinstaller:      {"admin", false, 240 * time.Second},
}

// classesRefuseesPilote : jamais de pnputil sur ces classes (disque,
// volume, contrôleur de stockage, système, processeur, clavier,
// souris, écran, chiffrement et sécurité). Le diagnostic les filtre
// déjà ; on re-vérifie avant d'appliquer, en Go et dans le script.
// Même liste que le diagnostic (diag_pilote.go, classesRefuseesNom).
var classesRefuseesPilote = []string{
	"DiskDrive", "Volume", "VolumeSnapshot", "SCSIAdapter", "HDC",
	"TapeDrive", "FloppyDisk", "System", "Processor", "Keyboard",
	"Mouse", "HIDClass", "Monitor", "Display", "SecurityDevices",
	"Biometric", "SmartCardReader", "SmartCard", "Firmware", "Computer",
}

func classeRefuseePilote(classe string) bool {
	for _, c := range classesRefuseesPilote {
		if strings.EqualFold(strings.TrimSpace(classe), c) {
			return true
		}
	}
	return false
}

// buildWindows2004 : pnputil /restart-device et /remove-device
// demandent Windows 10 version 2004 (build 19041) ou plus.
const buildWindows2004 = 19041

var (
	errReparationInconnue = errors.New("réparation inconnue")
	errRegleRefusee       = errors.New("réparation refusée par les règles du Gardien")
	errNonAnnulable       = errors.New("réparation non annulable")
)

// verifierReglesPilote : re-vérification Go avant Appliquer (le
// diagnostic a déjà filtré, mais la cible a pu changer).
func verifierReglesPilote(id string, c cibleReparation) error {
	if id != RepPiloteRedemarrer && id != RepPiloteReinstaller {
		return nil
	}
	if classeRefuseePilote(c.Classe) {
		return errRegleRefusee
	}
	if c.BuildWindows > 0 && c.BuildWindows < buildWindows2004 {
		return errRegleRefusee
	}
	// Sans fichier de pilote dans Windows, réinstaller laisserait
	// l'appareil sans pilote (carte réseau comprise). Classe USB :
	// retirer un contrôleur couperait clavier et souris.
	if id == RepPiloteReinstaller && (!c.PilotePresent || strings.EqualFold(c.Classe, "USB")) {
		return errRegleRefusee
	}
	if c.InstanceID == "" {
		return errRegleRefusee
	}
	return nil
}

// construireCommandes : commandes exactes d'une réparation (ou de son
// annulation). Aucune valeur de la cible hors base64 dans les scripts.
func construireCommandes(id string, c cibleReparation, annuler bool) ([]Commande, error) {
	g, ok := genresReparations[id]
	if !ok {
		return nil, errReparationInconnue
	}
	if annuler && !g.annulable {
		return nil, errNonAnnulable
	}
	if err := validerCible(c); err != nil {
		return nil, err
	}
	if !annuler {
		if err := verifierReglesPilote(id, c); err != nil {
			return nil, err
		}
	}

	switch id {
	case RepWifiRadio:
		etat := "on"
		if annuler {
			etat = "off"
		}
		return []Commande{{Genre: "pcpy", Args: []string{"wifi", etat}, Delai: g.delai}}, nil
	case RepSonMuetVolume:
		if annuler {
			volume := 30
			if c.VolumeConnu {
				volume = c.VolumeAvant
			}
			cmds := []Commande{{Genre: "pcpy", Args: []string{"son", "volume", itoa(volume)}, Delai: g.delai}}
			if c.MuetAvant {
				cmds = append(cmds, Commande{Genre: "pcpy", Args: []string{"son", "muet", "on"}, Delai: g.delai})
			}
			return cmds, nil
		}
		return []Commande{
			{Genre: "pcpy", Args: []string{"son", "muet", "off"}, Delai: g.delai},
			{Genre: "pcpy", Args: []string{"son", "volume", "30"}, Delai: g.delai},
		}, nil
	case RepWifiViderDNS:
		// Programme résolu par l'exécuteur dans le dossier système.
		return []Commande{{Genre: "fixe", Programme: "ipconfig.exe",
			Args: []string{"/flushdns"}, Delai: g.delai}}, nil
	}

	corps, err := corpsScript(id, annuler)
	if err != nil {
		return nil, err
	}
	if annuler && id == RepImprimanteDefaut {
		if c.AncienneDefaut == "" {
			return nil, errNonAnnulable
		}
		c.Nom = c.AncienneDefaut
	}
	script, err := scriptPS(corps, c)
	if err != nil {
		return nil, err
	}
	return []Commande{{Genre: g.genre, Script: script, Delai: g.delai}}, nil
}

func itoa(n int) string {
	if n == 0 {
		return "0"
	}
	neg := n < 0
	if neg {
		n = -n
	}
	var b []byte
	for n > 0 {
		b = append([]byte{byte('0' + n%10)}, b...)
		n /= 10
	}
	if neg {
		b = append([]byte{'-'}, b...)
	}
	return string(b)
}

// corpsScript : corps constant par réparation. La cible n'y entre
// que par $c (décodée du base64 dans le prologue).
func corpsScript(id string, annuler bool) (string, error) {
	switch id {
	case RepWifiService:
		if annuler {
			return `Stop-Service -Name 'WlanSvc' -Force
if (-not (AttendreService 'WlanSvc' 'Stopped' 20)) { exit 12 }`, nil
		}
		return `Start-Service -Name 'WlanSvc'
if (-not (AttendreService 'WlanSvc' 'Running' 20)) { exit 12 }`, nil
	case RepWifiActiverCarte:
		if annuler {
			return `if ([string]::IsNullOrWhiteSpace([string]$c.instanceId)) { exit 10 }
Disable-PnpDevice -InstanceId ([string]$c.instanceId) -Confirm:$false
$fin = [DateTime]::UtcNow.AddSeconds(15)
while ([DateTime]::UtcNow -lt $fin) {
  $d = Get-PnpDevice -InstanceId ([string]$c.instanceId) -ErrorAction SilentlyContinue
  if ($null -ne $d -and [int]$d.Problem -eq 22) { exit 0 }
  Start-Sleep -Milliseconds 400
}
exit 20`, nil
		}
		return `if ([string]::IsNullOrWhiteSpace([string]$c.instanceId)) { exit 10 }
Enable-PnpDevice -InstanceId ([string]$c.instanceId) -Confirm:$false
$fin = [DateTime]::UtcNow.AddSeconds(15)
while ([DateTime]::UtcNow -lt $fin) {
  $d = Get-PnpDevice -InstanceId ([string]$c.instanceId) -ErrorAction SilentlyContinue
  if ($null -eq $d) { exit 10 }
  if (-not ([string]$d.Status -eq 'Error' -and [int]$d.Problem -eq 22)) { break }
  Start-Sleep -Milliseconds 400
}`, nil
	case RepWifiRedemarrerCarte:
		return `if ([string]::IsNullOrWhiteSpace([string]$c.nom)) { exit 10 }
$carte = Get-NetAdapter -Physical | Where-Object { $_.Name -eq [string]$c.nom } | Select-Object -First 1
if ($null -eq $carte) { exit 10 }
$carte | Restart-NetAdapter -Confirm:$false
$fin = [DateTime]::UtcNow.AddSeconds(25)
while ([DateTime]::UtcNow -lt $fin) {
  $a = Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Where-Object { $_.Name -eq [string]$c.nom } | Select-Object -First 1
  if ($null -eq $a) { exit 10 }
  if ([string]$a.Status -ne 'Disabled') { break }
  Start-Sleep -Milliseconds 400
}`, nil
	case RepImprimanteSpooler:
		return `$s = Get-Service -Name 'Spooler' -ErrorAction SilentlyContinue
if ($null -eq $s) { exit 10 }
if ([string]$s.Status -eq 'Running') { Restart-Service -Name 'Spooler' -Force }
else { Start-Service -Name 'Spooler' }
if (-not (AttendreService 'Spooler' 'Running' 25)) { exit 12 }`, nil
	case RepImprimanteSupprTravail:
		return `if ([string]::IsNullOrWhiteSpace([string]$c.nom) -or [int]$c.travailId -le 0) { exit 10 }
Remove-PrintJob -PrinterName ([string]$c.nom) -ID ([int]$c.travailId)`, nil
	case RepImprimanteViderFile:
		// Vider la file = arrêter le spooler, effacer les fichiers de
		// la file (chemin fixe du système, ce n'est pas un fichier de
		// script ni de résultat), redémarrer le spooler. Le service est
		// toujours relancé, même si l'arrêt a pris trop de temps.
		return `Stop-Service -Name 'Spooler' -Force
if (-not (AttendreService 'Spooler' 'Stopped' 20)) {
  Start-Service -Name 'Spooler' -ErrorAction SilentlyContinue
  exit 12
}
$dossier = Join-Path ([Environment]::GetFolderPath('System')) 'spool\PRINTERS'
if (Test-Path -LiteralPath $dossier) {
  Get-ChildItem -LiteralPath $dossier -File -ErrorAction SilentlyContinue |
    Remove-Item -Force -ErrorAction SilentlyContinue
}
Start-Service -Name 'Spooler'
if (-not (AttendreService 'Spooler' 'Running' 25)) { exit 12 }`, nil
	case RepImprimanteReprendre:
		if annuler {
			return `$imp = Get-CimInstance Win32_Printer | Where-Object { $_.Name -eq [string]$c.nom } | Select-Object -First 1
if ($null -eq $imp) { exit 10 }
if ([string]$c.etatAvant -eq 'hors-ligne') {
  Set-CimInstance -InputObject $imp -Property @{ WorkOffline = $true }
  $relu = Get-CimInstance Win32_Printer | Where-Object { $_.Name -eq [string]$c.nom } | Select-Object -First 1
  if (-not [bool]$relu.WorkOffline) { exit 20 }
} else {
  $r = Invoke-CimMethod -InputObject $imp -MethodName 'Pause'
  if ([int]$r.ReturnValue -eq 5) { exit 11 }
  if ([int]$r.ReturnValue -ne 0) { exit 20 }
  $relu = Get-CimInstance Win32_Printer | Where-Object { $_.Name -eq [string]$c.nom } | Select-Object -First 1
  if (([int]$relu.PrinterState -band 1) -eq 0) { exit 20 }
}`, nil
		}
		return `$imp = Get-CimInstance Win32_Printer | Where-Object { $_.Name -eq [string]$c.nom } | Select-Object -First 1
if ($null -eq $imp) { exit 10 }
if ([string]$c.etatAvant -eq 'hors-ligne') {
  Set-CimInstance -InputObject $imp -Property @{ WorkOffline = $false }
} else {
  $r = Invoke-CimMethod -InputObject $imp -MethodName 'Resume'
  if ([int]$r.ReturnValue -eq 5) { exit 11 }
  if ([int]$r.ReturnValue -ne 0) { exit 20 }
}`, nil
	case RepImprimanteDefaut:
		return `$imp = Get-CimInstance Win32_Printer | Where-Object { $_.Name -eq [string]$c.nom } | Select-Object -First 1
if ($null -eq $imp) { exit 10 }
$r = Invoke-CimMethod -InputObject $imp -MethodName 'SetDefaultPrinter'
if ($null -ne $r -and [int]$r.ReturnValue -ne 0) { exit 20 }
$relu = Get-CimInstance Win32_Printer | Where-Object { $_.Name -eq [string]$c.nom } | Select-Object -First 1
if (-not [bool]$relu.Default) { exit 20 }`, nil
	case RepSonServices:
		return `$s = Get-Service -Name 'Audiosrv' -ErrorAction SilentlyContinue
if ($null -eq $s) { exit 10 }
if ([string]$s.Status -eq 'Running') { Restart-Service -Name 'Audiosrv' -Force }
else { Start-Service -Name 'Audiosrv' }
if (-not (AttendreService 'AudioEndpointBuilder' 'Running' 25)) { exit 12 }
if (-not (AttendreService 'Audiosrv' 'Running' 25)) { exit 12 }`, nil
	case RepPiloteRedemarrer:
		return scriptPilote("/restart-device"), nil
	case RepPiloteReinstaller:
		return scriptPilote("/remove-device") + `
& $pnputil /scan-devices | Out-Null
if (@(0, 3010) -notcontains $LASTEXITCODE) { exit 20 }`, nil
	}
	return "", errReparationInconnue
}

// scriptPilote : point de restauration obligatoire prouvé par
// relecture AVANT pnputil. Un point de moins de 24 h suffit ; sinon
// Checkpoint-Computer puis relecture de la liste. Protection
// désactivée ou point absent : code 13, pnputil jamais lancé. On
// n'active jamais la protection et on ne touche jamais à
// SystemRestorePointCreationFrequency.
//
// 3010 = réussi, mais Windows veut un redémarrage : jamais un échec,
// sinon la recherche des appareils ne suivrait pas la suppression.
func scriptPilote(verbe string) string {
	return `$refusees = @('DiskDrive','Volume','VolumeSnapshot','SCSIAdapter','HDC','TapeDrive','FloppyDisk','System','Processor','Keyboard','Mouse','HIDClass','Monitor','Display','SecurityDevices','Biometric','SmartCardReader','SmartCard','Firmware','Computer')
if ([string]::IsNullOrWhiteSpace([string]$c.instanceId)) { exit 10 }
if ($refusees -contains [string]$c.classe) { exit 14 }
if ([Environment]::OSVersion.Version.Build -lt 19041) { exit 14 }
function PointRecentProuve {
  try { $points = @(Get-ComputerRestorePoint -ErrorAction Stop) } catch { return $false }
  $limite = [DateTime]::Now.AddHours(-24)
  foreach ($p in $points) {
    try {
      $d = [Management.ManagementDateTimeConverter]::ToDateTime([string]$p.CreationTime)
      if ($d -gt $limite) { return $true }
    } catch { }
  }
  return $false
}
if (-not (PointRecentProuve)) {
  try { Checkpoint-Computer -Description 'MarexGen Gardien' -RestorePointType 'MODIFY_SETTINGS' -ErrorAction Stop }
  catch { exit 13 }
  if (-not (PointRecentProuve)) { exit 13 }
}
$pnputil = Join-Path ([Environment]::GetFolderPath('System')) 'pnputil.exe'
& $pnputil ` + verbe + ` ([string]$c.instanceId) | Out-Null
if (@(0, 3010) -notcontains $LASTEXITCODE) { exit 20 }`
}
