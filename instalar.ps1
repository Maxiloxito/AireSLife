# Instala o actualiza la app y su motor en %USERPROFILE%\aire-motor. No toca los horarios, el historial ni la conexión con el aire.
$ErrorActionPreference = 'Stop'
$destino = "$HOME\aire-motor"
$nueva = "$env:TEMP\AireApp.exe" # no Aire.exe: Windows la abriría al escribir el comando «aire»
$net = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319" # el compilador que ya trae Windows

# Primero todo lo que puede fallar: mientras tanto, lo instalado sigue cumpliendo los horarios
try { py -3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' } catch { } # sin Python, el comando py no existe
if ($LASTEXITCODE -ne 0) { throw 'Falta Python 3.10 o más nuevo / You need Python 3.10 or newer: https://www.python.org/downloads/' }
New-Item $destino -ItemType Directory -Force | Out-Null
if (-not (Test-Path "$destino\venv\Scripts\pip.exe")) { py -3 -m venv "$destino\venv" } # pip es lo último que instala: si está, quedó completo
& "$destino\venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r "$PSScriptRoot\motor\requirements.txt"
if ($LASTEXITCODE) { throw 'No se pudieron bajar las librerías. Revisa internet y vuelve a intentarlo. / Could not download the libraries. Check the internet and try again.' }

Push-Location "$PSScriptRoot\app"
& "$net\csc.exe" /nologo /codepage:65001 /optimize /target:winexe "/out:$nueva" /win32manifest:aire.manifest /win32icon:aire.ico /resource:Tablero.xaml `
    "/lib:$net\WPF" /r:PresentationFramework.dll,PresentationCore.dll,WindowsBase.dll,System.Xaml.dll,UIAutomationTypes.dll,System.Net.Http.dll,System.Web.Extensions.dll *.cs
Pop-Location
if ($LASTEXITCODE) { throw 'No se pudo compilar la app. / Could not compile the app.' }

# Recién ahora detiene lo que esté andando y lo reemplaza
Get-Process AireApp -ErrorAction SilentlyContinue | Where-Object Path -EQ "$destino\AireApp.exe" | Stop-Process -PassThru | Wait-Process
$permiso = @{ Authorization = "Bearer $(Get-Content "$destino\permiso-8765.txt" -ErrorAction SilentlyContinue)" } # la contraseña interna del motor
try { [void](Invoke-WebRequest http://127.0.0.1:8765/detener -Method Post -Headers $permiso -ContentType application/json -Body '{}' -UseBasicParsing) } catch { } # no estaba andando
Copy-Item "$PSScriptRoot\motor\*" $destino -Include *.py, *.txt, *.cmd
New-Item "$destino\textos" -ItemType Directory -Force | Out-Null
Copy-Item "$PSScriptRoot\motor\textos\*.xml" "$destino\textos"
Move-Item $nueva "$destino\AireApp.exe" -Force

$acceso = "$([Environment]::GetFolderPath('Programs'))\Aire.lnk"
$a = (New-Object -ComObject WScript.Shell).CreateShortcut($acceso)
$a.TargetPath = "$destino\AireApp.exe"
$a.Save()
explorer.exe $acceso # la abre Windows y no esta ventana, para que no se cierre con ella
'Listo. La app quedó junto al reloj y en el menú Inicio, con el nombre Aire. / Done. The app is next to the clock and in the Start menu, as Aire.'
if (-not (Test-Path "$destino\aire.json")) { 'Se abrió para que conectes tu aire: sigue los pasos que muestra. / It opened so you can connect your AC: follow the steps it shows.' }
