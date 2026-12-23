# <img src="Docs publics/assets/logo-marexgen.png" alt="MarexGen" width="280"/>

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
│  MarexGen.exe                │  JSON  │  src/bridge.py (pont)   │
│  Go + Wails (WebView2)       │ ◄────► │  importe le backend     │
│  interface de chat React/TS  │  Lines │  quasi inchangé         │
└──────────────────────────────┘        └───────────┬─────────────┘
                                                    │ import
                                          ┌─────────▼─────────────┐
                                          │  agent_chat.py        │
                                          │  navigateur.py        │
                                          │  (le cerveau, tel quel)│
                                          └───────────────────────┘
```

- **Un seul `.exe`** à lancer — le pont Python démarre, est surveillé et relancé
  automatiquement en cas de crash (conversation restaurée, jamais perdue).
- Le CLI reste utilisable à l'identique, en parallèle.
- Exception documentée : la lecture dual v1+v2 du coffre est la seule zone où
  `agent_chat.py` est différent du CLI (testée octet-à-octet pour v1).

## ✨ Ce que tu as dans la fenêtre

| | |
|---|---|
| 💬 **Chat streaming** | réponses en direct, code écrit sous tes yeux, sortie d'exécution intégrée, ligne méta (modèle · temps · tokens · cache · coût), étapes lisibles (3 dernières lignes de sortie) et arrêt net en 15 s |
| 🗂️ **Corpus de documents** | tes PDF/Word/Markdown rangés dans 5 tiroirs, indexés automatiquement ; l'agent cite fichier + page, cartes de comparaison avec images et sources |
| ✅ **Tâches & résumé du matin** | liste de tâches dans l'app + résumé quotidien (bulle, une fois par jour après 6 h) |
| 🔔 **Rappels & raccourci** | rappels avec bulles Windows (rattrapés si l'app était fermée) ; raccourci global **Ctrl+Espace** (réglable) |
| 🪟 **Fenêtre compacte / icône tray** | panneau étroit toujours au premier plan, zoom 70–160 %, transparence, barre mini automatique, icône près de l'horloge + démarrage automatique |
| 🧵 **Scrollback façon OpenCode** | blocs d'activité mis à jour sur place, suivi auto, gel de la vue si tu remontes, indicateur « nouveau contenu ↓ », blocs de code longs pliables |
| 🗂️ **Sessions persistées** | sauvegardées après chaque tour, rouvrables avec tout le contexte, renommables, supprimables ; reprise après actualisation |
| 🧠 **Mémoire** | mémoire **par session**, consultable et modifiable depuis l'app |
| 🤖 **Multi-modèles avec bascule auto** | prioritaire choisi, les autres en secours — groupés par fournisseur (OpenRouter / DeepSeek / OpenCode Go) |
| ⚙️ **Paramètres** | 11 sections : thème + 7 palettes, permissions, navigateur, dictée/vocal, API et modèles, compétences, crédit, coffre, FAQ, connecteurs, remote |
| 🗣️ **Dictée & vocal** | transcription locale via Hex (bouton micro) ou envoi du vocal à SAM |
| 🌐 **Browse** | l'agent pilote ton vrai navigateur (logins, handoff 2FA) quand le binaire `browse` est installé |
| 📱 **Partage téléphone** | serveur loopback + jeton ; **limité à Windows à cause d'OpenTunnel Unix-only** |
| 🔐 **Coffre chiffré** | clés API dans un coffre Fernet local (v2 scrypt) ; jamais en ligne de commande, jamais dans les logs |
| 🖥️ **Zéro terminal** | le pont est invisible ; Chromium s'ouvre quand une tâche le demande |

## 🚀 Installation

Deux parcours documentés à la main dans **[`Docs publics/INSTALLATION.md`](Docs%20publics/INSTALLATION.md)** :

1. **Build depuis les sources** (Git, Go ≥ 1.27, Wails, Python 3.10–3.12,
   Node.js LTS) → `scripts\build-windows.ps1` → `win\build\bin\MarexGen.exe`.
2. **Bundle portable** (PC destinataire sans toolchain) :
   `scripts\assembler-portable.ps1` → dossier autonome à copier et lancer.

Raccourci de la voie A :

```powershell
gh repo clone Hajrudin-Zelef/MarexGen
cd MarexGen
powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1
cd "C:\chemin\MarexGen"            # racine du projet comme répertoire courant
.\win\build\bin\MarexGen.exe
```

Premier lancement : création du coffre dans l'UI + saisie d'au moins une clé API.

## 🗂️ Documentation

| Document | Rôle |
|---|---|
| [`Docs publics/INSTALLATION.md`](Docs%20publics/INSTALLATION.md) | Installer / builder / mettre à jour / désinstaller |
| [`Docs publics/GUIDE-UTILISATEUR.md`](Docs%20publics/GUIDE-UTILISATEUR.md) | Fonctionnalités, panneaux, commandes slash |
| [`Docs publics/ARCHITECTURE.md`](Docs%20publics/ARCHITECTURE.md) | Composants, IPC, flux de données |
| [`Docs publics/DEVELOPPEMENT.md`](Docs%20publics/DEVELOPPEMENT.md) | Contribuer : tests, build, conventions |
| [`Docs publics/SECURITE.md`](Docs%20publics/SECURITE.md) | Coffre, clés, partage, limites |
| [`Docs publics/DEPANNAGE-FAQ.md`](Docs%20publics/DEPANNAGE-FAQ.md) | Erreurs classiques et solutions |
| [`Docs publics/ROADMAP-STATUT.md`](Docs%20publics/ROADMAP-STATUT.md) | État livré / limites connues / suite |

> Les docs internes (conception, plans, runbooks, mémoire d'implémentation)
> vivent dans `Docs Prive/`, **ignoré de git** — jamais publié.

## 🗂️ Structure du dépôt

| Dossier | Rôle |
|---|---|
| `agent_chat.py`, `navigateur.py` | backend CLI (gelé — le pont l'importe) |
| `src/` | le pont Python : IPC, événements, monkeypatchs, sessions, mémoire, réglages |
| `win/` | app Windows : Go (supervision, bindings, partage, dictée) + `frontend/` React/TS |
| `tests/` | tests Python du pont (+ intégration Go dans `win/bridge/`) |
| `scripts/` | build Windows, assemblage portable, outils coffre/pont |
| `Docs publics/` | documentation publique (versionnée) |
| `Docs Prive/` | documentation interne (ignorée) |
| `data/` | sessions, mémoire, réglages, vocaux (locaux, non versionnés) |
| `coffre.enc` | secrets chiffrés (local, **jamais versionné**) |

## 🛠️ Développement

```bash
venv/bin/pytest                     # tests du pont (machine de dev)
cd win && go test ./...             # supervision + bindings
cd win && go test -tags integration ./...
cd win/frontend && npm test -- run  # frontend
cd win/frontend && npm run build && npm run lint
```

Le mode de travail : chaque brique est revue indépendamment avant intégration ;
les décisions vivent dans `Docs Prive/historique/`, l'état dans
`Docs publics/ROADMAP-STATUT.md`.

## 🔒 Sécurité

- Le mot de passe du coffre ne passe **jamais** par argv ni dans les logs —
  uniquement le canal local entre l'app et le pont.
- Clés API dans le coffre chiffré (Fernet, v2 scrypt + sel, lecture v1/v2) ;
  jamais affichées dans l'application.
- Aucun port exposé au réseau : partage loopback + jeton régénéré ; sans jeton,
  401 avant tout contact avec l'agent.
- Les permissions sont des **consignes par tour**, pas un sandbox OS — détail
  et limites dans `Docs publics/SECURITE.md`.

## 🗺️ État du projet

L'état livré, les limites connues (OpenTunnel Unix-only, Browse optionnel,
exe non signé) et la suite sont dans
[`Docs publics/ROADMAP-STATUT.md`](Docs%20publics/ROADMAP-STATUT.md).

---

*© Marexsoft Corporation — agent personnel local : tes données restent sur ta machine.*
