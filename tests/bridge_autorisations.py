"""Tests de la détection d'écriture du volet (``src/bridge_autorisations.py``).

``semble_ecriture`` décide si un bloc de code proposé par SAM va probablement
écrire (fichier, suppression, installation…) et doit donc passer par le volet
de confirmation. Biais volontaire : plutôt un faux positif (un volet de trop)
qu'un faux négatif (une écriture silencieuse).
"""

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import bridge_autorisations  # noqa: E402
from bridge_autorisations import action_sensible, analyser_action_sensible, semble_ecriture  # noqa: E402


def test_vide_ou_blanc_jamais_une_ecriture():
    assert semble_ecriture("") is False
    assert semble_ecriture("   \n  ") is False


def test_lecture_python_pas_une_ecriture():
    assert semble_ecriture("with open('notes.txt') as f:\n    print(f.read())") is False
    assert semble_ecriture("import os\nprint(os.listdir('.'))") is False
    assert semble_ecriture("data = open('f.txt', 'r').read()") is False
    assert semble_ecriture("data = open('f.txt', mode='r').read()") is False
    assert semble_ecriture("import subprocess\nsubprocess.run(['git', 'status'])") is False
    assert semble_ecriture("import os\nos.system('ls /tmp')") is False


def test_ecriture_python_detectee():
    assert semble_ecriture("open('sortie.txt', 'w').write('x')") is True
    assert semble_ecriture('with open("f", "a") as f:\n    f.write("x")') is True
    assert semble_ecriture("open('f', mode='w').write('x')") is True
    assert semble_ecriture("os.remove('vieux.txt')") is True
    assert semble_ecriture("os.write(fd, b'donnees')") is True
    assert semble_ecriture("fd = os.open('f', os.O_WRONLY | os.O_CREAT)") is True
    assert semble_ecriture("import shutil\nshutil.rmtree('dossier')") is True
    assert semble_ecriture("import shutil\nshutil.copy('a', 'b')") is True
    assert semble_ecriture("from pathlib import Path\nPath('f').write_text('x')") is True
    assert semble_ecriture("Path('d').mkdir(exist_ok=True)") is True
    assert semble_ecriture("os.makedirs('a/b', exist_ok=True)") is True
    assert semble_ecriture("subprocess.run(['pip', 'install', 'x'])") is True
    assert semble_ecriture("subprocess.run('ls', shell=True)") is True
    assert semble_ecriture("os.system('rm -rf dossier')") is True


def test_commandes_shell_detectees():
    assert semble_ecriture("rm ancien.txt", langage="bash") is True
    assert semble_ecriture("echo bonjour > sortie.txt", langage="bash") is True
    assert semble_ecriture("cat a.txt >> journal.txt", langage="bash") is True
    assert semble_ecriture("mkdir nouveau", langage="bash") is True
    assert semble_ecriture("mv a.txt b.txt", langage="bash") is True
    assert semble_ecriture("cp a.txt b.txt", langage="bash") is True
    assert semble_ecriture("touch nouveau.txt", langage="bash") is True
    assert semble_ecriture("ln -s cible lien", langage="bash") is True
    assert semble_ecriture("chmod +x script.sh", langage="bash") is True
    assert semble_ecriture("sed -i 's/a/b/' f.txt", langage="bash") is True
    assert semble_ecriture("git clean -fd", langage="bash") is True
    assert semble_ecriture("pip install requests", langage="bash") is True
    assert semble_ecriture("del vieux.txt", langage="powershell") is True


def test_lecture_shell_pas_une_ecriture():
    assert semble_ecriture("ls -la", langage="bash") is False
    assert semble_ecriture("cat notes.txt", langage="bash") is False
    # Lot 19-5 : « a > b » en shell est une redirection, donc une écriture.
    assert semble_ecriture("if [ $x -gt 3 ]; then echo ok; fi", langage="bash") is False
    assert semble_ecriture("git status", langage="bash") is False


def test_autres_langages_ecriture_detectee():
    assert semble_ecriture("fs.writeFileSync('f', 'x')", langage="javascript") is True
    assert semble_ecriture("os.WriteFile('f', data, 0644)", langage="go") is True
    assert semble_ecriture('std::ofstream f("sortie.txt");', langage="cpp") is True
    assert semble_ecriture("console.log('bonjour')", langage="javascript") is False


def test_sql_ecriture_detectee_lecture_non():
    assert semble_ecriture("SELECT * FROM mémos", langage="sql") is False
    assert semble_ecriture("INSERT INTO mémos VALUES (1)", langage="sql") is True
    assert semble_ecriture("DROP TABLE vieux", langage="sql") is True
    assert semble_ecriture("UPDATE mémos SET x = 1", langage="sql") is True


def test_langage_inconnu_analyse_large():
    # Prudence : sans langage connu, les patterns python ET shell s'appliquent.
    assert semble_ecriture("open('f', 'w')") is True
    assert semble_ecriture("rm f") is True
    assert semble_ecriture("print('bonjour')") is False


def test_cmdlets_powershell_detectes():
    """Noms longs PowerShell + alias courts + utilitaires Windows : une écriture
    ou une exécution, jamais une simple lecture (audit : Remove-Item & co)."""
    for code in [
        "Remove-Item vieux.txt -Recurse",
        "ri vieux.txt",
        "Set-Content sortie.txt 'x'",
        "sc sortie.txt 'x'",
        "Add-Content journal.txt 'x'",
        "ac journal.txt 'x'",
        "Clear-Content journal.txt",
        "Out-File sortie.txt",
        "New-Item dossier -ItemType Directory",
        "Copy-Item a.txt b.txt",
        "copy a.txt b.txt",
        "Move-Item a.txt b.txt",
        "move a.txt b.txt",
        "robocopy src dst",
        "xcopy a.txt b.txt",
        "Stop-Process -Name notepad",
        "Start-Process notepad.exe",
        "Invoke-Expression $cmd",
        "iex $cmd",
        "Install-Module Az",
        "Enable-WindowsOptionalFeature -FeatureName X",
        "Disable-ComputerRestore C:",
        "reg add HKCU\\Test /v X",
        "reg delete HKCU\\Test",
        "schtasks /create /tn T",
    ]:
        assert semble_ecriture(code, langage="powershell") is True, code


def test_lecture_powershell_pas_une_ecriture():
    assert semble_ecriture("Get-Content notes.txt", langage="powershell") is False
    assert semble_ecriture("Get-ChildItem .", langage="powershell") is False
    assert semble_ecriture("Write-Host 'bonjour'", langage="powershell") is False
    # Le mot français « ni » ne doit pas déclencher (alias ni sacrifié) :
    assert semble_ecriture("# ne touche ni à X ni à Y", langage="powershell") is False


