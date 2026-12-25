package aire;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.SystemClock;
import java.io.IOException;
import java.net.Socket;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import static aire.Pc.con;
import static aire.Pc.json;

/**
 * Hace lo que pide la pantalla y cumple los horarios. Si el PC está, manda él: así un solo lugar da las órdenes y las anota.
 * Si no está, este celular le habla directo al aire y hace lo mismo que motor.py, con los mismos plazos.
 * Sus métodos esperan la respuesta: no se llaman en el hilo de la pantalla.
 */
final class Motor {
    private static final int PREVIA = 10 * 60, PACIENCIA = 5 * 60, LIMITE = 2 * 3600, LIMITE_ENCENDER = 10 * 60; // en segundos
    private static final int RECIEN = 12; // segundos que se le dan al PC para tomar un horario
    private static final int DIA = 86400, GUARDADAS = 100; // cuántas líneas del historial
    private static final String[][] DATOS = {{"encendido", "1"}, {"ambiente", "2"}, {"deseada", "5"}, {"modo", "7"}, {"ventilador", "9"}, {"dormir", "12"}, {"falla", "15"}};

    private static Motor unico;

    /** Uno solo para la pantalla y para las alarmas: así no se pisan. */
    static synchronized Motor de(Context c) {
        if (unico == null) unico = new Motor(c.getApplicationContext());
        return unico;
    }

    private final Context contexto;
    private final SharedPreferences guardado;
    private final Red red;
    private final Pc pc;
    private final Object conversacion = new Object(); // una a la vez con el aire
    private final List<JSONObject> historial; // lo que hizo este celular; lo de los horarios sale de aquí cuando el PC lo recibe
    private Tuya tuya;
    private volatile boolean directo, pcEsta, alFrente; // directo: ahora las órdenes van del celular al aire
    private volatile boolean conexionAlDia; // si ya le pidió al PC cómo hablarle al aire
    private volatile long mirarPc, buscarPc, buscarAire; // cuándo, en el reloj del celular desde que se encendió
    private long leido;

    private Motor(Context c) {
        contexto = c;
        guardado = c.getSharedPreferences("motor", Context.MODE_PRIVATE);
        red = new Red(c);
        pc = new Pc(red, guardado, c.getResources().getInteger(R.integer.puerto));
        historial = lista("historial");
        pc.copia = guardado.getString("copia", "");
    }

    boolean vinculado() { return pc.vinculado(); }

    /** Si ya puede usar el aire sin el PC. */
    boolean conoceElAire() { return guardado.contains("aire"); }

    boolean hayHorarios() { return !horarios().isEmpty() || !lista("cambios").isEmpty(); }

    boolean vincular(Consumer<String> mostrar, BooleanSupplier esElMismo) throws IOException, Pc.Rechazo, InterruptedException {
        pc.idioma = contexto.getString(R.string.idioma);
        if (!pc.vincular(mostrar, esElMismo)) return false;
        synchronized (this) { // lo guardado era de otro PC, y los avisos de antes ya se vieron en este
            historial.clear();
            guardado.edit().remove("aire").remove("lista").remove("copia").remove("cambios").remove("historial").remove("historial_pc").putLong("notificado", ahora()).commit();
        }
        pc.copia = "";
        abrir();
        return true;
    }

    /** Lo quitaron en el PC: no se queda con nada, y menos con la clave del aire. */
    void olvidar() {
        pc.olvidar();
        synchronized (this) {
            historial.clear();
            guardado.edit().clear().commit();
        }
        armar();
        soltar();
    }

    /** La persona abrió la app. */
    void abrir() {
        alFrente = true;
        conexionAlDia = false;
        mirarPc = 0;
        buscarPc = SystemClock.elapsedRealtime() + 5000;
        anotarPendientes(); // si algo borró las alarmas, como forzar la detención de la app, aquí se retoma
        armar();
    }

    void cerrar() {
        alFrente = false;
        soltar();
    }

    /** Suelta la conexión con el aire, que acepta pocas a la vez. */
    private void soltar() {
        synchronized (conversacion) {
            if (tuya != null) try { tuya.close(); } catch (IOException e) { }
            tuya = null;
        }
    }

