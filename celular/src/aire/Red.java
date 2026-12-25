package aire;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import java.io.IOException;
import java.net.Inet4Address;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/** El Wi-Fi de la casa, y quién contesta en él. */
final class Red {
    static final class SinWifi extends IOException { }

    private final ConnectivityManager redes;
    private volatile Network wifi;

    Red(Context contexto) { redes = contexto.getSystemService(ConnectivityManager.class); }

    /** Se elige a mano: si el Wi-Fi se queda sin internet, Android mandaría todo por los datos del celular. */
    Network actual() throws SinWifi {
        Network esta = wifi;
        if (esta != null) return esta;
        for (Network una : redes.getAllNetworks()) {
            NetworkCapabilities c = redes.getNetworkCapabilities(una);
            if (c != null && c.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
                    && (c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || c.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))) return wifi = una;
        }
        throw new SinWifi();
    }

    /** Algo no contestó: el celular puede haber cambiado de red, así que la próxima vez se elige de nuevo. */
    void olvidar() { wifi = null; }

    Socket conectar(String direccion, int puerto, int plazo) throws IOException {
        Socket s = actual().getSocketFactory().createSocket();
        try { s.connect(new InetSocketAddress(direccion, puerto), plazo); }
        catch (IOException e) {
            s.close();
            olvidar();
            throw e;
        }
        return s;
    }

    /** Cómo empiezan las direcciones de esta red, como «192.168.1.». Con eso basta para saber si es la de la casa. */
    List<String> comienzos() throws SinWifi {
        LinkProperties datos = redes.getLinkProperties(actual());
        List<String> todos = new ArrayList<>();
        for (LinkAddress mia : datos == null ? Collections.<LinkAddress>emptyList() : datos.getLinkAddresses()) {
            String ip = mia.getAddress().getHostAddress();
            if (mia.getAddress() instanceof Inet4Address) todos.add(ip.substring(0, ip.lastIndexOf('.') + 1));
        }
        return todos;
    }

    /** Las direcciones de esta red donde algo contesta en esa puerta. Demora entre dos y cinco segundos. */
    synchronized List<String> buscar(int puerto) throws SinWifi {
        Network red = actual();
        List<String> hallados = Collections.synchronizedList(new ArrayList<>());
        ExecutorService grupo = Executors.newFixedThreadPool(127);
        for (String comienzo : comienzos()) for (int n = 1; n < 255; n++) { // shortcut: redes de 254 direcciones, la normal en una casa
            String otra = comienzo + n;
            grupo.execute(() -> {
                try (Socket s = red.getSocketFactory().createSocket()) {
                    s.connect(new InetSocketAddress(otra, puerto), 800);
                    hallados.add(otra);
                } catch (IOException e) { } // ahí no hay nadie
            });
        }
        grupo.shutdown();
        try { grupo.awaitTermination(5, TimeUnit.SECONDS); }
        catch (InterruptedException e) { Thread.currentThread().interrupt(); }
        return new ArrayList<>(hallados);
    }
}