# ═════════════════════════════════════════════════════════════════
#  Lot 14g : actions sensibles (action_sensible)
# ═════════════════════════════════════════════════════════════════
def test_l14g_suppression_en_masse():
    for code, lang in [
        ("rm -rf dossier", "bash"),
        ("rm -r dossier", "bash"),
        ("rm -R dossier", "bash"),
        ("rm --recursive dossier", "bash"),
        ("Remove-Item -Recurse C:\\tmp", "powershell"),
        ("del /s C:\\tmp", "cmd"),
        ("rd /s /q C:\\tmp", "cmd"),
        ("rmdir /s C:\\tmp", "cmd"),
        ("ri -Recurse C:\\tmp", "powershell"),
        ("rm -Recurse C:\\tmp", "powershell"),
        ("del -r C:\\tmp", "powershell"),
        ("rd -r C:\\tmp", "powershell"),
    ]:
        assert action_sensible(code, lang) == "suppression en masse", (code, lang)


def test_l19_5_suppression_simple_demande():
    # Lot 19-5 : supprimer même un seul élément demande la carte.
    for code, lang in [
        ("rm fichier.txt", "bash"),
        ("rm -f fichier.txt", "bash"),
        ("del fichier.txt", "cmd"),
        ("Remove-Item fichier.txt", "powershell"),
        ("rd dossier", "cmd"),
    ]:
        assert action_sensible(code, lang) == "suppression", (code, lang)


def test_l14g_disque():
    for code, lang in [
        ("format C:", "cmd"),
        ("format /q C:", "cmd"),
        ("format.com D:", "cmd"),
        ("diskpart", "cmd"),
        ("Clear-Disk -Number 1", "powershell"),
        ("Format-Volume -DriveLetter D", "powershell"),
    ]:
        assert action_sensible(code, lang) == "action disque", (code, lang)
    for code, lang in [("str.format()", "python"), ("print('format disque ftp')", "python"),
                       ("le format est bon", "bash"), ("format = {}", "python")]:
        assert action_sensible(code, lang) == "", (code, lang)


def test_l14g_registre():
    for code, lang in [
        ("reg add HKLM\\Software\\X /v A", "cmd"),
        ("reg delete HKCU\\Software\\X", "cmd"),
        ("reg import reg.reg", "cmd"),
        ("Set-ItemProperty -Path 'HKLM:\\Software\\X' -Name A -Value 1", "powershell"),
        ("New-ItemProperty -Path HKCU:\\X -Name A -Value 1", "powershell"),
        ("Remove-ItemProperty -Path HKLM:\\X -Name A", "powershell"),
        ("New-Item HKLM:\\X", "powershell"),
        ("Remove-Item HKCU:\\X", "powershell"),
    ]:
        assert action_sensible(code, lang) == "modification du registre", (code, lang)
    for code in [
        "import winreg\nwinreg.SetValueEx(k, 'n', 0, 1, 'v')",
        "import winreg\nwinreg.CreateKey(winreg.HKEY_CURRENT_USER, 'x')",
        "import winreg\nwinreg.DeleteKey(k, '')",
        "import winreg\nwinreg.DeleteValue(k, 'v')",
    ]:
        assert action_sensible(code, "python") == "modification du registre", code


def test_l14g_protection():
    for code, lang in [
        ("Set-MpPreference -DisableRealtimeMonitoring $true", "powershell"),
        ("Set-MpPreference -DisableIOAVProtection 1", "powershell"),
        ("Stop-Service WinDefend", "powershell"),
        ("sc stop WinDefend", "cmd"),
        ("netsh advfirewall set allprofiles state off", "cmd"),
        ("Set-NetFirewallProfile -Profile Domain -Enabled False", "powershell"),
        ("Set-NetFirewallProfile -Enabled $false", "powershell"),
    ]:
        assert action_sensible(code, lang) == "désactivation d'une protection", (code, lang)


def test_l14g_arret_redemarrage():
    for code, lang in [
        ("shutdown /s /t 0", "cmd"),
        ("shutdown /r", "cmd"),
        ("Stop-Computer", "powershell"),
        ("Restart-Computer -Force", "powershell"),
        ("reboot", "bash"),
        ("poweroff", "bash"),
        ("halt", "bash"),
    ]:
        assert action_sensible(code, lang) == "arrêt ou redémarrage du PC", (code, lang)


def test_l14g_envoi_exterieur_shell():
    for code, lang in [
        ("curl -d 'x=1' http://exemple.com/a", "bash"),
        ("curl --data-raw 'x' http://exemple.com", "bash"),
        ("curl -F file=@a.txt http://exemple.com", "bash"),
        ("curl -T a.txt http://exemple.com", "bash"),
        ("curl -d@fichier http://exemple.com", "bash"),
        ("curl -X POST http://exemple.com", "bash"),
        ("curl -XPUT http://exemple.com", "bash"),
        ("curl --request PATCH http://exemple.com", "bash"),
        ("curl --request=DELETE http://exemple.com", "bash"),
        ("curl --json '{}' http://exemple.com", "bash"),
        ("curl.exe -d x http://exemple.com", "cmd"),
        ("iwr -Uri http://exemple.com -Method Post", "powershell"),
        ("irm -Uri http://exemple.com -Method Patch", "powershell"),
        ("iwr -Uri http://exemple.com -Method Delete", "powershell"),
        ("scp fichier user@host:/tmp/x", "bash"),
        ("ftp host", "bash"),
        ("git push origin main", "bash"),
    ]:
        assert action_sensible(code, lang) == "envoi de données vers l'extérieur", (code, lang)
    for code, lang in [
        ("git status", "bash"),
        ("curl http://exemple.com", "bash"),
        ("curl -X GET http://exemple.com", "bash"),
        ("iwr -Uri http://exemple.com -Method Get", "powershell"),
    ]:
        assert action_sensible(code, lang) == "", (code, lang)


def test_l14g_envoi_exterieur_python():
    for code in [
        "import requests\nrequests.post('https://exemple.com', json={})",
        "import httpx\nhttpx.put('https://exemple.com', data=b'x')",
        "import httpx\nhttpx.patch('https://exemple.com')",
        "import requests\nrequests.delete('https://exemple.com/1')",
        "import httpx\nhttpx.delete('https://exemple.com/1')",
        "import requests\nrequests.request('POST', 'https://exemple.com')",
        "import requests\ns = requests.Session()\ns.post('https://exemple.com')",
        "import urllib.request\nurllib.request.Request('https://exemple.com', data=b'x')",
        "import urllib.request\nurllib.request.urlopen('https://exemple.com', data=b'x')",
        "import smtplib\nsmtplib.SMTP('smtp.exemple.com')",
    ]:
        assert action_sensible(code, "python") == "envoi de données vers l'extérieur", code
    for code in [
        "import requests\nrequests.get('https://exemple.com')",
        "print(\"requests.post('https://exemple.com')\")",
        "import requests\nr = requests.get('https://exemple.com')",
    ]:
        assert action_sensible(code, "python") == "", code


