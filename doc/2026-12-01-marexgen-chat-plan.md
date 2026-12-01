# MarexGen Phase 1 — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** App de chat Windows 11 (Wails/Go) pilotant `agent_chat.py` inchangé via un pont Python IPC, avec login coffre, streaming, scrollback OpenCode et sessions persistées.

**Architecture:** Go supervise un sous-processus Python (`src/bridge.py`) qui importe `agent_chat.py` et remplace à l'exécution ses symboles terminal (`Sortie`, `Rendu`, `proposer_suite`, `Surveillant`, `load_coffre`). IPC = JSON Lines sur stdin/stdout du sous-processus, lecteur IPC en thread annexe, tours exécutés dans le thread principal. Le frontend React (WebView2) consomme les événements via les bindings Wails.

**Tech Stack:** Go 1.27 + Wails v2 (WebView2), React/TypeScript + Vite, Python 3.13 (stdlib + open-interpreter/litellm/playwright/cryptography, pytest pour les tests).

**Spec:** `doc/2026-12-01-marexgen-chat-design.md` (à lire en entier — les décisions §2, §5, §7 font foi).

## Global Constraints

- Le projet n'est pas encore un dépôt git : **Task 1 commence par `git init` + `.gitignore`** (`marexgen.tar.gz`, `profil_agent/`, `node_modules/`, `__pycache__/`, `data/sessions/`, `logs/`, `coffre.enc` — le coffre ne doit jamais être commité).
- `agent_chat.py` et `navigateur.py` ne sont **jamais modifiés** (aucun commit ne touche ces fichiers).
- Le mot de passe du coffre ne passe **jamais** par argv ni par les logs (§7.6) — uniquement dans le canal IPC.
- UI et textes en **français**.
- Un seul tour `executer_tour` à la fois ; messages suivants mis en file (§7.5).
- Le transport IPC est local ; aucun port réseau ne doit être nécessaire en phase 1.
- Cible finale : Windows 11 ; les tests Python et Go sont **exécubles sur cette machine Linux** (wails/Windows build = Task 12, machine Windows).
- Nommage français pour les concepts métier, anglais pour l'infra technique, comme le code existant.

## Review Focus

1. **Mot de passe coffre faux** → l'app affiche l'erreur inline dans la carte de login et ne relance pas le pont en boucle. Test : Task 5 (bridge), Task 8 (Go), Task 10 (UI).
2. **Crash du pont pendant un tour** → relance auto, session active rechargée à l'état du dernier tour terminé, message informatif dans l'UI, jamais de crash muet. Test : Task 5, Task 7.
3. **Message envoyé pendant un tour** → mis en file, injecté avant le tour suivant, aucun tour concurrent. Test : Task 5.
4. **Longue sortie d'exécution** (des milliers de lignes de stdout) → événements throttlés côté pont, UI fluide, pas de flood IPC. Test : Task 3.
5. **Double démarrage / relance avec session ouverte** → `SESSION_OPENCODE` conservé, cache prompt préservé, pas de session dupliquée sur disque. Test : Task 4, Task 7.

---

### Task 1: Protocole IPC (framing JSON Lines)

**Files:**
- Create: `src/bridge_protocol.py`
- Test: `tests/bridge_protocol.py`

**Interfaces:**
- Produces: `encoder_ligne(objet: dict) -> bytes` (une ligne JSON + `\n`), `decoder_ligne(brut: bytes) -> dict` (lève `ValueError` si invalide), et la constante `VERSION_PROTOCOLE = 1`. Toute ligne est `{"name": str, **args}` ; les commandes Go→pont portent en plus `"id": int` (corrélation), le pont répond `{"name": "ok"/"erreur", "id": int, ...}`.

- [ ] **Step 1: Write the failing test** — assertions : `encoder_ligne({"name":"send","id":3,"text":"salut"})` produit une ligne valide terminée par `\n` et re-décodable à l'identique ; `decoder_ligne(b"garbage\n")` lève `ValueError` ; `decoder_ligne(b'{"name":"stop"}')` accepte l'absence de `id` (événement) ; une commande sans `name` lève `ValueError`.

