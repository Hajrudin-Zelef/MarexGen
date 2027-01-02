# Architecture de MarexGen

Vue d'ensemble des composants, du flux de données et des contrats. Cette page
est une carte : les détails canoniques vivent dans le code et les contrats
testés (`tests/`, `win/*_test.go`).

---

## 1. Le principe

MarexGen n'est **pas** un agent réécrit : c'est une **enveloppe** autour du
backend CLI existant (`agent_chat.py` + `navigateur.py`), qui reste le cerveau
(Open Interpreter + litellm). Le frontend ne parle jamais au backend
directement : tout passe par un pont Python supervisé.

```
┌──────────────────────────────┐        ┌─────────────────────────┐
│  MarexGen.exe                │  JSON  │  src/bridge.py (pont)   │
│  Go + Wails (WebView2)       │ ◄────► │  importe le backend     │
│  interface React/TS          │  Lines │  INCHANGÉ (sauf dual-   │
└──────────────────────────────┘        │  read coffre, exception)│
                                        └───────────┬─────────────┘
                                                    │ import
                                          ┌─────────▼─────────────┐
                                          │  agent_chat.py        │
                                          │  navigateur.py        │
                                          └───────────────────────┘
```

- **`agent_chat.py` / `navigateur.py`** : backend CLI. Jamais modifiés, sauf
  l'exception documentée (lecture dual v1+v2 du coffre) — voir `DEVELOPPEMENT.md`.
- **`src/`** : le pont. Il importe le backend et **monkeypatche** à l'exécution
  ses symboles terminal (`Rendu`, `proposer_suite`, `Surveillant`,
  `load_coffre`) pour émettre des événements JSON Lines au lieu d'afficher
  dans un terminal.
- **`win/`** : l'app de bureau Wails. Elle supervise le pont (relance avec
  backoff, état « épuisé » après 5 échecs), expose les bindings au frontend et
  relaie les événements `pont:*` en 1:1.

## 1 bis. Les règles (lot 19-45)

Elles valent pour tous ceux qui écrivent dans ce dépôt, personne ou agent.
La stabilité passe avant la vitesse.

| Étage | Son seul rôle | Ressource |
|---|---|---|
| 1. Écran (`win/frontend/`) | afficher, jamais de calcul lourd | GPU |
| 2. Chef (`win/`, Go) | distribuer, protéger, relancer | peu de tout |
| 3. Mémoire | garder prêt ce qui sert souvent | RAM |
| 4. Ouvriers (`src/`, Python) | un rapide pour les clics, un processus à part par gros travail | cœurs du CPU |
| 5. Données (`data/`) | la seule vraie version des fichiers | SSD |

1. **L'écran n'attend jamais un gros travail.** Un binding Go rend la main ou
   tourne dans son processus.
2. **Ce que la personne fait passe avant le fond.** Un travail de fond a une
   priorité basse et s'interrompt.
3. **Le SSD a toujours raison.** Un cache se vérifie (date et taille du
   fichier) ou se jette ; le vider ne perd rien.
4. **Un cache a une limite**, écrite à côté de lui.
5. **Une panne reste dans son étage.** Toute goroutine commence par
   `defer socle.Rattraper("nom")`, le corps d'une boucle passe par
   `socle.Proteger("nom", f)` : le tour est perdu, pas la boucle. Un processus
   lancé par l'app s'arrête avec elle, même si elle est tuée.
6. **Une écriture n'est jamais à moitié, ni deux fois.** Une seule fonction
   par langage : `socle.EcrireAtomique` (Go), `ecriture.ecrire_atomique` et
   `ecrire_json` (Python). Une écriture envoyée à un ouvrier qui meurt n'est
   pas relancée ailleurs : elle rend une erreur.
7. **Ce qui casse ou traîne laisse une trace** dans `marexgen.log` (à côté de
   `pont.log`, 1 Mo puis un seul ancien) : pannes rattrapées, arrêt brutal,
   action de plus d'une seconde (`socle.Chrono`), écran figé plus de 0,3 s
   (`lenteurs.ts`). Des noms d'actions et de pages, jamais ce que la personne
   écrit ou ouvre, jamais un secret.

Pas encore aux règles, à convertir quand on y touche : les caches et états
courts de `web.py`, `media.py`, `page_*.py` et `bridge_raisonnement.py`
écrivent encore eux-mêmes ; `bridge_sessions.py` a déjà toutes les protections.

Ouvrier rapide (lot 19-44) : `src/service_rapide.py`, piloté par
`win/app_python_rapide.go`, garde `documents`, `agenda`, `notes`, `prix` et
`tableur_service` chargés et appelle leur `main()`. Seules les commandes
courtes de `commandesRapides` y passent ; occupé ou arrêté, l'app lance un
Python comme avant. Ces modules ne doivent donc rien garder d'un appel à
l'autre sans le vérifier.

## 2. Protocole IPC (JSON Lines)

- Une ligne = `{"name": str, **args}` UTF-8, `\n` final. Version de protocole : 1.
- Commandes Go → pont : `authenticate`, `send`, `set_model`, `list_models`,
  `open_session`, `new_session`, `delete_session`, `stop`, `continue`,
  `compact`, `memory_*`, `contexte_info`, `settings_get/set`, `reaction`
  (pouce sur une réponse : `reponse` + `valeur` 1 / -1 / 0),
  `browse_statut`, `coffre_statut`, `coffre_creer`… — chacune avec un `id` posé
  par l'app Go (corrélation ; le pont ne crée jamais d'id).
- Réponses : `{"name": "ok"/"erreur", "id": …, …}`. Événements purs (sans id) :
  `tour_debut`, `texte_delta`, `exec_output`, `statut`, `tour_fin {meta}`,
  `session_chargee {titre, messages, reactions}`, `suite_proposee`, `erreur`,
  `autorisation_demandee`, `attente_expiree {genre}` (volet ou suite sans
  réponse en 10 min → refus explicite), `pont:crash {tentative, etat}`…
- `tour_fin {meta}` porte : `repondu`, `code_execute`, `temps`, et si le
  backend les expose `modele`, `tokens_entree/sortie/total`, `cache`, `cout`.

### Les cartes (lot 19-57)

SAM écrit des cartes `:::carte` en JSON ; une fiche peut porter `url` (la
page du produit vraiment lue, `https` seulement) et `choix: true` (une
seule, la meilleure). Le reste est rempli par l'application, jamais par
le modèle, et sans recherche en plus. Quand une page est lue (outil
`page_lire` des agents, page sans fenêtre à l'instantané),
`images_pages.py` garde seulement l'adresse de sa photo dans
`<données>/images_pages.json` (400 au plus, écriture atomique, fichier
abîmé = repart de zéro) : JSON-LD `Product`, puis `og:image`, puis
`twitter:image`, adresse complète en `https` validée par
`page_securite.valider_url`. La même image pour deux pages du même site
est générale et n'est utilisée pour aucune. L'étape images de l'ancienne
consigne a disparu ; `images.py` reste, sans servir aux cartes.

Accords du mode Chat (lot 19-59) : tout bloc de code demande une carte,
sauf si `bridge_autorisations.lecture_web_seule` comprend le bloc entier
et n'y voit que `web.py` (chercher, corpus, profond) ou `page.py` (sans
`remplir` ni `valider`), lancés depuis le dossier `src` de l'application,
globe allumé. Forme inconnue, autre programme ou autre ligne : la carte
reste. Globe barré (Chat, Agent, Godmode) : `cherche_en_ligne` remplace
l'exécution de ces outils par une phrase pour SAM, et leurs consignes ne
sont plus envoyées ; le corpus externe reste permis.

À la fin du tour, après la correction des chiffres, `cartes_meta.py` lit
les fiches de la réponse finale (mêmes règles de découpage que l'écran,
cartes citées dans un bloc de code exclues) et le pont ajoute
`tour_fin.meta.cartes` (20 au plus) : `{url, valeur, image, prix}`.
`prix` vaut `vu` seulement si le montant de la carte est dans le texte
lu à cette adresse, avant sa marque de fin (ce tour ou plus tôt dans la discussion, comparaison
par `preuves.py`) ; `vu_liste` (lot 19-58) si la page du produit n'a pas
été lue mais qu'une liste du même site (au moins deux prix) montre ce
montant juste après le nom complet du produit ; `a_verifier` si le prix ou l'adresse y est sans
preuve, valeur déjà `non_verifie` comprise ; vide sans prix ou sans
adresse. Dans le doute, `a_verifier`. La liste passe par le filtre
`meta` du pont et est gardée avec la discussion, donc retrouvée à la
réouverture ; une ancienne discussion n'en a pas, sans erreur. Côté
écran, le lot affiche photo ou icône du type de produit, logo du
vendeur, badges et cet état de preuve en pied de fiche.

### Le choix des fournisseurs (lot 19-54)

La liste peut compter 200 sites ; `prix_sites.choisir` en garde 8 par
recherche, d'après leurs rayons et leurs mots, sans modèle d'IA. Genres :
`boutique` (lue), `occasion` (seulement si demandée), `comparateur` (en
complément), `contact` (jamais lu, rendu dans `a_contacter`). Aucun nom de
site dans le code : tout vient de `<données>/prix/fournisseurs.json`.

