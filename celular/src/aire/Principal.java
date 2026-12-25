package aire;

import android.Manifest;
import android.animation.ValueAnimator;
import android.app.Activity;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Insets;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.HapticFeedbackConstants;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.widget.BaseAdapter;
import android.widget.ImageButton;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.NumberPicker;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;
import android.widget.ToggleButton;
import android.window.OnBackInvokedCallback;
import android.window.OnBackInvokedDispatcher;
import java.io.IOException;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.format.DateTimeFormatter;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import org.json.JSONArray;
import org.json.JSONObject;

import static aire.Pc.con;
import static aire.Pc.json;

/** La única pantalla de la app, con sus páginas. Se porta como el panel de Windows; lo que se ve está en res/layout. */
public final class Principal extends Activity {
    private static final int VIEJO = 6000; // milisegundos sin noticias para dejar de mostrar lo último que se supo

    private final Handler hilo = new Handler(Looper.getMainLooper());
    private final ExecutorService lecturas = Executors.newSingleThreadExecutor(), ordenes = Executors.newSingleThreadExecutor();
    private final Map<String, Object> pedidos = new LinkedHashMap<>(); // lo que pidió la persona y el aire todavía no confirma
    private final Runnable vuelta = this::actualizar, espera = this::enviar, caducar = this::mostrar;
    private Motor motor;
    private SharedPreferences vistos;
    private Escala escala;
    private JSONObject estado, editando;
    private int problema; // el texto de por qué no se sabe nada, o 0
    private String mensaje, horariosVistos;
    private long recibido, mensajeHasta; // en el reloj del celular desde que se encendió
    private boolean alFrente, leyendo, enviando, mostrando, otraVez; // otraVez: la persona quiere vincularlo de nuevo
    private volatile boolean esElMismo;
    private Future<?> vinculacion;
    private int pagina = R.id.principal, color, grados = 22;
    private ValueAnimator pintar;
    private Object atras; // un OnBackInvokedCallback, que no existe antes de Android 13

    @Override protected void onCreate(Bundle guardado) {
        super.onCreate(guardado);
        setContentView(R.layout.pantalla);
        motor = Motor.de(this);
        vistos = getSharedPreferences("vistos", MODE_PRIVATE);
        color = getColor(R.color.gris);
        ocuparTodo();

        escala = findViewById(R.id.escala);
        escala.alCambiar(g -> pedir("deseada", g));
        al(R.id.mas, () -> escala.cambiar(escala.getProgress() + 1));
        al(R.id.menos, () -> escala.cambiar(escala.getProgress() - 1));
        al(R.id.encender, () -> pedir("encendido", !(Boolean) ver("encendido")));
        opciones(R.id.modo).alElegir(v -> pedir("modo", v));
        opciones(R.id.ventilador).alElegir(v -> pedir("ventilador", v));
        this.<Switch>findViewById(R.id.dormir).setOnCheckedChangeListener((s, si) -> { if (!mostrando) pedir("dormir", si); });
        al(R.id.entendido, () -> {
            JSONObject aviso = ultimoAviso();
            vistos.edit().putLong("hasta", aviso.optLong("momento")).apply();
            mostrar();
            if (aviso.has("id")) ordenes.execute(() -> motor.cerrarAviso(aviso.optInt("id"))); // los de este celular no tienen número
        });
        for (int id : new int[] {R.id.vincular_de_nuevo, R.id.otro_pc}) al(id, () -> { otraVez = true; ir(R.id.vincular, false); actualizar(); });
        al(R.id.es_el_mismo, () -> {
            esElMismo = true;
            findViewById(R.id.es_el_mismo).setVisibility(View.INVISIBLE); // sin moverse el número, que quizás todavía está comparando
            poner(R.id.buscando, getString(R.string.confirmalo));
        });
        al(R.id.ir_horarios, () -> ir(R.id.horarios, false));
        al(R.id.ir_historial, this::verHistorial);
        for (int p : new int[] {R.id.horarios, R.id.formulario, R.id.historial}) findViewById(p).findViewWithTag("volver").setOnClickListener(v -> volver());
        prepararFormulario();
        Configuration c = getResources().getConfiguration();
        if (c.screenWidthDp < 360 * c.fontScale) this.<LinearLayout>findViewById(R.id.extras).setOrientation(LinearLayout.VERTICAL); // no caben en una fila
        if (!motor.vinculado()) {
            findViewById(pagina).setVisibility(View.GONE);
            findViewById(pagina = R.id.vincular).setVisibility(View.VISIBLE);
        }
        tenir();
    }

