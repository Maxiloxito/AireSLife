package aire;

import android.content.SharedPreferences;
import android.os.Build;
import android.os.SystemClock;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Proxy;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.Locale;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.json.JSONTokener;

/**
 * Habla con el motor del PC. Todo va cifrado, por el Wi-Fi de la casa, y solo con el PC que la persona vinculó. Sus métodos
 * esperan la respuesta: no se llaman en el hilo de la pantalla.
 */
final class Pc {
    /** El motor contestó que no, y por qué. */
    static final class Rechazo extends Exception {
        final int codigo;
        Rechazo(int codigo, String texto) { super(texto); this.codigo = codigo; }
    }

    /** No hubo cómo conectarse, así que el pedido ni siquiera salió. */
    static final class NoEsta extends IOException {
        NoEsta(IOException motivo) { super(motivo); }
    }

    /** Un PC de la red. Se reconoce por la huella de su certificado: en una casa no hay nombres que una autoridad pueda certificar. */
    private static final class Equipo implements X509TrustManager {
        final String direccion, llave;
        final SSLSocketFactory cifrado;
        byte[] huella;

        Equipo(String direccion, byte[] huella, String llave) throws IOException {
            this.direccion = direccion;
            this.huella = huella;
            this.llave = llave;
            try {
                SSLContext tls = SSLContext.getInstance("TLS");
                tls.init(null, new TrustManager[] {this}, null);
                cifrado = tls.getSocketFactory();
            } catch (GeneralSecurityException e) { throw new IOException(e); }
        }

        @Override public void checkServerTrusted(X509Certificate[] cadena, String tipo) throws CertificateException {
            byte[] vista = sha256(cadena[0].getEncoded());
            if (huella == null) huella = vista; // recién se conocen: de aquí sale el número que compara la persona
            else if (!MessageDigest.isEqual(huella, vista)) throw new CertificateException("No es el PC vinculado.");
        }

        @Override public void checkClientTrusted(X509Certificate[] cadena, String tipo) throws CertificateException { throw new CertificateException(); }
        @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
    }

    private final Red red;
    private final SharedPreferences guardado;
    private final int puerto;
    private volatile Equipo pc;
    volatile String idioma = "es", copia = ""; // en qué idioma contesta, y qué lista de horarios tiene guardada este celular

    Pc(Red red, SharedPreferences guardado, int puerto) {
        this.red = red;
        this.guardado = guardado;
        this.puerto = puerto;
        if (guardado.contains("llave")) {
            try { pc = new Equipo(guardado.getString("direccion", ""), bytes(guardado.getString("huella", "")), guardado.getString("llave", "")); }
            catch (IOException e) { throw new IllegalStateException(e); } // un Android sin TLS
        }
    }

    boolean vinculado() { return pc != null; }

    private void guardar(Equipo nuevo) {
        pc = nuevo;
        guardado.edit().putString("direccion", nuevo.direccion).putString("huella", hex(nuevo.huella)).putString("llave", nuevo.llave).apply();
    }

    void olvidar() { pc = null; }

    /** Pide algo al PC vinculado, y espera hasta `plazo` milisegundos para dar con él. Una lista llega dentro de «lista». */
    JSONObject pedir(String ruta, JSONObject cuerpo, int plazo) throws IOException, Rechazo {
        Equipo este = pc;
        if (este == null) throw new IOException("No hay un PC vinculado.");
        return pedir(este, ruta, cuerpo, plazo);
    }

    /** Si el router le cambió la dirección, lo encuentra recorriendo la red. */
    boolean buscar() throws IOException {
        Equipo antes = pc;
        if (antes != null) for (String direccion : red.buscar(puerto)) {
            Equipo ahora = new Equipo(direccion, antes.huella, antes.llave);
            try { pedir(ahora, "/estado", null, 2000); }
            catch (IOException e) { continue; } // contestó alguien, pero no es el PC vinculado
            catch (Rechazo e) { } // es él, y ya no conoce a este celular
            guardar(ahora);
            return true;
        }
        return false;
    }

