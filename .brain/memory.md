# Mémoire MarexGen — notes consolidées (implémentation phases 1+2)

Dernière mise à jour : phase 2 livrée (2026-12-04, commits jusqu'à `546f48e`). Sources de vérité : le code
(`src/bridge*.py`, `win/`), la conception (`doc/2026-12-01-marexgen-chat-design.md`,
décisions §2/§5/§7 font foi) et ce fichier. Ce document = ce que le code ne dit
pas tout seul (contrats croisés, pièges, procédures).

## État livraison phase 1 (2026-12-02)

- Revue finale de branche : merge-ready (§7.6 ré-auth automatique implémentée, les 7
  findings de la vague finale traités avec tests couvrants). Ledger des revues SDD
  supprimé avec l'espace de travail ; l'historique des décisions vit dans les commits.
- Dépôt : **git SHA-256** (aligné sur le remote GitHub 2026), branche `main`, remote
  `origin = github.com/Hajrudin-Zelef/MarexGen` (privé). Conversion SHA-1→SHA-256 via
  fast-export|fast-import ; le `.git` SHA-1 d'origine est en sécurité dans
  `/tmp/opencode/git-sha1-backup` (jetable une fois le push validé sur Windows).
- Prochaine étape = le build réel sur la machine Windows : `scripts/build-windows.ps1`
  (détails dans `doc/2026-12-01-marexgen-notes-build.md`). Phase 2, ordre du
  propriétaire (2026-12-02) : **Browse → OpenTunnel → Hex** (modèle local écarté, §6 du design).

## Retours du premier test réel (Windows, 2026-12-02)

- **Ça marche** : streaming, méta complète (tokens/cache/coût), pont réel, DeepSeek.
- **Piège réel résolu** : `setuptools>=81` n'a plus `pkg_resources` (requis par
  open-interpreter 0.4.x) → `setuptools<81` désormais dans requirements.txt.
  Épinglage complet (2026-12-04) : `playwright==1.65.3` + `cryptography==51.0.1`
  aux côtés de `open-interpreter==0.4.3` / `litellm==1.83.0`.
- **Le pont démarre LENTEMENT au 1er lancement** (>10 s, imports + antivirus) →
  Authentifier retente ~60 s au lieu d'échouer à 10 s (app.go).
- **Ajouts UI (passe post-test)** : refresh de la liste sessions au tour_fin ;
  bloc profil (avatar SAM + déconnexion, style Cetas) en bas de colonne ;
  déconnexion = oubli du mot de passe retenu (le pont reste authentifié,
  choix documenté) + retour à l'écran de connexion.
- **WinError 5 au checkpoint (réel, corrigé)** : l'UI rafraîchissait sa liste
  de sessions à tour_fin pendant que le pont écrivait le replace → Accès
  refusé. Corrigé en double : checkpoint AVANT l'émission de tour_fin
  (src/bridge.py) + retries PermissionError dans Sessions.sauver
  (4 × 100 ms, src/bridge_sessions.py). L'événement « checkpoint impossible »
  reste l'ultime filet.
- **Leçon test** : un test de harnais `Pont` qui ne ferme pas le pont
  (`p.fermer()` = EOF) laisse les patches appliqués (leak vers
  bridge_patches) — toujours fermer, même si les tests passent.