    @Override protected void onResume() {
        super.onResume();
        alFrente = true;
        problema = 0;
        lecturas.execute(motor::abrir);
        mostrar();
        actualizar();
    }

    @Override protected void onPause() {
        alFrente = false;
        hilo.removeCallbacks(vuelta);
        lecturas.execute(motor::cerrar);
        super.onPause();
    }

    @Override protected void onDestroy() {
        if (vinculacion != null) vinculacion.cancel(true);
        lecturas.shutdown(); // termina lo que ya se le pidió, como soltar la conexión con el aire
        ordenes.shutdown();
        super.onDestroy();
    }

    private void al(int boton, Runnable hacer) { findViewById(boton).setOnClickListener(v -> hacer.run()); }
    private Opciones opciones(int id) { return findViewById(id); }

    private void poner(int id, String texto) {
        TextView t = findViewById(id);
        if (!texto.contentEquals(t.getText())) t.setText(texto); // si no cambió, el lector de pantalla no lo repite
    }

    private void ver(int id, boolean si) { findViewById(id).setVisibility(si ? View.VISIBLE : View.GONE); }

    private void habilitar(int id, boolean si) {
        View v = findViewById(id);
        v.setEnabled(si);
        if (!(v instanceof Opciones)) v.setAlpha(si ? 1 : 0.4f);
    }

    /** El color llega hasta los bordes, por debajo de las barras del sistema, y los botones quedan fuera de ellas. */
    private void ocuparTodo() {
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        else getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        float dp = getResources().getDisplayMetrics().density;
        findViewById(R.id.raiz).setOnApplyWindowInsetsListener((raiz, i) -> {
            int izquierda = i.getSystemWindowInsetLeft(), arriba = i.getSystemWindowInsetTop(), derecha = i.getSystemWindowInsetRight(), abajo = i.getSystemWindowInsetBottom();
            if (Build.VERSION.SDK_INT >= 30) {
                Insets m = i.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                izquierda = m.left; arriba = m.top; derecha = m.right; abajo = m.bottom;
            }
            int lado = Math.max(0, (int) (getResources().getDisplayMetrics().widthPixels - 520 * dp) / 2); // en una tableta queda al centro
            raiz.setPadding(Math.max(izquierda, lado), arriba, Math.max(derecha, lado), 0);
            for (int p : new int[] {R.id.banda, R.id.aviso, R.id.horarios, R.id.formulario, R.id.historial, R.id.vincular}) {
                View v = findViewById(p);
                v.setPadding(v.getPaddingLeft(), v.getPaddingTop(), v.getPaddingRight(), abajo);
            }
            return i;
        });
    }

    // --- moverse entre páginas ---

    private void ir(int destino, boolean volviendo) {
        if (destino == pagina) return;
        View sale = findViewById(pagina), entra = findViewById(destino);
        pagina = destino;
        float lado = 36 * getResources().getDisplayMetrics().density;
        sale.animate().cancel();
        entra.animate().cancel();
        entra.setVisibility(View.VISIBLE);
        entra.setAlpha(0);
        entra.setTranslationX(volviendo ? -lado : lado);
        entra.bringToFront();
        entra.animate().alpha(1).translationX(0).setDuration(260).setInterpolator(Suave.LLEGAR);
        sale.animate().alpha(0).setDuration(90).withEndAction(() -> sale.setVisibility(View.GONE));
        if (Build.VERSION.SDK_INT >= 33) escucharAtras(!esPrimera());
    }

    private boolean esPrimera() { return pagina == R.id.principal || pagina == R.id.vincular && !motor.vinculado(); }

