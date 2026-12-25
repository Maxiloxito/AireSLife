package aire;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

/**
 * Despierta al celular para cumplir los horarios. También cuando se enciende, y si cambia la hora o se actualiza la app, porque
 * ahí Android borra las alarmas.
 */
public final class Despertador extends BroadcastReceiver {
    private static final String TRABAJO = "trabajo", AVISOS = "avisos";
    private static PowerManager.WakeLock despierto;

    @Override public void onReceive(Context c, Intent por) {
        if (!Motor.de(c).hayHorarios()) return;
        despierto(c).acquire(5 * 60_000); // con la pantalla apagada, el celular se volvería a dormir en cuanto esto termine
        try { c.startForegroundService(new Intent(c, Trabajo.class)); }
        catch (IllegalStateException e) { trabajar(c, goAsync()::finish); } // Android 12, si la persona le quitó las alarmas exactas: alcanza para un intento
    }

    private static void trabajar(Context c, Runnable alTerminar) {
        new Thread(() -> {
            try { synchronized (Despertador.class) { Motor.de(c).despertar(); } } // si suenan dos alarmas juntas, una después de la otra
            finally {
                alTerminar.run();
                if (despierto(c).isHeld()) despierto(c).release();
            }
        }).start();
    }

    private static PowerManager.WakeLock despierto(Context c) {
        synchronized (TRABAJO) {
            if (despierto == null) despierto = c.getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "aire:horario");
            return despierto;
        }
    }

    /** Mientras cumple un horario. Android exige que se vea, con una notificación que casi nunca alcanza a aparecer. */
    public static final class Trabajo extends Service {
        @Override public int onStartCommand(Intent por, int banderas, int numero) {
            Notification n = notificacion(this, TRABAJO, getString(R.string.cumpliendo));
            if (Build.VERSION.SDK_INT >= 29) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE);
            else startForeground(1, n);
            trabajar(this, () -> stopSelf(numero));
            return START_NOT_STICKY; // si algo lo interrumpe, la próxima alarma ya está puesta
        }

        @Override public IBinder onBind(Intent por) { return null; }
    }

    /** En segundos. La de la hora es como la de un reloj despertador: Android la cumple aunque el celular esté dormido, y muestra su ícono. */
    static void poner(Context c, long hora, long antes) {
        AlarmManager alarmas = c.getSystemService(AlarmManager.class);
        boolean exactas = Build.VERSION.SDK_INT < 31 || alarmas.canScheduleExactAlarms();
        PendingIntent aLaHora = alSonar(c, 1), previa = alSonar(c, 2);
        if (hora == Long.MAX_VALUE) alarmas.cancel(aLaHora);
        else if (exactas) alarmas.setAlarmClock(new AlarmManager.AlarmClockInfo(hora * 1000, abrir(c)), aLaHora);
        else alarmas.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, hora * 1000, aLaHora);
        if (antes == Long.MAX_VALUE) alarmas.cancel(previa);
        else if (exactas) alarmas.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, antes * 1000, previa);
        else alarmas.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, antes * 1000, previa);
    }

    static void avisar(Context c, String texto) { c.getSystemService(NotificationManager.class).notify(2, notificacion(c, AVISOS, texto)); }

    private static PendingIntent alSonar(Context c, int cual) { return PendingIntent.getBroadcast(c, cual, new Intent(c, Despertador.class), PendingIntent.FLAG_IMMUTABLE); }
    private static PendingIntent abrir(Context c) { return PendingIntent.getActivity(c, 0, new Intent(c, Principal.class), PendingIntent.FLAG_IMMUTABLE); }

    private static Notification notificacion(Context c, String canal, String texto) {
        NotificationManager n = c.getSystemService(NotificationManager.class);
        n.createNotificationChannel(new NotificationChannel(TRABAJO, c.getString(R.string.canal_trabajo), NotificationManager.IMPORTANCE_LOW));
        n.createNotificationChannel(new NotificationChannel(AVISOS, c.getString(R.string.canal_avisos), NotificationManager.IMPORTANCE_HIGH));
        return new Notification.Builder(c, canal).setSmallIcon(R.drawable.icono_frio).setColor(c.getColor(R.color.icono)).setContentTitle(c.getString(R.string.app)).setContentText(texto)
                .setStyle(new Notification.BigTextStyle().bigText(texto)).setContentIntent(abrir(c)).setAutoCancel(true).build();
    }
}
