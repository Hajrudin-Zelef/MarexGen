; MarexGen.iss -- installateur MarexGen en un seul fichier (lot 19-1).
;
; Compile par scripts\creer-installateur.ps1 (Inno Setup 6.7.3), qui passe
; les defines ci-dessous. Compilation manuelle possible si le dossier
; portable (MarexGen-portable\) et le bootstrapper WebView2 sont deja la.
;
; Principes (brief lot 19-1, section 4) :
; - par utilisateur, sans administrateur, dans
;   {localappdata}\Programs\MarexGen ; 64 bits ; Windows 10 1809 mini ;
; - une page (la case de demarrage), la barre, la page de fin ;
;   aucun choix de dossier, de composants ni de licence ;
; - les donnees de l'utilisateur (%APPDATA%\MarexGen) ne sont JAMAIS
;   touchees : ni a l'installation, ni a la mise a jour, ni a la
;   desinstallation ;
; - aucune exclusion antivirus, aucun pare-feu, aucun reglage de
;   securite Windows modifie.
;
; UTF-8 avec BOM : Inno Setup lit ainsi les accents des messages.

#ifndef DossierPortable
  #define DossierPortable "..\..\MarexGen-portable"
#endif
#ifndef WebView2Setup
  #define WebView2Setup "..\..\Installation\cache\MicrosoftEdgeWebview2Setup.exe"
#endif
#ifndef Sortie
  #define Sortie "..\..\Installation"
#endif
#ifndef Icone
  #define Icone "..\..\win\build\windows\icon.ico"
#endif
; Place demandee (plus que le strict necessaire : mise a jour comprise).
; creer-installateur.ps1 calcule la vraie valeur depuis le paquet.
#ifndef TailleRequiseMo
  #define TailleRequiseMo 1500
#endif

; Version : define VersionApp passe par creer-installateur.ps1 depuis le
; fichier VERSION racine (lot 19-4) ; sinon lue dans l'exe portable.
#ifndef VersionApp
#define VersionApp GetVersionNumbersString(AddBackslash(DossierPortable) + "MarexGen.exe")
#endif
#ifndef NomSortie
#define NomSortie "MarexGen-Installation"
#endif
#if VersionApp == ""
  #define VersionApp "0.1.0.0"
#endif

