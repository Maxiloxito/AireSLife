package aire;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.util.AttributeSet;
import android.view.View;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import java.util.function.Consumer;

/** Opciones en fila, con una marca que se desliza hasta la elegida. El tag de cada una es lo que entiende el motor. */
public final class Opciones extends RadioGroup {
    private final Paint pincel = new Paint(Paint.ANTI_ALIAS_FLAG);
    private float marca = -1; // en cuál va la marca: entre dos números mientras se desliza
    private ValueAnimator mover;
    private String elegida;
    private Consumer<String> alElegir;

    public Opciones(Context contexto, AttributeSet atributos) {
        super(contexto, atributos);
        setOrientation(HORIZONTAL);
        setWillNotDraw(false);
        pincel.setColor(contexto.getColor(R.color.velo));
        setOnCheckedChangeListener((grupo, id) -> {
            View boton = findViewById(id);
            if (boton == null || boton.getTag().equals(elegida)) return;
            elegir((String) boton.getTag());
            if (alElegir != null) alElegir.accept(elegida);
        });
    }

    /** Solo cuando elige la persona, no cuando cambia por código. */
    void alElegir(Consumer<String> hacer) { alElegir = hacer; }

    String elegida() { return elegida; }

    void elegir(String cual) {
        if (cual.equals(elegida)) return;
        elegida = cual;
        RadioButton boton = findViewWithTag(cual);
        if (boton == null) { // el aire informa algo que la app no ofrece, como el modo automático
            marca = -1;
            clearCheck();
            invalidate();
            return;
        }
        boton.setChecked(true);
        int hasta = indexOfChild(boton);
        if (marca < 0) marca = hasta;
        mover = Suave.mover(mover, marca, hasta, 260, v -> { marca = v; invalidate(); });
    }

    @Override public void setEnabled(boolean si) {
        super.setEnabled(si);
        for (int i = 0; i < getChildCount(); i++) getChildAt(i).setEnabled(si);
        setAlpha(si ? 1 : 0.4f);
    }

    @Override protected void onDraw(Canvas c) {
        if (marca < 0) return;
        float ancho = (float) getWidth() / getChildCount(), radio = 12 * getResources().getDisplayMetrics().density;
        c.drawRoundRect(marca * ancho, 0, (marca + 1) * ancho, getHeight(), radio, radio, pincel);
    }
}
