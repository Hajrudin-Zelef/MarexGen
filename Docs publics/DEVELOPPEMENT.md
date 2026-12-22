# Développement — MarexGen

Guide du contributeur : environnement, commandes, conventions et règles du
dépôt. Architecture : `ARCHITECTURE.md`.

---

## 1. Environnement

### Linux / machine de dev

```bash
# Python (venv) — le pont + les tests Python
python -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/pytest -q              # tests du pont

# Go (supervision + bindings) — dans win/
cd win
go build ./...
go vet ./...
go test ./...                    # unitaires
go test -tags integration ./...  # pont réel sur pipes

# Frontend (React/TS strict) — dans win/frontend/
cd win/frontend
npm install
npm test -- run                  # Vitest
npm run build                    # tsc -b && vite build
npm run lint                     # oxlint
```

### Windows 11 (build réel)

Voir `INSTALLATION.md` : `scripts\build-windows.ps1` (option `-Venv`).
Les tests Go et frontend sont les mêmes ; `go test -tags integration` fait
rouler le vrai pont.

## 2. Règles du dépôt (non négociables)

- **`agent_chat.py` / `navigateur.py` : jamais modifiés.** Une seule exception
  documentée : la lecture dual v1+v2 du coffre (dual-read), ajoutée sur GO
  propriétaire 2026-12-04 et testée bit-identique pour v1. Tout autre changement
  backend nécessite un nouveau GO explicite.
- Le pont **monkeypatche** à l'exécution (`src/bridge_patches.py` et
  `src/bridge_modeles.py`) — c'est le seul endroit où l'app différencie son
  comportement du CLI.
- **`win/frontend/dist/` est versionné** (embarqué dans l'exe) : après un
  build local, vérifie le diff avant commit ; fais `git restore win/frontend/dist`
  avant un `git pull` si tu veux la version du dépôt.
- **Aucun secret ni donnée perso dans le dépôt** : pas de `coffre.enc`, pas de
  `data/sessions/`, pas de clés dans les docs. Les docs internes vivent dans
  `Docs Prive/` (ignoré de git).
- Le mot de passe du coffre ne passe **jamais** en argv ni dans les logs
  (IPC uniquement).
- UI en français ; commits conventionnels (`feat(bridge):`, `fix(win):`,
  `chore:`…) ; identité de commit `Sam <sam@marexgen.local>`.

## 3. TDD et revue

- **Test d'abord** : écrire le test, le voir échouer (rouge), implémenter le
  minimum (vert), puis refactorer. Voir `verification-before-completion`
  avant toute déclaration « terminé ».
- Chaque brique est revue indépendamment ; les décisions de conception vivent
  dans `Docs Prive/historique/` (conception, plans) et les retours dans
  `Docs Prive/MEMOIRE-IMPLEMENTATION.md`.
- Tests : `tests/` (Python, miroir des modules + harnais Pont — toujours
  `p.fermer()`), `win/*_test.go`, `win/frontend/src/*.test.tsx`.

## 4. Vérifications de fin de tâche

```bash
venv/bin/pytest -q
cd win && go build ./... && go vet ./... && go test ./...
cd win && go test -tags integration ./...
cd win/frontend && npm test -- run && npm run build && npm run lint
```

L'ensemble doit être vert. Un échec préexistant doit être signalé par nom dans
le rapport de fin de tâche (jamais ignoré).

Le même contrôle tourne **automatiquement sur GitHub** à chaque push sur `main`
(Actions, `.github/workflows/ci.yml`) : pytest, `go vet` / `go test` /
`go test -race` / intégration, et Vitest + lint + build frontend. Si un run échoue
en apparence sur un test de délai du package `win`, relance-le une fois avant de
conclure à un bug.

## 5. Arborescence

| Chemin | Rôle |
|---|---|
| `agent_chat.py`, `navigateur.py` | backend CLI (gelé, voir règle) |
| `src/` | pont Python (IPC, patches, sessions, mémoire, réglages, modèles, coffre) |
| `win/` | app Wails : Go (supervision, bindings, partage, dictée) + `frontend/` React |
| `tests/` | tests Python du pont |
| `scripts/` | `build-windows.ps1`, `assembler-portable.ps1`, `dev-bridge.py`, `convertir-coffre-v2.py` |
| `.github/workflows/ci.yml` | contrôle automatique GitHub (pytest, Go, Vitest) |
| `Docs publics/` | docs publiques (installation, guide, architecture…) |
| `Docs Prive/` | docs internes (ignoré de git) |
| `.brain/` | mémoire projet de l'agent (public) ; détails internes dans `Docs Prive/` |
| `data/` | sessions, mémoire, réglages, vocaux (locaux, non versionnés) |

## 6. Outils d'agent

- `AGENTS.md` : protocole de skills obligatoire (privé, ignoré).
- `.agent/skills/` : skills ECC.
- `.operator/` : mémoire Operator (privée, ignorée).

---

*Voir aussi : `ARCHITECTURE.md`, `SECURITE.md`, `ROADMAP-STATUT.md`.*
