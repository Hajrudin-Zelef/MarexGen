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
- Sous chaque réponse : ligne méta (modèle · temps · tokens · cache · coût).
- **Bandeau de crash** : si le pont est relancé, la session est rechargée et
  le bandeau propose de le fermer ; après 5 échecs rapprochés, un bouton
  **Relancer l'agent** relance la supervision manuellement. Un pont **gelé**
  (plus aucune réponse) est aussi détecté automatiquement (ping toutes les
  30 s) puis tué et relancé — aucun réglage de ta part.
- **Volet de confirmation** : s'il reste sans réponse 10 minutes, il est fermé
  avec un **refus explicite** (jamais un tour gelé ni une action continuée à
  ta place).

### Barre de saisie

- **＋ fichiers** : pièces jointes ; **＋ skills** : compétences à activer.
- **Globe** : recherche web on/off ; **bouclier** : permission
  (auto / lecture seule / écriture).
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

## 4. Les panneaux latéraux

| Panneau | Contenu |
|---|---|
| **Mémoire** | souvenirs de l'agent (ajout, suppression numérotée, mémoire par session) |
| **Contexte** | usage du contexte, taille du prompt mesuré, bouton **Compacter** (résume l'historique au-delà de 60 % de la fenêtre) |
| **Paramètres** | 11 sections (voir §5) |
| **Profil / Préférences / À propos / Aide** | informations et aides |

## 5. Paramètres (11 sections)

| Section | Réglages |
|---|---|
| **Apparence** | thème clair/sombre + 7 palettes |
| **Agent** | mode Chat/Agent, permission par défaut, prompt compact, consignes |
| **Navigateur** | recherche web, navigateur (Chromium embarqué / Chrome / Edge), statut Browse |
| **Dictée vocale** | Hex (diction/silence), mode Dicter ou Vocal, statut |
| **API et Modèles** | fournisseurs et clés (sans afficher les clés), modèle prioritaire |
| **Compétences** | liste et activation des skills du pont |
| **Crédit** | dépenses cumulées (total + par session) |
| **Coffre** | statut (jamais les clés), FAQ |
| **FAQ** | permissions, navigateur, prompt, volet d'écriture |
| **Connecteurs** | intégrations locales (Browse, Hex) |
| **Remote** | partage téléphone : Partager / URL + jeton / Arrêter |

## 6. Fonctionnalités avancées

- **Mémoire par session** : chaque session a sa propre mémoire
  (`data/memoires/`) ; la mémoire globale historique est archivée.
- **Multi-modèles** : DeepSeek direct (`deepseek-flash`), OpenRouter
  (`deepseek/deepseek-v4.1-flash-1214` et alias `deepseek-flash-latest`),
  OpenCode Go (`deepseek-v4.1-flash`) — tarifs affichés par ligne méta.
  Bascule automatique en cas d'échec (timeout, solde, refus…).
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
  visible et s'adapte à la largeur. Barre du haut : **A− / A+** (zoom du
  texte, aussi Ctrl + molette, Ctrl+0 = 100 %), **jauge de transparence**
  (30 à 100 %), **Agrandir / Arrêter / Réduire**. Entrée par le bouton
  **Mode compact** ou le menu de l'icône ; si la fenêtre est cachée quand un
  tour démarre, elle réapparaît en compact.
- **Barre mini** : après 20 s sans utiliser le panneau (souris dehors, pas de
  focus, aucun tour en cours), il se réduit en une petite barre au-dessus de
  la barre des tâches : robot, voyant (repos / écrit / attend ton accord),
  nombre de notifications et la dernière. Un clic la rouvre en panneau.

## 7. Sécurité au quotidien

- Le mot de passe du coffre ne passe jamais dans la ligne de commande.
- La permission est une **consigne par tour**, pas un sandbox OS : le mode
  *Écriture* demande une confirmation (volet) avant toute écriture probable.
- Aucun port exposé au réseau pour le partage (loopback + jeton régénéré à
  chaque partage) ; l'URL publique du tunnel n'est **pas** un mot de passe.
- Les clés API restent dans le coffre chiffré ; elles ne sont jamais affichées
  dans l'application.

---

*Voir aussi : `INSTALLATION.md`, `ARCHITECTURE.md`, `SECURITE.md`,
`DEPANNAGE-FAQ.md`, `ROADMAP-STATUT.md`.*
