package aire;

/** El color de cada temperatura, de índigo a los 16° a granate a los 32°. Son los del panel de Windows. */
final class Tonos {
    private static final int[] GRADOS = {16, 20, 23, 26, 29, 32};
    private static final int[] FONDOS = {0x2A3F80, 0x12536B, 0x185C4E, 0x6B4C17, 0x7F3D1E, 0x782538};
    private static final int[] LUCES = {0xBBC7FF, 0x9FE0F3, 0xA8ECCC, 0xFFDD94, 0xFFBE92, 0xFFA6B1};

    static int fondo(float g) { return mezclar(FONDOS, g); }
    static int luz(float g) { return mezclar(LUCES, g); }

    private static int mezclar(int[] colores, float g) {
        g = Math.max(GRADOS[0], Math.min(GRADOS[GRADOS.length - 1], g));
        int i = 0;
        while (g > GRADOS[i + 1]) i++;
        float p = (g - GRADOS[i]) / (GRADOS[i + 1] - GRADOS[i]);
        int color = 0xFF;
        for (int corrido = 16; corrido >= 0; corrido -= 8) {
            int a = colores[i] >> corrido & 0xFF, b = colores[i + 1] >> corrido & 0xFF;
            color = color << 8 | (int) (a + (b - a) * p);
        }
        return color;
    }
}