- **Paramètres** : plan dans `doc/2026-12-02-marexgen-parametres-plan.md`
  (source d'inspiration validée : `internal/web/settings.go` de Cetas Lite,
  copie locale `/home/sam/cetas-lite/`). 11 modules, 4 lots + slash ;
  permissions = consigne stricte par tour (pas de sandbox OS sans toucher au
  backend — honnêteté requise dans l'UI et la FAQ). Module terminé.
  - **Lot 1 livré (2026-12-02)** : socle `src/bridge_settings.py`
    (`data/parametres.json`, défauts si absent/corrompu/non-UTF-8, liste blanche,
    valeurs hors liste → défaut, atomique + retries), IPC `settings_get` /
    `settings_set` (clé inconnue → erreur, skills filtrés/élagués sur
    `.agent/skills`, modèle prioritaire revalidé/persisté à l'auth), bindings Go
    `ParametresLire` / `ParametresEcrire`, panneau multi-sections
    (`Parametres.tsx`), thème sombre complet du chat + 7 palettes + hljs dark,
    barre : globe et bouclier de permission initialisés depuis les réglages et
    persistés. Contrat de lecture : `settings_get` répond même sans
    authentification et porte `source="lecture"` (les réponses `settings_set`
    portent `source="ecriture"` — l'UI distingue une lecture périmée d'une
    écriture validée) ; côté Go, `ParametresLire` rend `nil` si le pont ne
    répond pas (jamais des défauts fabriqués), l'UI démarre sur
    `parametresAmorce()` (défauts + miroirs localStorage).
  - **Frontend, pièges traités** : miroirs localStorage `marexgen:theme` /
    `marexgen:palette` pour peindre avant la réponse IPC (pas de flash) ;
    une lecture initiale périmée n'écrase jamais une action utilisateur ;
    écritures `settings_set` sérialisées (la dernière action gagne) ; les
    `pont:erreur` de commande (avec `id`) ne débloquent pas la barre d'un tour
    en cours (seules les erreurs de tour sans id le font).
  - **Lot 2 livré** : consignes APP injectées à chaque tour (mode Chat, permission,
    web, skills) ; modèle prioritaire réordonné à l'auth (sans écraser un choix
    manuel `set_model`) ; volet de confirmation d'écriture (porte `RenduBrut`
    AVANT exécution — prouvé sur open-interpreter 0.4.3 : chunks code pendant le
    stream, `confirmation`, puis `computer.run` — `semble_ecriture`, élévation
    lecture/chat → écriture/agent persistée côté lecteur, « autoriser cette
    session » en RAM) ; sections API (fournisseurs/clés/prioritaire) et Compétences
    réelles (`skills_list`) ; menu « + » alimenté par les skills du pont.
    Échecs/hangout du gate couverts par tests (refus, session, reset, élévation).
  - **Lot 3 livré** : suivi local des dépenses (`depenses`, total + session) ;
    section Crédit API ; Coffre (`coffre_statut`, jamais les clés) + FAQ statique
    (volet, permissions, navigateur, prompt) ; réglage Navigateur (chromium =
    embarqué visible actuel / chrome / edge, détection `navigateurs`, consigne
    « navigateur.py plutôt que scraping en code » — le kernel étant un processus
    séparé, aucun patch runtime ne peut y injecter le canal : honnête) ;
    prompt mesuré (`systeme_reel` dans Contexte) + souvenirs plafonnés
    (`prompt_compact`, repli complet) — base open-interpreter et PROMPT_SYSTEME
    intacts.
  - **Lot 4 livré** : 17 commandes slash (`slash.ts` : registre + parseur),
    autocomplétion clavier dans la barre, exécution locale (bindings existants,
    panneau Aide, erreur visible si inconnue, `//` littéral), sortie via
    `runtime.Quit` (aucun changement Go). `connect`/`thinking` hors périmètre
    (décision propriétaire).
  - **Mémoire par session livrée** : `data/memoires/<id>.txt` (store
    `bridge_memoires.py`), redirection FICHIER_MEMOIRE aux bascules, global
    archivé daté (une fois, marqueur), suppression avec la session, commande
    `memory_count` + binding `CompterMemos`. UI : Oublier en deux temps
    (Échap/blur annulent), volet suppression avec compteur (nouvelle vierge si
    active supprimée), Paramètres en modale centrée (overlay/Échap/clic).
  - **UI premium** (`win/frontend/src/effets.css`, chargé après `theme.css`) :
    couche CSS pure — transitions, entrées (blocs, panneau, modale, carte login),
    overlay modale flouté, micro-interactions boutons/cartes, pastille qui respire,
    halo de génération sur le texte vivant (dégradé blanc ↔ `--accent` animé +
    fondu d'opacité, `en-generation` sur `.flux` pendant le tour),
    `prefers-reduced-motion` coupe tout. Convention : effets globaux ici, jamais
    dans les CSS de composants.
  - `data/parametres.json` et `data/memoires/` sont des fichiers d'exécution
    (gitignorés), jamais des secrets : aucune valeur du coffre n'y transite.
    `skills_disponibles()` rend `None` si le dossier est momentanément illisible
    (verrou Windows) — jamais `[]` — pour ne pas effacer les skills actifs à
    l'écriture d'une autre clé.

## Contrats clés

### IPC pont (JSON Lines, `src/bridge_protocol.py`, `win/bridge/proc.go`)
- Une ligne = `{"name": str, **args}` UTF-8, `\n` final. Commandes Go→pont
  portent `id` (corrélation) ; réponses `{"name": "ok"/"erreur"/..., "id": ...}` ;
  événements purs sans `id`. `VERSION_PROTOCOLE = 1`.
- Corrélation : **l'App Go pose l'id de TOUTES ses commandes** (compteur
  `App.compteur`) — `bridge.Pont` a un compteur interne (1,2,…) qu'il ne faut
  JAMAIS laisser poser : collision possible (règle documentée dans
  `win/app.go:poserID`). Le pont n'analyse pas `id` entrant.
- `decoderLigne` Go ignore les lignes illégales (survit) ; `lire` tue le
  processus sur `bufio.ErrTooLong` (pas de resynchro possible → kill avant de
  publier la fin, sinon le superviseur relancerait un doublon).
- `Evenements()` n'est JAMAIS fermé par bridge (contrat de fermeture Task 6/7) :
  le relais Go sort sur le canal de fin de l'App, pas sur la fermeture.
- `Envoyer` sans pont vivant = silencieux (choix Task 6) ; `appeler` répond
  erreur locale après 10 s (`delaiAppelDefaut`).
- Réponses discriminantes (fix revue) : `ok {renomme:<id>}`, `ok {supprime:<id>}`
  — le frontend refresh à la réception, pas à la résolution du binding.

### Événements `pont:*` (relais 1:1 : `pont:` + nom IPC, payload tel quel)
- Flux : `texte_delta` (throttlé 20/s), `exec_output` (20/s), `ligne`,
  `ligne_propre`, `prefixe`, `statut`, `statut_efface` (Voyant ~8/s, voulu),
  `tour_debut`, `tour_fin {meta}`, `session_chargee {titre, messages}`,
  `suite_proposee`, `erreur`, et `pont:crash {tentative}` (superviseur).
- `tour_fin {meta}` (ruling Task 5, spec §4.2) : `repondu`, `code_execute`,
  `temps`, et si le backend les expose : `modele`, `tokens_entree/sortie/total`,
  `cache`, `cout` — absents sinon.
- `session_chargee` porte le transcript rejouable : user/assistant uniquement,
  contenus extraits via `agent_chat.contenu_texte` (chunks dict `{"text": …}`
  joints), contenus vides exclus (§7.2 fix B).

### Sessions (`src/bridge_sessions.py`, `data/sessions/*.json`)
- JSON : `{id: hex uuid, titre, créé, modifié, messages, historique,
  session_opencode}`. Écriture atomique `.tmp` → `os.replace`. `lister()` :
  `{id, titre, modifié}` triés modifié décroissant ; ignore les fichiers non
  session. `session_opencode` conservé tel quel à chaque save/load (§7.8) —
  c'est l'identité de session Open Interpreter.
- Checkpoint **par tour** (§7.7) : `messages` + `historique` + `session_opencode`
  après chaque `tour_fin` ; au pire le tour interrompu est perdu, jamais la
  conversation. Titre auto au premier tour. Au (re)démarrage, la session la plus
  récente est rechargée + `session_chargee` émis.
- `open_session`/`new_session`/`delete_session`/`compact` sont sérialisés à
  travers `file_tours` (jamais depuis le thread lecteur) : mutation de la
  conversation partagée pendant un tour corromprait le checkpoint.
  `list_models` est une lecture pure, thread lecteur, course bénigne assumée
  (comme `set_model` qui mute déjà `etat.slots`).
- `stop` : même chemin que le Surveillant CLI (`etat.t_annule` + `annule.set()`,
  `interrupt_main()` seulement en phase exec). `continue {valeur}` : lève
  `etat_pont["continuer_event"]` créé/effacé avant chaque tour.

### Couche monkeypatch (`src/bridge_patches.py`)
- Remplace 4 symboles de `agent_chat` : `Rendu`→`RenduBrut` (markdown brut,
  sans ANSI/boîtes ; code → fences), `proposer_suite`→`proposer_suite_pont`
  (émet `suite_proposee`, bloque sur `continuer_event`), `Surveillant`→no-op
  (l'arrêt = commande `stop`), `load_coffre`→`load_coffre_pont(mot_de_passe)`
  (lève `InvalidToken` si mauvais mot de passe ; pas de getpass/exit/print).
- Throttle `ThrottleTexte` : 1re émission d'une salve immédiate, ensuite
  buffer+minuteur 50 ms, `vider()` flushe sans perte ; `annuler()` (tour avorté,
  desappliquer) jette sans émettre. WeakSet `_THROTTLES_ACTIFS` purgé à
  `desappliquer()`.
- **Piège non-LIFO (anomalie Task 7, parkée)** : `_EMETTEUR` est un global
  module. Deux ponts simultanés dans un même processus Python (tests) → le
  2e `appliquer_patches` écrase `_EMETTEUR`, et le `desappliquer` du 1er le met
  à None pendant que le 2e tourne encore (exec_output retombe silencieusement
  sur sortie.ecrire). En prod : invariant pont unique garanti par le superviseur
  — hazard de tests seulement. Fix promis dans la vague de revue finale.

### Superviseur (`win/bridge/supervisor.go`)
- 5 tentatives max (`tentativesMax`), backoff 1 s → 2 s → 4 s plafonné ;
  chaque échec publie le compteur sur `Crashes()` (→ `pont:crash`) ; au 5e :
  état `epuise` (échec définitif, plus de relance). Arrêt volontaire ≠ crash.
  Erreur de lancement (binaire absent) comptée comme crash.

### Backend
- `agent_chat.py` / `navigateur.py` : JAMAIS modifiés. `src/bridge.py` importe
  le backend et monkeypatch ses symboles terminal ; `cmd.Dir` = racine projet ;
  `PYTHONIOENCODING=utf-8` forcé (stdout = pipe → sinon codepage locale sous
  Windows). Coffre : mot de passe jamais en argv ni dans les logs.
- Surcharge de modèles (`src/bridge_modeles.py`, branchée par `bridge_patches`) :
  le pont remplace l'ancien slug OpenRouter `deepseek/deepseek-v4.1-flash` par
  `deepseek/deepseek-v4.1-flash-1214` et pose le tarif 1214
  (0,034 / 0,009 / 0,46 $/M) ; `desappliquer` restaure liste + `PRIX`.
  DeepSeek direct (`deepseek-flash`) et OpenCode Go (`deepseek-v4.1-flash`)
  servent déjà la version 1214 — inchangés.

## Contrat build (Task 12)

- Wails **v2.17.1** épinglé (`win/go.mod`). `wails build` = sur la machine
  Windows via **`scripts/build-windows.ps1`** (idempotent, messages français ;
  vérifie Go/Wails/npm/Python, pip requirements, Chromium si absent, npm build,
  wails build). Option `-Venv` → venv `.venv/` à la racine.
- **Sans les tags `desktop,production`** (posés par `wails build`), `wails.Run`
  renvoie une erreur au lancement — comportement voulu de Wails v2 : c'est ce
  qui permet `go build ./...` / `go vet ./...` sur la machine Linux sans
  webkit2gtk. Ne jamais lancer un exe d'un simple `go build` (stub).
- Sortie : `win/build/bin/MarexGen.exe` (wails.json `outputfilename`).
- **Lancement** (doc propriétaire : `doc/2026-12-01-marexgen-notes-build.md`) :
  flags `-python` (défaut `python src/bridge.py`, forme quotée shell pour
  chemins avec espaces — convention figée `decouperCommande`) et `-travail`
  (défaut `.` → lancer l'exe avec la racine du projet comme répertoire courant ;
  raccourci « Démarrer dans » ou `-travail` explicite).
- Vérifications locales (Linux) : `venv/bin/pytest -q` (racine), `go build ./...`
  + `go vet ./...` + `go test ./...` (win/), `npm run build` + `npm test -- run`
  (win/frontend). Tests intégration Go = pont réel sur pipes (Task 11).

## File phase 2 (dans l'ordre de la conception §6)

1. **Browse — livré Browse-1 (2026-12-02)** : vrai navigateur via le binaire
   `browse` (MCP + extension) + repli Playwright honnête. `src/bridge_browse.py`
   (détection `statut_browse` sans crash, consignes CLI exactes : `browse status`
   d'abord, `navigate`, `snapshot`, `click/fill/type`, `handoff` + Continue humain,
   `allowedOrigins`/`readOnly` en garde-fous, jamais de captcha résolu par SAM ;
   absent → repli `navigateur.py`/channel + piste d'install Windows) ; IPC
   `browse_statut` + binding Go `BrowseStatut` ; consigne par tour branchée sur
   `shutil.which("browse")` (pas de subprocess par tour) ; panneau Paramètres →
   Agent : statut Browse (non installé / relais injoignable / appairé) avec aide
   install (`irm ...install.ps1 | iex`, extension, `browse pair`) et note honnête
   Smart App Control (binaire non signé, repli Chromium). Limite connue : pas
   d'allowlist persistée côté pont (la consigne impose `allowedOrigins` par appel).
   (b) complet (pont = client MCP direct) : non requis — le CLI couvre le besoin.
2. **OpenTunnel — livré Tunnel-1 (2026-12-02)** : partage du
   chat vers le téléphone. `win/partage/` (Tunnel : détection binaire + `route
   add/remove` + parse URL, exécuteur injectable ; Serveur : HTTP 127.0.0.1
   seul, port éphémère, token Bearer 32 octets régénéré par partage, page chat
   minimale embarquée, 401 avant tout contact pont) + `win/app_partage.go`
   (bindings Partager/ArreterPartage/StatutPartage, tour téléphone via waiter
   dans distribuer : texte_delta accumulés → tour_fin, timeout 10 min, erreur
   sur erreur de tour) + section Remote (Partager/URL+jeton/Arrêter, repli
   honnête sans binaire). Contraintes assumées : pas de binaire Windows —
   amont v0.7.0 Unix-only VÉRIFIÉ 2026-12-04 (npm = linux/darwin uniquement,
   cargo = compile_error explicite, releases GitHub = 4 assets linux/darwin ;
   `npm install -g` et `cargo install` testés en échec sur Windows, Rust
   désinstallé ensuite ; code conservé sur décision propriétaire, prêt le jour
   où l'amont sort) ; un seul tour
   téléphone à la fois ; le jeton est affiché une fois dans l'UI.
  Distribuable (option A, 2026-12-04) : `setup_coffre.py` + la note de build
  versionnés (scannés : aucun secret) — un clone frais peut builder et créer
  son coffre ; le reste de `doc/` (conception, plans) reste privé.
  Portable plug-and-play (2026-12-04, plan `.opencode/plan/2026-12-04-portable-marexgen.md`,
  4 tâches) : Task 1 livrée — `win/chemins/` (`ChoisirDossierData`, `EstBundle`,
  `DossierData`+`MkdirAll`, TDD avec preuve FAIL/SANS-MkdirAll) + `win/main.go`
  (défauts portables UNIQUEMENT si `src/bridge.py` à côté de l'exe, sinon
  historiques verbatim — `wails dev`/`go run` inchangés). Task 2 livrée : `MAREXGEN_DATA`/`MAREXGEN_COFFRE` (coffre explicite prioritaire), patch `agent_chat.COFFRE`/`FICHIER_MEMOIRE` à l'exécution, injection prioritaire, `main.go` pose l'env en mode bundle — 5 tests, suite 181 verte. Task 4 livrée : commande `coffre_creer`
(refus si existant, validation FR, écriture atomique, répond `ok` puis
`authenticate` standard), bindings `CreerCoffre`+`CoffreExiste` (+`reessayer`
partagé avec `Authentifier`, prouvé sans régression), écran
`PremierLancement` + routage App (création/login/chargement) — régression
Chat.test trouvée et réparée (mock `CoffreExiste` + attente du gate async),
suites 185 pytest / 217 Vitest vertes, gate complète OK. Correctif course au
démarrage (constat Windows réel > 10 s) : `CoffreExiste` en tir unique
tranchait « pas de coffre » à tort → écran de création fantôme ; passé sur
`reessayer` (copie de commande par tentative : id indépendant, data race
`--race` trouvée et fermée, réponses tardives ignorées) + test qui force un
vrai 2ᵉ tour. Relais session :
`/tmp/opencode/2026-12-04-portable-handoff.md` (saga Windows 3.1→3.4 + 21
problèmes/solutions + reste Task 3 + commits locaux Windows non poussés).
3. **Hex — livré Hex-1 (2026-12-03)** : dictée vocale locale via le binaire
   `hex`. `win/dictee/` (Dictee : détection PATH, `hex start` puis `dictation
   start`, `dictation stop --print` → transcript, code 4 no-speech → "" sans
   erreur, exécuteur injectable) + `win/app_dictee.go` (bindings DicteeDemarrer/
   DicteeArreter/StatutDictee, faux injectable) + bouton micro dans la barre
   (état pulsant, désactivé sans binaire, transcript inséré jamais envoyé) +
   section Agent (statut + install Windows + modèle français + 1re dictée lente).
   Contraintes assumées : transcript collé tel quel (fautes incluses, aucune
   transformation côté MarexGen) ; langues/modèles gérés dans Hex.
   Barre d'enregistrement style WhatsApp (chrono + onde décorative + Stop/Annuler ;
   Annuler libère le micro mais jette le texte).
   Réglage Audio (Agent) : `mode_audio` dictee (défaut, transcript inséré) ou vocal
   (blob MediaRecorder → Go sauve en data/vocaux + tour qui ordonne `hex transcribe`,
   repli honnête si illisible ; ogg préféré, webm/mp4 ensuite ; consigne impose
   text=True, encoding='utf-8', errors='replace' — mojibake Windows sinon).
   Paramètres (2026-12-04) : modale plein écran avec X + Retour à la section
   précédente (historique borné, masqué sans historique) ; disposition en onglets
   d'origine conservée ; icône Actualiser en bas de sidebar (WindowReload, pont
   non touché). Reprise après actualisation : marque locale + binding Go
   `SessionRetenue()` (mot de passe jamais exposé) → Chat direct sans ressaisie ;
   session active persistée et rouverte → on reste sur la page en cours.
   Colonnes redimensionnables : poignée `PoigneeRedim` (souris + clavier, bornes
   180–420 sidebar / 260–640 panneau, largeurs persistées). Paramètres réorganisés :
   Agent allégé (mode, permission, prompt) + 2 sections Navigateur (web, choix,
   Browse) et Dictée vocale (Hex, Audio) ; test garde-fou « chaque clé a son
   contrôle ». Lot A audit (2026-12-04) : `.gitignore` vocaux + `.venv`,
   `open-interpreter==0.4.3` + `litellm==1.83.0`, patterns cmdlet PowerShell
   (noms longs + alias courts ; `ni` sacrifié — mot français), chemins SKILL.md
   dans la consigne. Verte (2026-12-04) : n20 hermétique + simulation Windows
   (branche nt couverte), m5 saute si chmod inopérant, p2/n21/r1 avec `depuis`
   avant le send (pas après la réponse : le tour peut déjà être fini), harnais
   anti-cascade (`liberer` + restauration des symboles + échec fort et isolé),
   `trouverPython` par exécution (adieu shim Store) + venv Windows, ReAuth par
   quiescence au lieu d'un sleep fixe. Lot B (2026-12-04) : tour corrélé par champ
   `tour` distinct de `id` (tour_fin + erreur de boucle taggés ; le waiter ignore
   les autres tours ; refus de commande = échec immédiat sans attendre le délai) ;
   serveur durci (plafond corps 1 Mo → 413, ReadHeader/Read/Idle timeouts, comparaison
   constante, pas de WriteTimeout — les tours durent des minutes). Rebuttal audit
   (2026-12-04) : `tour_debut` tagué aussi ; waiter Go amorcé uniquement par SON
   début (deltas non taggés d'avant ignorés, post-début accumulés — corrige les
   réponses vides) ; o9 déterministe (attend la vraie 2e demande) ; consigne
   repli `or 'lecture'` ; `*.bak` ignorés. Rebuttal-2 (2026-12-04) : test KDF enfin
   collecté (`test_agent_chat_coffre.py` renommé — pytest.ini ignorait l'ancien nom,
   6 tests manquants) ; id du tour réservé AVANT l'envoi dans la même section
   critique (fenêtre de course fermée par construction, `go test -race` vert).
   Lot C (2026-12-04) :
   défaut `permission` passé à `lecture` partout (pont, Go, UI, fallbacks) — volet
   sur toute écriture probable pour les installs neuves ; `auto` reste un choix
   explicite. Lot D-core (2026-12-04) : KDF scrypt (n=2**15, r=8, p=1, stdlib,
   ~85 ms) + sel 16 o + enveloppe JSON versionnée ; pont lit v1+v2
   (auto-détection, `load_coffre_pont` branché dessus, CLI inchangé ne lit que
   v1) ; `scripts/convertir-coffre-v2.py` (getpass, backup .v1.bak refusé si
   présent, vérification par relecture ; testé : exit 0/2, fichier intact si
   mdp faux). EXCEPTION à la règle « backend inchangé » (GO propriétaire 2026-12-04) :
   `agent_chat.py` seul, dual-read v1+v2 additif (`gen_key_v2`/`chiffrer_coffre_v2`/
   `dechiffrer_coffre`/`_lire_enveloppe_v2` + `load_coffre` qui délègue ; v1 à
   l'octet près, testé), `setup_coffre.py` (non versionné) écrit v2 via l'agent ;
   tout le reste du backend intouché. v2 par défaut acté pour les nouveaux
   coffres ; pont et CLI lisent les deux formats. Modèle local
   (Ollama/LM Studio) :
   **écarté 2026-12-01** (pas de matériel adapté) — le pont sait déjà construire
   un slot `api_base` local le moment venu.

## Pièges mineurs portés (voir ledger pour la liste complète)

- Vague de revue finale à venir : teardown patches non-LIFO (ci-dessus) +
  minors "deferred" du ledger (pytest inline, double capsys, fsync absent,
  drain EOF des tours en file, compact ne checkpointe pas, catch silencieux,
  meta cast guard, badge crash au file…).
- Convention commits : `feat(bridge):` / `fix(win):` / `chore:` — messages en
  français, jamais `coffre.enc`, `data/sessions/`, logs ou `marexgen.tar.gz`.