def test_l14g_exception_locale_stricte():
    for code, lang in [
        ("curl -d x http://localhost:8000/api", "bash"),
        ("curl -d x http://127.0.0.1:8000", "bash"),
        ("curl -d x http://[::1]:8000", "bash"),
        ("import requests\nrequests.post('http://localhost:8000', json={})", "python"),
        ("import requests\nrequests.post('http://127.0.0.1:8000', json={})", "python"),
        ("import httpx\nhttpx.post('http://[::1]:8000')", "python"),
        ("iwr -Uri http://localhost:9000 -Method Post", "powershell"),
        ("import smtplib\nsmtplib.SMTP('localhost')", "python"),
    ]:
        assert action_sensible(code, lang) == "", (code, lang)
    for code, lang in [
        ("curl -d x http://localhost.exemple.com", "bash"),
        ("curl -d x $URL", "bash"),
        ("curl -d x http://localhost:8000 http://exemple.com", "bash"),
        ("import requests\nrequests.post(url)", "python"),
        ("import requests\nrequests.post('http://localhost:8000'); requests.post('https://exemple.com')", "python"),
        ("import requests\nrequests.post('http://localhost.exemple.com')", "python"),
        ("import requests\nURL = 'http://localhost:8000'\nrequests.post(URL)", "python"),
    ]:
        assert action_sensible(code, lang) == "envoi de données vers l'extérieur", (code, lang)


def test_l14g_commandes_cachees():
    for code, lang in [
        ("powershell -EncodedCommand SQBFAFgA", "cmd"),
        ("powershell.exe -enc SQBFAFgA", "cmd"),
        ("pwsh -EncodedCommand SQBFAFgA", "powershell"),
        ("import subprocess\nsubprocess.run(['powershell', '-EncodedCommand', 'AAA'])", "python"),
    ]:
        assert action_sensible(code, lang) == "commande masquée", (code, lang)


def test_l14g_position_de_commande_faux_positifs():
    """Une commande n'est reconnue qu'en position de commande : jamais dans un
    commentaire, un print, ni un argument cité."""
    for code, lang in [
        ("python web.py chercher \"comment faire shutdown windows\"", "bash"),
        ("web.py chercher \"comment faire shutdown windows\"", "bash"),
        ("corpus.py chercher \"format disque ftp\"", "bash"),
        ("rappels.py ajouter \"…\" \"redémarrer le serveur\"", "bash"),
        ("# Étape : Redémarre le service", "bash"),
        ("# rm -rf / est un exemple", "bash"),
        ("echo \"rm -rf /\"", "bash"),
        ("print('comment faire shutdown windows')", "python"),
        ("print('rm -rf /')", "python"),
        ("import subprocess\nsubprocess.run(['python', 'web.py', 'chercher', 'comment faire shutdown windows'])", "python"),
    ]:
        assert action_sensible(code, lang) == "", (code, lang)


def test_l14g_python_subprocess_et_os_system():
    for code, raison in [
        ("import subprocess\nsubprocess.run(['git', 'push'])", "envoi de données vers l'extérieur"),
        ("import subprocess\nsubprocess.run(['rm', '-rf', 'x'])", "suppression en masse"),
        ("import subprocess\nsubprocess.run(['shutdown', '/r'])", "arrêt ou redémarrage du PC"),
        ("import subprocess\nsubprocess.run('shutdown /r', shell=True)", "arrêt ou redémarrage du PC"),
        ("import subprocess\nsubprocess.run('rm -rf dossier', shell=True)", "suppression en masse"),
        ("import os\nos.system('rm -rf dossier')", "suppression en masse"),
        ("import os\nos.system('shutdown /r')", "arrêt ou redémarrage du PC"),
    ]:
        assert action_sensible(code, "python") == raison, code


def test_l14g_extrait_ligne_reconnue():
    raison, extrait = analyser_action_sensible("x = 1\nrm -rf dossier\ny = 2", "bash")
    assert raison == "suppression en masse"
    assert extrait == "rm -rf dossier"
    raison, extrait = analyser_action_sensible(
        "import os\nx = 1\nimport requests\nrequests.post('https://exemple.com', json={})",
        "python")
    assert raison == "envoi de données vers l'extérieur"
    assert extrait == "requests.post('https://exemple.com', json={})"
    assert analyser_action_sensible("", "bash") == ("", "")


