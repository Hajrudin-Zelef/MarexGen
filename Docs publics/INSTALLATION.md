# Installation de MarexGen sur Windows

Ce guide est la source de vérité pour installer et faire tourner MarexGen sur un
PC Windows 11. Trois parcours possibles : **A — build depuis les sources** (PC de
développement), **B — bundle portable** (PC destinataire, sans toolchain) et
**C — installateur en un fichier** (§3.3, personne non technique).

> Règle : **aucun secret dans ce dossier**. Les clés API sont saisies dans
> l'application ou dans `coffre.enc` chiffré, jamais dans un document ni dans
> les logs. Voir `SECURITE.md`.

---

## 1. Prérequis (une seule fois)

| Outil | Version / rôle | Commande |
|---|---|---|
| Windows 11 | OS cible (WebView2 intégré) | — |
| Git | clone du dépôt | `winget install Git.Git` |
| Go | `>= 1.27` (exigé par `win/go.mod`) | `winget install GoLang.Go` |
| Python | `3.10 – 3.12` (3.12 recommandé, testé 3.12.10) | `winget install Python.Python.3.12` |
| Node.js LTS | `npm` (build frontend) | `winget install OpenJS.NodeJS.LTS` |
| CLI Wails | `wails build` (bibliothèque Wails v2.17.1 épinglée dans le projet) | `go install github.com/wailsapp/wails/v2/cmd/wails@latest` |
| WebView2 | moteur de rendu — préinstallé sur Windows 11 | sinon <https://developer.microsoft.com/microsoft-edge/webview2/> |

Le dépôt étant privé, il faut accéder à `github.com/Hajrudin-Zelef/MarexGen`
(auth `gh auth login`, ou identifiants Git).

---

## 2. Parcours A — build depuis les sources

### 2.1 Récupérer le projet

```powershell
gh repo clone Hajrudin-Zelef/MarexGen
cd MarexGen
```

> **Ton coffre et tes données ne sont pas dans le repo** (par conception).
> Le premier lancement te propose de **créer le coffre dans l'application**.
> Tu peux aussi le créer en CLI : `python setup_coffre.py`.

### 2.2 Construire

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1
```

Option recommandée — venv Python isolé à la racine (`.venv\`) :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1 -Venv
```

Le script est idempotent : vérifie Go / Wails / npm / Python, installe les
dépendances Python (`requirements.txt`, versions épinglées), installe Chromium
pour Playwright, construit le frontend (`npm run build`) et produit le binaire
avec les tags Wails réels.

**Sortie** : `win\build\bin\MarexGen.exe`.

### 2.3 Lancer l'application

Le `.exe` est un superviseur : il lance le pont Python (`src/bridge.py`) en
sous-processus. **Le répertoire de travail doit être la racine du projet**,
sinon le pont n'est pas trouvé.

```powershell
cd "C:\chemin\du\clone\MarexGen"
.\win\build\bin\MarexGen.exe
```

Avec un venv (`-Venv`), pointe explicitement le Python :

```powershell
.\win\build\bin\MarexGen.exe -python ".venv\Scripts\python.exe src\bridge.py" -travail "."
```

- `-python` : commande complète du pont, **segment entre guillemets doubles**
  (chemins avec espaces, ex. `C:\Program Files\…`).
- `-travail` : répertoire de travail du pont — toujours la racine du projet.
- Alternative raccourci : propriétés du raccourci → champ « Démarrer dans » =
  racine du projet. **Ne double-clique pas l'exe depuis l'Explorateur** sans ce
  réglage : le pont ne serait pas trouvé (état « épuisé »).

### 2.4 Premier lancement

1. Écran de connexion : crée le coffre (mot de passe principal) si absent.
2. Saisis au moins **une** clé API de ton compte (voir tableau ci-dessous).
3. L'écran de chat s'ouvre ; le pont démarre immédiatement, l'import lourd
   d'Open Interpreter part en arrière-plan (premier démarrage peut prendre
   10 s – 1 min à cause des imports Python et de l'antivirus). `authenticate`
   attend la fin de l'import (max 120 s) ; un import plus long n'est pas
   une erreur définitive : la connexion suivante passe.

| Fournisseur | Forme de clé | Où l'obtenir |
|---|---|---|
| OpenRouter | `sk-or-…` | <https://openrouter.ai/keys> |
| DeepSeek (API directe) | `sk-…` | <https://platform.deepseek.com> |
| OpenCode Go | clé console | console OpenCode (abonnement Go requis) |

### 2.5 Où vivent les données

