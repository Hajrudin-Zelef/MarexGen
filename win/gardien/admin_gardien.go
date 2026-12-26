package gardien

// Droits administrateur (section 6 du brief) : MarexGen ne tourne
// jamais en administrateur. Seule la réparation demande les droits,
// au clic, par ShellExecuteExW avec le verbe « runas »
// (admin_windows_gardien.go ; hors Windows : refus propre).
//
// - PowerShell par son chemin complet dans le dossier système rendu
//   par Windows, jamais par le PATH.
// - ShellExecuteEx peut limiter la ligne de commande à environ 2 048
//   caractères : les scripts sont bien plus longs. La ligne porte donc
//   une courte amorce constante avec l'empreinte SHA-256 du script ;
//   l'amorce lit le script UNE fois en mémoire, vérifie l'empreinte,
//   puis exécute ce qu'elle a lu. Un fichier remplacé entre-temps ne
//   s'exécute jamais (code 15).
// - Cible validée en Go, encodée JSON puis base64, insérée comme
//   texte base64 seulement : aucune valeur brute dans le script.
// - Le script élevé n'écrit aucun fichier (la seule exception est la
//   réparation elle-même : vider le dossier de la file d'impression,
//   chemin fixe du système) ; il rend un code de sortie de la liste
//   fermée ci-dessous. Rien dans HKCU.
// - Refus de la fenêtre Windows (1223) : « Refusé, rien n'a changé ».
// - Limite de temps dans le script (boucles d'attente bornées) et
//   dans l'attente côté Go ; handles fermés côté Windows.

import (
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"time"
	"unicode/utf16"
)

// Codes de sortie des scripts de réparation (liste fermée).
const (
	codeOK           = 0
	codeCibleAbsente = 10 // cible introuvable au moment d'agir
	codeAccesRefuse  = 11 // Windows a refusé (droits)
	codeDelaiScript  = 12 // limite de temps interne au script
	codePointRestaur = 13 // point de restauration non prouvé
	codeRegleRefusee = 14 // classe refusée / version Windows trop ancienne
	codeEmpreinte    = 15 // script modifié entre-temps : rien exécuté
	codeEchec        = 20 // autre échec du script
)

// errRefusUAC : l'utilisateur a refusé la fenêtre Windows (1223).
var errRefusUAC = errors.New("refus de la fenêtre Windows (1223)")

// errIndisponible : réparation impossible sur ce système (hors
// Windows, PowerShell introuvable…), dite proprement.
var errIndisponible = errors.New("indisponible sur ce système")

// Commande : une commande de réparation construite par Go, jamais
// par l'écran. Genre : « admin » (runas), « direct » (PowerShell
// sans droits), « fixe » (programme + arguments constants), « pcpy »
// (exception pont admise : radio et son par pc.py).
type Commande struct {
	Genre     string
	Programme string   // chemin complet quand il est connu d'avance
	Args      []string // arguments exacts (fixe / pcpy)
	Script    string   // script PowerShell décodé (admin / direct)
	Delai     time.Duration
}

// ArgumentsEncoded : arguments exacts passés à PowerShell.
func (c Commande) ArgumentsEncoded() []string {
	return []string{
		"-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
		"-EncodedCommand", EncoderCommandePS(c.Script),
	}
}

// ligneAdminMax : marge sous la limite de ShellExecuteEx (2 048).
const ligneAdminMax = 2000

// amorceAdmin : script court passé sur la ligne de commande élevée.
// chemin entre en base64 seulement, empreinte est de l'hexadécimal.
func amorceAdmin(chemin, empreinte string) string {
	return "$b=[IO.File]::ReadAllBytes([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('" +
		base64.StdEncoding.EncodeToString([]byte(chemin)) + "')))\n" +
		"$h=[BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($b)).Replace('-','')\n" +
		"if($h -ne '" + empreinte + "'){exit 15}\n" +
		"&([scriptblock]::Create([Text.Encoding]::UTF8.GetString($b)))"
}

// preparerAdmin : écrit le script pour l'amorce et rend les arguments
// exacts de la commande élevée. nettoyer efface toujours le fichier.
func preparerAdmin(script string) (arguments string, nettoyer func(), err error) {
	dossier, err := os.MkdirTemp("", "marexgen-")
	if err != nil {
		return "", func() {}, errIndisponible
	}
	nettoyer = func() { _ = os.RemoveAll(dossier) }
	chemin := filepath.Join(dossier, "r.txt")
	if err := os.WriteFile(chemin, []byte(script), 0o600); err != nil {
		nettoyer()
		return "", func() {}, errIndisponible
	}
	somme := sha256.Sum256([]byte(script))
	arguments = strings.Join(Commande{Script: amorceAdmin(chemin, hex.EncodeToString(somme[:]))}.ArgumentsEncoded(), " ")
	if len(arguments) > ligneAdminMax {
		nettoyer()
		return "", func() {}, errIndisponible
	}
	return arguments, nettoyer, nil
}

// EncoderCommandePS : -EncodedCommand attend du base64 d'UTF-16LE.
func EncoderCommandePS(script string) string {
	points := utf16.Encode([]rune(script))
	brut := make([]byte, 0, len(points)*2)
	for _, p := range points {
		brut = append(brut, byte(p), byte(p>>8))
	}
	return base64.StdEncoding.EncodeToString(brut)
}