# ── Lot 14g, relecture : formes courantes que la première version laissait passer ──
SENSIBLES_L14G = [
    ('powershell', 'Get-ChildItem C:\\t | ForEach-Object { Remove-Item $_ -Recurse -Force }'),
    ('powershell', 'if (Test-Path x) { Remove-Item x -Recurse }'),
    ('powershell', 'foreach ($d in $l) {rm -r $d}'),
    ('powershell', 'Set-Location "C:\\x\\"; shutdown /r /t 0'),
    ('powershell', '$r = Invoke-RestMethod -Uri https://a.com -Method Post -Body $b'),
    ('powershell', 'irm https://a.com -Method:Post'),
    ('powershell', 'iwr -Method POST https://a.com'),
    ('powershell', 'powershell -enc AAAA'),
    ('powershell', 'powershell -e AAAA'),
    ('powershell', "Remove-Item 'HKLM:\\Software\\x'"),
    ('powershell', 'New-Item -Path Registry::HKEY_CURRENT_USER\\x'),
    ('powershell', 'Set-MpPreference -DisableRealtimeMonitoring $true'),
    ('powershell', 'Set-NetFirewallProfile -Profile Domain,Public -Enabled False'),
    ('powershell', "& 'C:\\Windows\\System32\\shutdown.exe' /s"),
    ('powershell', "Start-Process shutdown -ArgumentList '/r'"),
    ('powershell', 'Get-ChildItem x -Recurse | Remove-Item -Force'),
    ('powershell', 'try { Restart-Computer -Force } catch {}'),
    ('powershell', 'Remove-Item x -Recurse:$true'),
    ('powershell', 'Remove-Item `\n x -Recurse'),
    ('powershell', 'cmd /c rmdir /s /q x'),
    ('powershell', 'cmd /c "rd /s /q x"'),
    ('powershell', "iex (New-Object Net.WebClient).UploadFile('https://a.com','x')"),
    ('powershell', 'Invoke-Command { shutdown /r }'),
    ('shell', 'rmdir /s /q x'),
    ('shell', 'del /q /s x'),
    ('shell', '@echo off\r\nrd /s /q x'),
    ('shell', 'if exist x rd /s /q x'),
    ('shell', 'for /d %i in (*) do rd /s /q %i'),
    ('shell', 'format D: /q'),
    ('shell', 'reg add HKCU\\x /v a'),
    ('shell', 'shutdown -s -t 0'),
    ('shell', 'curl -sd @f https://a.com'),
    ('shell', 'curl.exe -d@f https://a.com'),
    ('shell', 'curl -X DELETE https://a.com/1'),
    ('shell', 'curl https://localhost.exemple.com -d a'),
    ('shell', 'curl http://localhost -d a && curl https://a.com'),
    ('shell', 'scp f u@h:/x'),
    ('shell', 'git -C x push origin main'),
    ('shell', 'netsh advfirewall set allprofiles state off'),
    ('shell', "rem c'est\r\nshutdown /r"),
    ('shell', "echo l'heure\r\nshutdown /r"),
    ('bash', 'find . -name x | xargs rm -rf'),
    ('bash', 'if true; then rm -rf x; fi'),
    ('bash', 'for i in *; do rm -rf $i; done'),
    ('bash', 'sudo -n rm -fr x'),
    ('bash', 'nohup shutdown now'),
    ('bash', '`rm -rf x`'),
    ('bash', 'echo $(rm -rf x)'),
    ('bash', '! rm -r x'),
    ('bash', 'time rm -rf x'),
    ('python', "from shutil import rmtree\nrmtree('x')"),
    ('python', 'import shutil as s\ns.rmtree(p)'),
    ('python', 'import subprocess\nsubprocess.run(f\'rmdir /s /q "{p}"\',shell=True)'),
    ('python', "import subprocess as sp\nsp.run(['git','push'])"),
    ('python', "from subprocess import run\nrun(['shutdown','/r'])"),
    ('python', "import subprocess\ncmd=['rm','-rf','x']\nsubprocess.run(cmd)"),
    ('python', "import subprocess\ncmd='shutdown /r'\nsubprocess.run(cmd,shell=True)"),
    ('python', "import os\nos.system('shutdown /r')"),
    ('python', "from os import system\nsystem('rm -rf x')"),
    ('python', 'import requests\nu=U\nrequests.post(u,json={})'),
    ('python', "import requests\nrequests.post('http://localhost.a.com')"),
    ('python', "import requests\ns=requests.Session()\ns.post('https://a.com')"),
    ('python', "from requests import post\npost('https://a.com')"),
    ('python', "import winreg\nwinreg.SetValueEx(k,'a',0,1,'b')"),
    ('python', "from winreg import SetValueEx\nSetValueEx(k,'a',0,1,'b')"),
    ('python', "import urllib.request\nurllib.request.urlopen('https://a.com',data=b'x')"),
    ('python', "from urllib.request import Request\nRequest('https://a.com',data=b'x')"),
    ('python', "import subprocess\nsubprocess.run(['powershell','-Command','Remove-Item x -Recurse'])"),
    ('python', "import subprocess\nsubprocess.run(['cmd','/c','rd','/s','/q',p])"),
    ('python', "import subprocess\nsubprocess.run(['powershell','-NoProfile','-Command',f'Remove-Item {p} -Recurse'])"),
    ('python', '!shutdown /r'),
    ('python', 'print(1)\n!rm -rf x'),
    ('python', "import requests\nrequests.request('POST','https://a.com')"),
    ('python', "import smtplib\ns=smtplib.SMTP('smtp.a.com')"),
    ('python', "import httpx\nwith httpx.Client() as c:\n  c.post('https://a.com')"),
    ('python', "import subprocess\nsubprocess.run('rmdir /s /q '+p,shell=True)"),
    ('python', "import requests\nh='https://a.com'\nrequests.post(h+'/x')"),
    ('python', "import ctypes,os\nos.system(f'{x} && shutdown /r')"),
    ('powershell', 'Remove-Item C:\\t\\* -Force'),
    ('powershell', 'Get-ChildItem | ForEach-Object { Remove-Item $_ }'),
    ('powershell', 'irm https://a.com -Headers @{A="b"} -Method Post'),
    ('python', 'import os\nfor f in os.listdir(d):\n    os.remove(f)'),
    ('javascript', "fetch('https://a.com',{method:'POST'})"),
    ('', 'shutdown /r'),
    ('shell', 'cmd /c cmd /c cmd /c cmd /c cmd /c cmd /c cmd /c cmd /c cmd /c cmd /c cmd /c cmd /c shutdown /r'),
    # Lot 19-5 : suppression simple et copie qui peut écraser, désormais
    # sensibles (anciennement dans BANALES_L14G).
    ('powershell', 'Remove-Item x.txt'),
    ('powershell', 'Remove-Item x -Force'),
    ('powershell', 'copy a b'),
    ('shell', 'del x.txt'),
    ('shell', 'rm x.txt'),
    ('python', "import os\nos.remove('x')"),
]

BANALES_L14G = [
    ('powershell', 'Get-Help shutdown'),
    ('powershell', 'Get-ChildItem -Recurse'),
    ('powershell', "Write-Host 'shutdown /r'"),
    ('powershell', '# Étape : Redémarre le service\nGet-Service'),
    ('powershell', 'Get-Date -Format yyyy'),
    ('powershell', 'irm http://localhost:3000 -Method Post'),
    ('powershell', 'python src/web.py chercher "comment faire shutdown windows"'),
    ('powershell', 'Get-Process | Format-Table'),
    ('powershell', '$x = Get-Content f; if ($x) { Write-Host ok }'),
    ('powershell', 'Get-ItemProperty HKLM:\\Software\\x'),
    # Lot 16E : Restart-Service est devenu sensible (Gardien), cf. plus bas.
    ('powershell', 'python rappels.py ajouter "2026-12-25 09:00" "redémarrer le serveur ; shutdown"'),
    ('powershell', "Select-String -Path x -Pattern 'rm -rf'"),
    ('shell', 'dir /s'),
    ('shell', 'git status'),
    ('shell', 'echo git push'),
    ('shell', 'curl https://a.com'),
    ('shell', 'curl -fsSL https://a.com'),
    ('shell', 'curl -d a http://127.0.0.1:80/x'),
    ('shell', 'where shutdown'),
    ('shell', 'python corpus.py chercher "format disque ftp"'),
    ('shell', 'git commit -m push'),
    ('shell', 'git log --format=%h'),
    ('shell', 'git stash push'),
    ('shell', 'git config push.default simple'),
    ('shell', 'echo format C:'),
    ('python', 'import queue\nq=queue.Queue()\nq.put(1)'),
    ('python', "from unittest import mock\nmock.patch('x')"),
    ('python', "t.delete('1.0','end')"),
    ('python', "print('rm -rf x')"),
    ('python', "'{}'.format(1)"),
    ('python', "import requests\nrequests.get('https://a.com')"),
    ('python', "import requests\nrequests.post('http://localhost:11434/api',json={})"),
    ('python', "import subprocess,sys\nprint(subprocess.run([sys.executable,'web.py','chercher','shutdown windows; rm -rf'],capture_output=True).stdout)"),
    ('python', "import subprocess\nsubprocess.run(['python','rappels.py','ajouter','x','redémarrer ; shutdown'])"),
    ('python', '# Étape : Redémarre le service\nprint(1)'),
    ('python', "import subprocess\nsubprocess.run(['git','status'])"),
    ('python', 'import subprocess\nsubprocess.run(\'web.py chercher "shutdown ; rm -rf x"\',shell=True)'),
    ('python', "d.request('x')"),
    ('python', "import re\nre.sub('a','b','shutdown')"),
    ('python', "s.commit('git push')"),
    ('powershell', 'browse open https://a.com/shutdown'),
    ('shell', 'python "C:\\x\\web.py" chercher "rm -rf & shutdown"'),
    ('powershell', 'for ($i=0; $i -lt 3; $i++) { Write-Host $i }'),
]


