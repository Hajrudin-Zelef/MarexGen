; MarexGen.iss -- installateur MarexGen en un seul fichier.
;
; Lot 19-1 : un seul fichier, par utilisateur, sans administrateur.
; Lot 19-4 : version depuis VERSION, installateur leger de mise a jour.
; Lot 19-6 : installation au choix. Assistant Windows classique, petit
; (environ 500 x 390), fond clair, robot de MarexGen en haut a droite
; et en grand a gauche sur la premiere page, Precedent / Suivant /
; Annuler. Pages : Bienvenue, Conditions, Dossier, Choix, Pret,
; Installation, Fin. Tout est deja regle au depart (Complet) : la
; personne peut faire Suivant jusqu'au bout.
;
; Compile par scripts\creer-installateur.ps1 (Inno Setup 6.7.3), qui
; passe les defines ci-dessous ET genere la liste des choix dans
; Installation\cache\choix-code.iss + choix-fichiers.iss, depuis
; modules.json (racine) et tools\outils.json : une seule liste pour
; l'installateur, le Go, le pont et l'ecran, aucune copie ici.
;
; Principes :
; - par utilisateur, sans administrateur, dans
;   {localappdata}\Programs\MarexGen par defaut ; 64 bits ;
;   Windows 10 1809 mini ;
; - les choix sont notes dans
;   %LOCALAPPDATA%\MarexGen\choix-installation.json ; l'installateur
;   n'installe ni les applis externes (MarexGen-Tools le fait apres
;   la licence) ni Chromium (telecharge seulement si choisi) ;
;   Chromium n'est plus colle dans l'installateur ;
; - mise a jour silencieuse (/VERYSILENT) : aucune question, choix et
;   dossier gardes, leger comme complet ; un Chromium deja la reste,
;   un Chromium non voulu n'arrive pas ;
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
; Taille du paquet installe, pour la ligne "Place demandee" de la page
; Choix. Calculee par creer-installateur.ps1.
#ifndef TaillePaquetMo
  #define TaillePaquetMo 600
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
LicenseFile=conditions.txt
DisableWelcomePage=no
DisableDirPage=no
DisableProgramGroupPage=yes
DisableReadyPage=yes
; Nos propres phrases remplacent les avertissements d'Inno sur le
; dossier (voir ValiderDossier dans [Code]).
DirExistsWarning=no
EnableDirDoesntExistWarning=no
UsePreviousAppDir=yes
UsePreviousTasks=yes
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
; Assistant classique, petit et clair (lot 19-6) : robot en grand a
; gauche sur Bienvenue et Fin, petit robot en haut a droite ailleurs.
; Une image par echelle (100, 125, 150, 200 %) pour rester net.
WizardStyle=classic
WizardSizePercent=100
WizardImageFile=icones\robot-grand-100.bmp,icones\robot-grand-125.bmp,icones\robot-grand-150.bmp,icones\robot-grand-200.bmp
WizardImageStretch=no
WizardSmallImageFile=icones\robot-petit-100.bmp,icones\robot-petit-125.bmp,icones\robot-petit-150.bmp,icones\robot-petit-200.bmp
ShowLanguageDialog=no
; La fermeture est gérée dans [Code] : le gestionnaire de Windows ne ferme
; pas MarexGen, qui se cache près de l'horloge au lieu de quitter.
CloseApplications=no
RestartApplications=no

