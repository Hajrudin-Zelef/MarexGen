package actualites

// Client HTTP sûr (lot 17, §5) : https (http seulement si l'adresse de
// départ est http), 5 redirections au plus revalidées une à une, adresses
// locales et privées refusées APRÈS résolution DNS et après chaque
// redirection — pour les flux, les images et og:image.
//
// Anti DNS-rebinding : le DialContext résout le nom lui-même, refuse toute
// réponse contenant une IP privée/locale, puis compose directement l'IP
// validée (aucune seconde résolution par le transport). Le nom d'hôte
// d'origine reste celui du TLS (ServerName posé par le transport depuis
// l'adresse demandée) et de l'en-tête Host.

import (
	"context"
	"crypto/tls"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"strings"
	"sync"
	"time"
)

const redirectionsMax = 5

var errAdresseRefusee = errors.New("adresse refusée")

// Sentinelles pour la raison de panne courte (lot 17-bis, raisonPanne).
var (
	errReponseTropGrosse  = errors.New("réponse trop grosse")
	errTropDeRedirections = errors.New("trop de redirections")
)

// ipRefusee : vraie pour toute adresse qui n'est pas une adresse publique
// routable — locale, privée, lien-local, CGNAT, multicast, réservée,
// non spécifiée. On refuse large : un flux public n'a rien à faire là.
func ipRefusee(ip net.IP) bool {
	if ip == nil {
		return true
	}
	// Correction 17 : IPv6 cachant une adresse privée — NAT64
	// (64:ff9b::/96, 64:ff9b:1::/48), 6to4 (2002::/16) et adresses
	// compatibles IPv4 (::/96, ::1 compris).
	if len(ip) == net.IPv6len {
		switch {
		case ip[0] == 0x00 && ip[1] == 0x64 && ip[2] == 0xff && ip[3] == 0x9b &&
			estZero(ip[4:12]):
			return true // 64:ff9b::/96
		case ip[0] == 0x00 && ip[1] == 0x64 && ip[2] == 0xff && ip[3] == 0x9b &&
			ip[4] == 0x00 && ip[5] == 0x01:
			return true // 64:ff9b:1::/48
		case ip[0] == 0x20 && ip[1] == 0x02:
			return true // 2002::/16
		case estZero(ip[:12]):
			return true // ::/96
		}
	}
	if ip4 := ip.To4(); ip4 != nil {
		ip = ip4
	}
	if ip.IsLoopback() || ip.IsPrivate() || ip.IsLinkLocalUnicast() ||
		ip.IsLinkLocalMulticast() || ip.IsMulticast() || ip.IsUnspecified() ||
		ip.IsInterfaceLocalMulticast() {
		return true
	}
	if ip4 := ip.To4(); ip4 != nil {
		switch {
		case ip4[0] == 0: // 0.0.0.0/8 « ce réseau »
			return true
		case ip4[0] == 100 && ip4[1]&0xc0 == 64: // 100.64.0.0/10 CGNAT
			return true
		case ip4[0] == 192 && ip4[1] == 0 && ip4[2] == 0: // 192.0.0.0/24
			return true
		case ip4[0] == 192 && ip4[1] == 0 && ip4[2] == 2: // TEST-NET-1
			return true
		case ip4[0] == 198 && ip4[1] == 51 && ip4[2] == 100: // TEST-NET-2
			return true
		case ip4[0] == 203 && ip4[1] == 0 && ip4[2] == 113: // TEST-NET-3
			return true
		case ip4[0] == 198 && ip4[1]&0xfe == 18: // 198.18.0.0/15 benchmark
			return true
		case ip4[0] >= 240: // 240.0.0.0/4 réservé (255.255.255.255 inclus)
			return true
		}
		return false
	}
	// IPv6 : fc00::/7 et fe80::/10 sont déjà couverts par IsPrivate /
	// IsLinkLocalUnicast ; ajouter documentation et benchmarking.
	if len(ip) == net.IPv6len {
		if ip[0] == 0x20 && ip[1] == 0x01 && ip[2] == 0x0d && ip[3] == 0xb8 {
			return true // 2001:db8::/32 documentation
		}
		if ip[0] == 0x20 && ip[1] == 0x01 && ip[2] == 0x00 && ip[3]&0xf0 == 0x20 {
			return true // 2001:2::/48 benchmarking (approx. large)
		}
		// IPv4-mappée déjà normalisée par To4 ci-dessus.
	}
	return false
}

