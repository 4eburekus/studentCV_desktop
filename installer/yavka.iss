; Inno Setup 6 — установщик Я.В.К.А.
;
; Компиляция (после pyinstaller + prepare_bundle.py):
;   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\yavka.iss
;
; На момент написания файла Inno Setup на машине НЕ установлен — скачивается с
; jrsoftware.org/innopack.html (или winget install JRSoftware.InnoSetup).
;
; Берётся готовая папка dist\studentCV-Я.В.К.А: в ней уже лежат exe, _internal,
; models\buffalo_l и (после первого запуска) data\. Ничего не компилируется и не
; подставляется на лету — установщик только копирует то, что проверил prepare_bundle.py.

#define AppName    "Я.В.К.А."
#define AppNameEn  "studentCV-YaVKA"
#define AppVersion "1.0.0"
#define AppPublisher "Учёт посещаемости"
#define BundleDir  "..\dist\studentCV-Я.В.К.А"
#define ExeName    "Я.В.К.А.exe"

[Setup]
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppId={#AppNameEn}

DefaultDirName={autopf}\{#AppNameEn}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\dist\installer
OutputBaseFilename={#AppNameEn}-setup-{#AppVersion}
SetupIconFile=
UninstallDisplayName={#AppName}

; 64-битная поставка.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

; Установка без прав администратора: приложение пишет data/ рядом с exe, а в
; Program Files это запрещено. config.resolve_paths() при недоступной записи
; уводит данные в %LOCALAPPDATA%, но чище ставить туда, где запись разрешена.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DisableWelcomePage=no

; Итоговая папка весит больше гигабайта (Qt + scipy + skimage + 191 МБ моделей).
DiskSpanning=no
Compression=lzma2/max
SolidCompression=yes

WizardStyle=modern

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительно:"

[Files]
; Всё содержимое готовой папки поставки, рекурсивно.
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
; data/ создаётся при первом запуске, но права на неё удобнее иметь заранее.
Name: "{app}\data"
Name: "{app}\data\photos"
Name: "{app}\data\exports"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#ExeName}"
Name: "{group}\Папка данных"; Filename: "{code:DataDir}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#ExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#ExeName}"; Description: "Запустить {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Журнал и эталоны — данные пользователя. Удаляем только с явного согласия ниже,
; иначе деинсталляция сотрёт отметки посещаемости.
Type: filesandordirs; Name: "{app}\data\exports"

[Code]
// Куда приложение реально кладёт базу: рядом с exe, а если писать нельзя —
// в %LOCALAPPDATA%. Ярлык «Папка данных» должен вести туда же, см. config._data_dir.
function DataDir(Param: String): String;
var
  Sibling: String;
begin
  Sibling := ExpandConstant('{app}\data');

  if DirExists(Sibling) or CreateDir(Sibling) then
    Result := Sibling
  else
    Result := ExpandConstant('{localappdata}\Я.В.К.А\data');
end;

// Перед удалением спрашиваем про данные: их потеря болезненнее, чем лишний клик.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Folder: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;

  Folder := DataDir('');

  if DirExists(Folder) then
    if MsgBox('Удалить папку с базой, эталонами и выгрузками?' + #13#10 + Folder,
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(Folder, True, True, True);
end;
