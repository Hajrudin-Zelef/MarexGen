//go:build !windows

package main

// Hors Windows (dev/CI) : pas de DPAPI, fichier en 0600 (voir nws.go).
func chiffrerDPAPI(clair []byte) ([]byte, error)     { return clair, nil }
func dechiffrerDPAPI(chiffre []byte) ([]byte, error) { return chiffre, nil }
