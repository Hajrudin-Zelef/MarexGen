//go:build !race

package actualites

import "time"

// Correction v3-5 : sans -race, limite d'origine 0,5 s.
const limiteIntegrer = 500 * time.Millisecond
