package navigateur

import (
	"context"
	"time"
)

// Evenement : état envoyé au frontend par l'app (pont:navigateur_direct).
// L'image est une data URL JPEG en mémoire uniquement — jamais journalisée,
// jamais dans une session ni envoyée au modèle.
type Evenement struct {
	Etat    string `json:"etat"` // actif | pause | fin
	Titre   string `json:"titre,omitempty"`
	Domaine string `json:"domaine,omitempty"`
	Image   string `json:"image,omitempty"`
	Message string `json:"message,omitempty"`
}

// Executeur : lance une commande browse (injectable pour les tests).
type Executeur interface {
	Executer(ctx context.Context, args ...string) (string, error)
}

// Options : réglages du gestionnaire de navigateur direct (délais injectables).
type Options struct {
	Executeur        Executeur
	Disponible       func() bool
	Actif            func() bool
	DossierTemp      string
	Emettre          func(Evenement)
	Journal          func(string)
	Maintenant       func() time.Time
	UUID             func() string
	SupprimerFichier func(string) error

	DelaiCommande        time.Duration // délai max par commande browse
	IntervalleVerif      time.Duration // vérification des onglets (2 s)
	IntervalleLecture    time.Duration // lecture du fichier partiel
	IntervalleScreenshot time.Duration // pause minimale entre deux screenshots
	IntervalleMinImage   time.Duration // 5 images/s au plus
	DelaiSansImage       time.Duration // bascule repli si aucune image (3 s)
	DureeRotation        time.Duration // nouveau fichier (60 s)
	DelaiDemarrage       time.Duration // délai max de `recording start` (10 s)
	DelaiImageFigee      time.Duration // vidéo muette : enregistrement relancé (15 s)
	DelaiRetourVideo     time.Duration // en secours : nouvel essai de la vidéo (10 s)
}
