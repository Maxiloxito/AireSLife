package aire;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Shader;
import android.os.Build;
import android.util.AttributeSet;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.ViewConfiguration;
import android.view.animation.LinearInterpolator;
import android.widget.SeekBar;
import java.util.function.IntConsumer;

/**
 * El termómetro: a la izquierda la temperatura de la habitación y a la derecha la pedida, cada una a la altura de su grado.
 * Es el dibujo del panel de Windows, con sus mismas medidas agrandadas por `u`.
 * Hereda de SeekBar para que funcione con lector de pantalla y con teclado.
 */
public final class Escala extends SeekBar {
    private static final int TINTA = 0xFFFFF8F0;

    private final Paint linea = new Paint(Paint.ANTI_ALIAS_FLAG), relleno = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint numero = new Paint(Paint.ANTI_ALIAS_FLAG), leyenda = new Paint(Paint.ANTI_ALIAS_FLAG);
    private float u, eje, arriba, paso; // en pixeles: cuánto se agranda el dibujo, dónde va el eje, dónde empieza y cuánto mide un grado

    private int ambiente;
    private boolean hayDatos, encendido, conMeta, bajando, pendiente, arrastrando;
    private float ambienteVisto, pedidaVista, pulso, agarre, desde; // lo que se dibuja sigue de a poco a lo que se sabe: por eso se mueve suave
    private ValueAnimator irAmbiente, irPedida, latir;
    private IntConsumer alCambiar;

    public Escala(Context contexto, AttributeSet atributos) {
        super(contexto, atributos);
        setBackground(null);
        setProgressDrawable(null);
        setThumb(null);
        setKeyProgressIncrement(1);
        linea.setStrokeCap(Paint.Cap.ROUND);
        numero.setTypeface(android.graphics.Typeface.create("sans-serif-light", 0));
        setOnSeekBarChangeListener(new OnSeekBarChangeListener() { // solo llega por el teclado o el lector de pantalla
            @Override public void onProgressChanged(SeekBar barra, int grados, boolean porLaPersona) { if (porLaPersona) cambiar(grados); }
            @Override public void onStartTrackingTouch(SeekBar barra) { }
            @Override public void onStopTrackingTouch(SeekBar barra) { }
        });
    }

    void alCambiar(IntConsumer hacer) { alCambiar = hacer; }

    /** La persona pide otra temperatura. */
    void cambiar(int grados) {
        grados = Math.max(getMin(), Math.min(getMax(), grados));
        if (!arrastrando) irPedida = Suave.mover(irPedida, pedidaVista, grados, 420, v -> { pedidaVista = v; invalidate(); });
        setProgress(grados);
        alCambiar.accept(grados);
    }

    /** Sin datos no muestra los últimos números: parecerían los de ahora. */
    void vaciar() {
        hayDatos = arrastrando = false;
        describir(getContext().getString(R.string.escala_vacia), "");
        latir(false);
        invalidate();
    }

    void mostrar(int nuevoAmbiente, int pedida, boolean estaEncendido, String modo, boolean estaPendiente) {
        float hasta = Math.max(15.4f, Math.min(31.6f, nuevoAmbiente)); // fuera de la escala, el número igual dice la verdad
        if (!hayDatos) {
            ambienteVisto = hasta;
            pedidaVista = pedida;
            setProgress(pedida);
        } else {
            if (nuevoAmbiente != ambiente) irAmbiente = Suave.mover(irAmbiente, ambienteVisto, hasta, 420, v -> { ambienteVisto = v; invalidate(); });
            if (pedida != getProgress() && !arrastrando) {
                setProgress(pedida);
                irPedida = Suave.mover(irPedida, pedidaVista, pedida, 420, v -> { pedidaVista = v; invalidate(); });
            }
        }
        hayDatos = true;
        ambiente = nuevoAmbiente;
        encendido = estaEncendido;
        conMeta = !modo.equals("fan");
        bajando = !modo.equals("heat");
        pendiente = estaPendiente;
        latir(pendiente);
        describir(getContext().getString(R.string.escala, pedida, ambiente), getContext().getString(R.string.escala_grados, pedida));
        invalidate();
    }

