# MarexGen-Tools

Petite appli Windows (Wails, comme `win/` mais séparée, avec son propre
`go.mod`) qui installe les outils externes de MarexGen **sans internet**,
d'un clic, sans droit administrateur. MarexGen marche sans elle ; elle
marche sans MarexGen.

## Fabriquer

```powershell
powershell -ExecutionPolicy Bypass -File scripts\creer-outils.ps1
powershell -ExecutionPolicy Bypass -File scripts\creer-outils.ps1 -Sans vlc,mpc-hc
```

Le script lit `tools/outils.json`, télécharge chaque outil chez son
éditeur, contrôle sa SHA-256, le compresse en zstd (niveau le plus fort,
longue fenêtre) par `tools/cmd/paquets`, construit l'appli et colle les
paquets à la fin de l'exe : un seul fichier,
`Installation\MarexGen-Tools.exe`. Cache des téléchargements :
`Installation\cache` — jamais rien pris dans le dossier des outils du PC
qui fabrique.

## Les 9 outils

Catalogue complet (version, adresse officielle de l'éditeur, SHA-256,
licence, programme attendu, dossier, coché ou non, place) :
`tools/outils.json`, vérifié le 2026-12-28. Cochés dans « Tout
installer » : Hex, Browse, VLC, Filee, ffmpeg. Non cochés : MPC-HC,
Wordcraft, Gridcraft, Pdfcraft.

Dossier d'installation : `C:\Outils\`, sinon
`%LOCALAPPDATA%\Programs\Outils\`. Hex s'installe à son emplacement
normal, par son installateur officiel.

**Hex, cas à part** : son installateur officiel (Inno Setup, sans droits
administrateur) est lancé avec `/SILENT`, puis Hex s'ouvre une fois pour
choisir sa voix (un modèle français). La commande retenue est
`%APPDATA%\hex\bin\hex.com` : le dossier `versions\` change à chaque mise
à jour de Hex.

**Browse, cas à part** : rangé dans `%USERPROFILE%\.local\bin`, le seul
endroit où il se met à jour seul (lancé d'ailleurs, il s'y recopie). La page
de liaison lance `browse install --agent none --no-modify-path`, qui rend 0
quand le navigateur est relié. Sa sortie n'est jamais journalisée.

## Format des paquets collés

Pied de fichier maison, documenté dans `internal/outils/paquets.go` :

```
[paquet zstd par outil][index JSON][longueur de l'index uint64][magie]
```

Chaque paquet est une archive tar.zst du contenu décompressé de l'outil
(dossier racine unique retiré, `LICENCE.txt` ajouté ; pour Hex,
l'installateur stocké tel quel). L'index donne début, taille, SHA-256 du
paquet et SHA-256 du fichier de l'éditeur. L'appli lit son propre exe et
contrôle magie, index et empreintes avant toute écriture.

## Règles d'installation

Place libre contrôlée, empreinte du paquet contrôlée avant écriture,
décompression dans un dossier provisoire à côté puis renommage (un arrêt
au milieu ne laisse jamais un outil à moitié installé), chemins du paquet
contrôlés (jamais `..`, absolu ou lien), programme attendu contrôlé
(existence et taille ; version demandée à Browse et ffmpeg), réglages
gardés lors d'une mise à jour (fichiers de l'ancien dossier absents du
nouveau recopiés), outil ouvert signalé sans rien tuer. **Supprimer**
n'enlève que ce que MarexGen-Tools a installé lui-même, d'après son état,
dans le dossier des outils. Un outil déjà présent (registre, Program
Files, PATH) est reconnu et laissé tranquille ; « Utiliser ma copie… »
enregistre une copie vérifiée, jamais déplacée. Aucun réglage de
sécurité, antivirus, pare-feu ou PATH modifié, aucune association de
fichiers changée.

État partagé : `%LOCALAPPDATA%\MarexGen\outils.json`, écriture atomique,
format `{"outils":{id:{"chemin","version","origine":"tools|copie","date"}}}`.

## Développement

```sh
cd tools
go test ./...            # logique métier, testable hors Windows
go vet ./...
GOOS=windows go vet ./...
cd frontend && npm install && npm test && npm run build
```

`frontend/dist/index.html` livré est un placeholder minimal : `go:embed`
exige le dossier pour compiler ; le vrai écran est construit par
`creer-outils.ps1` (ou `npm run build`) et `dist/` n'est pas versionné
(`tools/.gitignore`).
