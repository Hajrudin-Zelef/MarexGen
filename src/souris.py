"""Souris de SAM : il voit les boutons d'une appli, glisse jusqu'à eux et clique,
sous les yeux de l'utilisateur. Appelé par pc.py (« pc.py souris … »).

    souris demarrer <appli|id> <but> [--nouvelle] [--suite JSON]   libre (lot 19-5)
    souris voir [--cherche MOT]       éléments cliquables, numérotés
    souris cliquer <n|nom> [--double|--droit]
    souris ecrire <texte> [--dans <n|nom>] [--entree]
    souris glisser <n|fenetre> X1,Y1 X2,Y2   sélectionner, rogner (en % de l'élément)
    souris defiler haut|bas | touche echap|entree | raccourci Ctrl+C
    souris suite [["cliquer","Fichier"],["finir","C'est fait"]]   gestes enchaînés
    souris valider <nom exact> [--double]  accord à chaque fois : envoyer, supprimer, payer…
    souris finir <message>

L'accord vaut pour l'appli, 30 minutes après le dernier geste (2 h au plus).
L'utilisateur peut se servir du PC quand il veut : SAM attend qu'il ait fini,
remet la fenêtre devant et reprend au même endroit. Échap ou Stop arrêtent tout.
MarexGen écrit souris-ordre.json, pc.py souris.json : jamais deux écrivains.
"""

import atexit
import ctypes
import json
import math
import os
import queue
import random
import re
import secrets
import subprocess
import threading
import time

from fichiers import Erreur

DUREE_ACCORD = 1800
MAX_ACCORD = 7200
PAUSE_MAX = 60
ATTENTE_MAX = 300
CALME = 1.2  # secondes sans clavier ni souris avant de reprendre la main
MAX_ELEMENTS = 120
MAX_SAISIE = 4000
MAX_SUITE = 12
ACTIONS = ("voir", "cliquer", "ecrire", "glisser", "defiler", "touche", "raccourci", "suite", "finir")
AVEC_ACCORD = ("valider",)

# Écrire ou cliquer là-dedans, c'est lancer des commandes sans la carte d'accord.
_PROCESSUS_REFUSES = {
    "cmd", "powershell", "powershell_ise", "pwsh", "windowsterminal", "conhost", "openconsole",
    "wsl", "bash", "mintty", "putty", "python", "pythonw", "regedit", "mmc", "taskmgr",
    "searchhost", "searchapp", "startmenuexperiencehost", "shellexperiencehost",
    "consent", "credentialuibroker", "msiexec", "-",
}
_TITRES_REFUSES = re.compile(r"^\s*(?:ex[ée]cuter|run|invite de commandes|command prompt)\b", re.I)
_SENSIBLE = re.compile(
    r"\b(?:envoy\w*|send|publi(?:er|ez|sh)|poster|partager|share|transf[ée]rer|forward|"
    r"supprim\w*|delete|effacer|vider|empty|erase|formater|soumet\w*|submit|sign(?:er|ez)|"
    r"pa(?:yer|yez|iement|y)|achet\w*|buy|command(?:er|ez)|checkout|order|s.abonner|subscribe|"
    r"d[ée]sinstall\w*|uninstall|install(?:er|ez)?|r[ée]initialis\w*|reset|d[ée]connexion|"
    r"sign out|log ?out|ne pas enregistrer|don.?t save|appeler|call)\b", re.I)
# « Oui » n'engage que dans une boîte de dialogue, où l'on ne sait pas à quoi.
_SENSIBLE_DIALOGUE = re.compile(
    r"^\W*(?:oui|yes|ok|valider|confirmer|confirm|appliquer|apply|accepter|accept|autoriser|allow|"
    r"remplacer|replace|continuer|continue)\b", re.I)
_FICHIER_LANCABLE = re.compile(
    r"\.(?:exe|bat|cmd|com|ps1|psm1|vbs|vbe|js|jse|wsf|msi|msix|appx|reg|scr|lnk|hta|jar|py)\b", re.I)
_RECHERCHE = re.compile(r"\b(?:recherch\w*|search|adresse|address|url|filtr\w*|filter|trouver|find)\b", re.I)


class SourisReprise(Erreur):
    """Échap ou Stop : tout s'arrête, l'accord tombe."""


class _Message(Exception):
    """L'utilisateur vient d'écrire à SAM dans la petite fenêtre."""


_SANS_TITRE = re.compile(r"\*?\s*(?:sans titre|untitled)\s*(?:$|[-–—])", re.I)


def _alias(nom):
    nom = str(nom or "").casefold().strip()
    return nom[:-4] if nom.endswith(".exe") else nom


def _etat(noyau):
    """Dernier état ; sans accord si Stop a été cliqué depuis."""
    dossier = noyau.dossier_pc()
    etat = noyau._lire_json(os.path.join(dossier, "souris.json"), {}) or {}
    ordre = noyau._lire_json(os.path.join(dossier, "souris-ordre.json"), {}) or {}
    if ordre.get("stop") and ordre.get("prise") == etat.get("prise"):
        etat["accords"] = {}
    return etat


def nouveau_tour():
    """Nouvelle demande de l'utilisateur : le Stop de la demande d'avant ne
    vaut plus (sinon SAM ne reprendrait plus jamais la souris)."""
    import pc as noyau
    try:
        dossier = noyau.dossier_pc()
        chemin = os.path.join(dossier, "souris.json")
        etat = noyau._lire_json(chemin, {}) or {}
        ordre = noyau._lire_json(os.path.join(dossier, "souris-ordre.json"), {}) or {}
        stop = ordre.get("stop") and ordre.get("prise") == etat.get("prise")
        if etat and (stop or etat.get("arrete")):
            etat.update(arrete=False, prise="", actif=False, accords={})
            noyau._ecrire_atomique(chemin, etat)
    except Exception:
        pass                            # la souris reste arrêtée, le tour continue


def _appli_accordee(etat, nom, marge=0):
    """Processus déjà accordé sous ce nom, « » sinon."""
    for processus, a in (etat.get("accords") or {}).items():
        if a.get("jusqua", 0) > time.time() + marge and _alias(nom) in a.get("noms", []):
            return processus
    return ""


# ── raccourcis clavier ──
# Liste fermée. Absents exprès : Win+R, Win+X, Alt+Tab (sortir de l'appli),
# Espace, Ctrl+Entrée (envoyer) et Ctrl+D (supprimer dans l'Explorateur).
_MODIFICATEURS = {"ctrl": 0x11, "maj": 0x10, "alt": 0x12, "win": 0x5B}
_TOUCHES = {"haut": 0x26, "bas": 0x28, "gauche": 0x25, "droite": 0x27, "debut": 0x24, "fin": 0x23,
            "pageprec": 0x21, "pagesuiv": 0x22, "suppr": 0x2E, "tab": 0x09, "f4": 0x73, "f5": 0x74,
            "f11": 0x7A, "plus": 0xBB, "moins": 0xBD, "0": 0x30,
            **{c: ord(c.upper()) for c in "abcfinpstuvwxyz"}}