### Le volet Prix (lot 19-56)

`prix_liste` lit une page de résultats sans se fier aux classes : il part des
prix affichés et remonte au bloc du produit. `accord` écarte les autres
capacités (« 10 kVA » n'est ni 1000 VA ni 20 kVA). Chaque site rend un état :
`prix`, `rien`, `sans_prix`, `illisible`, `refuse`, `erreur`. Aucun modèle
d'IA. Avec un numéro `suivi`, prix.py écrit une ligne JSON par site répondu ;
Go la relaie (`prix:suivi`), la dernière ligne reste le résultat entier. Côté
écran, `prixRecherche.ts` garde la recherche hors du composant.

### Les logos des fournisseurs (lot 19-55)

`prix_logos` prend l'icône annoncée par le site lui-même, une fois, et la
garde dans `<données>/prix/logos`. Sans `lire`, la commande `logos` ne rend
que les logos gardés, sans Internet. L'écran (`LogoSite.tsx`) demande les
absents 8 par 8. Site sans logo ou qui refuse : initiale du nom.

### Les Paramètres en onglets (lot 19-53)

Le menu est rangé dans `GROUPES` (`Parametres.tsx`). Un volet à plusieurs
sujets passe par `OngletsVolet` : mêmes onglets partout, pages gardées
montées. `demanderOnglet(volet, onglet)` ouvre un volet au bon onglet. Ce
qui s'enregistre à la main a `BarreEnregistrer` en haut de son onglet ; dans
Documents, une saisie non enregistrée est retrouvée au retour. Ne pas
ajouter un deuxième style d'onglets ni un bouton Enregistrer en bas de page.

### Les preuves (lot 19-52)

`preuves.py` compare une réponse avec ce qui a vraiment été lu : prix,
dates, grandeurs électriques, nombre de batteries, références. Chaque agent
est contrôlé sur ses propres lectures, puis SAM sur les siennes
(`_controler_preuves`). Une seule correction, sans code ni action refaite ;
ce qui reste s'affiche sous la réponse, « Non vérifié ». Dans le doute, rien
n'est signalé. Une valeur restée sans preuve est gardée avec la discussion
(`douteux`) et n'entre pas dans le classeur. `energie.py` calcule les batteries : sans tension lue sur la
fiche, pas de nombre. En mode Agent, le moteur lance lui-même le Vérificateur
après Énergie, Réseau, Appels d'offres ou un devis.

### Les agents de SAM (lot 19-51)

Dix agents en lecture seule (`src/agents_consignes.py` consignes,
`agents_reglages.py` réglages — seuls les changements de l'utilisateur
sont gardés dans `parametres.json` clé `agents` —, `agents_outils.py`
outils bornés, `agents_moteur.py` moteur : 3 en même temps, 4 par
demande, délais, coût inconnu dit inconnu). Le pont
(`src/bridge_pont_agents.py`, mixin de `Pont`) reconnaît l'appel
`agents_lancer([...])` seul dans son bloc, lu par `ast.literal_eval`,
jamais exécuté, sans carte d'accord ; mode Agent = arrière-plan puis
tour d'annonce dans la discussion d'origine (discret si une autre est
ouverte), mode Chat et Vérificateur = attente sur place. Commandes :
`agents_repondre_maintenant`, `agents_arreter` (toujours permis),
`agents_etat`, `fenetre_etat`, `discussion_lue`. Événements :
`agents_etat` (bloc persistant, ancre `apres_messages`),
`agents_resultat_pret`, `agents_info`, `agents_correction` (retirer la
réponse corrigée), `non_lus` (pastille seule ; `list_sessions` porte
`non_lus` par discussion, ordre inchangé). Fichiers du dossier de
données, écriture atomique : `agents_blocs.json` (30 blocs par
discussion), `agents_en_cours.json` (groupe arrêté par la fermeture,
ligne au retour, jamais relancé), `non_lus.json` (compteurs hors
fichier de discussion, fichier abîmé = zéro). Coût compté dans la
discussion d'origine, lignes agents et sources reprises dans
`tour_fin.meta`. Contrôle des prix/totaux/dates de la réponse contre
les preuves : une seule correction, dans le doute rien.

## 3. Composants Go (`win/`)

| Package | Rôle |
|---|---|
| `win/` (main, app.go) | bootstrap Wails, bindings, relais `pont:*`, ré-auth après crash, **détection d'un pont gelé** (ping toutes les 30 s après auth_ok, réponse attendue 15 s, 3 échecs → kill, sauf si événement récent < 90 s) |
| `win/bridge/` | `Pont` (spawn du pont, IPC, kill sur ligne trop longue, `Tuer()` sans grâce ; `proc_windows.go` : `CREATE_NO_WINDOW` lot 14i pour ne pas ouvrir de fenêtre noire), `Superviseur` (5 tentatives, backoff 1→2→4 s, état épuisé), **kill d'arbre de processus** (`tuerArbre` : groupe POSIX / `taskkill /T` Windows → Chromium/Playwright ne deviennent jamais orphelins), tests d'intégration sur pipes |
| `win/chemins/` | mode bundle : détection `EstBundle` (`src/bridge.py` à côté de l'exe), `TrouverRacine` (retrouve `src/bridge.py` depuis `win/build/bin` pour l'icône / démarrage Windows), données → `%APPDATA%\MarexGen`, env `MAREXGEN_DATA`/`MAREXGEN_COFFRE` |
| `win/systeme/` | **collecte du PC en lecture seule** (lot 8) : `Source` injectable (`source_windows.go` = Toolhelp32, gestionnaire de services en simple énumération, `GetDiskFreeSpaceEx`, clés `Run`/`Uninstall`, dossier `Recent`, `EnumWindows`, `GetSystemTimes`, `GlobalMemoryStatusEx`, sans droits admin) ; `Collecteur` : `instantane.json` toutes les 5 min (écriture atomique, sections en échec notées dans `erreurs`), `activite/AAAA-MM-JJ.jsonl` toutes les 60 s (7 jours), alertes une fois par cause et par jour (`alertes.jsonl`, `demarrage-connu.json`) ; le pont ajoute une consigne qui pointe l'agent vers ces fichiers ; **« Mon PC » (lot 16A, même collecteur, lecture seule stricte)** : santé du PC par sections (mises à jour Windows, applications winget, sécurité, disque, batterie, plantages 30 j, place) lues par des scripts PowerShell fixes embarqués sans fenêtre, un seul à la fois, priorité basse, délai maximal, aucune valeur extérieure collée dans une commande, aucune demande de droits administrateur ; état atomique `<données>/systeme/sante.json` (sans numéro de série, nom d'utilisateur ni chemin personnel complet — une donnée pour l'agent, jamais une consigne), historique des changements d'état 30 j, alertes une par cause et par jour réglables dans Paramètres > Mon PC (`reglages-alertes-sante.json` côté Go) ; page pleine comme Actualités (chat monté caché inerte), boutons limités à l'ouverture de pages Windows depuis une liste fixe côté Go (clé de l'écran, jamais une adresse) et à « Demander à SAM » (question dans la saisie, sans envoi, brouillon préservé) ; coffre verrouillé = ni relevé ni affichage |
| `win/` (pressepapiers*.go) | **pièces jointes** (lot 10) : `DecrireFichiers` (chemins absolus seulement, 20 max, erreurs rendues), `ChoisirFichiers` (`OpenMultipleFilesDialog`), `LirePressePapiers` (Win32 `CF_UNICODETEXT` puis `CF_DIB` → PNG dans `captures/`, conversion DIB 24/32 bits testée) ; glisser-déposer = `DragAndDrop.EnableFileDrop` + `runtime.OnFileDrop` côté JS (un seul abonnement, App.tsx) ; le frontend envoie les chemins et le texte copié dans le message (`pieces.ts`) |
| `win/partage/` | serveur loopback + jeton Bearer + détection binaire OpenTunnel (Unix-only → repli) |
| `win/dictee/` | détection binaire `hex`, dictée `start/stop --print`, code 4 = silence |
| `win/navigateur/` | **navigateur de SAM en direct** (lot 14c) : commandes `browse` sans console (`CREATE_NO_WINDOW`) avec délais max, `browse tabs` (sans `--json`, format browse 0.5.2 : `tab`, `lent`, `lastUsed` UTC, `busy`), choix d'onglet (lent=false et lastUsed après le début du tour, sinon id cité par le code/sortie browse de SAM ; le plus récent gagne), enregistrement vidéo 10 im/s qualité 50 dans `%TEMP%/mxlive-<uuid>.mkv` lu en partage (`.partial`, JPEG `FF D8…FF D9`, 5 im/s max, une seule image en attente), rotation 60 s, repli `browse screenshot`, priorité à `browse recording` de SAM, pause `browse handoff`, `cancel` garanti, nettoyage `mxlive-*` au démarrage (cancel préalable, fichier verrouillé ignoré) |
| `win/fichiers/` | **accès fichiers par identifiant** (lot 14j-1) : registre aléatoire id → chemin (jamais de chemin libre du front), chemins de confiance Go seulement (sélecteur Windows, dépôt `runtime.OnFileDrop`, captures, session rouverte lue du pont), refus sans accès disque des chemins réseau `\\`/`//`, `\\?\`/`\\.\`, flux `fichier:flux`, périphériques, dossiers et protégés (`.env`/`.env.*` par nom, `.key`/`.pem`, liste `FICHIERS_PROTEGES` de `bridge_securite.py` sans les commandes ; cette liste, faite pour le CODE de SAM, ne change pas), résolution des liens puis nouveaux contrôles, revalidation taille/droits à chaque ouverture, limite 6 Mio incluse, encodages UTF-8/UTF-16/Windows-1252, HTTP `/fichier/<id>` (Content-Type liste fixe, `nosniff`, HTML/SVG `text/plain`, Range via ServeContent), copie via temporaire + renommage, `SHOpenWithDialog` et `explorer /select` sans console ; **partage 14m** : `partage.go` (`NomFichierPartage` nettoyé Windows — caractères interdits, CON/NUL/PRN/AUX/COM/LPT, longueur — et `EcrirePartage` limité à 5 Mo, temporaire du même dossier + renommage), `app_share.go` (`EnregistrerPartage(contenu, demande)` : chemin rendu uniquement par le dialogue Windows d'enregistrement, jamais par le front) |
| `win/actualites/` | **actualités** (lot 17) : moteur séparé de l'interface — relevé de 57 sources (lot 17-bis : 55 flux RSS 2.0/1.0/Atom + 2 lecteurs spéciaux champ « lecteur », Hugging Face Papers JSON et Artificial Analysis HTML, même client sûr/limites/filtre ; 6 en parallèle, 10 s par flux — 25 s Tonernews — et 5 Mo par flux, ETag/If-Modified-Since, nouvel essai 10/30/60 min, 40 articles/flux, rétention 7 j / 30 j Sécurité-IA-Copieurs, dédoublonnage adresse sans `utm_*` ou titre quasi identique → « aussi sur »), encodages UTF-8/ISO-8859-1/Windows-1252 convertis à la main, dates RFC 822/3339, HTML retiré (texte brut), filtre `fichiers.EstContenuInterdit` ; client HTTP sûr partagé flux/images/og:image/logos (https, http seulement si départ http, 5 redirections revalidées, IP privées/locales refusées après DNS et chaque redirection, composition de l'IP validée = anti-rebinding, TLS ServerName d'origine, aucun proxy) ; images media:content proche 800 px → thumbnail → enclosure → première `<img>` → og:image carte visible une seule fois (3 Mo, magic bytes jpeg/png/gif/webp, pas de SVG, cache 100 Mo LRU, servies par `fichiers/media.go` `/actualites/<jeton>` Host exact + nosniff) ; logos des sites depuis le site lui-même (apple-touch-icon → plus grande icône déclarée → `/favicon.ico`, 200 Ko, ICO accepté, 30 jours, échec 1 tentative/jour, pastille lettre sinon) ; état atomique `<données>/actualites/etat.json` + `images/`, réglages côté Go (pas `parametres.json`) ; coffre verrouillé = ni relevé ni affichage, interrupteur éteint = aucun relevé |
| `win/frontend/` | React/TS strict, Vite, Vitest ; `wails.ts` = seam typé des bindings |
| `win/` (compact.go, zonetravail_*, opacite_*) | **modes de fenêtre** complet / compact / mini sur la même fenêtre Wails (`changerMode`, verrou `basculeMu`) : compact = panneau latéral 420 × hauteur utile (zone `SPI_GETWORKAREA`, échelle DPI), géométrie + opacité dans `fenetre.json` (atomique) ; mini = barre 300×56 au-dessus de la barre des tâches ; opacité `WS_EX_LAYERED` sur notre HWND (classe `MarexGenFenetre` + PID) ; événement `fenetre:mode` ; frontend : un seul abonnement (App.tsx), zoom `--zoom-compact`, passage en mini après 20 s d'inactivité ; `FenetreRuntime` injectable |
| `win/` (fenetre.go, tray_*, autostart_*, notifieur_*) | **zone de notification** : instance unique (`SingleInstanceLock`), fermer = cacher (`HideWindowOnClose`), `--cache` = démarrage caché, icône `energye/systray` (menu Ouvrir / démarrage auto / Quitter, infobulle « en train d'écrire… »), démarrage Windows HKCU `Run` (`"<exe>" --cache`, sans admin), bulles toast (`tour_fin`, `autorisation_demandee`) seulement fenêtre cachée ou sans focus — état tenu côté Go + focus/visibilité signalés par le frontend (`DefinirFocus`/`DefinirCache`) ; versions vides hors Windows, `Notifieur` injectable pour les tests |

## 4. Frontend (`win/frontend/src/`)

- **`Chat.tsx`** : seul propriétaire des souscriptions `pont:*`, état global,
  grille (sidebar + zone de chat + panneau), repliage sidebar, sélecteur de
  modèles, volet de permission.
- **`scrollback/`** : réducteur pur + `AutoFollow` (verrou d'événements pur).
- **`components/`** : Sidebar (session active `aria-current`, titre vide = « Nouvelle session »),
  Conversation (BulleUtilisateur : bloc joint exact masqué, images/cartes,
  pièces jointes ; phrases de travail `.etape-phrase`, blocs `.bloc-refus`,
  `NavigateurDirect` sous les étapes/au-dessus de la réponse : bloc En direct,
  compact en ligne, plein panneau ; ligne « Sources : » masquée à l'affichage
  quand des pastilles sont affichées ; sortie après refus rattachée au groupe
  d'avant ; lot 14m : rangée d'icônes seule `ActionsReponse` Copier / Relancer
  / Pouce haut / Pouce bas / Écouter / Partager / Données, méta repliée
  rattachée à sa réponse (`meta_ouverte`, `aria-expanded`), menu Partager,
  remarques pouce bas), `MesDemandes.tsx` (volet à droite : tirets, liste
  flottante, surbrillance 1 s, clavier, Échap prioritaire, 500 demandes avec
  un seul calcul par image), `AutoFollow` expose `ApiDefilement` (`zoneRef` /
  `apiRef`, saut immédiat sans animation), `raisonnement.ts` (état du bouton
  cerveau par modèle), `partage.ts` (Markdown du texte affiché : sans étapes,
  code exécuté, carte ni CHOIX, sources en liens, secrets masqués conservés),
  BarreSaisie (ligne `.ligne-mode` : indicateur Plan/Build/Auto + Chat | Agent
  toujours visible, bouclier puis cerveau/globe, sélecteur `field-sizing` ;
  menu + : Raisonnement), VoletAutorisation (action sensible : raison +
  extrait, sans session ni élévation), Accueil (4 cartes `.grille-cartes`),
  Etapes, panneaux (Mémoire, Contexte, Paramètres…), PoigneeRedim.
- **`slash.ts`** : registre des 17 commandes slash (autocomplétion + Aide).
- **`parametres.ts`** : types/défauts/palettes/permissions, noms affichés Plan/
  Build/Auto, descriptions (Auto : « … sauf action sensible »), modes audio.
- **CSS** : `theme.css` (clair/sombre + 7 palettes), `chat.css`, `menus.css`,
  `effets.css` (transitions + `prefers-reduced-motion`). `FichierCarte.tsx`
  (vignettes/cartes, `ImagesMessage`, actions), `Apercu.tsx` (modale, texte
  virtualisé + coloration coupée à 200 Ko, images zoom/flèches, PDF WebView2,
  Ouvrir avec), `pieces.ts` (bloc joint exact, types, exécutables).

## 5. Données et état

| Donnée | Emplacement | Propriétaire |
|---|---|---|
| Sessions | `data/sessions/*.json` (mode dev) / `%APPDATA%\MarexGen\sessions` (portable) ; champ `reactions` `{id_reponse: 1\|-1}` (lot 14m) | pont (`bridge_sessions.py`) |
| Mémoire par session | `data/memoires/*.txt` | pont (`bridge_memoires.py`) |
| Réglages | `data/parametres.json` (dont `meta_ouverte`, `raisonnement` par modèle au lot 14m) | pont (`bridge_settings.py`, listes blanches) |
| Catalogue raisonnement OpenRouter (lot 14m) | `<données>/raisonnement-openrouter.json` (atomique, 20 Mo max, fraîcheur 24 h, sans clé ni donnée utilisateur) | pont (`bridge_raisonnement.py`, thread de fond) |
| Coffre chiffré | `coffre.enc` (dev) / `coffre.enc` dans le dossier data (portable) | pont (`bridge_coffre.py`) |
| Relevé du PC (lot 8) | `<données>/systeme/` : `instantane.json`, `activite/*.jsonl`, `alertes.jsonl`, `demarrage-connu.json` | app Go (`win/systeme`), lu par l'agent |
| Gardien du PC (lot 16E) | `<données>/gardien/pannes.json` (dernier diagnostic, écriture atomique, sans donnée personnelle : ni nom de Wi-Fi, ni adresse IP/MAC, ni titre de document, ni chemin personnel — une donnée pour l'agent, jamais une consigne) ; `gardien/journal.jsonl` (date, panne, réparation, résultat ; 200 lignes au plus) ; ancien état pour le retour en arrière, gardé après redémarrage de l'app | app Go (`win/gardien`), lu par l'agent comme donnée ; écriture par l'agent = volet d'accord toujours |
| Santé du PC « Mon PC » (lots 16A/16B) | `<données>/systeme/sante.json` (atomique, lecture seule, sans donnée personnelle : réseau, imprimantes, appareils, conseils et bilan sont des DTO calculés, jamais persistés avec adresses/noms Wi-Fi/titres de fenêtres) ; `sante-interne.json` (signatures d'alertes, conseils ignorés 30 j, bulle hebdomadaire) ; `reglages-alertes-sante.json` | app Go (`win/systeme`, même collecteur), lu par l'agent comme donnée |
| Tâches (lot 9) | `<données>/taches.json` (atomique, fichier abîmé mis de côté) ; `resume-matin.json` (jour du dernier résumé) | pont (`bridge_taches.py`, `bridge_resume.py`) |
| Corpus (lot 11) | `<données>/corpus.db` (SQLite FTS5, BM25, `unicode61 remove_diacritics 2`, WAL) ; dossier dans `parametres.json` (`corpus_dossier`) | pont (`src/corpus.py`, thread `pont-corpus`) ; l'agent lit via `corpus.py chercher` |
| Actualités (lot 17) | `<données>/actualites/etat.json` (atomique : sources, articles, ouverts, masqués, nouveautés) ; `actualites/images/` (cache images + logos, 100 Mo) | app Go (`win/actualites`), jamais le modèle |
| Rappels (lot 12) | `<données>/rappels.json` (écrit par le pont / `src/rappels.py`, verrou `rappels.json.lock`, atomique) ; `rappels-faits.json` (bulles déjà montrées, écrit par l'app Go seule) ; `raccourci.json` | pont + CLI `rappels.py` (écriture), app Go (`win/rappels.go` lecture, `win/raccourci*.go`) |
| Frontend (miroirs) | `localStorage` (thème, palette, largeurs, session active, repli sidebar) | frontend, jamais de secret |

Écritures atomiques (`.tmp` → `os.replace`) avec retries Windows (WinError 5) ;
checkpoint **avant** l'émission de `tour_fin` (le point le plus sensible, prouvé
par tests). Listes de sessions : JSON compact + cache `(mtime, taille)` → le
coût de `lister()` ne dépend plus de la taille des historiques.

### Corpus (lot 11)

`src/corpus.py` (Python standard + `pypdf`) : lecture PDF (page par page,
pages sans texte comptées comme scannées), `.docx` (XML du zip, paragraphes
et tableaux, titres = sections), `.md` (sections `#`), `.txt` (UTF-8 puis
cp1252) ; morceaux ≈ 800 caractères, chevauchement 150, coupés aux fins de
paragraphe puis de phrase ; index incrémental (taille + date), une
transaction par fichier. Requêtes : mots vides retirés, chaque mot entre
guillemets (aucun opérateur FTS5 ne passe), pluriel simple en préfixe, OR,
tri BM25. Le pont indexe dans un thread (jamais deux à la fois, jamais
pendant l'authentification), commandes `corpus_statut` / `corpus_reindexer`
/ `corpus_chercher`, événement `corpus_indexe` ; consigne `CORPUS` (chemins
absolus et quotés : `sys.executable`, `corpus.py`, `corpus.db`) seulement si
l'index contient des documents.

Lot 11b, corpus structuré : si `corpus_dossier` est vide, dossier par
défaut `<données>/rag/` — le pont crée au démarrage ses cinq tiroirs
(`technique`, `procedures`, `clients`, `rag-interne`, `corpus`, chacun avec
un `README.txt` ignoré par l'indexation, jamais d'écrasement), seulement
dans le dossier par défaut, jamais dans un dossier choisi. L'indexation
incrémentale du planificateur suit donc le dossier par défaut dès le
démarrage. `chercher(..., dossiers=[...])` filtre sur le préfixe du chemin
relatif (séparateurs normalisés, nom inconnu = erreur listant les dossiers
existants ; CLI `--dossier` répétable) ; résultats avec `dossier`, chemin
relatif, page/section, extrait, score ; fichier à la racine = « (racine) »
dans les comptages par sous-dossier du statut. Consigne `CORPUS` enrichie
(commande + `[--dossier NOM]`, seuls les tiroirs non vides listés avec leur
description, aiguillage par type de question, hiérarchie procedures >
technique > corpus en cas de désaccord). Bouton **Ouvrir le dossier** :
`explorer.exe` sur le chemin vérifié, sans shell, interface injectable.

Lot 11c, rendu propre : extraits nettoyés (`nettoyer_extrait`, lignes
recollées, coupe au mot) et fusionnés par fichier+page/section (`n` après
fusion), `formater` compact « [1] nom — tiroir — page N ». Chat : appels
repliables (en-tête corpus « Recherché dans tes documents : N résultat(s) »),
ligne TÂCHE PROPOSÉE masquée à l'affichage, colonne 760 px Segoe UI, bulle
utilisateur à droite, tableaux/code/images/citations soignés, actions
Copier/Relancer (nouveau tour, désactivé pendant un tour), bouton rond ↓,
liens markdown et cartes sources ouverts dans le navigateur par défaut
(`OuvrirLien`, https/http seulement). Sidebar : icônes SVG, rail d'icônes
quand repliée. Cartes riches (encadre/fiche/sources, JSON invalide = code normal, images
https paresseuses) + consigne `CARTES`. Correctif 11c-bis : marqueur
`:::carte … :::` (```carte partait à l'exécution Open Interpreter, gardé
pour les anciennes sessions), code en langue exécutable = appel repliable
« Code exécuté (N lignes) », sorties rejouées au rechargement depuis les
messages `computer` de la session (`transcript_de`, affichage seulement,
ordre réel, plafond 20 000 caractères par sortie).

### Raccourci global et rappels (lot 12)

`win/raccourci_windows.go` : `RegisterHotKey` sans fenêtre (`hWnd` NULL)
dans un thread système dédié (`runtime.LockOSThread`) qui boucle sur
`GetMessage` et désenregistre lui-même ; `Retirer` poste `WM_QUIT` à ce
thread. Le rappel part dans une goroutine (bascule caché/compact).
`analyserRaccourci` n'accepte que Ctrl/Alt/Maj/Win + lettre, chiffre,
F1–F12 ou Espace (Ctrl, Alt ou Win obligatoire). Un échec (combinaison
déjà prise) remet l'ancien raccourci.

Rappels : l'agent appelle `src/rappels.py ajouter "AAAA-MM-JJ HH:MM"
"texte" --dossier <données>` (consigne `RAPPELS`, chemins absolus quotés) ;
le panneau passe par les commandes `rappels_lister` / `rappel_ajouter` /
`rappel_supprimer`. L'app Go relit `rappels.json` toutes les 15 s (sans
jamais l'écrire) : rappel dû → bulle « Rappel MarexGen » + événement
`rappels:du` ; un rappel antérieur au démarrage (−1 min) est « manqué » :
une bulle groupée, et `RappelsManques()` les donne une fois à l'écran.
Les rappels de plus de 7 jours sont purgés par le pont.

### Planificateur du pont (lot 9)

Thread `pont-planificateur` : toutes les minutes, il **met en file** (jamais
d'exécution hors du thread principal) le résumé du matin s'il est dû —
connecté, réglage `resume_matin` actif, après 6 h, pas encore fait ce jour,
pont libre. Le tour porte `resume_matin` dans `tour_debut`/`tour_fin` : l'app
Go ne fait pas surgir la fenêtre et sa bulle dit « Ton résumé du matin est
prêt ». Pendant ce tour, la garde d'écriture refuse tout code (pas de volet
d'accord laissé en attente sans personne). Les propositions de tâches de
l'agent (« TÂCHE PROPOSÉE : … ») sont détectées par le frontend à `tour_fin`
et ne sont ajoutées qu'au clic.

## 6. Flux d'un tour

0. Le pont importe Open Interpreter **en arrière-plan** dès son démarrage :
   les commandes sans interpréteur (`coffre_statut`, `settings_get`, listes…)
   répondent pendant l'import ; seul `authenticate` attend la fin (max 120 s),
   un import tardif débloque la connexion suivante et la session est
   restaurée dans l'interpréteur **une seule fois**.
1. L'utilisateur envoie un message → commande `send` (id posé par l'app).
2. Le pont injecte le message (file d'attente si un tour est en cours) et
   appelle `executer_tour` (backend inchangé).
3. Les chunks deviennent des événements : `texte_delta` / `exec_output`
   (throttlés à 20/s, tronqués à 64 Ko) → relais Go → frontend (réducteur
   scrollback) ; les `statut` sont limités à 1/s et dé-doublonnés. À la
   réouverture, tout le transcript part en **un seul** dispatch
   (`chargerTranscript`) → un seul rendu pour tous les messages.
4. Le bloc de code est analysé : si écriture probable → volet de confirmation
   **avant** exécution (permission = consigne par tour, pas un sandbox OS).
5. `tour_fin {meta}` : checkpoint de la session **puis** événement (ordre
   critique) → UI met à jour sessions et méta.
6. Si un modèle échoue (timeout, solde, refus) → pause + bascule automatique
   sur le modèle suivant (`agent_chat.py`, slots). **Durée maximale d'un
   tour** : au-delà de 5 min sans réponse (`BUDGET_REPONSE_TOUR`), la chaîne
   s'arrête avec un message clair (« délai maximal du tour atteint ») ;
   un modèle qui a **déjà commencé à répondre** n'est jamais coupé. Le
   calcul des messages compacts est fait **en une passe** (tailles calculées
   une fois, total mis à jour par soustraction — pas de recalcul en boucle).
7. **Vigie du pont** : après le premier `auth_ok`, une commande `ping` part
   toutes les 30 s (réponse attendue en 15 s ; jamais pendant un
   `authenticate` en attente). 3 échecs d'affilée **et** aucun événement du
   pont depuis 90 s → kill de tout l'arbre de processus, le superviseur
   relance et l'app se ré-authentifie (comme après un crash).

## 7. Sécurité et limites structurelles

- Clés API dans un coffre chiffré Fernet (v2 par défaut : scrypt + sel,
  lecture v1/v2) ; mot de passe jamais en argv ni dans les logs.
- Partage téléphone : loopback + jeton Bearer régénéré ; OpenTunnel amont
  Unix-only → inactif sur Windows (repli honnête dans l'UI).
- Permissions = consignes injectées dans le prompt, pas un sandbox OS.
- Navigateur : Chromium Playwright embarqué (bundle) ou système ; Browse
  (vrai navigateur avec logins) = binaire externe optionnel.

---

*Voir aussi : `INSTALLATION.md`, `GUIDE-UTILISATEUR.md`, `DEVELOPPEMENT.md`,
`SECURITE.md`.*


Lot 11d : arrêt en 3 paliers (interrupt_kernel direct, terminate à +5 s,
fin forcée à +15 s avec époque anti-zombie), garde-fous réglables
(executions_max 8, duree_max_tour 600 s), synthèse sans code après arrêt
simple/garde-fou si une étape a eu lieu (double appui = arrêt sec),
étapes visibles côté frontend (tail réglable, repli « N étapes »).

Lot 11e : consigne cartes comparaison (image og:image puis secours Google Images en une exécution, fiche par produit, encadre valeur courte, sources obligatoires), valeur auto selon longueur, fiche image 72 px contain no-referrer, <tool_result> rangé en étape hors fences, pluriels chat/Corpus.

Lot 11f : images produit via browse execute --file - (JS_IMAGES dans bridge.py : og:image/twitter:image par page.evaluate, secours vignette encrypted-tbn Google Images, une exécution pour tous les produits, étape obligatoire avant les cartes).

Lot 11g : cartes schema/liste/statuts/chiffres (limites par troncature, icone = premier graphème Intl.Segmenter), encadre comparaison valeur des deux produits, consigne émojis modérés.

Lot 11h : bridge_securite.py (détection/masquage secrets, réserve de flux anti-coupure, garde fichiers protégés), Godmode /hajrudin vérifié par le pont (scrypt, blocage 3 échecs/5 min, défense attente_mot_de_passe), consignes strictes/Godmode.

Lot 13 : src/web.py (chercher/corpus/profond), clé chiffrée DPAPI secrets/nws.cle transmise au pont (env MAREXGEN_NWS_CLE, masquage valeur exacte, garde renforcée), interrupteur nws_actif, rôles web rapide vs browse dans la consigne.

Lot 14 : DATE/FRAÎCHEUR/CONSEIL RISQUÉ en tête des consignes, cache disque web.py (MAREXGEN_CACHE, 30 min/7 j, plafond 1 Go, --frais, secours daté, 2 questions en parallèle, gzip, délai 12 s + 1 nouvel essai), images.py hors consigne, corpus mmap + préchauffage, rangée Sources consultées construite par l'app.

Lot 14b : chaîne des 9 moteurs dans web.py (ordre du réglage « moteurs », arrêt au premier ≥ 1 résultat, 12 s par appel, 40 s au total, mise de côté 401/402/403 jusqu'à la relance et 429 pour 10 min dans <données>/moteurs-etat.json), clés DPAPI par moteur (nws.cle conservé, recherche-<moteur>.cle), environnement MAREXGEN_MOTEURS/CLE_* posé entre deux tours pour les moteurs actifs uniquement, redirections refusées vers un autre domaine, « web.py tester » (seule implémentation des appels), volet Paramètres à 9 cartes ordonnées.


Lot 14g : `bridge_autorisations.action_sensible(code, langage)` (position de commande shell + AST Python subprocess/os.system texte et liste, formes PowerShell/registre/winreg/envoi, `powershell -EncodedCommand` → commande masquée, exception locale stricte localhost/127.0.0.1/::1) ; le volet s'ouvre toujours pour une action sensible (avant session/Auto/Godmode), champ `extrait` (ligne reconnue masquée, 200 car.), `autorisation_sensible` bloque elever/session, valeur absente = refus ; 3 consignes fixes VIE PRIVÉE ET LOI / ACTION SENSIBLE / RAISONNEMENT (1990 car. ≤ 2000).

Lot 14h : Conversation trie les phrases de travail vers les étapes (règle `estPhraseDeTravail`, segment par segment, réponse figée non arrêtée, affichage seulement) ; `web.py` filtre les résultats de `chercher` (`MOTS_VIDES_FILTRE`, `_mots_utiles`, `_filtrer_pertinents`, préfixe 5 lettres, mot entier ± s/x, références C3530, années 19xx/20xx et nombres 1–2 chiffres ignorés, repli liste d'origine, corpus/profond intacts) ; accueil 4 cartes 2×2 ; Chat | Agent sur la ligne du mode ; Sidebar session active ; résumé du matin marqué `resume_matin` et non rouvert au démarrage (vierge non enregistrée) ; `mode_tour` figé par tour (sauf « Passer en Agent ») ; refus/délai via événement `refus` → bloc `.bloc-refus`, tour non coupé ; pied « Arrêté » cherché dans le même tour.

Lot 14i : `chemins.TrouverRacine` (racine projet depuis `win/build/bin`), `CREATE_NO_WINDOW` sur le pont Windows (`bridge/proc_windows.go`), `CoffreExiste` renvoie une erreur si le pont est muet au lieu de « pas de coffre ».

Lot 14c : `win/navigateur/` (capture en goroutine séparée, aucune commande browse sur le chemin du tour ; un seul verrou de commande app ; Arrêter annule la commande en cours et efface l'écran immédiatement, cancel en arrière-plan) ; `win/app_direct.go` (`observerDirect` sur `tour_debut`/`texte_delta`/`exec_output`/`tour_fin`/`session_chargee`, événement `pont:navigateur_direct` {etat, titre, domaine, image, message}, binding `MasquerDirect`, réglage `navigateur_direct`, arrêt sur fenêtre cachée et mort du pont) ; `src/bridge_settings.py` clé `navigateur_direct` (défaut vrai) ; frontend `NavigateurDirect.tsx` + état éphémère dans `Chat.tsx` (jamais dans le scrollback/session) ; `Conversation.tsx` corrige « N étape » après refus et la ligne « Sources : » ; pas de calque de clics (conditions non vérifiables hors Windows).

Lot 14j-1 : `win/fichiers/` (registre par identifiant + validation D/E/G, encodages, HTTP `/fichier/<id>`, copie sûre F, `SHOpenWithDialog` + liste d’exécutables), AssetServer de `main.go` branché sur `app.fichierHandler()`, enregistrement Go des chemins (sélecteur, capture, `runtime.OnFileDrop`, session `session_chargee`), `DecrireFichiers` limité aux chemins déjà vus, bindings `ApercuFichier`/`TelechargerFichier`/`OuvrirAvec`/`AfficherDansDossier` ; frontend pièces jointes (vignettes/cartes, images 480×360 max, plusieurs côte à côte +N, bloc technique exact masqué mais conservé), aperçu (clavier/focus, encodages via Go, HTML/SVG texte, texte 1 Mo virtualisé, coloration ≤ 200 Ko, PDF/autre, trop grand/introuvable), « Ouvrir avec » (jamais pour un exécutable : Afficher dans le dossier), chargement « Chargement de la page… » dans `NavigateurDirect`, bouton ↓ dans son propre espace (`zone-bouton-bas`). Le lot 14j-2 (SAM lit/crée, `src/pdf.py`, carte `fichier`) est livré ci-dessous.

Lot 14j-2 : `src/fichiers.py` (lire par morceaux 5 500 car., encodages, PDF via `corpus.lire_pdf`, DOCX via `corpus.lire_docx`, création sans écrasement par lien atomique/renommage, CSV BOM+séparateur `;`, PDF via `src/pdf.py` en processus séparé puis repli `.md`, cartes fichier) et `src/pdf.py` (markdown-it-py `html=False` + tableaux, images en texte alternatif, Chromium Playwright sans fenêtre, JS désactivé, hors ligne, requêtes bloquées, 30 s, fermeture garantie) ; `bridge_autorisations` : `fichiers.py creer` = écriture, `lire` = lecture, variable = écriture ; `bridge.py` : consigne fixe `FICHIERS :` (≤ 900 car. hors chemins, absente en mode Chat) et `tour_fin.fichiers` (chemins des cartes de la réponse finale, 10 max) ; `win/fichiers` : `ExtraireCartesFichier` (réparation des `\` du seul champ chemin) ; Go `observerFichiers` enregistre avant relais `tour_fin.fichiers` et les cartes des messages assistant de `session_chargee` (jamais les cartes d'un message utilisateur) ; frontend `CarteFichier.tsx` (nom en attente pendant le flux, puis composant 14j-1 ou carte grise « Fichier introuvable »), `pieces.ts` (`carteFichierDe`, `extraireCartesFichier`), Chat résout les identifiants après `tour_fin`/session.

Lot 14k : serveur média local dans `win/fichiers/media.go` (`ServeurMedia` : écoute `127.0.0.1:0` au premier média, jeton aléatoire de 16 octets par identifiant déjà enregistré, `/media/<jeton>` par `http.ServeContent` avec ValiderChemin à chaque ouverture, Host exact, GET/HEAD seulement, Content-Type fixe, nosniff, no-store, sans limite de taille ni WriteTimeout ; `/youtube/<id>` page minimale à iframe `youtube-nocookie` et CSP `default-src 'none'; frame-src https://www.youtube-nocookie.com` ; arrêt avec l'app dans `App.Fermer`), listes de lecture refusées dans `verifierCheminBrut` Go et `fichiers.verifier_chemin_brut` Python ; bindings Go `MediaUrl`, `YoutubeUrl`, `LireDansVlc` (lance `src/media.py vlc <chemin résolu de l'identifiant>`, `CREATE_NO_WINDOW`, même `MAREXGEN_APP` que le pont), `VlcDisponible` ; `src/media.py` (`chercher` dossiers connus Windows/OneDrive, `vlc` registre puis Program Files, HTTP VLC `pl_forcepause`/`pl_forceresume`/`pl_stop`/`fullscreen`/`seek`/`volume`, état `media/vlc.json`, `mpc`, `disponible`) ; `bridge_autorisations` : commandes `media.py` = non-écriture, mais le reste du bloc de code garde l’analyse normale ; `bridge.py` consigne fixe `MÉDIAS :` ≤ 900 car. hors chemins absente en mode Chat ; carte `fichier` avec `"lire":true` et carte `youtube` (id strict 11 caractères) ; frontend `media.ts` (formats + un seul média à la fois, arrêt YouTube/local), `LecteurMedia.tsx` (vidéo 640×360 proportions gardées, audio carte basse, repli VLC, erreur format, actions VLC/Ouvrir avec/Télécharger), `CarteYoutube.tsx` (IntersectionObserver, gris + Lire en session rouverte, iframe au clic ou après tour), `pieces.ts` (`carteYoutubeDe`, `carteFichierDe` avec `lire`), `Chat.tsx` (`lectureAuto` seulement après `tour_fin`, remise à zéro au changement de session, `arreterTousMedias`), `Conversation.tsx`, `Apercu.tsx` (même lecteur pour les médias, ligne PDF retirée).

Lot 14l : moteur vocal front `src/voix.ts` (aucun composant) : `window.speechSynthesis` WebView2, voix locales `localService === true` uniquement en choix automatique (`fr-FR` puis `fr-*`, voix choisie si encore présente ; voix en ligne seulement si nommées explicitement), écoute `voiceschanged` et liste relue à l'ouverture du volet, découpage en morceaux ≤ 180 caractères (ponctuation puis virgule puis espace, nombres intacts), un morceau à la fois sur `onend`, référence à l'utterance gardée, numéro de génération contre les `onend` tardifs, `canceled`/`interrupted` = arrêt normal, autre erreur = arrêt avec message, API absente sans exception ; `texteALire(markdown)` pur (réutilise `decouperCartes`/`carteValide`/`masquerLigneSources` dans `src/reponse.ts` et `masquerChoix` ; blocs de code → « bloc de code », tableaux → « tableau », titres de cartes, liens sans adresse, pas de balises/CHOIX/sources/méta/étapes/émojis/marques ; plafond 12 000 caractères + « La suite est à l'écran ») ; `src/media.ts` complété (`enregistrerArretVoix`, `preparerVoix`) pour une seule source de son ; `ActionsReponse` dans `Conversation.tsx` (Écouter / Pause+Arrêter / Reprendre+Arrêter, absent pendant le flux et si texte vide) ; `Chat.tsx` (abonnement `EtatVoix`, lecture auto après `tour_fin` en direct sauf erreur/refus/arrêt/média auto, carte `voix` invisible via `estCarteVoix`, arrêts micro/envoi/Stop/session/suppression/déconnexion/démontage/`beforeunload`, Échap prioritaire) ; `pieces.ts` (`estCarteVoix`) ; `Parametres.tsx` section `Voix` (id `dictee`) + `SamParle` (voix françaises locales, autres langues, en ligne avec avertissement, vitesse 0,7–1.5, `voix_auto`, Essayer, aucune voix → Ajouter une voix) ; `bridge_settings.py` clés `voix_nom` (≤ 200, `""` auto), `voix_vitesse` (finie 0.7–1.5), `voix_auto` (faux) ; Go `Parametres` + binding sans argument `OuvrirReglagesVocaux()` (`ms-settings:speech`, constante fixe, appel plateforme sans console) ; Python `fichiers.contient_carte_voix` + `tour_fin.voix` ; Go `fichiers.ContientCarteVoix` ; consigne fixe `VOIX :` ≤ 300 car. absente en mode Chat.



Lot 14m : `src/bridge_raisonnement.py` (règles par fournisseur, `extra_body` fusionné et jamais écrasé, cache/catalogue OpenRouter analysé avec tolérance, cache atomique 24 h/20 Mo, téléchargement en fond 10 s sans en-tête d'auth), wrapper `parametres_slot` dans `bridge_patches.py` (appelle l'original puis complète — `_flux_modele` et `demander_resume` en profitent, modèle de repli compris), `bridge_settings.py` (`meta_ouverte`, `raisonnement` max 100 clés texte/valeurs booléennes), `bridge.py` (catalogue chargé au démarrage depuis le cache et rafraîchi en fond ; `etat_pont["raisonnement"]` resynchronisé par `settings_set` ; `list_models` ajoute `raisonnement: {etat, defaut}` ; `reaction` valide id/valeur/session active/coffre, sauvegarde et expose `session_chargee.reactions`), Go `Parametres` (`MetaOuverte`, `Raisonnement`), binding `NoterReponse`, `EnregistrerPartage` (nom nettoyé, 5 Mo, dialogue seul) et frontend `ActionsReponse`/`MesDemandes`/`raisonnement.ts`/`partage.ts` ; tests `tests/test_raisonnement.py` (dont contrôle litellm 1.83.0 conditionnel, sauté si absent), Go `partage_test.go`/`app_share_test.go`, Vitest `lot14m.test.tsx` et `Chat.test.tsx`.

Lot 14m-bis : wrapper `_flux_modele` dans `bridge_patches.py` (morceaux inchangés, `reasoning_content`/`reasoning` émis en `raisonnement_delta` regroupés 50 ms, reset au changement de modèle, appels séparés par une ligne, plafond 200 000 caractères/tour puis « suite non affichée », restauré par `desappliquer`) ; `bridge.py` masque ce flux comme les réponses (réserve anti-coupure), enregistre `session.raisonnements` {clé de demande: {texte masqué ≤ 20 000, duree}} (50 max, jamais renvoyé au modèle) et l'expose dans `session_chargee`/`tour_fin` ; frontend colonne Raisonnement 360 px (ouverture auto ≥ 1000 px hors compact et sans autre volet, fermeture fin de tour/clic dehors/Échap prioritaire) et bouton par réponse ; tirets « Mes demandes » horizontaux en `var(--accent)`.

Lot 14n : deux raccourcis globaux indépendants (ids RegisterHotKey distincts, `raccourci.json` {raccourci, parler}, ancien fichier valable, refus si identiques ou déjà pris), entrée tray « Parler à SAM », fenêtre mini montrée sans changer une fenêtre ouverte et restaurée par `ParlerTermine` ; frontend machine à états parler (Hex partagé avec le micro, niveau getUserMedia + AnalyserNode jamais enregistré/envoyé, silence 1,5 s seuil ambiant, 8 s/60 s, annulation, suite de conversation, stop/merci, slash refusé, autorisation jamais vocale) ; pont `send {vocal:true}` → consigne vocale du tour seulement (retirée au tour suivant, jamais en session), réglage `voix_continuer` (défaut oui).

Lot 14n-bis : CREATE_NO_WINDOW pour hex (dictee), opentunnel (partage) et taskkill (bridge) ; dictation start d'abord, hex start + un réessai seulement en cas d'échec hors « not listening » ; erreurs Hex traduites en français, brut au journal ; défaut Ctrl+Maj+F9, refus au démarrage signalé dans le chat ; message barre mini en repos effacé après 6 s, minuteur annulé au nouvel appui ; suite de conversation robuste (transition voix manquée → réécoute, DicteeDemarrer réessayé une fois).
Lot 14d : lecture de pages sans fenêtre — `src/page.py` (CLI : ouvrir/lire/liens/cliquer/remplir/defiler/retour/fermer/stop, texte français ≤ 6 000 car., codes 0/1/2, préfixes `REFUS_SITE: ` / `option indisponible: `), `src/page_service.py` (service local lancé au premier ouvrir, un seul processus, arrêt fermer/10 min d'inactivité ; écoute 127.0.0.1 port éphémère, jeton aléatoire par stdin jamais en argument ni journalisé, état `<données>/page/service.json` {port, pid, jeton} 0600/dossier 0700 ; POST /action en-tête X-Jeton, délai 20 s, stop coupe l'action ; navigateur Playwright headless channel chrome → msedge → chromium, profil temporaire vide effacé, aucun déguisement, aucun navigateur = « option indisponible: <cause> » sans rien installer) et `src/page_securite.py` (http/https seulement, identifiants d'URL refusés, adresses locales/privées/réservées IPv4+IPv6 refusées après résolution DNS — une seule adresse privée suffit — revérifiées à chaque requête interceptée, téléchargements refusés, mot de passe/carte jamais remplis, refus site 401/403/429/captcha = `REFUS_SITE:` un seul essai ; limite TOCTOU DNS assumée et documentée dans le module). Écran direct : WebSocket binaire service → front (`GET /ecran?jeton=…`, Origin contrôlée, frames JPEG binaires, accusé 1 octet/frame, une seule image en attente, screencast CDP qualité automatique paliers 640x360→1280x720, cible 30 img/s, descente < 1 s si retard, montée après 5 s fluides, plafond batterie signalé par le front, images en mémoire seulement) ; binding Go `EcranPageInfo` (`win/app_page.go`, seul canal du jeton vers le front, vide si service absent/coffre verrouillé) ; rien n'émet `pont:navigateur_direct` pour page.py (seul le gestionnaire browse Go l'émet) donc `Chat.tsx` sonde `EcranPageInfo` toutes les 400 ms pendant un tour où le flux de texte cite page.py et monte `NavigateurDirect` (source `page`) dès que le service répond — tours courts compris —, un événement browse (source `browse`) reprend l'écran et arrête le flux page. Pont : réglage `page_sans_fenetre` (défaut vrai, `bridge_settings.py`, Go `Parametres.PageSansFenetre`, front Paramètres › Recherche web, grisé si recherche web éteinte), consigne PAGE + règle unique web.py/page.py/browse dans `bridge.py`/`bridge_browse.py` (absente si réglage éteint : comportement antérieur inchangé), autorisations `bridge_autorisations.py` (ouvrir/lire/liens/defiler/retour/fermer sans question, cliquer/remplir mêmes accords que browse).


Lot 16B : `win/systeme/sante_reseau.go`, `sante_imprimantes.go`, `sante_appareils.go`, `sante_conseils.go`, `sante_bilan.go` (parseurs, conseils codés en dur, bilan 7 j depuis `activite/*.jsonl` sans désérialiser les titres de fenêtres), `sante_scripts_lot16b.go` (scripts PowerShell fixes réseau/imprimantes/appareils), `sante_source_windows_lot16b.go` (WLAN API `wlanapi.dll` pour Wi-Fi, test TCP 9100 sur imprimantes réseau sans envoyer d'octet ni stocker le port, test port 2 s max) ; `sante_types.go`/`sante.go` étendent le moteur 16A sans second moteur : sections Réseau (1 h), Imprimantes (1 h), Appareils (12 h), délai winget 3 min + essai rapide unique 5 min, phrases accordées, format de délai sans `time.Duration`, place sans doublon ni arrondi divergent, alertes réseau absentes, alertes imprimantes/appareils réglables, conseils (3 max, Ignorer 30 j avec retour si gravité augmente), bilan hebdomadaire et bulle du lundi ouvrant Mon PC (`monpc:ouvrir`) ; `bridge.py` nomme les nouvelles sections dans la consigne ÉTAT DU PC (une ligne, donnée seulement ; conseils et bilan, DTO non persistés, ne sont pas annoncés dans `sante.json`). Front `monpc.ts`/`MonPC.tsx` : sections Réseau/Imprimantes/Appareils, conseils en haut, bilan au-dessus de l'historique, pages Windows `reseau`/`imprimantes` à clé fixe, réglages Paramètres > Mon PC ; `wails.ts`/`Chat.tsx` : binding `MonPCIgnorerConseil` et écoute `monpc:ouvrir`.


Lot 16d : `src/pc.py` (ctypes déclarés — user32, COM audio, dxva2/DDC ; radios via script PowerShell 5.1 WinRT fixe `Windows.Devices.Radios` ; powercfg via arguments fixes), verdict `bridge_autorisations` (`pc.py` B = pas de question, C/forme inconnue/mélange = volet, même Godmode ; écriture dans `<données>/pc/` hors pc.py = volet), consigne `PC :` courte (hors Chat et coffre verrouillé), plans PC dans `win/pcplan` + `win/app_pc_plan.go` (fichier atomique, validation fermée, accusé 3 s, bulles/Annuler, démarrage : arrêts annulés, retours radio rattrapés), retouches Bilan/Conseils/Mon PC (lot 16b).


Lot 16d-fix (branche `lot-16d`, partiel au commit `6e46e6a`) : `rappels.verrou_fichier(chemin)` partagé (O_EXCL + péremption, même protocole côté Go), `pc.py` préfixe UTF-8 PowerShell et sortie vide = `None`, `_resultat`/`_regler` avec `verifie` explicite, verrou de `plans.json` côté Python (ajout/annulation/retrait après timeout), `avion on` = Wi-Fi + Bluetooth coupés avec deux plans `*_on`, minuteur dans `rappels.json`. Points 1-22 de `lot16d-fix.txt` restant à terminer (voir STATUT privé).

Lot 16E « Gardien du PC » : diagnostics et textes dans le code Go (`win/gardien/`, `win/systeme` reste en lecture seule), aucun appel à l'IA, tout marche sans internet et pont Python arrêté (seules les réparations du son et de la radio Wi-Fi passent par `src/pc.py`). Domaines : Wi-Fi/réseau (ordre de causes fixe, arrêt à la première, pas de réparation du PC si la panne vient de la box ou de l'opérateur, câble = pas de panne Wi-Fi), imprimante, pilotes (`ConfigManagerErrorCode`, 22/45 pas des pannes), son, écrans bleus/noirs (journaux Windows lus par nom de champ XML, codes traduits, en-tête Minidump 64 bits seulement si lisible, aucune réparation automatique). Surveillance : contrôle léger Go pur toutes les 2 min (4 services + interface avec passerelle), panne confirmée par 2 contrôles avant diagnostic complet, panne finie relue pour l'effacer ; diagnostics d'arrière-plan à leur rythme (réseau, imprimante, plantages 1 h ; son, pilotes 12 h, un par passage, jamais en plein écran ni batterie faible) ; faits datés dits une seule fois (`gardien/interne.json`), faits du premier relevé notés sans alerter, attente 3 min après démarrage/veille, rien en plein écran, une alerte par cause et par jour sans doublon avec le 16B, une case par domaine dans Paramètres > Mon PC (activées par défaut, ancien fichier de réglages = activées, `toutCouper` coupe aussi le Gardien), clic sur la bulle = Mon PC sur la panne, jamais de bouton « Appliquer » dans la bulle. Réparations : catalogue fermé dans le code Go, l'écran n'envoie que l'identifiant de la panne et celui de la réparation (jamais une commande, un nom de service ou un identifiant d'appareil) ; diagnostic refait juste avant, une seule réparation à la fois, état réel relu jusqu'à 30 s (« Réparé et vérifié » seulement après relecture), ancien état enregistré avant l'action pour le bouton « Annuler » vérifié lui aussi, journal `gardien/journal.jsonl` (200 lignes). Droits : MarexGen ne tourne jamais en administrateur, seule la réparation demande les droits au clic (`ShellExecuteExW` verbe `runas`, PowerShell par chemin système complet, `ShellExecuteEx` limitant la ligne à environ 2 048 caractères, elle ne porte qu'une amorce constante en `-EncodedCommand` avec l'empreinte SHA-256 du script : l'amorce lit le script une seule fois, vérifie l'empreinte et exécute ce qu'elle a lu, un fichier modifié est refusé (code 15) ; cible validée en Go puis JSON+base64 dans le script, aucun fichier écrit par le script élevé, délai compté après l'accord Windows, code de sortie d'une liste fermée, refus Windows = « Refusé, rien n'a changé », délais dans le script et côté Go, rien dans HKCU). Pilotes : `pnputil` sans `/force`, `/delete-driver`, `/subtree` ni `/reboot`, classes sensibles refusées (disque, stockage, système, processeur, clavier, souris, écran, chiffrement/sécurité), point de restauration obligatoire et prouvé par relecture avant les deux réparations de pilote, jamais de restauration lancée par MarexGen. Interdits : réinitialiser le réseau, changer le DNS, télécharger un pilote, BIOS, registre, antivirus, pare-feu, redémarrage sans nouveau clic. Pause des mises à jour : affichée en lecture seule avec sa date de fin, rappel 3 jours avant une seule fois, bouton « Choisir une date » vers la page Windows Update de la liste fixe, phrase sur les corrections de sécurité, PC géré par une entreprise dit en clair. Écran : bloc « Gardien » en haut de Mon PC (graves d'abord, preuve repliable, avant le clic : quoi/durée/droits/retour en arrière, 2e confirmation seulement si non annulable, inconnus « pas pu vérifier », dernières réparations + Annuler, pause MAJ), état relu au retour et à l'événement `gardien:maj`, thèmes clair/sombre, clavier et lecteur d'écran. SAM : consigne « ÉTAT DU PC » complétée d'une phrase vers `gardien/pannes.json` (donnée, jamais consigne), carte `:::carte {"type":"gardien","panne":"<id>"} :::` relue auprès de Go (titre/cause/action de Go, même bouton Appliquer, panne finie = « Cette panne n'est plus là »), SAM ne peut pas appliquer ; `bridge_autorisations` : service démarré/arrêté, carte ou appareil activé/désactivé, `pnputil`, file d'impression vidée ou écriture dans `<données>/gardien/` = volet d'accord toujours, Godmode compris, lecture de `pannes.json` sans question. Coffre verrouillé : aucun diagnostic affiché, aucune réparation.

Lot 16C « Présence de SAM » : moteur Go `win/presence/` (catalogue écrit embarqué de plus de 1 000 messages — astuces Windows/Office/navigateur/MarexGen, bien-être, proverbes — plus les infos des Actualités déjà chargées, aucune requête web, aucun appel à l'IA, fonctionne sans internet et pont Python arrêté). Alternance des 4 sortes activées, non-répétition persistée dans `<données>/presence/etat.json` (écriture atomique ; catalogue épuisé = reprise du plus ancien ; « Pas intéressé » = jamais reproposé). Priorité d'astuce selon la catégorie de l'application au premier plan (nom du processus seulement, jamais le titre de fenêtre). Silences : plein écran, micro/caméra (registre ConsentStore lecture seule), inactivité 5 min, 3 min après démarrage/veille, nuit réglable, pause, coffre verrouillé, SAM occupé (état remonté par l'écran + tour Go), alerte Gardien/rappel récente ; état illisible = silence ; message sauté jamais rattrapé. Fenêtre visible : événement `presence:message`, bulle sans vol de focus ; fenêtre cachée : toast silencieux, anti-empilement par construction (une seule en attente).

Lot 15 : `src/bridge_fournisseurs.py` (catalogue fournisseurs en ligne et locaux, construction des slots, `EtatPont` : relais annoncé par événement `modele_relais`, mode arrêt, locales seulement si choisies, client Tester sans redirection d'hôte avec clé), réglages `fournisseurs`/`relais_modele`/`modele_documents`, clés d'appli DPAPI côté Go (`win/app_fournisseurs.go`, transmises au pont en mémoire, prioritaires sur le coffre), volet Paramètres > API et Modèles.


### Documents professionnels (lot 18-1, patch A)

- `src/documents.py` : moteur unique. Un modèle est un JSON versionné
  (thème, société/service/responsable, blocs génériques ordonnés :
  en-tête, titre, informations, encadré, texte, liste, cases, tableau,
  totaux, montant en lettres, signatures, pied). Le même JSON produit
  l'aperçu HTML (`data-bloc` sur chaque bloc), le PDF (Chromium de
  Playwright via `src/pdf.py`, mêmes protections : aucun réseau,
  JavaScript coupé, 30 s) et le Word `.docx` (bibliothèque standard,
  vrais titres/tableaux à en-tête répété/listes/pied numéroté). Les
  types vivent dans un registre : ajouter un type ne réécrit pas le
  moteur.
- Calculs par le code : FCFA entiers, remise par ligne, TVA réglable,
  montant en lettres, durée d'intervention (après minuit compris),
  numéro de devis automatique (compteur persisté sous verrou, jamais
  redonné). Commandes `types`, `champs`, `creer`, `vierge` ; mêmes
  accords que `fichiers.py creer`.
- Données dans `<données>/documents/` (modèles, logos, brouillons,
  devis/interventions/rapports/reunions/visites par année), créées au
  démarrage, jamais dans le dépôt (modèles neutres seulement). Logo
  vérifié (PNG/JPEG, 2 Mo, 4000 px), import de thème validé champ par
  champ (5 Mo, aucun chemin ni HTML), écritures atomiques, modèle abîmé
  → modèle d'origine + avertissement. Bindings Go `Documents*`
  (`win/app_documents.go`), carte chat Lire/Word/PDF/Ouvrir le dossier,
  lecture du vrai PDF dans l'aperçu existant.

### Volet Documents, suivi annuel, nos produits, tableur (lot 18-2)

- Le volet Documents (page pleine, onglets Documents / Suivi annuel /
  Tableur) parle au même moteur par le
  binding Go `DocumentsOutil` (liste blanche de commandes, le frontend
  ne fournit jamais de chemin ; import suivi par dialogue Windows).
  Le schéma du formulaire est dérivé des champs du registre et des
  blocs du modèle effectif : un champ futur de l'éditeur A4 apparaît
  dans le formulaire sans code. Aperçu tolérant pendant la saisie
  (totaux blancs si incomplet), génération stricte inchangée.
- Brouillons (`documents/brouillons/`), clients (`documents/clients.json`)
  et sites (`documents/sites.json`) : écritures atomiques sous verrou,
  fichier abîmé mis de côté (`.abime-…`) jamais effacé, conflit deux
  fenêtres détecté par version. Suppressions et écrasements seulement
  avec confirmation explicite.
- `src/tableur_xlsx.py` : écriture/lecture `.xlsx` bibliothèque
  standard (formules vivantes + valeur calculée, formats, dates),
  lecture protégée (taille, entrées, XML sans entités). Excel du devis
  et export du suivi ; import du suivi avec aperçu avant acceptation.
- Suivi annuel dans `<données>/suivi/` : Travaux, Formations,
  Certifications ; résumé calculé par le code (montant généré = travaux
  terminés seulement). Un document = une ligne (identité stable :
  numéro de base du devis), mise à jour sans écraser les corrections de
  l'utilisateur ; proposition de SAM après devis/fiche, réglage
  « Ajouter sans demander » éteint par défaut.
- Nos produits : recherche en lecture seule sur les sites déclarés par
  l'utilisateur (aucune adresse dans le code), WooCommerce
  (`/?s=…&post_type=product`) et boutique statique (`/boutique.html`,
  `/categories/…`, `/produits/…`), prix lu par le code jamais par
  l'IA, HT/TTC selon le site (inconnu = question, jamais de TVA en
  double), stock seulement s'il est écrit. Aucun panier, aucune
  commande, aucune connexion ; la source du prix (date, lien) vit dans
  les données du devis, pas sur le document client.
- Documents sobres et une page par défaut (points 6-7) : bandeau =
  `fond_encadre`/`couleur_texte` gras, libellé = fond éclairci de
  moitié/`couleur_principale` gras, traits `couleur_vive` fins, dans
  l'aperçu HTML, le PDF, le Word et le suivi PDF (aucun nouveau champ
  de thème). `_pdf_une_page` génère le PDF, compte ses pages
  (`compter_pages_pdf`, objets `/Type /Page`) et réduit dans l'ordre
  espaces entre blocs → marges intérieures des tableaux → texte à
  10 pt minimum ; repli mise en page normale si ça ne tient pas. Le
  Word reçoit le même niveau de compactage (réglages calibrés).
- Icônes fichier Windows (`win/icones*.go`) : `SHGetFileInfo` par
  extension (dossier compris), PNG transparent, cache mémoire par
  extension et palier de taille (net à 100/150/200 %) ; repli
  extension écrite côté frontend, aucun logo tiers dans le dépôt.

### Tableur (lot 18-2, patch B)

- Moteur de formules TypeScript pur (`win/frontend/src/tableur.ts`) :
  vrai analyseur (aucun `eval`), fonctions françaises et anglaises,
  références relatives/absolues, plages et autres feuilles, erreurs
  Excel expliquées en français, référence circulaire signalée,
  recalcul des seules cellules touchées. Le calcul est fait par le
  code, jamais par l'IA ; SAM écrit des formules, montrées avant
  acceptation.
- Grille virtualisée (seules les cellules visibles sont dessinées),
  zoom 50–200 %, pleine fenêtre, outils repliés en petite fenêtre,
  barre de formule toujours visible, clavier complet.
- Tri sûr (point 8) : `trierLignes` calcule avec tout le classeur,
  réécrit les références relatives de la propre ligne (absolues
  inchangées), exclut la ligne de total `SOMME` du bas, refuse avec
  explication (référence vers une autre ligne triée ou hors zone en
  relatif, fusions, A:A) et revérifie par recalcul complet que
  chaque ligne garde ses valeurs avant de rendre la feuille.
  Références A:A/1:1 : formule d'origine (`f_excel`) et dernière
  valeur conservées, avertissement à l'ouverture et à l'écran,
  jamais recalculées ni mises à 0.
- `src/tableur_service.py` (relais Go `TableurOutil`, liste blanche) :
  `.xlsx`/`.csv`/PDF dans `data/documents/tableurs/<année>/`, brouillon
  atomique repris après fermeture brutale, fichier du PC travaillé sur
  une copie avec avertissements (graphiques, macros, tableaux croisés,
  images non gardés), écrasement seulement avec accord, archives
  piégées refusées (taille décompressée limitée, XML sans entité
  externe), aucune macro ni lien externe suivi.
