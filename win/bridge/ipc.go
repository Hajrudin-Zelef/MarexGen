package bridge

import (
	"bufio"
	"encoding/json"
	"errors"
	"time"
)

// tailleFileEvenements : taille du canal de Evenements() — assez grand pour
// absorber un flux soutenu sans perdre de message (le lecteur bloque au-delà).
const tailleFileEvenements = 256

// delaiGrace : attente entre l'EOF sur stdin et le kill dans Arreter
// (variable : les tests la raccourcissent pour ne pas payer la grâce).
var delaiGrace = time.Second

// Envoyer écrit une commande sur stdin du pont, une ligne JSON terminée par
// '\n'. Un id de corrélation est posé automatiquement (compteur atomique) si
// la commande n'en porte pas déjà un — l'appelant peut donc corréler lui-même
// en fournissant son propre id, sans consommer le compteur. Les écritures sont
// sérialisées (un seul écrivain à la fois). Sans processus en cours, ou pour
// une commande non sérialisable en JSON, la commande est silencieusement
// perdue : l'appelant détectera l'absence de réponse par timeout.
func (p *Pont) Envoyer(cmd map[string]any) {
	if _, porte := cmd["id"]; !porte {
		cmd["id"] = p.compteur.suivant()
	}
	ligne, err := json.Marshal(cmd)
	if err != nil {
		return
	}
	ligne = append(ligne, '\n')

	p.ecritMu.Lock()
	defer p.ecritMu.Unlock()
	p.mu.Lock()
	stdin := p.stdin
	p.mu.Unlock()
	if stdin == nil {
		return
	}
	_, _ = stdin.Write(ligne)
}

// Evenements renvoie le canal de tous les messages lus du pont : les réponses
// de commandes (portant "id") comme les événements purs — le lecteur ne
// distingue pas les deux, c'est au consommateur de filtrer. Le canal ne change
// pas pendant les relances ; le consommateur doit le lire en continu, sinon la
// goroutine de lecture bloque (aucune perte, backpressure volontaire).
func (p *Pont) Evenements() <-chan map[string]any {
	return p.evenements
}

// decoderLigne décode une ligne JSON en message {"name": str, ...} ; erreur si
// la ligne n'est pas un objet JSON portant un champ "name" de type string —
// le même contrat que src/bridge_protocol.py:decoder_ligne.
func decoderLigne(brut []byte) (map[string]any, error) {
	var message map[string]any
	if err := json.Unmarshal(brut, &message); err != nil {
		return nil, err
	}
	if message == nil {
		return nil, errors.New("ligne JSON vide")
	}
	if _, ok := message["name"].(string); !ok {
		return nil, errors.New("la ligne doit porter un champ 'name' de type string")
	}
	return message, nil
}

// newScannerLignes : scanner de lignes avec un buffer généreux — les lignes
// du pont peuvent contenir de longues sorties d'agent et, surtout, le
// transcript complet d'une session (session_chargee, une seule ligne) :
// plafond à 64 Mo pour qu'une longue session se recharge sans tuer le pont.
// Les textes de flux (texte_delta / exec_output) sont plafonnés à 64 Ko
// côté pont (src/bridge_protocol.py), ce plafond-ci ne sert qu'au transcript.
func newScannerLignes(r interface{ Read([]byte) (int, error) }) *bufio.Scanner {
	sc := bufio.NewScanner(r)
	sc.Buffer(make([]byte, 64*1024), 64*1024*1024)
	return sc
}
