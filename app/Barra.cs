using System;
using System.Collections.Generic;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;
using Microsoft.Win32;

namespace Aire
{
    /// <summary>Lo que va sobre la barra de tareas, junto al reloj: la temperatura de la habitación y la pedida.</summary>
    class Barra : Window
    {
        [StructLayout(LayoutKind.Sequential)]
        public struct Marco { public int Izquierda, Arriba, Derecha, Abajo; }

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr FindWindow(string clase, string nombre);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr FindWindowEx(IntPtr madre, IntPtr despues, string clase, string nombre);
        [DllImport("user32.dll")]
        static extern bool GetWindowRect(IntPtr ventana, out Marco marco);
        [DllImport("user32.dll")]
        static extern bool SetWindowPos(IntPtr ventana, IntPtr despues, int x, int y, int ancho, int alto, uint opciones);
        [DllImport("user32.dll")]
        static extern int GetWindowLong(IntPtr ventana, int indice);
        [DllImport("user32.dll")]
        static extern int SetWindowLong(IntPtr ventana, int indice, int valor);
        [DllImport("user32.dll")]
        static extern IntPtr GetWindow(IntPtr ventana, uint cual);

        const int Estilo = -20, SiempreVisible = 0x8, SinActivar = 0x08000000, SinBoton = 0x80;
        const uint NoTamano = 0x1, NoMover = 0x2, NoOrden = 0x4, NoActivar = 0x10;

        readonly DispatcherTimer reloj = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(400) };
        readonly Rotulo rotulo;
        readonly Button boton;
        IntPtr yo;
        Marco lugar;

        public Barra(Action alTocar, ResourceDictionary recursos)
        {
            Title = Idioma.T("Aire en la barra de tareas");
            WindowStyle = WindowStyle.None;
            ResizeMode = ResizeMode.NoResize;
            AllowsTransparency = true;
            Background = null;
            ShowInTaskbar = ShowActivated = false;
            Topmost = true;
            Width = 104;
            Height = 48;
            FontFamily = new FontFamily("Bahnschrift, Segoe UI");
            rotulo = new Rotulo { Viento = (Geometry)recursos["IconoVentilar"] };
            boton = new Button { Style = (Style)recursos["EnBarra"], Content = rotulo, Focusable = false };
            boton.Click += delegate { alTocar(); };
            Content = boton;

            var ayuda = new WindowInteropHelper(this) { Owner = FindWindow("Shell_TrayWnd", null) }; // así queda siempre encima de la barra
            yo = ayuda.EnsureHandle();
            SetWindowLong(yo, Estilo, GetWindowLong(yo, Estilo) | SinActivar | SinBoton);
            Ubicar();
            reloj.Tick += delegate { Ubicar(); };
            reloj.Start();
            Closed += delegate { reloj.Stop(); };
        }

        /// <summary>Dónde quedó, en píxeles de la pantalla. El panel se abre justo arriba.</summary>
        public Marco Lugar { get { return lugar; } }

        public double Escala { get { return VisualTreeHelper.GetDpi(this).DpiScaleX; } }

        // shortcut: con más de diez programas abiertos puede tapar un botón de la barra; si molesta, correrla a la izquierda
        void Ubicar()
        {
            IntPtr tareas = FindWindow("Shell_TrayWnd", null), bandeja = FindWindowEx(tareas, IntPtr.Zero, "TrayNotifyWnd", null);
            Marco t, b;
            if (!GetWindowRect(tareas, out t) || !GetWindowRect(bandeja, out b)) return;
            // Con un video o un juego a pantalla completa, Windows saca la barra de encima. Esto se va con ella.
            bool visible = (GetWindowLong(tareas, Estilo) & SiempreVisible) != 0;
            if (visible && !IsVisible) Show();
            if (!visible && IsVisible) Hide();
            Height = (t.Abajo - t.Arriba) / Escala;
            int ancho = (int)(Width * Escala), x = b.Izquierda - ancho;
            if (x != lugar.Izquierda || t.Arriba != lugar.Arriba)
                SetWindowPos(yo, IntPtr.Zero, x, t.Arriba, 0, 0, NoTamano | NoOrden | NoActivar);
            lugar = new Marco { Izquierda = x, Arriba = t.Arriba, Derecha = b.Izquierda, Abajo = t.Abajo };
            for (var h = GetWindow(yo, 3); h != IntPtr.Zero; h = GetWindow(h, 3)) // si la barra le quedó encima, vuelve arriba
                if (h == tareas) SetWindowPos(yo, new IntPtr(-1), 0, 0, 0, 0, NoTamano | NoMover | NoActivar);
        }

