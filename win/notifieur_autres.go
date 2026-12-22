//go:build !windows

package main

// Hors Windows : pas de bulles (dev/CI).

type notifieurVide struct{}

func nouveauNotifieur() Notifieur { return notifieurVide{} }

func (notifieurVide) Notifier(titre, corps string) {}

func poserClicBulle(afficher func()) {}
