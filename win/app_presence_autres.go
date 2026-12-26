//go:build !windows

package main

// Hors Windows : sondes de présence illisibles — le moteur se tait
// (état impossible à lire = rien), comme le Gardien sans lecteur.

import (
	"errors"
	"time"
)

var errSondePresenceAbsente = errors.New("sonde de présence absente hors Windows")

func microOuCameraUtilises() (bool, error) { return false, errSondePresenceAbsente }

func processusPremierPlan() (string, error) { return "", errSondePresenceAbsente }

func dureeInactivite() (time.Duration, error) { return 0, errSondePresenceAbsente }
