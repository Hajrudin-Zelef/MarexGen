# Guide utilisateur — MarexGen

Ce guide décrit ce que l'application fait concrètement. Installation et
dépannage : voir `INSTALLATION.md` et `DEPANNAGE-FAQ.md`.

---

## 1. Premier écran : connexion et coffre

- **Coffre absent** → écran de création : choisis un mot de passe principal,
  saisis une ou plusieurs clés API (OpenRouter / DeepSeek / OpenCode Go).
- **Coffre présent** → écran de connexion : mot de passe uniquement (jamais en
  ligne de commande ni dans les logs — voir `SECURITE.md`).
- Après connexion, la dernière session est rechargée automatiquement.

## 2. Les trois zones de l'écran

### Colonne de gauche (sidebar)

- Logo, navigation **Accueil / Mémoire / Contexte**.
- **Sessions récentes** : clic pour rouvrir (contexte complet), ✎ pour renommer,
  ✕ pour supprimer (avec confirmation et compteur de mémoires).
- **Bouton « (bas de colonne)** : profil — Paramètres, Profil, Préférences,
  À propos, Déconnexion.
- **Bouton ↻** : recharge l'interface (les sessions sont conservées).
- **Repliage discret** : le chevron « en haut à droite replie toute la colonne
  (chat pleine largeur) ; un petit » en haut à gauche la rouvre. L'état est
  mémorisé d'une session à l'autre.
- **Redimensionnement** : poignée sur le bord droit (souris ou flèches ±10 px,
  180 – 420 px, largeur mémorisée).

### Zone de chat

- Défilement façon OpenCode : blocs d'activité mis à jour sur place, suivi auto
  du bas, gel de la vue si tu remontes (indicateur « nouveau contenu ↓ »).
- Messages figés rendus en markdown rich ; blocs de code **longs repliés** au
 -delà de 12 lignes (bouton « tout afficher / réduire »).
- Sous chaque réponse figée : rangée d'icônes (Copier, Relancer, Pouce haut, Pouce bas, Écouter, Partager, Données), icônes seules avec infobulle et libellé accessible. La ligne méta (modèle · temps · tokens · cache · coût) reste identique mais est repliée derrière l'icône **Données** (cylindre) ; son survol montre la ligne complète, le clic l'affiche sous la rangée (choix retenu dans les réglages, `meta_ouverte`). Sans rangée (tour arrêté, erreur, refus, carte seule), la ligne reste affichée comme avant ; « Arrêté » reste toujours visible.
- **Pouces** : un seul choix par réponse (pouce haut ou bas), un second clic l'enlève. L'état est enregistré dans la session et revient à la réouverture, sans quitter le PC ni être envoyé au modèle. Pouce bas sur la **dernière** réponse : quatre boutons (**Trop long**, **C'est faux**, **Pas ma question**, **Pas assez précis**) relancent la même demande avec la remarque ajoutée, comme Relancer (mêmes permissions, même file). Une réponse plus ancienne n'a que le pouce.
- **Partager** : menu **Copier la demande et la réponse** (Markdown) ou **Enregistrer en fichier** (`.md` via la fenêtre Windows « Enregistrer sous », nom proposé tiré de la demande et nettoyé pour Windows). Seul le texte affiché part : pas d'étapes, pas de code exécuté, pas de carte `:::carte` ni de ligne CHOIX ; les sources deviennent des liens Markdown ; les secrets déjà masqués restent masqués. Rien n'est envoyé sur Internet ; le contenu est limité à 5 Mo et Go n'écrit qu'au chemin choisi dans la fenêtre d'enregistrement.
- **Mes demandes** : à droite de la conversation, une colonne discrète de tirets (un par demande). Survol, clic ou focus ouvre une liste flottante (environ 300 px, 60 % de haut puis défilement) ; la demande visible est en bleu avec son tiret. Un clic place la demande en haut (déplacement immédiat, surbrillance 1 s) et coupe le suivi automatique ; cliquer la dernière demande quand on est déjà en bas ne le coupe pas. Clavier : flèches haut/bas, Entrée, Échap ferme et rend le focus (Échap ferme d'abord ce volet, avant d'arrêter la voix ou le tour). Absent avec moins de 2 demandes, sur l'accueil, en compact et quand la fenêtre est trop étroite. Au-delà de 40 demandes les tirets se resserrent ; 500 demandes restent fluides (un seul calcul de la demande visible par image, aucun nouveau rendu des réponses au défilement).
- **Bandeau de crash** : si le pont est relancé, la session est rechargée et
  le bandeau propose de le fermer ; après 5 échecs rapprochés, un bouton
  **Relancer l'agent** relance la supervision manuellement. Un pont **gelé**
  (plus aucune réponse) est aussi détecté automatiquement (ping toutes les
  30 s) puis tué et relancé — aucun réglage de ta part.
- **Volet de confirmation** : s'il reste sans réponse 10 minutes, il est fermé
  avec un **refus explicite** (jamais un tour gelé ni une action continuée à
  ta place).

### Barre de saisie

- **＋ (menu)** : Importer des fichiers, Presse-papiers, séparateur,
  Recherche web (activée / désactivée), Permission (valeur actuelle),
  Raisonnement (activé / désactivé ou raison du grisage), Compétences, Contexte
  — et, en conversation, **Chat | Agent** (en plus des boutons toujours visibles
  sur la ligne de mode). Le + devient × quand le menu est ouvert ; Échap ou un
  clic dehors le referme.
- **Ligne au-dessus de la barre** : à gauche l'indicateur de mode (point coloré
  + « Mode Plan / Build / Auto », + « · Godmode » en Godmode), à droite
  **Chat | Agent** toujours visible (accueil, conversation, compact) ; le mode
  actif est en gras sur fond léger. Un clic change le mode (sans couper un tour
  en cours : le changement vaut pour le message suivant).
- **Indicateurs dans la barre** : un bouton bouclier toujours visible donne le
  mode de permission — **Plan** (jaune), **Build** (bleu), **Auto** (vert) — un
  clic ou **Maj+Tab** fait tourner Plan → Build → Auto, son infobulle explique
  le mode et rappelle Maj+Tab ; un bouton globe toujours visible (barré si la
  recherche web est désactivée) la bascule ; juste après le bouclier, l'icône
  **cerveau** allume ou éteint le raisonnement du modèle actif (même style que
  le globe, `aria-pressed`).
