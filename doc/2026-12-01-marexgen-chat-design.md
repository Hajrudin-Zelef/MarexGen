# MarexGen — Application de chat Windows 11 pour SAM · Document de conception

Date : 2026-12-01 · Statut : approuvé par le propriétaire (GO du 2026-12-01)

## 1. Intent et pourquoi

SAM est un agent CLI (`agent_chat.py`, « SAM AGENT v2 ») basé sur Open Interpreter 0.4.3 +
litellm, avec bascule automatique entre modèles (DeepSeek, OpenRouter, OpenCode Go), coffre
de secrets chiffré (`coffre.enc`, Fernet + mot de passe), mémoire persistante (`memoire.txt`),
compactage automatique de contexte, et navigation Playwright/Chromium (`navigateur.py`).
Il fonctionne convenablement en CLI mais il vit dans un terminal.

**Objectif** : une application de chat native Windows 11 qui remplace le terminal pour
90 % de l'usage — ultra stable, rapide, sans terminal visible. Le script existant reste le
backend ; l'interface devient le produit sur lequel on travaille désormais.

**Anti-goals** (ce qui ferait échouer le projet même s'il « marche ») :
- Réécrire le backend en Go ou dégrader le comportement actuel de SAM (modèles, fallback,
  coûts, mémoire, compactage). Le comportement doit rester identique.
- Afficher un terminal ou demander à l'utilisateur de lancer des commandes à l'usage.
- Une app fragile : crash du pont Python = redémarrage automatique propre, jamais une
  app morte sans explication.
- Ne pas casser l'usage CLI : `agent_chat.py` doit rester lancable tel quel.

## 2. Décisions prises (par le propriétaire)

| Décision | Choix | Source |
|---|---|---|
| Langage de l'app | **Go** (demande explicite) | propriétaire |
| Backend | `agent_chat.py` **inchangé fonctionnellement** ; un pont l'importe, il n'est pas modifié | propriétaire |
| Écran de connexion | Carte sombre centrée (style `login.png` : logo, titre, « Se connecter ») ; **mot de passe du coffre uniquement**, pas de nom d'utilisateur ; erreur inline si faux | propriétaire (logo fourni) |
| Style du chat | Clair, style `chat.png` : colonne gauche, accueil avec cartes de raccourcis, barre de saisie bas-centrée avec sélecteur de modèle | propriétaire (2 captures) |
| Scrollback | **Comportement OpenCode/OpenTUI identique à 100 %** (voir §5) | propriétaire |
| Sessions | Standard des autres harnais : listées **et** rouvrables avec tout le contexte, titre auto, renommage/suppression, nouvelle session ; stockées sur disque | propriétaire |
| Logo | `logo MarexGen (1).png` (robot + « MarexGen — Chat · Code · Build · Innovate ») ; nom de l'app : **MarexGen** | propriétaire |
| OpenTUI | Esthétique uniquement (police mono, densité, lignes fines) — pas d'utilisation de la bibliothèque (Zig/terminal, incompatible) | clarifié |
| Intégrations | Browse, Hex, OpenTunnel = **phase 2** | accepté |

## 3. Architecture

```
┌─────────────────────────────┐   JSON (événements + commandes)   ┌──────────────────────────┐
│  MarexGen.exe  (Go/Wails)   │ ◄───────────────────────────────► │  bridge.py (Python)      │
│  UI WebView2 (React/TS)     │      transport au choix du        │  importe agent_chat.py   │
│  surveillance + relance pont │      builder (voir §7.1)         │  moteur complet          │
└─────────────────────────────┘                                   └──────────┬───────────────┘
                                                                             │ import
                                                                   ┌─────────▼───────────────┐
                                                                   │ agent_chat.py (INCHANGÉ)│
                                                                   │ navigateur.py (Playwright)│
                                                                   └─────────────────────────┘
```

- **App Go (Wails v2 + WebView2, frontend React/TypeScript)** : un seul `.exe` Windows 11.
  Fenêtre native, démarrage instantané. Le Go lance le pont en sous-processus, le surveille
  (heartbeat), le relance en cas de crash, et expose les commandes utilisateur au frontend.
- **Pont Python (`src/bridge.py`)** : importe `agent_chat.py` **sans jamais éditer le
  fichier**, et remplace à l'exécution (monkeypatch, décision du builder check — voir §7)
  les symboles liés au terminal :
  - `Sortie` → sous-classe qui émet les mêmes appels (`ecrire`, `ligne`, `ligne_propre`,
    `prefixe`, `statut`, `effacer_statut`) en événements JSON au lieu d'ANSI sur stdout ;
  - `Rendu` → remplaçant qui transmet le flux **en markdown brut** (pas de boîtes terminal
    `╔══/║/┌─`, pas de `md_inline` ANSI) car le rendu riche se fait côté frontend (§5.4) ;
  - `proposer_suite` / `choisir_interactif` / `lire_touche` (clavier `msvcrt`) → flux
    piloté par l'UI (bouton Arrêter puis « continuer ou non ») ;
  - `Surveillant` → remplacé, car il se désactive sans tty (`sys.stdin.isatty()`) ;
  - `load_coffre` (utilise `getpass` et `sys.exit`) → déchiffrage via `gen_key` directement,
    mot de passe reçu de l'app (§7.6).
  Le vrai moteur reste réutilisé tel quel : `construire_slots`, `Etat`, `Voyant`,
  `executer_tour`, `maintenance_contexte`, `appliquer_prompt`, `memoire_*`,
  `configurer_interpreter`, `PRIX`/`cout_appel` (ligne de coûts). `executer_tour(
  interpreter, texte, etat, sortie, voyant, historique)` est appelé avec la sortie
  évènementielle — fallback, relances et compactage conservent leur comportement exact.
- **navigateur.py** : utilisé tel quel (Chromium visible, profil persistant). Phase 2 le
  remplace/augmente par Browse (§6).

## 4. Écrans (références : `login.png`, `chat.png` à la racine du dépôt)

### 4.1 Connexion (sombre)
- Fond noir, carte sombre centrée, logo MarexGen, titre « MarexGen », sous-titre
  « Agent IA personnel ».
- Un champ **Mot de passe** (celui du coffre.enc) + bouton « Se connecter ».
- Mot de passe faux → message d'erreur discret dans la carte. Pas de nom d'utilisateur.

### 4.2 Chat (clair)
- **Colonne gauche** : logo (robot seul), navigation : Accueil, Sessions récentes
  (auto-titrées), Mémoire, Modèles, Contexte ; en bas : statut (modèle actif, pont connecté).
- **Accueil** : bandeau de bienvenue + cartes de raccourcis (ex. « Naviguer vers… »,
  « Retiens : … », « Nouvelle session », « Compacter le contexte ») — remplissent la barre
  de saisie, pas de magie cachée.
- **Barre de saisie** bas-centrée : champ, bouton « + », **sélecteur de modèle** à droite
  (le slot prioritaire, les autres restent en secours — même sémantique que `/modeles` du CLI).
- **En cours de réponse** : streaming dans la conversation + ligne méta sous la réponse
  (modèle · temps · tok/s · tokens ↑↓⇅ · cache · coût) — le script la calcule déjà.
- **Commandes CLI portées en UI** : /reset → bouton « Nouvelle session » ; /memoire,
  /memoriser, /oublier → panneau Mémoire ; /modeles, /providers → sélecteurs ;
  /contexte, /compacter → panneau Contexte ; /historique → liste des sessions.
  La reconnaissance « retiens : … » du script continue de fonctionner dans la saisie.

## 5. Scrollback — spécification (copie du comportement OpenCode)

1. **Blocs réécrits sur place** : pendant un tour, les blocs d'activité (ligne d'état avec
   spinner + phase, code en cours d'écriture, sortie d'exécution qui s'accumule) sont
   **mis à jour en place**, pas ajoutés ligne à ligne. À la fin du tour, chaque bloc se
   fige dans sa forme finale et devient une entrée normale du transcript.
2. **Suivi auto** : la vue reste collée au bas tant que l'utilisateur n'a pas défilé
   manuellement pendant le tour.
3. **Défilement pendant le travail** : si l'utilisateur remonte pendant que SAM travaille,
   la vue **se gèle à sa position** ; le flux continue en bas sans la déplacer ; un
   indicateur « nouveau contenu ↓ » (compteur) apparaît ; un bouton (ou touche Fin /
   Ctrl+Fin) saute en bas et réactive le suivi auto. Redescendre au bas réactive aussi
   le suivi.
4. **Rendu** : markdown (titres, gras, listes, tableaux, code inline), blocs de code avec
   coloration syntaxique, rendu mono dense style TUI (police mono type JetBrains Mono,
   lignes fines) posé sur le thème clair des captures.
5. Les raccourcis clavier de scroll d'OpenCode sont repris si le builder les identifie ;
   molette + tactile + barre obligatoires.

## 6. Phases

- **Phase 1 — socle utilisable** : projet Wails squelette ; pont Python + transport ;
  connexion coffre ; chat avec streaming, blocs d'activité et scrollback complet ;
  ligne méta/coûts ; sélecteur de modèle ; mémoire ; contexte ; sessions sur disque
  (liste/reprise/titre auto/renommer/supprimer) ; gestion de crash du pont (relance auto
  + message dans l'UI).
- **Phase 2 — intégrations** (ordre du propriétaire, 2026-12-02) :
  1. **Browse** (opencode.ai/product/browse)
  2. **OpenTunnel** (opentunnel.xyz)
  3. **Hex** (anoma.ly/hex)
  - **Browse** (opencode.ai/product/browse) : l'agent pilote le vrai navigateur de
    l'utilisateur (logins, extensions, onglets groupés, handoff login/2FA/paiement).
    Deux niveaux : (a) rapide — `navigateur.py` pointe vers le profil Chrome réel ;
    (b) complet — extension Browse + serveur MCP, pont = client MCP, handoff propre.
  - **Hex** (anoma.ly/hex) : dictée vocale locale ; l'app installe/suggère Hex
    (installateur Windows existe) ; bouton micro dans la barre de saisie via `hex transcribe`.
  - **OpenTunnel** (opentunnel.xyz) : bouton « Partager » → URL publique E2E pour chatter
    avec SAM depuis le téléphone ; tunnel démarré/arrêté depuis l'app Go.
  - **Modèle local (Ollama/LM Studio via litellm)** : **écarté le 2026-12-01** — pas de
    matériel adapté pour l'instant (un modèle local fiable en mode agent demande GPU /
    16-32 Go de RAM). À réévaluer plus tard ; le pont sait déjà construire un slot
    `api_base` local sans toucher au script quand le moment viendra.

## 7. Décisions techniques (tranchées au builder check, 2026-12-01)

- 7.1 **Transport pont ⇄ Go** : stdin/stdout JSON du sous-processus si suffisant, sinon
  WebSocket local (127.0.0.1 + jeton local). Au choix du builder, critère : stabilité.
  Schéma d'événements à définir (démarrage de tour, phase, delta de texte, bloc code écrit,
  sortie d'exécution, méta de fin, erreur, mémoire/contexte, sessions).
- 7.2 **Sessions** : `data/sessions/*.json`, une par session (titre, dates, messages,
  métadonnées). Le contexte de reprise = contenu des messages, rechargé dans
  `interpreter.messages` par le pont.
- 7.3 **Renderer markdown + coloration** : côté frontend React, au choix du builder.
- 7.4 **Bouton Arrêter** : parité avec le double-Échap du CLI — l'arrêt interrompt aussi le
  code en cours d'exécution (phase `exec`). Implication imposée au pont : le tour tourne
  dans le thread principal du processus (pour `_thread.interrupt_main()`), le lecteur IPC
  dans un thread annexe. Après l'arrêt, l'agent propose « continuer ou non » dans l'UI
  (comportement v2.1).
- 7.5 **Saisie pendant une réponse** : input toujours actif ; message **mis en file** et
  injecté avant le tour suivant (comportement OpenCode). Pas de tour concurrent :
  `executer_tour` n'est pas réentrant.
- 7.6 **Mot de passe du coffre** — choix **(a)** validé par le propriétaire : l'app Go le
  garde en mémoire et le ré-injecte au pont via le canal IPC à chaque (re)démarrage
  (spawn comme relance après crash). Jamais en argument de ligne de commande, jamais
  loggué.
- 7.7 **Crash du pont** : le pont **checkpointe la session active après chaque tour
  terminé** (`interpreter.messages` + `historique` + `SESSION_OPENCODE`). À la relance,
  il recharge automatiquement la session active ; au pire le tour interrompu par le crash
  est perdu, jamais la conversation. Message informatif dans l'UI, jamais un crash muet.
- 7.8 **Réouverture de session sauvegardée** : le `SESSION_OPENCODE` d'origine est
  **réutilisé** (pas régénéré) — le cache prompt OpenCode Go continue de fonctionner,
  coût et routage inchangés.

## 7bis. Points restés au builder

- Packaging fin : versions Python/Wails, gestion du cas « Python ou dépendances absentes »
  (message clair dans l'UI, jamais un crash muet).

## 8. Contraintes d'environnement

- Windows 11 ; Python présent avec `open-interpreter`, `litellm`, `playwright` + Chromium,
  `cryptography` ; Go + Wails v2 pour le build.
- `coffre.enc` cherché à côté du script (comportement existant du script).
- App en **français** (SAM répond en français, l'UI est en français).
- Fichiers de l'utilisateur hors périmètre sauf demande ; les données sensibles restent
  dans `coffre.enc`, jamais logguées.
- Conventions du dépôt : `src/` = backend/pont, `win/` = projet Wails Go, `data/` = données
  et sessions, `logs/` = journaux app + pont, `capture/` = captures de l'app, `doc/` = docs,
  `.brain/` = notes d'implémentation consolidées (mémoire de travail de l'agent).