func estZero(b []byte) bool {
	for _, v := range b {
		if v != 0 {
			return false
		}
	}
	return true
}

// hoteRefuse : noms qui ne doivent jamais être résolus (localhost et
// suffixes d'usage local). La résolution serait de toute façon filtrée,
// mais on refuse avant même la question DNS.
func hoteRefuse(hote string) bool {
	h := strings.ToLower(strings.TrimSuffix(hote, "."))
	if h == "" || h == "localhost" {
		return true
	}
	for _, suffixe := range []string{".localhost", ".local", ".internal", ".home", ".lan", ".intranet", ".corp"} {
		if strings.HasSuffix(h, suffixe) {
			return true
		}
	}
	return false
}

// validerURL : schéma, hôte, pas d'identifiants dans l'adresse.
// http n'est accepté que si l'adresse de départ était http (httpDepart).
func validerURL(u *url.URL, httpDepart bool) error {
	return nouveauClientSur().validerURL(u, httpDepart)
}

func (c *clientSur) validerURL(u *url.URL, httpDepart bool) error {
	if u == nil {
		return errAdresseRefusee
	}
	switch strings.ToLower(u.Scheme) {
	case "https":
	case "http":
		if !httpDepart {
			return fmt.Errorf("%w : http refusé après https", errAdresseRefusee)
		}
	default:
		return fmt.Errorf("%w : schéma %q", errAdresseRefusee, u.Scheme)
	}
	if u.User != nil {
		return fmt.Errorf("%w : identifiants dans l'adresse", errAdresseRefusee)
	}
	hote := u.Hostname()
	if hoteRefuse(hote) && c.ipAutoriseeTest == nil {
		return fmt.Errorf("%w : hôte %q", errAdresseRefusee, hote)
	}
	if ip := net.ParseIP(hote); ip != nil && !c.ipAcceptee(ip) {
		return fmt.Errorf("%w : adresse %s", errAdresseRefusee, hote)
	}
	return nil
}

// clientSur : le client du moteur. Les champs resolveur/composeur/
// ipAutoriseeTest sont des points d'injection INTERNES pour les tests
// (faux serveur local, fausse résolution) ; jamais exposés à l'interface,
// jamais posés en production.
type clientSur struct {
	resolveur func(ctx context.Context, hote string) ([]net.IP, error)
	composeur func(ctx context.Context, reseau, adresse string) (net.Conn, error)
	// ipAutoriseeTest, si posé, remplace le refus des IP privées (tests :
	// le faux serveur écoute sur 127.0.0.1). nil en production.
	ipAutoriseeTest func(ip net.IP) bool
	// Correction 16 : un seul transport réutilisé (connexions gardées),
	// mêmes contrôles d'adresse et de redirection.
	transport     *http.Transport
	transportOnce sync.Once
}

func nouveauClientSur() *clientSur {
	return &clientSur{}
}

func (c *clientSur) resoudre(ctx context.Context, hote string) ([]net.IP, error) {
	if c.resolveur != nil {
		return c.resolveur(ctx, hote)
	}
	adresses, err := net.DefaultResolver.LookupIPAddr(ctx, hote)
	if err != nil {
		return nil, err
	}
	ips := make([]net.IP, 0, len(adresses))
	for _, a := range adresses {
		ips = append(ips, a.IP)
	}
	return ips, nil
}

func (c *clientSur) ipAcceptee(ip net.IP) bool {
	if c.ipAutoriseeTest != nil {
		return c.ipAutoriseeTest(ip)
	}
	return !ipRefusee(ip)
}