[Languages]
Name: "francais"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
WelcomeLabel1=Bienvenue dans l'installation de MarexGen
WelcomeLabel2=Cet assistant va installer MarexGen sur ton ordinateur.%n%nTout est déjà réglé : tu peux cliquer sur Suivant jusqu'au bout, ou choisir les fonctions et les applis qui t'intéressent.%n%nVersion {#VersionApp}
SelectDirLabel3=MarexGen sera installé dans ce dossier. Tu peux le changer avec le bouton Changer.
ButtonBrowse=Changer...
ButtonWizardBrowse=&Changer...
DiskSpaceMBLabel=Il faut au moins [mb] Mo de libre sur le disque.
DiskSpaceGBLabel=Il faut au moins [gb] Go de libre sur le disque.
FinishedHeadingLabel=MarexGen est installé
FinishedLabel=C'est fini. MarexGen est prêt sur ton ordinateur.
FinishedLabelNoIcons=C'est fini. MarexGen est prêt sur ton ordinateur.
ClickNext=Clique sur Suivant pour continuer, ou sur Annuler pour quitter.
ClickFinish=Clique sur Terminer pour quitter l'installation.
WizardLicense=Conditions d'utilisation
LicenseLabel=À lire avant de continuer.
LicenseLabel3=Lis ces conditions. Coche « J'accepte » pour continuer.
WizardSelectDir=Dossier
SelectDirDesc=Où installer MarexGen ?
SelectDirBrowseLabel=Clique sur Suivant pour garder ce dossier.
PreparingDesc=Je prépare l'installation de MarexGen.
CannotContinue=L'installation ne peut pas continuer. Clique sur Annuler pour quitter.
InstallingLabel=Patiente pendant l'installation de MarexGen.
ExitSetupTitle=Quitter l'installation
ExitSetupMessage=L'installation n'est pas finie. Si tu quittes maintenant, MarexGen ne sera pas installé.%n%nTu pourras la relancer plus tard.%n%nQuitter quand même ?

[Tasks]
; Page Pret (lot 19-6) : icone sur le bureau cochee, demarrage avec
; Windows decoche, comme dans l'appli (poserAuto).
Name: "bureau"; Description: "Icône sur le bureau"
Name: "demarrage"; Description: "Démarrer avec Windows"; Flags: unchecked

[InstallDelete]
; Mise a jour sans melange : l'ancien programme est retire avant la copie
; du nouveau. Liste explicite des seuls elements du programme : tout le
; reste du dossier (ex. profil_agent, cree par navigateur.py a cote de
; l'exe) et bien sur les donnees %APPDATA%\MarexGen sont preserves.
; "python-embarqu*" : le vrai nom porte un accent (python-embarque avec
; accent).
; Lot 19-6 : ms-playwright n'est JAMAIS retire par l'installateur. Un
; Chromium deja la reste (mise a jour silencieuse comprise) ; le
; retirer se fait dans Parametres -> Modules, apres confirmation.
Type: files; Name: "{app}\MarexGen.exe"
Type: files; Name: "{app}\agent_chat.py"
Type: files; Name: "{app}\navigateur.py"
Type: files; Name: "{app}\requirements.txt"
Type: files; Name: "{app}\VERSION"
Type: files; Name: "{app}\modules.json"
Type: files; Name: "{app}\composants-lourds.txt"
Type: files; Name: "{app}\MarexGen-Tools.exe"
Type: files; Name: "{app}\setup_coffre.py"
Type: filesandordirs; Name: "{app}\src"
Type: filesandordirs; Name: "{app}\.agent"
; Lot 19-4 : l'installateur leger (define Leger) ne contient pas Python
; et ne le retire jamais : il reste en place, c'est l'empreinte des
; composants lourds qui a decide qu'il est bon. Le complet, lui, le
; remplace. Aucun des deux ne contient Chromium (lot 19-6).
#ifndef Leger
Type: filesandordirs; Name: "{app}\python-embarqu*"
#endif

[UninstallDelete]
; Fichiers créés pendant l'usage dans les dossiers du programme. Les données
; de l'utilisateur (dossier AppData) et profil_agent ne sont pas dans la liste.
; Dossier change a l'installation : seuls les fichiers de MarexGen sont
; retires, jamais le dossier entier (dirifempty ne retire que s'il est vide).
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
; Icones de la page Choix (lot 19-6), generees par creer-installateur.ps1
; depuis modules.json et tools\outils.json : une par ligne, 4 echelles.
#if !FileExists("..\..\Installation\cache\choix-fichiers.iss")
  #error "choix-fichiers.iss absent : lancez d'abord scripts\creer-installateur.ps1, qui genere la liste des choix depuis modules.json et tools\outils.json."
#endif
#include "..\..\Installation\cache\choix-fichiers.iss"

[Icons]
Name: "{autodesktop}\MarexGen"; Filename: "{app}\MarexGen.exe"; WorkingDir: "{app}"; IconFilename: "{app}\MarexGen.exe"; Tasks: bureau
Name: "{group}\MarexGen"; Filename: "{app}\MarexGen.exe"; WorkingDir: "{app}"; IconFilename: "{app}\MarexGen.exe"

[Registry]
; Meme mecanisme que l'appli (poserAuto) : cle Run de l'utilisateur,
; valeur "MarexGen" = "<exe>" --cache (demarrage cache dans l'icone).
; Retirée à la désinstallation par le code ci-dessous.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "MarexGen"; ValueData: """{app}\MarexGen.exe"" --cache"; Tasks: demarrage

[Run]
; Cochee au depart. Les applis choisies ne sont pas installees ici :
; MarexGen s'ouvre, la personne met sa licence, ensuite seulement
; MarexGen-Tools installe les applis notees dans choix-installation.json.
Filename: "{app}\MarexGen.exe"; Description: "Ouvrir MarexGen"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent

[Code]
const
  CleRun = 'Software\Microsoft\Windows\CurrentVersion\Run';
  { Client WebView2 Runtime chez EdgeUpdate (detection Microsoft). }
  CleWebView2 = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  { Desinstallation de MarexGen (AppId + _is1) : dossier deja installe. }
  CleDesinstallation = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6641B653-2631-469A-BC8E-1630B984A307}_is1';
  TailleRequiseMo = {#TailleRequiseMo};
  TaillePaquetMo = {#TaillePaquetMo};
  { Profils de la page Choix. }
  ProfilComplet = 0;
  ProfilRapide = 1;
  ProfilPersonnaliser = 2;
  CouleurLigneChoisie = $00FBEEDD;

type
  { Une ligne de la page Choix : fonction de MarexGen (Groupe 0) ou
    appli en plus (Groupe 1). Les donnees viennent du fichier genere
    choix-code.iss (modules.json + tools\outils.json). }
  TLigneChoix = record
    Id: String;
    Nom: String;
    Phrase: String;
    PlaceTexte: String;
    PlaceOctets: Int64;
    Groupe: Integer;
    DefautComplet: Boolean;
    Icone: String;
    Panneau: TPanel;
    Image: TBitmapImage;
    CaseACocher: TNewCheckBox;
    EtiquettePlace: TNewStaticText;
  end;

var
  LignesChoix: array of TLigneChoix;
  PageChoix: TWizardPage;
  PagePret: TWizardPage;
  ComboProfil: TNewComboBox;
  EtiquetteAlerte: TNewStaticText;
  EtiquettePhrase: TNewStaticText;
  EtiquetteTotaux: TNewStaticText;
  MemoResume: TNewMemo;
  CaseAccepte: TNewCheckBox;
  CaseBureau: TNewCheckBox;
  CaseDemarrage: TNewCheckBox;
  NavigateurTrouve: String;   { 'Edge', 'Chrome' ou '' }
  DossierConnu: String;       { dossier deja installe, sinon '' }
  DejaInstalle: Boolean;
  ChoixExistant: Boolean;     { choix-installation.json deja present }
  ChoixBrut: String;
  ProfilInitial: Integer;
  EnApplication: Boolean;     { on applique un profil, pas un clic }
  RefusChromiumConfirme: Boolean;
  LigneSelectionnee: Integer;
  TexteBoutonSuivant: String;

#if !FileExists("..\..\Installation\cache\choix-code.iss")
  #error "choix-code.iss absent : lancez d'abord scripts\creer-installateur.ps1, qui genere la liste des choix depuis modules.json et tools\outils.json."
#endif
#include "..\..\Installation\cache\choix-code.iss"

{ ---- petits outils ------------------------------------------------------- }

function CommencePar(Texte, Prefixe: String): Boolean;
begin
  Result := (Length(Texte) >= Length(Prefixe)) and
    (Copy(Texte, 1, Length(Prefixe)) = Prefixe);
end;

function FormaterTaille(Octets: Int64): String;
var
  Dixiemes: Int64;
begin
  if Octets <= 0 then
    Result := 'rien'
  else if Octets >= 1073741824 then
  begin
    Dixiemes := (Octets * 10) div 1073741824;
    Result := IntToStr(Dixiemes div 10) + ',' +
      IntToStr(Dixiemes mod 10) + ' Go';
  end
  else if Octets < 1048576 then
    Result := 'moins de 1 Mo'
  else
    Result := IntToStr((Octets + 524288) div 1048576) + ' Mo';
end;

function IndiceLigne(Id: String): Integer;
var
  i: Integer;
begin
  Result := -1;
  for i := 0 to NbLignesChoix - 1 do
    if LignesChoix[i].Id = Id then
      Result := i;
end;

function LigneCochee(Id: String): Boolean;
var
  i: Integer;
begin
  i := IndiceLigne(Id);
  Result := (i >= 0) and Assigned(LignesChoix[i].CaseACocher) and
    LignesChoix[i].CaseACocher.Checked;
end;

function CheminChoix(): String;
begin
  Result := ExpandConstant('{localappdata}\MarexGen\choix-installation.json');
end;

{ Chromium deja sur le PC, dans le dossier vise ? }
function ChromiumDejaLa(Dossier: String): Boolean;
begin
  Result := (Dossier <> '') and
    DirExists(AddBackslash(Dossier) + 'ms-playwright');
end;

{ ---- navigateur deja present (Edge ou Chrome), sans rien lancer -------- }

function NavigateurDansAppPaths(Exe: String): Boolean;
var
  Chemin: String;
  Cle: String;
begin
  Cle := 'Software\Microsoft\Windows\CurrentVersion\App Paths\' + Exe;
  Result := False;
  if RegQueryStringValue(HKCU, Cle, '', Chemin) and FileExists(Chemin) then
    Result := True
  else if RegQueryStringValue(HKLM, Cle, '', Chemin) and FileExists(Chemin) then
    Result := True
  else if RegQueryStringValue(HKLM32, Cle, '', Chemin) and FileExists(Chemin) then
    Result := True;
end;

function NavigateurAuxEmplacementsHabituels(SousDossier, Exe: String): Boolean;
begin
  Result :=
    FileExists(ExpandConstant('{pf}\') + SousDossier + '\' + Exe) or
    FileExists(ExpandConstant('{pf32}\') + SousDossier + '\' + Exe) or
    FileExists(ExpandConstant('{localappdata}\') + SousDossier + '\' + Exe);
end;

{ 'Edge' si Edge est la, sinon 'Chrome', sinon ''. Registre App Paths
  (utilisateur et machine) et emplacements habituels, sans rien lancer. }
function DetecterNavigateur(): String;
begin
  if NavigateurDansAppPaths('msedge.exe') or
     NavigateurAuxEmplacementsHabituels('Microsoft\Edge\Application', 'msedge.exe') then
    Result := 'Edge'
  else if NavigateurDansAppPaths('chrome.exe') or
     NavigateurAuxEmplacementsHabituels('Google\Chrome\Application', 'chrome.exe') then
    Result := 'Chrome'
  else
    Result := '';
end;

{ ---- choix deja enregistres (reinstallation, mise a jour) --------------- }

{ Lecture minimale du JSON que nous ecrivons nous-memes : pas de
  bibliotheque JSON dans Inno, et le format est le notre. }
function BoolJson(Texte, Cle: String; Defaut: Boolean): Boolean;
var
  p: Integer;
  Reste: String;
begin
  Result := Defaut;
  p := Pos('"' + Cle + '"', Texte);
  if p = 0 then
    Exit;
  Reste := Copy(Texte, p + Length(Cle) + 2, 24);
  p := Pos(':', Reste);
  if p = 0 then
    Exit;
  Reste := Trim(Copy(Reste, p + 1, Length(Reste)));
  if CommencePar(Reste, 'true') then
    Result := True
  else if CommencePar(Reste, 'false') then
    Result := False;
end;

function TexteJson(Texte, Cle: String): String;
var
  p, i: Integer;
  Reste: String;
begin
  Result := '';
  p := Pos('"' + Cle + '"', Texte);
  if p = 0 then
    Exit;
  Reste := Copy(Texte, p + Length(Cle) + 2, Length(Texte));
  p := Pos(':', Reste);
  if p = 0 then
    Exit;
  Reste := Trim(Copy(Reste, p + 1, Length(Reste)));
  if not CommencePar(Reste, '"') then
    Exit;
  i := 2;
  while i <= Length(Reste) do
  begin
    if (Reste[i] = '\') and (i < Length(Reste)) then
    begin
      Result := Result + Reste[i + 1];
      i := i + 2;
    end
    else if Reste[i] = '"' then
      Exit
    else
    begin
      Result := Result + Reste[i];
      i := i + 1;
    end;
  end;
end;

{ L'appli est-elle dans la liste "applis" du fichier de choix ? }
function AppliJsonChoisie(Texte, Id: String; Defaut: Boolean): Boolean;
var
  p, q: Integer;
  Segment: String;
begin
  Result := Defaut;
  p := Pos('"applis":', Texte);
  if p = 0 then
    p := Pos('"applis" :', Texte);
  if p = 0 then
    Exit;
  Segment := Copy(Texte, p, Length(Texte));
  q := Pos(']', Segment);
  if q > 0 then
    Segment := Copy(Segment, 1, q);
  Result := Pos('"' + Id + '"', Segment) > 0;
end;

procedure LireChoixExistant();
var
  Profil: String;
  Octets: AnsiString;
begin
  ChoixExistant := False;
  ChoixBrut := '';
  ProfilInitial := ProfilComplet;
  if FileExists(CheminChoix()) then
    if LoadStringFromFile(CheminChoix(), Octets) and (Octets <> '') then
    begin
      ChoixBrut := UTF8Decode(Octets);
      ChoixExistant := True;
      Profil := TexteJson(ChoixBrut, 'profil');
      if Profil = 'complet' then
        ProfilInitial := ProfilComplet
      else if Profil = 'rapide' then
        ProfilInitial := ProfilRapide
      else
        ProfilInitial := ProfilPersonnaliser;
    end;
end;

{ Dossier d'une installation existante : registre de desinstallation,
  sinon dossier note dans les choix, sinon dossier par defaut. }
procedure ChercherInstallationExistante();
var
  Dossier: String;
begin
  DossierConnu := '';
  DejaInstalle := False;
  if RegQueryStringValue(HKCU, CleDesinstallation, 'InstallLocation', Dossier) or
     RegQueryStringValue(HKCU, CleDesinstallation, 'Inno Setup: App Path', Dossier) then
    if (Dossier <> '') and DirExists(Dossier) then
      DossierConnu := RemoveBackslashUnlessRoot(Dossier);
  if DossierConnu = '' then
  begin
    Dossier := TexteJson(ChoixBrut, 'dossier');
    if (Dossier <> '') and FileExists(AddBackslash(Dossier) + 'MarexGen.exe') then
      DossierConnu := RemoveBackslashUnlessRoot(Dossier);
  end;
  if DossierConnu = '' then
  begin
    Dossier := ExpandConstant('{localappdata}\Programs\MarexGen');
    if FileExists(AddBackslash(Dossier) + 'MarexGen.exe') then
      DossierConnu := Dossier;
  end;
  DejaInstalle := DossierConnu <> '';
end;

{ ---- dossier d'installation : refus avec une phrase simple -------------- }

function DossierInterdit(Chemin: String): Boolean;
var
  Bas, Prefixe: String;
  i: Integer;
  Prefixes: array[0..2] of String;
begin
  Bas := Lowercase(RemoveBackslashUnlessRoot(Chemin));
  Prefixes[0] := Lowercase(ExpandConstant('{pf}'));
  Prefixes[1] := Lowercase(ExpandConstant('{pf32}'));
  Prefixes[2] := Lowercase(ExpandConstant('{win}'));
  Result := False;
  for i := 0 to 2 do
  begin
    Prefixe := RemoveBackslashUnlessRoot(Prefixes[i]);
    if (Bas = Prefixe) or CommencePar(Bas, Prefixe + '\') then
      Result := True;
  end;
end;

function EstRacine(Chemin: String): Boolean;
var
  C: String;
  i, Barres: Integer;
begin
  C := RemoveBackslashUnlessRoot(Trim(Chemin));
  Result := False;
  { C: ou C:\ }
  if (Length(C) <= 3) and (Length(C) >= 2) and (C[2] = ':') then
    Result := True;
  { \\serveur\partage : racine d'un partage reseau }
  if CommencePar(C, '\\') then
  begin
    Barres := 0;
    for i := 1 to Length(C) do
      if C[i] = '\' then
        Barres := Barres + 1;
    if Barres <= 3 then
      Result := True;
  end;
end;

{ '' si le dossier va bien, sinon la phrase a montrer. Espaces et
  accents dans le chemin : acceptes, aucun controle dessus. }
function ValiderDossier(Chemin: String): String;
var
  C: String;
  Rec: TFindRec;
  NonVide: Boolean;
begin
  Result := '';
  C := Trim(Chemin);
  if C = '' then
  begin
    Result := 'Choisis un dossier pour MarexGen.';
    Exit;
  end;
  if EstRacine(C) then
  begin
    Result := 'MarexGen ne peut pas s''installer à la racine d''un disque. ' +
      'Choisis un dossier, par exemple celui proposé.';
    Exit;
  end;
  if DossierInterdit(C) then
  begin
    Result := 'MarexGen ne peut pas s''installer dans ce dossier : Windows ' +
      'le garde pour les programmes de tous les utilisateurs, et ' +
      'l''installation se fait sans administrateur. Choisis un dossier ' +
      'à toi, par exemple celui proposé.';
    Exit;
  end;
  if DirExists(C) and not FileExists(AddBackslash(C) + 'MarexGen.exe') then
  begin
    NonVide := False;
    if FindFirst(AddBackslash(C) + '*', Rec) then
    begin
      try
        repeat
          if (Rec.Name <> '.') and (Rec.Name <> '..') then
            NonVide := True;
        until not FindNext(Rec);
      finally
        FindClose(Rec);
      end;
    end;
    if NonVide then
      Result := 'Ce dossier contient déjà des fichiers qui ne sont pas à ' +
        'MarexGen. Choisis un dossier vide ou nouveau, pour ne rien mélanger.';
  end;
end;

{ ---- page Choix : profils, phrase, totaux -------------------------------- }

function PhraseLigne(Index: Integer): String;
begin
  Result := LignesChoix[Index].Phrase;
  if LignesChoix[Index].Id = 'chromium' then
    if ChromiumDejaLa(WizardDirValue) then
      Result := 'Chromium est déjà sur ton ordinateur : rien à télécharger.'
    else if NavigateurTrouve <> '' then
      Result := 'Pas obligatoire : tu as déjà ' + NavigateurTrouve + '.';
end;

procedure MajTotaux();
var
  i: Integer;
  PlaceDemandee, ATelecharger: Int64;
  ChromiumLa: Boolean;
begin
  ChromiumLa := ChromiumDejaLa(WizardDirValue);
  PlaceDemandee := TaillePaquetMo;
  PlaceDemandee := PlaceDemandee * 1048576;
  ATelecharger := 0;
  for i := 0 to NbLignesChoix - 1 do
    if Assigned(LignesChoix[i].CaseACocher) and
       LignesChoix[i].CaseACocher.Checked then
    begin
      if LignesChoix[i].Id = 'chromium' then
      begin
        if not ChromiumLa then
        begin
          PlaceDemandee := PlaceDemandee + LignesChoix[i].PlaceOctets;
          ATelecharger := ATelecharger + LignesChoix[i].PlaceOctets;
        end;
      end
      else
      begin
        PlaceDemandee := PlaceDemandee + LignesChoix[i].PlaceOctets;
        if LignesChoix[i].Groupe = 1 then
          ATelecharger := ATelecharger + LignesChoix[i].PlaceOctets;
      end;
    end;
  if Assigned(EtiquetteTotaux) then
    EtiquetteTotaux.Caption := 'Place demandée : ' +
      FormaterTaille(PlaceDemandee) + ' — à télécharger : ' +
      FormaterTaille(ATelecharger);
  if Assigned(EtiquettePhrase) and (LigneSelectionnee >= 0) and
     (LigneSelectionnee < NbLignesChoix) then
    EtiquettePhrase.Caption := PhraseLigne(LigneSelectionnee);
end;

procedure ChoisirLigne(Index: Integer);
var
  i: Integer;
  Couleur: TColor;
begin
  LigneSelectionnee := Index;
  for i := 0 to NbLignesChoix - 1 do
    if Assigned(LignesChoix[i].Panneau) then
    begin
      if i = Index then
        Couleur := CouleurLigneChoisie
      else
        Couleur := clWhite;
      LignesChoix[i].Panneau.Color := Couleur;
      LignesChoix[i].CaseACocher.Color := Couleur;
      LignesChoix[i].EtiquettePlace.Color := Couleur;
      if Assigned(LignesChoix[i].Image) then
        LignesChoix[i].Image.BackColor := Couleur;
    end;
  MajTotaux();
end;

{ Complet : toutes les fonctions, applis conseillees par outils.json.
  Rapide : aucune fonction en plus de SAM, aucune appli.
  Personnaliser : on ne touche a rien.
  Chromium, regle a part, dans les trois choix : Edge ou Chrome deja
  la -> decoche (cochable) ; aucun navigateur -> coche. Exception :
  PC deja installe sans choix enregistre, un Chromium deja la reste
  coche (rien ne disparait apres la mise a jour). }
procedure AppliquerProfil(Profil: Integer; GarderChromiumPresent: Boolean);
var
  i: Integer;
begin
  if Profil = ProfilPersonnaliser then
    Exit;
  EnApplication := True;
  try
    for i := 0 to NbLignesChoix - 1 do
      if Assigned(LignesChoix[i].CaseACocher) then
        if LignesChoix[i].Id = 'chromium' then
          LignesChoix[i].CaseACocher.Checked :=
            (NavigateurTrouve = '') or
            (GarderChromiumPresent and ChromiumDejaLa(DossierConnu))
        else if Profil = ProfilRapide then
          LignesChoix[i].CaseACocher.Checked := False
        else
          LignesChoix[i].CaseACocher.Checked :=
            LignesChoix[i].DefautComplet;
  finally
    EnApplication := False;
  end;
end;

procedure ApresChangementCase(Index: Integer);
begin
  if EnApplication then
    Exit;
  { Une case changee a la main : on passe seul sur Personnaliser. }
  ComboProfil.ItemIndex := ProfilPersonnaliser;
  ChoisirLigne(Index);
end;

procedure ComboProfilChange(Sender: TObject);
begin
  AppliquerProfil(ComboProfil.ItemIndex, False);
  MajTotaux();
end;

procedure CaseChoixClick(Sender: TObject);
begin
  ApresChangementCase(TNewCheckBox(Sender).Tag);
end;

procedure CaseChoixEnter(Sender: TObject);
begin
  ChoisirLigne(TNewCheckBox(Sender).Tag);
end;

{ Toute la ligne est cliquable : panneau, icone et place aussi. }
procedure LigneClick(Sender: TObject);
var
  Index: Integer;
begin
  Index := TComponent(Sender).Tag;
  LignesChoix[Index].CaseACocher.Checked :=
    not LignesChoix[Index].CaseACocher.Checked;
  WizardForm.ActiveControl := LignesChoix[Index].CaseACocher;
  ApresChangementCase(Index);
end;

function TailleIcone(): Integer;
var
  Echelle: Integer;
begin
  { 20 x 20 a 100 %, net a 125, 150 et 200 % : un fichier par echelle. }
  Echelle := ScaleX(100);
  if Echelle <= 112 then
    Result := 20
  else if Echelle <= 137 then
    Result := 25
  else if Echelle <= 175 then
    Result := 30
  else
    Result := 40;
end;

procedure ConstruirePageChoix();
var
  i, X, Y, HauteurLigne, HauteurGroupe, LargeurLigne, BasFonctions: Integer;
  EtiquetteGroupe: TNewStaticText;
  GroupeAffiche: Integer;
  NomFichier: String;
begin
  PageChoix := CreateCustomPage(wpSelectDir, 'Choisis ce qui t''intéresse',
    'Tout est déjà réglé. Tu pourras changer d''avis plus tard, sans réinstaller.');

  ComboProfil := TNewComboBox.Create(PageChoix);
  ComboProfil.Parent := PageChoix.Surface;
  ComboProfil.Left := 0;
  ComboProfil.Top := 0;
  ComboProfil.Width := ScaleX(190);
  ComboProfil.Style := csDropDownList;
  ComboProfil.Items.Add('Complet (conseillé)');
  ComboProfil.Items.Add('Rapide');
  ComboProfil.Items.Add('Personnaliser');
  ComboProfil.ItemIndex := ProfilComplet;
  ComboProfil.OnChange := @ComboProfilChange;

  { Deux colonnes, tout visible sans defiler (Inno n'a pas de liste
    defilante qui accepte des icones) : fonctions a gauche sous le type,
    applis a droite. }
  HauteurLigne := ScaleY(20);
  HauteurGroupe := ScaleY(16);
  LargeurLigne := (PageChoix.SurfaceWidth - ScaleX(12)) div 2;
  ComboProfil.Width := LargeurLigne;
  Y := 0;
  BasFonctions := 0;
  GroupeAffiche := -1;
  for i := 0 to NbLignesChoix - 1 do
  begin
    if LignesChoix[i].Groupe <> GroupeAffiche then
    begin
      GroupeAffiche := LignesChoix[i].Groupe;
      EtiquetteGroupe := TNewStaticText.Create(PageChoix);
      EtiquetteGroupe.Parent := PageChoix.Surface;
      EtiquetteGroupe.AutoSize := False;
      EtiquetteGroupe.Width := LargeurLigne;
      EtiquetteGroupe.Height := HauteurGroupe;
      EtiquetteGroupe.Font.Style := [fsBold];
      if GroupeAffiche = 0 then
      begin
        X := 0;
        Y := ComboProfil.Top + ComboProfil.Height + ScaleY(8);
        EtiquetteGroupe.Caption := 'Fonctions de MarexGen';
      end
      else
      begin
        BasFonctions := Y;
        X := LargeurLigne + ScaleX(12);
        Y := 0;
        EtiquetteGroupe.Caption := 'Applis en plus';
      end;
      EtiquetteGroupe.Left := X;
      EtiquetteGroupe.Top := Y;
      Y := Y + HauteurGroupe;
    end;

    LignesChoix[i].Panneau := TPanel.Create(PageChoix);
    LignesChoix[i].Panneau.Parent := PageChoix.Surface;
    LignesChoix[i].Panneau.Left := X;
    LignesChoix[i].Panneau.Top := Y;
    LignesChoix[i].Panneau.Width := LargeurLigne;
    LignesChoix[i].Panneau.Height := HauteurLigne;
    LignesChoix[i].Panneau.BevelOuter := bvNone;
    LignesChoix[i].Panneau.Color := clWhite;
    LignesChoix[i].Panneau.Caption := '';
    LignesChoix[i].Panneau.Tag := i;
    LignesChoix[i].Panneau.OnClick := @LigneClick;
    LignesChoix[i].Panneau.Cursor := crHandPoint;

    { Icone 20 x 20 devant chaque ligne. Si elle ne se charge pas, la
      ligne reste utilisable sans elle. }
    LignesChoix[i].Image := TBitmapImage.Create(PageChoix);
    LignesChoix[i].Image.Parent := LignesChoix[i].Panneau;
    LignesChoix[i].Image.Left := ScaleX(2);
    LignesChoix[i].Image.Top := 0;
    LignesChoix[i].Image.Width := ScaleX(20);
    LignesChoix[i].Image.Height := ScaleY(20);
    LignesChoix[i].Image.Stretch := True;
    LignesChoix[i].Image.BackColor := clWhite;
    LignesChoix[i].Image.Tag := i;
    LignesChoix[i].Image.OnClick := @LigneClick;
    LignesChoix[i].Image.Cursor := crHandPoint;
    try
      NomFichier := LignesChoix[i].Icone + '-' + IntToStr(TailleIcone()) + '.bmp';
      ExtractTemporaryFile(NomFichier);
      { Sans cela, la transparence s'affiche en noir. }
      LignesChoix[i].Image.Bitmap.AlphaFormat := afDefined;
      LignesChoix[i].Image.Bitmap.LoadFromFile(
        ExpandConstant('{tmp}\') + NomFichier);
    except
      LignesChoix[i].Image.Visible := False;
    end;

    { La case porte le nom et l'etat : Tab pour y aller, Espace pour
      cocher, le lecteur d'ecran lit le nom et l'etat. }
    LignesChoix[i].CaseACocher := TNewCheckBox.Create(PageChoix);
    LignesChoix[i].CaseACocher.Parent := LignesChoix[i].Panneau;
    LignesChoix[i].CaseACocher.Left := ScaleX(27);
    LignesChoix[i].CaseACocher.Top := ScaleY(1);
    LignesChoix[i].CaseACocher.Width := LargeurLigne - ScaleX(27) - ScaleX(52);
    LignesChoix[i].CaseACocher.Height := ScaleY(18);
    LignesChoix[i].CaseACocher.Caption := LignesChoix[i].Nom;
    LignesChoix[i].CaseACocher.Color := clWhite;
    LignesChoix[i].CaseACocher.Tag := i;
    LignesChoix[i].CaseACocher.OnClick := @CaseChoixClick;
    LignesChoix[i].CaseACocher.OnEnter := @CaseChoixEnter;

    LignesChoix[i].EtiquettePlace := TNewStaticText.Create(PageChoix);
    LignesChoix[i].EtiquettePlace.Parent := LignesChoix[i].Panneau;
    LignesChoix[i].EtiquettePlace.AutoSize := False;
    LignesChoix[i].EtiquettePlace.Left := LargeurLigne - ScaleX(52);
    LignesChoix[i].EtiquettePlace.Top := ScaleY(3);
    LignesChoix[i].EtiquettePlace.Width := ScaleX(48);
    LignesChoix[i].EtiquettePlace.Alignment := taRightJustify;
    LignesChoix[i].EtiquettePlace.Caption := LignesChoix[i].PlaceTexte;
    LignesChoix[i].EtiquettePlace.Color := clWhite;
    LignesChoix[i].EtiquettePlace.Tag := i;
    LignesChoix[i].EtiquettePlace.OnClick := @LigneClick;
    LignesChoix[i].EtiquettePlace.Cursor := crHandPoint;

    Y := Y + HauteurLigne;
  end;

  { Chromium : alerte sans navigateur, simple information sinon. }
  EtiquetteAlerte := TNewStaticText.Create(PageChoix);
  EtiquetteAlerte.Parent := PageChoix.Surface;
  EtiquetteAlerte.AutoSize := False;
  EtiquetteAlerte.WordWrap := True;
  EtiquetteAlerte.Left := 0;
  EtiquetteAlerte.Top := BasFonctions + ScaleY(2);
  EtiquetteAlerte.Width := LargeurLigne;
  EtiquetteAlerte.Height := Y - EtiquetteAlerte.Top;
  if NavigateurTrouve = '' then
  begin
    EtiquetteAlerte.Font.Color := $000B4FA0;
    EtiquetteAlerte.Caption :=
      'Aucun navigateur trouvé. Chromium est conseillé, ' +
      'sinon SAM n''ouvrira pas internet.';
  end
  else
    EtiquetteAlerte.Caption := 'Chromium n''est pas obligatoire : tu as déjà ' +
      NavigateurTrouve + '.';

  { Phrase de la ligne choisie, sous la liste. }
  EtiquettePhrase := TNewStaticText.Create(PageChoix);
  EtiquettePhrase.Parent := PageChoix.Surface;
  EtiquettePhrase.Left := 0;
  EtiquettePhrase.Top := Y + ScaleY(2);
  EtiquettePhrase.Width := PageChoix.SurfaceWidth;
  EtiquettePhrase.AutoSize := False;
  EtiquettePhrase.WordWrap := True;
  EtiquettePhrase.Height := ScaleY(26);

  EtiquetteTotaux := TNewStaticText.Create(PageChoix);
  EtiquetteTotaux.Parent := PageChoix.Surface;
  EtiquetteTotaux.Left := 0;
  EtiquetteTotaux.Top := EtiquettePhrase.Top + EtiquettePhrase.Height;
  EtiquetteTotaux.Width := PageChoix.SurfaceWidth;
  EtiquetteTotaux.AutoSize := False;
  EtiquetteTotaux.Font.Style := [fsBold];
end;

{ ---- page Pret : resume, bureau, demarrage ------------------------------- }

function ListeNoms(Groupe: Integer): String;
var
  i: Integer;
begin
  Result := '';
  for i := 0 to NbLignesChoix - 1 do
    if (LignesChoix[i].Groupe = Groupe) and
       (LignesChoix[i].Id <> 'chromium') and
       Assigned(LignesChoix[i].CaseACocher) and
       LignesChoix[i].CaseACocher.Checked then
    begin
      if Result <> '' then
        Result := Result + ', ';
      Result := Result + LignesChoix[i].Nom;
    end;
end;

function ResumeTexte(): String;
var
  Fonctions, Applis, Chromium: String;
begin
  Fonctions := ListeNoms(0);
  if Fonctions = '' then
    Fonctions := 'SAM seulement, aucune fonction en plus';
  Applis := ListeNoms(1);
  if Applis = '' then
    Applis := 'aucune';
  if ChromiumDejaLa(WizardDirValue) then
    Chromium := 'déjà sur ton ordinateur'
  else if LigneCochee('chromium') then
    Chromium := 'à télécharger'
  else if NavigateurTrouve <> '' then
    Chromium := 'pas installé, tu as déjà ' + NavigateurTrouve
  else
    Chromium := 'pas installé. Attention : aucun navigateur trouvé, ' +
      'SAM ne pourra pas ouvrir de pages internet';
  Result :=
    'Dossier : ' + WizardDirValue + #13#10 +
    'Choix : ' + ComboProfil.Items[ComboProfil.ItemIndex] + #13#10 +
    'Fonctions : ' + Fonctions + #13#10 +
    'Applis en plus : ' + Applis + #13#10 +
    'Chromium : ' + Chromium + #13#10 +
    EtiquetteTotaux.Caption;
  if ListeNoms(1) <> '' then
    Result := Result + #13#10 + #13#10 +
      'Les applis choisies s''installeront après la licence, avec ' +
      'MarexGen-Tools. Rien ne te sera redemandé.';
end;

procedure ConstruirePagePret();
begin
  PagePret := CreateCustomPage(PageChoix.ID, 'Prêt à installer',
    'Vérifie, puis clique sur Installer.');

  MemoResume := TNewMemo.Create(PagePret);
  MemoResume.Parent := PagePret.Surface;
  MemoResume.Left := 0;
  MemoResume.Top := 0;
  MemoResume.Width := PagePret.SurfaceWidth;
  MemoResume.Height := PagePret.SurfaceHeight - ScaleY(52);
  MemoResume.ReadOnly := True;
  MemoResume.ScrollBars := ssVertical;
  MemoResume.WordWrap := True;

  CaseBureau := TNewCheckBox.Create(PagePret);
  CaseBureau.Parent := PagePret.Surface;
  CaseBureau.Left := 0;
  CaseBureau.Top := MemoResume.Top + MemoResume.Height + ScaleY(8);
  CaseBureau.Width := PagePret.SurfaceWidth;
  CaseBureau.Caption := 'Icône sur le bureau';
  CaseBureau.Checked := True;

  CaseDemarrage := TNewCheckBox.Create(PagePret);
  CaseDemarrage.Parent := PagePret.Surface;
  CaseDemarrage.Left := 0;
  CaseDemarrage.Top := CaseBureau.Top + ScaleY(22);
  CaseDemarrage.Width := PagePret.SurfaceWidth;
  CaseDemarrage.Caption := 'Démarrer avec Windows';
  CaseDemarrage.Checked := False;
end;

{ ---- ecriture des choix --------------------------------------------------- }

function EchapperJson(Texte: String): String;
begin
  Result := Texte;
  StringChangeEx(Result, '\', '\\', True);
  StringChangeEx(Result, '"', '\"', True);
end;

function BoolTexte(Valeur: Boolean): String;
begin
  if Valeur then
    Result := 'true'
  else
    Result := 'false';
end;

{ Note les choix dans %LOCALAPPDATA%\MarexGen\choix-installation.json.
  L'installateur n'installe ni les applis ni Chromium : MarexGen lit
  ce fichier, met la licence, puis MarexGen-Tools installe les applis
  de applis_a_installer sans reposer la question. Une case decochee ne
  desinstalle jamais une appli. }
procedure EcrireChoix(AvecApplisAInstaller: Boolean);
var
  i: Integer;
  Profil, Modules, Applis, AInstaller, Texte: String;
  Lignes: TArrayOfString;
begin
  case ComboProfil.ItemIndex of
    ProfilComplet: Profil := 'complet';
    ProfilRapide: Profil := 'rapide';
  else
    Profil := 'personnaliser';
  end;
  Modules := '';
  Applis := '';
  AInstaller := '';
  for i := 0 to NbLignesChoix - 1 do
    if LignesChoix[i].Groupe = 0 then
    begin
      if Modules <> '' then
        Modules := Modules + ', ';
      Modules := Modules + '"' + LignesChoix[i].Id + '": ' +
        BoolTexte(LignesChoix[i].CaseACocher.Checked);
    end
    else if LignesChoix[i].CaseACocher.Checked then
    begin
      if Applis <> '' then
        Applis := Applis + ', ';
      Applis := Applis + '"' + LignesChoix[i].Id + '"';
      if AvecApplisAInstaller then
      begin
        if AInstaller <> '' then
          AInstaller := AInstaller + ', ';
        AInstaller := AInstaller + '"' + LignesChoix[i].Id + '"';
      end;
    end;
  Texte := '{"version": 1, "profil": "' + Profil + '", "modules": {' +
    Modules + '}, "applis": [' + Applis + '], "applis_a_installer": [' +
    AInstaller + '], "dossier": "' + EchapperJson(WizardDirValue) + '"';
  { Cle USB : MarexGen-Tools complet a cote de l'installateur, utilise
    apres la licence, sans internet. }
  if FileExists(ExpandConstant('{src}\MarexGen-Tools.exe')) then
    Texte := Texte + ', "tools_source": "' +
      EchapperJson(ExpandConstant('{src}\MarexGen-Tools.exe')) + '"';
  Texte := Texte + '}';
  ForceDirectories(ExpandConstant('{localappdata}\MarexGen'));
  { UTF-8 : le dossier peut avoir des accents, l'appli lit du JSON. }
  SetArrayLength(Lignes, 1);
  Lignes[0] := Texte;
  SaveStringsToUTF8FileWithoutBOM(CheminChoix(), Lignes, False);
end;

{ ---- fermeture de MarexGen avant de remplacer les fichiers -------------- }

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
      'Près de l''horloge, fais un clic droit sur son icône, puis ' +
      '« Quitter ». Clique ensuite sur « Réessayer ».',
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
  Phrase, Disque: String;
begin
  Result := '';
  { Dossier refuse : phrase simple, rien n'est installe. En mise a jour
    silencieuse le dossier est celui deja installe, deja valide. }
  if not (DejaInstalle and
          (Lowercase(WizardDirValue) = Lowercase(DossierConnu))) then
  begin
    Phrase := ValiderDossier(WizardDirValue);
    if Phrase <> '' then
    begin
      Result := Phrase;
      Exit;
    end;
  end;
  if not AttendreFermeture() then
  begin
    Result := 'Installation arrêtée : MarexGen est encore ouvert. ' +
      'Tes données n''ont pas été touchées.';
    Exit;
  end;
  Requis := TailleRequiseMo;
  Requis := Requis * 1048576;
  Disque := ExtractFileDrive(WizardDirValue);
  if Disque = '' then
    Disque := ExpandConstant('{localappdata}')
  else
    Disque := Disque + '\';
  if GetSpaceOnDisk64(Disque, Libre, Total) then
    if Libre < Requis then
      Result := 'Il ne reste pas assez de place sur le disque : ' +
        IntToStr(TailleRequiseMo) + ' Mo sont nécessaires, il en reste ' +
        IntToStr(Libre div 1048576) + '. Libère de la place, puis relance ' +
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
    if not WizardSilent then
      MsgBox('MarexGen est installé, mais il manque un composant de Microsoft ' +
        '(WebView2) pour afficher sa fenêtre. Vérifie la connexion internet, ' +
        'puis relance cette installation : elle ne touchera pas à tes données.',
        mbInformation, MB_OK);
end;

{ ---- evenements de l'assistant -------------------------------------------- }

function InitializeSetup(): Boolean;
begin
  NavigateurTrouve := DetecterNavigateur();
  LireChoixExistant();
  ChercherInstallationExistante();
  LigneSelectionnee := 0;
  RefusChromiumConfirme := False;
  EnApplication := False;
  Result := True;
end;

procedure CaseAccepteClick(Sender: TObject);
begin
  WizardForm.LicenseAcceptedRadio.Checked := CaseAccepte.Checked;
  WizardForm.LicenseNotAcceptedRadio.Checked := not CaseAccepte.Checked;
  WizardForm.NextButton.Enabled := CaseAccepte.Checked;
end;

procedure InitializeWizard();
var
  i: Integer;
  Dossier, Demarrage: String;
begin
  { A ce moment le bouton porte encore « * » : le texte vient d'Inno. }
  TexteBoutonSuivant := SetupMessage(msgButtonNext);
  RemplirLignesChoix();
  ConstruirePageChoix();
  ConstruirePagePret();

  { Conditions : case "J'accepte" a la place des deux boutons radio
    d'Inno. Suivant reste bloque tant qu'elle n'est pas cochee. }
  WizardForm.LicenseAcceptedRadio.Visible := False;
  WizardForm.LicenseNotAcceptedRadio.Visible := False;
  WizardForm.LicenseMemo.Height := WizardForm.LicenseNotAcceptedRadio.Top -
    ScaleY(6) - WizardForm.LicenseMemo.Top;
  CaseAccepte := TNewCheckBox.Create(WizardForm);
  CaseAccepte.Parent := WizardForm.LicensePage;
  CaseAccepte.Left := WizardForm.LicenseMemo.Left;
  CaseAccepte.Top := WizardForm.LicenseMemo.Top +
    WizardForm.LicenseMemo.Height + ScaleY(6);
  CaseAccepte.Width := WizardForm.LicenseMemo.Width;
  CaseAccepte.Caption := 'J''accepte';
  CaseAccepte.Checked := False;
  CaseAccepte.OnClick := @CaseAccepteClick;

  { Dossier : celui d'aujourd'hui, ou celui deja installe. En silence,
    on ne touche a rien : UsePreviousAppDir et /DIR decident. }
  if not WizardSilent then
    if DejaInstalle then
      WizardForm.DirEdit.Text := DossierConnu
    else if TexteJson(ChoixBrut, 'dossier') <> '' then
      WizardForm.DirEdit.Text := TexteJson(ChoixBrut, 'dossier');

  { Etat de depart des cases. }
  EnApplication := True;
  try
    if ChoixExistant then
    begin
      { Reinstallation : les choix precedents sont proposes. }
      ComboProfil.ItemIndex := ProfilInitial;
      for i := 0 to NbLignesChoix - 1 do
        if LignesChoix[i].Groupe = 0 then
          if LignesChoix[i].Id = 'chromium' then
            LignesChoix[i].CaseACocher.Checked :=
              BoolJson(ChoixBrut, 'chromium', NavigateurTrouve = '')
          else
            LignesChoix[i].CaseACocher.Checked :=
              BoolJson(ChoixBrut, LignesChoix[i].Id,
                LignesChoix[i].DefautComplet)
        else
          LignesChoix[i].CaseACocher.Checked :=
            AppliJsonChoisie(ChoixBrut, LignesChoix[i].Id,
              LignesChoix[i].DefautComplet);
    end
    else
    begin
      { Nouveau PC : Complet. PC deja installe sans choix enregistre :
        tout allume, rien ne disparait apres la mise a jour. }
      ComboProfil.ItemIndex := ProfilComplet;
      AppliquerProfil(ProfilComplet, DejaInstalle);
    end;
  finally
    EnApplication := False;
  end;
  ChoisirLigne(0);

  { Bureau et demarrage : l'etat actuel du PC, sinon les defauts
    (bureau coche, demarrage decoche). }
  Dossier := DossierConnu;
  if Dossier = '' then
    Dossier := ExpandConstant('{localappdata}\Programs\MarexGen');
  CaseBureau.Checked := (not DejaInstalle) or
    FileExists(ExpandConstant('{autodesktop}\MarexGen.lnk'));
  CaseDemarrage.Checked := False;
  if RegQueryStringValue(HKCU, CleRun, 'MarexGen', Demarrage) then
    if Pos(Lowercase(AddBackslash(Dossier) + 'MarexGen.exe'),
           Lowercase(Demarrage)) > 0 then
      CaseDemarrage.Checked := True;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  { Reinstallation par-dessus : la page Dossier est sautee, le dossier
    deja installe est garde. }
  if (PageID = wpSelectDir) and DejaInstalle then
    Result := True;
  { Bureau et demarrage sont sur la page Pret, pas sur la page Taches. }
  if PageID = wpSelectTasks then
    Result := True;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = PagePret.ID then
  begin
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
    WizardForm.ActiveControl := WizardForm.NextButton;
    WizardForm.NextButton.Enabled := True;
    MemoResume.Text := ResumeTexte();
  end
  else if CurPageID = wpLicense then
  begin
    WizardForm.NextButton.Caption := TexteBoutonSuivant;
    WizardForm.NextButton.Enabled := CaseAccepte.Checked;
  end
  else if CurPageID = wpFinished then
  begin
    WizardForm.NextButton.Caption := SetupMessage(msgButtonFinish);
    WizardForm.NextButton.Enabled := True;
  end
  else if (CurPageID = wpWelcome) or (CurPageID = wpSelectDir) or
          (CurPageID = PageChoix.ID) then
  begin
    WizardForm.NextButton.Caption := TexteBoutonSuivant;
    WizardForm.NextButton.Enabled := True;
    if CurPageID = PageChoix.ID then
      MajTotaux();
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Phrase: String;
begin
  Result := True;
  { Inno passe aussi ici en silence : aucune question, sinon la mise a
    jour attendrait pour toujours une reponse que personne ne voit. }
  if WizardSilent and (CurPageID <> PagePret.ID) then
    Exit;
  if CurPageID = wpLicense then
    Result := CaseAccepte.Checked
  else if CurPageID = wpSelectDir then
  begin
    Phrase := ValiderDossier(WizardForm.DirEdit.Text);
    if Phrase <> '' then
    begin
      MsgBox(Phrase, mbInformation, MB_OK);
      Result := False;
    end;
  end
  else if CurPageID = PageChoix.ID then
  begin
    { Aucun navigateur et Chromium refuse : une seule confirmation,
      puis on continue. }
    if (NavigateurTrouve = '') and (not LigneCochee('chromium')) and
       (not ChromiumDejaLa(WizardDirValue)) and
       (not RefusChromiumConfirme) then
      if MsgBox('Sans Chromium, SAM ne pourra pas ouvrir de pages ' +
           'internet.' + #13#10 + #13#10 +
           'Continuer sans Chromium ?', mbConfirmation, MB_YESNO) = IDYES then
        RefusChromiumConfirme := True
      else
        Result := False;
  end
  else if CurPageID = PagePret.ID then
  begin
    { Les cases de la page Pret decident des taches. En silence, elles
      reprennent l'etat actuel du PC (voir InitializeWizard). }
    if CaseBureau.Checked then
      WizardSelectTasks('bureau')
    else
      WizardSelectTasks('!bureau');
    if CaseDemarrage.Checked then
      WizardSelectTasks('demarrage')
    else
      WizardSelectTasks('!demarrage');
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Demarrage: String;
begin
  if CurStep = ssPostInstall then
  begin
    if WizardSilent then
    begin
      { Mise a jour silencieuse : aucune question, choix et dossier
        gardes, leger comme complet. Choix deja enregistres : on ne
        touche pas au fichier, les applis ne repartent pas. PC sans
        choix enregistre : tout allume, mais aucune appli a installer
        en surprise. }
      if not ChoixExistant then
        EcrireChoix(False);
    end
    else
    begin
      EcrireChoix(True);
      { Bureau ou demarrage decoche a la reinstallation : on retire
        seulement ce qui appartient a ce MarexGen-la. }
      if not CaseBureau.Checked then
        DeleteFile(ExpandConstant('{autodesktop}\MarexGen.lnk'));
      if not CaseDemarrage.Checked then
        if RegQueryStringValue(HKCU, CleRun, 'MarexGen', Demarrage) then
          if Pos(Lowercase(ExpandConstant('{app}\MarexGen.exe')),
                 Lowercase(Demarrage)) > 0 then
            RegDeleteValue(HKCU, CleRun, 'MarexGen');
    end;
    InstallerWebView2SiAbsent();
  end;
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
    MsgBox('MarexGen est désinstallé. Tes données (documents, discussions, ' +
      'réglages) sont conservées dans %APPDATA%\MarexGen.', mbInformation, MB_OK);
end;
