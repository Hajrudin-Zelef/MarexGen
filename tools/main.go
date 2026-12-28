// Commande tools : MarexGen-Tools, la petite appli qui installe les outils
// externes de MarexGen, sans internet, d'un clic (lot 19-2, partie A).
//
// Les paquets des outils sont collés à la fin de l'exe par
// scripts/creer-outils.ps1 (format dans internal/outils/paquets.go).
// Sans paquets collés (build de développement), l'écran s'ouvre quand même
// et le dit simplement ; le journal explique.
//
// NOTE build : comme win/, sans les tags -tags desktop,production posés par
// `wails build`, le binaire compile partout mais refuse de démarrer.
package main

import (
	"embed"
	"fmt"
	"os"

	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"

	"marexgen/tools/internal/outils"
)

//go:embed all:frontend/dist
var assets embed.FS

//go:embed outils.json
var catalogueBrut []byte

func main() {
	catalogue, err := outils.ChargerCatalogue(catalogueBrut)
	if err != nil {
		fmt.Fprintln(os.Stderr, "MarexGen-Tools :", err)
		os.Exit(1)
	}
	var journal []string
	var paquets outils.SourcePaquets
	if exe, err := cheminExe(); err == nil {
		if p, err := outils.OuvrirPaquets(exe); err == nil {
			paquets = p
			journal = append(journal, fmt.Sprintf("%d paquet(s) collé(s) à ce fichier", len(p.Index.Paquets)))
		} else {
			journal = append(journal, "paquets : "+err.Error())
		}
	} else {
		journal = append(journal, "exe introuvable : "+err.Error())
	}
	app := nouvelApp(catalogue, paquets, journal)
	err = wails.Run(&options.App{
		Title:     "Outils de MarexGen",
		Width:     980,
		Height:    780,
		MinWidth:  720,
		MinHeight: 560,
		AssetServer: &assetserver.Options{
			Assets: assets,
		},
		BackgroundColour: &options.RGBA{R: 247, G: 250, B: 247, A: 255},
		OnStartup:        app.demarrer,
		Bind:             []any{app},
	})
	if err != nil {
		fmt.Fprintln(os.Stderr, "MarexGen-Tools :", err)
		os.Exit(1)
	}
}
