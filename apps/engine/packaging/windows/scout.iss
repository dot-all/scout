; Inno Setup script for the Windows installer.
; Build from apps/engine after PyInstaller: iscc /DAppVersion=1.2.3 packaging\windows\scout.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F1C2B9E-3D4A-4E8B-9C57-2A1D0E6B7F43}
AppName=Scout
AppVersion={#AppVersion}
AppVerName=Scout {#AppVersion}
AppPublisher=Scout
AppPublisherURL=https://github.com/dot-all/scout
AppSupportURL=https://github.com/dot-all/scout/issues
DefaultDirName={autopf}\Scout
DefaultGroupName=Scout
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=Scout-windows-x64-setup
SetupIconFile=..\icons\scout.ico
UninstallDisplayIcon={app}\Scout.exe
UninstallDisplayName=Scout
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\Scout\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Scout"; Filename: "{app}\Scout.exe"
Name: "{autodesktop}\Scout"; Filename: "{app}\Scout.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Scout.exe"; Description: "{cm:LaunchProgram,Scout}"; Flags: nowait postinstall skipifsilent

[CustomMessages]
spanish.NoWebView2=Scout necesita Microsoft Edge WebView2 Runtime, que no está instalado en este equipo.%n%n¿Abrir la página de descarga de Microsoft? Instálalo y luego abre Scout.
english.NoWebView2=Scout needs the Microsoft Edge WebView2 Runtime, which is not installed on this computer.%n%nOpen the Microsoft download page? Install it, then open Scout.

[Code]
const
  WebView2Client = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2Download = 'https://go.microsoft.com/fwlink/p/?LinkId=2124703';

function HasWebView2(): Boolean;
var
  Version: String;
begin
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKLM, WebView2Client, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, WebView2Client, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
begin
  if (CurStep = ssPostInstall) and not WizardSilent() and not HasWebView2() then
    if MsgBox(CustomMessage('NoWebView2'), mbConfirmation, MB_YESNO) = IDYES then
      ShellExec('open', WebView2Download, '', '', SW_SHOWNORMAL, ewNoWait, ResultCode);
end;
