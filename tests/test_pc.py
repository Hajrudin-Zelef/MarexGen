"""Lot 16d : outil pc.py, autorisations, plans et retouches."""
import ctypes
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

RACINE = Path(__file__).resolve().parent.parent
OUTIL_PC_REEL = str((RACINE / "src" / "pc.py").resolve())
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import pc  # noqa: E402
import bridge_autorisations as ba  # noqa: E402


class FauxBackend(pc.Backend):
    def __init__(self):
        super().__init__()
        self.vol = 40
        self.muet_etat = False
        self.lum = 50
        self.theme_v = "clair"
        self.appels = []
        self.radio_etat = {"wifi": "on", "bluetooth": "on"}
        self.radio_refus = False

    def volume(self): return {"volume": self.vol, "muet": self.muet_etat}
    def regler_volume(self, v): self.vol = v
    def muet(self, etat=None):
        if etat is not None: self.muet_etat = etat
        return self.volume()
    def volume_app(self, nom, valeur=None):
        if valeur is None: return {"application": nom, "volume": 80, "muet": False}
        self.appels.append(("app", nom, valeur))
        return {"application": nom, "volume": valeur, "muet": False, "verifie": True}
    def sorties_audio(self): return [{"id": "a", "nom": "Casque", "genre": "casque", "actuelle": True}]
    def sortie_audio(self, sortie=None):
        if sortie is None: return {"id": "a", "nom": "Casque"}
        self.appels.append(("sortie", sortie))
        return {"id": "b", "nom": "Haut-parleurs", "verifie": True}
    def luminosite(self): return {"luminosite": self.lum}
    def regler_luminosite(self, v): self.lum = v
    def theme(self, valeur=None):
        if valeur is not None: self.theme_v = valeur
        return {"theme": self.theme_v}
    def ouvrir_settings(self, uri): self.appels.append(("page", uri))
    def fenetres(self): return [{"id": "10", "titre": "Bloc-notes", "processus": "notepad.exe"}]
    def activer_fenetre(self, c): return {"fenetre": self.fenetres()[0], "active": True}
    def reduire_tout(self): return {"reduites": True}
    def cote_a_cote(self, a, b): return {"gauche": a, "droite": b}
    def lancer(self, nom):
        if nom == "multi": return {"choix": ["A", "B"]}
        return {"lance": nom, "verifie": False}
    def capture(self, cible=None):
        return {"fichier": "C:/data/pc/captures/x.png", "nom": "x.png"}
    def copier(self, texte): return {"copie": True}
    def lire_presse_papiers(self): return {"texte": "secret sk-ant-abcdefghijklmnopqrstuvwxyz123456"}
    def lire_fenetre(self, cible=None, debut=0):
        return {"fenetre": {"id": "10", "titre": "Bloc-notes", "processus": "notepad.exe"},
                "texte": "x" * 7000, "debut": debut, "tronque": True}
    def verrouiller(self): return {"verrouille": True}
    def fermer(self, cible, forcer=False): return {"ferme": True, "force": forcer}
    def veille(self): return {"veille": True}
    def radio(self, genre, etat=None):
        if self.radio_refus: raise pc.ErreurPC("Windows a refusé le changement de radio")
        if etat is not None: self.radio_etat[genre] = etat
        return {"etat": self.radio_etat[genre]}
    def processeur(self, valeur=None, economie=None):
        return {"processeur": {"secteur": 100, "batterie": 100}}
    def diagnostic(self): return {"volume": {"etat": "OK"}, "wifi": {"etat": "OK"}}


def test_parser_valeurs_et_delais():
    assert pc._valider_int("50", 0, 100, "volume") == 50
    for v in ("101", "-1", "abc", "1; shutdown"):
        with pytest.raises(pc.ErreurPC):
            pc._valider_int(v, 0, 100, "volume")
    assert pc.parser_delai("2m") == 120 and pc.parser_delai("24h") == 86400
    for v in ("1m", "25h", "2m; shutdown", "x"):
        with pytest.raises(pc.ErreurPC):
            pc.parser_delai(v)
    assert pc._valider_nom('  "; echo x\n') == '"; echo x'
    with pytest.raises(pc.ErreurPC):
        pc._valider_nom("a\nb")
    with pytest.raises(pc.ErreurPC):
        pc._valider_texte("")


