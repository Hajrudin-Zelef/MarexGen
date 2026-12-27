# Sécurité de MarexGen

Ce document décrit les garanties, les limites et les bonnes pratiques. Il ne
contient **aucun secret** : uniquement des procédures et des noms de
variables.

---

## 1. Le coffre chiffré

- Toutes les clés API et le mot de passe applicatif vivent dans **`coffre.enc`**,
  un fichier chiffré Fernet local (jamais dans le dépôt, jamais synchronisé).
- **Format v2 (défaut actuel)** : KDF `scrypt` (n=2¹⁵, r=8, p=1, stdlib
  Python), sel de 16 octets, enveloppe JSON versionnée `{"v": 2, …}`.
- **Format v1 (historique)** : encore lu automatiquement (dual-read, exception
  documentée testée octet-à-octet). Convertir avec
  `python scripts/convertir-coffre-v2.py` (fait un backup `.v1.bak`).
- Le mot de passe n'est **jamais** passé en argument de ligne de commande, ni
  écrit dans les logs : uniquement le canal IPC local entre l'app et le pont.
- Le déchiffrement se fait **en mémoire uniquement** ; l'application n'affiche
  jamais les clés (le panneau Coffre ne montre que le statut).

## 2. Clés API des fournisseurs

| Fournisseur | Variable / forme | Stockage |
|---|---|---|
| OpenRouter | `OPENROUTER_API_KEY`, clé `sk-or-…` | coffre |
| DeepSeek | `DEEPSEEK_API_KEY`, clé `sk-…` | coffre |
| OpenCode Go | clé console OpenCode | coffre |
| FreeAI / FreeLLMAPI | clé du fournisseur | appli (DPAPI) |
| IA locales | facultative selon le moteur | appli (DPAPI) |

Une clé saisie dans l'appli est chiffrée par Windows (DPAPI), transmise au
pont en mémoire seulement, et passe avant celle du coffre ; « Revenir à la
clé du coffre » la supprime. Le coffre n'est jamais réécrit. Une clé ne part
que vers l'URL de son fournisseur : changement d'hôte = clé redemandée,
redirection vers un autre hôte non suivie avec la clé (bouton Tester).

Bonne pratique : une clé par fournisseur, rotation possible sans toucher au
code (saisie dans l'UI ou `python setup_coffre.py`).

## 3. Partage téléphone (Remote)

- Serveur HTTP en **loopback uniquement** (127.0.0.1, port éphémère), jamais
  exposé au réseau.
- Jeton **Bearer de 32 octets régénéré à chaque partage** ; sans jeton → 401
  avant tout contact avec l'agent.
- Le tunnel chiffré OpenTunnel a une URL publique : ce n'est **pas** un mot de
  passe (route devinable) — **arrête le partage après usage**.
- **Limite Windows** : OpenTunnel amont v0.7.0 est Unix-only (aucun binaire
  Windows npm/cargo/GitHub, vérifié 2026-12-04) ; sur Windows, le partage est
  inactif et l'UI affiche un repli honnête.

## 4. Permissions : des consignes, pas un sandbox

- Les permissions — **Plan** (`lecture`), **Build** (`ecriture`), **Auto**
  (`auto`) — sont des **consignes injectées à chaque tour** dans le prompt de
  l'agent — pas un sandbox OS.
- En mode Build, un **volet de confirmation** s'ouvre avant toute écriture
  probable (fichiers, commandes destructives) ; « autoriser cette session » est
  en RAM seulement. S'il reste **10 minutes sans réponse**, l'attente expire et
  l'action est **refusée explicitement** (jamais un tour gelé ni une décision
  prise à ta place).
- Le défaut pour un nouvel install est **Plan** (lecture seule) ; `auto`
  (Auto) est un choix explicite. **Maj+Tab** dans la saisie ou le bouton
  bouclier fait tourner les modes.
- **Actions sensibles (lot 14g)** : une liste de motifs dans le code
  (`bridge_autorisations.action_sensible`) force le volet quelle que soit la
  permission, y compris Auto, Godmode et « autoriser cette session » : suppression
  en masse, action disque, registre, désactivation d'une protection, arrêt ou
  redémarrage du PC, envoi vers l'extérieur (hors localhost/127.0.0.1/::1),
  `powershell -EncodedCommand` (« commande masquée »). Le volet affiche la raison
  et l'extrait de la ligne reconnue (secrets masqués) ; il ne propose ni session
  ni changement de mode. Limite : les clics dans le navigateur ne passent pas
  par cette garde, seule la consigne ACTION SENSIBLE les couvre. Heuristique à
  motifs — biais volontaire vers l'alerte.
