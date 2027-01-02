package main

import "testing"

func TestSortieSuivieRelaieParLigne(t *testing.T) {
	var vues []any
	s := sortieSuivie{relais: func(l map[string]any) { vues = append(vues, l["suivi"]) }}
	for _, morceau := range []string{`{"suivi":"1","eta`, "pe\":{}}\n{\"suivi\":\"2\"}\n", "pas du json\n", `{"offres":[]}`} {
		if n, err := s.Write([]byte(morceau)); n != len(morceau) || err != nil {
			t.Fatalf("écriture : %d, %v", n, err)
		}
	}
	if len(vues) != 2 || vues[0] != "1" || vues[1] != "2" {
		t.Fatalf("lignes relayées : %v", vues)
	}
	if fin := s.String(); fin[len(fin)-13:] != `{"offres":[]}` {
		t.Fatalf("résultat perdu : %q", fin)
	}
}