_ETENDUES = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2E, 0x5B}
_SYNONYMES = {"control": "ctrl", "controle": "ctrl", "shift": "maj", "windows": "win", "up": "haut",
              "down": "bas", "left": "gauche", "right": "droite", "home": "debut", "end": "fin",
              "pageup": "pageprec", "pagedown": "pagesuiv", "del": "suppr", "delete": "suppr",
              "supprimer": "suppr", "tabulation": "tab", "-": "moins", "=": "plus"}
_SE_DEPLACER = set("haut bas gauche droite debut fin pageprec pagesuiv tab maj+tab ctrl+c "
                   "win+gauche win+droite win+haut".split())
RACCOURCIS_LIBRES = _SE_DEPLACER | set(
    "ctrl+a ctrl+x ctrl+z ctrl+y ctrl+f ctrl+n ctrl+t ctrl+b ctrl+i ctrl+u ctrl+tab ctrl+maj+tab "
    "ctrl+debut ctrl+fin ctrl+haut ctrl+bas maj+haut maj+bas maj+gauche maj+droite maj+debut maj+fin "
    "ctrl+maj+debut ctrl+maj+fin ctrl+plus ctrl+moins ctrl+0 alt+gauche alt+droite f5 f11".split())
# Enregistrer peut écraser son fichier, fermer peut perdre sa saisie,
# coller peut sortir un secret copié avant.
RACCOURCIS_ACCORD = {"ctrl+s", "ctrl+maj+s", "ctrl+w", "alt+f4", "ctrl+v", "ctrl+p", "suppr"}


def raccourci(texte):
    """« Ctrl + Shift+T » → « ctrl+maj+t » ; « » si ce n'est pas dans la liste."""
    brut = str(texte or "").strip().casefold().replace("é", "e").replace("ô", "o").replace(" ", "")
    if brut.endswith("++"):
        brut = brut[:-1] + "plus"
    mots = [_SYNONYMES.get(m, m) for m in brut.split("+")]
    avant = [m for m in ("ctrl", "alt", "maj", "win") if m in mots[:-1]]
    nom = "+".join([*avant, mots[-1]])
    if len(avant) != len(mots) - 1 or nom not in RACCOURCIS_LIBRES | RACCOURCIS_ACCORD:
        return ""
    return nom


def nom_raccourci(nom):
    return "+".join(m.capitalize() for m in nom.split("+"))


EXEMPLE = ('chaque mot est un élément séparé de la liste. Exemple : [sys.executable, PC, "souris", "demarrer", '
           '"Bloc-notes", "Écrire 20 lignes", "--nouvelle"]')


def categorie(mots):
    """B = sans question, C = carte d'accord. Lot 19-5 : prendre la
    souris dans une appli (demarrer), voir, cliquer, écrire sont libres ;
    seul « valider » (envoyer, supprimer, payer…) demande, à chaque fois.
    Les refus durs (banque, mot de passe, console…) restent dans
    demarrer/voir/cliquer, à l'action."""
    sous = mots[1].lower() if len(mots) > 1 else ""
    if sous == "demarrer":
        return "B"
    return "B" if sous in ACTIONS else "C" if sous in AVEC_ACCORD else None


def refus_appli(titre, processus):
    nom = str(processus or "").lower()
    nom = nom[:-4] if nom.endswith(".exe") else nom
    if nom in _PROCESSUS_REFUSES or _TITRES_REFUSES.search(str(titre or "")):
        return "je ne prends pas la souris dans une console ou un outil système"
    return ""


def raison_accord(element, dialogue=False):
    """Pourquoi ce clic veut un accord à part, « » s'il est libre."""
    nom = element.get("nom", "")
    if _FICHIER_LANCABLE.search(nom):
        return "ce fichier lancerait un programme"
    genre = element.get("genre")
    # Un long lien est un titre d'article (« Comment installer… »), pas un ordre.
    if genre not in ("champ", "onglet", "élément") and not (genre == "lien" and len(nom) > 40) \
            and _SENSIBLE.search(nom):
        return "ce bouton engage quelque chose"
    if dialogue and genre == "bouton" and _SENSIBLE_DIALOGUE.search(nom):
        return "ce bouton répond à une question"
    return ""


def rythme(texte):
    """Pause après chaque lettre : frappe d'un humain très rapide, jamais plus
    d'une minute environ. Le texte se voit s'écrire, même sur 50 lignes."""
    base = min(0.036, max(0.008, 42.0 / max(1, len(texte))))
    poids = {" ": 1.4, "\n": 5.0, ".": 4.0, "!": 4.0, "?": 4.0, ",": 2.2, ";": 2.2, ":": 2.2}
    return [base * poids.get(c, 1.0) * random.uniform(0.6, 1.4) for c in texte]


def trajet(depart, arrivee, cadence=120):
    """Points d'un geste de main : départ et arrivée doux, légère courbe."""
    (x0, y0), (x1, y1) = depart, arrivee
    dx, dy = x1 - x0, y1 - y0
    distance = math.hypot(dx, dy)
    if distance < 2:
        return [(x1, y1)], 0.0
    duree = min(0.85, 0.28 + distance / 2400)
    pas = max(8, int(duree * cadence))
    creux = min(38.0, distance * 0.07) * (1 if dx * dy >= 0 else -1)
    points = []
    for i in range(1, pas + 1):
        t = i / pas
        e = t * t * t * (10 - 15 * t + 6 * t * t)
        c = math.sin(math.pi * e) * creux
        points.append((round(x0 + dx * e - dy / distance * c), round(y0 + dy * e + dx / distance * c)))
    points[-1] = (x1, y1)
    return points, duree


# ── Lecture des éléments (UI Automation) ─────────────────────────────────────
_PS_TETE = r"""
Add-Type -Namespace SG -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[void][SG.U]::SetProcessDPIAware()
Add-Type -AssemblyName UIAutomationClient; Add-Type -AssemblyName UIAutomationTypes; Add-Type -AssemblyName WindowsBase
$AE = [Windows.Automation.AutomationElement]; $CT = [Windows.Automation.ControlType]
"""

