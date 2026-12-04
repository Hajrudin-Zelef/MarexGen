# <img src="logo MarexGen (1).png" alt="MarexGen" width="280"/>

**MarexGen** — Chat · Code · Build · Innovate

Application de chat native **Windows 11** qui pilote un agent IA personnel (exécution de
code, navigation web, mémoire, multi-modèles) **sans jamais ouvrir un terminal**.

---

## 🧠 Le concept

Ton agent (SAM) existe déjà en CLI : il écrit et exécute du code, pilote Chromium,
sait basculer entre plusieurs fournisseurs de modèles, garde une mémoire persistante.
MarexGen ne le réinvente pas — **il l'enveloppe** :

```
┌──────────────────────────────┐        ┌─────────────────────────┐
│  MarexGen.exe                │  JSON  │  bridge.py (pont)       │
│  Go + Wails (WebView2)       │ ◄────► │  importe le backend     │
│  interface de chat React/TS  │  Lines │  INCHANGÉ               │
└──────────────────────────────┘        └───────────┬─────────────┘
                                                    │ import
                                          ┌─────────▼─────────────┐
                                          │  agent_chat.py        │
                                          │  navigateur.py        │
                                          │  (le cerveau, tel quel)│
                                          └───────────────────────┘
```

- **Un seul `.exe`** à lancer — le pont Python démarre, est surveillé et relancé
  automatiquement par l'app en cas de crash (conversation restaurée, jamais perdue).
- Le CLI reste utilisable à l'identique, en parallèle.

## ✨ Ce que tu as dans la fenêtre

| | |
|---|---|
| 💬 **Chat streaming** | réponses en direct, code écrit sous tes yeux, sortie d'exécution intégrée, ligne de méta sous chaque réponse (modèle · temps · tokens · cache · coût) |
| 🧵 **Scrollback façon OpenCode** | blocs d'activité mis à jour sur place, suivi auto du bas, gel de la vue si tu remontes pendant que l'agent travaille, indicateur « nouveau contenu ↓ » |
| 🗂️ **Sessions persistées** | sauvegardées après chaque tour sur disque, listées, **rouvrables avec tout le contexte**, renommables, supprimables |
| 🧠 **Mémoire** | les souvenirs de l'agent, consultables et modifiables depuis l'app |
| 🤖 **Multi-modèles avec bascule auto** | choisis le modèle prioritaire, les autres restent en secours — groupés par fournisseur |
| 🔐 **Coffre chiffré** | tes clés API et ton mot de passe dans un coffre Fernet local ; jamais en ligne de commande, jamais dans les logs |
| 🖥️ **Zéro terminal** | le pont est invisible ; Chromium s'ouvre quand une tâche le demande |

## 🚀 Installation (Windows 11)

### 1. Outils (une fois)

```powershell
winget install Git.Git
winget install GoLang.Go
winget install Python.Python.3.12
go install github.com/wailsapp/wails/v2/cmd/wails@latest
winget install GitHub.cli        # auth : gh auth login
```

### 2. Récupérer le projet

```powershell
gh repo clone Hajrudin-Zelef/MarexGen
cd MarexGen
```

> **Ton coffre et ta mémoire ne sont pas dans le repo** (par conception).
> Copie `coffre.enc` (et `memoire.txt` si tu en as un) à la racine du clone,
> à côté de `agent_chat.py`. Pas de coffre ? Lance `python setup_coffre.py`.

### 3. Construire et lancer

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1
.\win\build\bin\MarexGen.exe
```

Le script vérifie tout (messages en français), installe les dépendances Python et
Chromium, puis produit le `.exe`. Des notes de build complètes (prérequis détaillés,
dépannage : état « épuisé », chemins Python avec espaces, Chromium absent) sont
fournies dans le dossier `doc/` du projet.

## 🗂️ Structure du dépôt

| Dossier | Rôle |
|---|---|
| `agent_chat.py`, `navigateur.py` | le backend CLI (INCHANGÉ — le pont l'importe) |
| `src/` | le pont Python : protocole IPC, événements, monkeypatchs, sessions |
| `win/` | l'app Windows : Go (supervision + bindings Wails) et `frontend/` (React/TS) |
| `tests/` | tests Python du pont (+ harnais d'intégration Go : `win/bridge/`) |
| `data/sessions/` | les conversations sauvegardées (local, non versionné) |
| `coffre.enc` | tes secrets chiffrés (local, **jamais versionné**) |
| `scripts/` | build Windows, pont en mode debug |
| `doc/` | conception, plan, notes de build, prototype visuel |

## 🛠️ Développement

```powershell
venv/bin/pytest              # tests du pont (machine de dev)
go test ./...                # supervision + bindings (dans win/)
go test -tags integration ./...   # intégration bout-en-bout (pont réel)
npm test -- run              # frontend (dans win/frontend/)
```

Le mode de travail : chaque brique est revue indépendamment avant d'être intégrée ;
les décisions de conception vivent dans [`doc/`](doc/) et les retours de terrain
dans `.brain/`.

## 🔒 Sécurité

- Le mot de passe du coffre ne passe **jamais** par argv ni dans les logs — uniquement
  dans le canal local entre l'app et le pont.
- Aucun port exposé au réseau : le partage téléphone n'écoute qu'en loopback
  (127.0.0.1, port éphémère) avec token Bearer régénéré à chaque partage — sans
  token, 401 avant tout contact avec SAM. Seul le tunnel chiffré E2E sort ; l'URL
  publique n'est pas un mot de passe (route devinable) : arrête le partage après usage.
- Les clés API restent dans le coffre chiffré ; l'app ne fait que déchiffrer en mémoire.
- Le backend n'a pas été modifié : ce qui marchait en CLI marche à l'identique.

## 🗺️ Feuille de route

- [x] **Phase 1** — chat, sessions, scrollback, multi-modèles, sécurité
- [x] **Phase 2 (partiel)** — [Browse](https://opencode.ai/product/browse) (l'agent pilote ton
  vrai navigateur avec tes logins, handoff 2FA), [OpenTunnel](https://opentunnel.xyz)
  (partage téléphone : code conservé mais **inactif sur Windows** — amont v0.7.0
  Unix-only vérifiée 2026-12-04 : aucun binaire Windows via npm/cargo/GitHub),
  [Hex](https://anoma.ly/hex) (dictée vocale locale : bouton micro, transcription insérée)
- [ ] **Phase 2 (reste)** — rien : phase 2 livrée (Browse-1 + Tunnel-1 + Hex-1)
- [ ] Paramètres (thème, modèle par défaut, gestion du coffre)

---

*© Marexsoft Corporation — agent personnel local : tes données restent sur ta machine.*
