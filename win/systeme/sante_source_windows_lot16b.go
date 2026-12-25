//go:build windows

package systeme

// Lot 16B : source Windows Réseau (WLAN API + mesures PowerShell),
// Imprimantes (test TCP 9100 sur les seules imprimantes réseau, 2 s,
// aucune donnée envoyée) et Appareils.

import (
	"context"
	"encoding/json"
	"errors"
	"net"
	"strconv"
	"strings"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
)

// ptrDepuisUintptr convertit un pointeur rendu par wlanapi (uintptr) sans
// conversion directe uintptr → unsafe.Pointer (vet unsafeptr).
func ptrDepuisUintptr(p uintptr) unsafe.Pointer {
	return *(*unsafe.Pointer)(unsafe.Pointer(&p))
}

type reseauWindowsSortie struct {
	BoxMs         *float64          `json:"boxMs"`
	BoxMaxMs      *float64          `json:"boxMaxMs"`
	InternetMs    *float64          `json:"internetMs"`
	InternetMaxMs *float64          `json:"internetMaxMs"`
	DnsOk         bool              `json:"dnsOk"`
	DnsMs         *float64          `json:"dnsMs"`
	HttpsOk       bool              `json:"httpsOk"`
	PingBloque    bool              `json:"pingBloque"`
	Deconnexions  []string          `json:"deconnexions"`
	Veilles       []string          `json:"veilles"`
	Cable         *carteReseauBrute `json:"cable"`
}

type reseauWindowsEnvoi struct {
	Cartes              []carteReseauBrute `json:"cartes"`
	LocalisationRefusee bool               `json:"localisationRefusee"`
	BoxMs               *float64           `json:"boxMs"`
	BoxMaxMs            *float64           `json:"boxMaxMs"`
	InternetMs          *float64           `json:"internetMs"`
	InternetMaxMs       *float64           `json:"internetMaxMs"`
	DnsOk               bool               `json:"dnsOk"`
	DnsMs               *float64           `json:"dnsMs"`
	HttpsOk             bool               `json:"httpsOk"`
	PingBloque          bool               `json:"pingBloque"`
	Deconnexions        []string           `json:"deconnexions"`
	Veilles             []string           `json:"veilles"`
}

func (sourceWindows) Reseau(ctx context.Context) ([]byte, error) {
	brut, err := executerPowerShell(ctx, scriptReseauLot16b)
	if err != nil {
		return nil, err
	}
	var mesures reseauWindowsSortie
	if err := json.Unmarshal(brut, &mesures); err != nil {
		return nil, errors.New("réponse réseau illisible")
	}
	cartes, refusee := lireWlanWindows()
	if mesures.Cable != nil && mesures.Cable.Connecte == nil {
		vrai := true
		mesures.Cable.Connecte = &vrai
	}
	var liste []carteReseauBrute
	if len(cartes) > 0 {
		liste = append(liste, cartes...)
	}
	if mesures.Cable != nil && mesures.Cable.Connecte != nil && *mesures.Cable.Connecte {
		liste = append(liste, *mesures.Cable)
	}
	envoi := reseauWindowsEnvoi{
		Cartes: liste, LocalisationRefusee: refusee,
		BoxMs: mesures.BoxMs, BoxMaxMs: mesures.BoxMaxMs,
		InternetMs: mesures.InternetMs, InternetMaxMs: mesures.InternetMaxMs,
		DnsOk: mesures.DnsOk, DnsMs: mesures.DnsMs, HttpsOk: mesures.HttpsOk,
		PingBloque: mesures.PingBloque, Deconnexions: mesures.Deconnexions,
		Veilles: mesures.Veilles,
	}
	return json.Marshal(envoi)
}