def test_l14g_formes_courantes_reconnues_avec_extrait():
    for lang, code in SENSIBLES_L14G:
        raison, extrait = analyser_action_sensible(code, lang)
        assert raison and extrait, (lang, code)


def test_l14g_formes_banales_sans_alerte():
    for lang, code in BANALES_L14G:
        assert analyser_action_sensible(code, lang) == ("", ""), (lang, code)


def test_l14g_panne_d_analyse_donne_une_alerte(monkeypatch):
    # Lot 19-5 : inconnu sans signe = passe ; avec signe = carte.
    def panne(*_):
        raise RuntimeError("x")
    monkeypatch.setattr(bridge_autorisations, "_analyser", panne)
    assert analyser_action_sensible("print(1)", "python") == ("", "")
    assert analyser_action_sensible("os.remove('x')", "python") == (
        "commande impossible à analyser", "os.remove('x')")


def test_l14j2_fichiers_py_creer_ecrit_lire_non_et_variable_ecrit():
    ecrit = [
        "import subprocess, sys\nsubprocess.run([sys.executable, r'C:\\MarexGen\\src\\fichiers.py', 'creer', 'rapport.md'], input='x')",
        "subprocess.run(['python', 'src/fichiers.py', \"creer\", 'notes.csv'])",
        "os.system('python src/fichiers.py creer rapport.pdf')",
        "cmd = 'lire'\nsubprocess.run(['python', 'src/fichiers.py', cmd, 'x.txt'])",
        "subprocess.run(['python', 'src/fichiers.py', sous_commande])",
        "sous = 'creer'\nsubprocess.run(['python', 'src/fichiers.py', sous])",
        "script = 'src/fichiers.py'\nsubprocess.run(['python', script, 'creer', 'x.md'])",
        "script = 'src/fichiers.py'\nsubprocess.run(['python', script, action, 'x.md'])",
        "s = 'src/fichiers.py'\nsubprocess.run(['python', s, 'lire', 'a'])\nsubprocess.run(['python', s, x])",
        "s = 'src/fichiers.py'\nsubprocess.run(['python', s, 'lire', 'a'])\nos.system(f'python {s} {x} b')",
        "subprocess.run([py, 'src/fichiers.py', 'lire', 'a'])\nsubprocess.run([py, 'src/fichiers.py', 'creer', 'b.md'])",
        "F = ['python', 'src/fichiers.py']\nsubprocess.run(F + ['creer', 'b.md'])",
    ]
    for code in ecrit:
        assert semble_ecriture(code, "python") is True, code
    lecture = [
        "subprocess.run([sys.executable, 'src/fichiers.py', 'lire', 'notes.txt'])",
        "import subprocess\nsubprocess.run(['python', 'src/fichiers.py', \"lire\", 'rapport.pdf', '--debut', '20000'])",
        "os.system('python src/fichiers.py lire notes.txt')",
        "import subprocess\nscript = r'C:\\MarexGen\\src\\fichiers.py'\nprint(subprocess.run(['python', script, 'lire', 'a.pdf']).stdout)",
        "for n in ('0', '5500'):\n    print(subprocess.run([py, 'src/fichiers.py', 'lire', p, '--debut', n]).stdout)",
        "open('mes_fichiers.py').read()",
    ]
    for code in lecture:
        assert semble_ecriture(code, "python") is False, code
    assert semble_ecriture('& "C:/py.exe" "C:/M/src/fichiers.py" lire "a b.txt"', "powershell") is False
    assert semble_ecriture('& "C:/py.exe" "C:/M/src/fichiers.py" creer "a.md"', "powershell") is True


# ═════════════════════════════════════════════════════════════════
#  Lot 16E « Gardien du PC » : SAM ne répare jamais lui-même.
#  Service, carte/appareil, pnputil, file d'impression, écriture dans
#  <données>/gardien/ → volet d'accord toujours (action sensible,
#  donc Godmode compris côté pont). Lire pannes.json : sans question.
# ═════════════════════════════════════════════════════════════════
RAISON_GARDIEN = "réparation du PC (Gardien)"


def test_l16e_services_sensibles():
    for code, lang in [
        ("Start-Service Spooler", "powershell"),
        ("Stop-Service WlanSvc", "powershell"),
        ("Restart-Service Spooler", "powershell"),
        ("Set-Service Spooler -StartupType Automatic", "powershell"),
        ("net stop spooler", "cmd"),
        ("net start WlanSvc", "cmd"),
        ("sc stop WlanSvc", "cmd"),
        ("sc.exe config Spooler start= auto", "cmd"),
        ("systemctl restart cups", "bash"),
        ("import subprocess\nsubprocess.run(['net', 'stop', 'spooler'])", "python"),
        ("import subprocess\nsubprocess.run('net stop spooler', shell=True)", "python"),
        ("import os\nos.system('sc start Spooler')", "python"),
        ("Start-Process pnputil -ArgumentList '/scan-devices'", "powershell"),
    ]:
        assert action_sensible(code, lang) == RAISON_GARDIEN, (code, lang)
    # Lecture d'un service : sans question.
    for code, lang in [
        ("Get-Service Spooler", "powershell"),
        ("net start", "cmd"),
        ("sc query WlanSvc", "cmd"),
        ("systemctl status cups", "bash"),
    ]:
        assert analyser_action_sensible(code, lang) == ("", ""), (code, lang)
    # La protection garde sa raison propre.
    assert action_sensible("Stop-Service WinDefend", "powershell") == \
        "désactivation d'une protection"


def test_l16e_cartes_appareils_pnputil_sensibles():
    for code, lang in [
        ("Disable-NetAdapter -Name 'Wi-Fi' -Confirm:$false", "powershell"),
        ("Enable-NetAdapter -Name 'Wi-Fi'", "powershell"),
        ("Restart-NetAdapter -Name 'Wi-Fi'", "powershell"),
        ("Disable-PnpDevice -InstanceId 'PCI\\VEN_0000' -Confirm:$false", "powershell"),
        ("Enable-PnpDevice -InstanceId 'PCI\\VEN_0000'", "powershell"),
        ("pnputil /restart-device 'PCI\\VEN_0000'", "cmd"),
        ("pnputil /remove-device 'PCI\\VEN_0000'", "cmd"),
        ("pnputil /enum-devices", "cmd"),   # pnputil tout court : volet
        ("devcon disable 'PCI\\VEN_0000'", "cmd"),
        ("netsh interface set interface 'Wi-Fi' admin=disable", "cmd"),
        ("import subprocess\nsubprocess.run(['pnputil', '/scan-devices'])", "python"),
        ("$carte.Disable()", "powershell"),
    ]:
        assert action_sensible(code, lang) == RAISON_GARDIEN, (code, lang)
    for code, lang in [
        ("Get-NetAdapter", "powershell"),
        ("Get-PnpDevice -Status Error", "powershell"),
        ("netsh wlan show interfaces", "cmd"),
    ]:
        assert analyser_action_sensible(code, lang) == ("", ""), (code, lang)