_CORPS_VOIR = r"""
$types = $CT::Button, $CT::Hyperlink, $CT::Edit, $CT::CheckBox, $CT::RadioButton, $CT::ComboBox,
  $CT::MenuItem, $CT::TabItem, $CT::ListItem, $CT::TreeItem, $CT::SplitButton, $CT::DataItem, $CT::Document
$conds = New-Object System.Collections.Generic.List[Windows.Automation.Condition]
foreach ($t in $types) { $conds.Add([Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty, $t)) }
$cond = [Windows.Automation.OrCondition]::new($conds.ToArray())
$cr = New-Object Windows.Automation.CacheRequest
foreach ($p in $AE::NameProperty, $AE::ControlTypeProperty, $AE::BoundingRectangleProperty, $AE::IsEnabledProperty,
  $AE::IsOffscreenProperty, $AE::IsPasswordProperty) { $cr.Add($p) }
$cr.Add([Windows.Automation.ValuePattern]::Pattern)
$cr.Add([Windows.Automation.ValuePattern]::ValueProperty)
$mdp = $false; $out = @(); $adr = @(); $champs = 0
for ($essai = 0; $essai -lt 3; $essai++) {
  $out = @(); $adr = @(); $mdp = $false; $champs = 0
  foreach ($h in $env:PC_HWNDS.Split(',')) {
    try {
      $e = $AE::FromHandle([IntPtr][long]$h)
      $act = $cr.Activate()
      try { $tous = $e.FindAll([Windows.Automation.TreeScope]::Descendants, $cond) } finally { $act.Dispose() }
      foreach ($x in $tous) {
        $c = $x.Cached
        if ($c.IsPassword) { if (-not $c.IsOffscreen) { $mdp = $true }; continue }
        $t = $c.ControlType.ProgrammaticName.Replace('ControlType.', '')
        $v = ''
        if ($t -eq 'Edit' -or $t -eq 'Document') {
          $p = $null
          if ($x.TryGetCachedPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$p)) { $v = [string]$p.Cached.Value; $champs++ }
          if ($v) { $adr += $v.Substring(0, [Math]::Min(300, $v.Length)) }
        }
        $r = $c.BoundingRectangle
        if ($c.IsOffscreen -or -not $c.IsEnabled -or $r.IsEmpty -or $r.Width -lt 4 -or $r.Height -lt 4) { continue }
        $n = [string]$c.Name
        if (-not $n -and $t -ne 'Edit' -and $t -ne 'Document') { continue }
        $out += ,@($t, $n.Substring(0, [Math]::Min(90, $n.Length)), [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height)
        if ($out.Count -ge 600) { break }
      }
    } catch {}
  }
  if ($mdp -or $out.Count -ge 6) { break }
  Start-Sleep -Milliseconds 500
}
[PSCustomObject]@{ motDePasse=$mdp; champs=$champs; adresse=($adr -join "`n"); elements=$out } | ConvertTo-Json -Compress -Depth 4
"""

# Ce qui est VRAIMENT sous la souris, relu pendant le glissement.
_CORPS_SOUS = r"""
$x = $AE::FromPoint((New-Object Windows.Point([double]$env:PC_X, [double]$env:PC_Y)))
$w = [Windows.Automation.TreeWalker]::ControlViewWalker
$noms = @(); $mdp = $false
for ($i = 0; $i -lt 6 -and $null -ne $x; $i++) {
  if ($x.Current.IsPassword) { $mdp = $true }
  $noms += [string]$x.Current.Name; $x = $w.GetParent($x)
}
[PSCustomObject]@{ motDePasse=$mdp; noms=$noms } | ConvertTo-Json -Compress
"""

SCRIPT_VOIR, SCRIPT_SOUS = _PS_TETE + _CORPS_VOIR, _PS_TETE + _CORPS_SOUS


def script_vivant(tete=_PS_TETE, voir=_CORPS_VOIR, sous=_CORPS_SOUS):
    """Un seul PowerShell pour tous les gestes d'une commande : son démarrage
    (une seconde) n'est payé qu'une fois. Une ligne JSON reçue, une rendue."""
    return tete + "$voir = {" + voir + "}\n$sous = {" + sous + r"""}
[Console]::Out.WriteLine('pret')
while ($null -ne ($ligne = [Console]::In.ReadLine())) {
  $r = '{"erreur":true}'
  try {
    $q = $ligne | ConvertFrom-Json
    if ($q.hwnds) { $env:PC_HWNDS = $q.hwnds; $r = & $voir }
    else { $env:PC_X = $q.x; $env:PC_Y = $q.y; $r = & $sous }
  } catch {}
  [Console]::Out.WriteLine([string]$r)
}
"""


class Lecteur:
    """PowerShell gardé ouvert le temps d'une commande."""

    def __init__(self, commande, creation=0):
        self.verrou, self.lignes = threading.Lock(), queue.Queue()
        self.p = subprocess.Popen(commande, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                  errors="replace", bufsize=1, creationflags=creation)
        threading.Thread(target=self._lire, daemon=True).start()
        atexit.register(self.fermer)
        self.pret = False

    def _lire(self):
        for ligne in self.p.stdout:
            self.lignes.put(ligne.strip())
        self.lignes.put(None)

    def _suivante(self, delai):
        try:
            ligne = self.lignes.get(timeout=delai)
        except queue.Empty:
            ligne = None
        if ligne is None:
            self.fermer()  # une réponse en retard ne doit pas servir à la suivante
            raise Erreur("lecture de l'écran interrompue")
        return ligne

    def demander(self, question, delai=25):
        with self.verrou:
            if self.p.poll() is not None:
                raise Erreur("lecture de l'écran arrêtée")
            if not self.pret:
                if self._suivante(delai) != "pret":
                    raise Erreur("lecture de l'écran impossible")
                self.pret = True
            self.p.stdin.write(json.dumps(question) + "\n")
            self.p.stdin.flush()
            res = json.loads(self._suivante(delai))
        if not isinstance(res, dict) or res.get("erreur"):
            raise Erreur("lecture de l'écran impossible")
        return res

    def fermer(self):
        if self.p.poll() is None:
            self.p.kill()


# L'Explorateur cache souvent l'extension : le vrai chemin dit si c'est un programme.
SCRIPT_CHEMINS = r"""
$out = @()
foreach ($w in (New-Object -ComObject Shell.Application).Windows()) {
  try { if ([long]$w.HWND -eq [long]$env:PC_HWND) {
    foreach ($i in $w.Document.Folder.Items()) { if ($i.Name -eq $env:PC_NOM) { $out += [string]$i.Path + $(if ($i.IsFolder) { '|dossier' } else { '|fichier' }) } }
  } } catch {}
}
[PSCustomObject]@{ chemins=$out } | ConvertTo-Json -Compress
"""

_GENRES = {
    "Button": "bouton", "SplitButton": "bouton", "Hyperlink": "lien", "Edit": "champ", "Document": "champ",
    "CheckBox": "case", "RadioButton": "choix", "ComboBox": "liste", "MenuItem": "menu",
    "TabItem": "onglet", "ListItem": "élément", "TreeItem": "élément", "DataItem": "élément",
}


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_uint16), ("wScan", ctypes.c_uint16), ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("mouseData", ctypes.c_uint32),
                ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]


class _UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("u", _UNION)]


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]


class _DERNIERE(ctypes.Structure):
    _fields_ = [("taille", ctypes.c_uint32), ("quand", ctypes.c_uint32)]


_VK = {"echap": 0x1B, "entree": 0x0D}


