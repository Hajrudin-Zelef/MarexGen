//go:build windows

package main

import "golang.org/x/sys/windows/registry"

// machineGuid : lecture sans droits administrateur de
// HKLM\SOFTWARE\Microsoft\Cryptography\MachineGuid. La valeur n'est
// jamais affichée ni envoyée : seul son haché (numéro du PC) sort.
func machineGuid() (string, error) {
	cle, err := registry.OpenKey(registry.LOCAL_MACHINE,
		`SOFTWARE\Microsoft\Cryptography`, registry.QUERY_VALUE)
	if err != nil {
		return "", err
	}
	defer cle.Close()
	guid, _, err := cle.GetStringValue("MachineGuid")
	return guid, err
}
