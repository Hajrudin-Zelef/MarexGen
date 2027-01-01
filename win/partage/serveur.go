package partage

import (
	"crypto/rand"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"strings"
	"time"
)

// Serveur : mini-HTTP local pour le téléphone — écoute 127.0.0.1 uniquement
// (port éphémère), auth par token Bearer régénéré à chaque partage. Le token
// est le seul secret : l'URL du tunnel n'est PAS une authentification (route
// devinable, cf. docs OpenTunnel) — sans token, 401 sans toucher au pont.
type Serveur struct {
	repondre func(texte string) (string, error)
	jeton    string
	mux      *http.Server
	ecoute   net.Listener
}

// NouveauServeur : repondre relaye le texte à la conversation (l'App branchera
// l'envoi au pont + l'attente du tour_fin).
func NouveauServeur(repondre func(texte string) (string, error)) *Serveur {
	return &Serveur{repondre: repondre, jeton: nouveauJeton()}
}

func nouveauJeton() string {
	b := make([]byte, 32)
	if _, err := rand.Read(b); err != nil {
		panic(fmt.Sprintf("partage: entropie indisponible : %v", err))
	}
	return hex.EncodeToString(b)
}

// Jeton : secret Bearer à recopier sur le téléphone (affiché une fois dans
// l'UI, régénéré à chaque partage).
func (s *Serveur) Jeton() string { return s.jeton }

// Demarrer écoute 127.0.0.1:0 et rend "127.0.0.1:<port>".
func (s *Serveur) Demarrer() (string, error) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", s.servirAccueil)
	mux.HandleFunc("/message", s.servirMessage)
	ecoute, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return "", err
	}
	s.ecoute = ecoute
	// Pas de WriteTimeout : la réponse n'est écrite qu'après la fin du tour
	// (minutes possibles) ; on borne la lecture (en-têtes + corps).
	s.mux = &http.Server{
		Handler:           mux,
		ReadHeaderTimeout: 10 * time.Second,
		ReadTimeout:       30 * time.Second,
		IdleTimeout:       120 * time.Second,
	}
	// sans filet : net/http rattrape déjà chaque requête.
	go s.mux.Serve(ecoute) //nolint:errcheck // Arreter() ferme l'écoute
	return ecoute.Addr().String(), nil
}

// Arreter ferme l'écoute (idempotent).
func (s *Serveur) Arreter() {
	if s.ecoute != nil {
		s.ecoute.Close()
	}
	if s.mux != nil {
		s.mux.Close()
	}
}

func (s *Serveur) autorise(r *http.Request) bool {
	if s.jeton == "" {
		return false
	}
	auth := r.Header.Get("Authorization")
	if !strings.HasPrefix(auth, "Bearer ") {
		return false
	}
	// Comparaison à temps constant : la durée ne doit pas fuir la position
	// du premier octet faux (attaque par canal temporel sur le réseau local).
	return subtle.ConstantTimeCompare([]byte(strings.TrimPrefix(auth, "Bearer ")),
		[]byte(s.jeton)) == 1
}

func (s *Serveur) servirAccueil(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path != "/" {
		http.NotFound(w, r)
		return
	}
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	fmt.Fprint(w, pageAccueil)
}

func (s *Serveur) servirMessage(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "POST attendu", http.StatusMethodNotAllowed)
		return
	}
	if !s.autorise(r) {
		http.Error(w, "jeton manquant ou invalide", http.StatusUnauthorized)
		return
	}
	var corps struct {
		Texte string `json:"texte"`
	}
	r.Body = http.MaxBytesReader(w, r.Body, plafondCorps)
	if err := json.NewDecoder(r.Body).Decode(&corps); err != nil {
		var tropGros *http.MaxBytesError
		if errors.As(err, &tropGros) {
			http.Error(w, "message trop gros", http.StatusRequestEntityTooLarge)
		} else {
			http.Error(w, "JSON invalide", http.StatusBadRequest)
		}
		return
	}
	if strings.TrimSpace(corps.Texte) == "" {
		http.Error(w, "texte vide", http.StatusBadRequest)
		return
	}
	reponse, err := s.repondre(corps.Texte)
	if err != nil {
		http.Error(w, "SAM injoignable", http.StatusBadGateway)
		return
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(map[string]string{"reponse": reponse}) //nolint:errcheck
}

// plafondCorps : un message vocal tient en quelques centaines de Ko ; au-delà,
// c'est une erreur ou une attaque — refusé AVANT tout décodage/traitement.
const plafondCorps = 1 << 20

// pageAccueil : chat minimal pour le téléphone — le jeton se saisit une fois
// (champ mot de passe), les messages partent en Bearer. Aucune dépendance,
// aucun CDN : un seul fichier servi par le binaire.
const pageAccueil = `<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MarexGen — SAM à distance</title>
<style>body{font-family:sans-serif;max-width:40em;margin:1em auto;padding:0 1em}
#fil{border:1px solid #ccc;min-height:12em;padding:.5em;margin:.5em 0;white-space:pre-wrap}
form{display:flex;gap:.5em}input{flex:1}</style></head>
<body><h1>SAM à distance</h1>
<label>Jeton <input id="jeton" type="password" autocomplete="off"></label>
<div id="fil"></div>
<form id="envoi"><input id="texte" autocomplete="off" placeholder="Message…">
<button>Envoyer</button></form>
<script>
const fil=document.getElementById('fil'),jeton=document.getElementById('jeton'),
texte=document.getElementById('texte');
document.getElementById('envoi').addEventListener('submit',async e=>{
e.preventDefault();if(!texte.value.trim())return;
fil.textContent+='\\n> '+texte.value;
const r=await fetch('message',{method:'POST',
headers:{'Content-Type':'application/json','Authorization':'Bearer '+jeton.value},
body:JSON.stringify({texte:texte.value})});
fil.textContent+='\\n'+(r.ok?await r.text():'Erreur '+r.status)+'\\n';
texte.value='';});
</script></body></html>`
