; arddong ArdMusic(아드뮤) 설치 파일 = 사용자 권한 설치 + 음원 파일 연결
#define AppVer "0.1.9"

[Setup]
AppId={{C4E0B7A1-52D3-4F6E-9A18-7B3D2E9F6A41}
AppName=ArdMusic
AppVersion={#AppVer}
AppPublisher=arddong
DefaultDirName={autopf}\ArdMusic
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
DisableDirPage=yes
OutputDir=dist
OutputBaseFilename=ArdMusic_Setup_{#AppVer}
SetupIconFile=src\ardmu.ico
UninstallDisplayIcon={app}\ArdMusic.exe
UninstallDisplayName=ArdMusic (아드뮤)
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ChangesAssociations=yes
CloseApplications=yes

[Languages]
; 설치 화면 언어 = 윈도우 화면 언어를 따른다 (앱 화면 7개 언어와 같은 묶음)
Name: "ko"; MessagesFile: "compiler:Languages\Korean.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "zhcn"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"

[CustomMessages]
ko.AppTitle=아드뮤
en.AppTitle=ArdMusic
ja.AppTitle=ArdMusic
zhcn.AppTitle=ArdMusic
es.AppTitle=ArdMusic
pt.AppTitle=ArdMusic
ar.AppTitle=ArdMusic
ko.AssocTask=음원 파일을 두 번 누르면 아드뮤로 열기
en.AssocTask=Open audio files with ArdMusic on double-click
ja.AssocTask=音声ファイルをダブルクリックで ArdMusic で開く
zhcn.AssocTask=双击音频文件时用 ArdMusic 打开
es.AssocTask=Abrir archivos de audio con ArdMusic al hacer doble clic
pt.AssocTask=Abrir arquivos de áudio no ArdMusic com clique duplo
ar.AssocTask=فتح ملفات الصوت في ArdMusic عند النقر المزدوج
ko.DeskTask=바탕 화면에 바로 가기
en.DeskTask=Create a desktop shortcut
ja.DeskTask=デスクトップにショートカットを作る
zhcn.DeskTask=创建桌面快捷方式
es.DeskTask=Crear un acceso directo en el escritorio
pt.DeskTask=Criar atalho na área de trabalho
ar.DeskTask=إنشاء اختصار على سطح المكتب
ko.AudioType=아드뮤 음원
en.AudioType=ArdMusic audio
ja.AudioType=ArdMusic 音源
zhcn.AudioType=ArdMusic 音频
es.AudioType=Audio de ArdMusic
pt.AudioType=Áudio do ArdMusic
ar.AudioType=صوت ArdMusic
ko.AppDesc=받은 음원을 같은 크기로 트는 플레이어
en.AppDesc=Plays every track at the same loudness
ja.AppDesc=どの音源も同じ音量で再生するプレーヤー
zhcn.AppDesc=以相同响度播放每首曲目的播放器
es.AppDesc=Reproduce cada pista con el mismo volumen
pt.AppDesc=Toca cada faixa com o mesmo volume
ar.AppDesc=يشغّل كل مقطع بنفس مستوى الصوت

[Tasks]
Name: "assoc"; Description: "{cm:AssocTask}"
Name: "desktopicon"; Description: "{cm:DeskTask}"; Flags: unchecked

[Files]
Source: "_build\dist\ArdMusic\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{cm:AppTitle}"; Filename: "{app}\ArdMusic.exe"
Name: "{autodesktop}\{cm:AppTitle}"; Filename: "{app}\ArdMusic.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Classes\ArdMusic.Audio"; ValueType: string; ValueName: ""; ValueData: "{cm:AudioType}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\ArdMusic.Audio\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\ArdMusic.exe,0"
Root: HKCU; Subkey: "Software\Classes\ArdMusic.Audio\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\ArdMusic.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\Applications\ArdMusic.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "{cm:AppTitle}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\ArdMusic.exe\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\ArdMusic.exe"" ""%1"""
Root: HKCU; Subkey: "Software\ArdMusic"; Flags: uninsdeletekeyifempty
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "{cm:AppTitle}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "{cm:AppDesc}"
Root: HKCU; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "ArdMusic"; ValueData: "Software\ArdMusic\Capabilities"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.wav\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".wav"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.wav"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.flac\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".flac"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.flac"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.aif\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".aif"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.aif"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.aiff\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".aiff"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.aiff"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.ogg\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".ogg"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.ogg"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.oga\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".oga"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.oga"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.mp3\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mp3"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.mp3"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.m4a\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".m4a"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.m4a"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.aac\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".aac"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.aac"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.wma\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".wma"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.wma"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.opus\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".opus"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.opus"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.mp2\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mp2"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.mp2"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.ac3\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".ac3"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.ac3"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.amr\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".amr"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.amr"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.caf\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".caf"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.caf"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.ape\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".ape"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.ape"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.wv\OpenWithProgids"; ValueType: string; ValueName: "ArdMusic.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\ArdMusic\Capabilities\FileAssociations"; ValueType: string; ValueName: ".wv"; ValueData: "ArdMusic.Audio"
Root: HKCU; Subkey: "Software\Classes\.wv"; ValueType: string; ValueName: ""; ValueData: "ArdMusic.Audio"; Flags: uninsdeletevalue; Tasks: assoc

[Run]
Filename: "{app}\ArdMusic.exe"; Description: "아드뮤 열기"; Flags: nowait postinstall skipifsilent



