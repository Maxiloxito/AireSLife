using System;
using System.Globalization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;

namespace Aire
{
    /// <summary>El color de cada temperatura, de índigo a los 16° a granate a los 32°.</summary>
    static class Tonos
    {
        static readonly double[] grados = { 16, 20, 23, 26, 29, 32 };
        static readonly string[] fondos = { "#2A3F80", "#12536B", "#185C4E", "#6B4C17", "#7F3D1E", "#782538" };
        static readonly string[] luces = { "#BBC7FF", "#9FE0F3", "#A8ECCC", "#FFDD94", "#FFBE92", "#FFA6B1" };

        public static Color Fondo(double g) { return Mezclar(fondos, g); }
        public static Color Luz(double g) { return Mezclar(luces, g); }

        static Color Mezclar(string[] colores, double g)
        {
            g = Math.Max(grados[0], Math.Min(grados[grados.Length - 1], g));
            int i = 0;
            while (g > grados[i + 1]) i++;
            Color a = (Color)ColorConverter.ConvertFromString(colores[i]), b = (Color)ColorConverter.ConvertFromString(colores[i + 1]);
            double p = (g - grados[i]) / (grados[i + 1] - grados[i]);
            return Color.FromRgb((byte)(a.R + (b.R - a.R) * p), (byte)(a.G + (b.G - a.G) * p), (byte)(a.B + (b.B - a.B) * p));
        }
    }

    /// <summary>
    /// El termómetro: a la izquierda la temperatura de la habitación y a la derecha la pedida, cada una a la altura de su grado.
    /// Hereda de Slider para que funcione con teclado y con lector de pantalla.
    /// </summary>
    public class Escala : Slider
    {
        const double Eje = 150, Arriba = 34, Abajo = 50;

        // Lo que se dibuja sigue de a poco a lo que se sabe: por eso se mueve suave.
        static readonly DependencyProperty AmbienteVisto = Vista("AmbienteVisto"), PedidaVista = Vista("PedidaVista"), Pulso = Vista("Pulso");
        static readonly Color Tinta = Color.FromRgb(0xFF, 0xF8, 0xF0);

        int ambiente;
        bool encendido, conMeta, bajando, pendiente, arrastrando, lista;

        static DependencyProperty Vista(string nombre)
        {
            return DependencyProperty.Register(nombre, typeof(double), typeof(Escala), new FrameworkPropertyMetadata(0.0, FrameworkPropertyMetadataOptions.AffectsRender));
        }

        public Escala()
        {
            Orientation = Orientation.Vertical;
            Cursor = Cursors.SizeNS;
            Template = null;
            ValueChanged += delegate { if (!arrastrando) Ir(PedidaVista, Value); };
        }

        public void Mostrar(int nuevoAmbiente, int pedida, bool estaEncendido, string modo, bool estaPendiente)
        {
            ambiente = nuevoAmbiente;
            encendido = estaEncendido;
            conMeta = modo != "fan";
            bajando = modo != "heat";
            Value = pedida;
            Ir(AmbienteVisto, Math.Max(15.4, Math.Min(31.6, ambiente))); // fuera de la escala, el número igual dice la verdad
            if (pendiente != estaPendiente)
            {
                pendiente = estaPendiente;
                BeginAnimation(Pulso, pendiente && SystemParameters.ClientAreaAnimation ? new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(1100)) { RepeatBehavior = RepeatBehavior.Forever } : null);
            }
            lista = true;
            InvalidateVisual();
        }

        void Ir(DependencyProperty cual, double hasta)
        {
            if (lista && (double)GetValue(cual) == hasta) return;
            BeginAnimation(cual, new DoubleAnimation(hasta, TimeSpan.FromMilliseconds(lista && SystemParameters.ClientAreaAnimation ? 420 : 0)) { EasingFunction = new QuinticEase() });
        }

        double Y(double grados)
        {
            return ActualHeight - Abajo - (grados - Minimum) * (ActualHeight - Arriba - Abajo) / (Maximum - Minimum);
        }

        protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
        {
            Focus();
            arrastrando = CaptureMouse();
            Seguir(e);
            e.Handled = true;
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            if (arrastrando) Seguir(e);
        }

        protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e)
        {
            ReleaseMouseCapture();
        }

        protected override void OnLostMouseCapture(MouseEventArgs e)
        {
            arrastrando = false;
            Ir(PedidaVista, Value);
        }

        protected override void OnMouseWheel(MouseWheelEventArgs e)
        {
            Value += Math.Sign(e.Delta);
            e.Handled = true;
        }

        void Seguir(MouseEventArgs e)
        {
            double g = Minimum + (ActualHeight - Abajo - e.GetPosition(this).Y) * (Maximum - Minimum) / (ActualHeight - Arriba - Abajo);
            g = Math.Max(Minimum, Math.Min(Maximum, g));
            Value = Math.Round(g);
            BeginAnimation(PedidaVista, new DoubleAnimation(g, TimeSpan.Zero)); // la marca va con el puntero; al soltar, se acomoda en su grado
        }

        protected override void OnRender(DrawingContext dc)
        {
            dc.DrawRectangle(Brushes.Transparent, null, new Rect(RenderSize)); // para que reciba el mouse en todo su tamaño
            if (!lista) return;
            double pedida = (double)GetValue(PedidaVista), yPedida = Y(pedida), yAmbiente = Y((double)GetValue(AmbienteVisto));
            Color luzAmbiente = Tonos.Luz(ambiente), luzPedida = Tonos.Luz(pedida);
            double fuerza = encendido ? 1 : 0.74;

            for (int g = (int)Minimum; g <= Maximum; g++)
            {
                double cerca = conMeta ? Math.Exp(-Math.Pow(g - pedida, 2) / 2.5) : 0; // las rayas se estiran al pasar la marca
                dc.DrawLine(new Pen(Pincel(Tinta, 0.34 + 0.4 * cerca), 1.2), new Point(Eje - 5, Y(g)), new Point(Eje + 5 + 9 * cerca, Y(g)));
            }

            // Lo que le falta a la habitación para llegar. Solo si el aire está trabajando hacia allá.
            if (encendido && conMeta && (bajando ? yAmbiente < yPedida : yAmbiente > yPedida))
            {
                double y1 = Math.Min(yAmbiente, yPedida), y2 = Math.Max(yAmbiente, yPedida);
                var camino = new LinearGradientBrush(bajando ? luzAmbiente : luzPedida, bajando ? luzPedida : luzAmbiente, 90);
                dc.DrawRoundedRectangle(camino, null, new Rect(Eje - 3, y1, 6, y2 - y1), 3, 3);
            }

            dc.DrawLine(new Pen(Pincel(luzAmbiente, 1), 2), new Point(Eje - 24, yAmbiente), new Point(Eje, yAmbiente));
            dc.DrawEllipse(Pincel(luzAmbiente, 1), null, new Point(Eje, yAmbiente), 4.5, 4.5);
            Numero(dc, ambiente + "°", Idioma.T("en la habitación"), yAmbiente, luzAmbiente, true, 1);

            if (!conMeta)
            {
                Numero(dc, "", Idioma.T("Sin temperatura\nal ventilar"), Y(22), Tinta, false, 0.8);
                return;
            }
            dc.PushOpacity(fuerza);
            dc.DrawLine(new Pen(Pincel(luzPedida, 1), 2), new Point(Eje, yPedida), new Point(Eje + 24, yPedida));
            dc.Pop();
            if (pendiente) // hueca hasta que el aire confirma
            {
                double p = (double)GetValue(Pulso);
                dc.DrawEllipse(null, new Pen(Pincel(luzPedida, 0.7 * (1 - p)), 1.5), new Point(Eje, yPedida), 9 + 9 * p, 9 + 9 * p);
                dc.DrawEllipse(Pincel(Tonos.Fondo(ambiente), 1), new Pen(Pincel(luzPedida, 1), 2), new Point(Eje, yPedida), 8, 8);
            }
            else
            {
                dc.DrawEllipse(Pincel(Tonos.Fondo(ambiente), 1), null, new Point(Eje, yPedida), 9, 9);
                dc.DrawEllipse(Pincel(luzPedida, fuerza), null, new Point(Eje, yPedida), 9, 9);
            }
            Numero(dc, Math.Round(pedida) + "°", encendido ? Idioma.T("pedidos") : Idioma.T("al encender"), yPedida, luzPedida, false, fuerza);
        }

        void Numero(DrawingContext dc, string numero, string leyenda, double y, Color color, bool izquierda, double fuerza)
        {
            FormattedText n = Letra(numero, 58, FontWeights.Light, color), l = Letra(leyenda, 13.5, FontWeights.Normal, Tinta);
            double borde = Eje + (izquierda ? -32 : 32);
            dc.PushOpacity(fuerza);
            dc.DrawText(n, new Point(izquierda ? borde - n.Width : borde, y - n.Baseline + 20.5)); // 20,5: media altura de un número de 58
            dc.DrawText(l, new Point(izquierda ? borde - l.Width - 2 : borde + 2, numero == "" ? y - l.Height / 2 : y + 27));
            dc.Pop();
        }

        FormattedText Letra(string texto, double tamano, FontWeight peso, Color color)
        {
            return new FormattedText(texto, CultureInfo.CurrentCulture, FlowDirection.LeftToRight, new Typeface(FontFamily, FontStyles.Normal, peso, FontStretches.Normal), tamano, new SolidColorBrush(color), VisualTreeHelper.GetDpi(this).PixelsPerDip);
        }

        static Brush Pincel(Color color, double opacidad)
        {
            return new SolidColorBrush(color) { Opacity = opacidad };
        }
    }
}