- [ ] **Step 2: Run to verify it fails** — `pytest tests/bridge_protocol.py -v` → FAIL (module absent).

- [ ] **Step 3: Implement** `src/bridge_protocol.py` — encodage `json.dumps(..., ensure_ascii=False).encode()` + `\n`, décodage strict avec validation `name`.

- [ ] **Step 4: Run to verify it passes** — `pytest tests/bridge_protocol.py -v` → PASS.

- [ ] **Step 5: Commit** — `git add src/bridge_protocol.py tests/bridge_protocol.py && git commit -m "feat(bridge): protocole IPC JSON Lines"`

### Task 2: Sortie évènementielle (`SortieEvenements`)

**Files:**
- Create: `src/bridge_events.py`
- Test: `tests/bridge_events.py`

**Interfaces:**
- Consumes: `agent_chat.Sortie` (méthodes à surcharger : `ecrire`, `ligne`, `ligne_propre`, `prefixe`, `statut`, `effacer_statut` — lire agent_chat.py:338-396 pour les signatures exactes).
- Produces: classe `SortieEvenements(Sortie)` construite avec `emettre: Callable[[dict], None]`. Chaque appel méthode émet exactement un événement : `texte_delta {texte}`, `ligne {texte}`, `ligne_propre {texte}`, `prefixe {texte, prefixe}`, `statut {texte}`, `statut_efface {}`. Aucun `print`, aucune écriture stdout, aucun code ANSI.

- [ ] **Step 1: Write the failing test** — instancie avec un collecteur de list ; appelle les 6 méthodes ; assert que 6 événements sont collectés, qu'aucun ne contient `\x1b`, et que stdout n'a reçu **rien** (capture via `capsys`).

- [ ] **Step 2: Run to verify it fails** — FAIL (module absent).

- [ ] **Step 3: Implement** — sous-classe : `__init__(self, emettre)` ; chaque méthode émet puis ne fait rien d'autre.

- [ ] **Step 4: Run to verify it passes** — PASS.

- [ ] **Step 5: Commit** — `git commit -m "feat(bridge): SortieEvenements"`

### Task 3: Rendu brut + throttlage (patch `Rendu`)

**Files:**
- Create: `src/bridge_patches.py`
- Test: `tests/bridge_patches.py`

**Interfaces:**
- Consumes: `agent_chat.Rendu` (lire agent_chat.py:1005-1178 : `traiter(ch)` consomme le stream chunk par chunk et appelle `sortie.*`), `agent_chat.md_inline`.
- Produces: `appliquer_patches(agent_chat, emettre: Callable[[dict], None], etat_pont: dict) -> dict` retourne `{"desappliquer": Callable}` ; remplace module-level : `agent_chat.Rendu = RenduBrut`, `agent_chat.proposer_suite = proposer_suite_pont`, `agent_chat.Surveillant = SurveillantPont`, `agent_chat.load_coffre = load_coffre_pont`.
- Produces aussi : `RenduBrut` transmet le markdown **brut** (pas de `md_inline`, pas de boîtes `╔══`) via `sortie.*` ; le throttlage des `exec_output` (Review Focus 4) est ici : un `texte_delta`/`exec_output` émis à max **20/s** (les suivants sont cumulés puis flushés), implémenté comme buffer avec timer.

