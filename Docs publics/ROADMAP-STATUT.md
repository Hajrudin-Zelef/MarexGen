# État du projet & feuille de route — MarexGen

Dernière mise à jour : **2026-12-25** (lots **14g à 14i**, **14c** navigateur
de SAM en direct, **14c-bis/ter/vitesse**, **lots 14j-1** et **14j-2**, puis
**lot 14k** : serveur média local, lecteurs vidéo/audio, VLC/MPC et YouTube
dans le chat, puis **lot 14l** : voix de SAM (voix locales Windows) et volet
Voix, puis **lot 14m** : rangée d'icônes sous les réponses, pouces, partage,
raisonnement on/off par modèle et volet « Mes demandes »).
Ce document reflète l'état livré et les limites connues ; l'architecture est
dans `ARCHITECTURE.md`.

---

## 1. Livré

| Bloc | État | Détails |
|---|---|---|
| **Phase 1 — chat** | ✅ livré | streaming, scrollback OpenCode, sessions persistées, méta complète, modèles multi-fournisseurs + bascule auto, coffre, sécurité |
| **Paramètres & capacités** | ✅ livré | 11 sections (thème/palettes, agent, navigateur, dictée, API, compétences, crédit, coffre, FAQ, connecteurs, remote), permissions, volet d'écriture |
| **Mémoire par session** | ✅ livré | store `data/memoires/`, garde-fous de suppression, global archivé |
| **Commandes slash** | ✅ livré | 17 commandes + autocomplétion + panneau Aide |
| **Browse (navigateur réel)** | ✅ livré | binaire `browse` + repli Chromium honnête (Windows : pas de Smart App Control signé) |
| **Hex (dictée/vocal)** | ✅ livré | micro, barre d'enregistrement, mode Dicter/Vocal |
| **Remote (partage téléphone)** | ⚠️ livré mais inactif sur Windows | OpenTunnel amont **Unix-only** (aucun binaire Windows) — UI repli honnête |
| **Portable plug-and-play** | ✅ livré | bundle avec Python/Chromium embarqués, `scripts/assembler-portable.ps1`, données → `%APPDATA%\MarexGen`, premier lancement crée le coffre |
| **DeepSeek V4.1 Flash 1214** | ✅ livré | OpenRouter `deepseek/deepseek-v4.1-flash-1214` + tarifs, DeepSeek direct `deepseek-flash`, OpenCode Go `deepseek-v4.1-flash` |
| **Repliage de la sidebar** | ✅ livré | bouton discret + mini-bouton de rouverture, état mémorisé |
| **Coffre v2 (scrypt)** | ✅ livré | KDF scrypt + sel, lecture v1+v2, script de conversion |
| **Lot stabilité** | ✅ livré | timeouts 10 min (volet + « Continuer ») avec **refus explicite**, purges de clics obsolètes, troncature des flux à 64 Ko, sessions durables (tmp unique + fsync), superviseur : compteur remis après vie saine + bouton **Relancer l'agent**, `pont.log` avec rotation |
| **Lot rapidité** | ✅ livré | import Open Interpreter en arrière-plan (délai 120 s, import tardif débloque la connexion, session restaurée **une seule fois**), statuts limités à 1/s, sessions : JSON compact + cache `lister()`, transcript chargé en **un seul dispatch** (`chargerTranscript`), police réduite au latin |
| **Lot moteur + navigateur** | ✅ livré | calcul des messages en **une passe** (3 000 conversations comparées : résultat identique), **durée max d'un tour 5 min** (`BUDGET_REPONSE_TOUR`) avec message clair — un modèle déjà répondu n'est jamais coupé ; navigateur : pilote Playwright réutilisé, page/contexte fermés détectés et relancés, réessai unique |
| **Lot robustesse** | ✅ livré | détection d'un pont **gelé** (commande `ping` toutes les 30 s, 3 échecs → kill + relance, sauf événement récent < 90 s), **kill d'arbre de processus** (groupe POSIX / `taskkill /T` : plus de Chromium orphelin), commande `ping` répondante même sans auth |
| **Lot zone de notification** | ✅ livré | instance unique, fermer = cacher, icône près de l'horloge (menu Ouvrir / **Lancer au démarrage de Windows** / Quitter), démarrage caché `--cache` via HKCU `Run`, bulles Windows quand la fenêtre est cachée ou sans focus (réponse finie, accord attendu), infobulle « en train d'écrire… » pendant un tour |
| **Lot mode compact** | ✅ livré | fenêtre 380×180 toujours au premier plan (coin bas-droit de la zone de travail, position mémorisée dans `fenetre.json`), dernier message + voyant + saisie + Agrandir/Arrêter/Réduire, bascule auto si cachée à `tour_debut`, restauration exacte (maximisé compris), Chat jamais démonté |
| **Lot compact utilisable** | ✅ livré | panneau latéral pleine hauteur par défaut, taille/position mémorisées, conversation entière et adaptative (fenêtre étroite : barre latérale en surcouche), zoom 70–160 %, transparence 30–100 %, barre mini après 20 s d'inactivité avec compteur de notifications |
| **Lot 8 — surveillance du PC** | ✅ codé (à tester sur Windows) | relevé lecture seule toutes les 5 min (`systeme/instantane.json`), activité chaque minute (7 jours), bulles d'alerte une fois par cause et par jour (disque < 10 %, service auto arrêté, nouveau programme au démarrage, CPU > 80 % 5 min, RAM libre < 10 %), consigne à l'agent |
| **Lot 9 — tâches + résumé du matin** | ✅ codé (à tester sur Windows) | panneau Tâches (`taches.json`), propositions de l'agent ajoutées seulement au clic, résumé du matin une fois par jour après 6 h dans une session dédiée (bulle, pas de fenêtre qui surgit, aucun code exécuté), bouton « Faire le résumé maintenant » |
| **Lot 10 — glisser-déposer + presse-papiers** | ✅ codé (à tester sur Windows) | fichiers lâchés sur la fenêtre (tous modes) et sélecteur Windows → pièces jointes envoyées par chemin ; presse-papiers : texte (bloc délimité) ou capture (PNG) avec consigne au choix |
| **Lot 14f — nouvel accueil, barre, halo** | ✅ codé (à tester sur Windows) | salutation + 3 raccourcis arrondis (remplacés par 4 cartes au 14h), barre 56 px multi-lignes (menu + réorganisé, indicateurs, Chat \| Agent), fond halo 7 palettes contrasté 4,5:1, prénom + interrupteur Apparence |
| **Correctifs 14f + permissions + barre** | ✅ codé (à tester sur Windows) | thème clair sans transition + `overflow-x` sidebar, bouclier toujours visible et cliquable, globe toujours visible, sélecteur 36 px / 13 px / 180–300 px puis `field-sizing` 110–180 px (compact inchangé), ancien prénom par défaut supprimé partout (clé `prenom_accueil` vide par défaut, ancienne clé ignorée, jamais envoyée au modèle), modes **Plan / Build / Auto** (couleurs, descriptions, Maj+Tab), ligne d'indicateur au-dessus de la barre |
| **Lot 14g — actions sensibles, vie privée, raisonnement** | ✅ codé (à tester sur Windows) | consignes fixes VIE PRIVÉE ET LOI / ACTION SENSIBLE / RAISONNEMENT (1990 car. ≤ 2000, tous modes + Godmode) ; `action_sensible(code, langage)` (position de commande shell + AST Python subprocess/os.system texte et liste, formes PowerShell/registre/winreg/envoi, `powershell -EncodedCommand` → commande masquée, exception locale stricte localhost/127.0.0.1/::1) ; volet TOUJOURS pour action sensible (avant session/Auto/Godmode), `extrait` de la ligne reconnue (200 car. max, secrets masqués), `elever`/`session` bloqués, valeur absente = refus ; description Auto mise à jour |
| **Lot 14h — étapes, filtre web, accueil en cartes, sessions, refus** | ✅ codé (à tester sur Windows) | phrases de travail rangées dans les étapes (règle stricte, segment par segment, réponse figée non arrêtée, affichage seul) ; filtre de pertinence `web.py` sur `chercher` seulement (mots vides FR/EN, préfixe 5 lettres au début d'un mot, mot entier ± s/x, références type C3530 sans espaces/tirets, années 19xx/20xx seules et nombres 1–2 chiffres ignorés, A4/C5 en mot entier, repli liste d'origine) ; accueil 4 cartes 2×2 et « Chat \| Agent » toujours sur la ligne du mode ; session active en évidence (`aria-current`), résumé du matin plus rouvert au démarrage (vierge non enregistrée, `resume_matin`), `mode_tour` figé au début du tour (sauf « Passer en Agent »), refus/délai via événement `refus` (`.bloc-refus`, tour non coupé), pied « Arrêté » par tour, « D'accord, j'ouvre… » reconnu |
| **Lot 14i — démarrage par l'icône** | ✅ livré | `chemins.TrouverRacine` retrouve `src/bridge.py` depuis `win/build/bin` (icône, démarrage Windows), `CREATE_NO_WINDOW` pour le pont (`proc_windows.go`), `CoffreExiste` renvoie une erreur si le pont est muet au lieu de « pas de coffre » |
| **Lot 14c — navigateur de SAM en direct** | ✅ codé (à tester sur Windows) | package Go `win/navigateur/` : `browse tabs` (sans `--json`, format 0.5.2), choix d'onglet (lent=false + lastUsed postérieur au tour, sinon id cité par le code/sortie browse de SAM, le plus récent gagne, onglet personnel jamais montré), enregistrement 10 im/s qualité 50 (`mxlive-<uuid>.mkv`, `.partial` en lecture partagée, JPEG `FF D8…FF D9`, 5 im/s max, une image en attente), rotation 60 s, repli `browse screenshot` (fichier absent/3 s sans image/enregistrement de SAM en cours sans jamais l'annuler), priorité `browse recording` (notre enregistrement annulé puis repli), pause `browse handoff` avant exécution (dernière image effacée), reprise à la commande browse suivante, cancel garanti (fin de tour, Arrêter, fermeture, mort du pont) et nettoyage `mxlive-*` au démarrage (cancel préalable, verrouillé ignoré/réessayé) ; Arrêter interrompt la commande en cours et efface l'écran aussitôt ; 3 échecs = écran coupé pour le tour ; réglage « Voir le navigateur en direct » (défaut activé, éteint = aucun enregistrement) ; bloc En direct sous les étapes (titre, domaine, Agrandir, Masquer), compact en ligne, images en mémoire seulement, ligne de bilan par tour dans pont.log ; correction Conversation : une seule « 1 étape » après refus et ligne « Sources : » masquée avec pastilles (Copier/session intacts) ; **sans calque de clics** (conditions non vérifiables hors Windows/browse) |
| **Lot 14j-1 — fichiers, aperçu, Ouvrir avec** | ✅ codé (à tester sur Windows) | `win/fichiers/` : identifiants aléatoires (chemins de confiance Go seulement : sélecteur, dépôt `runtime.OnFileDrop`, captures, session rouverte), refus sans accès disque des chemins réseau `\\`/`//`, `\\?\`/`\\.\`, flux `:`, périphériques, dossiers, protégés (`.env`/`.env.*` par nom, `.key`/`.pem`, test Go/Python, `facture.envoi.pdf` lisible), liens résolus + revalidation taille/droits à chaque ouverture, 6 Mio inclus, UTF-8/UTF-16/1252, HTTP `/fichier/<id>` (liste fixe de Content-Type, nosniff, HTML/SVG text/plain), copie temporaire+renommage (même fichier refusé, échec propre) ; barre vignettes images/cartes + aperçu, message image unique/plusieurs (+N) avec bloc joint exact masqué mais conservé, aperçu (Copier/Télécharger/Fermer, clavier/focus, texte virtualisé 1 Mo, coloration ≤ 200 Ko, HTML/SVG en texte, images zoom/flèches, PDF WebView2 + repli, Word/Excel autre, trop grand/introuvable), « Ouvrir avec » (liste élargie d’exécutables normalisée, Afficher dans le dossier seul), `Chargement de la page…` dans En direct, bouton ↓ hors zones cliquables |
| **Lot 14j-2 — SAM lit/crée, PDF, carte fichier** | ✅ codé (à tester sur Windows) | `src/fichiers.py` : `lire` par morceaux 5 500 car. sans trou/doublon (UTF-8, UTF-16 BOM, Windows-1252, PDF pages numérotées/scannées/protégé via `corpus.lire_pdf`, DOCX via `corpus.lire_docx`, refus réseau avant accès disque, protégés identiques à `win/fichiers`, binaire refusé), `creer` sans écrasement (`nom (2)`, lien atomique + repli exclusif, création simultanée, noms interdits/nettoyés, CSV UTF-8 BOM + `;`, `.js/.ps1` permis, échec sans reste) ; `src/pdf.py` processus séparé (markdown-it-py `html=False` + tableaux, images en texte alternatif, Chromium Playwright headless, JS off, hors ligne, requêtes bloquées, 30 s, fermeture garantie, repli `.md` + note) ; permissions : `semble_ecriture` = écriture pour `fichiers.py creer`, non pour `lire`, écriture si variable (Plan/Build/Auto + volet inchangés) ; consigne unique `FICHIERS :` ≤ 900 car. hors chemins, stable, absente en mode Chat (blocs Markdown en `~~~`) ; `tour_fin.fichiers` (cartes de la réponse finale, 10 max, réparation du seul champ `chemin`), Go enregistre `tour_fin.fichiers` avant relais et les cartes assistant de `session_chargee` (cartes utilisateur ignorées) ; frontend nom en attente pendant le flux puis composant 14j-1 / carte grise « Fichier introuvable » |
| **Lot 14k — médias, VLC/MPC, YouTube** | ✅ codé (à tester sur Windows) | serveur HTTP `win/fichiers/media.go` sur 127.0.0.1 seulement (port libre, jeton 16 octets par fichier, `/media/<jeton>` par `http.ServeContent` Range sans limite ni mémoire, Host exact, GET/HEAD, nosniff/no-store, arrêt avec l'app) + `/youtube/<id>` (iframe youtube-nocookie, CSP limitée) ; listes de lecture refusées partout (`m3u, m3u8, pls, xspf, asx, wpl, cue`) ; formats vidéo/audio, avi/wmv/wma → carte VLC direct, mkv/mov tentés dans le chat puis repli « Ce format ne se lit pas ici » ; lecteur vidéo 640×360 proportions gardées, musique carte basse, un seul média à la fois, arrêt au changement de session/fermeture aperçu, boutons VLC/Ouvrir avec/Télécharger, `lire:true` seulement après un tour en direct (jamais session rouverte), même lecteur dans l'aperçu ; carte `youtube` id strict 11 car., gris + Lire en session rouverte, iframe au clic/écran, bouton Ouvrir sur YouTube ; `src/media.py` (`chercher` Vidéos/Musique/Téléchargements/Bureau Windows/OneDrive, accents/casse/ordre ignorés, 6 niveaux, 10 s, 20 résultats, liens/protégés non suivis ; `vlc` registre puis Program Files, file:///, interface HTTP 127.0.0.1, pause/lecture distinctes, volume/avance/état, mot de passe jamais affiché ; `mpc` ; `disponible`) ; `semble_ecriture` : media.py non-écriture ; consigne fixe `MÉDIAS :` ≤ 900 car. hors chemins absente en mode Chat ; aperçu PDF sans « Lecteur PDF indisponible ? » ; docs GUIDE/ARCHITECTURE/ROADMAP |
| **Lot 14l — voix de SAM et volet Voix** | ✅ codé (à tester sur Windows) | `src/voix.ts` (WebView2 `speechSynthesis`, voix locales françaises fr-FR puis fr-*, jamais en ligne seules, `voiceschanged`, découpage ≤ 180 car. nombres intacts, un morceau à la fois, génération anti-onend tardif, pause/reprise/arrêt, erreurs) + `texteALire(markdown)` pur (code → « bloc de code », tableaux → « tableau », titres de cartes, liens sans adresse, sans balises/CHOIX/sources/méta/étapes/émojis/marques, plafond 12 000 + « La suite est à l'écran ») ; bouton Écouter/Pause/Arrêter/Reprendre sous chaque réponse (absent en flux/texte vide, compact compris) ; source sonore unique avec `media.ts` ; lecture auto désactivée par défaut, seulement tour en direct réussi sans média auto ; carte invisible `{"type":"voix"}` (Python/Go/front) lue même si réglage éteint, rien en session rouverte ; arrêts micro/envoi/Stop/session/suppression/déconnexion/fermeture/Échap (prioritaire) ; volet Paramètres **Voix** (id `dictee`) : voix françaises locales, autres langues, en ligne avec « Le texte lu est envoyé à Microsoft », vitesse 0,7–1,5, interrupteur auto, Essayer, « Aucune voix française sur ce PC » + « Ajouter une voix » (`OuvrirReglagesVocaux` sans argument → `ms-settings:speech`), dictée Hex inchangée ; réglages `voix_nom`/`voix_vitesse`/`voix_auto` validés (ancien fichier valable) ; consigne fixe `VOIX :` ≤ 300 car. absente en Chat ; docs GUIDE/ARCHITECTURE/ROADMAP |
| **Lot 17 — Actualités** | ✅ codé (à tester sur Windows) | page pleine place du chat (sidebar visible, chat conservé derrière, point sur Accueil si SAM attend une réponse), fil une colonne 760 px, logo 32 px, entrée sous Rappels + pastille 99+ (aucune notification), 57 sources relevées (55 flux RSS/Atom + Hugging Face Papers et Artificial Analysis lus par des lecteurs dédiés) par Go au déverrouillage puis 10 min (30 cachée), aucun token pour afficher, onglets + sous-filtres, articles sans cadre, image proportions gardées ≤420×320, logo 20 px paramètres, pastille lettre en repli, raison de panne dans les paramètres, « N nouvelles » sans saut, Résumer/Pas intéressé + Annuler, Paramètres > Actualités (interrupteur, cases + état, ajout testé, retrait manuel, reset), client HTTP anti-SSRF/rebinding, images en cache local à jeton, coffre verrouillé = rien |
| **Lot 14m-bis — colonne Raisonnement, tirets visibles** | ✅ codé (à tester sur Windows) | pouce bas rotation dans `<g>` ; colonne Raisonnement (flux masqué/regroupé, reset changement de modèle, session bornée, bouton par réponse, Échap prioritaire) ; tirets horizontaux `var(--accent)` clair/sombre/dense |
| **Lot 14n — parler à SAM** | ✅ codé (à tester sur Windows) | 2e raccourci Ctrl+Maj+F9 (défaut 14n-bis) + menu icône, écoute Hex fin de phrase par silence, réponse lue, suite de conversation, sécurité voix stricte, tirets sous le bouton Mode compact |
| **Lot 14m — icônes, raisonnement, « Mes demandes »** | ✅ codé (à tester sur Windows) | `ActionsReponse` : ordre Copier, Relancer, Pouce haut, Pouce bas, Écouter, Partager, Données (icônes seules, `title`/`aria-label`, compact 320 px) ; méta historique identique repliée derrière Données (`title` complet, `aria-expanded`, `meta_ouverte` retenu, une par tour rattachée à sa réponse, « Arrêté » toujours visible, rangée absente → ligne comme avant, session rouverte sans méta → pas d'icône) ; pouces un choix/réponse, 2e clic enlève, session `reactions` persistée/rechargée via pont (`reaction` validé, session active, coffre verrouillé refusé, anciennes sessions compatibles), 4 remarques sur la dernière réponse relancent la même demande ; partage Markdown du texte affiché seulement (sans étapes/code/carte/CHOIX, sources en liens, secrets masqués conservés), copie ou fichier `.md` via dialogue Windows (nom nettoyé, 5 Mo, chemin dialogue seul) ; cerveau après le bouclier + menu + (4 états, `aria-pressed`, `raisonnement` par modèle max 100, `extra_body` DeepSeek/OpenRouter sans toucher `agent_chat.py`, OpenCode Go intact, jamais `none` si `mandatory`, catalogue OpenRouter 24 h/10 s/20 Mo en fond, `list_models.raisonnement`, changement de modèle) ; volet `MesDemandes` à droite (tirets, liste flottante 300 px/60 %, visible bleu, saut immédiat + surbrillance 1 s, suivi coupé sauf dernière en bas, clavier/Échap prioritaire, absent < 2/accueil/compact/étroit, 500 demandes fluides, > 40 tirets resserrés) ; docs GUIDE/ARCHITECTURE/ROADMAP |
| **Lot 14e — réponses en un clic** | ✅ codé (à tester sur Windows) | question finale + ligne CHOIX lue/masquée (jamais affichée ni copiée), boutons sous la dernière réponse, interrupteur Agent |
| **Lot 14b — moteurs de recherche** | ✅ codé (à tester sur Windows) | 9 moteurs ordonnés, chaîne web.py (40 s, mise de côté), clés DPAPI par moteur, Tester, volet 9 cartes |
| **Lot 14 — SAM à jour + cache** | ✅ codé (à tester sur Windows) | date/fraîcheur, cache recherches, sources consultées, images.py |
| **Lot 13 — recherche web** | ✅ codé (à tester sur Windows) | web.py, clé DPAPI, interrupteur, rôles web/browse |
| **Lot 11h — sécurité** | ✅ codé (à tester sur Windows) | filtres secrets entrée/sortie/flux, refus stricts, Godmode /hajrudin |
| **Correctif 11h-bis — caractère** | ✅ codé (à tester sur Windows) | ligne CARACTÈRE en tête des consignes (franc, sur le sujet, jamais d'invention, « Je ne sais pas », outils avant réponse, vérifié vs supposé) dans les deux modes |
| **Lot 11g — 4 nouvelles cartes** | ✅ codé (à tester sur Windows) | schema, liste, statuts, chiffres, émojis modérés |
| **Correctif 11f — images produit** | ✅ codé (à tester sur Windows) | browse execute JS_IMAGES og:image + secours Google Images, étape obligatoire |
| **Correctif 11e — cartes complètes** | ✅ codé (à tester sur Windows) | images produit, sources obligatoires, valeur auto, tool_result en étape, pluriels |
| **Correctif 11d — Arrêter fiable** | ✅ codé (à tester sur Windows) | stop 3 paliers noyau Jupyter, garde-fous 8 exécutions/10 min, synthèse après arrêt, étapes visibles avec tail |
| **Correctif 11c-bis — cartes + appels** | ✅ codé (à tester sur Windows) | marqueur `:::carte … :::`, code exécutable repliable, sorties rejouées repliées au rechargement (plafond 20 000 car.) |
| **Lot 11c — rendu propre** | ✅ codé (à tester sur Windows) | extraits nettoyés/fusionnés, appels repliables avec en-tête corpus, TÂCHE PROPOSÉE masquée, réponses façon ChatGPT (760 px, Segoe UI, bulle utilisateur, tableaux, code Copier, actions Copier/Relancer, bouton ↓), liens externes via OuvrirLien (https/http), sidebar icônes + rail, volet Corpus une barre + Effacer + cartes, cartes riches ```carte |
| **Lot 11b — corpus structuré** | ✅ codé (à tester sur Windows) | dossier par défaut `<données>/rag/` + 5 tiroirs créés au démarrage (README ignorés, jamais d'écrasement, seulement dans le défaut), index incrémental dès le démarrage, filtre `--dossier` (inconnu = erreur claire), comptages par tiroir (« (racine) » incluse), bouton Ouvrir le dossier (explorer.exe), consigne agent avec aiguillage et hiérarchie procedures > technique > corpus |
| **Lot 11 — corpus de documents** | ✅ codé (à tester sur Windows) | PDF/Word/Markdown/texte d'un dossier → index SQLite FTS5 (BM25, accents ignorés, incrémental, toutes les 10 min), panneau Corpus (dossier, état, erreurs, pages scannées, Réindexer, test de recherche), l'agent cherche d'abord et cite fichier + page ; dépendance ajoutée : `pypdf==7.4.2` |
| **Correctifs tests Windows (lots 7b–10)** | ✅ codé (à retester sur Windows) | barre mini décidée côté Go avec des faits Windows (curseur sur la fenêtre, premier plan + saisie récente, tour en cours) — l'ancienne règle « pas de focus » ne se déclenchait jamais ; saisie complète et adaptative en compact (le champ de texte était écrasé à 0 px, +/globe/permission/micro/pièces jointes cachés) ; glisser-déposer avec cadre de survol et avis si aucun chemin ; résumé du matin : message interne remplacé par « Résumé du matin » au rechargement, disques décrits en « % libre / % occupé » |
| **Lot 12 — raccourci global + rappels** | ✅ codé (à tester sur Windows) | Ctrl+Espace (réglable, désactivable) affiche/cache le panneau compact partout ; « rappelle-moi … à 15 h » → `rappels.json`, bulle à l'heure même fenêtre cachée, bandeau dans la conversation, rappels manqués signalés au démarrage, panneau Rappels (liste, ajout, suppression, raccourci) |
| **Contrôle automatique** | ✅ livré | `.github/workflows/ci.yml` : pytest + Go (vet/test/race/intégration) + Vitest/lint/build à chaque push sur `main` |

## 2. Santé (vérifications automatisées, dernier passage : 2026-12-25)

| Suite | Résultat |
|---|---|
| `venv/bin/pytest -q` | **486 passed, 4 skipped** (tests PDF réels ignorés : `markdown-it-py`/`playwright` absents du venv ici ; contrôle litellm 1.83.0 sauté : litellm absent du venv ; `test_m5` conditionnel chmod quand non-root) |
| `go test ./...` / `-race` | **ok** (8 packages ; `-race` vert au lot 14m) |
| `go test -tags integration ./...` | **ok** |
| `go vet ./...` + `GOOS=windows go vet/build` | **clean** |
| `npm test -- run` | **475 passed** (21 fichiers), exit 0 |
| `npm run build` | **exit 0** |
| `npm run lint` (oxlint) | **exit 0** (warnings fast-refresh connus) |
| CI GitHub Actions (push `main`) | **success** — run `51778173114` (53 s) pour le lot 14k-quater ; lots 14l et 14m non poussés (patch seul). `.github/workflows/ci.yml` (3 jobs : pytest / Go+race+intégration / Vitest+lint+build, checkout manuel SHA-256) |

## 3. Limites connues (assumées)

- **OpenTunnel** : amont v0.7.0 Unix-only — pas de partage téléphone actif sur
  Windows jusqu'à une release Windows de l'amont (code conservé).
- **Browse** : binaire externe non signé ; Smart App Control peut bloquer →
  repli Chromium (documenté dans `DEPANNAGE-FAQ.md`).
- **Permissions** : consignes par tour, **pas un sandbox OS** (`SECURITE.md`).
- **Exe non signé** : SmartScreen peut demander « Exécuter quand même ».
- **Pièces jointes avant le lot 10** : le menu « + » ne transmettait que le
  nom des fichiers (sans chemin). Corrigé : sélecteur Windows + chemins.
- **Corpus** : pas d'OCR (PDF scannés non lus, signalés) ; ancien format
  `.doc` non lu (enregistrer en `.docx`).
- **Raccourci global** : Ctrl+Espace remplace la complétion de VS Code tant
  que MarexGen tourne (réglable dans Rappels).
- **Lot 14k non testable sur Linux** : vrais VLC/MPC et registre Windows,
  dossiers connus `SHGetKnownFolderPath`, lecture réelle des codecs WebView2
  (mkv/mov/avi/wmv, plein écran, clavier), Referer YouTube réel et absence de
  console des processus `media.py` ; compilés et testés avec faux programmes /
  faux serveur VLC / tests Go et Vitest (patch seul, non poussé).
- **Lot 14l non testable sur Linux** : voix réelles de Windows dans WebView2
  (`speechSynthesis`, `voiceschanged`, voix fr-FR/fr-CA installées), rendu sonore
  et ouverture de `ms-settings:speech` ; moteur et volet testés avec faux
  `speechSynthesis` (patch seul, non poussé).
- **Lot 14m non testable sur Linux** : dialogue Windows « Enregistrer sous »,
  presse-papiers WebView2 réel, rendu et débordement réel à 320 px, fluidité
  visuelle de 500 demandes et défilement réel ; contrôle litellm 1.83.0 sauté
  faute de litellm dans le venv (faux serveur local fourni dans
  `tests/test_raisonnement.py`) ; accès réseau réel à OpenRouter non essayé
  (catalogue testé avec réponses/faux ouvreurs) ; Go et Vitest/pytest couvrent
  les contrats (patch seul, non poussé).
- **Lots 8 à 12 non testables sur Linux** : appels Win32 (relevé du PC,
  presse-papiers, raccourci, glisser-déposer natif, bulles) compilés et
  vérifiés (`GOOS=windows go vet/build`) mais à essayer sur Windows 11.
- **Tests Go portables** : `scripts/assembler-portable.ps1` est validé sur la
  machine Windows (pas de PowerShell sur la machine de dev Linux).

## 4. Suite envisagée (priorité indicative)

1. **Setup.exe / installateur** (aujourd'hui : bundle portable à copier).
2. Revue de code finale des « deferred » mineurs (teardown patches non-LIFO,
   fsync des écritures, drain EOF…). Détails dans `Docs Prive/STATUT.md`.
3. OpenTunnel : suivre l'amont pour une éventuelle release Windows.
4. Améliorations UI selon retours (le repliage sidebar vient d'arriver).

## 5. Comment lire le reste

- Installation / usage : `INSTALLATION.md`, `GUIDE-UTILISATEUR.md`.
- Dépannage : `DEPANNAGE-FAQ.md`.
- Détails internes, historique, runbooks : `Docs Prive/` (hors git, jamais
  publié) — voir `Docs Prive/STATUT.md`.

Lot 17-bis (même lot) : code à montrer en blocs `~~~langage` (consigne tous modes + filet sur le flux brut avant le parseur : un bloc ``` non exécutable — langage non exécuté ici, ou python/sans langage sans « # Étape » et Python invalide — est réécrit en `~~~`, affiché avec Copier, jamais exécuté ; la voix ne le lit pas).
