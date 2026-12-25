package aire;

import android.animation.ValueAnimator;
import android.view.animation.DecelerateInterpolator;
import android.view.animation.Interpolator;
import java.util.function.Consumer;

/** Un solo tipo de movimiento para toda la app: parte rápido y llega despacio. Es la curva del panel de Windows. */
final class Suave {
    static final Interpolator LLEGAR = new DecelerateInterpolator(2.5f);

    /** Lleva un número hasta otro. Si la persona apagó las animaciones de Android, llega de inmediato. */
    static ValueAnimator mover(ValueAnimator antes, float desde, float hasta, int milisegundos, Consumer<Float> paso) {
        if (antes != null) antes.cancel();
        ValueAnimator a = ValueAnimator.ofFloat(desde, hasta).setDuration(milisegundos);
        a.setInterpolator(LLEGAR);
        a.addUpdateListener(v -> paso.accept((Float) v.getAnimatedValue()));
        a.start();
        return a;
    }
}