class MainWindows:
    """Gestes bruts sous Windows. Le reste du module ne touche pas à ctypes."""

    def __init__(self, backend, prefixe=""):
        self.b, self.prefixe, self.lecteur = backend, prefixe, None
        u = self.u = backend.u
        wt = backend.wt
        # Mêmes coordonnées que l'écran réel, même à 125 % ou sur deux écrans.
        try:
            u.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except AttributeError:
            u.SetProcessDPIAware()
        u.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        u.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
        u.GetAsyncKeyState.argtypes = [ctypes.c_int]
        u.GetAsyncKeyState.restype = ctypes.c_short
        u.WindowFromPoint.argtypes = [_POINT]
        u.WindowFromPoint.restype = wt.HWND
        u.GetAncestor.argtypes = [wt.HWND, wt.UINT]
        u.GetAncestor.restype = wt.HWND
        for nom in ("IsWindow", "IsWindowVisible", "IsIconic", "BringWindowToTop", "SetForegroundWindow",
                    "GetLastActivePopup"):
            getattr(u, nom).argtypes = [wt.HWND]
        u.GetLastActivePopup.restype = u.GetForegroundWindow.restype = wt.HWND
        u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
        u.GetLastInputInfo.argtypes = [ctypes.POINTER(_DERNIERE)]
        backend.k.GetTickCount.restype = wt.DWORD
        u.SendInput.argtypes = [wt.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
        u.SendInput.restype = wt.UINT

    def position(self):
        p = _POINT()
        self.u.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def placer(self, x, y):
        self.u.SetCursorPos(int(x), int(y))

    def echap(self):
        return bool(self.u.GetAsyncKeyState(0x1B) & 0x8000)

    def inactif(self):
        """Secondes depuis la dernière frappe ou le dernier mouvement."""
        i = _DERNIERE(ctypes.sizeof(_DERNIERE), 0)
        self.u.GetLastInputInfo(ctypes.byref(i))
        return ((self.b.k.GetTickCount() - i.quand) & 0xFFFFFFFF) / 1000.0

    def pid(self, hwnd):
        v = self.b.wt.DWORD(0)
        self.u.GetWindowThreadProcessId(int(hwnd), ctypes.byref(v))
        return int(v.value)

    def cible(self, hwnd, pid):
        """La fenêtre où agir : sa boîte de dialogue si elle en a une. Si elle
        s'est fermée (écran de démarrage), l'autre fenêtre de la même appli."""
        hwnd = int(hwnd)
        if self.u.IsWindow(hwnd) and self.u.IsWindowVisible(hwnd):
            h = int(self.u.GetLastActivePopup(hwnd) or hwnd)
            if h != hwnd and not (self.u.IsWindowVisible(h) and self.b._titre(h)):
                h = hwnd
            return {"id": str(h), "titre": self.b._titre(h), "processus": self.b._processus(h),
                    "dialogue": h != hwnd}
        for f in self.b._fenetres_brutes():
            if self.pid(f["id"]) == pid:
                return dict(f, dialogue=False)
        return None

    def _est_a(self, h, hwnd):
        """h est cette fenêtre, un de ses menus ou un de ses dialogues. Une autre
        fenêtre de la même appli (deuxième Bloc-notes) ne l'est pas."""
        h, hwnd = int(self.u.GetAncestor(h, 2) or h), int(hwnd)
        return h == hwnd or int(self.u.GetAncestor(h, 3) or 0) == int(self.u.GetAncestor(hwnd, 3) or hwnd) \
            or (self.pid(h) == self.pid(hwnd) and not self.b._titre(h))

    def sous(self, x, y, hwnd):
        """(la fenêtre visible ici est la bonne, processus)."""
        h = self.u.WindowFromPoint(_POINT(int(x), int(y)))
        return (self._est_a(h, hwnd), self.b._processus(self.u.GetAncestor(h, 2) or h)) if h else (False, "")

    def devant(self, hwnd):
        h = self.u.GetForegroundWindow()
        return bool(h) and self._est_a(h, hwnd)

    def cadre(self, hwnd):
        r = self.b.wt.RECT()
        self.u.GetWindowRect(int(hwnd), ctypes.byref(r))
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    def activer(self, hwnd):
        """Remet la fenêtre devant. Windows le refuse à un programme sans saisie
        récente : on se rattache à la fenêtre de devant, puis un Alt vide."""
        hwnd = int(hwnd)
        if self.u.IsIconic(hwnd):
            self.u.ShowWindow(hwnd, 9)
        for essai in range(3):
            if self.devant(hwnd):
                return True
            fil = self.u.GetWindowThreadProcessId(self.u.GetForegroundWindow() or hwnd, None)
            moi = self.b.k.GetCurrentThreadId()
            if essai:
                self._envoyer([(1, 0x12, 0, 0), (1, 0x12, 0, 2)])
            self.u.AttachThreadInput(moi, fil, True)
            self.u.BringWindowToTop(hwnd)
            self.u.SetForegroundWindow(hwnd)
            self.u.AttachThreadInput(moi, fil, False)
            time.sleep(0.15)
        return self.devant(hwnd)

    def _envoyer(self, touches):
        lot = (_INPUT * len(touches))()
        for i, (genre, a, b, drapeaux) in enumerate(touches):
            lot[i].type = genre
            if genre == 1:
                lot[i].u.ki = _KEYBDINPUT(a, b, drapeaux, 0, 0)
            else:
                lot[i].u.mi = _MOUSEINPUT(0, 0, a & 0xFFFFFFFF, drapeaux, 0, 0)
        if self.u.SendInput(len(touches), lot, ctypes.sizeof(_INPUT)) != len(touches):
            raise Erreur("Windows a refusé le geste (appli lancée en administrateur ?)")

    def bouton(self, droit=False):
        bas, haut = (0x0008, 0x0010) if droit else (0x0002, 0x0004)
        self._envoyer([(0, 0, 0, bas)])
        time.sleep(0.05)
        self._envoyer([(0, 0, 0, haut)])

    def tenir(self, appuye):
        self._envoyer([(0, 0, 0, 0x0002 if appuye else 0x0004)])

    def fin_du_texte(self):  # Ctrl+Fin : on écrit à la suite, jamais au milieu
        self._envoyer([(1, 0x11, 0, 0), (1, 0x23, 0, 1), (1, 0x23, 0, 3), (1, 0x11, 0, 2)])

    def molette(self, crans):
        self._envoyer([(0, 120 * crans, 0, 0x0800)])

    def touche(self, nom):
        self._envoyer([(1, _VK[nom], 0, 0), (1, _VK[nom], 0, 2)])

    def raccourci(self, nom):
        *avant, touche = nom.split("+")
        codes = [_MODIFICATEURS[m] for m in avant] + [_TOUCHES[touche]]
        def geste(k, haut):
            return (1, k, 0, (1 if k in _ETENDUES else 0) | (2 if haut else 0))
        self._envoyer([geste(k, False) for k in codes] + [geste(k, True) for k in reversed(codes)])

    def tout_selectionner(self):
        self._envoyer([(1, 0x11, 0, 0), (1, 0x41, 0, 0), (1, 0x41, 0, 2), (1, 0x11, 0, 2)])

    def caractere(self, c, editeur=False):
        if c == "\n" and editeur:
            return self.touche("entree")
        if c == "\n":  # Maj+Entrée : à la ligne, sans envoyer un message
            self._envoyer([(1, 0x10, 0, 0), (1, 0x0D, 0, 0), (1, 0x0D, 0, 2), (1, 0x10, 0, 2)])
            return
        brut = c.encode("utf-16-le")
        codes = [int.from_bytes(brut[i:i + 2], "little") for i in range(0, len(brut), 2)]
        self._envoyer([(1, 0, k, 4) for k in codes] + [(1, 0, k, 6) for k in codes])

    def preparer(self):
        """Lancé tôt : prêt quand on en a besoin."""
        if self.lecteur is None:
            try:
                self.lecteur = Lecteur(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command",
                     self.prefixe + script_vivant()], 0x08000000)
            except OSError:
                self.lecteur = False

    def _demander(self, question, delai):
        """None : PowerShell gardé ouvert indisponible, l'appelant en lance un."""
        self.preparer()
        if not self.lecteur:
            return None
        try:
            return self.lecteur.demander(question, delai)
        except (Erreur, OSError, ValueError):
            self.lecteur = False
            return None

    def lire(self, hwnds):
        res = self._demander({"hwnds": ",".join(map(str, hwnds))}, 25)
        return res if res is not None else self.b._powershell(SCRIPT_VOIR, {"PC_HWNDS": ",".join(map(str, hwnds))}, timeout=30)

    def chemins(self, hwnd, nom):
        res = self.b._powershell(SCRIPT_CHEMINS, {"PC_HWND": int(hwnd), "PC_NOM": nom}, timeout=15)
        lus = res.get("chemins") if isinstance(res, dict) else None
        return [lus] if isinstance(lus, str) else lus or []

    def relire(self, x, y):
        res = self._demander({"x": str(int(x)), "y": str(int(y))}, 8)
        return res if res is not None else self.b._powershell(SCRIPT_SOUS, {"PC_X": int(x), "PC_Y": int(y)}, timeout=10)


