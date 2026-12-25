package aire;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Lo que se puede comprobar sin un celular. compilar.ps1 no arma la app si algo de esto falla. */
final class Pruebas {
    public static void main(String[] nada) {
        // Los mismos ejemplos de motor/probar.py: los dos lados tienen que sacar igual estas cuentas.
        igual("404 936", Pc.numero(new byte[32], lleno(1), lleno(2)));
        igual("007fff", Pc.hex(Pc.bytes("007fff")));
        horarios();

        igual("Todos los días", repite("0123456"));
        igual("De lunes a viernes", repite("01234"));
        igual("Sábado y domingo", repite("56"));
        igual("Lun, mié, dom", repite("026"));

        igual(0xFF2A3F80, Tonos.fondo(16));
        igual(0xFF2A3F80, Tonos.fondo(5)); // más frío que la escala, el mismo color de la punta
        igual(0xFF782538, Tonos.fondo(40));
        igual(0xFF185C4E, Tonos.fondo(23)); // justo en el límite entre dos tramos
        System.out.println("BIEN  las cuentas de la app");
    }

    private static void horarios() {
        long noche = momento("2026-12-24T22:00"); // un jueves
        igual(momento("2026-12-25T01:00"), new Horario("01:00", "0123456", null, true).proxima(noche));
        igual(momento("2026-12-28T01:00"), new Horario("01:00", "0", null, true).proxima(noche)); // solo los lunes
        igual(momento("2026-12-25T01:00"), new Horario("01:00", "", "2026-12-25", true).proxima(noche));
        igual(null, new Horario("01:00", "", "2026-12-24", true).proxima(noche)); // de una sola vez, y ya pasó
        igual(3, new Horario("01:00", "0123456", null, true).ocurrencias(momento("2026-12-22T01:00"), momento("2026-12-25T01:00")).size()); // sin la del comienzo, con la del final

        igual(null, consejo(noche, "01:00", "01:10", "01:20", "06:00")); // con 10 minutos alcanza
        igual("descansa_poco 01:09", consejo(noche, "00:00", "01:00", "01:09", "06:00"));
        igual("anda_poco 01:05", consejo(noche, "01:00", "01:05"));
        igual("descansa_poco 00:05", consejo(noche, "00:05", "23:58")); // también de un día para otro
        igual(null, consejo(noche, "01:00", "02:00", "05:00", "06:00")); // una hora encendido y tres apagado
        igual("enciende_mucho 6", consejo(noche, "00:00", "00:45", "02:00", "02:45", "04:00", "04:45", "06:00", "06:45", "08:00", "08:45", "10:00", "10:45"));
    }

    /** Enciende a la primera hora, apaga a la segunda, y así. */
    private static String consejo(long ahora, String... horas) {
        List<Horario> todos = new ArrayList<>(Arrays.asList(new Horario("01:00", "0123456", null, null))); // este solo cambia la temperatura
        for (int i = 0; i < horas.length; i++) todos.add(new Horario(horas[i], "0123456", null, i % 2 == 0));
        String[] r = Horario.consejo(todos, ahora);
        return r == null ? null : r[0] + " " + r[1];
    }

    private static Long momento(String cuando) { return LocalDateTime.parse(cuando).atZone(ZoneId.systemDefault()).toEpochSecond(); }
    private static String repite(String dias) { return Textos.repite(dias, "Todos los días", "De lunes a viernes", "Sábado y domingo", "lun,mar,mié,jue,vie,sáb,dom"); }

    private static byte[] lleno(int valor) {
        byte[] b = new byte[16];
        Arrays.fill(b, (byte) valor);
        return b;
    }

    private static void igual(Object esperado, Object salio) {
        if (!java.util.Objects.equals(esperado, salio)) throw new AssertionError("esperaba " + esperado + " y salió " + salio);
    }
}