[Setup]
; AppId fixe, ecrit une fois pour toutes : ne JAMAIS le changer, sinon
; les mises a jour et la desinstallation ne reconnaissent plus MarexGen.
AppId={{6641B653-2631-469A-BC8E-1630B984A307}
AppName=MarexGen
AppVersion={#VersionApp}
AppPublisher=Marexsoft
VersionInfoVersion={#VersionApp}
DefaultDirName={localappdata}\Programs\MarexGen
DefaultGroupName=MarexGen
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#Sortie}
OutputBaseFilename={#NomSortie}
SetupIconFile={#Icone}
UninstallDisplayName=MarexGen
UninstallDisplayIcon={app}\MarexGen.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=no
; La fermeture est gérée dans [Code] : le gestionnaire de Windows ne ferme
; pas MarexGen, qui se cache près de l'horloge au lieu de quitter.
CloseApplications=no
RestartApplications=no

[Languages]
Name: "francais"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
; Decochee par defaut, comme dans l'appli (poserAuto, win/autostart_windows.go).
Name: "demarrage"; Description: "Démarrer avec Windows"; Flags: unchecked

[InstallDelete]
; Mise a jour sans melange : l'ancien programme est retire avant la copie
; du nouveau. Liste explicite des seuls elements du programme : tout le
; reste du dossier (ex. profil_agent, cree par navigateur.py a cote de
; l'exe) et bien sur les donnees %APPDATA%\MarexGen sont preserves.
; "python-embarqu*" : le vrai nom porte un accent (python-embarque avec
; accent).
Type: files; Name: "{app}\MarexGen.exe"
Type: files; Name: "{app}\agent_chat.py"
Type: files; Name: "{app}\navigateur.py"
Type: files; Name: "{app}\requirements.txt"
Type: files; Name: "{app}\VERSION"
Type: files; Name: "{app}\composants-lourds.txt"
Type: files; Name: "{app}\MarexGen-Tools.exe"
Type: files; Name: "{app}\setup_coffre.py"
Type: filesandordirs; Name: "{app}\src"
Type: filesandordirs; Name: "{app}\.agent"
; Lot 19-4 : l'installateur leger (define Leger) ne contient ni Python
; ni Chromium et ne les retire jamais : ils restent en place, c'est
; l'empreinte des composants lourds qui a decide qu'ils sont bons.
#ifndef Leger
Type: filesandordirs; Name: "{app}\python-embarqu*"
Type: filesandordirs; Name: "{app}\ms-playwright"
#endif

[UninstallDelete]
; Fichiers créés pendant l'usage dans les dossiers du programme. Les données
; de l'utilisateur (dossier AppData) et profil_agent ne sont pas dans la liste.
Type: filesandordirs; Name: "{app}\src"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\python-embarqu*"
Type: filesandordirs; Name: "{app}\ms-playwright"
Type: dirifempty; Name: "{app}"

[Files]
Source: "{#DossierPortable}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
; Bootstrapper officiel Microsoft, embarque mais pas installe : extrait
; dans {tmp} seulement si WebView2 manque (voir [Code]).
Source: "{#WebView2Setup}"; DestDir: "{tmp}"; Flags: dontcopy

[Icons]
Name: "{autodesktop}\MarexGen"; Filename: "{app}\MarexGen.exe"; WorkingDir: "{app}"; IconFilename: "{app}\MarexGen.exe"
Name: "{group}\MarexGen"; Filename: "{app}\MarexGen.exe"; WorkingDir: "{app}"; IconFilename: "{app}\MarexGen.exe"

[Registry]
; Meme mecanisme que l'appli (poserAuto) : cle Run de l'utilisateur,
; valeur "MarexGen" = "<exe>" --cache (demarrage cache dans l'icone).
; Retirée à la désinstallation par le code ci-dessous.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "MarexGen"; ValueData: """{app}\MarexGen.exe"" --cache"; Tasks: demarrage

[Run]
Filename: "{app}\MarexGen.exe"; Description: "Ouvrir MarexGen"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
; Lot 19-2 : MarexGen-Tools.exe dans le même dossier que l'installateur
; ({src}) → case cochée sur la page de fin. Il n'est pas copié dans
; {app} : rien à ajouter à InstallDelete/UninstallDelete, et un
; MarexGen-Tools.exe posé à la main dans {app} y est conservé tel quel
; (listes explicites ci-dessus, dirifempty ne force rien).
Filename: "{src}\MarexGen-Tools.exe"; Description: "Installer aussi les outils"; WorkingDir: "{src}"; Flags: nowait postinstall skipifsilent; Check: OutilsPresent

[Code]
const
  CleRun = 'Software\Microsoft\Windows\CurrentVersion\Run';
  { Client WebView2 Runtime chez EdgeUpdate (detection Microsoft). }
  CleWebView2 = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  TailleRequiseMo = {#TailleRequiseMo};

{ Programmes lancés depuis le dossier d'installation. Avec Arreter, les
  restes sans fenêtre (Python, Chromium) sont fermés : sinon leurs fichiers
  bloquent la mise à jour. MarexGen lui-même n'est jamais tué : fermer sa
  fenêtre le cache près de l'horloge, l'utilisateur doit le quitter. }
function Programmes(Arreter: Boolean; Nom: String): Integer;
var
  Locator, Services, Liste, Item: Variant;
  i: Integer;
  Dossier, Chemin, Requete: String;
begin
  Result := 0;
  Dossier := Lowercase(AddBackslash(ExpandConstant('{app}')));
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Services := Locator.ConnectServer('.', 'root\CIMV2');
    Requete := 'SELECT * FROM Win32_Process';
    if Nom <> '' then
      Requete := Requete + ' WHERE Name = "' + Nom + '"';
    Liste := Services.ExecQuery(Requete);
    for i := 0 to Liste.Count - 1 do
    begin
      Item := Liste.ItemIndex(i);
      if not VarIsNull(Item.ExecutablePath) then
      begin
        Chemin := Item.ExecutablePath;
        Chemin := Lowercase(Chemin);
        if (Pos(Dossier, Chemin) = 1) and (Pos('\unins', Chemin) = 0) then
        begin
          Result := Result + 1;
          if Arreter then
            Item.Terminate();
        end;
      end;
    end;
  except
    { Un programme déjà parti entre-temps : rien à faire. }
  end;
end;

function AttendreFermeture(): Boolean;
begin
  Result := True;
  while Programmes(False, 'MarexGen.exe') > 0 do
    if SuppressibleMsgBox('MarexGen est ouvert.' + #13#10#13#10 +
      'Près de l''horloge, faites un clic droit sur son icône, puis ' +
      '« Quitter ». Cliquez ensuite sur « Réessayer ».',
      mbInformation, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then
    begin
      Result := False;
      Exit;
    end;
  if Programmes(True, '') > 0 then
    Sleep(1500);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Libre, Total, Requis: Int64;
begin
  Result := '';
  if not AttendreFermeture() then
  begin
    Result := 'Installation arrêtée : MarexGen est encore ouvert. ' +
      'Vos données n''ont pas été touchées.';
    Exit;
  end;
  Requis := TailleRequiseMo;
  Requis := Requis * 1048576;
  if GetSpaceOnDisk64(ExpandConstant('{localappdata}'), Libre, Total) then
    if Libre < Requis then
      Result := 'Il ne reste pas assez de place sur le disque : ' +
        IntToStr(TailleRequiseMo) + ' Mo sont nécessaires, il en reste ' +
        IntToStr(Libre div 1048576) + '. Libérez de la place, puis relancez ' +
        'l''installation.';
end;

{ WebView2 present ? Valeur "pv" du client EdgeUpdate, en machine
  (64 et 32 bits) comme en utilisateur. }
function WebView2Present(): Boolean;
var
  Version: String;
begin
  Result := False;
  if RegQueryStringValue(HKLM, CleWebView2, 'pv', Version) and
     (Version <> '') and (Version <> '0.0.0.0') then
    Result := True
  else if RegQueryStringValue(HKLM32, CleWebView2, 'pv', Version) and
     (Version <> '') and (Version <> '0.0.0.0') then
    Result := True
  else if RegQueryStringValue(HKCU, CleWebView2, 'pv', Version) and
     (Version <> '') and (Version <> '0.0.0.0') then
    Result := True;
end;

procedure InstallerWebView2SiAbsent();
var
  CodeSortie: Integer;
  Lance: Boolean;
begin
  if WebView2Present() then
    Exit;
  { Absent : petit installateur officiel Microsoft, embarque, lance
    sans fenetre. Echec : phrase claire, MarexGen reste installe. }
  Lance := False;
  try
    ExtractTemporaryFile('MicrosoftEdgeWebview2Setup.exe');
    Lance := Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'),
      '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, CodeSortie);
  except
    Lance := False;
  end;
  if (not Lance) or (not WebView2Present()) then
    MsgBox('MarexGen est installé, mais il manque un composant de Microsoft ' +
      '(WebView2) pour afficher sa fenêtre. Vérifiez la connexion internet, ' +
      'puis relancez cette installation : elle ne touchera pas à vos données.',
      mbInformation, MB_OK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    InstallerWebView2SiAbsent();
end;

{ Lot 19-2 : MarexGen-Tools.exe à côté de l'installateur ? }
function OutilsPresent(): Boolean;
begin
  Result := FileExists(ExpandConstant('{src}\MarexGen-Tools.exe'));
end;

function InitializeUninstall(): Boolean;
begin
  Result := AttendreFermeture();
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Demarrage: String;
begin
  { Démarrage automatique posé par l'installateur ou depuis l'appli. Celui
    d'un autre MarexGen, lancé depuis un autre dossier, reste en place. }
  if CurUninstallStep = usUninstall then
    if RegQueryStringValue(HKCU, CleRun, 'MarexGen', Demarrage) then
      if Pos(Lowercase(ExpandConstant('{app}\MarexGen.exe')), Lowercase(Demarrage)) > 0 then
        RegDeleteValue(HKCU, CleRun, 'MarexGen');
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent()) then
    MsgBox('MarexGen est désinstallé. Vos données (documents, discussions, ' +
      'réglages) sont conservées dans %APPDATA%\MarexGen.', mbInformation, MB_OK);
end;