    // --- lo que pide la pantalla, con las mismas palabras que entiende el PC ---

    JSONObject pedir(String ruta, JSONObject cuerpo) throws IOException, Pc.Rechazo {
        switch (ruta) {
            case "/estado": return estado();
            case "/orden":
                if (!directo) try { return pc.pedir(ruta, cuerpo, 1500); }
                catch (Red.SinWifi e) { throw e; }
                catch (IOException e) { if (!conoceElAire()) throw e; } // si el PC alcanzó a recibirla, repetirla no cambia nada
                return ordenarYAnotar(cuerpo.optJSONObject("cambios"));
            default: // un cambio en los horarios
                mirarPc = 0; // que la próxima lectura ya lo traiga
                if (pcEsta) try { return pc.pedir(ruta, cuerpo, 1500); }
                catch (Pc.NoEsta e) { pcEsta = false; }
                if (leer() == null) throw new Pc.NoEsta(null); // sin ver a ninguno puede estar fuera de la casa, y el PC cumpliría lo de antes
                cambiarHorario(ruta, cuerpo);
                armar();
                return json();
        }
    }

    /** La persona cerró un aviso del PC, y con él los de antes: que allá tampoco salgan de nuevo. */
    void cerrarAviso(int id) {
        try { pc.pedir("/visto", json("id", id), 1500); }
        catch (IOException | Pc.Rechazo e) { } // se fue recién, o es un motor de antes: allá se cierra aparte
    }

    private JSONObject estado() throws IOException, Pc.Rechazo {
        long reloj = SystemClock.elapsedRealtime();
        JSONObject delPc = reloj < mirarPc ? null : conPc(700);
        if (aCargo(delPc)) return delPc;
        JSONObject aire = leer();
        if (delPc == null && (aire == null || reloj > buscarPc)) { // quizás el router le cambió la dirección al PC
            if (aire != null) buscarPc = Long.MAX_VALUE; // con el aire a la vista basta con buscarlo una vez
            if (pc.buscar()) delPc = conPc(2000);
            if (aCargo(delPc)) return delPc;
        }
        if (aire == null && delPc == null && buscarAire()) aire = leer(); // si el PC está, ya lo busca él
        if (aire == null) {
            mirarPc = 0;
            if (delPc != null) return delPc; // el PC está, y tampoco le contesta el aire
            throw new Pc.NoEsta(null);
        }
        directo = true;
        guardado.edit().putBoolean("pc_a_cargo", false).apply();
        if (reloj >= mirarPc) mirarPc = reloj + 12_000; // cada cuánto mira si volvió
        notificar(null);
        return resumen(aire);
    }

    /** Si con esa respuesta le toca al PC: habla con el aire, o todavía no tiene uno. */
    private boolean aCargo(JSONObject delPc) {
        if (delPc == null || delPc.optBoolean("conectado") && !delPc.optBoolean("responde")) return false;
        directo = false;
        guardado.edit().putBoolean("pc_a_cargo", true).apply();
        soltar();
        if (alFrente) notificar(delPc);
        return true;
    }

    /** Lo que dice el PC, o null si no contesta. De paso le cuenta lo que se hizo sin él, y guarda lo que hará falta cuando no esté. */
    private JSONObject conPc(int plazo) throws Red.SinWifi, Pc.Rechazo {
        try {
            pc.idioma = contexto.getString(R.string.idioma);
            JSONObject e = pc.pedir("/estado", null, plazo);
            if (contarle()) e = pc.pedir("/estado", null, plazo);
            if (!e.optString("copia").equals(pc.copia)) {
                synchronized (this) {
                    if (!guardado.edit().putString("lista", e.optJSONArray("automatizaciones").toString()).putString("copia", e.optString("copia")).commit()) throw new IOException();
                }
                pc.copia = e.optString("copia");
                armar();
                e = pc.pedir("/estado", null, plazo); // va en cada pedido: con este, el PC ya sabe que el celular la tiene
            }
            if (!conexionAlDia && e.optBoolean("conectado")) try {
                String aire = pc.pedir("/aire", null, plazo).toString();
                conexionAlDia = true;
                if (!aire.equals(guardado.getString("aire", ""))) {
                    guardado.edit().putString("aire", aire).commit();
                    soltar();
                }
            } catch (Pc.Rechazo viejo) { conexionAlDia = true; } // un motor de antes, que no sabe entregarla
            pcEsta = true;
            estoyEnCasa();
            return e;
        } catch (Red.SinWifi e) { throw e; }
        catch (IOException e) {
            pcEsta = false;
            return null;
        }
    }