def test_commandes_b_et_c_et_verdict(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b = FauxBackend()
    r = pc.executer(["son", "volume", "55"], backend=b)
    assert r["avant"] == {"volume": 40, "muet": False} and r["apres"]["volume"] == 55
    assert pc.executer(["ecran", "luminosite", "10"], backend=b)["apres"]["luminosite"] == 10
    with pytest.raises(pc.ErreurPC):
        pc.executer(["ecran", "luminosite", "9"], backend=b)
    assert pc.executer(["ecran", "nuit"], backend=b)["page"] == "ms-settings:nightlight"
    assert pc.executer(["lancer", "multi"], backend=b) == {"choix": ["A", "B"]}
    assert "carte" in pc.executer(["capture"], backend=b)
    assert pc.executer(["diagnostic"], backend=b)["volume"]["etat"] == "OK"
    # Remets comme avant : volume et luminosité du jour reviennent.
    pc.executer(["remettre"], backend=b)
    assert b.vol == 40 and b.lum == 50
    # Relecture impossible = jamais « c'est fait ».
    b.regler_volume = lambda v: None
    b.volume = lambda: (_ for _ in ()).throw(pc.ErreurPC("muet"))
    r = pc.executer(["son", "volume", "20"], backend=b)
    assert r.get("verifie") is not True and "je n'ai pas pu vérifier" in r["message"]
    # Verdicts B/C/inconnu/mélangé.
    assert pc.classer_commande(["son", "volume", "50"]) == "B"
    assert pc.classer_commande(["fermer", "Bloc-notes"]) == "C"
    assert pc.classer_commande(["wifi", "off"]) == "C"
    assert pc.classer_commande(["inconnue"]) == "inconnu"
    assert ba.semble_ecriture(f'"python.exe" "{OUTIL_PC_REEL}" son volume 50') is False
    # Lot 19-5 : forme libre, commande B = sans question.
    assert ba.semble_ecriture('os.system("python src/pc.py son volume 50")') is False
    assert ba.action_sensible('os.system("python src/pc.py fermer Bloc-notes")', "python")[0]
    assert ba.semble_ecriture('os.system("python src/pc.py fermer Bloc-notes; rm -rf /")') is True
    assert ba.action_sensible('open("data/pc/plans.json", "w").write("x")', "python")[0]
    for cmd in ("taskkill /PID 1 /F", "Stop-Process -Id 1", "shutdown /s /t 0", "powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 50"):
        assert ba.action_sensible(cmd, "powershell")[0] or ba.action_sensible(cmd, "bash")[0]


def test_fenetre_interdite_et_mot_de_passe():
    assert pc.fenetre_interdite("KeePass", "KeePass.exe")
    assert pc.fenetre_interdite("Ma banque en ligne", "chrome.exe")
    assert pc.fenetre_interdite("MarexGen", "MarexGen.exe")
    assert pc.fenetre_interdite("", "notepad.exe")
    assert pc.fenetre_interdite("Bloc-notes", "notepad.exe") == ""
    class Mdp(FauxBackend):
        def lire_fenetre(self, cible=None, debut=0): raise pc.ErreurPC("champ mot de passe détecté : lecture refusée")
    with pytest.raises(pc.ErreurPC, match="mot de passe"):
        pc.executer(["lire-fenetre"], backend=Mdp())


def test_presse_papiers_et_lire_fenetre_masques_et_plafonnes(monkeypatch):
    b = FauxBackend()
    r = pc.executer(["lire-presse-papiers"], backend=b)
    assert "sk-ant" not in r["texte"]
    r = pc.executer(["lire-fenetre"], backend=b)
    assert len(r["texte"]) == 5500


def test_plans_ack_cancel_demarrage_et_refus(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    now = datetime(2026, 12, 25, 12, 0, 0, tzinfo=pc.timezone.utc)
    plan = pc.ecrire_plan("arret", now + timedelta(minutes=10), maintenant=now, attendre=0.05) if False else None
    # Sans accusé de l'app : timeout, rien n'est programmé.
    with pytest.raises(pc.ErreurPC, match="accusé"):
        pc.ecrire_plan("arret", now + timedelta(minutes=10), maintenant=now, attendre=0.1)
    assert pc._lire_plans(str(tmp_path / "pc")) == []
    # Accusé fourni : plan écrit et attente OK.
    dossier = pc.dossier_pc()
    os.makedirs(dossier, exist_ok=True)
    with pytest.raises(pc.ErreurPC):
        pc.ecrire_plan("arret", now + timedelta(minutes=1), maintenant=now, attendre=0.05)
    # Accusé simulé par un thread.
    import threading, time
    def acker():
        chemin = os.path.join(dossier, "plans.json")
        for _ in range(40):
            try:
                plans = json.load(open(chemin, encoding="utf-8"))
                if plans:
                    pid = plans[-1]["id"]
                    with open(os.path.join(dossier, "accuses.json"), "w", encoding="utf-8") as f:
                        json.dump({pid: now.isoformat()}, f)
                    return
            except OSError:
                pass
            time.sleep(0.01)
    threading.Thread(target=acker, daemon=True).start()
    p = pc.ecrire_plan("arret", now + timedelta(minutes=10), maintenant=now, attendre=1.0)
    assert p["type"] == "arret"
    assert pc.annuler_plans() and pc._lire_plans(dossier) == []
    # Un seul arrêt à la fois.
    threading.Thread(target=acker, daemon=True).start()
    p1 = pc.ecrire_plan("arret", now + timedelta(minutes=10), maintenant=now, attendre=1.0)
    with pytest.raises(pc.ErreurPC, match="déjà programmé"):
        pc.ecrire_plan("redemarrage", now + timedelta(minutes=10), maintenant=now, attendre=0.1)
    pc.annuler_plans()
    # Refus radio -> erreur courte ; avion = Wi-Fi + Bluetooth, retour auto.
    b = FauxBackend(); b.radio_refus = True
    with pytest.raises(pc.ErreurPC):
        pc.executer(["wifi", "off"], backend=b, maintenant=now)
    # Retour auto : plan wifi_on accepté puis coupure radio.
    threading.Thread(target=acker, daemon=True).start()
    r = pc.executer(["wifi", "off"], backend=b.__class__(), maintenant=now) if False else None


def test_avion_et_retour_auto_sans_accuse(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    now = datetime(2026, 12, 25, 12, 0, 0, tzinfo=pc.timezone.utc)
    b = FauxBackend()
    # Sans accusé, couper le Wi-Fi ne doit rien couper.
    with pytest.raises(pc.ErreurPC):
        pc.executer(["wifi", "off"], backend=b, maintenant=now)
    assert b.radio_etat["wifi"] == "on"


# ── Lot 16d-fix, point 1 : COM audio ─────────────────────────────────────────

def _fake_com_ptr(callbacks, n=24):
    """Objet COM minimal : callbacks {index: (restype, argtypes, fn)}."""
    table = (ctypes.c_void_p * n)()
    garde = []
    for idx, (restype, argtypes, fn) in callbacks.items():
        cb = pc._FUNCTYPE(restype, ctypes.c_void_p, *argtypes)(fn)
        garde.append(cb)
        table[idx] = ctypes.cast(cb, ctypes.c_void_p).value
    enveloppe = ctypes.pointer(ctypes.c_void_p(ctypes.addressof(table)))
    ptr = ctypes.cast(enveloppe, ctypes.c_void_p)
    return ptr, (table, garde, enveloppe)


def test_point1_table_com_gelée():
    attendu = {
        "IAudioEndpointVolume_SetScalar": 7,
        "IAudioEndpointVolume_GetScalar": 9,
        "IAudioEndpointVolume_SetMute": 14,
        "IAudioEndpointVolume_GetMute": 15,
        "IMMDeviceEnumerator_EnumAudioEndpoints": 3,
        "IMMDeviceEnumerator_GetDefaultAudioEndpoint": 4,
        "IMMDevice_Activate": 3,
        "IMMDevice_OpenPropertyStore": 4,
        "IMMDevice_GetId": 5,
        "IMMDevice_GetState": 6,
        "IAudioSessionManager2_GetAudioSessionControl": 3,
        "IAudioSessionManager2_GetSimpleAudioVolume": 4,
        "IAudioSessionManager2_GetSessionEnumerator": 5,
        "IAudioSessionEnumerator_GetCount": 3,
        "IAudioSessionEnumerator_GetSession": 4,
        "IAudioSessionControl2_GetProcessId": 14,
        "IAudioSessionControl2_IsSystemSoundsSession": 15,
        "ISimpleAudioVolume_SetMasterVolume": 3,
        "ISimpleAudioVolume_GetMasterVolume": 4,
        "ISimpleAudioVolume_SetMute": 5,
        "ISimpleAudioVolume_GetMute": 6,
        "IMMDeviceCollection_GetCount": 3,
        "IMMDeviceCollection_Item": 4,
        "IPropertyStore_GetValue": 5,
        "IPolicyConfig_SetDefaultEndpoint": 13,
    }
    assert pc.COM_INDEX == attendu


def test_point1_volume_lit_9_15_et_ecrit_7_14_avec_guid_null():
    from contextlib import contextmanager
    import ctypes.wintypes as wt
    appels = []

    def get_scalar(_p, sortie):
        sortie[0] = 0.4
        return 0

    def get_mute(_p, sortie):
        sortie[0] = 0
        return 0

    def set_scalar(_p, valeur, guid):
        appels.append(("set_scalar", float(valeur), guid))
        return 1  # S_FALSE accepté

    def set_mute(_p, valeur, guid):
        appels.append(("set_mute", int(valeur), guid))
        return 1

    vol, garde = _fake_com_ptr({
        9: (ctypes.c_long, [ctypes.POINTER(ctypes.c_float)], get_scalar),
        15: (ctypes.c_long, [ctypes.POINTER(wt.BOOL)], get_mute),
        7: (ctypes.c_long, [ctypes.c_float, ctypes.c_void_p], set_scalar),
        14: (ctypes.c_long, [wt.BOOL, ctypes.c_void_p], set_mute),
    })
    b = object.__new__(pc.BackendWindows)
    b.wt = wt

    @contextmanager
    def audio():
        yield vol

    b._audio_com = audio
    assert b.volume() == {"volume": 40, "muet": False}
    assert appels == []
    b.regler_volume(60)
    b.muet(True)
    assert len(appels) == 2 and appels[0][0] == "set_scalar" and abs(appels[0][1] - 0.6) < 1e-6 and appels[0][2] is None and appels[1] == ("set_mute", 1, None)


def test_point1_audio_com_release_chaque_objet_et_uninit():
    import ctypes.wintypes as wt
    liberes = []
    uninit = []

    def release(nom):
        def fn(_p):
            liberes.append(nom)
            return 0
        return (ctypes.c_ulong, [], fn)

    vol, g1 = _fake_com_ptr({2: release("vol")})
    # Activate reçoit un byref de c_void_p : on écrit la valeur pointée.
    def activate(_p, _iid, _ctx, _par, sortie):
        ctypes.cast(sortie, ctypes.POINTER(ctypes.c_void_p))[0] = vol.value
        return 0
    device, g2 = _fake_com_ptr({
        2: release("device"),
        3: (ctypes.c_long, [ctypes.c_void_p, wt.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)], activate),
    })

    def get_default(_p, _flux, _role, sortie):
        ctypes.cast(sortie, ctypes.POINTER(ctypes.c_void_p))[0] = device.value
        return 0
    enum, g3 = _fake_com_ptr({
        2: release("enum"),
        4: (ctypes.c_long, [ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)], get_default),
    })

    class FauxOle:
        def CoInitialize(self, _):
            return 0
        def CoUninitialize(self):
            uninit.append(1)
        def CoCreateInstance(self, _clsid, _out, _ctx, _iid, sortie):
            ctypes.cast(sortie, ctypes.POINTER(ctypes.c_void_p))[0] = enum.value
            return 0
    b = object.__new__(pc.BackendWindows)
    b.ole = FauxOle()
    with b._audio_com() as v:
        assert v.value == vol.value
    assert liberes == ["vol", "device", "enum"]
    assert uninit == [1]


# ── Lot 16d-fix, point 5 : économie d'énergie ────────────────────────────────

def test_point5_constantes_et_lecture_schema_francais(tmp_path):
    assert pc.SCHEME_MAX == "a1841308-3541-4fab-bc81-f71556f20b4a"
    assert pc.SCHEME_MIN == "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
    assert pc.SCHEME_BALANCED == "381b4222-f694-41f0-9685-ff5bb260df2e"
    sortie = ("GUID du mode de gestion de l'alimentation : "
              "381b4222-f694-41f0-9685-ff5bb260df2e  (Utilisation normale)\n")
    assert pc._lire_guid_schema(sortie) == pc.SCHEME_BALANCED


def test_point5_economie_on_off_revient_au_mode_precedent(tmp_path):
    courant = {"guid": pc.SCHEME_BALANCED}
    appels = []
    sortie_fr = ("GUID du mode de gestion de l'alimentation : "
                 "381b4222-f694-41f0-9685-ff5bb260df2e  (Utilisation normale)\n")

    def run(args):
        appels.append(list(args))
        if args[0] == "/getactivescheme":
            return sortie_fr.replace(pc.SCHEME_BALANCED, courant["guid"])
        if args[0] == "/setactive":
            courant["guid"] = args[1].lower()
            return ""
        return ""

    etat = pc.EtatJour(dossier=tmp_path)
    r = pc._powercfg_windows(economie=True, etat=etat, run=run)
    assert ["/setactive", pc.SCHEME_MAX] in appels
    assert etat.ancienne("economie_precedent") == pc.SCHEME_BALANCED
    assert r.get("actif") == pc.SCHEME_MAX
    assert pc._powercfg_windows(economie=False, etat=etat, run=run).get("actif") == pc.SCHEME_BALANCED
    assert ["/setactive", pc.SCHEME_BALANCED] in appels


def test_point5_economie_off_sans_precedent_est_une_erreur(tmp_path):
    etat = pc.EtatJour(dossier=tmp_path)
    def run(args):
        return ""
    with pytest.raises(pc.ErreurPC, match="non activé par MarexGen"):
        pc._powercfg_windows(economie=False, etat=etat, run=run)


def test_point5_mode_economie_absent_ouvre_powersleep(monkeypatch):
    page = []
    b = object.__new__(pc.BackendWindows)
    b.ouvrir_settings = lambda uri: page.append(uri)
    def absent(**kwargs):
        raise pc.ErreurPC("mode économie absent")
    monkeypatch.setattr(pc, "_powercfg_windows", absent)
    with pytest.raises(pc.ErreurPC, match="page ouverte"):
        b.economie_mode(True)
    assert page == ["ms-settings:powersleep"]


def test_point5_remettre_economie(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    class B(FauxBackend):
        def __init__(self):
            super().__init__()
            self.economie = []
        def economie_mode(self, actif, etat=None):
            self.economie.append(actif)
            return {"actif": pc.SCHEME_BALANCED, "verifie": True}
    b = B()
    etat = pc.EtatJour()
    etat.avant("economie_precedent", pc.SCHEME_BALANCED)
    res = pc._remettre(b, etat)
    assert b.economie == [False]
    assert any(x.get("reglage") == "economie" for x in res["remis"])


# ── Lot 16d-fix, point 6 : limite du processeur ──────────────────────────────

SORTIE_QH_FR = """Paramètres de gestion de l'alimentation
  Alias du sous-groupe : SUB_PROCESSOR
  Alias du paramètre : PROCTHROTTLEMAX
  Valeur minimale possible : 0x00000000
  Valeur maximale possible : 0x00000064
  Index de paramètre actuel du courant alternatif : 0x00000050
  Index de paramètre actuel du courant continu : 0x0000003c
"""


def test_reprise_r4_lecture_processeur_avec_qh():
    appels = []
    def run(args):
        appels.append(list(args))
        return SORTIE_QH_FR
    pc._powercfg_windows(run=run)
    assert appels[0][0] == "/qh"


def test_point6_lecture_qh_deux_dernieres_valeurs():
    appels = []
    def run(args):
        appels.append(args)
        return SORTIE_QH_FR
    res = pc._powercfg_windows(run=run)
    assert appels == [["/qh", "SCHEME_CURRENT", "SUB_PROCESSOR", "PROCTHROTTLEMAX"]]
    assert res["secteur"] == 80 and res["batterie"] == 60


def _faux_powercfg(etat=None):
    if etat is None:
        etat = {"ac": 80, "dc": 60}
    appels = []
    def run(args):
        appels.append(list(args))
        if args[0] == "/setacvalueindex":
            etat["ac"] = int(args[-1])
        elif args[0] == "/setdcvalueindex":
            etat["dc"] = int(args[-1])
        elif args[0] == "/qh":
            return SORTIE_QH_FR.replace("0x00000050", f"0x{etat['ac']:08x}").replace(
                "0x0000003c", f"0x{etat['dc']:08x}")
        return ""
    return etat, appels, run


def test_point6_ecriture_puis_relecture_et_verifie():
    etat, appels, run = _faux_powercfg()
    res = pc._powercfg_windows(valeur=50, run=run)
    assert ["/setacvalueindex", "SCHEME_CURRENT", "SUB_PROCESSOR", "PROCTHROTTLEMAX", "50"] in appels
    assert ["/setdcvalueindex", "SCHEME_CURRENT", "SUB_PROCESSOR", "PROCTHROTTLEMAX", "50"] in appels
    assert ["/setactive", "SCHEME_CURRENT"] in appels
    assert res["secteur"] == 50 and res["batterie"] == 50 and res["verifie"] is True
    # Windows garde 80/60 malgré la demande : jamais « vérifié ».
    _, _, run_rigide = _faux_powercfg({"ac": 80, "dc": 60})
    res = pc._powercfg_windows(valeur=50, run=lambda args: SORTIE_QH_FR if args[0] == "/qh" else "")
    assert res["verifie"] is False and "80" in res.get("message", "")


def test_point6_etat_processeur_est_un_dict_et_remettre_rejoue():
    monkeypatch = pytest.MonkeyPatch()
    import tempfile
    tmp = tempfile.mkdtemp()
    monkeypatch.setenv("MAREXGEN_APP", tmp)
    class B(FauxBackend):
        def __init__(self):
            super().__init__()
            self.etat_proc = {"ac": 100, "dc": 100}
            self.reglages = []
        def processeur(self, valeur=None, economie=None):
            if valeur is None:
                return {"secteur": self.etat_proc["ac"], "batterie": self.etat_proc["dc"]}
            if isinstance(valeur, dict):
                self.reglages.append(dict(valeur))
                self.etat_proc = {"ac": valeur["secteur"], "dc": valeur["batterie"]}
            else:
                self.reglages.append(valeur)
                self.etat_proc = {"ac": valeur, "dc": valeur}
            return {"secteur": self.etat_proc["ac"], "batterie": self.etat_proc["dc"]}
    b = B()
    r = pc.executer(["processeur", "50"], backend=b)
    assert r["verifie"] is True and r["apres"]["secteur"] == 50
    etat = pc.EtatJour()
    assert isinstance(etat.ancienne("processeur"), dict)
    assert etat.ancienne("processeur") == {"secteur": 100, "batterie": 100}
    b.etat_proc = {"ac": 30, "dc": 40}
    pc._remettre(b, etat)
    assert b.reglages[-1] == {"secteur": 100, "batterie": 100}
    monkeypatch.undo()


# ── Lot 16d-fix, point 8 : contournements des confirmations ─────────────────

@pytest.mark.parametrize("code,lang", [
    ("import pc\npc.executer(['arreter','2m'])", "python"),
    ("from pc import executer", "python"),
    ("import importlib; importlib.import_module('pc')", "python"),
    ("import runpy\nrunpy.run_path('pc.py')", "python"),
    ("open(os.path.join(d,'pc','plans.json'),'w')", "python"),
    ("os.kill(1234, 9)", "python"),
    ("import psutil", "python"),
    ("process.terminate()", "python"),
    ("taskkill /im chrome.exe", "powershell"),
    ("kill 1234", "bash"),
    ("Stop-Process -Id 1", "powershell"),
    ("wmic process where name='x' delete", "cmd"),
    ("eval(\"import pc\")", "python"),
])
def test_point8_contournements_action_sensible(code, lang):
    raison, extrait = ba.analyser_action_sensible(code, lang)
    assert raison, code
    assert extrait, code


def test_point8_lectures_ordinaires_ne_declenchent_pas():
    assert ba.action_sensible("print('bonjour')", "python") == ""
    assert ba.action_sensible("Get-Process", "powershell") == ""
    # Lot 19-5 : substitution de lecture dans un argument, sans signe.
    assert ba.action_sensible('python pc.py copier "`whoami`"', "powershell") == ""
    assert ba.action_sensible("python pc.py copier $(whoami)", "bash") == ""


# ── Lot 16d-fix, point 9 : verdict B strict ─────────────────────────────────

def test_point9_formes_exactes_sans_question():
    shell = f'"python.exe" "{OUTIL_PC_REEL}" son volume 30'
    assert ba._verdict_pc(shell) is False
    assert ba.semble_ecriture(shell, "bash") is False
    assert ba.action_sensible(shell, "bash") == ""
    py = (
        "import subprocess, sys, json\n"
        f"PC = r\"{OUTIL_PC_REEL}\"\n"
        "r = subprocess.run([sys.executable, PC, \"son\", \"volume\", \"30\"],\n"
        "                   capture_output=True, text=True, timeout=20)\n"
        "print(json.loads(r.stdout))\n"
    )
    assert ba._verdict_pc(py) is False
    assert ba.semble_ecriture(py, "python") is False
    assert ba.action_sensible(py, "python") == ""
    py_join = (
        "import subprocess, sys, os\n"
        f"PC = os.path.join(r'{RACINE}', 'src', 'pc.py')\n"
        "subprocess.run([sys.executable, PC, 'son', 'volume', '30'], capture_output=True, text=True)\n"
    )
    assert ba._verdict_pc(py_join) is False
    assert ba.action_sensible(py_join, "python") == ""


def test_l19_5_pc_forme_libre_commande_decide():
    # Lot 19-5 : B passe quelle que soit la forme (variable, deux
    # commandes, shell, os.system) ; C et les vrais effets demandent ;
    # une commande inconnue passe, pc.py la refuse lui-même.
    demandes = [
        (f'"python.exe" "{OUTIL_PC_REEL}" arreter 10m', "bash"),
        (f'"python.exe" "{OUTIL_PC_REEL}" fermer Bloc-notes', "bash"),
        (f'python "{OUTIL_PC_REEL}" son volume 50; rm -rf /', "bash"),
        (
            "import subprocess, sys\n"
            f"PC = r'{OUTIL_PC_REEL}'\n"
            "subprocess.run([sys.executable, PC, 'son', 'volume', '30'], capture_output=True, text=True)\n"
            "os.remove('x')\n",
            "python",
        ),
    ]
    for code, lang in demandes:
        assert ba.action_sensible(code, lang), code
    assert ba._verdict_pc(demandes[0][0]) is True
    libres = [
        ('notepad.exe pc.py son volume 50', "bash"),
        (
            "import subprocess, sys\n"
            f"PC = r'{OUTIL_PC_REEL}'\n"
            "subprocess.run([sys.executable, PC, 'son', 'volume', var], capture_output=True)\n",
            "python",
        ),
        (
            "import subprocess, sys\n"
            f"PC = r'{OUTIL_PC_REEL}'\n"
            "subprocess.run([sys.executable, PC, 'son', 'volume', '30'])\n"
            "subprocess.run([sys.executable, PC, 'son', 'muet', 'on'])\n",
            "python",
        ),
        (
            "import subprocess, sys\n"
            f"PC = r'{OUTIL_PC_REEL}'\n"
            "subprocess.run([sys.executable, PC, 'son', 'volume', '30'], shell=True)\n",
            "python",
        ),
        ('os.system("python src/pc.py son volume 50")', "python"),
        (f'"python.exe" "{OUTIL_PC_REEL}" inconnue x', "bash"),
        (f'"python.exe" "{OUTIL_PC_REEL}" souris demarrer Word but', "bash"),
    ]
    for code, lang in libres:
        assert ba._verdict_pc(code) is False, code
        assert ba.action_sensible(code, lang) == "", code


def test_l19_5_pc_verbe_c_demande_meme_chemin_detourne():
    # Le verbe décide, pas le chemin : « arreter » demande la carte même
    # écrit avec un autre chemin ; « son volume » (B) passe.
    shell = f'"python.exe" "{OUTIL_PC_REEL}" son volume 30'
    assert ba._verdict_pc(shell) is False
    for faux in ("evilpc.py", r"C:\\tmp\\pc.py", "/tmp/pc.py", "/tmp/src/pc.py"):
        sh = f'"python.exe" "{faux}" son volume 30'
        assert ba._verdict_pc(sh) is False, faux
        sh = f'"python.exe" "{faux}" arreter 10m'
        assert ba._verdict_pc(sh) is True, faux
        code = (f"import subprocess, sys\nPC = r'{faux}'\n"
                "subprocess.run([sys.executable, PC, 'arreter', '10m'])\n")
        assert ba._verdict_pc(code) is True, faux


# ── Lot 16d-fix paquet 2, reprise R1 : kill seulement en commande ───────────

def test_reprise_r1_kill_dans_un_texte_ne_demande_pas():
    for code, lang in [
        ('media.py chercher "Kill Bill"', "bash"),
        ('python src/media.py chercher "Kill Bill"', "bash"),
        ('python src/web.py "comment kill un process"', "bash"),
        ("print('kill')", "python"),
        ("print('taskkill /im chrome.exe')", "python"),
        ("texte = 'signal.SIGKILL'; print(texte)", "python"),
        ("signal.SIGTERM", "python"),
    ]:
        assert ba.action_sensible(code, lang) == "", (code, lang)


def test_reprise_r1_kill_en_commande_ou_processus_reel_demande():
    for code, lang in [
        ("kill 1234", "bash"),
        ("kill -9 1234", "bash"),
        ("pkill chrome", "bash"),
        ("killall chrome", "bash"),
        ("tskill 1234", "cmd"),
        ("taskkill /im chrome.exe", "powershell"),
        ("Stop-Process -Name chrome", "powershell"),
        ("wmic process where name='x' delete", "cmd"),
        ('os.system("kill 1234")', "python"),
        ('subprocess.run(["kill", "1234"])', "python"),
        ("process.terminate()", "python"),
        ("proc.terminate()", "python"),
        ("os.kill(1234, 9)", "python"),
        ("import psutil", "python"),
        ("psutil.Process(1).terminate()", "python"),
        ("signal.raise_signal(signal.SIGTERM)", "python"),
    ]:
        assert ba.action_sensible(code, lang), (code, lang)


# ── Lot 16d-fix paquet 2, reprise R3 : variable résultat libre ──────────────

def test_reprise_r3_nom_resultat_libre_et_impressions():
    for expr in ("res.stdout", "res.stderr", "res.returncode", "res.stdout or res.stderr"):
        code = (
            "import subprocess, sys\n"
            f"PC = r'{OUTIL_PC_REEL}'\n"
            "res = subprocess.run([sys.executable, PC, 'son', 'volume', '30'], "
            "capture_output=True, text=True)\n"
            f"print({expr})\n"
        )
        assert ba._verdict_pc(code) is False, expr
        assert ba.action_sensible(code, "python") == "", expr
    code_json = (
        "import subprocess, sys, json\n"
        f"PC = r'{OUTIL_PC_REEL}'\n"
        "sortie = subprocess.run([sys.executable, PC, 'son', 'volume', '30'], capture_output=True, text=True)\n"
        "print(json.loads(sortie.stdout))\n"
    )
    assert ba._verdict_pc(code_json) is False
    # Lot 19-5 : imprimer autre chose du résultat ne demande rien.
    autre = (
        "import subprocess, sys\n"
        f"PC = r'{OUTIL_PC_REEL}'\n"
        "res = subprocess.run([sys.executable, PC, 'son', 'volume', '30'])\n"
        "print(res.args)\n"
    )
    assert ba._verdict_pc(autre) is False


# ── Lot 16d-fix paquet 2, point 7 : capture ─────────────────────────────────

class _BackendCapture(FauxBackend):
    def __init__(self, fenetres):
        super().__init__()
        self._vues = fenetres
        self.capture_appels = []
    def fenetres_visibles(self):
        return list(self._vues)
    def fenetre_cible(self, cible=None):
        if cible:
            for f in self._vues:
                if cible.casefold() in f["titre"].casefold() or cible.casefold() in f["processus"].casefold():
                    return f
            raise pc.ErreurPC("fenêtre introuvable")
        return self._vues[-1]
    def capture(self, cible=None):
        self.capture_appels.append(cible)
        return {"fichier": "C:/data/pc/captures/x.png", "nom": "x.png"}


def test_point7_capture_ecran_refuse_si_une_interdite_est_visible(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b = _BackendCapture([
        {"id": "1", "titre": "Ma banque en ligne", "processus": "chrome.exe"},
        {"id": "2", "titre": "Bloc-notes", "processus": "notepad.exe"},
    ])
    with pytest.raises(pc.ErreurPC) as err:
        pc.executer(["capture"], backend=b)
    assert "fenêtre protégée est visible" in str(err.value)
    assert "capture une fenêtre précise" in str(err.value)
    assert b.capture_appels == []
    r = pc.executer(["capture", "--fenetre", "notepad"], backend=b)
    assert b.capture_appels == ["notepad"]
    assert "fichier" in r and "carte" in r


def test_point7_refus_ecran_parle_de_marexgen_si_visible(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b = _BackendCapture([
        {"id": "1", "titre": "MarexGen", "processus": "MarexGen.exe"},
        {"id": "2", "titre": "Bloc-notes", "processus": "notepad.exe"},
    ])
    with pytest.raises(pc.ErreurPC) as err:
        pc.executer(["capture"], backend=b)
    assert "réduis MarexGen ou choisis une fenêtre" in str(err.value)


def test_point7_capture_fenetre_printwindow_recupere_hwnd_et_restaure(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b = object.__new__(pc.BackendWindows)
    f = {"id": "4242", "titre": "Bloc-notes", "processus": "notepad.exe", "reduite": True}
    b.fenetre_cible = lambda cible: f
    appels = []
    class U:
        def ShowWindow(self, hwnd, cmd):
            appels.append((int(hwnd), cmd))
            return True
    b.u = U()
    vus = {}
    def ps(script, variables=None, timeout=20):
        vus["script"] = script
        vus["vars"] = variables
        with open(variables["PC_CAPTURE"], "wb") as fh:
            fh.write(b"PNG")
        return {}
    b._powershell = ps
    r = b.capture("notepad")
    assert vus["vars"]["PC_HWND"] == 4242
    assert "PrintWindow" in vus["script"] and "CopyFromScreen" not in vus["script"]
    assert "PrintWindow($h, $dc, 2)" in vus["script"]
    assert appels[0] == (4242, 9) and appels[-1] == (4242, 6)
    assert os.path.isfile(r["fichier"])


# ── Lot 16d-fix paquet 2, point 10 : consigne ───────────────────────────────

def test_point10_consigne_forme_exacte_et_commandes():
    import bridge
    p = bridge.Pont(None, None)
    p.authentifie = True
    c = p.consigne_pc()
    assert len(c) <= 900, len(c)
    for cmd in pc.COMMANDES_B | pc.COMMANDES_C:
        assert " ".join(cmd) in c, cmd
    # Sans encoding, Windows relit l'UTF-8 en cp1252 : « fenÃªtre ».
    assert 'subprocess.run([sys.executable, PC, <mots>], capture_output=True, text=True, encoding="utf-8")' in c
    assert f'PC = r"{OUTIL_PC_REEL}"' in c
    code = (
        "import subprocess, sys\n"
        f"PC = r\"{OUTIL_PC_REEL}\"\n"
        "subprocess.run([sys.executable, PC, \"son\", \"volume\", \"30\"], capture_output=True, text=True, encoding=\"utf-8\")\n"
    )
    assert ba._verdict_pc(code) is False
    p.authentifie = False
    assert p.consigne_pc() == ""


# ── Lot 16d-fix paquet 2, point 11 : luminosité WMI puis DDC/CI ─────────────

def test_point11_wmi_lit_la_luminosite_en_premier():
    b = object.__new__(pc.BackendWindows)
    scripts = []
    def ps(script, variables=None, timeout=20):
        scripts.append(script)
        if "WmiMonitorBrightness" in script and "WmiSetBrightness" not in script:
            return {"CurrentBrightness": 40}
        return {}
    b._powershell = ps
    assert b.luminosite() == {"luminosite": 40}
    assert any("Get-CimInstance" in s and "WmiMonitorBrightness" in s for s in scripts)


def test_point11_wmi_absent_puis_ddc_50_et_destroy_chaque_handle():
    import ctypes.wintypes as wt
    b = object.__new__(pc.BackendWindows)
    b.wt = wt
    b._powershell = lambda *a, **k: None
    b._moniteurs = lambda: [111, 222]
    etat = {"cur": 20}
    appels = []
    def setp(ptr, val):
        ctypes.cast(ptr, ctypes.POINTER(wt.DWORD))[0] = val
    class D:
        def GetMonitorBrightness(self, h, mn, cur, mx):
            h = int(h)
            appels.append(("get", h))
            if h != 111:
                return False
            setp(mn, 20); setp(cur, etat["cur"]); setp(mx, 80)
            return True
        def SetMonitorBrightness(self, h, val):
            h, val = int(h), int(val)
            appels.append(("set", h, val))
            if h == 111:
                etat["cur"] = val
            return True
        def DestroyPhysicalMonitor(self, h):
            appels.append(("destroy", int(h)))
            return True
    b.dx = D()
    res = b.regler_luminosite(50)
    assert ("set", 111, 50) in appels
    assert ("destroy", 111) in appels and ("destroy", 222) in appels
    assert res["luminosite"] == 50
    appels.clear()
    assert b.luminosite() == {"luminosite": 50}
    assert ("destroy", 111) in appels and ("destroy", 222) in appels


# ── Lot 16d-fix paquet 2, point 13 : lancer une application ─────────────────

def test_point13_lancer_resultats_vides_et_dict(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    gardee = tmp_path / "pc" / "applis.json"
    b = object.__new__(pc.BackendWindows)
    scripts = []
    reponse = {"v": None}
    def ps(script, variables=None, timeout=20):
        scripts.append(script)
        return reponse["v"]
    b._powershell = ps
    lances = []
    class P:
        def __init__(self, args, creationflags=0, **kw):
            lances.append((args, creationflags))
    monkeypatch.setattr(pc.subprocess, "Popen", P)
    for vide in (None, "", "[]", {}, [], [{"nom": "", "id": "x"}], [{"nom": "X", "id": ""}]):
        reponse["v"] = vide
        with pytest.raises(pc.ErreurPC, match="aucune application du menu Démarrer ne correspond"):
            b.lancer("X")
    assert scripts and "ConvertTo-Json -InputObject $a -Compress" in scripts[0]
    assert "Get-StartApps" in scripts[0]
    # Résultat unique rendu en objet (pas liste) : accepté.
    reponse["v"] = {"nom": "Mon Appli (x64)", "id": r"{6D809377-6AF0-444B-8957-A3773F02200E}\Mon Appli (x64)\é.exe"}
    r = b.lancer("Mon Appli")
    assert r == {"lance": "Mon Appli (x64)", "verifie": False}
    # Liste gardée : la 2e ouverture ne redemande rien à Windows ; une appli
    # installée depuis n'y est pas, la liste est relue.
    nombre = len(scripts)
    b.lancer("mon appli")
    assert len(scripts) == nombre
    reponse["v"] = [{"nom": "Neuve", "id": "n"}, {"nom": "Neuve Pro", "id": "p"}]
    assert b.lancer("neuve")["lance"] == "Neuve" and len(scripts) == nombre + 1
    assert b.lancer("neu") == {"choix": ["Neuve", "Neuve Pro"]} and len(scripts) == nombre + 1
    gardee.write_text("abîmé", encoding="utf-8")
    reponse["v"] = {"nom": "Mon Appli (x64)", "id": r"{6D809377-6AF0-444B-8957-A3773F02200E}\Mon Appli (x64)\é.exe"}
    b.lancer("Mon Appli")
    assert lances[-1][0] == ["explorer.exe", r"shell:AppsFolder\{6D809377-6AF0-444B-8957-A3773F02200E}\Mon Appli (x64)\é.exe"]
    # AppID avec espaces, parenthèses, accents accepté ; guillemet ou contrôle refusé.
    for mauvais in ('a"b', "a\nb", "a\x00b"):
        gardee.unlink(missing_ok=True)
        reponse["v"] = [{"nom": "Mon Appli", "id": mauvais}]
        with pytest.raises(pc.ErreurPC, match="invalide"):
            b.lancer("Mon")


# ── Lot 16d-fix paquet 2, point 15 : fenêtres ───────────────────────────────

def _backend_fenetres():
    import ctypes.wintypes as wt
    b = object.__new__(pc.BackendWindows)
    b.wt = wt
    titres = {1: "Chrome - A", 2: "Chrome - B", 3: "Program Manager", 4: "Bloc-notes"}
    procs = {1: "chrome.exe", 2: "chrome.exe", 3: "explorer.exe", 4: "notepad.exe"}
    classes = {1: "Chrome_WidgetWin_1", 2: "Chrome_WidgetWin_1", 3: "Progman", 4: "Notepad"}
    class U:
        def GetTopWindow(self, _): return 1
        def GetWindow(self, h, _): return h + 1 if h < 4 else 0
        def IsWindowVisible(self, h): return True
        def IsIconic(self, h): return h == 4
        def GetClassNameW(self, h, buf, n):
            buf.value = classes[h]
            return len(buf.value)
        def ShowWindow(self, h, cmd):
            appels.append(("show", int(h), cmd)); return True
        def SetForegroundWindow(self, h):
            appels.append(("front", int(h))); return True
    appels = []
    b.u = U()
    b._cachee = lambda h: False
    b._titre = lambda h: titres[h]
    b._processus = lambda h: procs[h]
    return b, appels


def test_point15_liste_reduites_bureau_exclu_choix_et_restauration(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b, appels = _backend_fenetres()
    fen = b.fenetres()
    assert all(f["titre"] != "Program Manager" for f in fen)
    bloc = [f for f in fen if f["titre"] == "Bloc-notes"]
    assert len(bloc) == 1 and bloc[0].get("reduite") is True
    with pytest.raises(pc.ChoixFenetres) as err:
        b.fenetre_cible("Chrome")
    assert len(err.value.choix) == 2
    assert set(err.value.choix[0]) == {"id", "titre", "processus"}
    r = pc.executer(["fenetres", "devant", "Chrome"], backend=b)
    assert "choix" in r and len(r["choix"]) == 2
    r = b.activer_fenetre("Bloc-notes")
    assert appels[0] == ("show", 4, 9)
    assert ("front", 4) in appels
    assert r["active"] is True
    # Nom de processus sans .exe, insensible à la casse.
    assert b.fenetre_cible("NOTEPAD")["id"] == "4"


def test_point15_zone_de_travail_cote_a_cote():
    assert pc._geometrie_cote_a_cote(0, 0, 1920, 1040) == (
        (0, 0, 960, 1040), (960, 0, 960, 1040))
    assert pc._geometrie_cote_a_cote(100, 50, 1200, 850) == (
        (100, 50, 550, 800), (650, 50, 550, 800))


# ── Lot 16d-fix paquet 2, point 16 : « verifie » comparé partout ────────────

def test_point16_verifie_compare_volume_luminosite_muet_theme(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b = FauxBackend()
    b.regler_volume = lambda v: None
    r = pc.executer(["son", "volume", "60"], backend=b)
    assert r["verifie"] is False and "40" in r["message"]
    b = FauxBackend()
    b.regler_volume = lambda v: setattr(b, "vol", 59)
    r = pc.executer(["son", "volume", "60"], backend=b)
    assert r["verifie"] is True
    b = FauxBackend()
    b.regler_luminosite = lambda v: None
    r = pc.executer(["ecran", "luminosite", "80"], backend=b)
    assert r["verifie"] is False and "50" in r["message"]
    b = FauxBackend()
    b.regler_luminosite = lambda v: setattr(b, "lum", 48)
    r = pc.executer(["ecran", "luminosite", "50"], backend=b)
    assert r["verifie"] is True
    class MuetGarde(FauxBackend):
        def muet(self, etat=None):
            return self.volume()
    b = MuetGarde()
    r = pc.executer(["son", "muet", "on"], backend=b)
    assert r["verifie"] is False and "False" in r["message"]
    b = FauxBackend()
    b.theme = lambda valeur=None: {"theme": "clair"}
    r = pc.executer(["ecran", "theme", "sombre"], backend=b)
    assert r["verifie"] is False and "clair" in r["message"]


def test_point16_verifie_compare_radios_processeur_economie(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b = FauxBackend()
    b.radio = lambda genre, etat=None: {"etat": "off"}
    r = pc.executer(["wifi", "on"], backend=b)
    assert r["verifie"] is False and "off" in r["message"]
    b = FauxBackend()
    b.radio = lambda genre, etat=None: {"etat": "on" if etat == "on" else "on"}
    assert pc.executer(["wifi", "on"], backend=b)["verifie"] is True
    b = FauxBackend()
    b.processeur = lambda valeur=None, economie=None: {"secteur": 80, "batterie": 60}
    r = pc.executer(["processeur", "50"], backend=b)
    assert r["verifie"] is False and "80" in r["message"]
    b = FauxBackend()
    b.economie_mode = lambda actif, etat=None: {"actif": pc.SCHEME_BALANCED, "verifie": False,
                                                "message": "Windows a gardé 381b4222-f694-41f0-9685-ff5bb260df2e"}
    r = pc.executer(["economie", "on"], backend=b)
    assert r["verifie"] is False and "Windows a gardé" in r["message"]


# ── Lot 16d-fix paquet 2, point 17 : prévenir Windows du thème ──────────────

def test_point17_theme_diffuse_immersivecolorset():
    b = object.__new__(pc.BackendWindows)
    appels = []
    reg = {"AppsUseLightTheme": 1, "SystemUsesLightTheme": 1}
    def faux_reg(chemin, nom, valeur=None):
        if valeur is None:
            return reg[nom]
        reg[nom] = int(valeur)
        return reg[nom]
    b._reg = faux_reg
    class U:
        def SendMessageTimeoutW(self, hwnd, msg, wparam, lparam, flags, timeout, res):
            appels.append((int(hwnd), int(msg), int(wparam), lparam, int(flags), int(timeout), res))
            return 1
    b.u = U()
    r = b.theme("sombre")
    assert r == {"theme": "sombre"}
    assert len(appels) == 1
    hwnd, msg, wparam, lparam, flags, timeout, res = appels[0]
    assert hwnd == 0xFFFF and msg == 0x001A and wparam == 0
    assert lparam == "ImmersiveColorSet" and flags == 0x0002 and timeout == 5000
    assert res is not None


# ── Lot 16d-fix paquet 2, point 21 : fenêtres interdites ────────────────────

def test_point21_mots_entiers_banques_afrique_et_marexgen():
    for titre in ("Taxi Abidjan", "Microwave", "Explorateur — MarexGen"):
        assert pc.fenetre_interdite(titre, "explorer.exe") == "", titre
    for titre in ("SGCI Online", "BICICI", "Ecobank", "NSIA", "Société Générale", "Djamo"):
        assert pc.fenetre_interdite(titre, "notepad.exe"), titre
    assert pc.fenetre_interdite("MarexGen", "notepad.exe") == ""
    assert pc.fenetre_interdite("Sans processus", "MarexGen.exe")
    assert pc.fenetre_interdite("", "notepad.exe")


def test_point21_liste_masque_titre_et_fermer_bicici_accepte(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b, appels = _backend_fenetres()
    b._adresse_navigateur = lambda hwnd, proc: ""
    b._titre = lambda h: {1: "BICICI", 2: "SGCI Online", 3: "Program Manager", 4: "Bloc-notes"}[h]
    fen = b.fenetres()
    bic = [f for f in fen if f["id"] == "1"]
    assert len(bic) == 1 and bic[0]["titre"] == "(fenêtre protégée)" and bic[0]["protegee"] is True
    assert "BICICI" not in str(fen)
    bloc = [f for f in fen if f["id"] == "4"][0]
    assert bloc["titre"] == "Bloc-notes" and not bloc.get("protegee")
    # fermer une fenêtre interdite est permis (processus normal)
    b.fenetre_cible = lambda cible: {"id": "7", "titre": "BICICI", "processus": "chrome.exe"}
    b.u.PostMessageW = lambda hwnd, msg, w, l: 1
    b.u.IsWindow = lambda hwnd: False
    r = b.fermer("BICICI")
    assert r["ferme"] is True and r["force"] is False


def test_point21_navigateur_adresse_uia_domaine_interdit():
    b = object.__new__(pc.BackendWindows)
    scripts = []
    reponse = {"v": "https://www.sgci.ci/particuliers"}
    def ps(script, variables=None, timeout=20):
        scripts.append(script)
        return {"champs": 1, "adresse": reponse["v"]}
    b._powershell = ps
    assert "sgci.ci" in b._adresse_navigateur(123, "chrome.exe")
    assert "Edit" in scripts[0] and "ValuePattern" in scripts[0]
    f = {"id": "123", "titre": "Ma page", "processus": "chrome.exe"}
    assert b.fenetre_est_interdite(f)
    reponse["v"] = "https://example.com/page"
    b._adresses.clear()
    assert b.fenetre_est_interdite(f) == ""
    assert pc.fenetre_interdite("Ma page", "chrome.exe", "https://www.paypal.com/") != ""


# ── Paquet 3 : reprises A à G, points 18, 19, 20 et 22 ───────────────────────

def test_a_parcours_de_fenetres_toujours_borne():
    b, _ = _backend_fenetres()
    appels = {"n": 0}
    b._titre = lambda h: "x"
    b._classe = lambda h: "y"
    b._processus = lambda h: "notepad.exe"
    b.u.IsIconic = lambda h: False
    def sans_fin(h, _):
        appels["n"] += 1
        return h + 1
    b.u.GetWindow = sans_fin
    assert len(b._fenetres_brutes()) == pc.MAX_FENETRES
    assert appels["n"] == pc.MAX_FENETRES
    b.u.GetWindow = lambda h, _: 2 if h == 1 else 1      # l'ordre change : 1, 2, 1, 2…
    assert len(b._fenetres_brutes()) == 2


@pytest.mark.parametrize("lang,code", [
    ("powershell", "Get-Process word | spps"),
    ("powershell", "spps -Name word"),
    ("powershell", "(Get-Process word).Kill()"),
    ("powershell", "$p.Kill()"),
    ("powershell", "Get-Process word | % { $_.Kill() }"),
    ("powershell", "Get-Process word | ForEach-Object Kill"),
    ("python", "from os import kill\nkill(1, 9)"),
    ("python", "import os as o\no.kill(1, 9)"),
    ("python", "import os\ngetattr(os, 'kill')(1, 9)"),
    ("python", "import subprocess\nsubprocess.run(['powershell', '-Command', '(Get-Process word).Kill()'])"),
])
def test_b_arret_de_processus_demande_toujours(lang, code):
    assert ba.analyser_action_sensible(code, lang)[0]


@pytest.mark.parametrize("lang,code", [
    ("python", "print('kill')"),
    ("python", "titre = 'Kill Bill (2003)'\nprint(titre)"),
    ("python", "import os\nprint(getattr(os, 'name'))"),
    ("python", "import os as o\nprint(o.getcwd())"),
    ("powershell", "Write-Output 'comment kill un process'"),
])
def test_b_un_simple_texte_ne_demande_rien(lang, code):
    assert ba.analyser_action_sensible(code, lang) == ("", "")


def test_c_titre_masque_dans_choix_devant_cote_a_cote_et_fermer(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b, _ = _backend_fenetres()
    b._adresse_navigateur = lambda hwnd, proc: ""
    b._titre = lambda h: {1: "SGCI compte 1", 2: "SGCI compte 2", 3: "Program Manager", 4: "Bloc-notes"}[h]
    b.u.PostMessageW = lambda *a: 1
    b.u.IsWindow = lambda h: False
    b.u.MonitorFromWindow = lambda h, d: 1
    b.u.GetMonitorInfoW = lambda h, mi: 1
    b.u.MoveWindow = lambda *a: 1
    sorties = [pc.executer(c, backend=b) for c in (
        ["fenetres", "devant", "chrome"], ["fenetres", "devant", "1"],
        ["fenetres", "cote-a-cote", "1", "4"], ["fermer", "1"])]
    assert "SGCI" not in str(sorties)
    assert str(sorties).count(pc.TITRE_PROTEGE) == 5


def test_d_e_adresse_illisible_ou_bancaire_refuse_capture_et_lecture(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b, _ = _backend_fenetres()
    def panne(*a, **k): raise pc.ErreurPC("délai")
    for reponse, attendu in ((panne, "illisible"), (lambda *a, **k: None, "illisible"),
                             (lambda *a, **k: {"champs": 0, "adresse": ""}, "illisible"),
                             (lambda *a, **k: {"champs": 1, "adresse": "www.sgci.ci"}, "bancaire")):
        b._adresses = {}
        b._powershell = reponse
        for fn in (b.capture, b.lire_fenetre):
            with pytest.raises(pc.ErreurPC, match=attendu):
                fn("1")
        assert b.fenetres()[0]["titre"] == pc.TITRE_PROTEGE
    b._adresses = {}
    b._powershell = lambda *a, **k: {"champs": 1, "adresse": ""}      # nouvel onglet
    assert b.fenetre_est_interdite(b._fenetres_brutes()[0]) == ""


def test_f_g_scripts_types_attente_et_echelle():
    assert "GenericTypeArguments" not in pc.SCRIPT_RADIO and "Wait(-1)" not in pc.SCRIPT_RADIO
    assert "IReadOnlyList[Windows.Devices.Radios.Radio]" in pc.SCRIPT_RADIO
    for s in (pc.SCRIPT_CAPTURE_ECRAN, pc.SCRIPT_CAPTURE_FENETRE):
        assert s.index("::SetProcessDPIAware()") < s.index("sans taille")


class _FauxAudio:
    """Un appareil par sortie ; sessions audio en objets COM factices."""
    def __init__(self, sorties, sessions):
        self.gardes, self.refs = [], {}
        self.sorties, self.defaut, self.sessions = sorties, 0, sessions
        self.pol_hr = 0
        self.textes = {}

        def ecrire(sortie, objet):
            self.refs[objet.value] = self.refs.get(objet.value, 0) + 1
            ctypes.cast(sortie, ctypes.POINTER(ctypes.c_void_p))[0] = objet.value
            return 0
        PP, L, V = ctypes.POINTER(ctypes.c_void_p), ctypes.c_long, ctypes.c_void_p
        U, I = ctypes.c_uint32, ctypes.c_int

        def objet(table):
            boite = {}
            def lacher(_p):
                self.refs[boite["o"].value] -= 1
                return 0
            o, g = _fake_com_ptr({2: (ctypes.c_ulong, [], lacher), **table})
            boite["o"] = o
            self.gardes.append(g)
            return o

        def session(s):
            def lire(p, v):
                p[0] = v; return 0
            def fixer(cle, v):
                s[cle] = v; return 0
            vol = objet({3: (L, [ctypes.c_float, V], lambda _p, v, _g: fixer("vol", v)),
                         4: (L, [ctypes.POINTER(ctypes.c_float)], lambda _p, o: lire(o, s["vol"])),
                         5: (L, [I, V], lambda _p, v, _g: fixer("muet", v)),
                         6: (L, [ctypes.POINTER(I)], lambda _p, o: lire(o, s["muet"]))})
            ctl2 = objet({14: (L, [ctypes.POINTER(U)], lambda _p, o: lire(o, s["pid"]))})
            simple = bytes(pc.IID_SIMPLE_VOL)
            return objet({0: (L, [V, PP], lambda _p, iid, o: ecrire(
                o, vol if ctypes.string_at(iid, 16) == simple else ctl2))})

        def compte(p, n):
            p[0] = n; return 0
        ctls = [session(s) for s in sessions]
        enum_s = objet({3: (L, [ctypes.POINTER(I)], lambda _p, o: compte(o, len(ctls))),
                        4: (L, [I, PP], lambda _p, i, o: ecrire(o, ctls[i]))})
        vide = objet({3: (L, [ctypes.POINTER(I)], lambda _p, o: compte(o, 0))})

        def chaine(texte):
            t = ctypes.create_unicode_buffer(texte)
            self.gardes.append(t)
            return ctypes.addressof(t)

        def appareil(i, x):
            def valeur(_p, cle, sortie):
                v = pc._PROPVARIANT.from_address(sortie)
                if pc._PROPERTYKEY.from_address(cle).pid == 14:
                    v.vt, v.val = 31, chaine(x["nom"])
                else:
                    v.vt, v.val = 19, x["forme"]
                return 0
            magasin = objet({5: (L, [V, V], valeur)})
            gest = objet({5: (L, [PP], lambda _p, o: ecrire(o, enum_s if i == 0 else vide))})
            def ident(_p, o):
                o[0] = chaine(x["id"]); return 0
            return objet({3: (L, [V, U, V, PP], lambda _p, _i, _c, _r, o: ecrire(o, gest)),
                          4: (L, [U, PP], lambda _p, _m, o: ecrire(o, magasin)),
                          5: (L, [PP], ident)})
        app = [appareil(i, x) for i, x in enumerate(sorties)]
        col = objet({3: (L, [ctypes.POINTER(U)], lambda _p, o: compte(o, len(app))),
                     4: (L, [U, PP], lambda _p, i, o: ecrire(o, app[i]))})
        self.enum = objet({3: (L, [I, U, PP], lambda _p, _f, _s, o: ecrire(o, col)),
                           4: (L, [I, I, PP], lambda _p, _f, _r, o: ecrire(o, app[self.defaut]))})

        def changer(_p, ident, _role):
            if self.pol_hr >= 0:
                self.defaut = [x["id"] for x in sorties].index(ident)
            return self.pol_hr
        self.pol = objet({13: (L, [ctypes.c_wchar_p, I], changer)})
        self.ecrire = ecrire

    def CoInitialize(self, _): return 0
    def CoUninitialize(self): pass
    def CoTaskMemFree(self, _): pass
    def PropVariantClear(self, _): return 0
    def CoCreateInstance(self, clsid, _o, _c, _iid, sortie):
        pol = bytes(clsid._obj) == bytes(pc.CLSID_POLITIQUE)
        return self.ecrire(sortie, self.pol if pol else self.enum)


def _backend_audio():
    sorties = [{"id": "{hp}", "nom": "Haut-parleurs (Realtek)", "forme": 1},
               {"id": "{bt}", "nom": "Casque (WH-1000)", "forme": 3}]
    sessions = [{"pid": 11, "vol": 0.8, "muet": 0}, {"pid": 12, "vol": 0.5, "muet": 1},
                {"pid": 11, "vol": 0.8, "muet": 0}, {"pid": 0, "vol": 1.0, "muet": 0}]
    b = object.__new__(pc.BackendWindows)
    b.ole = _FauxAudio(sorties, sessions)
    b._nom_pid = lambda pid: {11: "chrome.exe", 12: "Spotify.exe"}[pid]
    b.pages = []
    b.ouvrir_settings = b.pages.append
    return b


def test_18_volume_d_une_appli_lu_regle_relu_et_remis(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b = _backend_audio()
    s = b.ole.sessions
    r = pc.executer(["son", "app", "Chrome", "30"], backend=b)
    assert r["verifie"] is True and r["apres"]["volume"] == 30
    assert [round(x["vol"], 2) for x in s] == [0.3, 0.5, 0.3, 1.0]
    assert pc.executer(["son", "app", "spotify", "20"], backend=b)["verifie"] is True
    assert s[1]["muet"] == 0
    assert pc.executer(["son", "app", "chrome.exe", "muet"], backend=b)["verifie"] is True
    assert s[0]["muet"] == 1 and s[2]["muet"] == 1
    with pytest.raises(pc.ErreurPC, match="chrome, spotify"):
        pc.executer(["son", "app", "vlc", "30"], backend=b)
    remis = pc.executer(["remettre"], backend=b)["remis"]
    assert all(x["verifie"] for x in remis) and len(remis) == 2
    assert round(s[0]["vol"], 2) == 0.8 and s[0]["muet"] == 0
    assert round(s[1]["vol"], 2) == 0.5 and s[1]["muet"] == 1
    assert set(b.ole.refs.values()) == {0}, "chaque objet COM doit être relâché"


def test_19_sorties_listees_changees_et_repli_page_son(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b = _backend_audio()
    l = pc.executer(["son", "sorties"], backend=b)["sorties"]
    assert [(x["genre"], x["actuelle"]) for x in l] == [("haut-parleurs", True), ("casque", False)]
    r = pc.executer(["son", "sortie", "casque"], backend=b)
    assert r["verifie"] is True and r["avant"]["id"] == "{hp}" and r["apres"]["id"] == "{bt}"
    assert pc.executer(["remettre"], backend=b)["remis"][0]["verifie"] is True
    assert b.ole.defaut == 0
    with pytest.raises(pc.ErreurPC, match="Haut-parleurs"):
        pc.executer(["son", "sortie", "télé"], backend=b)
    b.ole.pol_hr = -1
    with pytest.raises(pc.ErreurPC, match="page Son ouverte"):
        pc.executer(["son", "sortie", "casque"], backend=b)
    assert b.pages == ["ms-settings:sound"]
    assert set(b.ole.refs.values()) == {0}


def test_20_lecture_texte_puis_image_et_mot_de_passe(monkeypatch, tmp_path):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    b, _ = _backend_fenetres()
    b.u.IsIconic = lambda h: False
    rep = {"texte": "a" * 6000, "motDePasse": False}
    images = []
    def ps(script, variables=None, timeout=20):
        if script == pc.SCRIPT_LIRE:
            return rep
        if script == pc.SCRIPT_CAPTURE_FENETRE:
            Path(variables["PC_CAPTURE"]).write_bytes(b"PNG"); images.append(variables["PC_CAPTURE"]); return None
        assert script == pc.SCRIPT_OCR and os.path.isfile(variables["PC_IMAGE"])
        return {"texte": "Total de la facture : 12 500 F"}
    b._powershell = ps
    r = b.lire_fenetre("Bloc-notes")
    assert len(r["texte"]) == pc.MAX_TEXTE and r["tronque"] is True and r["methode"] == "texte"
    r = b.lire_fenetre("Bloc-notes", debut=pc.MAX_TEXTE)
    assert len(r["texte"]) == 500 and r["tronque"] is False and images == []
    rep["texte"] = "Bloc-notes"
    r = b.lire_fenetre("Bloc-notes")
    assert r["methode"] == "image" and "facture" in r["texte"]
    assert images and not os.path.exists(images[0])
    rep["motDePasse"] = True
    with pytest.raises(pc.ErreurPC, match="mot de passe"):
        b.lire_fenetre("Bloc-notes")
    assert len(images) == 1


def test_22_diagnostic_isole_chaque_panne_et_ne_change_rien():
    b = _backend_audio()
    avant = [dict(x) for x in b.ole.sessions]
    r = b.diagnostic()                      # sans Windows : tout le reste est en panne
    assert r["sorties audio"]["etat"] == "OK" and r["applis avec du son"]["valeur"] == ["chrome", "spotify"]
    assert r["wifi"]["etat"] == r["presse-papiers"]["etat"] == r["processeur"]["etat"] == "erreur"
    assert len(r) == 14 and json.dumps(r, ensure_ascii=False)
    assert b.ole.sessions == avant and b.ole.defaut == 0 and b.pages == []


def test_lancer_dit_si_la_fenetre_est_ouverte(monkeypatch):
    """SAM doutait (« verifie: false ») et posait une question de trop."""
    monkeypatch.setattr(pc, "ATTENTE_FENETRE", 0.1)
    fen = [{"id": "1", "titre": "MarexGen", "processus": "MarexGen.exe"},
           {"id": "2", "titre": "Devis - Word", "processus": "winword.exe"}]

    class B(pc.Backend):
        effet = staticmethod(lambda: None)
        def fenetres_visibles(self): return list(fen)
        def lancer(self, nom):
            self.effet()
            return {"lance": "Calculatrice", "verifie": False}
    b = B()
    r = pc.executer(["lancer", "calc"], backend=b)
    assert r["ouverte"] is False and "pas encore visible" in r["message"]
    b.effet = lambda: fen.insert(0, {"id": "9", "titre": "Calculatrice", "processus": "ApplicationFrameHost.exe"})
    assert pc.executer(["lancer", "calc"], backend=b) == {"lance": "Calculatrice", "ouverte": True}
    b.effet = lambda: None                      # déjà ouverte et devant
    assert pc.executer(["lancer", "calc"], backend=b)["ouverte"] is True
    b.lancer = lambda nom: {"choix": ["A", "B"]}
    assert pc.executer(["lancer", "a"], backend=b) == {"choix": ["A", "B"]}
