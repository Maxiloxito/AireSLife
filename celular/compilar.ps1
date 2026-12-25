# Compila la app de Android. Necesita Android Studio con el SDK de Android 16 (API 36).
#   compilar.ps1             deja aire.apk en %USERPROFILE%\aire-celular
#   compilar.ps1 -Publicar   la firma con tu propia llave, para repartirla. La primera vez la crea
#   compilar.ps1 -Prueba     arma otra app, «Aire de prueba», que solo habla con el motor simulado de motor/probar.py
param([switch]$Prueba, [switch]$Publicar, $salida = "$HOME\aire-celular")
$ErrorActionPreference = 'Stop'
$sdk = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { "$env:LOCALAPPDATA\Android\Sdk" }
$jdk = if ($env:JAVA_HOME) { $env:JAVA_HOME } else { "$env:ProgramFiles\Android\Android Studio\jbr" }
$android = "$sdk\platforms\android-36\android.jar"
$partes = Get-ChildItem "$sdk\build-tools" -ErrorAction SilentlyContinue | Where-Object Name -Match '^[\d.]+$' | Sort-Object { [version]$_.Name } | Select-Object -Last 1 -ExpandProperty FullName
if (-not (Test-Path "$jdk\bin\javac.exe")) { throw 'Falta Android Studio: https://developer.android.com/studio' }
if (-not $partes -or -not (Test-Path $android)) { throw 'Falta el SDK de Android 16 (API 36). En Android Studio: Tools > SDK Manager.' }

function Correr {
    $programa, $resto = $args
    & $programa @resto
    if ($LASTEXITCODE) { throw "No se pudo compilar la app: falló $(Split-Path $programa -Leaf)." }
}
function Cambiar($archivo, $de, $a) { [IO.File]::WriteAllText($archivo, [IO.File]::ReadAllText($archivo).Replace($de, $a)) }

$obra = "$env:TEMP\aire-celular"
Remove-Item $obra -Recurse -Force -ErrorAction SilentlyContinue
New-Item $salida, "$obra\clases" -ItemType Directory -Force | Out-Null
Copy-Item "$PSScriptRoot\res", "$PSScriptRoot\AndroidManifest.xml" $obra -Recurse
Copy-Item "$PSScriptRoot\..\motor\textos\es.xml" "$obra\res\values-es\motor.xml" # lo que dice el celular cuando hace la parte del motor
Copy-Item "$PSScriptRoot\..\motor\textos\en.xml" "$obra\res\values\motor.xml"
if ($Prueba) { # otro nombre, para que pueda estar instalada junto a la de verdad, y las puertas del motor y del aire simulados
    Cambiar "$obra\AndroidManifest.xml" 'maxiloxito.aire"' 'maxiloxito.aire.prueba"'
    Cambiar "$obra\res\values\textos.xml" '>Aire<' '>Aire de prueba<'
    Cambiar "$obra\res\values-es\textos.xml" '>Aire<' '>Aire de prueba<'
    Cambiar "$obra\res\values\valores.xml" '>8767<' '>8768<'
    Cambiar "$obra\res\values\valores.xml" '>6668<' '>6669<'
}

Correr "$partes\aapt2.exe" compile --dir "$obra\res" -o "$obra\res.zip"
Correr "$partes\aapt2.exe" link -I $android --manifest "$obra\AndroidManifest.xml" --java $obra --custom-package aire -o "$obra\aire.apk" "$obra\res.zip"
$codigo = (Get-ChildItem "$PSScriptRoot\src", "$PSScriptRoot\pruebas", "$obra\aire" -Recurse -Filter *.java).FullName
Correr "$jdk\bin\javac.exe" -encoding UTF-8 -source 8 -target 8 '-Xlint:-options' -bootclasspath "$android;$partes\core-lambda-stubs.jar" -d "$obra\clases" $codigo
Correr "$jdk\bin\java.exe" -cp "$obra\clases;$android" aire.Pruebas
Remove-Item "$obra\clases\aire\Pruebas*.class"
Correr "$jdk\bin\java.exe" -cp "$partes\lib\d8.jar" com.android.tools.r8.D8 --release --min-api 26 --lib $android --output $obra (Get-ChildItem "$obra\clases" -Recurse -Filter *.class).FullName
Correr "$jdk\bin\jar.exe" uMf "$obra\aire.apk" -C $obra classes.dex
Correr "$partes\zipalign.exe" -f 4 "$obra\aire.apk" "$obra\alineada.apk"

# Un celular solo actualiza una app si viene firmada con la misma llave. Para uso propio basta la de desarrollo, que Android Studio crea en cada PC.
$llave = if ($Publicar) { "$HOME\aire-llave\aire.p12" } else { "$HOME\.android\debug.keystore" }
$clave = @(if (-not $Publicar) { '--ks-pass', 'pass:android' }) # la de tu llave la preguntan keytool y apksigner: este programa no la ve
if (-not (Test-Path $llave)) {
    New-Item (Split-Path $llave) -ItemType Directory -Force | Out-Null
    if ($Publicar) {
        'Voy a crear tu llave. Elige una contraseña de 6 letras o más y escríbela dos veces: no se ve mientras la escribes.'
        Correr "$jdk\bin\keytool.exe" -genkeypair -storetype PKCS12 -keystore $llave -alias aire -keyalg RSA -keysize 4096 -validity 10950 -dname 'CN=Aire'
        if (-not (Test-Path $llave)) { throw 'No se creó la llave: la contraseña es muy corta, o no la escribiste igual las dos veces.' } # keytool no lo cuenta como falla
        "Guarda una copia de $llave y su contraseña fuera de este PC. Sin ellas, para poner una versión nueva habría que desinstalar la app."
    } else {
        Correr "$jdk\bin\keytool.exe" -genkeypair -keystore $llave -storepass android -keypass android -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10950 -dname 'CN=Android Debug,O=Android,C=US'
    }
}
if ($Publicar) { 'Escribe la contraseña de tu llave, para firmar la app.' }
$apk = "$salida\$(if ($Prueba) { 'aire-prueba' } else { 'aire' }).apk"
Correr "$jdk\bin\java.exe" -jar "$partes\lib\apksigner.jar" sign --ks $llave @clave --v4-signing-enabled false --out $apk "$obra\alineada.apk"
"Listo: $apk, firmada con $(if ($Publicar) { 'tu llave' } else { 'la llave de desarrollo de este PC' })"
