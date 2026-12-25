package aire;

import android.content.Context;
import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import java.util.Iterator;
import org.json.JSONObject;

/** Lo que dice el celular cuando hace la parte del motor. Es textos.py, y los textos son los mismos: compilar.ps1 los trae de motor/textos. */
final class Textos {
    /** El texto de ese nombre, completado con los cambios que se le piden al aire y con los datos. */
    static String decir(Context c, String clave, JSONObject cambios, JSONObject datos) {
        String texto = texto(c, clave);
        for (String otro : new String[] {"como", "motivo"}) if (datos.has(otro)) texto = texto.replace("{" + otro + "}", texto(c, datos.optString(otro))); // son nombres de otros textos
        if (cambios != null) {
            String que = enPalabras(c, cambios, false);
            texto = texto.replace("{que}", que).replace("{Que}", mayuscula(que)).replace("{quedo}", enPalabras(c, cambios, true));
        }
        for (Iterator<String> i = datos.keys(); i.hasNext(); ) {
            String nombre = i.next();
            texto = texto.replace("{" + nombre + "}", nombre.equals("para") ? cuando(c, datos.optLong(nombre), System.currentTimeMillis() / 1000) : datos.optString(nombre));
        }
        return datos.optBoolean("celular") ? texto + " " + texto(c, "por_celular") : texto;
    }

    /** Como orden, «encender en frío a 22°». Como resultado, «encendido en frío a 22°». */
    static String enPalabras(Context c, JSONObject cambios, boolean quedo) {
        StringBuilder t = new StringBuilder();
        if (cambios.has("encendido")) t.append(texto(c, cambios.optBoolean("encendido") ? quedo ? "encendido" : "encender" : quedo ? "apagado" : "apagar"));
        for (String nombre : new String[] {"modo", "deseada", "ventilador", "dormir"}) if (cambios.has(nombre)) {
            String clave = nombre.equals("deseada") ? nombre : nombre + "_" + cambios.optString(nombre);
            if (t.length() > 0) t.append(' ');
            t.append(texto(c, t.length() > 0 || quedo ? clave : "poner_" + clave).replace("{n}", cambios.optString(nombre)));
        }
        return t.toString().replace(" °C", "°"); // en la pantalla los grados van sin la C
    }

    /** «hoy a las 01:00», «mañana a las 01:00» o «vie 25-12 a las 01:00». */
    static String cuando(Context c, long momento, long ahora) {
        LocalDate dia = Horario.local(momento).toLocalDate();
        long dias = ChronoUnit.DAYS.between(Horario.local(ahora).toLocalDate(), dia);
        return texto(c, dias == 0 ? "hoy" : dias == 1 ? "manana" : "otro_dia").replace("{hora}", Horario.hora(momento))
                .replace("{dia}", texto(c, "dias").split(",")[dia.getDayOfWeek().getValue() - 1])
                .replace("{d}", dos(dia.getDayOfMonth())).replace("{m}", dos(dia.getMonthValue()));
    }

    /** «0» es lunes y «6» domingo, como en el motor. */
    static String repite(String dias, String todos, String laborales, String finde, String cortos) {
        if (dias.equals("0123456")) return todos;
        if (dias.equals("01234")) return laborales;
        if (dias.equals("56")) return finde;
        StringBuilder t = new StringBuilder();
        for (char d : dias.toCharArray()) t.append(t.length() == 0 ? "" : ", ").append(cortos.split(",")[d - '0']);
        return mayuscula(t.toString());
    }

    static String mayuscula(String texto) { return texto.substring(0, 1).toUpperCase() + texto.substring(1); }
    static String dos(int n) { return n < 10 ? "0" + n : "" + n; }

    private static String texto(Context c, String nombre) { return c.getString(c.getResources().getIdentifier(nombre, "string", c.getPackageName())); }
}