    /**
     * Busca un PC que esté aceptando celulares y muestra el número para que la persona lo compare. Tiene que aceptar en los dos
     * lados: así no entra un celular ajeno, ni otro equipo de la red se hace pasar por el PC.
     * Devuelve si quedó vinculado. Si encontró un PC y no se pudo, dice por qué.
     */
    boolean vincular(Consumer<String> mostrar, BooleanSupplier esElMismo) throws IOException, Rechazo, InterruptedException {
        Rechazo motivo = null;
        for (String direccion : red.buscar(puerto)) {
            Equipo nuevo = new Equipo(direccion, null, null);
            try {
                JSONObject r = pedir(nuevo, "/vincular", json("nombre", Textos.mayuscula(Build.MANUFACTURER) + " " + Build.MODEL), 2000);
                JSONObject yo = json("id", r.optString("id"));
                byte[] mio = new byte[16];
                new SecureRandom().nextBytes(mio); // recién ahora: el PC ya se comprometió con su parte y no la puede acomodar
                byte[] suyo = bytes(pedir(nuevo, "/comparar", json("id", yo.opt("id"), "azar", hex(mio)), 2000).optString("azar"));
                if (!hex(sha256(suyo)).equals(r.optString("sello"))) throw new Rechazo(400, null); // no es tu PC
                mostrar.accept(numero(nuevo.huella, suyo, mio));
                String llave = "null";
                long contesto = SystemClock.elapsedRealtime();
                while (llave.equals("null") || !esElMismo.getAsBoolean()) {
                    if (llave.equals("null")) try {
                        llave = pedir(nuevo, "/esperar", yo, 2000).optString("llave", "null");
                        contesto = SystemClock.elapsedRealtime();
                    } catch (IOException e) { // un tropiezo del Wi-Fi no cambia el número. El PC también espera un rato antes de olvidar a este celular
                        if (SystemClock.elapsedRealtime() - contesto > 8000) throw e;
                    }
                    Thread.sleep(400);
                }
                guardar(new Equipo(direccion, nuevo.huella, llave));
                return true;
            } catch (NoEsta | IllegalArgumentException e) { // se fue, o no era un motor
            } catch (Rechazo e) { motivo = e; }
        }
        if (motivo != null) throw motivo;
        return false;
    }

    /** El mismo cálculo de celulares.py. Si alguien se metió entre los dos, cada lado vio otra huella y no da igual. */
    static String numero(byte[] huella, byte[] azarPc, byte[] azarCelular) {
        ByteBuffer todo = ByteBuffer.allocate(huella.length + azarPc.length + azarCelular.length).put(huella).put(azarPc).put(azarCelular);
        long n = Long.remainderUnsigned(ByteBuffer.wrap(sha256(todo.array())).getLong(), 1_000_000);
        return String.format(Locale.ROOT, "%03d %03d", n / 1000, n % 1000);
    }

    private JSONObject pedir(Equipo a, String ruta, JSONObject cuerpo, int plazo) throws IOException, Rechazo {
        HttpsURLConnection c = (HttpsURLConnection) red.actual().openConnection(new URL("https", a.direccion, puerto, ruta), Proxy.NO_PROXY);
        c.setSSLSocketFactory(a.cifrado);
        c.setHostnameVerifier((nombre, sesion) -> true); // quien lo identifica es la huella; su dirección puede cambiar
        c.setConnectTimeout(plazo);
        c.setReadTimeout(ruta.equals("/orden") ? 15_000 : 4000); // una orden espera a que el aire la confirme
        if (a.llave != null) c.setRequestProperty("Authorization", "Bearer " + a.llave);
        c.setRequestProperty("Accept-Language", idioma);
        c.setRequestProperty("Copia", copia);
        byte[] datos = cuerpo == null ? null : cuerpo.toString().getBytes(StandardCharsets.UTF_8);
        if (datos != null) {
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json");
            c.setFixedLengthStreamingMode(datos.length); // sin esto, Android puede repetir por su cuenta un pedido que ya llegó
        }
        try { c.connect(); }
        catch (IOException e) {
            red.olvidar();
            throw new NoEsta(e);
        }
        if (datos != null) try (OutputStream s = c.getOutputStream()) { s.write(datos); }
        int codigo = c.getResponseCode();
        ByteArrayOutputStream todo = new ByteArrayOutputStream();
        try (InputStream e = codigo == 200 ? c.getInputStream() : c.getErrorStream()) {
            byte[] parte = new byte[8192];
            for (int n; e != null && todo.size() < 1_000_000 && (n = e.read(parte)) > 0; ) todo.write(parte, 0, n);
        }
        try {
            Object r = new JSONTokener(todo.toString("UTF-8").replace(" °C", "°")).nextValue(); // en la pantalla los grados van sin la C
            if (codigo != 200) throw new Rechazo(codigo, ((JSONObject) r).getString("error"));
            return r instanceof JSONArray ? json("lista", r) : (JSONObject) r;
        } catch (JSONException | ClassCastException e) { throw new IOException(e); }
    }

    static JSONObject json(Object... pares) { return con(new JSONObject(), pares); }

    /** Le agrega esos nombres y valores. */
    static JSONObject con(JSONObject a, Object... pares) {
        try { for (int i = 0; i < pares.length; i += 2) a.put((String) pares[i], pares[i + 1]); }
        catch (JSONException e) { throw new IllegalArgumentException(e); }
        return a;
    }

    private static byte[] sha256(byte[] datos) {
        try { return MessageDigest.getInstance("SHA-256").digest(datos); }
        catch (GeneralSecurityException e) { throw new IllegalStateException(e); }
    }

    static String hex(byte[] datos) {
        StringBuilder t = new StringBuilder();
        for (byte b : datos) t.append(String.format(Locale.ROOT, "%02x", b));
        return t.toString();
    }

    static byte[] bytes(String hex) {
        byte[] r = new byte[hex.length() / 2];
        for (int i = 0; i < r.length; i++) r[i] = (byte) Integer.parseInt(hex.substring(2 * i, 2 * i + 2), 16);
        return r;
    }
}
