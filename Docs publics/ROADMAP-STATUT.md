# État du projet & feuille de route — MarexGen

Dernière mise à jour : **2026-12-22** (docs restructurés, portable scripté,
sidebar repliable, modèle DeepSeek 1214, **lots stabilité, rapidité et moteur/navigateur
appliqués**).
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
| **Contrôle automatique** | ✅ livré | `.github/workflows/ci.yml` : pytest + Go (vet/test/race/intégration) + Vitest/lint/build à chaque push sur `main` |

## 2. Santé (vérifications automatisées, dernier passage)

| Suite | Résultat |
|---|---|
| `venv/bin/pytest -q` | **211 passed** |
| `go test ./...` | **ok** (5 packages) |
| `go test -tags integration ./...` | **ok** |
| `go vet ./...` | **clean** |
| `npm test -- run` | **223 passed**, exit 0 |
| `npm run build` | **exit 0** |
| `npm run lint` (oxlint) | **exit 0** (2 warnings préexistants : fast-refresh dans `Modeles.tsx` / `BarreSaisie.tsx`) |

## 3. Limites connues (assumées)

- **OpenTunnel** : amont v0.7.0 Unix-only — pas de partage téléphone actif sur
  Windows jusqu'à une release Windows de l'amont (code conservé).
- **Browse** : binaire externe non signé ; Smart App Control peut bloquer →
  repli Chromium (documenté dans `DEPANNAGE-FAQ.md`).
- **Permissions** : consignes par tour, **pas un sandbox OS** (`SECURITE.md`).
- **Exe non signé** : SmartScreen peut demander « Exécuter quand même ».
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
