//go:build race

package actualites

import "time"

// Correction v3-5 : sous -race, integrer() est bien plus lent
// (0,63 à 0,77 s mesurés sur machine lente, 0,06 s sans) — la limite
// du test de performance suit.
const limiteIntegrer = 5 * time.Second