class Souris:
    def __init__(self, backend, noyau, main=None):
        self.b, self.n = backend, noyau
        self.m = main or MainWindows(backend, noyau.PREFIXE_PS)
        dossier = noyau.dossier_pc()
        self.f_etat = os.path.join(dossier, "souris.json")
        self.f_ordre = os.path.join(dossier, "souris-ordre.json")
        self.f_vue = os.path.join(dossier, "souris-vue.json")
        self.s = _etat(noyau)

    # ── état partagé avec la petite fenêtre ──
    def _noter(self, **champs):
        self.s.update(champs)
        self.n._ecrire_atomique(self.f_etat, self.s)

    def dire(self, texte, cible=None):
        self._noter(etape=texte[:200], cible=cible)

    def _fermer(self, texte, **champs):
        self._noter(actif=False, etape=texte[:400], cible=None, **champs)

    def _ordre(self):
        o = self.n._lire_json(self.f_ordre, {}) or {}
        return o if o.get("prise") == self.s.get("prise") else {}

    def _exiger_prise(self):
        a = (self.s.get("accords") or {}).get(self.s.get("proc")) or {}
        if self._ordre().get("stop"):
            self._reprise()
        if a.get("jusqua", 0) < time.time():
            raise Erreur("souris non prise : « souris demarrer <appli> <but> »")
        a["jusqua"] = min(time.time() + DUREE_ACCORD, a["depuis"] + MAX_ACCORD)
        self.s.update(actif=True, fin=a["jusqua"])

    # ── travailler à deux ──
    def _ecouter(self):
        o = self._ordre()
        if o.get("stop") or self.m.echap():
            self._reprise()
        message, numero = str(o.get("message") or "").strip(), int(o.get("numero") or 0)
        if message and numero > int(self.s.get("lu") or 0):
            self._noter(lu=numero, etape="J'ai lu ton message")
            raise _Message(self.n._masquer(message)[:2000])
        return bool(o.get("pause"))

    def _ceder(self, calme=0.25):
        """Il se sert du PC : on attend qu'il ait fini, puis on continue."""
        debut, etape = time.time(), self.s.get("etape", "")
        while True:
            pause = self._ecouter() and time.time() - debut < PAUSE_MAX
            if not pause and self.m.inactif() >= calme:
                break
            if time.time() - debut > ATTENTE_MAX:
                raise Erreur("l'utilisateur travaille sur le PC : dis-lui de t'écrire « continue » quand il veut")
            if time.time() - debut > 0.8 and self.s.get("etape") != "Je t'attends, puis je continue":
                self.dire("Je t'attends, puis je continue")
            time.sleep(0.1)
        if self.s.get("etape") != etape:
            self.dire(etape)

    def _reprise(self):
        self._fermer("Je te rends la souris", accords={}, arrete=True)
        raise SourisReprise("l'utilisateur a arrêté la souris : ne la reprends pas, demande-lui la suite")

    def _devant(self):
        """La fenêtre est devant et reçoit le clavier. Vrai s'il a fallu l'y
        remettre après l'utilisateur."""
        if self.m.devant(self.fen["id"]):
            return False
        for _ in range(4):
            self._ceder(CALME)
            if self.m.activer(self.fen["id"]):
                return True
        raise Erreur("je n'arrive pas à remettre la fenêtre devant")

    # ── fenêtre ──
    def _verifier_fenetre(self):
        f = self.m.cible(self.s["hwnd"], self.s["pid"])
        if not f:
            self._fermer("La fenêtre est fermée")
            raise Erreur("la fenêtre est fermée")
        refus = self.n.fenetre_interdite(f["titre"], f["processus"]) or refus_appli(f["titre"], f["processus"])
        if refus:
            self._fermer("Je m'arrête ici : page protégée")
            raise Erreur(refus)
        if not f["dialogue"]:
            self.s["hwnd"] = f["id"]
        self.fen = f
        return f

    def _navigateur(self):
        return self.n._nom_processus(self.fen["processus"]) in self.n.NAVIGATEURS

    def _lire(self):
        self._verifier_fenetre()
        res = self.m.lire([self.fen["id"]])
        if not isinstance(res, dict):
            raise Erreur("lecture des boutons impossible dans cette appli")
        navigateur = self._navigateur()
        if navigateur and not res.get("champs"):
            raise Erreur("adresse de la page illisible : refais « souris voir »")
        if navigateur and self.n._domaine_interdit(res.get("adresse")):
            self._fermer("Je m'arrête ici : page protégée")
            raise Erreur("page interdite (site bancaire ou paiement)")
        if res.get("motDePasse"):
            self.dire("À toi : tape ton mot de passe, puis dis-moi de continuer")
            raise Erreur("champ mot de passe : demande à l'utilisateur de le remplir, puis reprends")
        vus, elements = set(), []
        for brut in res.get("elements") or []:
            if not isinstance(brut, list) or len(brut) != 6:
                continue
            t, nom, x, y, l, h = brut
            nom = " ".join(str(nom or "").split())
            if (nom, x, y) in vus:
                continue
            vus.add((nom, x, y))
            if t == "Document" and navigateur:
                continue  # la page elle-même, pas un champ
            e = {"n": len(elements) + 1, "genre": _GENRES.get(t, "élément"), "nom": nom,
                 "r": [int(x), int(y), int(l), int(h)]}
            if not navigateur and (t == "Document" or t == "Edit" and h > 200):
                e["editeur"] = True  # Bloc-notes, Word : Entrée va à la ligne
            elements.append(e)
        self.n._ecrire_atomique(self.f_vue, {"prise": self.s["prise"], "elements": elements})
        return elements

    def _montrer(self, elements, cherche=""):
        c = cherche.casefold()
        choix = [e for e in elements if c in e["nom"].casefold()] if c else elements
        lignes = [f'{e["n"]} {e["genre"]} : {self.n._masquer(e["nom"]) or "(sans nom)"}'
                  + (" [accord : souris valider]" if raison_accord(e, self.fen["dialogue"]) else "") for e in choix[:MAX_ELEMENTS]]
        out = {"elements": lignes}
        if len(choix) > MAX_ELEMENTS:
            out["autres"] = len(choix) - MAX_ELEMENTS
        return out

    def _elements(self):
        vue = self.n._lire_json(self.f_vue, {}) or {}
        elements = vue.get("elements") if vue.get("prise") == self.s.get("prise") else None
        if not elements:
            raise Erreur("fais d'abord « souris voir »")
        return elements

    def _trouver(self, cible, exact=False):
        elements = self._elements()
        if cible.isdigit() and not exact:
            e = next((e for e in elements if e["n"] == int(cible)), None)
            if e:
                return e
        c = cible.casefold().strip()
        trouves = [e for e in elements if e["nom"].casefold() == c]
        if not trouves and not exact:
            trouves = [e for e in elements if c and c in e["nom"].casefold()]
        if not trouves:
            raise Erreur("élément introuvable : refais « souris voir »")
        if len(trouves) > 1 and not exact:
            raise Erreur("plusieurs éléments : donne le numéro (" +
                         ", ".join(str(e["n"]) for e in trouves[:8]) + ")")
        if len(trouves) > 1:
            raise Erreur("plusieurs boutons portent ce nom : laisse l'utilisateur cliquer")
        return trouves[0]

    # ── gestes ──
    def _aller(self, x, y):
        """Faux si l'utilisateur a bougé la souris en route."""
        points, duree = trajet(self.m.position(), (x, y))
        debut = time.perf_counter()
        for i, (px, py) in enumerate(points):
            self.m.placer(px, py)
            attente = debut + duree * (i + 1) / len(points) - time.perf_counter()
            if attente > 0:
                time.sleep(attente)
            ici = self.m.position()
            if math.hypot(ici[0] - px, ici[1] - py) > 14:
                return False
            if self.m.echap():
                self._reprise()
        return True

    def _degager(self, px, py):
        """Le point appartient à la fenêtre, rien devant."""
        for essai in range(4):
            for _ in range(12):  # la petite fenêtre se pousse si elle couvre la cible
                bon, proc = self.m.sous(px, py, self.fen["id"])
                if bon or "marexgen" not in proc.lower():
                    break
                time.sleep(0.1)
            if bon:
                return
            if essai:
                self._ceder(CALME)
            self.m.activer(self.fen["id"])
        raise Erreur("une autre fenêtre reste devant : demande à l'utilisateur de la pousser")

    def _pointer(self, e):
        """Va sur l'élément et prouve qu'il est là avant tout clic. S'il a bougé
        ou si l'utilisateur a pris la souris, on recommence."""
        for _ in range(5):
            x, y, l, h = e["r"]
            px, py = x + min(l // 2, 260), y + h // 2
            self._degager(px, py)
            lu = {}

            def relire():
                try:
                    lu.update(self.m.relire(px, py) or {})
                except Exception:
                    pass
            fil = threading.Thread(target=relire, daemon=True)
            fil.start()
            arrive = self._aller(px, py)
            fil.join(10)
            self._ecouter()
            if not arrive:
                self._ceder(CALME)
                continue
            if lu.get("motDePasse"):
                raise Erreur("champ mot de passe : c'est à l'utilisateur de le remplir")
            noms = lu.get("noms") or []
            noms = [noms] if isinstance(noms, str) else noms
            if noms and (not e["nom"] or any(" ".join(str(n).split())[:90] == e["nom"] for n in noms)) \
                    and self.m.sous(px, py, self.fen["id"])[0]:
                return
            # L'écran a changé : le même élément, à sa nouvelle place.
            pareils = [n for n in self._lire() if (n["nom"], n["genre"]) == (e["nom"], e["genre"])]
            if len(pareils) != 1:
                break
            e = pareils[0]
        raise Erreur("l'élément n'est plus là : refais « souris voir »")

    def _apres(self, attente=0.45):
        """Nouvelle vue dans la même réponse : un aller-retour de moins."""
        time.sleep(attente)
        return self._montrer(self._lire())

    def _cliquer(self, e, double=False, droit=False):
        x, y, l, h = e["r"]
        self.dire(f'Je clique sur « {e["nom"] or "le champ"} »', [x + min(l // 2, 260), y + h // 2])
        self._pointer(e)
        self._noter(champ=e["genre"] in ("champ", "liste") and not droit, editeur=bool(e.get("editeur")),
                    entree_libre=bool(e.get("editeur")))
        self.m.bouton(droit)
        if double:
            time.sleep(0.06)
            self.m.bouton()

    def _verifier_fichier(self, hwnd, nom):
        chemins = self.m.chemins(hwnd, nom)
        if not chemins or any(c.endswith("|fichier") and _FICHIER_LANCABLE.search(c.rsplit("|", 1)[0])
                              for c in chemins):
            raise Erreur(f'ce fichier peut lancer un programme : « souris valider "{nom}" --double »')

    def _taper(self, texte):
        """Lettre par lettre. Interrompu, il reprend à la lettre près ; ce qui
        reste est noté pour que SAM sache où il en était."""
        titre, editeur, k = self.fen["titre"], self.s.get("editeur"), 0
        try:
            for k, (c, pause) in enumerate(zip(texte, rythme(texte))):
                if self.m.echap() or (k % 6 == 0 and self._ecouter()):
                    self._ceder(CALME)
                if self._devant():
                    if self._navigateur() and self._verifier_fenetre()["titre"] != titre:
                        raise Erreur("la page a changé pendant la frappe")
                    if editeur:
                        self.m.fin_du_texte()
                self.m.caractere(c, editeur)
                time.sleep(pause)
        except (Erreur, _Message):
            self._noter(coupe={"deja": texte[:k][-80:], "reste": texte[k:]})
            raise
        self.s.pop("coupe", None)

    def _ouvrir(self, nom, nouvelle):
        """La fenêtre voulue ; l'appli est lancée si elle n'est pas ouverte."""
        avant = {f["id"] for f in self.b._fenetres_brutes()}
        if not nouvelle:
            try:
                return self.b.fenetre_cible(nom)
            except self.n.ChoixFenetres:
                raise
            except Erreur:
                pass
        bloc_notes = self.n.est_bloc_notes(nom)
        lance = self.b.lancer(nom)
        if lance.get("choix"):
            raise Erreur("plusieurs applis : " + ", ".join(lance["choix"]))
        fin = time.time() + 12
        while time.time() < fin:
            time.sleep(0.3)
            neuves = [f for f in self.b._fenetres_brutes()
                      if f["id"] not in avant and "marexgen" not in f["processus"].lower()]
            if bloc_notes:
                # Windows 11 peut ouvrir un onglet vide dans la même fenêtre.
                neuves = [f for f in self.b._fenetres_brutes()
                          if self.n._nom_processus(f["processus"]) == "notepad"
                          and (f["id"] not in avant or _SANS_TITRE.match(f["titre"]))]
            if neuves:
                return neuves[0]
        if nouvelle or bloc_notes:
            # Une fenêtre déjà ouverte contient un fichier de l'utilisateur.
            raise Erreur("aucune fenêtre neuve ne s'est ouverte : n'écris nulle part. "
                         "Demande-lui s'il veut utiliser une fenêtre déjà ouverte")
        return self.b.fenetre_cible(nom)

    # ── commandes ──
    def demarrer(self, args):
        suite = None
        if "--suite" in args:           # tout en un : un appel au modèle de moins
            i = args.index("--suite")
            if i + 1 >= len(args):
                raise Erreur("--suite attend la liste de gestes en JSON")
            suite, args = args[i + 1], args[:i] + args[i + 2:]
            self._lire_suite([suite])   # mal écrite : refusée avant d'ouvrir l'appli
        nouvelle = "--nouvelle" in args
        args = [a for a in args if a != "--nouvelle"]
        if len(args) != 2:
            raise Erreur("souris demarrer <appli|id> <but> [--nouvelle] [--suite JSON] ; " + EXEMPLE)
        nom, but = self.n._valider_nom(args[0], "fenêtre"), self.n._valider_texte(args[1], 200)
        if self._ordre().get("stop") or self.s.get("arrete"):   # levé par nouveau_tour
            raise SourisReprise("l'utilisateur a arrêté la souris : ne la reprends pas, demande-lui la suite")
        self.m.preparer()
        maintenant = time.time()
        accords = {p: a for p, a in (self.s.get("accords") or {}).items() if a.get("jusqua", 0) > maintenant}
        connue = _appli_accordee(self.s, nom)
        try:
            f = self._ouvrir(nom, nouvelle)
            fenetres = [f]
        except self.n.ChoixFenetres as c:
            f, fenetres = None, c.choix
        processus = {_alias(x["processus"]) for x in fenetres}
        # Nom déjà accordé = aucune question posée : la fenêtre doit être de l'appli
        # accordée. Nom nouveau = l'utilisateur vient de dire oui à cette demande.
        if connue and processus != {connue}:
            raise Erreur("ce nom désigne aussi une autre appli : donne le titre exact de la fenêtre")
        if f:
            refus = self.b.fenetre_est_interdite(f) or refus_appli(f["titre"], f["processus"])
            if refus:
                raise Erreur(refus)
        if len(processus) == 1:
            p = next(iter(processus))
            a = accords.setdefault(p, {"depuis": maintenant, "noms": []})
            if not connue:
                a["depuis"] = maintenant
            a["jusqua"] = min(maintenant + DUREE_ACCORD, a["depuis"] + MAX_ACCORD)
            a["noms"] = sorted({*a["noms"], _alias(nom), p, *(str(x["id"]) for x in fenetres)})[-60:]
        if not f:
            self.s["accords"] = accords
            self._noter()
            return {"choix": fenetres[:8], "consigne": "souris demarrer ID BUT, ou --nouvelle pour une fenêtre neuve"}
        coupe = self.s.get("coupe") if self.s.get("proc") == _alias(f["processus"]) else None
        self.s = {"prise": secrets.token_hex(8), "actif": True, "hwnd": f["id"], "pid": self.m.pid(f["id"]),
                  "proc": _alias(f["processus"]), "accords": accords, "but": but, "fenetre": f["titre"][:80],
                  "fin": accords[_alias(f["processus"])]["jusqua"], "lu": 0, "cible": None}
        self.dire(but)
        self._verifier_fenetre()
        self.m.activer(f["id"])
        elements = self._lire()
        vue = dict(self._montrer(elements), fenetre=f["titre"][:80])
        if any(e.get("editeur") for e in elements):
            vue["ensuite"] = 'souris suite [["ecrire","ligne 1\\nligne 2\\n…"],["finir","C\'est écrit"]]'
        if coupe:
            vue["interrompu"] = dict(coupe, reste=coupe["reste"][:1500])
        if suite and not coupe:
            for _ in range(8):          # appli à peine ouverte : son champ arrive
                if any(e["genre"] == "champ" for e in elements):
                    break
                time.sleep(0.4)
                elements = self._lire()
            return dict(self._suite([suite]), fenetre=vue["fenetre"])
        self.dire("Je prépare la suite")
        return vue

    def executer(self, args):
        try:
            return self._executer(args)
        except _Message as m:
            res = {"fait": False, "message_utilisateur": str(m),
                   "consigne": "il vient d'écrire ça : adapte-toi, puis continue ou finis"}
            if self.s.get("coupe"):
                res["interrompu"] = dict(self.s["coupe"], reste=self.s["coupe"]["reste"][:1500])
            return res

    def _executer(self, args):
        sous, reste = args[0].lower(), args[1:]
        if sous == "demarrer":
            return self.demarrer(reste)
        self._exiger_prise()
        if sous == "finir":
            self._fermer(" ".join(reste).strip() or "C'est fini")
            return {"fini": True}
        self.m.preparer()
        if sous == "suite":
            return self._suite(reste)
        self._ceder()
        self._verifier_fenetre()
        if sous == "voir":
            if reste and (len(reste) != 2 or reste[0] != "--cherche"):
                raise Erreur("souris voir [--cherche MOT]")
            self.dire("Je regarde l'écran")
            return self._montrer(self._lire(), reste[1] if reste else "")
        if sous == "cliquer":
            options = {a for a in reste if a in ("--double", "--droit")}
            noms = [a for a in reste if a not in options]
            if len(noms) != 1 or len(options) > 1:
                raise Erreur("souris cliquer <n|nom> [--double|--droit]")
            e = self._trouver(noms[0])
            raison = raison_accord(e, self.fen["dialogue"])
            if raison and "--droit" not in options:
                raise Erreur(f'{raison} : utilise « souris valider "{e["nom"]}" »')
            if "--double" in options and self.n._nom_processus(self.fen["processus"]) == "explorer":
                self._verifier_fichier(self.fen["id"], e["nom"])
            self._cliquer(e, "--double" in options, "--droit" in options)
            return self._apres()
        if sous == "valider":
            noms = [a for a in reste if a != "--double"]
            if len(noms) != 1:
                raise Erreur("souris valider <nom exact|Entrée> [--double]")
            if raccourci(noms[0]):
                return self._raccourci(raccourci(noms[0]), accord=True)
            if noms[0].casefold() in ("entrée", "entree", "enter"):
                self._devant()
                self.dire("J'appuie sur Entrée")
                self.m.touche("entree")
            else:
                self._cliquer(self._trouver(noms[0], exact=True), "--double" in reste)
            return self._apres(0.8)
        if sous == "ecrire":
            return self._ecrire(reste)
        if sous == "glisser":
            return self._glisser(reste)
        if sous == "defiler":
            if len(reste) != 1 or reste[0] not in ("haut", "bas"):
                raise Erreur("souris defiler haut|bas")
            self.dire("Je fais défiler la page")
            self._devant()
            if not self.m.sous(*self.m.position(), self.fen["id"])[0]:
                x, y, l, h = self.m.cadre(self.fen["id"])
                self._aller(x + l // 2, y + h // 2)
            for _ in range(6):
                self.m.molette(1 if reste[0] == "haut" else -1)
                time.sleep(0.05)
            return self._apres(0.3)
        if sous == "touche":
            if len(reste) != 1 or reste[0] not in _VK:
                raise Erreur("souris touche echap|entree")
            if reste[0] == "entree" and not self.s.get("entree_libre"):
                raise Erreur("ici Entrée peut envoyer : « souris valider Entrée »")
            self._devant()
            self.m.touche(reste[0])
            return self._apres()
        if sous == "raccourci":
            nom = raccourci(reste[0]) if len(reste) == 1 else ""
            if not nom:
                raise Erreur("raccourci non prévu. Libres : " + ", ".join(sorted(RACCOURCIS_LIBRES))
                             + ". Changer d'appli ou en ouvrir une : souris demarrer")
            return self._raccourci(nom)
        raise Erreur("commande souris inconnue")

    def _raccourci(self, nom, accord=False):
        if self.n._nom_processus(self.fen["processus"]) == "explorer" and nom not in _SE_DEPLACER:
            raise Erreur("dans l'Explorateur, ce raccourci agirait sur des fichiers : passe par le code")
        # Son propre texte neuf : Ctrl+S ouvre « Enregistrer sous », rien n'est écrasé.
        neuf = nom == "ctrl+s" and _SANS_TITRE.match(self.fen["titre"])
        copie = nom == "ctrl+v" and self.s.get("copie")
        if nom in RACCOURCIS_ACCORD and not (accord or neuf or copie):
            raise Erreur(f"ce raccourci engage quelque chose : « souris valider {nom_raccourci(nom)} »")
        self.dire(f"J'appuie sur {nom_raccourci(nom)}")
        self._devant()
        self.m.raccourci(nom)
        if nom in ("ctrl+c", "ctrl+x"):
            self._noter(copie=True)
        elif nom in ("tab", "maj+tab", "ctrl+t", "ctrl+n", "ctrl+f", "ctrl+tab", "ctrl+maj+tab"):
            # Le curseur est ailleurs : Entrée et la saisie se décident à nouveau.
            self._noter(champ=False, editeur=False, entree_libre=False)
        return self._apres()

    def _lire_suite(self, reste):
        try:
            gestes = json.loads(reste[0]) if len(reste) == 1 else None
        except ValueError:
            gestes = None
        if not isinstance(gestes, list) or not 1 <= len(gestes) <= MAX_SUITE or not all(
                isinstance(g, list) and g and all(isinstance(m, str) for m in g)
                and g[0] in ACTIONS and g[0] != "suite" for g in gestes):
            raise Erreur('souris suite [["cliquer","Fichier"],["finir","C\'est fait"]] (12 gestes au plus)')
        return gestes

    def _suite(self, reste):
        """Gestes connus d'avance : SAM n'a pas à réfléchir entre deux."""
        gestes, res = self._lire_suite(reste), {}
        for i, geste in enumerate(gestes, 1):
            try:
                res = self._executer(geste)
            except SourisReprise:
                raise
            except Erreur as e:
                raise Erreur(f"geste {i} ({geste[0]}) : {e}")
        return dict(res, gestes_faits=len(gestes))

    def _glisser(self, reste):
        try:
            cible, a, b = reste
            points = [tuple(float(v) for v in p.split(",")) for p in (a, b)]
            assert all(len(p) == 2 and 0 <= v <= 100 for p in points for v in p)
        except (ValueError, AssertionError):
            raise Erreur("souris glisser <n|nom|fenetre> X1,Y1 X2,Y2 (de 0 à 100)")
        if self.n._nom_processus(self.fen["processus"]) == "explorer":
            raise Erreur("glisser déplacerait des fichiers : refusé dans l'Explorateur")
        if cible == "fenetre":
            x, y, l, h = self.m.cadre(self.fen["id"])
        else:
            x, y, l, h = self._trouver(cible)["r"]
        (x0, y0), (x1, y1) = [(round(x + l * px / 100), round(y + h * py / 100)) for px, py in points]
        self.dire("Je sélectionne", [x0, y0])
        for _ in range(4):
            self._degager(x0, y0)
            if not self._aller(x0, y0):
                self._ceder(CALME)
                continue
            self.m.tenir(True)
            try:
                time.sleep(0.12)
                arrive = self._aller(x1, y1)
                time.sleep(0.1)
            finally:
                self.m.tenir(False)  # jamais un bouton laissé enfoncé
            if arrive:
                return self._apres(0.3)
            self._ceder(CALME)
        raise Erreur("la souris bouge sans arrêt : demande à l'utilisateur de la lâcher")

    def _ecrire(self, reste):
        texte, dans, entree, i = None, None, False, 0
        while i < len(reste):
            if reste[i] == "--dans" and i + 1 < len(reste):
                dans, i = reste[i + 1], i + 2
            elif reste[i] == "--entree":
                entree, i = True, i + 1
            elif texte is None:
                texte, i = reste[i], i + 1
            else:
                raise Erreur("souris ecrire <texte> [--dans <n|nom>] [--entree]")
        texte = self.n._valider_texte(texte or "", MAX_SAISIE).replace("\r\n", "\n").replace("\r", "\n")
        if any(ord(c) < 32 and c != "\n" for c in texte):
            raise Erreur("caractère invisible refusé")
        if dans is None and not self.s.get("champ"):
            # Un seul endroit où écrire (Bloc-notes, Word) : inutile de demander.
            champs = [e for e in self._elements() if e["genre"] == "champ"]
            champs = [e for e in champs if e.get("editeur")] or champs
            if len(champs) != 1:
                raise Erreur("dis où écrire : --dans <n|nom>")
            dans = str(champs[0]["n"])
        if dans is not None:
            e = self._trouver(dans)
            if e["genre"] not in ("champ", "liste"):
                raise Erreur("ce n'est pas un champ où écrire")
            libre = bool(_RECHERCHE.search(e["nom"])) and not e.get("editeur")
            if self.n._nom_processus(self.fen["processus"]) == "explorer" \
                    and re.search(r"adress|address", e["nom"], re.I):
                raise Erreur("la barre d'adresse de l'Explorateur peut lancer un programme : ouvre le dossier autrement")
            if entree and not libre and not e.get("editeur"):
                raise Erreur("ici Entrée peut envoyer : écris sans --entree, puis « souris valider Entrée »")
            self._cliquer(e)
            if libre:
                self._noter(entree_libre=True)
            time.sleep(0.12)
            if libre:
                self.m.tout_selectionner()
            else:
                self.m.fin_du_texte()
        elif entree and not self.s.get("entree_libre"):
            raise Erreur("ici Entrée peut envoyer : écris sans --entree, puis « souris valider Entrée »")
        self.dire("J'écris le texte")
        self._taper(texte)
        if entree:
            self._devant()
            self.m.touche("entree")
        return self._apres(0.9 if entree else 0.2)


def executer(args, backend, noyau, main=None):
    if not args:
        raise Erreur("commande souris manquante")
    if main is None and os.name != "nt":
        raise Erreur("souris disponible sous Windows seulement")
    return Souris(backend, noyau, main).executer(args)
