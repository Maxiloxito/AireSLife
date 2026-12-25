package aire;

import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Cuándo toca un horario. Es horario.py: los momentos son segundos UTC, y las horas, las del celular. */
final class Horario {
    private static final int MINIMO = 10 * 60, MUCHOS = 6, SEMANA = 8 * 86400;

    final String hora, dias, fecha; // sin días, es una sola vez y tiene fecha
    final Boolean enciende; // null si solo cambia otra cosa, como la temperatura

    Horario(String hora, String dias, String fecha, Boolean enciende) {
        this.hora = hora;
        this.dias = dias;
        this.fecha = fecha;
        this.enciende = enciende;
    }

    /** Los momentos en que toca, después de `desde` y hasta `hasta`. */
    List<Long> ocurrencias(long desde, long hasta) {
        List<Long> todas = new ArrayList<>();
        LocalDate ultimo = fecha != null ? LocalDate.parse(fecha) : local(hasta).toLocalDate();
        for (LocalDate d = fecha != null ? ultimo : local(desde).toLocalDate(); !d.isAfter(ultimo); d = d.plusDays(1)) {
            if (fecha == null && dias.indexOf('0' + d.getDayOfWeek().getValue() - 1) < 0) continue;
            long t = d.atTime(LocalTime.parse(hora)).atZone(ZoneId.systemDefault()).toEpochSecond();
            if (desde < t && t <= hasta) todas.add(t);
        }
        return todas;
    }

    /** La próxima, o null si no queda ninguna. */
    Long proxima(long ahora) {
        List<Long> todas = ocurrencias(ahora, ahora + SEMANA);
        return todas.isEmpty() ? null : todas.get(0);
    }

    static LocalDateTime local(long momento) { return LocalDateTime.ofInstant(Instant.ofEpochSecond(momento), ZoneId.systemDefault()); }

    static String hora(long momento) { return local(momento).toLocalTime().truncatedTo(ChronoUnit.MINUTES).toString(); }

    /** Si los horarios lo harían partir muy seguido, el nombre del consejo y su dato: la hora, o cuántas veces. */
    static String[] consejo(List<Horario> activos, long ahora) {
        List<long[]> momentos = new ArrayList<>();
        for (Horario h : activos) if (h.enciende != null) for (long t : h.ocurrencias(ahora, ahora + SEMANA)) momentos.add(new long[] {t, h.enciende ? 1 : 0});
        Collections.sort(momentos, (a, b) -> a[0] != b[0] ? Long.compare(a[0], b[0]) : Long.compare(a[1], b[1]));
        List<Long> encendidos = new ArrayList<>();
        long antes = 0, estaba = -1;
        for (long[] m : momentos) {
            if (m[1] == estaba) continue; // ya estaba así: no parte de nuevo
            if (m[0] - antes < MINIMO) return new String[] {m[1] == 1 ? "descansa_poco" : "anda_poco", hora(m[0])};
            if (m[1] == 1) encendidos.add(m[0]);
            antes = m[0];
            estaba = m[1];
        }
        int veces = 0;
        for (long t : encendidos) {
            int cuantas = 0;
            for (long otro : encendidos) if (t <= otro && otro < t + 86400) cuantas++;
            veces = Math.max(veces, cuantas);
        }
        return veces < MUCHOS ? null : new String[] {"enciende_mucho", "" + veces};
    }
}