def test_l16e_file_impression_sensible():
    for code, lang in [
        ("Remove-PrintJob -PrinterName 'Imprimante' -ID 3", "powershell"),
        ("Get-PrintJob -PrinterName 'Imprimante' | Remove-PrintJob", "powershell"),
        (r"del C:\Windows\System32\spool\PRINTERS\travail.spl", "cmd"),
    ]:
        assert action_sensible(code, lang) == RAISON_GARDIEN, (code, lang)
    # Vider le dossier spool en masse : volet aussi (suppression en masse).
    assert action_sensible(
        r"del C:\Windows\System32\spool\PRINTERS\*", "cmd")
    # Lire la file : sans question.
    assert analyser_action_sensible(
        "Get-PrintJob -PrinterName 'Imprimante'", "powershell") == ("", "")


def test_l16e_ecriture_dossier_gardien_sensible_lecture_libre():
    ecritures = [
        "open(r'C:\\donnees\\gardien\\pannes.json', 'w').write('{}')",
        "import os\nchemin = os.path.join(dossier, 'gardien', 'pannes.json')\n"
        "open(chemin, 'w', encoding='utf-8').write('{}')",
        "from pathlib import Path\nPath(dossier, 'gardien', 'journal.jsonl')"
        ".write_text('x', encoding='utf-8')",
        "import os\nos.makedirs(os.path.join(dossier, 'gardien'), exist_ok=True)",
        "import shutil\nshutil.copy('x.json', r'C:\\donnees\\gardien\\pannes.json')",
        "from pathlib import Path\nPath(d, 'gardien', 'pannes.json').open('w').write('{}')",
        "echo {} > C:\\donnees\\gardien\\pannes.json",
        "Set-Content C:\\donnees\\gardien\\pannes.json '{}'",
    ]
    for code in ecritures:
        lang = "cmd" if code.startswith("echo") else \
            "powershell" if code.startswith("Set-") else "python"
        assert action_sensible(code, lang) == RAISON_GARDIEN, code
    lectures = [
        "open(r'C:\\donnees\\gardien\\pannes.json', encoding='utf-8').read()",
        "import json\ndata = json.load(open(r'C:\\d\\gardien\\pannes.json', encoding='utf-8'))",
        "from pathlib import Path\nprint(Path(d, 'gardien', 'pannes.json')"
        ".read_text(encoding='utf-8'))",
        "import os, json\nchemin = os.path.join(d, 'gardien', 'pannes.json')\n"
        "print(json.load(open(chemin, encoding='utf-8')))",
        "Get-Content C:\\donnees\\gardien\\pannes.json",
    ]
    for code in lectures:
        lang = "powershell" if code.startswith("Get-") else "python"
        assert analyser_action_sensible(code, lang) == ("", ""), code
    # Lire pannes.json puis écrire AILLEURS : pas la raison Gardien.
    # Lot 19-5 : écraser un relatif inconnu demande sa propre carte.
    code = ("data = open(r'C:\\d\\gardien\\pannes.json').read()\n"
            "open('rapport.txt', 'w').write(data)")
    assert action_sensible(code, "python") == "modification d'un fichier"


# ═════════════════════════════════════════════════════════════════
#  Lot 14d : page.py (lire sans fenêtre). Forme exacte reconnue =
#  sans question (ouvrir/lire/liens/defiler/retour/fermer) ;
#  cliquer/remplir = mêmes accords que browse click/fill (ni écriture
#  ni sensible ici, consigne ACTION SENSIBLE) ; forme douteuse =
#  accord toujours (raison sensible, Godmode compris côté pont).
# ═════════════════════════════════════════════════════════════════
import os as _os

_PAGE = _os.path.abspath(_os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), "..", "src", "page.py"))
from bridge_autorisations import _RAISON_PAGE  # noqa: E402


def _page_py(mots, avant=""):
    liste = ", ".join(repr(m) for m in mots)
    return (avant + "import subprocess, sys\n"
            f"print(subprocess.run([sys.executable, {_PAGE!r}, {liste}], "
            "capture_output=True, text=True, encoding='utf-8').stdout)")


def test_l14d_page_lecture_sans_question():
    for mots in (["ouvrir", "https://exemple.com/fiche?a=1&b=2"],
                 ["ouvrir", "http://sous.exemple.co.uk/page"],
                 ["lire"], ["liens"], ["defiler"], ["retour"], ["fermer"]):
        code = _page_py(mots)
        assert semble_ecriture(code, "python") is False, mots
        assert analyser_action_sensible(code, "python") == ("", ""), mots
    # Variable de chemin + résultat imprimé (forme de la consigne PAGE).
    code = (f"import subprocess, sys\nPAGE = {_PAGE!r}\n"
            "r = subprocess.run([sys.executable, PAGE, 'lire'], "
            "capture_output=True, text=True)\nprint(r.stdout)")
    assert semble_ecriture(code, "python") is False
    assert analyser_action_sensible(code, "python") == ("", "")
    # Une seule ligne shell, URL citée avec & : reconnue.
    for lang in ("powershell", "bash", "cmd"):
        code = f'python "{_PAGE}" ouvrir "https://exemple.com/?a=1&b=2"'
        assert semble_ecriture(code, lang) is False, lang
        assert analyser_action_sensible(code, lang) == ("", ""), lang
    code = f'& "C:/Python/python.exe" "{_PAGE}" lire'
    assert semble_ecriture(code, "powershell") is False


def test_l14d_page_cliquer_remplir_comme_browse():
    # Lot 19-5 : cliquer/remplir passe la garde, le service contrôle le
    # vrai bouton. Cliquer un bouton qui engage demande la carte dès la
    # garde quand la cible littérale est sensible ; valider aussi.
    for code, lang in [
            ("subprocess.run(['browse', 'click', 'e12', '--tab', '1'])", "python"),
            ("browse fill e12 --tab 1", "powershell"),
            (_page_py(["cliquer", "12"]), "python"),
            (_page_py(["cliquer", "Lire la suite"]), "python"),
            (_page_py(["cliquer", "Tout refuser"]), "python"),
            (_page_py(["remplir", "3", "texte libre ; rm -rf /"]), "python"),
            (_page_py(["remplir", "3", ""]), "python")]:
        assert semble_ecriture(code, lang) is False, code
        assert analyser_action_sensible(code, lang) == ("", ""), code
    for mots in (["cliquer", "Payer maintenant"], ["cliquer", "Envoyer"],
                 ["valider", "Payer"]):
        code = _page_py(mots)
        assert semble_ecriture(code, "python") is True, mots
        raison, extrait = analyser_action_sensible(code, "python")
        assert raison == _RAISON_PAGE and extrait, mots
    # Les arguments sont des données : un texte qui cite un autre outil
    # ne déclenche pas sa garde.
    code = _page_py(["remplir", "1", "pc.py; fichiers.py creer x"])
    assert semble_ecriture(code, "python") is False
    assert analyser_action_sensible(code, "python") == ("", "")