// Imprimantes : le port sert au test 9100 puis il est effacé avant de
// rendre la sortie au parseur (aucune adresse conservée).
func (sourceWindows) Imprimantes(ctx context.Context) ([]byte, error) {
	brut, err := executerPowerShell(ctx, scriptImprimantesLot16b)
	if err != nil {
		return nil, err
	}
	var sortie struct {
		Service struct {
			Nom  string `json:"nom"`
			Etat string `json:"etat"`
		} `json:"service"`
		Imprimantes   []imprimanteBrute `json:"imprimantes"`
		Travaux       []travailBrut     `json:"travaux"`
		Erreur        bool              `json:"erreur"`
		TravauxErreur bool              `json:"travauxErreur"`
	}
	if err := json.Unmarshal(brut, &sortie); err != nil {
		return nil, errors.New("réponse imprimantes illisible")
	}
	for i := range sortie.Imprimantes {
		p := &sortie.Imprimantes[i]
		port := strings.TrimSpace(p.Port)
		hote := strings.TrimSpace(p.Hote)
		portNum := p.PortNum
		if estImprimanteVirtuelle(*p) {
			p.Reseau = false
			p.PortTeste = false
			p.PortRepond = nil
		} else if hote != "" {
			// Adresse et port viennent de Win32_TCPIPPrinterPort
			// (PortName n'est pas toujours « IP_... »).
			p.Reseau = true
			p.PortTeste = true
			repond := testPortImprimante(hote, portNum)
			p.PortRepond = &repond
		} else {
			p.Reseau = false
			p.PortTeste = false
			p.PortRepond = nil
		}
		// Ni le port, ni l'adresse, ni le numéro ne sortent vers le parseur.
		p.Port = ""
		p.Hote = ""
		p.PortNum = 0
		_ = port
	}
	// Les travaux sont transmis au parseur par leur nom brut (pour retirer
	// le « , 12 » final) ; aucun titre de document n'est lu ni transmis.
	for i := range sortie.Travaux {
		sortie.Travaux[i].Nom = propre(sortie.Travaux[i].Nom)
		sortie.Travaux[i].Soumis = propre(sortie.Travaux[i].Soumis)
	}
	return json.Marshal(sortie)
}

func testPortImprimante(hote string, port int) bool {
	if port <= 0 {
		port = 9100
	}
	if strings.TrimSpace(hote) == "" {
		return false
	}
	conn, err := net.DialTimeout("tcp", net.JoinHostPort(hote, strconv.Itoa(port)), 2*time.Second)
	if err != nil {
		return false
	}
	_ = conn.Close() // aucun octet envoyé
	return true
}

func (sourceWindows) Appareils(ctx context.Context) ([]byte, error) {
	return executerPowerShell(ctx, scriptAppareilsLot16b)
}

var (
	wlanapi                = windows.NewLazySystemDLL("wlanapi.dll")
	procWlanOpenHandle     = wlanapi.NewProc("WlanOpenHandle")
	procWlanCloseHandle    = wlanapi.NewProc("WlanCloseHandle")
	procWlanEnumInterfaces = wlanapi.NewProc("WlanEnumInterfaces")
	procWlanQueryInterface = wlanapi.NewProc("WlanQueryInterface")
	procWlanFreeMemory     = wlanapi.NewProc("WlanFreeMemory")
)

type wlanInterfaceInfo struct {
	InterfaceGUID windows.GUID
	Description   [256]uint16
	State         uint32
}

type wlanInterfaceInfoList struct {
	NumberOfItems uint32
	Index         uint32
	InterfaceInfo [1]wlanInterfaceInfo
}

type wlanSsid struct {
	Length uint32
	Ssid   [32]byte
}

type wlanAssociationAttributes struct {
	Dot11Ssid         wlanSsid
	Dot11BssType      uint32
	Dot11Bssid        [6]byte
	Dot11PhyType      uint32
	Dot11PhyIndex     uint32
	WlanSignalQuality uint32
	RxRate            uint32
	TxRate            uint32
}

type wlanSecurityAttributes struct {
	SecurityEnabled      uint32
	OneXEnabled          uint32
	Dot11AuthAlgorithm   uint32
	Dot11CipherAlgorithm uint32
}

type wlanConnectionAttributes struct {
	IsState               uint32
	WlanConnectionMode    uint32
	ProfileName           [256]uint16
	AssociationAttributes wlanAssociationAttributes
	SecurityAttributes    wlanSecurityAttributes
}