    /** Le manda al PC lo que se cambió y lo que se cumplió sin él. Devuelve si había algo. */
    private boolean contarle() throws IOException {
        List<JSONObject> cambios, hechos = new ArrayList<>();
        synchronized (this) {
            cambios = lista("cambios");
            for (JSONObject f : historial) if (f.optString("tipo").equals("horario") && !f.optBoolean("pendiente") && !f.optString("texto").startsWith("cancelado")) hechos.add(f);
        }
        if (cambios.isEmpty() && hechos.isEmpty()) return false;
        try { pc.pedir("/sincronizar", json("horarios", new JSONArray(cambios), "historial", new JSONArray(hechos)), 2000); }
        catch (Pc.Rechazo e) { } // no lo entendió, ni lo va a entender: sigue con la lista del PC
        synchronized (this) {
            List<JSONObject> quedan = lista("cambios");
            for (JSONObject c : cambios) quedan.removeIf(q -> q.optInt("id") == c.optInt("id") && q.optLong("desde") == c.optLong("desde"));
            historial.removeAll(hechos);
            guardar("cambios", quedan);
            guardar("historial", historial);
        }
        guardarHistorialDelPc();
        return true;
    }

    private JSONArray guardarHistorialDelPc() throws IOException {
        try {
            JSONArray filas = pc.pedir("/historial", null, 2000).optJSONArray("lista");
            guardado.edit().putString("historial_pc", filas.toString()).apply();
            return filas;
        } catch (Pc.Rechazo e) { throw new IOException(e); }
    }

    /** El del PC. Si no está, lo último que se supo de él y lo que ha hecho este celular. */
    JSONArray historial() {
        if (pcEsta) try { return guardarHistorialDelPc(); } catch (IOException e) { }
        List<JSONObject> filas = lista("historial_pc");
        synchronized (this) { for (JSONObject f : historial) filas.add(json("momento", f.opt("momento"), "tipo", f.opt("tipo"), "texto", frase(f))); }
        Collections.sort(filas, (a, b) -> Long.compare(b.optLong("momento"), a.optLong("momento")));
        return new JSONArray(filas);
    }

    // --- hablar con el aire ---

    /** Lo que el aire informa ahora, o null si no contesta. */
    private JSONObject leer() {
        if (!conoceElAire()) return null;
        synchronized (conversacion) {
            for (boolean abierta = tuya != null; ; abierta = false) try {
                if (tuya == null) tuya = conectar(new JSONObject(guardado.getString("aire", "")));
                JSONObject datos = new JSONObject(tuya.leer()).getJSONObject("dps"), estado = json();
                for (String[] d : DATOS) estado.put(d[0], datos.get(d[1]));
                leido = ahora();
                if (estado.optInt("falla") != 0) avisar("falla:" + estado.opt("falla"), "aviso_falla", null);
                estoyEnCasa();
                return estado;
            } catch (IOException | JSONException e) {
                soltar();
                if (!abierta) return null; // el aire corta las conexiones que no se usan, y se nota recién al hablarle: ahí vale probar con otra
            }
        }
    }

    private Tuya conectar(JSONObject datos) throws IOException {
        Socket s = red.conectar(datos.optString("ip"), contexto.getResources().getInteger(R.integer.puerto_aire), 1500);
        try {
            s.setSoTimeout(4000);
            s.setTcpNoDelay(true);
            return new Tuya(s, datos.optString("clave"));
        } catch (IOException e) {
            s.close();
            throw e;
        }
    }

