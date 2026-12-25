package aire;

import java.io.Closeable;
import java.io.DataInputStream;
import java.io.IOException;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.Mac;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/**
 * Una conversación con el aire por el Wi-Fi, con el protocolo 3.5 de Tuya: lo mismo que hace tinytuya en el PC. No usa nada de
 * Android, para poder probarla en el PC. Si algo no calza, lanza un error y hay que empezar otra.
 */
final class Tuya implements Closeable {
    private static final int EMPEZAR = 3, RESPONDER = 4, TERMINAR = 5, ORDEN = 13, CONSULTA = 16; // cómo numera Tuya cada mensaje
    private static final int CABEZA = 18, SELLO = 16, AZAR = 12, FINAL = 4;
    private static final byte[] VERSION = Arrays.copyOf("3.5".getBytes(StandardCharsets.US_ASCII), 15);

    private final Socket red;
    private final DataInputStream llega;
    private byte[] llave;
    private int numero;

    /** Los dos comprueban que el otro tiene la clave, sin mandarla, y acuerdan una llave solo para esta conversación. */
    Tuya(Socket red, String clave) throws IOException {
        this.red = red;
        llega = new DataInputStream(red.getInputStream());
        byte[] propia = llave = clave.getBytes(StandardCharsets.UTF_8), mio = azar(16);
        mandar(EMPEZAR, mio);
        byte[] r = recibir(RESPONDER);
        if (r == null || r.length < 48 || !MessageDigest.isEqual(firmar(propia, mio), Arrays.copyOfRange(r, 16, 48))) throw new IOException("No tiene la clave del aire.");
        byte[] suyo = Arrays.copyOf(r, 16), mezcla = new byte[16];
        mandar(TERMINAR, firmar(propia, suyo));
        for (int i = 0; i < 16; i++) mezcla[i] = (byte) (mio[i] ^ suyo[i]);
        llave = Arrays.copyOf(cifrar(Cipher.ENCRYPT_MODE, propia, Arrays.copyOf(mio, AZAR), null, mezcla), 16);
    }

    /** Lo que el aire informa en este momento, en JSON: {"dps":{"1":true,…}}. */
    String leer() throws IOException {
        while (llega.available() > 0) recibir(0); // lo que quedó sin leer es viejo
        mandar(CONSULTA, "{}".getBytes(StandardCharsets.UTF_8));
        for (int i = 0; i < 5; i++) { // un aviso suelto puede llegar antes que la respuesta
            byte[] r = recibir(CONSULTA);
            if (r != null) return new String(r, StandardCharsets.UTF_8);
        }
        throw new IOException("El aire no contestó lo que se le preguntó.");
    }

    /** Manda una orden, como {"1":false}. Que llegue no significa que la cumpla: hay que leer cómo quedó. */
    void ordenar(String datos) throws IOException {
        byte[] orden = ("{\"protocol\":5,\"t\":" + System.currentTimeMillis() / 1000 + ",\"data\":{\"dps\":" + datos + "}}").getBytes(StandardCharsets.UTF_8);
        mandar(ORDEN, ByteBuffer.allocate(VERSION.length + orden.length).put(VERSION).put(orden).array());
    }

    @Override public void close() throws IOException { red.close(); }

    private void mandar(int tipo, byte[] texto) throws IOException {
        byte[] azar = azar(AZAR), cabeza = ByteBuffer.allocate(CABEZA).putInt(0x6699).putShort((short) 0).putInt(++numero).putInt(tipo).putInt(AZAR + texto.length + SELLO).array();
        byte[] cifrado = cifrar(Cipher.ENCRYPT_MODE, llave, azar, cabeza, texto);
        red.getOutputStream().write(ByteBuffer.allocate(CABEZA + AZAR + cifrado.length + FINAL).put(cabeza).put(azar).put(cifrado).putInt(0x9966).array());
    }

    /** El próximo mensaje, o null si es de otro tipo. */
    private byte[] recibir(int tipo) throws IOException {
        byte[] cabeza = new byte[CABEZA];
        llega.readFully(cabeza);
        ByteBuffer c = ByteBuffer.wrap(cabeza);
        int marca = c.getInt(), suyo = c.getInt(10), largo = c.getInt(14);
        if (marca != 0x6699 || largo < AZAR + SELLO || largo > 10_000) throw new IOException("No es un equipo de Tuya con el protocolo 3.5.");
        byte[] resto = new byte[largo + FINAL];
        llega.readFully(resto);
        byte[] claro = cifrar(Cipher.DECRYPT_MODE, llave, Arrays.copyOf(resto, AZAR), cabeza, Arrays.copyOfRange(resto, AZAR, largo));
        return suyo != tipo || claro.length < 4 ? null : Arrays.copyOfRange(claro, 4, claro.length); // los primeros 4 son un código de respuesta
    }

    private static byte[] cifrar(int modo, byte[] llave, byte[] azar, byte[] cabeza, byte[] datos) throws IOException {
        try {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(modo, new SecretKeySpec(llave, "AES"), new GCMParameterSpec(8 * SELLO, azar));
            if (cabeza != null) c.updateAAD(cabeza, 4, CABEZA - 4);
            return c.doFinal(datos);
        } catch (GeneralSecurityException e) { throw new IOException(e); } // la clave no es la suya
    }

    private static byte[] firmar(byte[] llave, byte[] datos) throws IOException {
        try {
            Mac m = Mac.getInstance("HmacSHA256");
            m.init(new SecretKeySpec(llave, "HmacSHA256"));
            return m.doFinal(datos);
        } catch (GeneralSecurityException e) { throw new IOException(e); }
    }

    private static byte[] azar(int largo) {
        byte[] r = new byte[largo];
        new SecureRandom().nextBytes(r);
        return r;
    }
}