    private boolean volver() {
        if (esPrimera()) return false;
        otraVez = false;
        if (vinculacion != null) vinculacion.cancel(true);
        ir(pagina == R.id.formulario ? R.id.horarios : R.id.principal, true);
        return true;
    }

    @Override public void onBackPressed() { if (!volver()) super.onBackPressed(); }

    /** El gesto de volver desde Android 13. En la primera página se le deja al sistema, que muestra lo que hay detrás. */
    private void escucharAtras(boolean si) {
        if (si == (atras != null)) return;
        if (si) getOnBackInvokedDispatcher().registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, (OnBackInvokedCallback) (atras = (OnBackInvokedCallback) this::volver));
        else {
            getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback((OnBackInvokedCallback) atras);
            atras = null;
        }
    }

    // --- hablar con el motor ---

    /** Pregunta cómo está todo, y cuando llega la respuesta deja lista la próxima pregunta. */
    private void actualizar() {
        hilo.removeCallbacks(vuelta);
        if (leyendo || !alFrente) return;
        leyendo = true;
        if (otraVez || !motor.vinculado()) {
            vincular();
            return;
        }
        lecturas.execute(() -> {
            JSONObject nuevo = null;
            int mal = 0;
            try { nuevo = motor.pedir("/estado", null); }
            catch (Red.SinWifi e) { mal = R.string.sin_wifi; }
            catch (Pc.Rechazo e) {
                mal = R.string.pc_raro;
                if (e.codigo == 403) motor.olvidar(); // lo quitaron en el PC
            }
            catch (IOException e) { mal = motor.conoceElAire() ? R.string.sin_aire : R.string.sin_pc; }
            JSONObject llego = nuevo;
            int porque = mal;
            hilo.post(() -> {
                leyendo = false;
                problema = porque;
                recibir(llego);
                if (alFrente) hilo.postDelayed(vuelta, otraVez ? 0 : porque == 0 ? 1000 : 3000);
            });
        });
    }

    private void recibir(JSONObject nuevo) {
        if (nuevo != null) {
            estado = nuevo;
            recibido = SystemClock.elapsedRealtime();
            hilo.removeCallbacks(caducar);
            hilo.postDelayed(caducar, VIEJO + 100);
        }
        mostrar();
    }

    /** Busca al PC una y otra vez hasta quedar vinculado. La persona solo tiene que comparar el número. */
    private void vincular() {
        estado = null;
        horariosVistos = null;
        pintar(getColor(R.color.gris));
        ir(R.id.vincular, true);
        vinculacion = lecturas.submit(() -> {
            String mal = "";
            boolean listo = esElMismo = false;
            try { listo = motor.vincular(numero -> hilo.post(() -> comparar(numero, getString(R.string.comparalo))), () -> esElMismo); }
            catch (Red.SinWifi e) { mal = getString(R.string.vincular_sin_wifi); }
            catch (Pc.Rechazo e) { mal = e.getMessage() == null ? getString(R.string.no_es_tu_pc) : e.getMessage(); }
            catch (IOException | InterruptedException e) { } // se cortó, o la persona salió de esta página
            String porque = mal;
            boolean quedo = listo;
            hilo.post(() -> {
                leyendo = false;
                comparar("", porque.isEmpty() ? getString(R.string.buscando_pc) : porque);
                if (quedo) {
                    otraVez = false;
                    vibrar(true);
                    ir(R.id.principal, false);
                }
                if (alFrente) hilo.postDelayed(vuelta, esPrimera() && motor.vinculado() ? 0 : 1500);
            });
        });
    }

    private void comparar(String numero, String explicacion) {
        ver(R.id.numero, !numero.isEmpty());
        ver(R.id.es_el_mismo, !numero.isEmpty());
        poner(R.id.numero, numero);
        poner(R.id.buscando, explicacion);
    }

    /** Lo que la persona ya pidió, o si no, lo último que informó el aire. */
    private Object ver(String nombre) {
        Object v = pedidos.get(nombre);
        return v != null ? v : estado.optJSONObject("aire").opt(nombre);
    }

    private void pedir(String nombre, Object valor) {
        if (mostrando || !responde() || valor.equals(ver(nombre))) return;
        pedidos.put(nombre, valor);
        mostrar();
        hilo.removeCallbacks(espera);
        if (nombre.equals("deseada")) hilo.postDelayed(espera, 500); // varios toques seguidos son una sola orden
        else enviar();
    }

    private void enviar() {
        if (enviando || pedidos.isEmpty()) return; // lo nuevo sale cuando termine lo que va en camino
        enviando = true;
        String nombre = pedidos.containsKey("encendido") ? "encendido" : pedidos.keySet().iterator().next(); // apagar o encender va primero
        Object valor = pedidos.get(nombre);
        ordenes.execute(() -> {
            String mal = null;
            JSONObject nuevo = null;
            try {
                JSONObject r = motor.pedir("/orden", json("cambios", json(nombre, valor)));
                if (!r.optBoolean("cumplida")) mal = r.optString("texto");
                nuevo = motor.pedir("/estado", null);
            } catch (Pc.Rechazo e) { mal = e.getMessage(); }
            catch (IOException e) { mal = getString(R.string.orden_perdida); }
            String porque = mal;
            JSONObject llego = nuevo;
            hilo.post(() -> {
                enviando = false;
                if (valor.equals(pedidos.get(nombre))) pedidos.remove(nombre); // si la cambió entretanto, falta mandar la nueva
                vibrar(porque == null); // se siente en la mano cuando el aire lo confirma, sin tener que mirar
                if (porque != null) {
                    mensaje = porque;
                    mensajeHasta = SystemClock.elapsedRealtime() + 8000;
                }
                recibir(llego);
                enviar();
            });
        });
    }

    /** Un cambio en los horarios. */
    private void mandar(String ruta, JSONObject cuerpo) {
        errorAlGuardar("");
        habilitar(R.id.guardar, false); // dos toques seguidos no crean dos horarios
        ordenes.execute(() -> {
            String mal = null;
            JSONObject nuevo = null;
            try { motor.pedir(ruta, cuerpo); }
            catch (Pc.Rechazo e) { mal = e.getMessage(); }
            catch (Pc.NoEsta | Red.SinWifi e) { mal = getString(R.string.no_guardado); }
            catch (IOException e) { mal = getString(R.string.quizas_guardado); }
            if (mal == null) try { nuevo = motor.pedir("/estado", null); }
            catch (IOException | Pc.Rechazo e) { } // ya quedó guardado, y la lista se pondrá al día sola
            String porque = mal;
            JSONObject llego = nuevo;
            hilo.postDelayed(() -> {
                habilitar(R.id.guardar, true);
                horariosVistos = null;
                recibir(llego);
                if (porque == null) {
                    if (pagina == R.id.formulario) ir(R.id.horarios, true);
                    if (Build.VERSION.SDK_INT >= 33 && !ruta.equals("/borrar")) requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 0); // si un horario falla de noche, tiene que notarse. Android lo pregunta a lo más dos veces
                }
                else if (pagina == R.id.formulario) errorAlGuardar(porque);
                else Toast.makeText(this, porque, Toast.LENGTH_LONG).show();
            }, pagina == R.id.formulario ? 0 : 240); // deja que el interruptor termine de moverse
        });
    }

    /** Ocupa lugar solo si hay algo que decir: en una pantalla chica escondía si el horario es de una sola vez. */
    private void errorAlGuardar(String texto) {
        ver(R.id.error_formulario, !texto.isEmpty());
        poner(R.id.error_formulario, texto);
    }

    private void vibrar(boolean bien) {
        findViewById(R.id.raiz).performHapticFeedback(Build.VERSION.SDK_INT < 30 ? HapticFeedbackConstants.VIRTUAL_KEY : bien ? HapticFeedbackConstants.CONFIRM : HapticFeedbackConstants.REJECT);
    }

    // --- mostrar ---

    private boolean responde() { return estado != null && estado.optBoolean("responde"); }

    private void mostrar() {
        mostrando = true;
        long ahora = SystemClock.elapsedRealtime();
        if (ahora - recibido > VIEJO) estado = null;
        boolean hay = responde();
        String titulo, detalle;
        if (estado == null) {
            titulo = getString(problema == 0 ? R.string.conectando : problema);
            detalle = getString(problema == 0 ? R.string.conectando_detalle : problema == R.string.sin_wifi ? R.string.sin_wifi_detalle : problema == R.string.sin_aire ? R.string.sin_aire_detalle : R.string.sin_pc_detalle);
        } else if (!estado.optBoolean("conectado")) {
            titulo = getString(R.string.falta_conectar);
            detalle = getString(R.string.falta_conectar_detalle);
        } else if (!hay) {
            titulo = getString(R.string.aire_no_responde);
            detalle = getString(R.string.aire_no_responde_detalle) + (estado.isNull("leido") ? "" : " " + getString(R.string.respondio_ultima, Horario.hora(estado.optLong("leido"))));
        } else {
            JSONObject como = json("encendido", ver("encendido"));
            titulo = Textos.mayuscula(Textos.enPalabras(this, como.optBoolean("encendido") ? con(como, "modo", ver("modo")) : como, true));
            long hace = Math.max(0, estado.optLong("ahora") - estado.optLong("leido") + (ahora - recibido) / 1000);
            detalle = hace < 8 ? getString(R.string.respondio_recien) : getString(R.string.respondio_hace, hace);
            if (estado.optBoolean("celular")) detalle = getString(R.string.sin_pasar_por_pc, detalle);
            detalle = !pedidos.isEmpty() ? getString(R.string.confirmando) : ahora < mensajeHasta ? mensaje : detalle;
        }
        poner(R.id.titulo, titulo);
        poner(R.id.detalle, detalle);
        ver(R.id.vincular_de_nuevo, estado == null && problema != 0 && problema != R.string.sin_wifi);
        ver(R.id.otro_pc, estado != null && estado.optBoolean("celular"));

        String modo = hay ? (String) ver("modo") : "";
        boolean conTemperatura = hay && !modo.equals("fan");
        for (int id : new int[] {R.id.encender, R.id.modo, R.id.palabra_ventilador}) habilitar(id, hay);
        for (int id : new int[] {R.id.mas, R.id.menos, R.id.dormir}) habilitar(id, conTemperatura);
        habilitar(R.id.ventilador, hay && !modo.equals("dry")); // en seco va siempre en bajo
        escala.setEnabled(conTemperatura);
        escala.setAlpha(hay ? 1 : 0.4f);
        if (hay) {
            int ambiente = (Integer) ver("ambiente");
            pintar(Tonos.fondo(ambiente));
            escala.mostrar(ambiente, (Integer) ver("deseada"), (Boolean) ver("encendido"), modo, pedidos.containsKey("deseada"));
            opciones(R.id.modo).elegir(modo);
            opciones(R.id.ventilador).elegir((String) ver("ventilador"));
            this.<Switch>findViewById(R.id.dormir).setChecked((Boolean) ver("dormir"));
        } else {
            escala.vaciar();
            if (estado != null || problema != 0) pintar(getColor(R.color.gris));
        }

        boolean encendido = hay && (Boolean) ver("encendido");
        ImageButton boton = findViewById(R.id.encender);
        boton.setActivated(encendido);
        boton.setImageTintList(ColorStateList.valueOf(encendido ? color : getColor(R.color.tinta)));
        boton.setContentDescription(getString(encendido ? R.string.boton_apagar : R.string.boton_encender));

        JSONObject proximo = null, aviso = ultimoAviso();
        for (JSONObject h : lista("automatizaciones")) if (proximo == null && h.optBoolean("activa")) proximo = h;
        boolean solo = estado != null && estado.optBoolean("celular"); // sin el PC, los horarios los cumple este celular
        poner(R.id.proximo, estado == null ? getString(R.string.horarios) : proximo == null ? getString(R.string.nada_programado) : Textos.mayuscula(proximo.optString("que")));
        poner(R.id.proximo_cuando, estado == null ? getString(R.string.los_cumplen) : proximo == null ? getString(R.string.agrega_uno)
                : proximo.optBoolean("en_curso") ? getString(R.string.intentandolo) : solo ? getString(R.string.con_este_celular, proximo.optString("cuando")) : proximo.optString("cuando"));
        habilitar(R.id.ir_horarios, estado != null);
        habilitar(R.id.ir_historial, estado != null);
        ver(R.id.aviso, aviso != null);
        if (aviso != null) {
            long momento = aviso.optLong("momento");
            boolean deHoy = Horario.local(momento).toLocalDate().equals(LocalDate.now());
            poner(R.id.texto_aviso, (deHoy ? "" : Textos.mayuscula(dia(momento)) + " ") + Horario.hora(momento) + "  " + aviso.optString("texto"));
        }
        boolean perdido = estado == null && problema != 0;
        poner(R.id.nota_horarios, getString(perdido ? R.string.horarios_viejos : solo ? R.string.los_cumple_celular : R.string.los_cumple_pc));
        this.<TextView>findViewById(R.id.nota_horarios).setTextColor(getColor(perdido ? R.color.ambar : R.color.suave));
        if (estado != null) {
            ver(R.id.consejo, !estado.isNull("consejo"));
            poner(R.id.consejo, estado.isNull("consejo") ? "" : estado.optString("consejo"));
            mostrarHorarios();
        }
        mostrando = false;
    }

    private List<JSONObject> lista(String nombre) {
        List<JSONObject> todo = new ArrayList<>();
        JSONArray a = estado == null ? null : estado.optJSONArray(nombre);
        for (int i = 0; a != null && i < a.length(); i++) todo.add(a.optJSONObject(i));
        return todo;
    }

    /** El último que la persona todavía no quita. */
    private JSONObject ultimoAviso() {
        List<JSONObject> todos = lista("avisos");
        JSONObject ultimo = todos.isEmpty() ? null : todos.get(todos.size() - 1);
        return ultimo != null && ultimo.optLong("momento") > vistos.getLong("hasta", 0) ? ultimo : null;
    }

    private void pintar(int hasta) {
        if (hasta == color) return;
        View raiz = findViewById(R.id.raiz);
        if (pintar != null) pintar.cancel();
        pintar = ValueAnimator.ofArgb(((android.graphics.drawable.ColorDrawable) raiz.getBackground()).getColor(), hasta).setDuration(700);
        pintar.addUpdateListener(v -> raiz.setBackgroundColor((Integer) v.getAnimatedValue()));
        pintar.start();
        color = hasta;
        tenir();
        horariosVistos = null;
    }

    /** Lo que va sobre un botón lleno lleva el color del fondo. */
    private void tenir() {
        this.<TextView>findViewById(R.id.guardar).setTextColor(color);
        this.<Switch>findViewById(R.id.dormir).setThumbTintList(sobreLleno());
        for (ToggleButton d : dias()) d.setTextColor(sobreLleno());
    }

    private ColorStateList sobreLleno() {
        return new ColorStateList(new int[][] {{android.R.attr.state_checked}, {}}, new int[] {color, getColor(R.color.tinta)});
    }

    // --- los horarios ---

    private void mostrarHorarios() {
        // Solo si algo cambió: rehacer la lista cada segundo cortaría las animaciones y al lector de pantalla.
        String firma = String.valueOf(estado.optJSONArray("automatizaciones"));
        if (firma.equals(horariosVistos)) return;
        horariosVistos = firma;
        ViewGroup lista = findViewById(R.id.lista_horarios);
        lista.removeAllViews();
        for (JSONObject h : lista("automatizaciones")) {
            String hora = h.optString("hora"), que = Textos.mayuscula(h.optString("que")), dias = h.optString("dias");
            boolean activa = h.optBoolean("activa");
            String cuando = !activa ? getString(R.string.en_pausa) : h.optBoolean("en_curso") ? Textos.mayuscula(getString(R.string.intentandolo)) : dias.isEmpty() ? getString(R.string.solo, h.optString("cuando").split(" ")[0]) : repite(dias);
            View fila = getLayoutInflater().inflate(R.layout.fila_horario, lista, false), cambiar = fila.findViewById(R.id.cambiar);
            this.<TextView>en(fila, R.id.hora).setText(hora);
            this.<TextView>en(fila, R.id.que).setText(que);
            this.<TextView>en(fila, R.id.dias).setText(cuando);
            for (int id : new int[] {R.id.hora, R.id.que}) fila.findViewById(id).setAlpha(activa ? 1 : 0.7f);
            cambiar.setContentDescription(hora + " " + que + ". " + cuando);
            cambiar.setOnClickListener(v -> editar(h));
            Switch activar = fila.findViewById(R.id.activar);
            activar.setThumbTintList(sobreLleno());
            activar.setChecked(activa);
            activar.setContentDescription(getString(R.string.activar, que, hora));
            activar.setOnCheckedChangeListener((s, si) -> mandar("/activar", json("id", h.optInt("id"), "activa", si)));
            lista.addView(fila);
        }
        ver(R.id.sin_horarios, lista.getChildCount() == 0);
    }

    private <T extends View> T en(View fila, int id) { return fila.findViewById(id); }

    private String repite(String dias) {
        return Textos.repite(dias, getString(R.string.todos_los_dias), getString(R.string.de_lunes_a_viernes), getString(R.string.sabado_y_domingo), getString(R.string.dias));
    }

    private void prepararFormulario() {
        al(R.id.agregar, () -> editar(null));
        opciones(R.id.accion).alElegir(v -> mostrarFormulario());
        opciones(R.id.modo_programado).alElegir(v -> mostrarFormulario());
        al(R.id.grados_mas, () -> { grados = Math.min(31, grados + 1); mostrarFormulario(); });
        al(R.id.grados_menos, () -> { grados = Math.max(16, grados - 1); mostrarFormulario(); });
        for (ToggleButton d : dias()) d.setOnCheckedChangeListener((b, si) -> mostrarFormulario());
        reloj(R.id.hora_programada, 23);
        reloj(R.id.minuto_programado, 59);
        al(R.id.guardar, () -> {
            NumberPicker hora = findViewById(R.id.hora_programada), minuto = findViewById(R.id.minuto_programado);
            hora.clearFocus(); // si la escribió con el teclado, recién aquí la toma
            minuto.clearFocus();
            mandar("/programar", json("cambios", cambios(), "hora", Textos.dos(hora.getValue()) + ":" + Textos.dos(minuto.getValue()), "dias", diasElegidos(),
                    "id", editando == null ? JSONObject.NULL : editando.opt("id")));
        });
        al(R.id.borrar, () -> mandar("/borrar", json("id", editando.opt("id"))));
    }

    private void reloj(int id, int ultimo) {
        NumberPicker p = findViewById(id);
        p.setMaxValue(ultimo);
        p.setFormatter(Textos::dos);
        p.setOnValueChangedListener((quien, antes, ahora) -> mostrarFormulario());
    }

    private List<ToggleButton> dias() {
        ViewGroup fila = findViewById(R.id.dias_programados);
        List<ToggleButton> todos = new ArrayList<>();
        for (int i = 0; i < fila.getChildCount(); i++) todos.add((ToggleButton) fila.getChildAt(i));
        return todos;
    }

    private String diasElegidos() {
        StringBuilder t = new StringBuilder();
        for (int i = 0; i < 7; i++) if (dias().get(i).isChecked()) t.append(i);
        return t.toString();
    }

    private void editar(JSONObject h) {
        editando = h;
        JSONObject c = h == null ? json("encendido", false) : h.optJSONObject("cambios");
        String hora = h == null ? "01:00" : h.optString("hora"), dias = h == null ? "0123456" : h.optString("dias");
        opciones(R.id.accion).elegir(!c.has("encendido") ? "poner" : c.optBoolean("encendido") ? "encender" : "apagar");
        opciones(R.id.modo_programado).elegir(c.optString("modo", "cool"));
        grados = c.optInt("deseada", 22);
        this.<NumberPicker>findViewById(R.id.hora_programada).setValue(Integer.parseInt(hora.substring(0, 2)));
        this.<NumberPicker>findViewById(R.id.minuto_programado).setValue(Integer.parseInt(hora.substring(3)));
        for (int i = 0; i < 7; i++) dias().get(i).setChecked(dias.contains("" + i));
        poner(R.id.titulo_formulario, getString(h == null ? R.string.nuevo_horario : R.string.cambiar_horario));
        errorAlGuardar("");
        ver(R.id.borrar, h != null);
        mostrarFormulario();
        ir(R.id.formulario, false);
    }

    /** Lo que se le pedirá al aire. Conserva lo que el formulario no muestra, como el ventilador puesto por comando. */
    private JSONObject cambios() {
        String accion = opciones(R.id.accion).elegida(), modo = opciones(R.id.modo_programado).elegida();
        if (accion.equals("apagar")) return json("encendido", false);
        JSONObject c = json(), antes = editando == null ? c : editando.optJSONObject("cambios");
        for (Iterator<String> i = antes.keys(); i.hasNext(); ) {
            String nombre = i.next();
            if (nombre.equals("ventilador") || nombre.equals("dormir")) con(c, nombre, antes.opt(nombre));
        }
        if (accion.equals("encender")) con(c, "encendido", true, "modo", modo);
        if (accion.equals("poner") || !modo.equals("fan")) con(c, "deseada", grados);
        return c;
    }

    private void mostrarFormulario() {
        String accion = opciones(R.id.accion).elegida(), modo = opciones(R.id.modo_programado).elegida(), dias = diasElegidos();
        ver(R.id.nota_apagar, "apagar".equals(accion));
        ver(R.id.como_quedar, !"apagar".equals(accion));
        ver(R.id.modo_programado, "encender".equals(accion));
        findViewById(R.id.grados_programados).setVisibility("encender".equals(accion) && "fan".equals(modo) ? View.INVISIBLE : View.VISIBLE);
        poner(R.id.grados, grados + "°");
        int hora = this.<NumberPicker>findViewById(R.id.hora_programada).getValue(), minuto = this.<NumberPicker>findViewById(R.id.minuto_programado).getValue();
        poner(R.id.nota_dias, !dias.isEmpty() ? repite(dias) : getString(LocalTime.of(hora, minuto).isAfter(LocalTime.now()) ? R.string.una_vez_hoy : R.string.una_vez_manana));
    }

    // --- el historial ---

    private void verHistorial() {
        ir(R.id.historial, false);
        lecturas.execute(() -> {
            JSONArray filas = motor.historial();
            hilo.post(() -> this.<ListView>findViewById(R.id.lista_historial).setAdapter(new BaseAdapter() {
                @Override public int getCount() { return filas.length(); }
                @Override public Object getItem(int i) { return filas.optJSONObject(i); }
                @Override public long getItemId(int i) { return i; }
                @Override public boolean isEnabled(int i) { return false; }

                @Override public View getView(int i, View fila, ViewGroup padre) {
                    if (fila == null) fila = getLayoutInflater().inflate(R.layout.fila_historial, padre, false);
                    JSONObject s = filas.optJSONObject(i);
                    String texto = s.optString("texto");
                    Principal.this.<TextView>en(fila, R.id.hora).setText(Horario.hora(s.optLong("momento")));
                    Principal.this.<TextView>en(fila, R.id.dia).setText(dia(s.optLong("momento")));
                    TextView t = fila.findViewById(R.id.texto);
                    t.setText(texto);
                    t.setTextColor(getColor(s.optString("tipo").equals("aviso") || texto.matches(".*\\bNOT? .*") ? R.color.ambar : R.color.tinta));
                    return fila;
                }
            }));
        });
    }

    private String dia(long momento) {
        LocalDate dia = Horario.local(momento).toLocalDate();
        long hace = ChronoUnit.DAYS.between(dia, LocalDate.now());
        return hace == 0 ? getString(R.string.dia_hoy) : hace == 1 ? getString(R.string.dia_ayer) : dia.format(DateTimeFormatter.ofPattern(getString(R.string.fecha_corta)));
    }
}
