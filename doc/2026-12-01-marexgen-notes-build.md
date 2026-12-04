# Notes de build — MarexGen.exe (handoff propriétaire, 2026-12-01)

Ce document est tout ce qu'il faut pour produire et lancer l'app Windows.
Le build ne se fait **pas** sur la machine Linux de dev : il se fait **ici,
sur Windows 11**, avec le script fourni. Lecture ≈ 5 minutes, build ≈ 10.

---

## 1. Prérequis (une seule fois)

| Outil | Rôle | Où |
|---|---|---|
| **Python 3.10+** (testé avec 3.13) | lance le pont `src/bridge.py` | [python.org/downloads](https://www.python.org/downloads/) — cocher « Add to PATH » |
| **Go** (dernière version stable ; `win/go.mod` exige la ligne 1.27) | compile l'app | [go.dev/dl](https://go.dev/dl/) |
| **CLI Wails** | `wails build` | `go install github.com/wailsapp/wails/v2/cmd/wails@latest` |
| **Node.js LTS** (npm) | construit le frontend React | [nodejs.org](https://nodejs.org/) |
| **Runtime WebView2** | moteur de rendu de la fenêtre | préinstallé sur Windows 11 ; sinon [le retélécharger](https://developer.microsoft.com/microsoft-edge/webview2/) |

Les dépendances Python (`open-interpreter`, `litellm`, `playwright`,
`cryptography`) sont listées dans `requirements.txt` à la racine ; le script
les installe (voir ci-dessous).

---

## 2. Build (le script fait tout)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1
```

Le script, dans l'ordre :

1. vérifie Go, la CLI Wails, npm et Python (messages clairs si absent —
   il donne la commande d'installation de Wails lui-même) ;
2. installe les dépendances Python (`pip install -r requirements.txt`,
   idempotent) ;
3. installe Chromium pour Playwright — **saute l'étape si déjà présent**
   (détection du cache `%LOCALAPPDATA%\ms-playwright\chromium-*`) ;
4. construit le frontend (`npm install` + `npm run build` dans
   `win/frontend`) ;
5. lance `wails build` depuis `win/` — pose les tags
   `desktop,production` (obligatoires : cf. §6) ;
6. affiche le chemin du `.exe` produit.

Option recommandée (venv isolé, ne touche pas au Python du système) :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1 -Venv
```

→ crée/utilise `.venv\` **à la racine du projet** et installe tout dedans.
Dans ce cas, le lancement de l'app doit pointer vers ce Python (§4).

Le `.exe` final : **`win\build\bin\MarexGen.exe`**. Non signé (normal,
pas de certificat) — Windows SmartScreen peut demander « Exécuter quand
même » au premier lancement. Le script est idempotent : le relancer
refait proprement ce qui manque.

---

## 3. Contrat de lancement : comment le `.exe` trouve Python

L'app Go ne contient PAS Python : au démarrage elle lance le pont
`src/bridge.py` en sous-processus. Deux mécanismes (flags de
`win/main.go`) :

| Flag | Défaut | Effet |
|---|---|---|
| `-python` | `python src/bridge.py` | commande complète du pont |
| `-travail` | `.` | répertoire de travail du pont (mettre **la racine du projet**) |

- Par défaut, l'app lance `python src/bridge.py` : le `python` vient du
  PATH Windows, `src/bridge.py` est résolu **relativement au répertoire
  de travail**. Il faut donc lancer l'exe **avec la racine du projet
  comme répertoire courant**. Le plus simple : créer un **raccourci**
  vers `win\build\bin\MarexGen.exe` avec le champ « Démarrer dans »
  pointant sur la racine du projet (dossier qui contient `src/`,
  `agent_chat.py`, `coffre.enc`).
- **Python dans un venv ou chemin avec espaces** → passer le flag
  `-python` en **forme quotée** (la convention est figée : segments entre
  guillemets doubles, backslashes tels quels, cf. `decouperCommande`
  dans `win/bridge/proc.go`) :

  ```text
  MarexGen.exe -python "C:\Users\Moi\marexgen\.venv\Scripts\python.exe" src\bridge.py -travail "C:\Users\Moi\marexgen"
  ```

- Le même fichier contient `-travail` : s'il est impossible d'avoir la
  racine du projet comme répertoire courant, passer `-travail` explicitement.
- Sans venv, l'app force elle-même `PYTHONIOENCODING=utf-8` pour le
  sous-processus (le stdout du pont est un pipe ; sans cela, Windows y
  écrit dans la codepage locale et le JSON casse). Rien à faire côté
  propriétaire.

---

## 4. Première exécution — checklist

1. **`coffre.enc` présent à la racine du projet** — c'est le coffre
   chiffré des clés API. Absent ? Le générer :
   `python setup_coffre.py` (à la racine, il demande les clés API et un
   mot de passe principal). Le mot de passe n'est jamais passé en
   argument ni journalisé — il est tapé dans la fenêtre de connexion.
2. **Chromium installé** pour Playwright (le script de build l'a fait ;
   sinon `python -m playwright install chromium`). `navigateur.py`
   s'en sert à l'exécution d'agent.
3. **Clés API dans le coffre** — sans clé, l'écran de connexion renvoie
   « Aucune clé API dans le coffre ».
4. Lancer (raccourci « Démarrer dans » = racine du projet, ou depuis un
   terminal à la racine : `.\win\build\bin\MarexGen.exe`).
5. Écran de connexion → mot de passe du coffre → chat.

---

## 5. Dépannage

### La fenêtre affiche un échec définitif / l'état « épuisé »

Signification : le superviseur Go a essayé de lancer le pont
`python src/bridge.py` **5 fois de suite** (backoff 1 s → 2 s → 4 s) et
toutes ont échoué → crash loop, plus aucune relance (état `epuise`,
événements `pont:crash {tentative: 1..5}` visibles dans l'UI). Causes
classiques, dans l'ordre :

1. **Python absent du PATH** pour l'app → lancer depuis un terminal
   pour voir l'erreur du sous-processus (§6), ou passer `-python`.
2. **Chemin Python avec espaces sans guillemets** → forme quotée du
   `-python` (§3) : sans guillemets, `C:\Program Files\...\python.exe`
   est découpé en mots → crash immédiat.
3. **Dépendances manquantes** (`open-interpreter` etc.) → relancer le
   script de build, ou `pip install -r requirements.txt`. Le pont
   démarre alors avec un message clair : « Open Interpreter non
   installé : pip install open-interpreter ».
4. **Mauvais `-travail`** → `src/bridge.py` introuvable.

### Où sont les erreurs du pont ?

Le stderr du pont (Python) part **dans le stderr de l'exe**. Un exe
lancé par double-clic n'a pas de console → tout va dans le vide. Pour
déboguer : lancer l'exe **depuis un terminal** (cmd ou PowerShell) à la
racine du projet — les erreurs Python s'affichent dans le terminal.
Pour tester le pont seul, hors app :
`python scripts\dev-bridge.py` (JSON Lines à la main sur stdin).

### Flash sombre au démarrage (placeholder anti-flash)

La fenêtre s'ouvre sur un fond sombre (`RGB(11,11,15)` posé dans
`main.go`) le temps que WebView2 charge le frontend construit — c'est
voulu : sans ça, un **flash blanc** apparaîtrait avant l'écran de
connexion. Une demi-seconde de fond noir = comportement normal.

### Où vivent les données ?

- **Sessions** : `data/sessions/*.json` (un fichier JSON par session,
  checkpoint après chaque tour). Renommer/supprimer des fichiers ici =
  renommer/supprimer des sessions dans l'app.
- **Coffre** : `coffre.enc` à la racine — **ne jamais le commiter** (il
  est dans `.gitignore`).
- **Build** : `win\build\bin\MarexGen.exe` (regénéré à chaque
  `wails build`).

### « go build » sans `wails build` donne un stub

Sans les tags `desktop,production` (posés par `wails build`), le
binaire compile mais `wails.Run` renvoie une erreur au lancement —
**comportement voulu de Wails v2** (permis : vérifier `go build ./...`
sur une machine sans toolchain GUI). Ne jamais lancer un exe produit
par un simple `go build` : passer par le script de build.

---

## 6. Récapitulatif des étapes, à la main (si le script refuse)

```powershell
go version                                   # Go présent
wails version                                # CLI Wails présente (sinon : go install github.com/wailsapp/wails/v2/cmd/wails@latest)
python --version                             # 3.10+
python -m pip install -r requirements.txt    # dépendances du pont
python -m playwright install chromium        # navigateur pour navigateur.py
cd win\frontend ; npm install ; npm run build ; cd ..\..
cd win ; wails build                         # -> win\build\bin\MarexGen.exe
```