    /** Lo que dice un lector de pantalla. Si no cambió, no lo repite. */
    private void describir(String que, String valor) {
        if (que.contentEquals(getContentDescription() == null ? "" : getContentDescription())) return;
        setContentDescription(que);
        if (Build.VERSION.SDK_INT >= 30) setStateDescription(valor); // si no, diría un porcentaje
    }

    private void latir(boolean si) {
        if (si == (latir != null)) return;
        if (!si) {
            latir.cancel();
            latir = null;
        } else if (ValueAnimator.areAnimatorsEnabled()) {
            latir = ValueAnimator.ofFloat(0, 1).setDuration(1100);
            latir.setInterpolator(new LinearInterpolator());
            latir.setRepeatCount(ValueAnimator.INFINITE);
            latir.addUpdateListener(v -> { pulso = (Float) v.getAnimatedValue(); invalidate(); });
            latir.start();
        }
    }

    /** Se arrastra desde cualquier parte y la marca se mueve lo mismo que el dedo, sin saltar hasta él: un roce no cambia nada. */
    @Override public boolean onTouchEvent(MotionEvent e) {
        if (!isEnabled()) return false;
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                agarre = e.getY();
                return true;
            case MotionEvent.ACTION_MOVE:
                if (!arrastrando) {
                    if (Math.abs(e.getY() - agarre) < ViewConfiguration.get(getContext()).getScaledTouchSlop()) return true;
                    arrastrando = true;
                    agarre = e.getY();
                    desde = getProgress();
                    if (irPedida != null) irPedida.cancel();
                }
                pedidaVista = Math.max(getMin(), Math.min(getMax(), desde + (agarre - e.getY()) / paso));
                if (Math.round(pedidaVista) != getProgress()) {
                    performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
                    cambiar(Math.round(pedidaVista));
                }
                invalidate();
                return true;
            default:
                if (arrastrando) {
                    arrastrando = false;
                    irPedida = Suave.mover(irPedida, pedidaVista, getProgress(), 420, v -> { pedidaVista = v; invalidate(); });
                }
                return true;
        }
    }

    @Override protected void onMeasure(int ancho, int alto) {
        setMeasuredDimension(MeasureSpec.getSize(ancho), MeasureSpec.getSize(alto));
    }

    @Override protected void onSizeChanged(int ancho, int alto, int anchoAntes, int altoAntes) {
        super.onSizeChanged(ancho, alto, anchoAntes, altoAntes);
        float dp = getResources().getDisplayMetrics().density;
        // Que quepan los dos números a los lados del eje, sin llegar a los botones de más y menos.
        numero.setTextSize(58);
        float medio = numero.measureText("29°") + 32;
        u = Math.min((ancho - 116 * dp) / (2 * medio), alto / 230f);
        eje = 24 * dp + medio * u;
        numero.setTextSize(58 * u);
        leyenda.setTextSize(13.5f * u);
        arriba = 40 * u;
        paso = (alto - arriba - 58 * u) / (getMax() - getMin());
    }

    private float y(float grados) { return arriba + (getMax() - grados) * paso; }

    @Override protected void onDraw(Canvas c) {
        float yPedida = y(pedidaVista), yAmbiente = y(ambienteVisto);
        for (int g = getMin(); g <= getMax(); g++) {
            float cerca = hayDatos && conMeta ? (float) Math.exp(-Math.pow(g - pedidaVista, 2) / 2.5) : 0; // las rayas se estiran al pasar la marca
            trazo(c, TINTA, 0.34f + 0.4f * cerca, 1.2f, eje - 5 * u, y(g), eje + (5 + 9 * cerca) * u, y(g));
        }
        if (!hayDatos) return;
        int luzAmbiente = Tonos.luz(ambiente), luzPedida = Tonos.luz(pedidaVista), fondo = Tonos.fondo(ambiente);
        float fuerza = encendido ? 1 : 0.74f;

        // Lo que le falta a la habitación para llegar. Solo si el aire está trabajando hacia allá.
        if (encendido && conMeta && (bajando ? yAmbiente < yPedida : yAmbiente > yPedida)) {
            relleno.setShader(new LinearGradient(0, yAmbiente, 0, yPedida, luzAmbiente, luzPedida, Shader.TileMode.CLAMP));
            relleno.setAlpha(255);
            c.drawRoundRect(eje - 3 * u, Math.min(yAmbiente, yPedida), eje + 3 * u, Math.max(yAmbiente, yPedida), 3 * u, 3 * u, relleno);
            relleno.setShader(null);
        }

        trazo(c, luzAmbiente, 1, 2, eje - 24 * u, yAmbiente, eje, yAmbiente);
        circulo(c, luzAmbiente, 1, yAmbiente, 4.5f);
        numero(c, ambiente + "°", R.string.en_la_habitacion, yAmbiente, luzAmbiente, true, 1);

        if (!conMeta) {
            leyenda(c, R.string.sin_temperatura, 0.8f, eje + 32 * u, y(23), false);
            return;
        }
        trazo(c, luzPedida, fuerza, 2, eje, yPedida, eje + 24 * u, yPedida);
        if (pendiente) { // hueca hasta que el aire confirma
            aro(c, luzPedida, 0.7f * (1 - pulso), 1.5f, yPedida, 9 + 9 * pulso);
            circulo(c, fondo, 1, yPedida, 8);
            aro(c, luzPedida, 1, 2, yPedida, 8);
        } else {
            circulo(c, fondo, 1, yPedida, 9);
            circulo(c, luzPedida, fuerza, yPedida, 9);
        }
        numero(c, Math.round(pedidaVista) + "°", encendido ? R.string.pedidos : R.string.al_encender, yPedida, luzPedida, false, fuerza);
    }

    private void numero(Canvas c, String grados, int que, float y, int color, boolean izquierda, float fuerza) {
        float x = eje + (izquierda ? -32 : 32) * u;
        letra(c, numero, grados, color, fuerza, izquierda ? x - numero.measureText(grados) : x, y + 20.5f * u); // 20,5: media altura de un número de 58
        leyenda(c, que, fuerza, izquierda ? x - 2 * u : x + 2 * u, y + 40 * u, izquierda);
    }

    /** Algunas van en dos líneas, para que quepan a la izquierda del eje. */
    private void leyenda(Canvas c, int que, float fuerza, float x, float y, boolean izquierda) {
        for (String linea : getContext().getString(que).split("\n")) {
            letra(c, leyenda, linea, TINTA, fuerza, izquierda ? x - leyenda.measureText(linea) : x, y);
            y += 17 * u;
        }
    }

    private static void letra(Canvas c, Paint p, String texto, int color, float fuerza, float x, float y) {
        p.setColor(color);
        p.setAlpha(Math.round(255 * fuerza));
        c.drawText(texto, x, y, p);
    }

    private void trazo(Canvas c, int color, float fuerza, float grosor, float x1, float y1, float x2, float y2) {
        linea.setColor(color);
        linea.setAlpha(Math.round(255 * fuerza));
        linea.setStrokeWidth(grosor * u);
        c.drawLine(x1, y1, x2, y2, linea);
    }

    private void aro(Canvas c, int color, float fuerza, float grosor, float y, float radio) {
        linea.setStyle(Paint.Style.STROKE);
        linea.setColor(color);
        linea.setAlpha(Math.round(255 * fuerza));
        linea.setStrokeWidth(grosor * u);
        c.drawCircle(eje, y, radio * u, linea);
        linea.setStyle(Paint.Style.FILL);
    }

    private void circulo(Canvas c, int color, float fuerza, float y, float radio) {
        relleno.setColor(color);
        relleno.setAlpha(Math.round(255 * fuerza));
        c.drawCircle(eje, y, radio * u, relleno);
    }
}
