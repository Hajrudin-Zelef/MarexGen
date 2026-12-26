//go:build windows

package gardien

// Contrôle léger Windows, en Go pur, sans PowerShell : état des
// 4 services (gestionnaire de services) et présence d'une connexion
// (adaptateurs actifs avec une adresse). Aucun nom de réseau, aucune
// adresse, aucune MAC ne sont relevés ni gardés.

import (
	"unsafe"

	"golang.org/x/sys/windows"
)

func sondeLegerePlateforme() ReleveLeger {
	releve := ReleveLeger{
		Services:  map[string]EtatServiceLeger{},
		Connexion: connexionPresente(),
	}
	gestionnaire, err := windows.OpenSCManager(nil, nil,
		windows.SC_MANAGER_CONNECT)
	if err != nil {
		return releve
	}
	defer windows.CloseServiceHandle(gestionnaire)
	for nom := range servicesSurveilles {
		releve.Services[nom] = etatService(gestionnaire, nom)
	}
	return releve
}

func etatService(gestionnaire windows.Handle, nom string) EtatServiceLeger {
	nomUTF16, err := windows.UTF16PtrFromString(nom)
	if err != nil {
		return ServiceInconnu
	}
	service, err := windows.OpenService(gestionnaire, nomUTF16,
		windows.SERVICE_QUERY_STATUS)
	if err != nil {
		return ServiceInconnu
	}
	defer windows.CloseServiceHandle(service)
	var statut windows.SERVICE_STATUS_PROCESS
	var besoin uint32
	err = windows.QueryServiceStatusEx(service, windows.SC_STATUS_PROCESS_INFO,
		(*byte)(unsafe.Pointer(&statut)), uint32(unsafe.Sizeof(statut)), &besoin)
	if err != nil {
		return ServiceInconnu
	}
	switch statut.CurrentState {
	case windows.SERVICE_RUNNING:
		return ServiceEnCours
	case windows.SERVICE_STOPPED:
		return ServiceArrete
	}
	// Démarrage/arrêt en cours : ni panne confirmée ni tout va bien.
	return ServiceInconnu
}

// connexionPresente : une interface active avec une passerelle. Une
// adresse ne suffit pas : les cartes virtuelles (Hyper-V, VirtualBox,
// VMware) en ont toujours une et cacheraient toute coupure. On ne lit
// ni nom, ni adresse, ni MAC.
func connexionPresente() EtatConnexionLeger {
	const (
		afUnspec         = 0
		gaaSkipAnycast   = 0x0002
		gaaSkipMulticast = 0x0004
		gaaSkipDNSServer = 0x0008
		gaaPasserelles   = 0x0080
		ifTypeLoopback   = 24
		tailleInitiale   = 15 * 1024
	)
	taille := uint32(tailleInitiale)
	for essai := 0; essai < 3; essai++ {
		buf := make([]byte, taille)
		adaptateurs := (*windows.IpAdapterAddresses)(unsafe.Pointer(&buf[0]))
		err := windows.GetAdaptersAddresses(afUnspec,
			gaaSkipAnycast|gaaSkipMulticast|gaaSkipDNSServer|gaaPasserelles,
			0, adaptateurs, &taille)
		if err != nil {
			if taille > uint32(len(buf)) && essai < 2 {
				continue // tampon trop petit, taille rendue par Windows
			}
			return ConnexionInconnue
		}
		for a := adaptateurs; a != nil; a = a.Next {
			if a.IfType == ifTypeLoopback {
				continue
			}
			if a.OperStatus == windows.IfOperStatusUp && a.FirstGatewayAddress != nil {
				return ConnexionPresente
			}
		}
		return ConnexionAbsente
	}
	return ConnexionInconnue
}
