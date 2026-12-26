# Prueba la app completa contra un aire simulado: la maneja como un lector de pantalla y comprueba qué recibió el aire.
# Abre el panel casi un minuto y mueve el mouse un momento; si mientras tanto haces clic en otra parte, el panel se cierra y la prueba falla. No toca el aire real.
param($exe = "$HOME\aire-motor\AireApp.exe", $python = "$HOME\aire-motor\venv\Scripts\python.exe")
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms
Add-Type -Name Ventanas -Namespace Prueba -MemberDefinition '[DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
[DllImport("user32.dll")] public static extern void mouse_event(uint que, int x, int y, uint datos, IntPtr extra);
[DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr tras, int x, int y, int ancho, int alto, uint opciones);
[DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);'
[void][Prueba.Ventanas]::SetThreadDpiAwarenessContext([IntPtr]-4) # que todo se mida en píxeles, sin la escala de la pantalla
$env:AIRE_PUERTO = 8766 # otro puerto: no se cruza con el motor de verdad
$permiso = "$HOME\aire-motor\permiso-8766.txt" # la contraseña interna del motor simulado
$A = [Windows.Automation.AutomationElement]

function Pedir($ruta, $cuerpo) {
    $a = @{ Uri = "http://127.0.0.1:8766$ruta"; Headers = @{ Authorization = "Bearer $(Get-Content $permiso)" }; UseBasicParsing = $true; TimeoutSec = 20 }
    if ($cuerpo) { $a += @{ Method = 'Post'; ContentType = 'application/json'; Body = $cuerpo } }
    [Text.Encoding]::UTF8.GetString((Invoke-WebRequest @a).RawContentStream.ToArray()) | ConvertFrom-Json
}
function Aire { (Pedir /estado).aire }
function Horarios { , @((Pedir /estado).automatizaciones) } # la coma evita que PowerShell desarme una lista de un solo horario
function Simular($que) { $motor.StandardInput.WriteLine($que) }
function Esperar($que, [scriptblock]$condicion) {
    foreach ($i in 1..80) { try { if (& $condicion) { "BIEN  $que"; return } } catch { }; Start-Sleep -Milliseconds 100 }
    throw "MAL   $que$(if ($app -and -not (Panel)) { '. El panel estaba cerrado: ¿hubo un clic en otra parte?' })"
}
function Buscar($nombre) {
    $de = { param($propiedad) New-Object Windows.Automation.PropertyCondition $propiedad, $nombre }
    $suyo = New-Object Windows.Automation.PropertyCondition $A::ProcessIdProperty, $app.Id
    foreach ($v in $A::RootElement.FindAll('Children', $suyo)) {
        $e = $v.FindFirst('Descendants', (New-Object Windows.Automation.OrCondition (& $de $A::AutomationIdProperty), (& $de $A::NameProperty)))
        if ($e) { return $e }
    }
}
function Usar($nombre, $valor) {
    foreach ($i in 1..30) { $e = Buscar $nombre; if ($e -and $e.Current.IsEnabled) { break }; Start-Sleep -Milliseconds 100 }
    if (-not $e) { throw "No está «$nombre»." }
    $p = $null
    foreach ($tipo in 'RangeValue', 'Value', 'SelectionItem', 'Toggle', 'Invoke') {
        if (-not $e.TryGetCurrentPattern(([type]"Windows.Automation.${tipo}Pattern")::Pattern, [ref]$p)) { continue }
        switch ($tipo) { SelectionItem { $p.Select() } Toggle { $p.Toggle() } Invoke { $p.Invoke() } default { $p.SetValue($valor) } }
        return
    }
    throw "«$nombre» no se puede usar."
}
function Dice($nombre) { (Buscar $nombre).Current.Name }
function Ventana($nombre, $en = $A::RootElement) {
    $en.FindFirst('Children', (New-Object Windows.Automation.AndCondition (New-Object Windows.Automation.PropertyCondition $A::ProcessIdProperty, $app.Id), (New-Object Windows.Automation.PropertyCondition $A::NameProperty, $nombre)))
}
function Panel { Ventana Aire }
function Tecla($codigo) { [void][Prueba.Ventanas]::PostMessage([IntPtr](Panel).Current.NativeWindowHandle, 0x100, [IntPtr]$codigo, [IntPtr]0) } # solo le llega al panel
function Clic($x, $y) { # con el mouse de verdad, que después vuelve a donde estaba
    $antes = [Windows.Forms.Cursor]::Position; [Windows.Forms.Cursor]::Position = New-Object Drawing.Point $x, $y
    2, 4 | ForEach-Object { [Prueba.Ventanas]::mouse_event($_, 0, 0, 0, [IntPtr]0) }
    foreach ($i in 1..15) { [Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 40 }
    [Windows.Forms.Cursor]::Position = $antes
}
function ClicFuera { # en una ventana propia, para no tocar nada tuyo
    $otra = New-Object Windows.Forms.Form -Property @{ Text = 'Prueba'; StartPosition = 'Manual'; Width = 200; Height = 120; TopMost = $true; ShowInTaskbar = $false }
    $otra.Show(); $p = $otra.PointToScreen((New-Object Drawing.Point 60, 40)); Clic $p.X $p.Y; $otra.Close()
}
function ClicNumeros { # los de la app instalada están en el mismo lugar: se ponen encima los de la prueba
    $tareas = $A::RootElement.FindFirst('Children', (New-Object Windows.Automation.PropertyCondition $A::ClassNameProperty, 'Shell_TrayWnd'))
    $n = Ventana 'Aire en la barra de tareas' $tareas; [void][Prueba.Ventanas]::SetWindowPos([IntPtr]$n.Current.NativeWindowHandle, [IntPtr]-1, 0, 0, 0, 0, 0x13)
    $r = $n.Current.BoundingRectangle; Clic ($r.X + $r.Width / 2) ($r.Y + $r.Height / 2)
}

function Iniciar($que) {
    $i = New-Object Diagnostics.ProcessStartInfo $python, "-B -X utf8 probar.py $que"
    $i.WorkingDirectory = "$PSScriptRoot\..\motor"; $i.UseShellExecute = $false; $i.CreateNoWindow = $i.RedirectStandardInput = $i.RedirectStandardOutput = $true
    [Diagnostics.Process]::Start($i)
}

# Cada texto de la app tiene que estar en inglés, y la tabla no puede guardar textos que ya no se usan
$codigo = Get-Content "$PSScriptRoot\*.cs" -Raw -Encoding UTF8
$usados = [regex]::Matches($codigo, 'Idioma\.T\("((?:[^"\\]|\\.)*)"') + [regex]::Matches((Get-Content "$PSScriptRoot\Tablero.xaml" -Raw -Encoding UTF8), '(?:Text|Content|ToolTip|AutomationProperties\.Name)="([^"{]*\p{L}[^"]*)"') | ForEach-Object { $_.Groups[1].Value } | Where-Object { $_ -notin 'Español', 'English' } | Sort-Object -Unique -CaseSensitive
$tabla = [regex]::Matches($codigo, '\{ "((?:[^"\\]|\\.)*)", "(?:[^"\\]|\\.)+" \},\r?\n') | ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique -CaseSensitive
$dispares = Compare-Object $usados $tabla -CaseSensitive | ForEach-Object { "$($_.SideIndicator) $($_.InputObject)" }
if ($dispares) { throw "MAL   los textos y su inglés no calzan:`n$($dispares -join "`n")" } else { "BIEN  los $($tabla.Count) textos están en inglés" }

$idioma = "$(Split-Path $exe)\idioma.txt"; $elegido = Get-Content $idioma -ErrorAction SilentlyContinue # al final vuelve al que tenías
Set-Content $idioma es
$motor = Iniciar demo
try {
    Esperar 'el motor simulado parte sin un aire' { -not (Pedir /estado).conectado }
    $app = Start-Process $exe -PassThru
    Esperar 'la app se abre y pide conectarlo' { Buscar VerQr }
    Usar Codigo cl4567; Usar VerQr; Esperar 'un código mal escrito se explica' { (Dice MensajeCodigo) -match 'no reconoce ese código' }
    Usar Codigo Cl4567; Usar VerQr; Usar OtroQr; Esperar 'muestra el QR y espera' { (Dice MensajeQr) -match 'Esperando que confirmes' }
    Simular 'aires 2'; Simular 'en_red false'; Simular 'confirmado true'
    Esperar 'al confirmar en el celular, elige entre los aires de la cuenta' { Buscar 'Aire del living' }
    Usar 'Aire portátil'; Esperar 'si no aparece en la red, lo explica' { (Dice MensajeAires) -match 'No encontré el aire' }
    Simular 'en_red true'; Usar 'Aire portátil'; Esperar 'conectado, muestra su estado' { (Dice Titulo) -eq 'Encendido en frío' }
    if ((& "$HOME\aire-motor\aire" estado) -match 'en la habitación') { 'BIEN  los comandos funcionan' } else { throw 'MAL   los comandos no funcionan' }

    Usar Apagar; Esperar 'apagar' { -not (Aire).encendido }
    Esperar 'el panel lo muestra' { (Dice Titulo) -eq 'Apagado' }
    Usar Encender; Esperar 'encender' { (Aire).encendido }
    Usar Escala 26; Esperar 'temperatura con la escala' { (Aire).deseada -eq 26 }
    $mas = (Buscar 'Subir un grado').GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern); $mas.Invoke(); $mas.Invoke() # buscarlo entre los dos toques puede demorar más de lo que la app los espera
    Esperar 'dos toques seguidos' { (Aire).deseada -eq 28 }
    Usar 'Bajar un grado'; Esperar 'bajar un grado' { (Aire).deseada -eq 27 }
    Usar Alto; Esperar 'ventilador alto' { (Aire).ventilador -eq 'high' }
    Usar Dormir; Esperar 'dormir, que baja el ventilador' { (Aire).dormir -and (Aire).ventilador -eq 'low' }
    Usar Calor; Esperar 'calor, con la temperatura que recordaba' { (Aire).modo -eq 'heat' -and (Aire).deseada -eq 23 }
    Usar Seco; Esperar 'seco' { (Aire).modo -eq 'dry' -and -not (Buscar Alto).Current.IsEnabled }
    Usar Ventilar; Esperar 'ventilar, que no usa temperatura' { (Aire).modo -eq 'fan' -and -not (Buscar Escala).Current.IsEnabled }
    Usar Frío; Esperar 'frío' { (Aire).modo -eq 'cool' }
    if (@(Pedir /historial | ForEach-Object { $_ } | Where-Object { $_.texto -match 'poner a 27|a 27' }).Count -ne 1) { throw 'MAL   los toques seguidos se juntan en una orden' }

    $calor = 'Encender en calor a 23°'
    Usar IrHorarios; Usar Agregar; Usar Guardar
    Esperar 'horario nuevo: apagar todos los días a las 01:00' { $h = Horarios; $h.Count -eq 1 -and $h[0].que -eq 'apagar' -and $h[0].hora -eq '01:00' -and $h[0].dias -eq '0123456' }
    [void](Pedir /programar '{"cambios": {"encendido": true}, "hora": "01:05", "dias": "0123456"}')
    Esperar 'si lo hacen partir muy seguido, lo aconseja' { (Dice Consejo) -match '^A las 01:05 vuelve a encenderse sin descansar' }
    [void](Pedir /borrar "{""id"": $((Horarios)[1].id)}"); Esperar 'y deja de aconsejarlo' { -not (Buscar Consejo) -and (Horarios).Count -eq 1 }
    Usar '01:00 Apagar. Todos los días'; Usar 'Una hora menos'; Usar 'Cinco minutos más'; Usar Encender
    Usar Calor; Usar 'Un grado más'; 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Domingo' | ForEach-Object { Usar $_ }; Usar Guardar
    Esperar 'cambiarlo: encender en calor, viernes y sábado' { $h = Horarios; $h.Count -eq 1 -and $h[0].que -eq 'encender en calor a 23 °C' -and $h[0].hora -eq '00:05' -and $h[0].dias -eq '45' }
    Usar "Activar $calor a las 00:05"; Esperar 'pausarlo' { -not (Horarios)[0].activa }
    Usar "Activar $calor a las 00:05"; Esperar 'activarlo de nuevo' { (Horarios)[0].activa }
    Usar "00:05 $calor. Vie, sáb"; Usar Minuto 75; Usar Guardar
    Esperar 'una hora imposible se rechaza y se explica' { (Dice ErrorFormulario) -match 'La hora se escribe como' -and (Horarios)[0].hora -eq '00:05' }
    Usar Borrar; Esperar 'borrarlo' { (Horarios).Count -eq 0 }
    Usar Volver

    Simular '15 2'; Esperar 'una falla del aire se avisa' { (Dice TextoAviso) -match 'marca una falla' }
    Usar Entendido; Esperar 'el aviso se puede cerrar' { -not (Buscar TextoAviso) }
    Esperar 'y el motor lo recuerda, para que no salga de nuevo' { (Pedir /estado).avisos.Count -eq 0 }
    Simular 'responde false'; Esperar 'se nota si el aire no responde' { (Dice Titulo) -eq 'El aire no responde' -and -not (Buscar Encender).Current.IsEnabled }
    Simular 'responde true'; Esperar 'y cuando vuelve' { (Dice Titulo) -eq 'Encendido en frío' }

    Tecla 38; Esperar 'flecha arriba: un grado más' { (Aire).deseada -eq 28 }
    Usar Ajustes; Usar 'Conectar el aire de nuevo'; Usar ConClave; Usar Id aire1; Usar Clave corta; Usar ConectarClave
    Esperar 'una clave incompleta se explica' { (Dice MensajeClave) -match '16 caracteres' }
    Usar Clave 0123456789abcdef; Usar ConectarClave; Esperar 'conectarlo con la clave escrita a mano' { (Dice Titulo) -eq 'Encendido en frío' }

    Usar Ajustes; Usar 'Usar desde el celular'; $celular = Iniciar celular; $numero = $celular.StandardOutput.ReadLine()
    Esperar 'un celular se quiere vincular: los dos muestran el mismo número' { (Dice Numero) -eq $numero }
    ClicFuera; Esperar 'mientras se comparan, un clic en otra parte no cierra el panel' { [bool](Panel) }
    Usar 'Es el mismo número'; Esperar 'al aceptarlo, el celular puede dar órdenes' { (Aire).deseada -eq 19 }
    ClicFuera; Esperar 'después sí, aunque el panel ya no estuviera al frente' { -not (Panel) }
    Start-Process $exe -Wait; Usar IrHorarios; Esperar 'dice qué celular no tiene los últimos cambios' { (Dice NotaHorarios) -match 'abre la app en Un celular' }
    Tecla 27; Usar IrAjustes; Usar IrCelulares
    Usar 'Quitar Un celular'; Esperar 'quitarlo de la lista' { (Pedir /celulares '{}').celulares.Count -eq 0 -and -not (Buscar 'Quitar Un celular') }
    Tecla 27; Esperar 'Esc vuelve a la página anterior' { Buscar 'Detener todo' }
    Tecla 27; Esperar 'y a la primera' { (Buscar Escala) -and -not (Buscar 'Detener todo') }
    Tecla 27; Esperar 'y otra vez Esc cierra el panel' { -not (Panel) }
    Start-Process $exe -Wait; Esperar 'abrir la app dos veces muestra la que ya estaba' { [bool](Panel) }
    ClicNumeros; Esperar 'tocar los números lo cierra' { -not (Panel) }
    ClicNumeros; Esperar 'y tocarlos otra vez lo abre' { [bool](Panel) }
    ClicFuera; Esperar 'un clic en otra parte lo cierra' { -not (Panel) }; Start-Process $exe -Wait
    [void](Pedir /programar '{"cambios": {"encendido": false}, "hora": "01:00", "dias": "0123456"}')
    Usar Ajustes; Usar English; Esperar 'cambiar a inglés' { Buscar 'Stop everything' }
    Tecla 27; Esperar 'también lo que dice el motor' { (Dice Titulo) -eq 'On in cool mode' -and (Dice Proximo) -eq 'Turn off' }
    if (Buscar TextoAviso) { throw 'MAL   el aviso cerrado volvió a salir en el panel nuevo' }
    Usar Settings; Usar 'Stop everything'
    Esperar 'detener todo cierra la app y el motor' { $app.HasExited -and $motor.HasExited }
} finally {
    if ($app -and -not $app.HasExited) { $app.Kill() }
    if (-not $motor.HasExited) { $motor.Kill() }
    Remove-Item Env:AIRE_PUERTO, $idioma, $permiso
    if ($elegido) { Set-Content $idioma $elegido }
}