        public void Mostrar(Estado estado, Func<string, object> ver, bool aviso, string resumen)
        {
            rotulo.Mostrar(estado, ver, aviso);
            boton.ToolTip = resumen;
            AutomationProperties.SetName(boton, "Aire. " + resumen);
        }
    }

    /// <summary>Lo que se dibuja en la barra: dos números unidos por una línea que baja o sube del uno al otro.</summary>
    class Rotulo : FrameworkElement
    {
        public Geometry Viento;
        int ambiente, pedida;
        bool encendido, ventilando, aviso;
        string texto = "";

        public void Mostrar(Estado estado, Func<string, object> ver, bool hayAviso)
        {
            aviso = hayAviso;
            texto = estado == null ? Idioma.T("Conectando") : !estado.conectado ? Idioma.T("Conectar aire") : estado.responde ? null : Idioma.T("Sin señal");
            if (texto == null)
            {
                ambiente = Convert.ToInt32(ver("ambiente"));
                pedida = Convert.ToInt32(ver("deseada"));
                encendido = (bool)ver("encendido");
                ventilando = (string)ver("modo") == "fan";
            }
            InvalidateVisual();
        }

        protected override void OnRender(DrawingContext dc)
        {
            bool claro = Equals(Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "SystemUsesLightTheme", 0), 1);
            Color tinta = claro ? Color.FromRgb(0x1C, 0x1A, 0x18) : Color.FromRgb(0xFF, 0xF8, 0xF0);
            Func<double, Color> tono = g => claro ? Tonos.Fondo(g) : Tonos.Luz(g);
            double medio = ActualHeight / 2, ancho = ActualWidth;
            if (aviso) dc.DrawEllipse(new SolidColorBrush(Color.FromRgb(0xFF, 0xB0, 0x4D)), null, new Point(ancho - 7, medio - 13), 3.5, 3.5);
            if (texto != null)
            {
                var t = Letra(texto, 13, tinta);
                dc.DrawText(t, new Point((ancho - t.Width) / 2, medio - t.Height / 2));
                return;
            }
            Color a = encendido ? tono(ambiente) : tinta, b = encendido ? tono(pedida) : tinta;
            double baja = Math.Max(-2.5, Math.Min(2.5, (ambiente - pedida) * 0.5)); // la habitación va más arriba si está más caliente
            if (ventilando || !encendido) baja = 0;
            FormattedText izquierda = Letra(ambiente + "°", 18, a), derecha = Letra(pedida + "°", 18, b);
            Escribir(dc, izquierda, 12, medio - baja, 1);
            if (ventilando)
            {
                dc.PushTransform(new TranslateTransform(ancho - 38, medio - 10));
                dc.DrawGeometry(null, Trazo(tinta, encendido ? 1 : 0.55), Viento);
                dc.Pop();
                return;
            }
            double x1 = 12 + izquierda.Width + 6, x2 = ancho - 12 - derecha.Width - 7, quiebre = (x2 - x1 - 7) / 2;
            var linea = new StreamGeometry();
            using (var g = linea.Open())
            {
                g.BeginFigure(new Point(x1, medio - baja), false, false);
                g.PolyLineTo(new[] { new Point(x1 + quiebre, medio - baja), new Point(x2 - quiebre, medio + baja), new Point(x2, medio + baja) }, true, true);
            }
            dc.DrawGeometry(null, Trazo(tinta, encendido ? 0.8 : 0.3), linea);
            Escribir(dc, derecha, ancho - 12 - derecha.Width, medio + baja, encendido ? 1 : 0.55);
        }

        static Pen Trazo(Color color, double opacidad)
        {
            return new Pen(new SolidColorBrush(color) { Opacity = opacidad }, 1.5) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round, LineJoin = PenLineJoin.Round };
        }

        static void Escribir(DrawingContext dc, FormattedText texto, double x, double medio, double opacidad)
        {
            dc.PushOpacity(opacidad);
            dc.DrawText(texto, new Point(x, medio - texto.Baseline + 6.4)); // 6,4: media altura de un número de 18
            dc.Pop();
        }

        FormattedText Letra(string texto, double tamano, Color color)
        {
            return new FormattedText(texto, CultureInfo.CurrentCulture, FlowDirection.LeftToRight, new Typeface(new FontFamily("Bahnschrift, Segoe UI"), FontStyles.Normal, FontWeights.Normal, FontStretches.Normal), tamano, new SolidColorBrush(color), VisualTreeHelper.GetDpi(this).PixelsPerDip);
        }
    }
}
