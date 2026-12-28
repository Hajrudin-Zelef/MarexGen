//go:build !windows

package main

// Hors Windows : pas de bulles (dev/CI).

type notifieurVide struct{}

func nouveauNotifieur() Notifieur { return notifieurVide{} }

func (notifieurVide) Notifier(titre, corps string) {}

func (notifieurVide) NotifierCible(titre, corps, cible string) {}

func (notifieurVide) NotifierPlan(titre, corps, actionArgs string) bool { return false }

// NotifierAlerte (lot 18-4 A) : hors Windows, pas de bulle.
func (notifieurVide) NotifierAlerte(titre, corps, alerteID string) {}

func poserClicBulle(afficher func(args, saisie string)) {}

// NotifierSilencieux (lot 16C) : hors Windows, pas de bulle — faux,
// le message de présence n'est pas marqué vu.
func (notifieurVide) NotifierSilencieux(titre, corps, cible string) bool { return false }