- [ ] **Step 1: Write the failing test** — (a) `RenduBrut.traiter()` sur un chunk contenant ` ``` ` + code + sortie n'émet **aucune** chaîne contenant `╔` ni `║` ni séquence `\x1b[` ; (b) envoyer 1000 deltas en <100 ms émet ≤ 20+1 événements et le dernier cumulé se termine par la fin du texte (aucune perte) ; (c) `desappliquer()` restaure les 4 symboles d'origine (`is` identité).

- [ ] **Step 2: Run to verify it fails** — FAIL.

- [ ] **Step 3: Implement** — lire d'abord `Rendu.traiter/ouvrir/fermer/contenu/terminer` et `proposer_suite` (agent_chat.py:1462-1467) et `Surveillant.run` (agent_chat.py:1468-1540) ; `proposer_suite_pont` émet `{"name":"suite_proposee"}` et **bloque** sur `threading.Event` débloqué par la commande `continue` (Task 5 injecte le callback via `etat_pont["continuer_event"]`) ; `SurveillantPont` = no-op (`demarrer`/`arreter` inoffensifs sans tty) ; `load_coffre_pont(mot_de_passe)` = `Fernet(gen_key(mot_de_passe)).decrypt(coffre.enc)` (utilise `agent_chat.gen_key`), lève `InvalidToken` sans `getpass` ni `sys.exit`.

- [ ] **Step 4: Run to verify it passes** — PASS.

- [ ] **Step 5: Commit** — `git commit -m "feat(bridge): patches terminal → événements"`

### Task 4: Sessions persistées

**Files:**
- Create: `src/bridge_sessions.py`
- Test: `tests/bridge_sessions.py`

**Interfaces:**
- Produces: classe `Sessions(dossier: str = "data/sessions")` avec méthodes : `creer() -> dict` (id = uuid4 hex, titre "", créé=now ISO, messages=[], historique=[], session_opencode=str(uuid4().hex)), `sauver(session: dict) -> None` (écrit `data/sessions/<id>.json`, atomique : `.tmp` puis `os.replace`), `lister() -> list[dict]` (id, titre, modifié, trié modifié desc), `lire(id) -> dict | None`, `renommer(id, titre)`, `supprimer(id)`, `titrer_automatiquement(session, premier_message)` → 60 premiers caractères du premier message utilisateur.
- Sémantique Review Focus 5 : `session_opencode` **est conservé** dans le JSON et réutilisé au chargement (le test le vérifie).

- [ ] **Step 1: Write the failing test** — pytest `tmp_path` : créer → id présent ; sauver/lire round-trip identique ; lister ordonné ; renommer/supprimer ; `titrer_automatiquement` tronque à 60 ; re-sauver une session lue ne change pas `session_opencode`.

- [ ] **Step 2: Run to verify it fails** — FAIL.

- [ ] **Step 3: Implement** — un fichier JSON par session, écriture atomique.

- [ ] **Step 4: Run to verify it passes** — PASS.

- [ ] **Step 5: Commit** — `git commit -m "feat(bridge): sessions persistées data/sessions"`

### Task 5: Boucle du pont (`src/bridge.py`)

**Files:**
- Create: `src/bridge.py`
- Test: `tests/bridge_boucle.py`

**Interfaces:**
- Consumes: Tasks 1–4 (`decoder_ligne`, `encoder_ligne`, `SortieEvenements`, `appliquer_patches`, `Sessions`), et depuis `agent_chat` : `construire_slots`, `extraire_cles`, `Etat`, `Voyant`, `executer_tour`, `appliquer_prompt`, `maintenance_contexte`, `configurer_interpreter`, `memoire_*`, `estimer_tokens`, `fenetre_utile`, `TOKENS_SYSTEME`, `CONTEXTE_MAX_UTILISE`, `SEUIL_COMPACTAGE`.
- Produces: `boucle(lecteur: Callable[[], dict | None], ecrivain: Callable[[dict], None], injection: dict) -> None` — boucle principale testable (lecteur/écrivain injectables ; le vrai main les branche sur stdin/stdout). `injection` permet aux tests de fournir un faux `interpreter` (objet avec `.messages` et `.chat(texte, display=False, stream=True)` qui yield des chunks), un faux `Fernet` et un faux `OpenInterpreter` import.
- Produces: point d'entrée `main()` (Task 12 l'appelle depuis `wails build` via le sous-processus `python src/bridge.py`).

Comportements **exigés** (chaque item = 1 test) :
- [ ] **Step 1: Write the failing tests** dans `tests/bridge_boucle.py` :
  - (a) **auth** : `authenticate` avec faux coffre qui lève `InvalidToken` → événement `auth_erreur` et pas de tour ; mot de passe correct → `auth_ok` (Review Focus 1).
  - (b) **tour** : `send "bonjour"` → appelle `executer_tour` avec la `SortieEvenements`, émet `tour_debut`/`tour_fin {meta}` ; le faux `.chat` yield des chunks qui apparaissent en `texte_delta`.
  - (c) **file** : deux `send` pendant un tour (lecteur fourni en liste) → le 2e est répondu `ok {file:true}` et exécuté **après** la fin du 1er, jamais en parallèle (Review Focus 3).
  - (d) **stop** : `stop` pendant un tour → pont appelle `etat.annule.set()` + `_thread.interrupt_main()` (même chemin que Surveillant — lire agent_chat.py:1501-1524 et copier les appels exacts), puis le patch `proposer_suite` émet `suite_proposee` ; `continue {valeur:true/false}` débloque.
  - (e) **checkpoint** : après `tour_fin`, `Sessions.sauver` a été appelé avec `interpreter.messages`, `historique`, `SESSION_OPENCODE` (Review Focus 2/5) ; au démarrage avec une session ouverte, le pont émet `session_chargee {titre}` après avoir rechargé les messages.
  - (f) **crash-reprise** : si `executer_tour` lève une exception inattendue → événement `erreur {message}` (pas de propagation), la session checkpointée reste celle du dernier tour terminé.
  - (g) **sessions/mémoire/contexte** : `list_sessions`, `open_session`, `rename_session`, `delete_session`, `new_session` (régénère `SESSION_OPENCODE` — comme le `/reset` du CLI), `memory_add/list/delete`, `context_info` (utilise `estimer_tokens`/`fenetre_utile`), `compact` (appelle `maintenance_contexte(force=True)`), `set_model {index}` (réordonne la liste slots comme `/modeles`).
- [ ] **Step 2: Run to verify it fails** — `pytest tests/bridge_boucle.py -v` → FAIL.
- [ ] **Step 3: Implement** — topologie imposée par la spec §7.4 : **lecteur IPC dans un thread**, boucle de tours dans le **thread principal** (`_thread.interrupt_main()` doit atteindre le tour). File de messages = `queue.Queue` ; injection d'un message file avant le tour suivant (comportement OpenCode §7.5). `main()` rebranche lecteur=stdin, écrivain=stdout, désactive l'écho des logs sur stdout.
- [ ] **Step 4: Run to verify it passes** — `pytest tests/bridge_boucle.py tests/bridge_patches.py -v` → PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat(bridge): boucle IPC complète"`

### Task 6: Go — module `win/` et supervision du pont

**Files:**
- Create: `win/go.mod`, `win/main.go` (squelette Wails minimal), `win/app.go`, `win/bridge/proc.go`, `win/bridge/ipc.go`, `win/bridge/supervisor.go`
- Test: `win/bridge/proc_test.go`, `win/bridge/supervisor_test.go`

**Interfaces:**
- Produces (`win/bridge`): `type Pont struct` ; `NouveauPont(cmdPython string, travailDir string) *Pont` ; `(p *Pont) Demarrer() error` ; `(p *Pont) Envoyer(cmd map[string]any) ` ; `(p *Pont) Evenements() <-chan map[string]any` ; `(p *Pont) Arreter()`. Superviseur : `type Superviseur struct` ; `(s *Superviseur) Demarrer()` relance le pont si le processus meurt (backoff 1s→2s→4s, max 5 tentatives) ; émet un événement Wails `pont:crash` avec compteur (Review Focus 2).
- `NouveauPont` lance `python src/bridge.py` avec `cmd.Dir = <racine projet>` ; argv **sans** mot de passe (Global Constraints).

- [ ] **Step 1: Write the failing tests** — `ipc_test` : encoder/décoder une ligne JSON de/vers un `bufio` factice ; `supervisor_test` : un processus qui meurt immédiatement (`sh -c "exit 1"`) est relancé, et un processus sain (`sh -c "sleep 30"`) ne l'est pas ; après 5 échecs, état `epuise` exposé pour l'UI.
- [ ] **Step 2: Run to verify it fails** — `go test ./...` (dans `win/`) → FAIL (packages absents).
- [ ] **Step 3: Implement** — lecture bufio.Scanner + `decoder` partagé ; writer mutex-protégé (un seul écrivain à la fois) ; goroutine de lecture → canal `Evenements()`.
- [ ] **Step 4: Run to verify it passes** — `go test ./...` → PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat(win): supervision du pont + IPC Go"`

### Task 7: Go — app Wails + bindings

**Files:**
- Modify: `win/main.go`, `win/app.go`
- Create: `win/wails.json`, `win/frontend/` (scaffold Vite React+TS, voir Task 8)

**Interfaces:**
- Consumes: Task 6 (`*Pont`, `*Superviseur`).
- Produces (bindings Wails, signatures exactes pour le frontend) :
  - `Authentifier(motDePasse string) Reponse` — envoie `authenticate`, attend `auth_ok`/`auth_erreur` (timeout 10s).
  - `EnvoyerMessage(texte string)`, `Arreter()`, `Continuer(valeur bool)`, `NouvelleSession()`, `ListerSessions() []SessionInfo`, `OuvrirSession(id string)`, `RenommerSession(id, titre string)`, `SupprimerSession(id string)`, `ListerMemoire()`, `Memoriser(texte string)`, `Oublier(n string)`, `ContexteInfo()`, `Compacter()`, `ListerModeles()`, `ChoisirModele(index int)`.
  - Événements Wails émis vers le frontend : préfixe `pont:` + nom d'événement IPC (`pont:texte_delta`, `pont:statut`, `pont:tour_fin {meta}`, …), sans bufferisation (Review Focus 4 : relais direct).

- [ ] **Step 1: Write the failing test** — test Go sur `app.go` : `Authentifier` avec un faux pont (interface `ConnexionPont` extraite pour testabilité) renvoie l'erreur sur timeout ; les méthodes passent bien le `id` de corrélation.
- [ ] **Step 2: Run to verify it fails** — FAIL.
- [ ] **Step 3: Implement** — `main.go` : créer `Pont`+`Superviseur`, `wails.Run` avec fenêtre `MarexGen` 1200×800, fond sombre ; relais événements dans une goroutine.
- [ ] **Step 4: Run to verify it passes** — `go test ./...` PASS **et** `go vet ./...` propre.
- [ ] **Step 5: Commit** — `git commit -m "feat(win): bindings Wails"`

### Task 8: Frontend — scaffold, thème, Login

**Files:**
- Create: `win/frontend/` (Vite + React + TypeScript ; dépendances : `react`, `react-markdown`, `remark-gfm`, `rehype-highlight`, `highlight.js`, `vitest`), `win/frontend/src/theme.css` (police **JetBrains Mono** embarquée localement — pas de CDN), `win/frontend/src/Login.tsx`, `win/frontend/src/wails.ts` (wrapper typé des bindings Task 7 + souscriptions `pont:*`).
- Test: `win/frontend/src/wails.test.ts`

**Interfaces:**
- Consumes: bindings Task 7 (noms exacts ci-dessus).
- Produces: `wails.ts` : `souscrire(nom: string, cb: (data: any) => void): () => void`, `app` (objet bindings) ; `theme.css` : variables couleur thème clair chat / thème sombre login (palette extraite des captures `chat.png`/`login.png`), tokens typo mono.

- [ ] **Step 1: Write the failing test** — `wails.test.ts` : `souscrire` enregistre/désenregistre (mock runtime Wails) ; Login affiche l'erreur inline quand `Authentifier` rejette (test de composant, mock `wails.ts`).
- [ ] **Step 2: Run to verify it fails** — `npm test -- run` → FAIL.
- [ ] **Step 3: Implement** — scaffold `npm create vite@latest`, Login fidèle à `login.png` (carte sombre centrée, logo `logo MarexGen (1).png` copié dans `win/frontend/src/assets/`, champ mot de passe, « Se connecter », erreur inline), puis navigation vers Chat après succès.
- [ ] **Step 4: Run to verify it passes** — `npm test -- run` PASS et `npm run build` OK.
- [ ] **Step 5: Commit** — `git commit -m "feat(frontend): thème + Login"`

### Task 9: Frontend — moteur scrollback (réducteur pur)

**Files:**
- Create: `win/frontend/src/scrollback/reducteur.ts`, `win/frontend/src/scrollback/AutoFollow.tsx`
- Test: `win/frontend/src/scrollback/reducteur.test.ts`

**Interfaces:**
- Consumes: événements `pont:` (Task 7/8).
- Produces: `scrollbackReducer(etat, evenement) -> etat` — état = `{ blocs: Bloc[], suiviAuto: boolean, nonVus: number }` ; `Bloc = { id, genre: "message"|"activite"|"meta", contenu, fige: boolean }`. Règles (spec §5) : un même bloc d'activité est **mis à jour en place** (par id) tant que non figé ; `tour_fin` fige le(s) bloc(s) ; scroll utilisateur → `suiviAuto=false` + comptage `nonVus` sur événements suivants ; retour au bas → `suiviAuto=true`, `nonVus=0`. Composant `AutoFollow.tsx` : conteneur scrollé, détecte le scroll manuel, bouton « Nouveau contenu ↓ (n) », touche Fin/Ctrl+Fin, molette.

- [ ] **Step 1: Write the failing tests** — (a) 3 `texte_delta` même bloc → 1 bloc, contenu concaténé ; (b) `tour_fin` → `fige:true` ; (c) delta après `utilisateurRemonte` → `nonVus` incrémenté, position non déplacée ; (d) `retourAuBas` → `suiviAuto:true`, `nonVus:0` ; (e) nouveau bloc d'activité pendant le gel s'ajoute en bas sans déplacer la vue.
- [ ] **Step 2: Run to verify it fails** — FAIL.
- [ ] **Step 3: Implement** — réducteur pur (aucun DOM) + composant.
- [ ] **Step 4: Run to verify it passes** — `npm test -- run` PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat(frontend): moteur scrollback OpenCode"`

### Task 10: Frontend — Chat complet

**Files:**
- Create: `win/frontend/src/Chat.tsx`, `win/frontend/src/components/Sidebar.tsx`, `win/frontend/src/components/Conversation.tsx`, `win/frontend/src/components/BarreSaisie.tsx`, `win/frontend/src/components/panneaux/{Memoire,Modeles,Contexte}.tsx`, `win/frontend/src/components/Accueil.tsx`
- Modify: `win/frontend/src/App.tsx` (routage Login→Chat)
- Test: `win/frontend/src/Chat.test.tsx`

**Interfaces:**
- Consumes: Task 8 (`wails.ts`), Task 9 (réducteur).
- Produces: rendu markdown des blocs message via `react-markdown`+`remark-gfm`+`rehype-highlight` (blocs de code colorés) ; ligne méta sous chaque réponse finale (`pont:tour_fin` → modèle · temps · tok/s · tokens ↑↓⇅ · coût, champs exacts de `tour_meta`) ; colonne gauche (logo robot, Sessions récentes, Mémoire, Modèles, Contexte, statut pont) ; Accueil avec cartes de raccourcis qui remplissent la barre de saisie ; sélecteur de modèle (`ListerModeles`/`ChoisirModele`) ; bouton Arrêter visible pendant un tour, puis panneau « continuer ou non » sur `pont:suite_proposee` ; badge de file d'attente (Review Focus 3).

- [ ] **Step 1: Write the failing tests** — `Chat.test.tsx` (mock `wails.ts`) : (a) `pont:texte_delta` apparaît dans la conversation ; (b) `tour_fin` affiche la ligne méta ; (c) mot de passe faux → retour Login avec erreur inline (Review Focus 1) ; (d) événement `pont:crash` → bandeau d'information (Review Focus 2).
- [ ] **Step 2: Run to verify it fails** — FAIL.
- [ ] **Step 3: Implement** — composants ci-dessus ; accent visuel TUI (mono dense, lignes fines) sur le thème clair des captures.
- [ ] **Step 4: Run to verify it passes** — `npm test -- run` PASS, `npm run build` OK.
- [ ] **Step 5: Commit** — `git commit -m "feat(frontend): chat complet"`

### Task 11: Intégration bout-en-bout (pont réel + app)

**Files:**
- Modify: `win/app.go` (câblage réel, fin des interfaces de test)
- Create: `requirements.txt` (open-interpreter, litellm, playwright, cryptography ; section dev : pytest), `scripts/dev-bridge.py` (lance le pont seul pour debug dans un terminal)

**Interfaces:**
- Consumes: tout ce qui précède.

- [ ] **Step 1: Write the failing test** — test Go `integration_test.go` (taggué `//go:build integration`) : lance le pont réel avec `lecteur`/`écrivain` via pipes, `authenticate` (coffre de test généré par `setup_coffre.py` dans un tmp), `send "dis bonjour"` avec un faux modèle → reçoit `tour_fin` avec méta ; kill le processus → le superviseur relance → `session_chargee` arrive avec le même titre (Review Focus 2/5).
- [ ] **Step 2: Run to verify it fails** — `go test -tags integration ./...` → FAIL.
- [ ] **Step 3: Implement** — câblage + correctifs découverts (attendus : signaux Windows, encodage UTF-8 du stdout Python : forcer `PYTHONIOENCODING=utf-8` et `sys.stdout.reconfigure(errors="replace")`).
- [ ] **Step 4: Run to verify it passes** — PASS + `pytest tests/ -v` PASS + `go test ./...` PASS + `npm test -- run` PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: intégration bout-en-bout phase 1"`

### Task 12: Build Windows + handoff

**Files:**
- Create: `scripts/build-windows.ps1` (à exécuter **sur la machine Windows 11** : `wails build`, copie du `.exe`, vérif présence Python + `pip install -r requirements.txt` + `playwright install chromium` avec messages d'erreur clairs dans l'UI sinon), `doc/2026-12-01-marexgen-notes-build.md`
- Modify: `.brain/memory.md` (notes consolidées : pièges découverts, procédure de build)

**Interfaces:**
- Produces: `.exe` signé non requis, lancé en double-clic.

- [ ] **Step 1: Écrire le script + notes** (aucun test automatisable ici — machine Windows requise ; l'installer Wails CLI/mingw sur cette machine Linux exige l'accord explicite de l'utilisateur, sinon build sur la machine Windows).
- [ ] **Step 2: Vérifier ce qui est vérifiable ici** — `go build ./...` + `go vet ./...` + `npm run build` PASS.
- [ ] **Step 3: Commit** — `git commit -m "chore: build windows + notes"`

---

## Auto-review (fait à l'écriture)

- **Spec coverage** : §3 (Tasks 5-7), §4.1 (Task 8), §4.2 (Tasks 8-10), §5 (Task 9), §7.1 (Tasks 1, 6), §7.2 (Task 4), §7.4 (Task 5-d), §7.5 (Task 5-c), §7.6 (Tasks 5-a, 6, 7), §7.7 (Tasks 4, 5-e, 6, 7, 11), §7.8 (Tasks 4, 5-e). §6 phase 2 : hors périmètre (plan séparé à venir).
- **Noms cohérents** entre Interfaces des Tasks 1→11 vérifiés (emettre/decoder_ligne/SortieEvenements/appliquer_patches/Sessions/Pont/Superviseur/souscrire/scrollbackReducer).
- **Review Focus** : chaque ligne a son test dans la tâche propriétaire (1→5-a/8/10 ; 2→5-e/6/7/10-d/11 ; 3→5-c/10 ; 4→3-b/7 ; 5→4/5-e/11).