- **Texte** : « Demander à SAM » grandit jusqu'à 8 lignes (puis défile) ;
  Entrée envoie (même pendant un tour : le message part en file d'attente),
  Maj+Entrée fait une nouvelle ligne. En attente du mot de passe Godmode, un
  vrai champ masqué prend sa place.
- **Micro** : dictée vocale locale (Hex) — le transcript s'insère dans la
  saisie, jamais envoyé directement ; en mode *Vocal*, le message audio est
  envoyé et SAM le transcrit lui-même.
- **Sélecteur de modèles** : groupé par fournisseur, le prioritaire en tête ;
  les autres restent en secours automatique (bascule automatique).
- **Envoyer / Arrêter** pendant un tour.

## 3. Commandes slash

Tape `/` dans la saisie : autocomplétion + panneau Aide complet. Les 17
commandes : `/nouvelle`, `/sessions`, `/compact` (alias `/summarize`),
`/exit`, `/models`, `/permission`, `/chat`, `/agent`, `/web`, `/skills`,
`/theme`, `/contexte`, `/credit`, `/memoriser`, `/memoire`, `/oublier`,
`/help`. Écris `//` pour envoyer littéralement un texte commençant par `/`.

## 4. Le menu de gauche (6 entrées)

**Accueil**, **Documents**, **Agenda**, **Actualités**, **Mon PC**,
**Mémoire** — rien n'a disparu : les anciens volets sont des onglets
en haut de chaque page, et chaque page revient au dernier onglet,
même après redémarrage. Menu replié : icônes seules, nom au survol,
même ordre. **Agenda** porte un nombre (tâches à faire + rappels en
retard, rien si zéro) ; **Actualités** un simple point si nouveau.

| Page | Onglets / contenu |
|---|---|
| **Documents** | **Documents** / **Suivi annuel** / **Tableur** |
| **Agenda** | **Agenda** / **Tâches** / **Rappels** / **Notes** |
| **Mémoire** | **Mémoire** (souvenirs de l'agent) / **Contexte** (usage, **Compacter**) / **Corpus** |
| **Paramètres** | quatre groupes (SAM, Travail, Connexions, Application), un volet par sujet, des onglets en haut du volet, par le menu de l'avatar |
| **Profil / Préférences / À propos / Aide** | informations et aides, par le menu de l'avatar |

## 5. Paramètres (11 sections)

| Section | Réglages |
|---|---|
| **Apparence** | thème clair/sombre + 7 palettes |
| **Agent** | mode Chat/Agent, permission par défaut, prompt compact, consignes |
| **Navigateur** | recherche web, navigateur (Chromium embarqué / Chrome / Edge), statut Browse |
| **Recherche web** | moteurs de recherche (ordre, clés, test), cache des recherches |
| **Voix** | Voix françaises locales de Windows (SAM parle : voix, vitesse, Essayer, lecture automatique) + Dictée vocale Hex (Dicter/Vocal) et statut |
| **API et Modèles** | fournisseurs en ligne et IA locales (2 modèles chacun, clé masquée, Tester), relais ou arrêt si le modèle choisi échoue, modèle pour les documents, modèle prioritaire |
| **Compétences** | liste et activation des skills du pont |
| **Crédit** | dépenses cumulées (total + par session) |
| **Coffre** | statut (jamais les clés), FAQ |
| **FAQ** | permissions, navigateur, prompt, volet d'écriture |
| **Connecteurs** | intégrations locales (Browse, Hex) |
| **Remote** | partage téléphone : Partager / URL + jeton / Arrêter |
| **Documents** | société, service, responsable, logo, préfixe et prochain numéro de devis, Imprimer vierge |

## 6. Fonctionnalités avancées

- **Mémoire par session** : chaque session a sa propre mémoire
  (`data/memoires/`) ; la mémoire globale historique est archivée.
- **Multi-modèles** : DeepSeek, OpenRouter et OpenCode Go en ligne ; llama.cpp, Ollama, LM Studio, Strata et Basalt
  sur le PC (éteintes par défaut, jamais en relais automatique : une IA
  locale ne répond que si elle est choisie). La barre ne montre que
  **Samagent nano** (rapide) et **Samagent pro** (réfléchit) ; la clé à
  molette, à côté du micro, règle le modèle, la réflexion, la mémoire et
  cette discussion. Chat et Agent gardent chacun leurs choix. Si le modèle choisi échoue, une ligne dans le chat dit
  qui prend le relais (ou SAM s'arrête, selon le réglage), et le pied de la
  réponse donne le modèle et le fournisseur qui ont vraiment répondu.
- **Mode Chat formateur** : SAM pose des questions s'il manque une
  information, explique le pourquoi, donne des commandes prêtes à coller
  (bash ou PowerShell) sans les exécuter. Une capture ou un fichier texte
  joint (log, config, code) est donné directement au modèle ; les clés et
  mots de passe reconnus y sont masqués, un gros log garde son début et
  surtout sa fin.
- **Browse** : l'agent pilote ton vrai navigateur (logins, handoff 2FA) via le
  binaire `browse` ; sinon repli Chromium (voir `DEPANNAGE-FAQ.md`). Si tu
  fermes la fenêtre du navigateur, il se **relance tout seul** (page puis
  contexte, puis une nouvelle fenêtre) ; la prochaine action réessaie une fois.
- **Dictée / Vocal** : tout local via le binaire `hex` ; transcription insérée
  ou envoi du vocal à SAM.
- **Partage téléphone (Remote)** : le chat part sur un serveur loopback avec
  jeton Bearer. **Limite Windows** : OpenTunnel n'a aucun binaire Windows
  (amont Unix-only) — la section affiche un repli honnête sans partage actif.

- **Zone de notification** : MarexGen vit dans l'icône près de l'horloge.
  Fermer la fenêtre (X) la **cache** sans quitter ; clic gauche sur l'icône
  pour réafficher/cacher, clic droit pour le menu (**Ouvrir MarexGen**,
  **Lancer au démarrage de Windows**, **Quitter** — seul moyen de fermer
  complètement). Un 2e lancement réaffiche la fenêtre existante au lieu
  d'ouvrir une copie. Quand la fenêtre est cachée ou sans focus, une bulle
  Windows prévient quand MarexGen a fini de répondre ou attend ton accord ;
  un clic sur la bulle réaffiche la fenêtre. Le démarrage automatique
  (désactivé par défaut) lance MarexGen caché à l'ouverture de session.

- **Mode compact** : panneau étroit toujours au premier plan, collé à droite
  sur toute la hauteur de l'écran (la taille et la place choisies à la
  souris sont retrouvées la fois suivante). Toute la conversation reste
  visible et s'adapte à la largeur. La barre de saisie garde toutes ses
  commandes (**+**, recherche web, permissions, micro, pièces jointes) : quand
  le panneau est étroit, le texte prend une ligne entière et les commandes
  passent dessous. Barre du haut : **A− / A+** (zoom du
  texte, aussi Ctrl + molette, Ctrl+0 = 100 %), **jauge de transparence**
  (30 à 100 %), **Agrandir / Arrêter / Réduire**. Entrée par le bouton
  **Mode compact** ou le menu de l'icône ; si la fenêtre est cachée quand un
  tour démarre, elle réapparaît en compact.
- **Barre mini** : après 20 s sans utiliser le panneau (souris pas sur le
  panneau, pas de frappe ni de clic dedans, aucun tour en cours — même si le
  panneau a encore le focus), il se réduit en une petite barre au-dessus de
  la barre des tâches : robot, voyant (repos / écrit / attend ton accord),
  nombre de notifications et la dernière. Un clic la rouvre en panneau.

- **Surveillance du PC (lecture seule)** : toutes les 5 minutes, MarexGen
  relève l'état du PC — machine (Windows, allumé depuis, mémoire, batterie),
  processus qui prennent le plus de mémoire et de processeur, services,
  disques, programmes lancés au démarrage, applis installées, 30 fichiers
  récents, fenêtres ouvertes. Chaque minute, il note la fenêtre au premier
  plan, la charge du processeur et la mémoire libre (gardé 7 jours). Rien
  n'est modifié et rien ne quitte le PC. Pose simplement ta question
  (« pourquoi mon PC rame ? », « quel disque est plein ? ») : l'agent lit ce
  relevé. **Bulles d'alerte**, une fois par cause et par jour : disque à
  moins de 10 % libre, service automatique qui s'arrête, nouveau programme
  au démarrage, processeur au-dessus de 80 % pendant 5 min, mémoire libre
  sous 10 %. Fichiers : `systeme/` dans le dossier de données.

- **Agenda** (**Agenda > Agenda**) : tes rendez-vous et échéances, en
  vues Jour, Semaine (lundi à dimanche), Mois ou Liste. Clique une case
  pour ajouter, glisse un élément pour le déplacer (Annuler juste après).
  Répétition jour/semaine/mois/année ; un conflit est signalé, jamais
  bloqué ; une échéance dépassée reste « En retard ». Dis à SAM
  « rendez-vous mardi à 10 h chez le client X » : une carte montre la
  date complète, rien n'est écrit avant ton clic Ajouter. Les alertes
  partent la veille à 18 h puis 1 heure avant (réglable dans
  **Paramètres > Alertes**), même IA coupée ou coffre verrouillé, avec
  Ouvrir / Fait / Reporter. Fin de validité d'un devis, travail bloqué
  depuis 7 jours et certification qui expire sont ajoutés tout seuls
  (une case par sorte). Tes données restent dans MarexGen
  (`data/agenda/`), rien n'est relié à Google ni à Outlook.
- **Notes** (**Agenda > Notes**) : texte ou Markdown, étiquettes, client
  lié, épingle, recherche partout, dictée ; l'enregistrement se fait
  tout seul pendant la saisie. Une note = un fichier `.md` dans
  `data/notes/`, lisible sans MarexGen ; modifiée à la main, elle est
  relue, et modifiée des deux côtés, les deux versions sont gardées.
  Supprimer passe par la corbeille de Windows, après la question.
- **Alertes sur le téléphone** (**Paramètres > Alertes**, facultatif,
  coupé par défaut) : mets l'adresse de ton serveur ntfy, le canal et le
  jeton, puis **Tester**. Rien ne sonne pendant tes heures de silence,
  sauf un rendez-vous marqué important. Messages courts et sans détail ; les
  alertes des 3 prochains jours peuvent partir même PC éteint. Aucun
  accord ne se donne depuis le téléphone.
- **Tâches** (**Agenda > Tâches**) : ta liste de choses à faire, avec
  une date facultative —
  coche quand c'est fait, ajoute, supprime (deux clics pour confirmer).
  Quand l'agent repère une tâche dans sa réponse, il la **propose** : un
  bandeau « SAM propose une tâche » apparaît avec **Ajouter aux tâches** ou
  **Ignorer**. Rien n'est ajouté sans ton clic.
- **Résumé du matin** : chaque jour, au premier moment après 6 h où MarexGen
  est connecté et libre, il ouvre une session « Résumé du matin — date » et
  te fait un point court : tâches à faire, travail sans doute pas fini hier
  (d'après les fenêtres les plus utilisées — c'est une supposition), alertes
  et état du PC, rappels du jour, priorité conseillée en première ligne
  « PRIORITÉ : … ». Une bulle prévient quand il est prêt ; la fenêtre ne
  surgit pas. Pendant ce résumé, l'agent **n'exécute aucun code**. Réglage
  et bouton **Faire le résumé maintenant** dans **Agenda > Tâches**.
- **Page Résumés du matin** (**Suivi > Résumés du matin**) : à gauche les
  jours, du plus récent au plus ancien, groupés par mois (un seul résumé
  montré par jour, le plus récent ; les autres restent conservés) ; à droite
  la date en toutes lettres, la priorité, le texte de SAM et trois blocs
  — **Rendez-vous**, **Tâches et retards**, **Ton PC** — remplis avec les
  données du jour, jamais avec le texte du modèle. Un clic sur
  un bloc ouvre Agenda, Tâches ou Mon PC. Boutons **Refaire le résumé**
  (bloqué pendant un tour ; on reste sur la page et le nouveau s'affiche à
  la fin), **En parler avec SAM** et **Écouter**. Sans résumé, la page
  propose **Faire le résumé maintenant**. Les anciens résumés s'ouvrent
  aussi, sans priorité ni blocs.

- **Glisser-déposer** : lâche un ou plusieurs fichiers (ou un dossier) sur
  la fenêtre — complète, panneau compact ou barre mini — ils s'ajoutent aux
  pièces jointes de la barre de saisie. À l'envoi, l'agent reçoit leur
  **chemin complet** et les ouvre lui-même ; un fichier introuvable est
  signalé sous la barre. **+ → Importer des fichiers** ouvre le sélecteur
  de Windows (même résultat). 20 fichiers au plus par dépôt. Pendant le
  survol, un cadre « Lâche ici pour joindre » s'affiche ; si un fichier est
  lâché sans que Windows donne son chemin, un avis le dit (cas connu :
  MarexGen lancé en administrateur, Windows bloque alors le dépôt depuis
  l'Explorateur — utilise **+ → Importer des fichiers**).
- **Presse-papiers** (**+ → Presse-papiers**) :
  choisis *Expliquer cette erreur*, *Résumer*, *Traduire en français* ou
  *Joindre sans consigne*. Un **texte copié** devient une pièce « Texte
  copié · N lignes » (retours à la ligne gardés, 50 000 caractères max) et
  la consigne se met dans la saisie ; une **image copiée** (capture
  Win+Maj+S, image copiée d'une page) est enregistrée en PNG dans
  `captures/` (gardées 30 jours) et jointe. Des fichiers copiés dans
  l'Explorateur ne sont pas lus : glisse-les plutôt sur la fenêtre.

- **Corpus de documents** (**Mémoire > Corpus**) : par défaut,
  MarexGen crée un dossier `rag/` dans ses données avec cinq tiroirs —
  range tes fichiers dedans (**Ouvrir le dossier** les montre dans
  l'Explorateur) :
  - `technique/` : manuels, codes d'erreur, notes de service copieurs ;
  - `procedures/` : modes opératoires et check-lists Mediatec (font foi) ;
  - `clients/` : fiches d'intervention, contrats, plans par client ;
  - `rag-interne/` : documents perso bruts ;
  - `corpus/` : contenus collectés (veille), moins fiables, à recouper.
  Un fichier posé directement à la racine de `rag/` est aussi indexé
  (compté sous « (racine) »). **Choisir un dossier…** remplace le dossier
  par défaut par le tien ; **Revenir au dossier par défaut** annule ce
  choix. MarexGen lit les **PDF, Word (.docx), Markdown (.md) et textes
  (.txt)**, sous-dossiers compris, et les range dans un index sur ton PC
  (`corpus.db`). Ensuite, quand ta question parle de ton travail ou de tes
  documents, l'agent cherche d'abord dans le bon tiroir et **cite le
  fichier (et la page)** ; s'il ne trouve rien, il le dit et dit où il a
  cherché. L'index se met à jour tout seul (environ une minute après le
  démarrage, puis toutes les 10 minutes : fichiers nouveaux, modifiés ou
  supprimés) ; **Réindexer** relit tout. L'onglet montre les documents
  et morceaux par tiroir. Limites : les **PDF scannés** (images, sans
  texte) ne sont pas lus — ils sont comptés et listés ; les fichiers de
  plus de 50 Mo, les anciens `.doc` et les PDF protégés par mot de passe
  sont signalés comme non lus. Zone **Tester une recherche** (choix du
  sous-dossier, Tous par défaut, **Effacer** pour vider) : résultats en
  cartes (fichier, tiroir, page, extrait — clic pour l'extrait complet).

- **Raccourci clavier global** : **Ctrl+Espace** (par défaut) affiche le
  panneau compact depuis n'importe quelle application, et le cache s'il est
  déjà affiché. À changer ou désactiver dans **Rappels → Raccourci
  clavier** (ex. `Ctrl+Alt+M`, `Win+Maj+K`, `Ctrl+F9` ; il faut Ctrl, Alt
  ou Win). Si une autre application utilise déjà la combinaison, un message
  le dit et l'ancien raccourci reste actif. Attention : Ctrl+Espace est
  aussi la complétion de VS Code — change-le si tu codes. Réglage dans
  **Agenda > Rappels**.
- **Rappels** : dis à SAM « rappelle-moi d'appeler Awa à 15 h » (ou
  « demain à 8 h 30 ») : il enregistre le rappel. À l'heure dite, une
  **bulle Windows** s'affiche même si MarexGen est caché, et un bandeau
  apparaît dans la conversation (vérification toutes les 15 secondes).
  Les rappels passés pendant que l'app était fermée sont signalés au
  démarrage (« rappel manqué »). **Agenda > Rappels** : la liste,
  l'ajout à la main (date + texte) et la suppression (✕ puis Confirmer).
- **Actualités** : menu de gauche → **Actualités** (juste sous Agenda,
  simple point si nouveautés) : une page pleine place du chat, le
  chat reste conservé derrière (retour par Discussions, une session ou
  « Nouveau » ; petit point sur Discussions si SAM attend ta réponse). Les nouvelles
  arrivent toutes seules
  (57 sources : Tech, IA, Sécurité, Sciences, Sport, Côte d'Ivoire et
  Afrique, Monde et économie, Énergies, Copieurs), relevées au
  déverrouillage puis toutes les 10 minutes (30 si la fenêtre est
  cachée), avec images et logo du site — **aucun modèle n'est appelé**
  pour les afficher, donc aucun token. Onglets par sujet, sous-filtres
  (IA, Sécurité, Foot…), fil en une colonne, clic sur un article = lecture dans MarexGen,
  sans menus ni pubs (Retour ou Échap retrouve la liste au même
  endroit ; taille du texte −/+ ; **Ouvrir dans le navigateur** si tu
  préfères le site ; article en anglais : **Traduire** le met en
  français, seulement sur ton clic). Si un site ne permet pas la
  lecture ici, MarexGen le dit et propose le navigateur. Les articles
  lus en entier sont gardés dans Mémoire > Corpus (réglable dans
  Paramètres → Actualités), SAM peut les retrouver. **Liens du jour**
  (bouton en haut) : la liste des articles ouverts, jour par jour,
  à copier pour les envoyer ; après l'envoi, marque le jour comme
  envoyé. S'il reste des liens le soir, un seul rappel à 18 h
  (heure réglable). **Résumer** envoie « Résume cet
  article en 5 points » dans le chat, **Pas intéressé** (bouton « ... » de l'article) retire l'article
  (Annuler 5 s). Sans internet, les articles en cache s'affichent avec
  « Mis à jour à HH:MM ». **Paramètres → Actualités** : interrupteur
  général, une case par source avec son état, ajout d'un flux RSS/Atom
  (testé avant d'être gardé), retrait des flux ajoutés à la main,
  « Remettre la liste d'origine ». Coffre verrouillé : ni relevé, ni
  affichage. Aucune notification pour les nouvelles elles-mêmes ;
  seul le rappel du soir des liens à envoyer peut sonner.
- **Lecture d'un article** : page épurée, titres, gras, listes et citations
  gardés ; **−** et **+** changent la taille du texte (gardée). Les images
  sont réduites avant d'être affichées et arrivent après le texte.
- **Actualités en cartes** : une grande une en haut (flèches pour changer
  d'article, elle ne tourne pas toute seule), puis des cartes ; **Liste** et
  **Détail** restent au choix. **Chercher dans les actualités** fouille tous
  les sujets et les blogs déjà reçus, sans internet ; Échap efface.
- **Blogs** : dans **Actualités**, onglet **Blogs**. Une liste à part, jamais
  mêlée à « Tout ». **Choisir mes blogs** : un clic allume ou éteint un
  site ; un site éteint n'est pas chargé. Tu peux ajouter l'adresse d'un
  flux ou importer une liste (.opml) : ses sites arrivent éteints.
- **Mon PC** : menu de gauche → **Mon PC** (juste sous Actualités) : une
  page pleine place du chat, comme Actualités, qui montre la santé de ton
  PC **en lecture seule** — MarexGen regarde et explique, il n'installe,
  ne met à jour et ne supprime rien. Seul le **Gardien du PC** (voir plus
  bas) peut réparer, et seulement quand tu cliques sur **Appliquer** puis
  que tu confirmes. Une barre étroite à gauche mène aux écrans : **Tableau
  de bord** (état général, compteur des sections OK, heure du relevé),
  **Que faire ?** (pannes et conseils, le plus grave d'abord), **Vérifier**,
  **Sections**, **Bilan**, **Historique**, **SAM**, **Réparations** et
  **Alertes**. Dans **Sections**, une carte par sujet (mises à jour Windows,
  applications, sécurité, disque, batterie si le PC en a une, plantages,
  place occupée), l'état écrit en toutes lettres (À corriger / À surveiller
  / OK / Non lu), clic = détail.
  Jamais « tout va bien » si une section n'a pas pu être lue : la raison
  est affichée. **Vérifier maintenant** relance un relevé (au plus une
  fois par minute). Les autres boutons ouvrent une page de Windows
  (Windows Update, Sécurité Windows, Stockage, Batterie, Applications
  installées) ou **Demander à SAM** : retour au chat, question posée dans
  la saisie sans l'envoyer et sans effacer un brouillon (désactivé si SAM
  attend une réponse, une autorisation ou le mot de passe Godmode).
  **Historique** montre les changements d'état sur 30 jours.
  Alertes (une par cause et par jour) : écran **Alertes** de la page ou
  **Paramètres → Mon PC**, une case par alerte et une pour tout couper. Coffre verrouillé : ni relevé, ni
  affichage.
- **Mon PC — réseau, imprimantes, appareils, conseils, bilan (lot 16B)** :
  trois sections de plus, même présentation (carte, phrase, détail,
  « Demander à SAM ») :
  - **Réseau** (toutes les heures, bouton **Ouvrir Réseau** vers
    `ms-settings:network-status`) : carte active Wi-Fi ou câble, débit, signal
    en %, bande et canal lus par l'API Windows `wlanapi.dll` (jamais le texte
    de `netsh`, qui dépend de la langue) ; temps de réponse de la box, d'Internet
    (1.1.1.1) et DNS, avec 4 essais ; déconnexions Wi-Fi 8003 sur 7 jours
    (celles à moins de 2 min d'une veille ou d'un arrêt ne comptent pas).
    Orange si Internet > 300 ms de moyenne, box > 50 ms ou signal < 40 % (ou
    10 déconnexions) ; rouge si aucune connexion ; ping bloqué mais DNS et
    HTTPS OK = « Mesure bloquée par ce réseau », jamais « Internet coupé ».
    Aucun nom de Wi-Fi, aucune adresse IP ni MAC n'est affiché, stocké ou
    journalisé ; localisation refusée = le dire, le reste s'affiche. Pas
    d'alerte réseau.
  - **Imprimantes** (toutes les heures, bouton **Ouvrir Imprimantes** vers
    `ms-settings:printers`) : service d'impression, imprimante par défaut,
    travaux en attente et âge, erreurs signalées (hors ligne, papier, toner,
    bourrage). Les imprimantes virtuelles (PDF, OneNote, AnyDesk, Universal
    Document Converter…) sont reconnues par le port et le pilote, pas
    seulement le nom, et repliées. Une imprimante réseau est testée sur le
    port 9100 (2 s au plus, aucun octet envoyé) : sans réponse, « ne répond
    pas d'ici : éteinte, ou tu n'es pas sur le même réseau », ni rouge ni
    alerte ; l'adresse n'est pas conservée. Windows ne signale pas d'erreur
    est écrit tel quel, jamais « elle marche ». Rouge si le service est
    arrêté, orange si un travail est bloqué depuis plus de 15 min ou en cas
    d'erreur signalée.
  - **Appareils** (toutes les 12 h, pas de bouton) : périphériques dont
    `ConfigManagerErrorCode` n'est pas 0 ; code 45 (débranché) ignoré, code 22
    (désactivé) en simple information ; phrase simple pour les codes courants
    (10, 28, 31, 43…), code inconnu donné tel quel ; orange au plus.
  - **Conseils** en haut de la page, sous la phrase générale (3 au plus, du
    plus utile au moins utile, écrits dans le code sans appel au modèle, tirés
    seulement des sections lues) : phrase, raison en quelques mots, bouton
    page Windows ou « Demander à SAM », et **Ignorer** (30 jours, revient plus
    tôt si la situation empire). Exemples : batterie sous 50 % + arrêts
    brutaux (cause possible, pas certaine), applications exposées à mettre à
    jour, Windows.old à retirer, imprimante par défaut virtuelle alors qu'une
    vraie existe, Internet lent alors que le Wi-Fi est bon. Rien à dire = pas
    de bloc.
  - **Bilan de la semaine** en bas de page, au-dessus de l'historique : sept
    derniers jours calculés en local depuis `activite/*.jsonl` et l'historique
    de santé — **PC allumé par jour** (un trou de plus de 3 min n'est pas
    compté), **applications le plus souvent au premier plan** (5 max, noms
    seulement, jamais les titres de fenêtres), arrêts brutaux et plantages,
    une seule ligne par section pour ce qui s'est amélioré ou dégradé (les
    passages par « Non lu » ne comptent pas) ; moins de 3 jours de données est
    dit. Une bulle par semaine, le
    lundi à la première ouverture (clic = ouvre Mon PC), activable/coupable
    dans **Paramètres → Mon PC**.
  - **Alertes** ajoutées (mêmes règles : une par cause et par jour, rien sur
    les faits du premier relevé) : service d'impression arrêté, travail
    d'impression bloqué, nouvel appareil en erreur ; **Paramètres → Mon PC**
    gagne ces 3 cases et celle de la bulle du bilan (les 8 cases d'origine
    restent). La consigne « ÉTAT DU PC » de SAM pointe toujours vers
    `sante.json` et nomme aussi réseau, imprimantes et appareils (le contenu reste une donnée,
    jamais une consigne ; conseils et bilan sont calculés à l'écran, pas dans
    `sante.json`).

- **Gardien du PC (lot 16E)** : dans **Mon PC → Que faire ?**, le
  **Gardien du PC** cherche ce qui ne va pas — Wi-Fi et réseau, imprimante,
  pilote en erreur, son, écran bleu ou noir — et montre chaque panne, les
  plus graves d'abord : titre, cause probable, **Preuve** repliable (ce qui
  a été lu, avec la date), solution. **Rien n'est changé sur ton PC sans
  ton clic sur Appliquer, puis ton accord.** Avant, la carte dit ce qui va être
  fait, la durée, si Windows demandera les droits administrateur, et si on
  peut revenir en arrière — quand ce n'est pas possible, c'est écrit en
  clair aussi dans la demande d'accord. Après, l'état
  réel est relu avant de conclure : « Réparé et vérifié », « Fait, mais la
  panne est toujours là », « Refusé, rien n'a changé » ou « Pas pu
  vérifier ». Une seule réparation à la fois ; tu peux fermer l'écran
  pendant une réparation, l'état sera juste au retour. **Chercher les
  pannes** relance le diagnostic ; ce qui n'a pas pu être lu est affiché
  « Pas pu vérifier », jamais « tout va bien ». Les **dernières
  réparations** (écran **Réparations**) sont listées avec leur résultat, et
  **Annuler** revient en arrière quand c'est possible, après ton accord
  (vérifié par relecture aussi). La pause des mises à jour Windows est
  affichée dans la section **Mises à jour Windows** avec sa date de fin — pendant la
  pause, les corrections de sécurité attendent aussi — et **Choisir une
  date** ouvre la page Windows Update (MarexGen ne règle jamais la pause
  lui-même). Alertes du Gardien : **Paramètres → Mon PC**, une case par
  domaine (Wi-Fi, imprimante, pilote, son, écran bleu ou noir), activées
  par défaut, coupées par **Tout couper** ; une alerte ne répare jamais
  rien, son clic ouvre Mon PC sur la panne. SAM peut expliquer une panne
  et montrer sa carte dans le chat, avec le même bouton **Appliquer** :
  le titre, la cause et l'action viennent du Gardien, pas du texte de SAM,
  et **SAM ne peut pas appliquer** — seul ton clic le peut. Coffre
  verrouillé : ni diagnostic affiché, ni réparation.

## 7. Sécurité au quotidien

- Le mot de passe du coffre ne passe jamais dans la ligne de commande.
- La permission est une **consigne par tour**, pas un sandbox OS : le mode
  *Build* demande une confirmation (volet) avant toute écriture probable.
- Aucun port exposé au réseau pour le partage (loopback + jeton régénéré à
  chaque partage) ; l'URL publique du tunnel n'est **pas** un mot de passe.
- Les clés API restent dans le coffre chiffré ; elles ne sont jamais affichées
  dans l'application.

---

*Voir aussi : `INSTALLATION.md`, `ARCHITECTURE.md`, `SECURITE.md`,
`DEPANNAGE-FAQ.md`, `ROADMAP-STATUT.md`.*


**Arrêter** coupe l'exécution en cours ; SAM répond ensuite avec ce qu'il
a déjà trouvé (synthèse). Appuyer deux fois = arrêt sec sans synthèse.
Les étapes du tour s'affichent en lignes cliquables avec un aperçu des
dernières lignes de sortie (réglable dans Paramètres → Agent → Garde-fous).

Comparaisons de produits : une fiche par produit avec photo, puis les différences, puis les sources cliquables.



## Navigateur de SAM en direct (lot 14c)

- Pendant un tour, quand SAM utilise **Browse**, un bloc **En direct** apparaît
  dans le chat, sous la liste des étapes et au-dessus de la réponse : point rouge
  « En direct », titre et domaine de la page, puis l'image (hauteur 360 px au
  plus, proportions gardées, sans saut de mise en page). Boutons **Agrandir**
  (plein panneau) et **Masquer** (pour ce tour, arrête la capture). Vue
  seulement : cliquer sur l'image ne fait rien.
- En mode **compact/mini**, seule la ligne « En direct — domaine » s'affiche ;
  un clic ouvre l'image.
- **Onglet suivi** : celui que SAM utilise réellement pendant le tour. Un onglet
  prêté par toi n'est suivi que si son id est cité par les commandes browse de
  SAM ; un onglet personnel jamais cité n'est jamais montré. SAM change
  d'onglet → la capture suit (vérification toutes les 2 s).
- **Repli automatique** : si l'enregistrement vidéo n'est pas disponible
  (fichier introuvable ou aucune image après 3 s, enregistrement déjà en cours
  par SAM), l'image vient de captures d'écran, une à la fois. Si SAM lance
  `browse recording`, notre enregistrement s'efface aussitôt au profit du sien ;
  le sien n'est jamais annulé.
- **Pause handoff** : dès que le code de SAM contient `browse handoff`, la
  dernière image s'efface et le bloc affiche « Pause : à toi de jouer dans
  Chrome » ; la capture reprend à la commande browse suivante de SAM.
- **Arrêt** : bouton Arrêter ou fin de tour → le bloc disparaît aussitôt,
  l'enregistrement est annulé en arrière-plan (jamais d'attente de l'écran).
  Fenêtre cachée ou bloc masqué → capture arrêtée. Trois échecs d'affilée →
  écran coupé pour ce tour, sans erreur ni nouvel essai ; SAM continue.
- **Vie privée** : images en mémoire seulement — jamais dans la session, les
  journaux, le cache ni envoyées au modèle ; aucun token en plus. Une ligne de
  bilan par tour dans `pont.log` (délai de la 1re image, nombre d'images, mode
  vidéo ou repli, cause d'arrêt), sans adresse, titre ni image. Après le tour,
  l'écran disparaît ; rien au rechargement d'une session.
- **Réglage** : Paramètres › Recherche web › « Voir le navigateur en direct »
  (activé par défaut ; éteint = aucun enregistrement lancé).
- **Limite de ce lot** : le calque des clics (cercles dessinés sur la page) n'est
  pas livré — ses conditions (ne bloque pas le clic, absent du snapshot, ne
  ralentit pas SAM) ne peuvent pas être vérifiées hors Windows/browse ; la page
  reste visible et suit les changements.

## Lire les pages sans ouvrir de fenêtre (lot 14d)

- **Réglage** : Paramètres › Recherche web › « Lire les pages sans ouvrir de
  fenêtre » (**activé par défaut**). Activé, SAM lit les pages publiques
  précises en arrière-plan (outil `page.py`, navigateur sans fenêtre, profil
  temporaire vide — jamais ton profil) au lieu d'ouvrir ton navigateur.
  Éteint : SAM ouvre les pages dans le navigateur comme avant. Si la
  recherche web est désactivée, l'option est grisée et sans effet.
- **Ce qui passe toujours par le navigateur visible** : sites connectés,
  connexions, paiements, captchas, adresses locales ou personnelles, et les
  pages qui refusent la lecture sans fenêtre (un seul essai, puis SAM
  bascule sur le navigateur visible et cite sa source). Chercher reste le
  rôle de la recherche web rapide ; lire une page précise, celui de
  `page.py` ; agir sur un site, celui du navigateur.
- **Écran direct** : pendant que SAM lit une page sans fenêtre, le bloc
  **En direct** apparaît dans le chat et montre la page en temps réel
  (qualité automatique façon vidéo en ligne : la netteté monte ou descend
  selon la fluidité, réduite sur batterie ; dernière image gardée avec
  « Chargement… » si la page est lente, jamais d'écran noir). Agrandir,
  Masquer, mode compact/mini et arrêt en fin de tour fonctionnent comme pour
  le navigateur en direct. Si SAM passe au navigateur visible, l'écran suit
  le navigateur. Images en mémoire seulement, jamais enregistrées ni
  envoyées au modèle.
- **Limites honnêtes** : aucun champ mot de passe ou carte bancaire n'est
  rempli ; les téléchargements sont refusés ; si aucun navigateur compatible
  ne démarre sur le PC, SAM le dit (« option indisponible : … ») et utilise
  le navigateur visible — MarexGen n'installe rien.

## Recherche web rapide

Paramètres › Recherche web : NWS d'abord, puis 8 autres moteurs (Tavily, Exa, Brave, You.com, Parallel, Oxylabs, SearXNG, Jina) dans l'ordre de la liste (modifiable) — SAM s'arrête au premier qui répond, une seule recherche payée par question. Sur chaque moteur : interrupteur (bloqué sans clé ; SearXNG : URL d'instance obligatoire, http:// local permis, clé facultative), champ clé masqué (••••XXXX une fois enregistrée), Supprimer, Tester (« utilise 1 recherche de ton crédit »), boutons ↑ ↓ pour changer l'ordre. Une clé refusée ou un quota épuisé met le moteur de côté automatiquement (le badge le montre) : il reprend à la relance de l'app, un rate-limit après 10 minutes. Activée : SAM cherche vite des sources et vérifie les faits ; le navigateur reste pour ouvrir les pages, agir sur les sites, comparer les produits et contrôler visuellement. Désactivée : navigateur pour tout.


## Cache des recherches

Paramètres › Recherche web › Cache des recherches : les réponses de recherche sont gardées sur le disque (30 minutes pour l'actualité/prix, 7 jours sinon) pour répondre plus vite. Interrupteur, dossier au choix, Vider (ne supprime que les réponses gardées). Demande « actualise » à SAM pour forcer une recherche fraîche. Les sources consultées s'affichent en cartes au-dessus de la réponse.


## Réponses en un clic

Quand SAM a une suite utile à proposer (approfondir, choisir, faire l'action suivante), sa réponse finit par une question courte et 2 ou 3 boutons arrondis sous la dernière réponse, au-dessus de Copier / Relancer. Un clic envoie le texte du bouton comme un message — sans toucher à ce que tu as commencé à taper dans la barre ni aux fichiers joints. Les boutons disparaissent dès qu'un message part, n'apparaissent pas pendant un tour, une demande d'autorisation, « continuer ou non » ou la saisie du mot de passe Godmode, et ne reviennent pas après un arrêt. Ils réapparaissent au rechargement d'une session dont la dernière réponse en a. Paramètres › Agent › « Proposer des réponses en un clic » (activé par défaut) : désactivé, la consigne n'est plus envoyée et aucun bouton ne s'affiche.


## Accueil, la page de départ (lots 19-37 et 19-40)

MarexGen s'ouvre sur **Accueil**. En haut, une grande forme montre l'état de ton PC : verte (tout va bien), orange (à surveiller), rouge (à régler), grise (pas encore vérifié) ; à côté, ce qui ne va pas d'abord, avec **Demander à SAM** et **Voir mon PC**. Dessous, quatre tuiles pour créer (devis, fiche d'intervention, rapport, tableur), puis de larges cartes : dernière discussion (et ce que fait SAM), ta journée, résumé du matin, actualités, classeur, derniers documents. Une carte sans rien à dire ne s'affiche pas. Aller sur Accueil ne ferme jamais la discussion en cours.

**Retour** : quand une page en ouvre une autre, un bouton en haut ramène à celle d'avant (aussi **Alt + flèche gauche** ou le bouton précédent de la souris). Fermer Paramètres ou un volet ramène aussi à la page d'avant.

**Tes discussions** : la liste est à côté du chat, avec une recherche. Tire son bord droit pour changer la largeur (double-clic : largeur de départ). Le bouton près du titre la replie, **Discussions** dans la barre la rouvre. Dans une petite fenêtre, ou quand la colonne de réglages est ouverte, elle s'ouvre par-dessus en cliquant sur **Discussions**.

## Nouveau, fond avec halo (lot 14f)

Page **Nouveau** : au centre, « Bonjour, {prénom} » (ou « Bonsoir » selon l'heure locale ; prénom réglable dans Paramètres › Apparence, 30 caractères max, vide = « Bonjour » seul), puis **4 cartes de raccourcis** en grille 2×2 (une colonne sous 520 px ; en compact, titre seul) — **Chercher dans mes documents** (Trouver une réponse dans le corpus), **Comparer des produits** (Prix, caractéristiques, photos), **État de mon PC** (Disque, mémoire, services), **Naviguer vers…** (Ouvrir une page avec le navigateur) — un clic place le texte dans la barre avec le curseur, sans envoyer. **Chat | Agent** est sur la ligne de l'indicateur au-dessus de la barre (voir Barre de saisie). Au premier message, la barre descend en bas de la fenêtre (transition 200 ms, coupée si tu as demandé moins d'animations) et le halo devient discret. « Nouvelle session » reste dans la colonne de gauche (et /nouvelle) ; pour compacter le contexte, **Mémoire > Contexte** (et /compact) ; les commandes / restent partout.

**Fond avec halo** : dégradé radial fixe teinté par la palette choisie (aucune image, aucun flou), discret en conversation. Paramètres › Apparence › « Fond avec halo » (activé par défaut : désactivé = fond uni). Le texte, secondaire compris, garde un contraste d'au moins 4,5:1 sur le halo au point le plus fort, pour les 7 palettes, en clair comme en sombre.


## Permissions : Plan, Build, Auto (lot 14g / barre)

- **Plan** (jaune, `lecture`) : SAM consulte et lit, et demande ton accord avant d'écrire.
- **Build** (bleu, `ecriture`) : SAM écrit, avec ton accord à chaque fois (volet).
- **Auto** (vert, `auto`) : SAM écrit et exécute sans demander, **sauf action sensible**.
- Cycle **Plan → Build → Auto** par clic sur le bouclier, **Maj+Tab** dans la saisie (hors champ mot de passe Godmode) ou le menu +. L'infobulle du bouclier donne la description du mode (et rappelle Maj+Tab).
- **Action sensible** (suppression en masse, disque, registre, désactivation d'une protection, arrêt/redémarrage du PC, envoi vers l'extérieur, commande masquée) : le volet s'ouvre **toujours**, même en Auto, en Godmode ou après « autoriser cette session ». Il affiche « Action sensible : <raison> » et l'extrait de la ligne reconnue (200 caractères max, secrets masqués), sans proposer « cette session » ni le changement de mode.
- **Refus / délai** : le chat affiche explicitement « Action refusée : ce code n'a pas été exécuté. » ou « Pas de réponse : ce code n'a pas été exécuté. » (une seule fois, sans couper le tour).
- **Passer en Agent** garde Auto en Auto ; il ne passe en Build que depuis Plan.

## Phrases de travail et filtre de recherche (lot 14h)

- **Étapes** : les courtes phrases de travail (« Je relance correctement… », « Je vérifie la page… », « D'accord, j'ouvre… ») qui précèdent une étape sont affichées en petit dans la liste des étapes (au-dessus de l'étape suivante), repliées avec elle à la fin du tour. La réponse finale, Copier, Relancer et les sessions enregistrées ne changent pas. Seules les phrases qui remplissent toutes les conditions sont déplacées (200 caractères max, 1–2 phrases, tournure de travail, sans chiffre, « ? », gras, chemin, carte, titre, liste, tableau, lien, ni mot à risque) ; au moindre doute, le texte reste dans la réponse. Rien n'est déplacé pendant un tour ni pour une réponse arrêtée.
- **Recherche web** : les résultats sans rapport avec la question sont écartés (mots utiles de la question, accents/pluriels, références type C3530, années seules et petits nombres ignorés). Si tout serait écarté, la liste d'origine est gardée : aucune recherche supplémentaire ni passage au moteur suivant. Corpus et recherche profonde ne sont pas filtrés.

## Sessions et démarrage (lot 14h / 14i)

- La **session en cours** est mise en évidence dans « Sessions récentes » (fond léger, barre d'accent à gauche, `aria-current`) ; une session sans titre s'affiche « Nouvelle session ».
- Le **résumé du matin** n'est plus un tiroir de la barre latérale : il se lit
  dans la page **Suivi > Résumés du matin** (le plus récent s'ouvre tout seul,
  les jours sont groupés par mois). Il reste une session ouvrable depuis
  « Discussions » quand on y a répondu, mais il n'est plus rouvert
  automatiquement au démarrage : une session vierge est préparée et n'est
  enregistrée qu'au premier message envoyé (deux lancements sans rien écrire
  = aucune nouvelle session). L'actualisation (reprise) rouvre la session en
  cours.
- **Démarrage par l'icône / raccourci Windows** : MarexGen retrouve le dossier du projet depuis `win/build/bin` (`chemins.TrouverRacine`), lance le pont sans fenêtre noire (`CREATE_NO_WINDOW`), et affiche une erreur claire si le pont est muet au lieu de « pas de coffre ».

## Fichiers et aperçu dans le chat (lot 14j-1)

- **Barre de saisie** : les images jointes s’affichent en petites vignettes arrondies avec une croix ; les autres fichiers (PDF, TXT, CODE…) en cartes avec icône du type, nom et croix, dans une rangée qui défile horizontalement. Un clic sur une vignette ou une carte ouvre l’**aperçu**. Textes copiés et compétences restent comme avant.
- **Message envoyé** : une image apparaît en grand (coins arrondis, proportions gardées, 480 × 360 px au plus) ; plusieurs images sont côte à côte à la même hauteur (retour à la ligne au besoin, « +N » au-delà de 6). Les autres fichiers restent en cartes. Le bloc technique « [Fichiers joints par l’utilisateur… ] » n’est plus affiché dans la bulle, mais reste intact dans la session, pour Relancer et pour toute copie du message.
- **Aperçu** : fenêtre au-dessus du chat avec le nom, **Copier** (textes), **Télécharger**, **Fermer** ; Échap ou un clic dehors ferment, et le clavier revient sur l’élément d’origine.
  - Texte et code : numéros de ligne, coloration, retour à la ligne ; UTF-8, UTF-16 et Windows-1252 ; HTML et SVG sont montrés comme du texte, jamais exécutés. Au-delà de 2 000 lignes, seules les lignes visibles sont affichées, sans retour à la ligne ; la coloration s’arrête au-delà de 200 Ko.
  - Images : png, jpg, webp, gif, bmp, avec zoom et flèches quand il y en a plusieurs (affichées par `/fichier/<id>`, chargement différé, jamais en base64 dans l’interface).
  - PDF : tentative de lecteur intégré WebView2, avec repli « Ouvrir avec ».
  - Word, Excel et autres : pas d’aperçu, carte avec « Ouvrir avec ».
  - Limite : 6 Mo inclus. Au-delà, la carte dit « Trop grand pour l’aperçu » et propose « Ouvrir avec ». Fichier déplacé, supprimé ou illisible : carte grise « Fichier introuvable », jamais d’erreur dans le chat.
- **Télécharger** : fenêtre Windows « Enregistrer sous » puis vraie copie (la confirmation d’écrasement est celle de Windows ; pas de seconde confirmation). Copie via fichier temporaire du même dossier : un échec ne laisse ni fichier vide ni original abîmé ; copier sur le fichier d’origine est refusé.
- **Ouvrir avec** : petit bouton sous chaque image/carte et dans l’aperçu ; ouvre la fenêtre Windows native « Comment voulez-vous ouvrir ce fichier ? » (applications installées). Seul un clic de l’utilisateur ouvre un fichier. Pour les fichiers exécutables (`exe, msi, bat, cmd, ps1, vbs, js, lnk, scr, reg, com, cpl, hta, jar, msp, pif, vbe, jse, ws, wsf, wsh, msc, chm, url, scf, inf, appref-ms, application, msix, appx, psm1`, casse/points/espaces finaux ignorés) : pas d’« Ouvrir avec », seulement « Afficher dans le dossier ».
- **Accès fichiers** : le frontend ne demande jamais un chemin libre à lire ; Go enregistre les fichiers (sélecteur Windows, dépôt, capture, session rouverte lue du pont) et rend un identifiant aléatoire. Un dossier ou un fichier d’un partage réseau choisi par toi peut être joint, mais sans aperçu. Sont refusés à l’ouverture : dossiers, chemins réseau (avant tout accès disque), préfixes `\\?\`/`\\.\`, flux `fichier:flux`, périphériques et fichiers protégés ; toute lecture revalide le chemin (liens résolus, taille, droits). Le fichier reste à sa place et rien de nouveau n’est envoyé au modèle.

> La lecture/création de fichiers par SAM, `pdf.py` et la carte `fichier` sont livrées avec le lot 14j-2 (section suivante).

## SAM lit et crée des fichiers (lot 14j-2)

- **Un seul outil** : SAM utilise `src/fichiers.py` pour lire et créer des fichiers locaux.
  - Lire : `lire "<chemin>" [--debut N]` rend 5 500 caractères au plus par appel ; s'il reste du texte, la dernière ligne indique `Suite : --debut N (sur TOTAL)`. Formats : texte et code (UTF-8, UTF-16 avec BOM, Windows-1252), PDF (pages numérotées, pages sans texte signalées « page N : scannée, sans texte », PDF entièrement scanné signalé, PDF protégé par mot de passe signalé) et Word `.docx`. Un fichier illisible ou binaire est signalé, jamais inventé.
  - Créer : `creer "<nom>" [--dossier "<dossier>"]` lit le contenu sur l'entrée standard et rend une ligne JSON `{"chemin": "...", "taille": N}` (ou `{"erreur": "..."}`). Dossier par défaut : `<données>/fichiers/`, créé au besoin. Un fichier existant n'est jamais écrasé : `nom (2).ext`, `nom (3).ext`… même en création simultanée. CSV en UTF-8 avec BOM et séparateur `;` pour Excel français. Le code `.js`/`.ps1` peut être créé (rien ne le lance).
  - PDF : Markdown converti via le Chromium de Playwright (page A4, accents, titres, listes, tableaux, code, numéro de page), JavaScript désactivé, mode hors ligne, toutes les requêtes réseau bloquées, images remplacées par leur texte alternatif. Si Chromium, markdown-it-py ou le délai de 30 s échoue, le `.md` est créé à la place avec une note « PDF impossible : … ». Dans un document Markdown, les blocs de code s'écrivent avec `~~~` (trois tildes), jamais avec une ligne de triples accents graves qui couperait le bloc d'exécution.
- **Permissions inchangées** : `fichiers.py creer` est une écriture (Plan ouvre le volet et refuse sans accord, Build ouvre le volet, Auto passe) ; `fichiers.py lire` n'en est pas une (passe dans les trois permissions). Si la sous-commande est dans une variable, prudence : c'est une écriture. Une action sensible garde son volet dédié.
- **Cartes « fichier »** : pour montrer un fichier créé, SAM termine par `:::carte {"type":"fichier","chemin":"…"} :::` (10 fichiers au plus par réponse). Pendant l'écriture de la réponse, seul le nom du fichier en attente s'affiche ; après la fin du tour, la carte complète apparaît (image si extension image, sinon carte fichier) avec aperçu au clic, « Ouvrir avec », « Télécharger », et pour un exécutable « Afficher dans le dossier » seulement. Un JSON rendu invalide par les barres obliques inverses de Windows est réparé sur le seul champ `chemin`. Un fichier inexistant, réseau, protégé ou un dossier donne une carte grise « Fichier introuvable ». Même rendu à la réouverture d'une session. Seul un clic ouvre un fichier ; SAM ne fait qu'afficher.
- **Refus** : dossiers, chemins réseau (`\\`/`//`, avant tout accès disque), `\\?\`/`\\.\`, flux `fichier:flux`, fichiers protégés (`.env`/`.env.*` par nom, `.key`/`.pem`, `secrets/`, `coffre.enc`…), fichiers binaires inconnus. `facture.envoi.pdf` reste lisible.

## Médias, VLC et YouTube dans le chat (lot 14k)

- **Serveur média local** : l'audio et la vidéo ne passent plus par `/fichier/<id>` (limité à 6 Mo, réponse gardée en mémoire par Wails). Un petit serveur HTTP écoute sur **127.0.0.1 uniquement**, sur un port libre choisi par Windows, démarré au premier média et arrêté avec l'application. Chaque fichier déjà enregistré par Go reçoit un jeton aléatoire de 16 octets ; l'adresse `http://127.0.0.1:<port>/media/<jeton>` ne contient jamais de chemin. Seuls `GET`/`HEAD` avec l'en-tête `Host` exact sont acceptés ; `Range` (avance rapide) est géré par `http.ServeContent`, sans limite de taille et sans charger le film en mémoire. Le fichier reste à sa place.
- **Formats** : vidéo `mp4, m4v, webm, mov, mkv, avi, wmv` ; audio `mp3, m4a, aac, wav, ogg, opus, flac, wma`. Les listes de lecture (`m3u, m3u8, pls, xspf, asx, wpl, cue`) sont refusées partout. `avi`, `wmv` et `wma` ouvrent directement la carte « Lire dans VLC ». `mkv` et `mov` sont tentés dans le chat ; en cas d'erreur (ou d'image 0 pixel), le chat affiche « Ce format ne se lit pas ici » et propose « Lire dans VLC ». Aucune conversion ni réemballage.
- **Lecteur** : fichier joint ou carte `fichier` de SAM → lecteur dans la réponse. Vidéo : 760 × 428 px au plus, proportions gardées, place réservée, contrôles natifs (clavier et plein écran), `preload="metadata"`. Musique : carte basse (nom, lecture/pause, barre de position, durée, volume). **Un seul média à la fois** : en lancer un met les autres en pause (YouTube compris) ; changer de session ou fermer l'aperçu coupe le son. Boutons sous le lecteur : « Lire dans VLC » (masqué si VLC n'est pas installé), « Ouvrir avec », « Télécharger ». La lecture automatique n'a lieu que si la carte porte `"lire":true` **et** que le tour vient de finir dans cette fenêtre ; jamais à la réouverture d'une session. Le même lecteur sert dans l'aperçu (sans la limite de 6 Mo).
- **YouTube** : `:::carte {"type":"youtube","id":"<11 caractères>","titre":"…","lire":true} :::`. L'identifiant est contrôlé strictement (`A-Za-z0-9_-`, 11 caractères) ; sinon la carte est ignorée. La vidéo n'est chargée qu'à l'écran (IntersectionObserver) et, pour une session rouverte, seulement au clic sur « Lire » (vignette grise, aucune connexion à YouTube avant). L'iframe `youtube-nocookie` est posée dans une page minimale `/youtube/<id>` du serveur local (Referer local exigé par YouTube, CSP limitée à ce cadre) ; bouton **« Ouvrir sur YouTube »** toujours visible. Si la vidéo joue dans Chrome et que l'utilisateur demande « dans Chrome », SAM la laisse là, sans carte ; sinon il la met en pause avant d'afficher la carte.
- **Outil SAM `src/media.py`** : `chercher "<mots>" [--genre video|audio]` parcourt Vidéos, Musique, Téléchargements et Bureau (vrais dossiers Windows via `SHGetKnownFolderPath`, OneDrive compris), sans accents ni majuscules, mots dans le désordre, 6 niveaux, 10 s et 20 résultats au plus (les plus récents d'abord, liens et dossiers protégés non suivis) ; il rend `chemin, nom, taille, date`. `vlc "<chemin>"` cherche VLC dans le registre puis Program Files, l'ouvre avec son interface HTTP sur 127.0.0.1 (port libre, mot de passe aléatoire, pid dans `<données>/media/vlc.json`), et passe le fichier en adresse `file:///` — jamais en option. Commandes : `vlc-pause`, `vlc-lecture`, `vlc-stop`, `vlc-plein-ecran`, `vlc-avance "<secondes>"` (négatif = recul), `vlc-volume "<0-100>"`, `vlc-etat` ; elles ne pilotent que le VLC ouvert par MarexGen et signalent s'il est fermé. `mpc "<chemin>"` ouvre MPC-HC/MPC-BE si disponible, sinon propose « Ouvrir avec ». Le mot de passe VLC n'apparaît ni dans la sortie ni dans `pont.log`. `chercher` et les commandes ne demandent pas d'autorisation d'écriture.
- **Consigne** : une seule ligne fixe `MÉDIAS :` (≤ 900 caractères hors chemins), absente en mode Chat.
- **Aperçu PDF** : le texte « Lecteur PDF indisponible ? » qui s'affichait même quand tout marchait est retiré ; il ne reste que le bouton « Ouvrir avec ».
- **Fermer / Afficher** : « Fermer » retire le lecteur (vidéo, musique ou YouTube) et coupe le son ; il reste une ligne avec « Afficher ».
- **Contenu interdit** : pornographie, contenu sexuel impliquant un mineur, violences réelles filmées, propagande terroriste et copies pirates sont refusés dans tous les modes, Godmode compris, sans volet d'accord. Le contrôle automatique porte sur les mots (nom du fichier, dossier, titre, recherche, adresse) dans `src/contenu_interdit.py` et `win/fichiers/interdit.go` ; l'image n'est pas analysée, donc un fichier au nom neutre n'est pas détecté.

## Sites directs (lot 14k-ter)

- **YouTube** : `src/sites.py youtube "<mots>"` lit la page de résultats sans ouvrir le navigateur (10 s au plus), rend 5 vidéos avec titre, chaîne, durée, et dit si la vidéo accepte d'être lue dans le chat.
- **Sites populaires** : `ouvrir <site> [--chercher "<mots>"] [--lire]` va droit à l'adresse, sans recherche web avant (Google, Gmail, Hotmail, WhatsApp, Claude, ChatGPT, Gemini, DeepSeek, GitHub, Hugging Face, OpenRouter, OpenCode, LDLC…). La liste est dans `SITES`.
- **Délais** : la page est rendue dès que son contenu est là, sans attendre images et vidéos ; tout s'arrête après 20 s au plus au lieu de rester bloqué.

## La voix de SAM et le volet Voix (lot 14l)

- **Écouter une réponse** : sous chaque réponse figée, à côté de Copier, un bouton **Écouter** (haut-parleur) lit le texte à voix haute ; pendant la lecture il devient **Pause** + **Arrêter**, en pause **Reprendre** + **Arrêter**. Absent pendant que la réponse s'écrit et quand il ne reste rien à lire (code seul, carte voix…). Même rendu en mode compact. Raccourci : **Échap** arrête la voix, sauf si Échap est déjà pris par un menu, l'aperçu, un panneau, le volet d'accord ou un tour en cours.
- **Voix de Windows** : MareGen utilise `window.speechSynthesis` (WebView2) avec les voix **locales françaises** de Windows : gratuit, sans internet, le texte reste sur le PC (pas de SSML, rien écrit sur disque ni dans `pont.log`). Par défaut : voix choisie dans les réglages si elle existe encore, sinon première voix locale fr-FR, sinon première locale fr-*. **Aucune voix française** → pas de lecture et message clair « Aucune voix française sur ce PC ». Les voix **en ligne** (si WebView2 en propose) ne sont jamais choisies seules : le texte serait envoyé à Microsoft.
- **Découpage** : Chromium coupe une lecture d'environ 14 s ; le texte est découpé en morceaux de 180 caractères au plus (fin de phrase, virgule, espace ; jamais au milieu d'un mot ni d'un nombre comme « 3.5 » ou « 12:30 »), envoyés un par un. Au-delà de 12 000 caractères : coupe sur une phrase puis « La suite est à l'écran ».
- **Texte lu** : paragraphes, titres, listes (une pause entre les éléments), texte des liens sans l'adresse, titres des cartes. Jamais : blocs de code (remplacés par « bloc de code » une fois), balises `:::carte`, ligne CHOIX, sources et pastilles, ligne de méta, étapes, émojis, tableaux (« tableau »), adresses http, marques Markdown. Les secrets déjà masqués à l'écran restent masqués à l'oral.
- **Une seule source de son** : Écouter met en pause les médias du chat et arrête YouTube ; lancer un média ou YouTube arrête la voix. La voix s'arrête immédiatement au micro (Dicter/Vocal), à l'envoi d'un message, sur le bouton Arrêter du tour, au changement ou à la suppression de session, à la déconnexion (verrouillage du coffre), à la fermeture de l'app.
- **Lecture automatique** : réglage **Lire les réponses à voix haute** (Paramètres › Voix), **désactivé par défaut**. Activé, la réponse est lue à la fin d'un tour en direct dans cette fenêtre (jamais à la réouverture d'une session, jamais en cas d'erreur, de refus ou de tour arrêté, jamais si une carte du tour lance déjà un média). Demander « lis-moi ça à voix haute » fait ajouter par SAM la carte invisible `:::carte {"type":"voix"} :::` : la réponse est lue à la fin du tour même si le réglage est éteint (rien à la réouverture d'une session).
- **Volet « Voix »** (Paramètres) : l'ancienne section « Dictée vocale » devient **Voix** (même identifiant interne). Partie **SAM parle** : liste des voix françaises locales, puis **Autres langues**, groupe **En ligne** séparé avec l'avertissement « Le texte lu est envoyé à Microsoft » ; vitesse de 0,7 à 1,5 par pas de 0,1 (défaut 1) ; interrupteur de lecture automatique ; bouton **Essayer** (« Bonjour, je suis SAM. » avec les réglages du moment). Sans voix française : « Aucune voix française sur ce PC » et bouton **Ajouter une voix** (ouvre les réglages vocaux de Windows, `ms-settings:speech`). Partie **Tu parles à SAM** : dictée Hex et mode Dicter/Vocal inchangés.
- **Consigne `VOIX :`** : une seule ligne fixe (≤ 300 caractères), absente en mode Chat : quand mettre la carte voix, et l'interdiction d'écrire du code pour parler (ni pyttsx3, ni SAPI, ni PowerShell).



## Actions sous les réponses, raisonnement et « Mes demandes » (lot 14m)

- **Rangée d'icônes** : Copier, Relancer, Pouce haut, Pouce bas, Écouter (avec Pause / Reprendre / Arrêter), Partager, Données — dans cet ordre, icônes seules de même taille et même couleur que Copier, chacune avec `title` et `aria-label`, utilisables au clavier (Tab, Entrée). Même rangée en compact, sans débordement à 320 px. Absente pendant que la réponse s'écrit et pour un tour arrêté, une erreur, un refus ou une carte seule.
- **Ligne Données** : reprend exactement la ligne méta historique (`formaterMeta`, même texte, même ordre). Repliée par défaut derrière l'icône Données (`aria-expanded`), survol = ligne complète en infobulle ; le choix ouvert/fermé vaut pour toutes les réponses et est retenu dans les réglages (`meta_ouverte`, booléen, défaut non). Une ligne par tour, rattachée à sa réponse ; une session rouverte sans méta n'affiche pas d'icône Données. « Arrêté » reste toujours visible, même replié.
- **Raisonnement on/off** : icône cerveau juste après le bouclier et entrée dans le menu +. Infobulles : « Raisonnement activé : plus réfléchi, plus lent », « Raisonnement désactivé : plus rapide », ou la raison du grisage. Réglage retenu **par modèle** (`raisonnement = {"Fournisseur|label": bool}`, 100 entrées au plus, clés texte et valeurs booléennes seulement). Tant que rien n'est touché pour un modèle, rien de nouveau n'est envoyé. Envoi par le pont (sans modifier `agent_chat.py`) via `extra_body` :
  - **DeepSeek direct** : `{"thinking":{"type":"enabled"|"disabled"}}` (allumé par défaut) ;
  - **OpenRouter** : `{"reasoning":{"enabled":true}}` ou `{"reasoning":{"effort":"none"}}` (jamais `none` sur un modèle `mandatory`, qui reste grisé « Ce modèle raisonne toujours ») ;
  - **OpenCode Go** : rien envoyé, icône grisée « Réglage non disponible chez ce fournisseur » ;
  - **OpenRouter** (capacités lues en arrière-plan depuis `GET https://openrouter.ai/api/v1/models`, sans clé ni donnée utilisateur, délai 10 s, 20 Mo au plus, cache 24 h atomique, jamais bloquant) : réglable selon `default_enabled`, absent = ne raisonne pas, `mandatory` = toujours allumé ; hors ligne sans copie = grisé « Information pas encore disponible ». `list_models` ajoute `raisonnement: {"etat": "reglable"|"toujours"|"aucun"|"inconnu", "defaut": bool}`. Changer de modèle met l'icône à jour ; le réglage vaut pour la demande suivante, pas la réponse en cours.
- **Pouces et partage** : voir §2 (zone de chat). L'enregistrement des pouces passe par le pont (`reaction` : identifiant de réponse et valeur 1 / -1 / 0 validés, session active seulement, refus propre si le coffre est verrouillé) ; les anciennes sessions s'ouvrent sans changement. Le partage ne passe jamais par le partage téléphone.

## Colonne « Raisonnement » (lot 14m-bis)

- Quand le modèle envoie son raisonnement, une colonne à droite (environ 360 px) l'affiche en texte simple pendant le tour : elle s'ouvre toute seule si la fenêtre fait au moins 1000 px et n'est pas en compact, défile en direct (sans forcer si vous remontez), et se ferme à la fin du tour. Fermée à la main pendant un tour, elle ne se rouvre pas pendant ce tour.
- Au-dessus de la réponse, un bouton discret « Raisonnement · 3 s » (seulement si un raisonnement a vraiment été reçu) rouvre celui de cette réponse, y compris après réouverture de la session. Clic dans le vide, Échap ou croix ferment ; Échap ferme la colonne avant d'arrêter la voix ou le tour.
- Le raisonnement est enregistré avec la session, à part des messages (20 000 caractères par réponse, 50 réponses au plus) : jamais renvoyé au modèle, jamais dans la copie, le partage ni la voix. Après un Stop ou une erreur, ce qui a été reçu reste consultable.
- Les tirets « Mes demandes » sont horizontaux et suivent la couleur d'accent du thème (visible = pleine et plus large), en clair comme en sombre.

## Parler à SAM (lot 14n)

- Raccourci global **Ctrl+Maj+F9** par défaut (modifiable ou désactivable dans Paramètres > Voix), ou entrée « Parler à SAM » dans le menu de l'icône. Fenêtre cachée : la petite barre s'affiche ; ouverte : elle garde sa taille. À la fin, la fenêtre revient comme avant.
- SAM écoute (Hex transcrit), la fin de phrase est détectée après 1,5 s de silence ; deuxième appui = terminer, Échap ou croix = annuler, rien entendu en 8 s = arrêt sans envoi, 60 s maximum. La barre dit « Je t'écoute », « Je transcris », « Je réfléchis », « Je réponds » ou « Attend ton accord », avec un voyant de niveau.
- La réponse est lue à voix haute, courte et faite pour être écoutée. Après la réponse, SAM réécoute 8 secondes si « Continuer la conversation » est actif (Paramètres > Voix) ; « merci » ou « stop » seuls le rendorment.
- Sécurité : aucune autorisation, aucun mot de passe, aucune commande « / » ne passe par la voix. Un accord se donne au clic à l'écran. Coffre verrouillé : SAM demande de déverrouiller d'abord, rien n'est écouté.
- Lot 14n-bis : raccourci par défaut **Ctrl+Maj+F9** (un raccourci déjà enregistré est gardé) ; si le raccourci est déjà pris au démarrage, un message le dit dans le chat. Erreurs Hex en français : « Hex est désactivé. Ouvre Hex et clique sur Activer. » ou « Hex ne répond pas. Ouvre Hex, puis réessaie. »


## Commander le PC (lot 16d)

- **`src/pc.py`** : outil unique, une ligne JSON, valeurs validées en arguments (jamais collées dans un script), délai par action. Actions sans question : son (volume, plus/moins, muet, application, sortie), écran (luminosité 10–100 % WMI/DDC, thème, page mode nuit), fenêtres (lister, devant, réduire tout, côte à côte), lancer depuis le menu Démarrer (CHOIX 3 max), capture locale affichée dans le chat, copier, minuteur (rappels), verrouiller, diagnostic, remettre. Actions avec la confirmation existante (même en Godmode, jamais par la voix seule), et toute écriture dans `<données>/pc/` hors `pc.py` : fermer (normal, 5 s puis forcer = autre confirmation ; processus Windows/antivirus/MarexGen refusés), veille, arrêt/redémarrage programmé (plan tenu par MarexGen, bulle + Annuler), Wi-Fi/Bluetooth/(Wi-Fi + Bluetooth coupés = « mode avion »), limite processeur 50–100 %, économie d'énergie, lire le presse-papiers, lire une fenêtre (UI Automation/OCR local, refus gestionnaires de mots de passe, banques, paiements, navigation privée, MarexGen, champs mot de passe ; secrets masqués ; 5 500 caractères par morceau ; rien de journalisé).
- **Plans tenus par MarexGen** (`<données>/pc/plans.json`, écriture atomique, liste fermée arrêt/redémarrage/retour Wi-Fi/retour Bluetooth, champs inconnus refusés, accusé de réception en 3 s, bulle dès acceptation et 1 min avant avec Annuler, arrêt/redémarrage non rejoués au démarrage, retours radio en retard rattrapés). Sans accusé ou sans bulle, rien n'est programmé.
- **Retouches 16b** : jour sans relevé du bilan = « pas de relevé », boutons de conseils toujours au même endroit, chaque section Mon PC s'affiche dès qu'elle est lue.
- `pc.py diagnostic` essaie chaque lecture sans rien changer.


> **État du lot 16d (branche `lot-16d`, non fusionnée)** : la base `6adc278` est codée et testée ; les corrections de la relecture (`lot16d-fix`, commit partiel `6e46e6a`) ne sont pas terminées. Déjà corrigés : verrou fichier partagé `rappels.verrou_fichier`, préfixe UTF-8 PowerShell, résultat `verifie` explicite, inversion `avion on/off`, minuteur dans `<données>/rappels.json`, verrou Python de `plans.json`. Restent notamment à finir : indices COM audio/volume application/sortie audio, capture PrintWindow, verdict strict `pc.py`, consigne exacte, luminosité WMI, fenêtres/choix, OCR lecture de fenêtre, fenêtres interdites, diagnostic étendu.

## Présence de SAM (lot 16c)

- De temps en temps (toutes les 10 minutes par défaut), SAM laisse un petit message : astuce, bien-être, proverbe ou info de vos Actualités, en alternance, jamais deux fois le même avant d'avoir fait le tour du catalogue (plus de 1 000 messages écrits d'avance, aucun appel à l'IA, aucune requête web nouvelle).
- Fenêtre ouverte : bulle discrète qui part seule, avec fermer, « Pas intéressé » et pause ; elle ne prend jamais le focus. Fenêtre cachée : notification Windows sans son, sans empilement. Une alerte du Gardien ou un rappel passe toujours avant.
- Silence automatique : plein écran ou présentation, micro ou caméra utilisés, aucune activité depuis 5 minutes, 3 minutes après démarrage ou veille, nuit (22 h à 7 h par défaut), coffre verrouillé, SAM en train de répondre, d'écouter ou de parler. Un message sauté n'est jamais rattrapé en rafale.
- Réglages dans Paramètres > Présence : activé ou non, fréquence 10/30/60 minutes, pause 1 heure ou jusqu'à demain, heures de nuit, une case par sorte de message.


## Documents professionnels (lot 18-1, moteur)

- Demande à SAM un **devis**, une **fiche d'intervention**, un **rapport
  hebdomadaire**, un **compte rendu de réunion** ou un **rapport de
  visite** : il remplit le modèle et produit le **Word et le PDF**, avec
  une carte dans le chat (**Lire** le vrai PDF dans l'appli, **Word**,
  **PDF**, **Ouvrir le dossier**). Aucun envoi.
- S'il manque une information obligatoire (client, date, prix…), SAM pose
  une question courte : il n'invente jamais un prix, un n° de série, un
  nom ou une date. Le numéro de devis, les totaux, la TVA (18 % par
  défaut) et le montant en lettres sont calculés par l'appli. Aucune
  signature ni cachet n'est rempli par SAM.
- **Paramètres > Documents** : société (logo PNG/JPEG, nom, activité,
  téléphone, e-mail, adresse, RC, compte contribuable, site), service et
  responsable, saisis une fois pour les 5 modèles ; préfixe et prochain
  numéro de devis ; bouton **Imprimer vierge** (modèle sans donnée
  d'exemple, lignes vides à remplir à la main). Un champ vide disparaît
  du document.
- **Modèles** (Documents, ou Paramètres > Documents) : la page A4 se règle
  directement — glisse les blocs, mets-en deux côte à côte, change les
  titres, les champs, les couleurs, la police, les marges et le logo.
  Rien ne change avant **Valider** ; un brouillon est gardé si tu fermes.
  Tu peux dupliquer un modèle (10 par type), choisir celui qui est
  **utilisé**, faire un essai Word/PDF, exporter et importer tes modèles.
  Les documents déjà créés ne changent jamais. En haut de chaque liste,
  **Afficher : 10, 50, 100, 200** choisit le nombre de lignes par page.
- Les documents vivent dans les données de l'appli
  (`documents/devis/AAAA/`, `interventions/`, `rapports/`, `reunions/`,
  `visites/`) : un Word, un PDF et les données JSON sous le même nom.
  « Change le prix de la ligne 2 » crée une nouvelle version (même numéro
  de devis, indice `-V2`) sans écraser l'ancienne.

## Documents, suivi annuel, nos produits et tableur (lot 18-2)

- **Documents > Documents** (menu de gauche → **Documents**) : **Nouveau** choisit un des 5
  types ; le **formulaire à gauche** et l'**aperçu A4 à droite** se
  mettent à jour à la saisie. Le formulaire est construit depuis le
  modèle : un champ ajouté au modèle apparaît tout seul. Les tableaux
  (lignes du devis, appareils…) s'ajoutent, se retirent, se déplacent et
  se copient ligne par ligne, totaux en direct. Le **brouillon est
  enregistré automatiquement** ; les champs obligatoires vides sont
  signalés, un clic y amène. **Générer** produit Word, PDF, les deux,
  et l'**Excel du devis** (formules vivantes) si on le coche.
- **Demander à SAM** sur un champ : il complète ou reformule, le texte
  proposé est montré avant acceptation — la saisie n'est jamais
  remplacée sans accord. Un document fait par SAM et un document fait
  dans la page sont les mêmes données : on peut commencer d'un côté,
  finir de l'autre.
- **Style sobre, une page par défaut** : en-têtes de tableaux, titres
  de blocs et Total TTC en fond clair du thème (jamais de fond foncé ni
  de texte blanc), même style en aperçu, PDF, Word et suivi PDF. Le
  document tient sur **une page A4** dans les cas normaux : si besoin,
  l'appli réduit d'abord les espaces entre blocs, puis les marges
  intérieures des tableaux, puis le texte jusqu'à 10 pt au minimum —
  sans jamais couper ni raccourcir un texte. Si ça ne tient toujours
  pas, mise en page normale sur plusieurs pages (en-tête de tableau
  répété, totaux et signatures jamais coupés). Le Word utilise les
  mêmes réglages que le PDF.
- **Liste des documents créés** : recherche, filtre par type, client
  et année, date au format 26/12/2026. Boutons en icônes seules,
  alignés en colonnes, nom au survol et au clavier : Lire (œil),
  Word, PDF, Excel, Ouvrir le dossier (vraies icônes Windows), puis,
  après un trait fin, **Modifier** (crayon, nouvelle version,
  l'ancienne reste), **Dupliquer** (deux feuilles), **Imprimer
  vierge** (imprimante). Un format absent laisse sa place vide, rien
  ne décale. Sur la carte après **Générer** et dans le chat, les
  mêmes boutons gardent leur texte. Les clients (nom, contact,
  téléphone, adresse) sont mémorisés et proposés à la saisie
  suivante.
- **Suivi annuel** (**Documents > Suivi annuel**) : Travaux, Formations,
  Certifications, Résumé, par année. Le résumé est calculé par
  l'appli : nombre par statut, taux de réussite, **montant généré
  (travaux terminés seulement)**, à venir, bilan par mois et par
  client. Après un devis ou une fiche d'intervention, SAM propose la
  ligne de suivi : accepter, corriger ou refuser (réglage « Ajouter
  sans demander », éteint par défaut ; ligne ajoutée par SAM marquée,
  annulable). Un document = une ligne, mise à jour, jamais en double ;
  un devis ne compte jamais dans le montant généré avant d'être
  terminé. **Export Excel et PDF** par année, **import Excel** (mêmes
  colonnes) avec aperçu avant d'accepter. Données dans `data/suivi/`.
- **Nos produits** : dans **Paramètres > Documents > Nos sites**,
  déclarez vos sites (adresse, nom, usage vitrine / e-commerce / B2B,
  prix HT ou TTC). « Ajoute 3 imprimantes au devis » : SAM cherche sur
  vos sites, montre au plus 5 résultats (nom, prix, prix barré s'il y
  en a un, site, lien, date de lecture), vous choisissez, la ligne est
  ajoutée. Le prix est lu par l'appli, jamais inventé par l'IA ; prix
  HT de vos sites → « Prix unitaire HT », TVA dans les totaux ; si le
  type de prix est inconnu, SAM demande — jamais de TVA en double.
  Prix différent sur deux sites : les deux sont montrés. Le stock
  n'est affiché que s'il est écrit sur la page, sinon « à vérifier ».
  Le prix gardé dans le devis garde sa date et son lien (dans les
  données seulement, pas sur le document client) ; un brouillon de
  plus de 7 jours propose de vérifier les prix. Lecture seule :
  aucun panier, aucune commande, aucune connexion.
- En **mode Chat**, les documents sont indisponibles : SAM dit de
  passer en mode Agent, sans créer de fichier.
- Les boutons Word / PDF / Excel / dossier portent la **vraie icône
  Windows** du type de fichier ; si Windows n'en rend pas, l'extension
  est écrite à la place, jamais un carré vide.
- **Tableur, ruban du lot 18-2 D** : Fichier (modèles, imprimer), Accueil
  (police, taille, bordures, couleurs), Insertion, Mise en page (marges,
  orientation, papier, zone d'impression), Formules (fonctions guidées pas à
  pas, repères, recherche d'erreurs), Données (tri sur plusieurs colonnes,
  filtre par flèches, séparer, doublons, listes de choix), Révision
  (commentaires, vérification, protection contre les erreurs, sans mot de
  passe) et Affichage. **Demander à SAM** ouvre une colonne à droite : SAM
  voit la case choisie et propose, rien ne change sans accord. La petite
  flèche à côté d'Enregistrer choisit les actions rapides. À
  l'impression, l'imprimante et les copies se choisissent dans la fenêtre
  de Windows. Un filtre actif n'est pas gardé dans le fichier `.xlsx`.
- **Tableur, lot 18-2 E** : des **pointillés** montrent où s'arrête la page
  (Affichage > Limites de page). Mise en page règle la largeur et la hauteur
  en nombre de pages, ou l'échelle, les **sauts de page** et les **numéros**.
  Insertion pose des **images** (PNG, JPEG) et des **formes** : les petits
  carrés changent la taille, le rond les fait tourner. Pendant une formule,
  cliquer ou glisser sur des cases y écrit leur nom ; **Ctrl + clic** en
  ajoute une autre. Hors formule, Ctrl + clic choisit des cases séparées.
  Tirer le petit carré d'une sélection **recopie** ou continue une série ; le
  bouton qui apparaît ensuite permet de changer d'avis.
- **Fichiers du Tableur** : les boutons du haut sont repliés au départ, un
  clic sur un onglet les ouvre. **Fichier > Ouvrir un fichier** travaille
  directement sur un Excel du PC ; au premier enregistrement, MarexGen demande
  s'il faut écrire dans ce fichier et garde une sauvegarde de l'ancien dans
  `data/documents/tableurs/sauvegardes/`. Si le fichier contient des éléments
  non gérés (graphiques, tableaux croisés), une copie est proposée. **Fermer**
  demande s'il faut sauvegarder ; **Supprimer** met le fichier dans la
  corbeille de Windows. Un classeur fermé ne revient pas au démarrage.
- **Listes** : choisis **Détail**, **Liste** ou **Miniatures** (là où une image
  existe) et 10, 50, 100 ou 200 lignes par page ; ton choix est gardé pour
  chaque volet. Les pages n'apparaissent qu'au-delà de 10 lignes. La poubelle
  au bout d'une ligne demande toujours Oui ou Non. Un document créé part dans
  la corbeille de Windows et son numéro de devis n'est jamais repris ; un
  brouillon est effacé pour de bon.
- **Signature et cachet** (**Documents > Signature et cachet**, ou Réglages) :
  dessine ta signature ou importe une photo, importe ton cachet, règle leur
  largeur. Avant de générer un document, coche **Ajouter ma signature** ou
  **Ajouter le cachet** : les cases sont toujours décochées au départ. Ils se
  posent dans ta case, jamais dans celle du client. Une nouvelle version ou
  une copie n'est plus signée. SAM demande ton accord pour chaque document,
  même en Godmode. C'est une image de signature, pas une signature
  électronique certifiée.
- **Tableur** (**Documents > Tableur**) : un vrai tableur sans Microsoft Excel.
  En haut, un **ruban** comme dans les logiciels de bureau : onglets
  Fichier, Accueil, Insertion, Formules, Données, Affichage, boutons
  avec leur nom en français simple, groupes nommés (Police, Calcul…),
  aide en passant la souris. Somme automatique, Créer un devis et
  Demander à SAM restent toujours visibles ; en fenêtre étroite les
  boutons passent en icônes seules et les autres groupes se rangent
  dans « Autres boutons » ; « Cacher les boutons » agrandit la grille.
  Les en-têtes colorés restent lisibles en thème clair comme sombre,
  les titres des modèles tiennent en entier (double-clic sur le bord
  d'une colonne pour l'ajuster au contenu), la croix d'une feuille ne
  se voit qu'au survol ou sur la feuille active, et le message
  « Brouillon repris » s'efface tout seul. En bas : feuilles, zoom,
  somme/moyenne/nombre de la sélection.
  Nouveau classeur vide ou depuis un modèle (devis, budget, suivi de
  stock, liste de prix), plusieurs feuilles, saisie directe (Entrée,
  Tab, flèches, F2, Échap, Suppr), copier-coller depuis et vers Excel,
  poignée de recopie, annuler/refaire, lignes et colonnes
  ajoutées/retirées/déplacées, largeur réglable, première ligne ou
  colonne figée, tri, filtre, recherche et remplacement, mise en forme
  (gras, italique, couleurs, bordures, alignement, retour à la ligne,
  fusion, formats nombre / F CFA / pourcentage / date). Les formules
  françaises (=SOMME(A1:A9), TVA, SI, RECHERCHEV…) sont calculées par
  l'appli dès qu'une cellule change — jamais par l'IA. Fichiers
  `.xlsx` et `.csv`, export PDF, dans `data/documents/tableurs/<année>/` ;
  brouillon automatique repris après une fermeture brutale. Un fichier
  ouvert depuis le PC est travaillé sur une copie : l'appli dit avant
  ce qu'elle ne sait pas garder (graphiques, macros, tableaux croisés,
  images), l'original reste intact. « Créer un devis depuis ces
  lignes » ouvre **Documents > Documents** rempli. SAM peut proposer des
  cellules : elles sont surlignées, à accepter, refuser ou annuler.
  **Tri sans faux montants** : les formules suivent leur ligne comme
  dans Excel (les références absolues $B$1 ne bougent pas), la ligne
  de total en bas n'est pas triée, et si le tri risquait de changer
  un résultat (référence vers une autre ligne triée, cellules
  fusionnées), il est refusé avec l'explication — rien n'est trié.
  Une formule avec référence de colonne entière (A:A) ouverte depuis
  un .xlsx est conservée telle quelle avec sa dernière valeur et un
  avertissement, jamais perdue ni mise à 0.
- **Modifier tes fichiers** : donne un fichier Word, Excel, PowerPoint,
  PDF ou texte à SAM et dis ce que tu veux (« remplace 2026 par 2027
  dans ce contrat », « ajoute une ligne à ce tableau », « fusionne ces
  trois PDF »). SAM te montre d'abord ce qui va changer, avant et après :
  clique **Modifier** ou **Annuler**. Il travaille toujours sur une
  copie (`nom_modifié`), rangée dans le dossier `data/fichiers` de
  MarexGen (bouton **Ouvrir le dossier**), et vérifie le résultat ;
  ton fichier d'origine ne bouge pas, sauf si tu demandes de le
  remplacer (une sauvegarde est alors gardée). Si le résultat ne te
  convient pas, dis « Annule » : la copie part à la corbeille. Les
  phrases d'un PDF ne se réécrivent pas : repars du Word d'origine.
  Les anciens `.doc`, `.xls`, `.ppt` demandent Microsoft Office et
  ressortent en `.docx`, `.xlsx`, `.pptx`. Dans **Réglages > Documents**,
  le bouton **Vérifier** dit si Microsoft Office est trouvé sur ton PC.
- **Modifier un fichier ouvert, devant toi** : si ton fichier est déjà
  ouvert dans Word, Excel ou PowerPoint, SAM peut le modifier là, sous
  tes yeux (« montre-moi »). Il te montre d'abord les changements et
  attend ton accord, comme toujours. Une sauvegarde est gardée avant,
  les changements se font un par un (bouton **Arrêter** si tu veux
  stopper), et SAM n'enregistre jamais à ta place : à la fin, clique
  **Enregistrer** si ça te convient, ou **Annuler** pour tout remettre.
  Dans Excel, les anciens Ctrl+Z du classeur sont perdus, mais le
  bouton **Annuler** remet les cellules touchées. Le choix par défaut
  (te demander, modifier devant toi, ou faire une copie) se règle dans
  **Réglages > Documents**.
- **Convertir avec Filee** : « convertis ce PDF en Word », « mets ces
  photos en un seul PDF », « convertis ces fichiers en JPG ». SAM
  utilise Filee s'il est sur ton PC : vérifie-le et confirme-le une
  première fois dans **Réglages > Documents** (bouton **Choisir le
  dossier** si besoin). Le nouveau fichier arrive dans le dossier de
  MarexGen, ton fichier d'origine ne bouge pas. PDF vers Word : la
  mise en page peut changer, relis le résultat.

## Agenda, rapport de la semaine et bilan (lot 18-4 B)

- **Mémoire** s'ouvre en pleine page comme l'Agenda (onglets Mémoire,
  Contexte, Corpus) ; en fenêtre compacte, elle reste un volet.
- **Une semaine sur deux** : dans un rendez-vous répété chaque semaine,
  choisis le rythme **Chaque semaine** ou **Une semaine sur deux** — la
  date de début fixe la bonne semaine. À SAM, dis « chaque mardi » ou
  « un samedi sur deux » : il te montre le rythme et les 3 prochaines
  dates, et te demande quel samedi commencer s'il ne le sait pas.
- **Sans heure = journée entière** : pas de sonnerie à une heure
  inventée, seulement le rappel de la veille et le point du matin.
- **Type de rendez-vous** : Autre, Intervention ou Visite, avec la case
  **Rapport demandé** si besoin. Quand le rendez-vous est passé, une
  échéance discrète apparaît dans l'agenda (« Fiche d'intervention à
  faire », « Rapport de visite à faire », et « Rapport d'intervention
  à faire » si la case est cochée) : un clic ouvre le document déjà prérempli, **Pas
  besoin** la retire, et elle disparaît toute seule quand le document
  existe. Aucune heure ne t'est imposée.
- **Rapport de la semaine** : « rapport hebdomadaire » et « rapport de
  semaine », c'est le même document, un par semaine. L'échéance tombe
  le dernier jour travaillé (samedi si ton agenda a du travail ce
  samedi-là, par exemple un élément nommé « Travail », sinon vendredi ; case à couper dans Réglages > Alertes). **Préparer** —
  sur l'échéance, dans Documents, ou en le demandant à SAM — rassemble
  ta semaine dans un brouillon : fiches, visites, suivi, rendez-vous
  de travail, tâches faites qui citent un client, sans doublon et sans tes rendez-vous
  personnels. Chaque ligne montre sa source à l'écran (jamais sur le
  document imprimé) ; ce que tu as écrit à la main n'est jamais
  remplacé.
- **Bilan pour la direction** : bouton **Bilan** dans le Suivi annuel,
  ou demande à SAM. Mois au choix, trimestre, année ou deux dates : une page A4
  en Word et PDF, avec les chiffres du suivi.
- Si tu ajoutes 3 fois le même rendez-vous au même rythme, SAM te
  propose une seule fois de le répéter. Si tu dis non, il ne te le
  reproposera plus pour ce titre.

## Contrats, planning et relevé de compteur (lot 18-5 A)

- Cinq nouveaux documents : **contrat de maintenance** (onduleurs,
  scanners, ordinateurs et imprimantes, vidéosurveillance, autre —
  plusieurs types possibles dans un même contrat), **contrat de
  location** avec forfait de copies, **devis de contrat** (même
  numérotation que les devis, total = visites × quantité × prix),
  **planning annuel** en paysage (Word, PDF et Excel) et **relevé de
  compteur** (copies = nouveau relevé − ancien relevé, forfait et
  dépassement calculés). La fiche d'intervention peut porter la
  **prochaine visite** et la référence du **contrat**.
- Les préfixes des contrats (**CMT** et **CLM**) se règlent comme
  celui du devis. Un numéro supprimé n'est jamais réutilisé.
- Un contrat est en **brouillon** (toujours enregistrable), puis
  **validé** ou **signé** : il ne change alors plus, une modification
  crée un **avenant** lié. Avant de valider, l'appli bloque s'il reste
  un champ entre crochets, si les totaux ou les échéances ne
  concordent pas, ou si le nombre de visites diffère entre l'article,
  le prix et le planning. Une visite un dimanche ou un jour férié que
  tu as noté donne seulement un avertissement.
- Les articles du contrat se modifient, se déplacent et se retirent
  dans l'éditeur de modèles : la numérotation et les renvois
  (« voir article 7 », « annexe 2 ») suivent tout seuls. SAM remplit
  les champs, il ne change aucun article de lui-même.
- Relevé plus petit que l'ancien : l'appli te demande de choisir
  **compteur remplacé** ou **remis à zéro**.
- SAM prépare les contrats en **brouillon** : valider, puis « Le client
  a signé », c'est toi, dans Documents. Il ne change un article
  qu'après ton accord sur sa carte.
- Une visite un dimanche ou un jour noté « férié » dans l'Agenda donne
  un avertissement, sans rien bloquer.
## Suivi des contrats (lot 18-5 B)

- **Documents > Contrats** : une ligne par contrat, avenants rangés
  dessous, avec la prochaine visite, la prochaine échéance et ce
  qu'il reste à payer. Filtre par client, par état, ou « à faire
  bientôt ».
- Quand un contrat arrive à sa fin, l'appli te demande
  **« Renouvelé ou terminé ? »** : c'est toi qui cliques. Renouvelé
  crée la nouvelle année (fin, préavis, échéances), sans dépasser la
  durée maximale. **Résilier** se clique aussi, avec la date ; le
  contrat signé ne change jamais.
- Les visites, limites de préavis, échéances et relevés des contrats
  signés apparaissent dans l'**Agenda** et sonnent selon tes réglages
  (Réglages > Alertes > Contrats). « Mettre dans l'agenda » crée le
  rendez-vous : lui seul sonne ensuite.
- **Préparer la fiche** ouvre la fiche d'intervention remplie
  (client, site, équipements, points d'entretien à cocher, rien de
  coché) ; tu écris le travail fait après la visite.
- Une échéance se marque **Payée** avec sa date, et ça s'annule. En
  location, un relevé qui porte la référence du contrat reprend
  l'ancien relevé et le forfait ; si les copies dépassent, l'appli
  te propose un **devis de dépassement** en brouillon, jamais sans
  ton clic.
- SAM peut te dire quels contrats finissent bientôt, la prochaine
  visite chez un client et qui n'a pas payé. Marquer payé, faite,
  reportée, renouvelé ou résilié, c'est toi, dans l'écran.
- Une visite **« à programmer »** n'a pas encore de jour choisi : elle
  ne sonne pas. Mets-la dans l'agenda, ou fais le planning.

- En mode **Chat**, SAM s'appuie aussi sur ton corpus externe (moteur
  actif avec sa clé) pour les questions de fond.