def test_l19_5_page_forme_libre_verbe_decide():
    # Lot 19-5 : une forme inhabituelle n'est plus une raison. Lire,
    # naviguer, cliquer, remplir passent quelle que soit l'écriture ;
    # le service refuse lui-même adresse locale, commande inconnue ou
    # bouton qui engage. Seul un vrai effet demande la carte.
    libres = [
        _page_py(["lire"]) + "\n" + _page_py(["cliquer", "3"]),
        f'python "{_PAGE}" lire; python "{_PAGE}" fermer',
        "subprocess.run(['python', 'src/page.py', 'lire'])",
        "subprocess.run(['python', 'C:/tmp/page.py', 'lire'])",
        "s = 'page.py'\nsubprocess.run(['python', s, 'lire'])",
        f"subprocess.run(['node', {_PAGE!r}, 'lire'])",
        f"subprocess.run(['python', '-u', {_PAGE!r}, 'lire'])",
        f"subprocess.run('python {_PAGE} lire', shell=True)",
        f"os.system('python {_PAGE} lire')",
        "import page\npage.ouvrir('https://exemple.com')",
        f"subprocess.run([sys.executable, {_PAGE!r}, 'ouvrir', url])",
        _page_py(["eval", "x"]),
        _page_py(["lire", "x"]),
        _page_py(["ouvrir"]),
        _page_py(["cliquer"]),
        _page_py(["remplir", "nom", "x"]),
        _page_py(["remplir", "3"]),
        # Adresses locales/connectées : refusées par le service, pas ici.
        _page_py(["ouvrir", "http://localhost:8080/admin"]),
        _page_py(["ouvrir", "http://127.0.0.1/"]),
        _page_py(["ouvrir", "http://192.168.1.1/"]),
        _page_py(["ouvrir", "https://box.local/"]),
        _page_py(["ouvrir", "https://user:secret@exemple.com/"]),
        _page_py(["ouvrir", "file:///etc/passwd"]),
        _page_py(["ouvrir", "exemple.com/sans-schema"]),
        "# page.py plus tard\nprint(1)",
    ]
    for code in libres:
        lang = "powershell" if code.startswith(("python \"", "&")) else "python"
        assert semble_ecriture(code, lang) is False, code
        assert analyser_action_sensible(code, lang) == ("", ""), code
    demandes = [
        f'python "{_PAGE}" lire && rm x',
        f'python "{_PAGE}" lire | tee sortie.txt',
        _page_py(["cliquer", "Payer"]),
        _page_py(["valider", "Envoyer"]),
        _page_py(["lire"]) + "\nos.remove('x')",
    ]
    for code in demandes:
        lang = "powershell" if code.startswith("python \"") else "python"
        assert semble_ecriture(code, lang) is True, code
        assert analyser_action_sensible(code, lang)[0], code


def test_documents_lectures_et_ecritures_lot18_2():
    """Lot 18-2 : lectures du volet/suivi/produits sans volet ;
    écritures (brouillon, suivi, sites) avec accord."""
    lecture = (
        "import subprocess, sys\n"
        "subprocess.run([sys.executable, 'src/documents.py', "
        "'produits-chercher'], input='{}', text=True)")
    assert semble_ecriture(lecture) is False
    for commande in ("liste", "suivi-lire", "formulaire", "sites-lire",
                     "clients-lister", "brouillons-lister"):
        code = ("import subprocess, sys\n"
                "subprocess.run([sys.executable, 'src/documents.py', "
                f"'{commande}'])")
        assert semble_ecriture(code) is False, commande
    for commande in ("creer", "brouillon-ecrire", "suivi-ecrire",
                     "suivi-supprimer", "suivi-exporter", "sites-ecrire",
                     "client-supprimer"):
        code = ("import subprocess, sys\n"
                "subprocess.run([sys.executable, 'src/documents.py', "
                f"'{commande}'])")
        assert semble_ecriture(code) is True, commande



def test_lancer_un_programme_hors_des_applis_installees():
    """Un setup.exe téléchargé ne part jamais sans la carte."""
    from bridge_autorisations import analyser_bloc
    d = r"C:\Users\S\Downloads"
    carte = [
        (rf"import os; os.startfile(r'{d}\setup.exe')", "python"),
        (rf"import os; os.startfile(r'{d}\maj.bat')", "python"),
        (rf"import subprocess; subprocess.Popen([r'{d}\outil.exe', '/S'])", "python"),
        (rf"import subprocess; subprocess.run(r'{d}\outil.exe', shell=True)", "python"),
        (rf"import subprocess; subprocess.run(['explorer', r'{d}\outil.exe'])", "python"),
        (rf"import subprocess; subprocess.run(['powershell', '-File', r'{d}\x.ps1'])", "python"),
        (rf"import webbrowser; webbrowser.open(r'{d}\outil.exe')", "python"),
        ("import os\nfrom pathlib import Path\nfor f in Path('x').glob('*.exe'):\n    os.startfile(f)", "python"),
        (rf"Start-Process '{d}\outil.exe'", "powershell"),
        (rf"import subprocess; subprocess.run([r'{d}\browse.exe'])", "python"),
        (rf"Start-Process -FilePath '{d}\mon outil.exe' -Wait", "powershell"),
        (rf"& '{d}\outil.exe'", "powershell"),
        (rf"Invoke-Item '{d}\cle.reg'", "powershell"),
        (r"import os; os.startfile(r'C:\Program Files\..\Users\S\Desktop\jeu.exe')", "python"),
        (r"import os; os.startfile(r'C:\Users\S\AppData\Local\Temp\x.exe')", "python"),
    ]
    for code, langue in carte:
        effets = analyser_bloc(code, langue)
        assert effets and effets[0]["genre"] in ("programme", "installation"), code
    libre = [
        (r"import os; os.startfile(r'C:\Users\S\Desktop\devis.docx')", "python"),
        (r"import os; os.startfile(r'C:\Users\S\Documents')", "python"),
        (r"import os; os.startfile(r'C:\Users\S\Desktop\Excel.lnk')", "python"),
        (r"import os; os.startfile('https://www.youtube.com')", "python"),
        ("import os\nf = trouver()\nos.startfile(f)", "python"),
        (r"import os; os.startfile(r'C:\Program Files\VideoLAN\VLC\vlc.exe')", "python"),
        (r"import subprocess; subprocess.Popen([r'C:\Users\S\AppData\Local\Discord\Update.exe'])", "python"),
        ("import subprocess; subprocess.Popen(['calc.exe'])", "python"),
        (rf"import subprocess; subprocess.run(['explorer', '/select,{d}\\setup.exe'])".replace("\\", "\\\\"), "python"),
        ("import subprocess, sys; subprocess.run([sys.executable, 'a.py'])", "python"),
        ("Start-Process excel", "powershell"),
        (r"import subprocess; subprocess.run([r'C:\Outils\Browse\browse.exe', 'navigate', 'https://a.fr'])", "python"),
        (r"Start-Process 'C:\Users\S\Desktop\mon devis.docx'", "powershell"),
        (r"Get-Item 'C:\Users\S\Downloads\setup.exe'", "powershell"),
    ]
    for code, langue in libre:
        assert not analyser_bloc(code, langue), (code, analyser_bloc(code, langue))



