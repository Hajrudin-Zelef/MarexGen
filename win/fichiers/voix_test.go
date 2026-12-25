package fichiers

import "testing"

func TestContientCarteVoix(t *testing.T) {
	for _, texte := range []string{
		`Voici. :::carte {"type":"voix"} :::`,
		`:::carte {"type":"voix","inconnu":1,"extra":{"a":true}} :::`,
		":::carte {\"type\": \"voix\"} :::",
	} {
		if !ContientCarteVoix(texte) {
			t.Fatalf("ContientCarteVoix(%q) = false", texte)
		}
	}
	for _, texte := range []string{
		"bonjour",
		`:::carte {"type":"fiche","titre":"x"} :::`,
		`:::carte {"type":"fichier","chemin":"C:\\a.txt"} :::`,
	} {
		if ContientCarteVoix(texte) {
			t.Fatalf("ContientCarteVoix(%q) = true", texte)
		}
	}
}