// lireWlanWindows lit la carte Wi-Fi active par wlanapi.dll (jamais netsh,
// dont le texte dépend de la langue). Le SSID, le BSSID/MAC et l'adresse IP
// ne sont jamais recopiés dans la structure rendue. Accès refusé
// (localisation coupée) = deuxième valeur vraie.
func lireWlanWindows() ([]carteReseauBrute, bool) {
	var versionNego uint32
	var handle windows.Handle
	r, _, _ := procWlanOpenHandle.Call(2, 0, uintptr(unsafe.Pointer(&versionNego)), uintptr(unsafe.Pointer(&handle)))
	if r != 0 {
		return nil, r == 5 // ERROR_ACCESS_DENIED = localisation refusée
	}
	_ = procWlanCloseHandle.Find()
	defer procWlanCloseHandle.Call(uintptr(handle), 0)

	var listePtr uintptr
	r, _, _ = procWlanEnumInterfaces.Call(uintptr(handle), 0, uintptr(unsafe.Pointer(&listePtr)))
	if r != 0 || listePtr == 0 {
		return nil, r == 5
	}
	defer procWlanFreeMemory.Call(listePtr)
	base := ptrDepuisUintptr(listePtr)
	liste := (*wlanInterfaceInfoList)(base)
	if liste == nil || liste.NumberOfItems == 0 {
		return nil, false
	}
	tailleInfo := unsafe.Sizeof(wlanInterfaceInfo{})
	debutInfo := unsafe.Offsetof(wlanInterfaceInfoList{}.InterfaceInfo)
	var cartes []carteReseauBrute
	for i := uint32(0); i < liste.NumberOfItems; i++ {
		info := (*wlanInterfaceInfo)(unsafe.Add(base, debutInfo+uintptr(i)*tailleInfo))
		if info.State != 1 { // WLAN_INTERFACE_STATE_CONNECTED
			continue
		}
		// WlanQueryInterface : la taille (*uint32) vient AVANT l'adresse
		// des données (**void), puis le type, facultatif (0).
		var taille uint32
		var dataPtr uintptr
		const opcodeCurrentConnection = 7
		r, _, _ = procWlanQueryInterface.Call(uintptr(handle), uintptr(unsafe.Pointer(&info.InterfaceGUID)),
			opcodeCurrentConnection, 0, uintptr(unsafe.Pointer(&taille)), uintptr(unsafe.Pointer(&dataPtr)), 0)
		if r == 5 {
			// ERROR_ACCESS_DENIED : localisation refusée, à remonter.
			return nil, true
		}
		if r != 0 || dataPtr == 0 {
			continue
		}
		attrs := (*wlanConnectionAttributes)(ptrDepuisUintptr(dataPtr))
		carte := carteReseauBrute{Type: "wifi"}
		if attrs.AssociationAttributes.WlanSignalQuality <= 100 {
			q := int(attrs.AssociationAttributes.WlanSignalQuality)
			carte.SignalPourcent = &q
		}
		debit := int(attrs.AssociationAttributes.RxRate)
		if tx := int(attrs.AssociationAttributes.TxRate); tx > debit {
			debit = tx
		}
		if debit > 0 {
			// ulRxRate/ulTxRate sont en Kbit/s.
			debit = debit / 1000
			if debit > 0 {
				carte.DebitMbps = &debit
			}
		}
		procWlanFreeMemory.Call(dataPtr)
		var canal uint32
		var canalTaille uint32
		var canalPtr uintptr
		const opcodeChannel = 8
		r, _, _ = procWlanQueryInterface.Call(uintptr(handle), uintptr(unsafe.Pointer(&info.InterfaceGUID)),
			opcodeChannel, 0, uintptr(unsafe.Pointer(&canalTaille)), uintptr(unsafe.Pointer(&canalPtr)), 0)
		if r == 5 {
			return nil, true
		}
		if r == 0 && canalPtr != 0 {
			canal = *(*uint32)(ptrDepuisUintptr(canalPtr))
			procWlanFreeMemory.Call(canalPtr)
			c := int(canal)
			carte.Canal = &c
			if c > 0 && c <= 14 {
				carte.Bande = "2,4 GHz"
			} else if c > 14 {
				carte.Bande = "5 GHz"
			}
		}
		cartes = append(cartes, carte)
	}
	return cartes, false
}