// composer : DialContext du transport. Reçoit « hôte:port » d'origine,
// résout, valide, puis compose l'IP validée directement.
func (c *clientSur) composer(ctx context.Context, reseau, adresse string) (net.Conn, error) {
	hote, port, err := net.SplitHostPort(adresse)
	if err != nil {
		return nil, err
	}
	if hoteRefuse(hote) && c.ipAutoriseeTest == nil {
		return nil, fmt.Errorf("%w : hôte %q", errAdresseRefusee, hote)
	}
	var ips []net.IP
	if ip := net.ParseIP(hote); ip != nil {
		ips = []net.IP{ip}
	} else {
		ips, err = c.resoudre(ctx, hote)
		if err != nil {
			return nil, err
		}
	}
	if len(ips) == 0 {
		return nil, fmt.Errorf("aucune adresse pour %q", hote)
	}
	// Une seule IP privée dans la réponse suffit à tout refuser : un nom
	// qui mélange public et privé est un rebinding en préparation.
	for _, ip := range ips {
		if !c.ipAcceptee(ip) {
			return nil, fmt.Errorf("%w : %s résout vers %s", errAdresseRefusee, hote, ip)
		}
	}
	composeur := c.composeur
	if composeur == nil {
		d := &net.Dialer{Timeout: 10 * time.Second, KeepAlive: 30 * time.Second}
		composeur = d.DialContext
	}
	var derniereErr error
	for _, ip := range ips {
		conn, err := composeur(ctx, reseau, net.JoinHostPort(ip.String(), port))
		if err == nil {
			return conn, nil
		}
		derniereErr = err
		if ctx.Err() != nil {
			break
		}
	}
	return nil, derniereErr
}

// transportPartage : le transport unique du client (correction 16).
func (c *clientSur) transportPartage() *http.Transport {
	c.transportOnce.Do(func() {
		c.transport = &http.Transport{
			Proxy:               nil, // jamais de proxy d'environnement (contournement du filtre)
			DialContext:         c.composer,
			ForceAttemptHTTP2:   true,
			MaxIdleConns:        32,
			IdleConnTimeout:     60 * time.Second,
			TLSHandshakeTimeout: 10 * time.Second,
			// ServerName vide : le transport le pose depuis l'hôte demandé
			// (le nom d'origine, pas l'IP composée).
			TLSClientConfig: &tls.Config{MinVersion: tls.VersionTLS12},
		}
	})
	return c.transport
}

func (c *clientSur) httpClient(httpDepart bool) *http.Client {
	return &http.Client{
		Transport: c.transportPartage(),
		CheckRedirect: func(req *http.Request, via []*http.Request) error {
			if len(via) >= redirectionsMax {
				return fmt.Errorf("%w (%d)", errTropDeRedirections, redirectionsMax)
			}
			// Chaque redirection est revalidée ; la résolution de la
			// nouvelle adresse repassera par composer (filtre IP).
			return c.validerURL(req.URL, httpDepart)
		},
	}
}

// reponseHTTP : résultat d'un GET borné.
type reponseHTTP struct {
	Statut    int
	Entetes   http.Header
	Corps     []byte
	URLFinale string
}

// obtenir : GET sûr, corps borné à maxOctets. Si tronquer, un corps plus
// long est coupé sans erreur (page og:image) ; sinon l'excès est une
// erreur (flux, image). Le délai vient du contexte de l'appelant.
func (c *clientSur) obtenir(ctx context.Context, adresse string, entetes map[string]string, maxOctets int64, tronquer bool) (*reponseHTTP, error) {
	u, err := url.Parse(strings.TrimSpace(adresse))
	if err != nil {
		return nil, fmt.Errorf("adresse illisible : %w", err)
	}
	httpDepart := strings.EqualFold(u.Scheme, "http")
	if err := c.validerURL(u, httpDepart); err != nil {
		return nil, err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, u.String(), nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("User-Agent", "Mozilla/5.0 (compatible; MarexGen/1.0)")
	req.Header.Set("Accept", "application/rss+xml, application/atom+xml, application/xml, text/xml, */*;q=0.5")
	for cle, valeur := range entetes {
		if valeur != "" {
			req.Header.Set(cle, valeur)
		}
	}
	resp, err := c.httpClient(httpDepart).Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	limite := maxOctets
	if !tronquer {
		limite = maxOctets + 1
	}
	corps, err := io.ReadAll(io.LimitReader(resp.Body, limite))
	if err != nil {
		return nil, err
	}
	if !tronquer && int64(len(corps)) > maxOctets {
		return nil, fmt.Errorf("%w (plus de %d octets)", errReponseTropGrosse, maxOctets)
	}
	return &reponseHTTP{
		Statut:    resp.StatusCode,
		Entetes:   resp.Header,
		Corps:     corps,
		URLFinale: resp.Request.URL.String(),
	}, nil
}