    /** Si el router le cambió la dirección, lo encuentra: es el que entiende su clave. A lo más una vez por minuto. */
    private boolean buscarAire() {
        if (!conoceElAire() || SystemClock.elapsedRealtime() < buscarAire) return false;
        buscarAire = SystemClock.elapsedRealtime() + 60_000;
        try {
            for (String direccion : red.buscar(contexto.getResources().getInteger(R.integer.puerto_aire))) try {
                JSONObject datos = con(new JSONObject(guardado.getString("aire", "")), "ip", direccion);
                conectar(datos).close();
                guardado.edit().putString("aire", datos.toString()).commit();
                return true;
            } catch (IOException | JSONException e) { } // es otro equipo de Tuya
        } catch (Red.SinWifi e) { }
        return false;
    }

    /** Da la orden y espera a que el aire muestre el cambio. Devuelve lo último que informó, o null si no contesta. Es Aire.ordenar(). */
    private JSONObject ordenar(JSONObject cambios) {
        synchronized (conversacion) {
            leer(); // rehace la conexión si estaba cortada, para que la orden no se pierda
            long inicio = SystemClock.elapsedRealtime();
            JSONObject datos = json();
            for (String[] d : DATOS) if (cambios.has(d[0])) con(datos, d[1], cambios.opt(d[0]));
            for (int enviadas = 0; ; ) {
                long van = SystemClock.elapsedRealtime() - inicio;
                if (van >= enviadas * 2000) try { // alguna se pierde en el camino
                    enviadas++;
                    if (tuya != null) tuya.ordenar(datos.toString());
                } catch (IOException e) { soltar(); }
                JSONObject estado = leer();
                if (cumple(estado, cambios) || SystemClock.elapsedRealtime() - inicio > 6000) return estado;
                SystemClock.sleep(300);
            }
        }
    }

    private static boolean cumple(JSONObject estado, JSONObject cambios) {
        if (estado == null) return false;
        for (String[] d : DATOS) if (cambios.has(d[0]) && !cambios.opt(d[0]).equals(estado.opt(d[0]))) return false;
        return true;
    }

    private JSONObject ordenarYAnotar(JSONObject cambios) {
        boolean cumplida = cumple(ordenar(cambios), cambios);
        String clave = cumplida ? "orden_si" : "orden_no";
        anotar("orden", clave, cambios, json());
        return json("cumplida", cumplida, "texto", Textos.decir(contexto, clave, cambios, json()));
    }

    // --- los horarios que tiene guardados ---

    private static long ahora() { return System.currentTimeMillis() / 1000; }

