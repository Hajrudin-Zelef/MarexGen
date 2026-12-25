package main

// Lot 16d : plans PC (arrêt, redémarrage, retour Wi-Fi/Bluetooth) tenus par
// MarexGen. Fichier fermé : seuls les retours radio en retard sont rattrapés
// au démarrage ; les arrêts/redémarrages restants sont annulés.

import (
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strings"

	"marexgen/win/pcplan"
)

func (a *App) demarrerPlansPC(stop <-chan struct{}) {
	notifier := func(titre, corps, args string) bool {
		if a.notifieur == nil {
			return false
		}
		if n, ok := a.notifieur.(interface {
			NotifierPlan(titre, corps, actionArgs string) bool
		}); ok {
			return n.NotifierPlan(titre, corps, args)
		}
		return false
	}
	executer := func(p pcplan.Plan) error {
		switch p.Type {
		case "arret":
			return cacherLancer("shutdown.exe", "/s", "/t", "0")
		case "redemarrage":
			return cacherLancer("shutdown.exe", "/r", "/t", "0")
		case "wifi_on", "bluetooth_on":
			genre := "wifi"
			if p.Type == "bluetooth_on" {
				genre = "bluetooth"
			}
			cmd := exec.Command("powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", scriptRadioPlan)
			cmd.Env = append(os.Environ(), "PC_RADIO_PLAN="+genre)
			cmd.SysProcAttr = sysProcHide()
			sortie, err := cmd.Output()
			return lireEtatRadio(sortie, err)
		}
		return nil
	}
	s := pcplan.Nouveau(filepath.Join(a.dossierApp), notifier, executer)
	a.actionBulle = func(args string) bool {
		if strings.HasPrefix(args, "pc-annuler:") {
			annule := s.Annuler(strings.TrimPrefix(args, "pc-annuler:"))
			if annule && a.notifieur != nil {
				a.notifieur.Notifier("MarexGen", "Arrêt annulé")
			}
			return annule
		}
		return false
	}
	s.Demarrer(stop)
}

func cacherLancer(nom string, args ...string) error {
	cmd := exec.Command(nom, args...)
	cmd.SysProcAttr = sysProcHide()
	return cmd.Start()
}

// lireEtatRadio : succès seulement si Windows a relu l'état « On ».
func lireEtatRadio(sortie []byte, err error) error {
	if err != nil {
		return err
	}
	if strings.TrimSpace(string(sortie)) != "On" {
		return errors.New("état radio non relu : " + strings.TrimSpace(string(sortie)))
	}
	return nil
}

const scriptRadioPlan = "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); " +
	"$OutputEncoding = [Console]::OutputEncoding; $ErrorActionPreference = 'Stop'; " + `
$genre = $env:PC_RADIO_PLAN
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType=WindowsRuntime]
$null = [Windows.Devices.Radios.RadioKind, Windows.System.Devices, ContentType=WindowsRuntime]
$null = [Windows.Devices.Radios.RadioState, Windows.System.Devices, ContentType=WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation` + "`" + `1' })[0]
function Attendre($op) { $t = $asTask.MakeGenericMethod($op.GetType().GenericTypeArguments[0]).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; return $t.Result }
$null = Attendre ([Windows.Devices.Radios.Radio]::RequestAccessAsync())
$radios = Attendre ([Windows.Devices.Radios.Radio]::GetRadiosAsync())
$cible = $null
foreach ($r in $radios) {
  $k = if ($genre -eq 'bluetooth') { [Windows.Devices.Radios.RadioKind]::Bluetooth } else { [Windows.Devices.Radios.RadioKind]::WiFi }
  if ($r.Kind -eq $k) { $cible = $r; break }
}
if ($null -eq $cible) { throw 'radio absente' }
$null = Attendre ($cible.SetStateAsync([Windows.Devices.Radios.RadioState]::On))
[Console]::Out.Write([string]$cible.State)
`