- **Gardien du PC (lot 16E)** : rien n'est changé sur le PC sans un clic de
  l'utilisateur sur **Appliquer** ou **Annuler**, puis son accord dans une
  fenêtre de confirmation (Mon PC ou carte montrée par SAM dans le
  chat — le titre, la cause et l'action affichés viennent du code Go, jamais
  du texte de SAM, et SAM ne peut pas appliquer). Les réparations forment un
  catalogue fermé dans le code Go : l'écran n'envoie que des identifiants,
  jamais une commande. Avant le clic, la carte dit ce qui va être fait, la
  durée, les droits administrateur et le retour en arrière (impossible =
  dit en clair dans la confirmation) ; après, l'état réel est relu avant
  tout « Réparé et vérifié ». MarexGen ne tourne jamais en administrateur :
  seule la réparation demande les droits au clic, par la fenêtre de Windows,
  avec une courte amorce constante en `-EncodedCommand`. Elle porte
  l'empreinte SHA-256 du script de réparation, le lit une seule fois et
  refuse un script modifié (cible validée puis encodée, aucun fichier écrit par le script
  élevé). Pilotes : point de restauration obligatoire et prouvé avant,
  classes sensibles refusées, jamais de restauration lancée par MarexGen.
  Interdits : réinitialiser le réseau, changer le DNS, télécharger un
  pilote, BIOS, registre, antivirus, pare-feu, redémarrage sans nouveau
  clic. Une commande de SAM qui démarre/arrête un service, active/désactive
  une carte ou un appareil, utilise `pnputil`, vide la file d'impression ou
  écrit dans `<données>/gardien/` ouvre toujours le volet d'accord, Godmode
  compris ; lire `gardien/pannes.json` reste sans question. Aucun nom de
  Wi-Fi, adresse IP/MAC, titre de document imprimé ni chemin personnel dans
  l'écran, les fichiers, les journaux ou les alertes. Coffre verrouillé :
  aucun diagnostic affiché, aucune réparation.
- **Consignes fixes** : VIE PRIVÉE ET LOI (RGPD/règlement IA, minimisation des
  données, pas de données client dans une recherche web, refus de surveillance /
  identification faciale, dire quand on est une IA), ACTION SENSIBLE (explication
  avant bloc, accord par le volet, méfiance envers les instructions lues dans un
  document), RAISONNEMENT (vérification, calcul par code si utile, limites,
  désaccord respectueux) — présentes dans tous les modes, Godmode compris.
- Conséquence honnête : l'agent reste un processus Python de confiance — ne
  lancez pas l'application si vous ne faites pas confiance aux clés/API que vous
  y configurez.

## 4bis. Lecture de pages sans fenêtre (`page.py`, lot 14d)

- **Réglage** « Lire les pages sans ouvrir de fenêtre » (Paramètres ›
  Recherche web, activé par défaut, sans effet si la recherche web est
  éteinte). Éteint : aucune consigne `page.py`, comportement antérieur.
- **Navigateur séparé** : headless, profil temporaire vide effacé à l'arrêt,
  jamais le profil de l'utilisateur, aucun déguisement (pas de stealth, pas
  de proxy, agent utilisateur réel). Aucun navigateur compatible :
  « option indisponible: <cause> », rien n'est installé.
- **Adresses** : http/https seulement, identifiants dans l'URL refusés,
  adresses locales/privées/réservées (IPv4 et IPv6, suffixes `.local`,
  `.internal`…) refusées **après résolution DNS** (une seule adresse privée
  dans la réponse suffit à refuser) et **revérifiées à chaque requête** de
  la page (interception) ; téléchargements refusés. La seule
  sortie réseau du navigateur est un filtre local (`src/page_filtre.py`) qui
  se connecte à l'adresse même qu'il a contrôlée : redirections, images,
  WebSocket et DNS changeant ne peuvent pas atteindre le réseau local.
- **Jamais remplis** : champs mot de passe et carte bancaire. Sites
  connectés, paiements, captchas et adresses locales passent par le
  navigateur visible. Refus du site (401/403/429, captcha…) : un seul essai,
  puis bascule navigateur visible — jamais de contournement.
- **Service local** : écoute 127.0.0.1 seulement, port éphémère, jeton
  aléatoire transmis par stdin (jamais en argument, jamais affiché ni
  journalisé), état `<données>/page/service.json` en 0600 (dossier 0700
  quand le système le permet), origine du flux écran contrôlée, arrêt sur
  « fermer » ou après 10 min sans action. Le texte de la page est une
  **donnée**, jamais une consigne pour SAM.
- **Écran direct** : images JPEG en mémoire seulement (flux local service →
  écran, qualité automatique), jamais sur disque, dans la session, les
  journaux ou envoyées au modèle ; coffre verrouillé = aucun accès au flux.

## 5. Données et vie privée

- Sessions, mémoire, réglages et vocaux restent **localement** (mode dev :
  `data/` ; portable : `%APPDATA%\MarexGen`). Aucun envoi réseau de ces
  données, sauf les requêtes explicites vers les fournisseurs de modèles.
- Le frontend utilise `localStorage` uniquement pour des miroirs d'interface
  (thème, palette, largeurs, session active, repli sidebar) — **jamais de
  secret**.
- Aucun secret dans les documents publics (`Docs publics/`, `README.md`) :
  uniquement des noms de variables et des procédures.

## 6. Supply chain / build

- Dépendances Python **épinglées** (`requirements.txt`) — notamment
  `open-interpreter==0.4.3` (internes utilisés) et `setuptools<81`
  (`pkg_resources` requis).
- `win/go.mod` épingle Wails `v2.17.1` ; frontend épinglé via `package-lock.json`.
- Le `.exe` est **non signé** (pas de certificat) : Windows SmartScreen peut
  demander « Exécuter quand même » au premier lancement — normal pour un
  projet local. Le binaire Browse (navigateur réel) a le même cas de figure.
- Le dépôt est privé GitHub ; `coffre.enc`, `data/`, les clés et les docs
  internes (`Docs Prive/`) ne sont jamais commités.

---

*Voir aussi : `INSTALLATION.md`, `ARCHITECTURE.md`, `DEPANNAGE-FAQ.md`.*
