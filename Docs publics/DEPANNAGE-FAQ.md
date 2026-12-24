# Dépannage & FAQ — MarexGen

Solutions classées par symptôme. Installation : `INSTALLATION.md`.

---

## 1. L'app ne démarre pas / état « épuisé »

Le superviseur a essayé 5 fois de lancer le pont Python puis a arrêté de
relancer (état `epuise`). L'app affiche alors un bandeau avec un bouton
**Relancer l'agent** (relance manuelle, sans redémarrer l'app). Sinon, lance
l'exe depuis un terminal pour voir les erreurs Python :

```powershell
cd "C:\chemin\MarexGen"
.\win\build\bin\MarexGen.exe
```

Les erreurs du pont sont aussi écrites dans `pont.log` (dossier de données ou
répertoire de travail ; rotation à 5 Mo, un ancien `pont.log.1` conservé).

| Cause probable | Vérification / correction |
|---|---|
| Python absent du PATH | Installe Python 3.12 ou passe `-python` (formes quotées, cf. §3) |
| Chemin Python avec espaces non quoté | `MarexGen.exe -python "C:\Program Files\…\python.exe" src\bridge.py -travail "."` |
| Dépendances manquantes | `pip install -r requirements.txt` (ou relance `build-windows.ps1`) |
| Mauvais répertoire courant | La racine du projet doit être le CWD ; sinon `-travail` explicite |
| WebView2 absent | Installe le runtime WebView2 (lien dans `INSTALLATION.md`) |
| L'app ne répond plus (aucun texte, boutons inertes) | pont gelé | Détecté automatiquement (ping toutes les 30 s, 3 échecs → kill de l'arbre + relance) ; si le bandeau propose **Relancer l'agent**, clique dessus |

## 2. « go build » ne produit qu'un stub

Comportement voulu de Wails v2 : sans les tags `desktop,production` (posés par
`wails build`), le binaire compile mais refuse de démarrer. Passe toujours par
`scripts\build-windows.ps1` (ou `cd win && wails build`).

## 3. Chemins avec espaces

Le flag `-python` prend la **commande complète** ; chaque segment entre
guillemets doubles (convention du découpage shell de l'app) :

```text
MarexGen.exe -python "C:\Users\Nom Composé\MarexGen\.venv\Scripts\python.exe" src\bridge.py -travail "C:\Users\Nom Composé\MarexGen"
```

## 4. Connexion / coffre

| Symptôme | Cause | Action |
|---|---|---|
| « Aucune clé API dans le coffre » | Aucun fournisseur configuré | Crée le coffre (UI ou `python setup_coffre.py`), ajoute une clé |
| Mot de passe refusé | Mauvais mot de passe | Réessaie ; il n'est jamais stocké en clair ni affiché |
| « le pont ne répond pas encore » | Démarrage lent (>10 s normal la 1re fois) | Attends ; vérifie ensuite §1 si persiste |
| Connexion refusée « Open Interpreter non installé (import toujours en cours après 120 s) » | Import lourd dépassant le délai sur un PC lent | Réessaie la connexion : l'import continue en arrière-plan et débloque la suivante |

## 5. Modèles

| Symptôme | Cause | Action |
|---|---|---|
| Modèle indisponible / « not a valid model » | Slug périmé ou clé refusée | Vérifie le fournisseur dans Paramètres → API et Modèles ; modèle DeepSeek actuel : `deepseek-flash` (DeepSeek V4.1 Flash 1214), OpenRouter : `deepseek/deepseek-v4.1-flash-1214` |
| « solde insuffisant » | Crédit épuisé côté fournisseur | Recharge ou laisse la bascule automatique passer au suivant |
| « Aucun modèle n'a répondu en 5 minutes : délai maximal du tour atteint » | Aucun fournisseur n'a répondu dans le temps alloué | Arrêt propre du tour (les modèles qui avaient commencé à répondre ne sont jamais coupés) ; vérifie tes clés/soldes, réessaie plus tard |
| Réponse vide / timeout | Modèle lent ou débit limité | L'agent bascule automatiquement (pause + modèle suivant) ; réessaie plus tard |
| « contexte trop long » | Fenêtre atteinte | `compact` (ou bouton Compacter) pour résumer l'historique |

## 6. Sessions et mémoire

- Une session se rouvre automatiquement au démarrage (la plus récente), sauf un
  résumé du matin : une session vierge est préparée (non enregistrée tant que
  rien n'est envoyé) et le résumé reste dans la liste, ouvrable au clic. La
  session en cours est mise en évidence dans la sidebar.
- Si l'UI affiche « Pont relancé », la session a été rechargée : le bandeau
  propose de le fermer. En cas de doute, rouvre la session depuis la sidebar.
- La mémoire est **par session** (`data/memoires/`) ; la mémoire globale
  historique est archivée (jamais perdue).

## 6 bis. Démarrage par l'icône / pont muet

- **Fenêtre noire au démarrage** : corrigé (lot 14i) — le pont est lancé avec
  `CREATE_NO_WINDOW` et la racine du projet est retrouvée depuis `win/build/bin`
  (`chemins.TrouverRacine`). Rebâtir l'exe Windows après mise à jour.
- **« Le pont ne répond pas » au lieu de « pas de coffre »** : `CoffreExiste`
  renvoie désormais une erreur explicite si le pont est muet (lot 14i) au lieu
  d'un faux « pas de coffre ».

## 7. Navigateur, Browse, dictée, partage

| Symptôme | Cause | Action |
|---|---|---|
| Chromium introuvable | Playwright non installé | Dev : `python -m playwright install chromium` ; portable : réassemble le bundle |
| Browse indisponible | Binaire `browse` absent ou relais injoignable | Paramètres → Navigateur → aide d'installation (`irm https://opencode.ai/browse/install.ps1 | iex`) ; repli Chromium honnête |
| Dictée indisponible | Binaire `hex` absent | Paramètres → Agent → aide d'installation ; premier lancement lent |
| Vocal en mojibake | Encodage Windows | Corrigé côté pont (UTF-8 forcé) ; réessaie avec un fichier récent |
| Remote indisponible (Windows) | OpenTunnel Unix-only | Aucun binaire Windows — limité par l'amont, pas par l'app |

## 8. Git / build après un pull

- `win/frontend/dist/` modifié localement avant un pull →
  `git restore win/frontend/dist` (ou committe ton build).
- Conflit `.gitignore` : résous dans le Bloc-notes (pas d'éditeur CLI), garde
  tes lignes locales, `git add` + `git commit --no-edit`.
- `win/go.mod` « modifié » avec LF/CRLF → simple avertissement, `git restore`.
- **Les docs internes ne sont pas dans git** : le dossier `Docs Prive/` est
  ignoré (voir `.gitignore`).

## 9. Tests

- Python : `venv/bin/pytest -q`
- Go : `cd win && go test ./...` (+ `-tags integration` pour le pont réel)
- Frontend : `cd win/frontend && npm test -- run`
- Si un test échoue : regarde le message ; ne déclare jamais « terminé » sans
  suite verte (`verification-before-completion`).

---

*Voir aussi : `INSTALLATION.md`, `GUIDE-UTILISATEUR.md`, `SECURITE.md`,
`ROADMAP-STATUT.md`.*
