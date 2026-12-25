package main

import (
	"errors"
	"strings"
	"testing"
)

func TestLireEtatRadioRelu(t *testing.T) {
	if err := lireEtatRadio([]byte("On\r\n"), nil); err != nil {
		t.Fatalf("état On relu accepté : %v", err)
	}
	if err := lireEtatRadio([]byte("Off"), nil); err == nil {
		t.Fatal("état Off ne doit pas être un succès")
	}
	if err := lireEtatRadio([]byte("On"), errors.New("refus")); err == nil {
		t.Fatal("erreur de commande ignorée")
	}
}

func TestScriptRadioPlanPrefixeUtf8EtRelitEtat(t *testing.T) {
	if !strings.HasPrefix(scriptRadioPlan, "[Console]::OutputEncoding") {
		t.Fatal("script radio sans préfixe UTF-8")
	}
	if !strings.Contains(scriptRadioPlan, "SetStateAsync") || !strings.Contains(scriptRadioPlan, "$cible.State") {
		t.Fatal("script radio doit mettre On puis relire l'état")
	}
}