// DecoderCommandePS : inverse, pour les tests (script décodé depuis
// -EncodedCommand).
func DecoderCommandePS(code string) (string, error) {
	brut, err := base64.StdEncoding.DecodeString(code)
	if err != nil {
		return "", err
	}
	points := make([]uint16, 0, len(brut)/2)
	for i := 0; i+1 < len(brut); i += 2 {
		points = append(points, uint16(brut[i])|uint16(brut[i+1])<<8)
	}
	return string(utf16.Decode(points)), nil
}

// ResultatExec : ce que l'exécuteur rend. Le code de retour seul ne
// prouve jamais « réparé » : le moteur relit l'état réel.
type ResultatExec struct {
	Code         int
	RefusUAC     bool
	DelaiDepasse bool
	Sortie       string // bornée, jamais montrée telle quelle
}

// Executeur : lance une Commande. Injectable partout : aucun vrai
// lancement en test.
type Executeur func(ctx context.Context, cmd Commande) (ResultatExec, error)

// cibleReparation : la cible retrouvée par Go dans son dernier
// diagnostic (jamais envoyée par l'écran). Sérialisée en JSON puis
// base64 dans les scripts ; persistée dans ancien-etat.json pour
// Annuler. Aucune donnée personnelle (pas de SSID/IP/MAC/titre de
// document/chemin personnel).
type cibleReparation struct {
	InstanceID     string `json:"instanceId,omitempty"`     // appareil / carte
	Nom            string `json:"nom,omitempty"`            // imprimante / carte
	TravailID      int    `json:"travailId,omitempty"`      // travail d'impression
	Classe         string `json:"classe,omitempty"`         // classe PnP (pilote)
	CodeErreur     int    `json:"codeErreur,omitempty"`     // ConfigManagerErrorCode
	AncienneDefaut string `json:"ancienneDefaut,omitempty"` // imprimante par défaut avant
	EtatAvant      string `json:"etatAvant,omitempty"`      // imprimante : « pause » ou « hors-ligne »
	VolumeAvant    int    `json:"volumeAvant,omitempty"`
	MuetAvant      bool   `json:"muetAvant,omitempty"`
	VolumeConnu    bool   `json:"volumeConnu,omitempty"`
	PilotePresent  bool   `json:"pilotePresent,omitempty"` // fichier de pilote dans Windows
	BuildWindows   int    `json:"buildWindows,omitempty"`  // 19041 = version 2004
}

// validerCible : bornes simples avant encodage. Une cible piégée
// (guillemets, $(), ;, retour à la ligne, accents) reste une donnée
// base64 ; on refuse seulement l'absurde (trop long, NUL).
func validerCible(c cibleReparation) error {
	for _, s := range []string{c.InstanceID, c.Nom, c.Classe, c.AncienneDefaut, c.EtatAvant} {
		if len([]rune(s)) > 512 || strings.ContainsRune(s, 0) {
			return errors.New("cible invalide")
		}
	}
	if c.TravailID < 0 || c.VolumeAvant < 0 || c.VolumeAvant > 100 {
		return errors.New("cible invalide")
	}
	return nil
}

const marqueurCible = "@@CIBLE@@"

// scriptAvecCible : insère la cible en base64 (JSON) dans le script
// constant. Le base64 ne contient que [A-Za-z0-9+/=] : rien de la
// cible ne peut sortir de la chaîne.
func scriptAvecCible(modele string, c cibleReparation) (string, error) {
	if err := validerCible(c); err != nil {
		return "", err
	}
	brut, err := json.Marshal(c)
	if err != nil {
		return "", err
	}
	code := base64.StdEncoding.EncodeToString(brut)
	if !strings.Contains(modele, marqueurCible) {
		return modele, nil
	}
	return strings.Replace(modele, marqueurCible, code, 1), nil
}

// prologuePS : début commun des scripts. Décode la cible, borne les
// attentes, mappe les exceptions sur la liste fermée de codes.
// Aucun fichier écrit, rien dans HKCU.
const prologuePS = `$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$c = $null
try { $c = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('@@CIBLE@@')) | ConvertFrom-Json } catch { exit 10 }
function AttendreService($nom, $etat, $secondes) {
  $fin = [DateTime]::UtcNow.AddSeconds($secondes)
  while ([DateTime]::UtcNow -lt $fin) {
    $s = Get-Service -Name $nom -ErrorAction SilentlyContinue
    if ($null -eq $s) { return $false }
    if ([string]$s.Status -eq $etat) { return $true }
    Start-Sleep -Milliseconds 400
  }
  return $false
}
try {
`

const epiloguePS = `
} catch {
  if ([string]$_.CategoryInfo.Category -eq 'PermissionDenied') { exit 11 }
  $x = $_.Exception
  while ($null -ne $x) {
    if ($x -is [System.UnauthorizedAccessException] -or $x.HResult -eq -2147024891) { exit 11 }
    if (@('5', 'AccessDenied') -contains [string]$x.NativeErrorCode) { exit 11 }
    $x = $x.InnerException
  }
  exit 20
}
exit 0
`

func scriptPS(corps string, c cibleReparation) (string, error) {
	return scriptAvecCible(prologuePS+corps+epiloguePS, c)
}