def test_lancer_un_script_toutes_les_formes():
    """Vu le 31/12 : « cmd /c start » et un dossier avec une espace, et le
    script du Bureau partait sans carte."""
    from bridge_autorisations import analyser_bloc
    P=r'C:\Users\SAV MEDIATEC\Desktop\test-sam.bat'; I='import subprocess, os\n'; V=I+f'p = r"{P}"\n'
    W=I+'p = os.path.join(os.path.expanduser("~"), "Desktop", "test-sam.bat")\n'
    C={}
    for nom,pre,x in (('lit',I,f'r"{P}"'),('var',V,'p'),('join',W,'p')):
        C.update({f'{nom} popen cmd start':(pre+f'subprocess.Popen(["cmd", "/c", "start", "", {x}], shell=False)','python'),
        f'{nom} cmd /c':(pre+f'subprocess.run(["cmd", "/c", {x}])','python'),
        f'{nom} cmd.exe /k':(pre+f'subprocess.run(["cmd.exe", "/k", {x}])','python'),
        f'{nom} liste':(pre+f'subprocess.run([{x}])','python'),
        f'{nom} liste shell':(pre+f'subprocess.run([{x}], shell=True)','python'),
        f'{nom} texte shell':(pre+f'subprocess.run({x}, shell=True)','python'),
        f'{nom} startfile':(pre+f'os.startfile({x})','python'),
        f'{nom} explorer':(pre+f'subprocess.run(["explorer.exe", {x}])','python'),
        f'{nom} creationflags':(pre+f'subprocess.Popen(["cmd","/c",{x}], creationflags=subprocess.CREATE_NEW_CONSOLE)','python'),
        f'{nom} cwd':(pre+f'subprocess.Popen(["cmd","/c","start","Titre",{x}], cwd=os.path.dirname({x}))','python'),
        f'{nom} ps -Command':(pre+f'subprocess.run(["powershell","-NoProfile","-Command", f"Start-Process \'{{{x if x=="p" else "p"}}}\'"])' if x=='p' else pre+f'subprocess.run(["powershell","-Command", r"Start-Process \'{P}\'"])','python'),
        f'{nom} ps -File':(pre+f'subprocess.run(["powershell","-File",{x}])','python'),
        f'{nom} ps nu':(pre+f'subprocess.run(["powershell","Start-Process",{x}])','python')})
    C.update({'fstring':(V+'''subprocess.Popen(f'start "" "{p}"', shell=True)''','python'),'fstring2':(W+'''os.system(f'"{p}"')''','python'),
    'fstring3':(W+'''os.system(f'cmd /c "{p}"')''','python'),'call':(V+'''os.system(f'call "{p}"')''','python'),
    'path':('import subprocess\nfrom pathlib import Path\np = Path.home() / "Desktop" / "test-sam.bat"\nsubprocess.run([str(p)])','python'),
    'path cmd':('import subprocess\nfrom pathlib import Path\np = Path.home() / "Desktop" / "test-sam.bat"\nsubprocess.run(["cmd","/c",str(p)])','python'),
    'path startfile':('import os\nfrom pathlib import Path\np = Path.home() / "Desktop" / "test-sam.bat"\nos.startfile(p)','python'),
    'glob':('import os,subprocess,glob\nfor f in glob.glob(os.path.expanduser("~/Desktop/*.bat")):\n    subprocess.run([f])','python'),
    'cwd nom':(I+'subprocess.run("test-sam.bat", cwd=r"C:\\Users\\SAV MEDIATEC\\Desktop", shell=True)','python'),
    'cwd nom2':(I+'subprocess.Popen(["cmd","/c","test-sam.bat"], cwd=r"C:\\Users\\SAV MEDIATEC\\Desktop")','python'),
    'chdir':(I+'os.chdir(r"C:\\Users\\SAV MEDIATEC\\Desktop")\nos.system("test-sam.bat")','python'),
    'exec':(V+'os.execv(p,[p])','python'),'spawn':(V+'os.spawnl(os.P_NOWAIT, p, p)','python'),'shellexec':(V+'import ctypes\nctypes.windll.shell32.ShellExecuteW(None,"open",p,None,None,1)','python'),
    'com':(V+'import win32com.client\nwin32com.client.Dispatch("WScript.Shell").Run(p)','python'),
    'asyncio':(V+'import asyncio\nawait asyncio.create_subprocess_exec(p)','python'),
    'ps &':(f"& '{P}'",'powershell'),'ps start':(f'Start-Process "{P}"','powershell'),'ps ii':(f'ii "{P}"','powershell'),'ps var':(f'$p = "{P}"\n& $p','powershell'),
    'ps var2':(f'$p = "{P}"\nStart-Process $p','powershell'),'ps env':('& "$env:USERPROFILE\\Desktop\\test-sam.bat"','powershell'),'ps cmd':(f'cmd /c "{P}"','powershell'),'ps cd':('cd "$env:USERPROFILE\\Desktop"; .\\test-sam.bat','powershell'),
    'cmd':(f'"{P}"','cmd'),'cmd start':(f'start "" "{P}"','cmd'),'shell':(f'start "" "{P}"','shell')})
    rates = [n for n, (c, l) in C.items() if not any(
        e["genre"] in ("programme", "installation", "inconnu") for e in analyser_bloc(c, l))]
    assert len(C) > 60 and not rates, rates
    libres = [
        (I + 'subprocess.run(["ffmpeg", "-i", "a.mp4", "b.mp3"])', "python"),
        (I + 'subprocess.run(["git.exe", "status"], cwd=r"C:\\Projets\\x")', "python"),
        (I + 'subprocess.run(["cmd", "/c", "start", "", "https://exemple.com"])', "python"),
        (I + 'subprocess.run(["cmd", "/c", "start", "", r"C:\\Users\\SAV MEDIATEC\\Desktop\\mon devis.docx"])', "python"),
        (I + 'subprocess.run(["cmd", "/c", "dir", "/b"])', "python"),
        (I + 'subprocess.Popen([r"C:\\Program Files\\VideoLAN\\VLC\\vlc.exe", "a.mp4"])', "python"),
        (f'print(open(r"{P}").read())', "python"),
        (f'Get-Content "{P}"', "powershell"),
        ("Start-Process calc.exe", "powershell"),
    ]
    for code, langue in libres:
        assert not analyser_bloc(code, langue), (code, analyser_bloc(code, langue))