    private List<JSONObject> lista(String nombre) {
        List<JSONObject> todo = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(guardado.getString(nombre, "[]"));
            for (int i = 0; i < a.length(); i++) todo.add(a.getJSONObject(i));
        } catch (JSONException e) { throw new IllegalStateException(e); }
        return todo;
    }

    private void guardar(String nombre, List<JSONObject> todo) { guardado.edit().putString(nombre, new JSONArray(todo).toString()).commit(); }

    /** Los del PC, con los cambios que se hicieron aquí sin él. */
    private synchronized List<JSONObject> horarios() {
        Map<Integer, JSONObject> todos = new LinkedHashMap<>();
        for (JSONObject h : lista("lista")) todos.put(h.optInt("id"), h);
        for (JSONObject h : lista("cambios")) {
            if (h.optBoolean("borrada")) todos.remove(h.optInt("id"));
            else todos.put(h.optInt("id"), h);
        }
        return new ArrayList<>(todos.values());
    }

    private static Horario horario(JSONObject h) {
        JSONObject cambios = h.optJSONObject("cambios");
        return new Horario(h.optString("hora"), h.optString("dias"), h.isNull("fecha") ? null : h.optString("fecha"), cambios.has("encendido") ? cambios.optBoolean("encendido") : null);
    }

    private synchronized void cambiarHorario(String ruta, JSONObject c) {
        if (ruta.equals("/borrar")) {
            anotarCambio(json("id", c.opt("id"), "desde", ahora(), "borrada", true), "cancelado_borrado");
            return;
        }
        JSONObject h = c;
        boolean pausar = ruta.equals("/activar") && !c.optBoolean("activa"), nueva = c.isNull("id");
        if (ruta.equals("/activar")) {
            h = null;
            for (JSONObject otro : horarios()) if (otro.optInt("id") == c.optInt("id")) h = otro;
            if (h == null) return; // era de una sola vez y se cumplió recién
        }
        String hora = h.optString("hora"), dias = h.optString("dias");
        Object fecha = !dias.isEmpty() ? JSONObject.NULL : pausar ? h.opt("fecha")
                : Horario.local(new Horario(hora, "0123456", null, null).proxima(ahora())).toLocalDate().toString(); // la próxima vez que llegue esa hora
        JSONObject queda = json("id", nueva ? -1 - new Random().nextInt(2_000_000_000) : c.opt("id"), // negativo: no choca con los que cree el PC
                "cambios", h.opt("cambios"), "hora", hora, "dias", dias, "fecha", fecha, "desde", ahora(), "activa", !pausar);
        anotarCambio(nueva ? con(queda, "nueva", true) : queda, pausar ? "cancelado_pausa" : "cancelado_cambio");
    }

    /** Lo deja para contárselo al PC cuando vuelva. Si estaba pendiente de cumplirse, ya no. */
    private synchronized void anotarCambio(JSONObject h, String cancelado) {
        List<JSONObject> cambios = lista("cambios");
        boolean nueva = false; // el PC todavía no sabe que existe
        for (JSONObject otro : cambios) if (otro.optInt("id") == h.optInt("id")) nueva = otro.optBoolean("nueva");
        cambios.removeIf(otro -> otro.optInt("id") == h.optInt("id"));
        if (nueva) con(h, "nueva", true);
        if (!nueva || !h.optBoolean("borrada")) cambios.add(h);
        guardar("cambios", cambios);
        for (JSONObject f : historial) if (f.optBoolean("pendiente") && f.optInt("automatizacion") == h.optInt("id")) con(f, "pendiente", false, "texto", cancelado);
        guardar("historial", historial);
    }

    /** Lo mismo que contesta el PC en /estado. Lleva «celular» porque aquí manda él. */
    private synchronized JSONObject resumen(JSONObject aire) {
        long ahora = ahora();
        List<JSONObject> horarios = horarios(), avisos = new ArrayList<>();
        List<Horario> activos = new ArrayList<>();
        for (JSONObject h : horarios) {
            boolean activa = h.optBoolean("activa"), enCurso = false;
            Long proxima = activa ? horario(h).proxima(ahora) : null;
            if (activa) activos.add(horario(h));
            for (JSONObject f : historial) enCurso |= f.optBoolean("pendiente") && f.optInt("automatizacion") == h.optInt("id");
            con(h, "proxima", proxima == null ? JSONObject.NULL : proxima, "en_curso", activa && (enCurso || proxima == null),
                    "que", Textos.enPalabras(contexto, h.optJSONObject("cambios"), false), "cuando", proxima == null ? JSONObject.NULL : Textos.cuando(contexto, proxima, ahora));
        }
        Collections.sort(horarios, (a, b) -> a.optBoolean("activa") != b.optBoolean("activa") ? a.optBoolean("activa") ? -1 : 1
                : a.optLong("proxima") != b.optLong("proxima") ? Long.compare(a.optLong("proxima"), b.optLong("proxima")) : a.optString("hora").compareTo(b.optString("hora")));
        for (JSONObject f : historial) if (f.optString("tipo").equals("aviso") && f.optLong("momento") > ahora - DIA) avisos.add(json("momento", f.opt("momento"), "texto", frase(f)));
        String[] consejo = Horario.consejo(activos, ahora);
        return json("ahora", ahora, "conectado", true, "responde", true, "leido", leido, "aire", aire, "automatizaciones", new JSONArray(horarios), "avisos", new JSONArray(avisos), "celular", true,
                "consejo", consejo == null ? JSONObject.NULL : Textos.decir(contexto, consejo[0], null, json("hora", consejo[1], "veces", consejo[1])));
    }

    // --- cumplirlos ---

    /** Deja pendiente cada horario al que le llegó la hora. */
    private synchronized void anotarPendientes() {
        long ahora = ahora(), desde = revisado(ahora);
        for (JSONObject h : horarios()) if (h.optBoolean("activa")) {
            for (long t : horario(h).ocurrencias(h.isNull("fecha") ? Math.max(h.optLong("desde"), desde) : h.optLong("desde"), ahora)) {
                boolean esta = false;
                for (JSONObject f : historial) esta |= f.optInt("automatizacion") == h.optInt("id") && f.optLong("momento") == t;
                if (!esta) historial.add(json("momento", t, "tipo", "horario", "automatizacion", h.opt("id"), "cambios", h.opt("cambios"), "texto", "en_curso", "datos", json(), "intentos", 0, "pendiente", true));
            }
        }
        guardar("historial", historial);
        guardado.edit().putLong("revisado", ahora).commit();
    }

    /** Hasta cuándo ya se anotó lo que tocaba. */
    private long revisado(long ahora) { return Math.min(ahora, Math.max(guardado.getLong("revisado", ahora), ahora - 7 * DIA)); }

    /** Lo que hace cuando suena su alarma. Insiste por un minuto; si algo queda pendiente, deja puesta otra para seguir. */
    void despertar() {
        long inicio = SystemClock.elapsedRealtime();
        JSONObject delPc = null;
        if (!alFrente) conexionAlDia = false;
        anotarPendientes();
        armar(); // si algo corta esto a la mitad, la próxima alarma ya está puesta
        for (boolean primera = true, listo = false; !listo; primera = false) {
            if (!primera) {
                if (SystemClock.elapsedRealtime() - inicio > (enCasa() ? 60_000 : 20_000)) break;
                SystemClock.sleep(5000);
                anotarPendientes();
            }
            try {
                delPc = conPc(2000);
                if (delPc == null && primera && pc.buscar()) delPc = conPc(2000);
            } catch (IOException e) { delPc = null; }
            catch (Pc.Rechazo e) {
                delPc = null;
                if (e.codigo == 403) { // lo quitaron en el PC
                    olvidar();
                    return;
                }
            }
            listo = aCargo(delPc) ? delegar(delPc) : cumplir();
        }
        if (!pcEsta) avisarAntes();
        notificar(delPc);
        armar();
        if (!alFrente) soltar();
    }

    private synchronized List<JSONObject> pendientes() {
        List<JSONObject> todos = new ArrayList<>();
        for (JSONObject f : historial) if (f.optBoolean("pendiente")) todos.add(f);
        Collections.sort(todos, (a, b) -> Long.compare(a.optLong("momento"), b.optLong("momento"))); // si se juntan varios, el aire queda como diga el último
        return todos;
    }

    /** El PC está a cargo: lo pendiente es asunto suyo. Aquí solo se espera a que termine, para mostrar sus avisos. */
    private boolean delegar(JSONObject delPc) {
        List<JSONObject> pendientes = pendientes(), hechos = new ArrayList<>();
        if (pendientes.isEmpty()) return true;
        JSONArray suyos = delPc.optJSONArray("automatizaciones");
        for (JSONObject p : pendientes) {
            boolean enCurso = ahora() - p.optLong("momento") < RECIEN;
            for (int i = 0; i < suyos.length(); i++) enCurso |= suyos.optJSONObject(i).optInt("id") == p.optInt("automatizacion") && suyos.optJSONObject(i).optBoolean("en_curso");
            if (!enCurso) hechos.add(p);
        }
        olvidarPendientes(hechos);
        if (hechos.size() < pendientes.size()) return false;
        try { guardarHistorialDelPc(); } catch (IOException e) { } // para poder mostrarlo aunque después se apague
        return true;
    }

    private synchronized void olvidarPendientes(List<JSONObject> cuales) {
        historial.removeAll(cuales);
        guardar("historial", historial);
        List<JSONObject> lista = lista("lista"); // los de una sola vez ya pasaron: si no, al rato volverían a quedar pendientes
        for (JSONObject p : cuales) lista.removeIf(h -> !h.isNull("fecha") && h.optInt("id") == p.optInt("automatizacion"));
        guardar("lista", lista);
    }

    /** Intenta lo pendiente, hablándole directo al aire. Es Motor.cumplir(), de motor.py. Devuelve si ya no queda nada por hacer. */
    private boolean cumplir() {
        JSONObject estado = leer();
        if (estado == null && enCasa() && buscarAire()) estado = leer();
        boolean listo = estado != null || !tocaAlgo();
        for (JSONObject p : pendientes()) {
            JSONObject cambios = p.optJSONObject("cambios");
            long momento = p.optLong("momento"), atraso = ahora() - momento;
            int limite = cambios.optBoolean("encendido") ? LIMITE_ENCENDER : LIMITE, intentos = p.optInt("intentos");
            String caso = ":" + p.opt("automatizacion") + ":" + momento;
            if (atraso > limite) {
                if (guardado.getBoolean("pc_a_cargo", false) && (intentos == 0 || !enCasa())) { // lo último que se supo es que lo hacía el PC
                    olvidarPendientes(Collections.singletonList(p));
                    continue;
                }
                String motivo = intentos == 0 ? "celular_apagado" : p.optBoolean("contesto") ? "no_obedecio" : "no_lo_encontro";
                cerrarHorario(p, "no_cumplido", json("motivo", motivo, "intentos", intentos));
                avisar("fracaso" + caso, "aviso_fracaso", cambios, "para", momento, "motivo", motivo, "intentos", intentos, "como", comoEsta(estado));
                continue;
            }
            intentos++;
            boolean yaEstaba = cumple(estado, cambios);
            if (!yaEstaba && estado != null) estado = ordenar(cambios);
            if (cumple(estado, cambios)) {
                String hora = LocalDateTime.now().format(DateTimeFormatter.ofPattern("HH:mm:ss"));
                String clave = intentos > 1 ? "cumplido_tarde" : yaEstaba ? "ya_estaba" : "cumplido";
                cerrarHorario(p, clave, json("hora", hora, "intentos", intentos, "celular", !yaEstaba));
                if (yaAviso("demora" + caso)) avisar("resuelto" + caso, "aviso_resuelto", cambios, "hora", hora);
                continue;
            }
            listo = false;
            synchronized (this) { con(p, "intentos", intentos, "contesto", p.optBoolean("contesto") || estado != null); }
            if (atraso >= PACIENCIA && meToca()) avisar("demora" + caso, "aviso_demora", cambios, "para", momento, "como", comoEsta(estado), "hasta", Horario.hora(momento + limite));
        }
        synchronized (this) { guardar("historial", historial); }
        if (estado != null) guardado.edit().putBoolean("pc_a_cargo", false).apply();
        return listo;
    }

    private synchronized void cerrarHorario(JSONObject p, String clave, JSONObject datos) {
        if (!p.optBoolean("pendiente")) return; // la persona lo borró, pausó o cambió mientras se intentaba
        con(p, "pendiente", false, "texto", clave, "datos", datos, "intentos", datos.opt("intentos"));
        guardar("historial", historial);
        for (JSONObject h : horarios()) if (h.optInt("id") == p.optInt("automatizacion") && !h.isNull("fecha")) anotarCambio(json("id", h.opt("id"), "desde", ahora(), "borrada", true), "cancelado_borrado");
    }

    private static String comoEsta(JSONObject estado) { return estado == null ? "no_responde" : estado.optBoolean("encendido") ? "esta_encendido" : "esta_apagado"; }

    /** Si hay algo dentro de los próximos minutos: por eso sonó la alarma, y hay que ver que el aire conteste. */
    private boolean tocaAlgo() {
        for (JSONObject h : horarios()) if (h.optBoolean("activa")) {
            Long t = horario(h).proxima(ahora());
            if (t != null && t - ahora() <= PREVIA) return true;
        }
        return false;
    }

    /** Avisa a tiempo si no encuentra al aire y dentro de poco le toca algo. */
    private void avisarAntes() {
        if (!meToca() || leer() != null) return;
        for (JSONObject h : horarios()) if (h.optBoolean("activa")) {
            Long t = horario(h).proxima(ahora());
            if (t != null && t - ahora() <= PREVIA) avisar("previa:" + h.opt("id") + ":" + t, "aviso_previo_celular", h.optJSONObject("cambios"), "hora", h.opt("hora"));
        }
    }

    /** Fuera de la casa no se puede saber si el PC sigue encendido. Si la última vez estaba a cargo, no hay de qué avisar. */
    private boolean meToca() { return enCasa() || !guardado.getBoolean("pc_a_cargo", false); }

    private boolean enCasa() {
        try { return red.comienzos().contains(guardado.getString("casa", "")); }
        catch (Red.SinWifi e) { return false; }
    }

    private void estoyEnCasa() throws Red.SinWifi {
        List<String> comienzos = red.comienzos();
        if (!comienzos.isEmpty() && !comienzos.contains(guardado.getString("casa", ""))) guardado.edit().putString("casa", comienzos.get(0)).apply();
    }

    /**
     * Deja puesta la próxima alarma: a la hora, y diez minutos antes para ver que todo esté bien. Cuenta desde la última revisión y no
     * desde ahora: si a un horario le llegó la hora recién y nadie lo ha anotado, su alarma suena de inmediato en vez de perderse.
     */
    synchronized void armar() {
        long ahora = ahora(), desde = revisado(ahora), hora = Long.MAX_VALUE, antes = Long.MAX_VALUE;
        List<JSONObject> todos = horarios();
        for (JSONObject h : todos) if (h.optBoolean("activa")) {
            Long t = horario(h).proxima(Math.max(h.optLong("desde"), desde));
            if (t != null) hora = Math.min(hora, t);
        }
        // Si hay cambios que el PC no sabe, también antes de lo que él todavía cree: si volvió, hay que alcanzar a contarle.
        if (!lista("cambios").isEmpty()) todos.addAll(lista("lista"));
        for (JSONObject h : todos) if (h.optBoolean("activa")) for (long t : horario(h).ocurrencias(desde + PREVIA, ahora + 8 * DIA)) antes = Math.min(antes, t - PREVIA);
        for (JSONObject p : pendientes()) hora = Math.min(hora, ahora + Math.max(60, Math.min(300, (ahora - p.optLong("momento")) / 2)));
        Despertador.poner(contexto, hora, antes);
    }

    // --- anotar y avisar ---

    private synchronized void anotar(String tipo, String clave, JSONObject cambios, JSONObject datos) {
        historial.add(json("momento", ahora(), "tipo", tipo, "texto", clave, "cambios", cambios == null ? JSONObject.NULL : cambios, "datos", datos));
        while (historial.size() > GUARDADAS) historial.remove(0);
        guardar("historial", historial);
    }

    /** Deja un aviso, una sola vez por `caso` en el día. */
    private synchronized void avisar(String caso, String clave, JSONObject cambios, Object... datos) {
        if (!yaAviso(caso)) anotar("aviso", clave, cambios, con(json(datos), "caso", caso));
    }

    private synchronized boolean yaAviso(String caso) {
        for (JSONObject f : historial) if (f.optJSONObject("datos").optString("caso").equals(caso) && f.optLong("momento") > ahora() - DIA) return true;
        return false;
    }

    private String frase(JSONObject fila) { return Textos.decir(contexto, fila.optString("texto"), fila.optJSONObject("cambios"), fila.optJSONObject("datos")); }

    /** Muestra fuera de la app el último aviso nuevo, sea del PC o de este celular. */
    private void notificar(JSONObject delPc) {
        JSONObject ultimo = json("momento", guardado.getLong("notificado", 0));
        JSONArray delPcTodos = delPc == null ? new JSONArray() : delPc.optJSONArray("avisos");
        for (int i = delPcTodos.length() - 1; i >= 0; i--) if (delPcTodos.optJSONObject(i).optLong("momento") > ultimo.optLong("momento")) ultimo = delPcTodos.optJSONObject(i);
        synchronized (this) {
            for (int i = historial.size() - 1; i >= 0; i--) {
                JSONObject f = historial.get(i);
                if (f.optString("tipo").equals("aviso") && f.optLong("momento") > ultimo.optLong("momento")) ultimo = json("momento", f.opt("momento"), "texto", frase(f));
            }
        }
        if (!ultimo.has("texto")) return;
        guardado.edit().putLong("notificado", ultimo.optLong("momento")).apply();
        if (!alFrente) Despertador.avisar(contexto, ultimo.optString("texto"));
    }
}