| Donnée | Emplacement |
|---|---|
| Sessions | `data/sessions/*.json` (à côté de l'exe, mode dev) |
| Mémoire par session | `data/memoires/*.txt` |
| Réglages | `data/parametres.json` |
| Vocaux | `data/vocaux/` |
| Coffre chiffré | `coffre.enc` à la racine (mode dev) |
| Chromium Playwright | `%LOCALAPPDATA%\ms-playwright` |

---

## 3. Parcours B — bundle portable (PC sans toolchain)

Le bundle est un dossier autonome : `.exe` + pont Python + Python embarqué +
Chromium embarqué. **Aucun Python, Go, Node ou Wails à installer** sur le PC
destinataire.

### 3.1 Assembler le bundle (une fois, sur le PC de build)

Après `scripts\build-windows.ps1` :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\assembler-portable.ps1
```

Produit `MarexGen-portable\` :

```
MarexGen-portable\
├── MarexGen.exe
├── src\…                    # pont Python
├── .agent\skills\…          # compétences lues au lancement
├── agent_chat.py
├── navigateur.py
├── requirements.txt
├── python-embarqué\         # Python 3.12.10 embarqué + dépendances
└── ms-playwright\           # Chromium embarqué
```

### 3.2 Déployer sur le PC destinataire

1. Copie le dossier `MarexGen-portable\` sur le PC (clé USB, réseau…).
2. Double-clique `MarexGen.exe` — le mode bundle est détecté automatiquement :
   - Python embarqué utilisé (pas de Python système requis) ;
   - données → `%APPDATA%\MarexGen` (créé au premier lancement) ;
   - Chromium embarqué utilisé pour la navigation.
3. Premier lancement : création du coffre dans l'UI + saisie des clés API.
4. Pour mettre à jour : refais le bundle sur le PC de build, remplace le dossier
   (les données dans `%APPDATA%\MarexGen` sont conservées).

### 3.3 Parcours C — installateur en un fichier (personne non technique)

Sur le PC de build (Inno Setup 6.7.3 installé), une seule commande fabrique
`Installation\MarexGen-Installation.exe` (construction, bundle, contrôle du
contenu, WebView2 officiel Microsoft embarqué) :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\creer-installateur.ps1
```

La personne double-clique le fichier, clique « Installer », puis
« Terminer » : aucun droit administrateur, installation par utilisateur
dans `%LOCALAPPDATA%\Programs\MarexGen`, raccourcis Bureau et menu
Démarrer. Relancer un installateur plus récent met à jour le programme
sans toucher aux données (`%APPDATA%\MarexGen`) ; la désinstallation
enlève le programme et conserve les données.

---

## 4. Mise à jour et désinstallation

**Parcours A (build)** : `git pull`, puis relance `scripts\build-windows.ps1`.
Les sessions/réglages restent dans `data\`.

**Parcours B (portable)** : refais le bundle avec la nouvelle version, remplace
le dossier. Données dans `%APPDATA%\MarexGen`.

**Désinstallation** :

1. Ferme l'application.
2. Supprime le dossier de l'application (`MarexGen-portable\` ou le clone).
3. (Porté) supprime `%APPDATA%\MarexGen` — contient sessions, mémoire, réglages
   et le coffre chiffré. **Pense à sauvegarder `coffre.enc` avant.**

---

## 5. Dépannage express

| Symptôme | Cause probable | Action |
|---|---|---|
| État « épuisé » / pont relancé 5 fois | Python absent, chemin non trouvé, dépendances manquantes | L'app propose le bouton **Relancer l'agent** ; sinon lance depuis un terminal pour voir l'erreur et vérifie `-python` / `-travail` (§2.3) |
| Le volet d'autorisation ou « Continuer » disparaît | 10 min sans réponse → **refus explicite** (limite de sécurité, jamais un tour gelé) | Revois l'action si besoin, ou relance le tour |
| `src\bridge.py` introuvable | Mauvais répertoire courant | Racine du projet comme CWD, ou `-travail` explicite |
| Flash noir ~1 s au démarrage | Placeholder anti-flash voulu | Normal |
| Fenêtre blanche / crash WebView2 | Runtime WebView2 absent | Installe WebView2 (lien §1) |
| « aucune clé API dans le coffre » | Aucun fournisseur configuré | Crée le coffre, ajoute une clé (§2.4) |
| Navigation ne s'ouvre pas | Chromium absent | Dev : `python -m playwright install chromium` ; portable : réassemble le bundle |
| Partage téléphone indisponible | OpenTunnel n'a **pas de binaire Windows** (amont Unix-only) | Attendre l'amont ; code conservé, section Remote replie honnêtement |
| Dictée/vocal indisponibles | Binaire `hex` absent | Installe Hex (section Paramètres → Voix) |

---

*Voir aussi : `GUIDE-UTILISATEUR.md` (fonctionnalités), `ARCHITECTURE.md`
(composants), `SECURITE.md` (coffre et limites), `DEPANNAGE-FAQ.md` (détaillé).*
