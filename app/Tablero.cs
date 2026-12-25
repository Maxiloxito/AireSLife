using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Shapes;
using System.Windows.Threading;
using System.Xml.Linq;
using Microsoft.Win32;

namespace Aire
{
    /// <summary>El panel que se abre desde la barra de tareas. Lo que se ve está en Tablero.xaml.</summary>
    class Tablero
    {
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern uint RegisterWindowMessage(string nombre);
        [DllImport("user32.dll")]
        static extern bool SetWindowPos(IntPtr ventana, IntPtr despues, int x, int y, int ancho, int alto, uint opciones);
        [DllImport("user32.dll")]
        static extern short GetAsyncKeyState(int boton);
        [DllImport("user32.dll")]
        static extern IntPtr GetForegroundWindow();

        const string Inicio = @"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run";

        /// <summary>El que está en pantalla. Al cambiar de idioma se hace otro.</summary>
        public static Tablero Actual;

        readonly Window ventana;
        readonly SolidColorBrush color = new SolidColorBrush(Color.FromRgb(0x4A, 0x46, 0x43));
        readonly DispatcherTimer reloj = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
        readonly DispatcherTimer espera = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(500) };
        readonly DispatcherTimer fuera = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(50) };
        readonly Dictionary<string, string> encendidoEn = new Dictionary<string, string>
        {
            { "cool", Idioma.T("Encendido en frío") }, { "heat", Idioma.T("Encendido en calor") }, { "dry", Idioma.T("Encendido en seco") }, { "fan", Idioma.T("Encendido en ventilación") }, { "auto", Idioma.T("Encendido en automático") }
        };
        readonly Dictionary<string, object> pedidos = new Dictionary<string, object>(); // lo que pidió la persona y el aire todavía no confirma
        Barra barra;
        Estado estado;
        Horario editando;
        string pagina = "Principal", paso = "Codigo", mensaje, horariosVistos, celularesVistos;
        DateTime mensajeHasta, inicio = DateTime.Now;
        bool abierto, mostrando, enviando, leyendo;
        int avisoVisto; // recién cerrado: una lectura que venía en camino todavía lo trae
        int vueltas, intento, grados = 22;

        public Tablero()
        {
            var diseno = XDocument.Load(Assembly.GetExecutingAssembly().GetManifestResourceStream("Tablero.xaml"));
            foreach (var a in diseno.Descendants().Attributes())
                if (new[] { "Text", "Content", "ToolTip", "AutomationProperties.Name" }.Contains(a.Name.LocalName)) a.Value = Idioma.T(a.Value);
            ventana = (Window)XamlReader.Load(diseno.CreateReader());
            ventana.Tag = color; // un solo pincel: al cambiarlo, cambia todo lo que lo usa
            ventana.Deactivated += delegate { AlSalir(); };
            // Si se abrió sin quedar al frente, la ventana igual se cree activa y nadie le avisa de un clic en otra parte: hay que mirar el mouse.
            IntPtr yo = new WindowInteropHelper(ventana).EnsureHandle();
            fuera.Tick += delegate { if (HuboClic() && GetForegroundWindow() != yo && !ventana.IsMouseOver) AlSalir(); };
            ventana.PreviewKeyDown += AlTeclear;
            uint barraNueva = RegisterWindowMessage("TaskbarCreated"); // Windows lo avisa si la barra de tareas se reinicia
            HwndSource.FromHwnd(yo).AddHook((IntPtr h, int m, IntPtr w, IntPtr l, ref bool hecho) =>
            {
                if (m == barraNueva) PonerBarra();
                return IntPtr.Zero;
            });

            var escala = De<Escala>("Escala");
            escala.ValueChanged += delegate { Pedir("deseada", (int)escala.Value); };
            De<Button>("Mas").Click += delegate { escala.Value++; };
            De<Button>("Menos").Click += delegate { escala.Value--; };
            De<Button>("Encender").Click += delegate { Pedir("encendido", !(bool)Ver("encendido")); };
            De<Opciones>("Modo").AlElegir += v => Pedir("modo", v);
            De<Opciones>("Ventilador").AlElegir += v => Pedir("ventilador", v);
            Al(De<CheckBox>("Dormir"), v => Pedir("dormir", v));
            De<Button>("Entendido").Click += async delegate
            {
                avisoVisto = estado.avisos.Max(a => a.id);
                Mostrar();
                try { await Motor.Pedir<object>("/visto", new { id = avisoVisto }); }
                catch (Exception) { } // el motor se detuvo justo ahora: a lo más, saldrá una vez más
            };
            espera.Tick += delegate { Enviar(); };

            // Los botones de volver llevan en Tag la página a la que van.
            ventana.AddHandler(ButtonBase.ClickEvent, new RoutedEventHandler((s, e) =>
            {
                string destino = ((FrameworkElement)e.OriginalSource).Tag as string;
                if (e.OriginalSource is Button && (destino == "Principal" || destino == "Horarios" || destino == "Ajustes")) Ir(destino, true);
            }));
            De<Button>("IrHorarios").Click += delegate { Ir("Horarios"); };
            De<Button>("IrHistorial").Click += delegate { VerHistorial(); };
            De<Button>("IrAjustes").Click += delegate { Ir("Ajustes"); };

            var lista = De<ItemsControl>("ListaHorarios");
            lista.AddHandler(ButtonBase.ClickEvent, new RoutedEventHandler((s, e) =>
            {
                var boton = (FrameworkElement)e.OriginalSource;
                if ((string)boton.Tag == "cambiar") Editar(((FilaHorario)boton.DataContext).Horario);
            }));
            RoutedEventHandler alActivar = (s, e) =>
            {
                var caja = (CheckBox)e.OriginalSource;
                var fila = (FilaHorario)caja.DataContext;
                if (caja.IsChecked != fila.Activa) Mandar("/activar", new { fila.Horario.id, activa = caja.IsChecked });
            };
            lista.AddHandler(ToggleButton.CheckedEvent, alActivar);
            lista.AddHandler(ToggleButton.UncheckedEvent, alActivar);

            PrepararFormulario();
            PrepararConexion();
            PrepararCelulares();

            Al(De<CheckBox>("ConWindows"), v =>
            {
                if (v) Registry.SetValue(Inicio, "Aire", "\"" + Assembly.GetExecutingAssembly().Location + "\" " + Programa.SoloBarra);
                else using (var k = Registry.CurrentUser.OpenSubKey(Inicio.Substring(18), true)) k.DeleteValue("Aire", false);
            });
            De<Opciones>("Idioma").Elegida = Idioma.Actual;
            De<Opciones>("Idioma").AlElegir += v =>
            {
                Idioma.Actual = v;
                reloj.Stop();
                fuera.Stop();
                barra.Close();
                ventana.Close();
                Actual = new Tablero();
                Actual.Abrir();
                Actual.Ir("Ajustes", false, false);
            };
            De<Button>("CerrarApp").Click += delegate { Application.Current.Shutdown(); };
            De<Button>("DetenerTodo").Click += async delegate
            {
                try { await Motor.Pedir<object>("/detener", new { }); }
                catch (Exception) { } // ya estaba detenido
                Application.Current.Shutdown();
            };

            PonerBarra();
            reloj.Tick += delegate
            {
                if (abierto || ++vueltas % 3 == 0) Actualizar(); else Mostrar();
                if (abierto && pagina == "Celulares") VerCelulares();
            };
            reloj.Start();
            Actualizar();
        }

        T De<T>(string nombre) where T : class { return (T)ventana.FindName(nombre); }

        /// <summary>Avisa cuando la persona cambia un interruptor, no cuando cambia por código.</summary>
        void Al(CheckBox caja, Action<bool> hacer)
        {
            RoutedEventHandler cambio = delegate { if (!mostrando) hacer(caja.IsChecked == true); };
            caja.Checked += cambio;
            caja.Unchecked += cambio;
        }

        void PonerBarra()
        {
            if (barra != null) barra.Close();
            barra = new Barra(delegate { if (abierto) Cerrar(); else Abrir(); }, ventana.Resources);
        }

        // --- abrir, cerrar y moverse entre páginas ---

        public void Abrir()
        {
            if (abierto) { ventana.Activate(); return; }
            abierto = true;
            Ir("Principal", true, false);
            var m = barra.Lugar;
            double e = barra.Escala;
            int ancho = (int)(ventana.Width * e), alto = (int)(ventana.Height * e), tope = (int)(SystemParameters.PrimaryScreenWidth * e);
            int x = Math.Min((m.Izquierda + m.Derecha - ancho) / 2, tope - ancho + (int)(8 * e));
            ventana.Show();
            SetWindowPos(new WindowInteropHelper(ventana).Handle, new IntPtr(-1), x, m.Arriba - alto, 0, 0, 1);
            ventana.Activate();
            HuboClic(); // los de antes no cuentan
            fuera.Start();
            Enfocar();
            Suave.Mover(De<Grid>("Raiz"), UIElement.OpacityProperty, 1, 160);
            Suave.Mover(De<TranslateTransform>("Lugar"), TranslateTransform.YProperty, 0, 260);
            Suave.Mover(De<ScaleTransform>("Tamano"), ScaleTransform.ScaleXProperty, 1, 260);
            Suave.Mover(De<ScaleTransform>("Tamano"), ScaleTransform.ScaleYProperty, 1, 260);
            Actualizar();
        }

        /// <summary>Un clic en otra parte cierra el panel, salvo mientras se conecta un aire o se vincula un celular: el QR y el número tienen que quedar a la vista.</summary>
        void AlSalir()
        {
            if (barra.IsMouseOver) return; // ese clic ya lo abre o lo cierra: si se cierra aquí, al soltar el botón se abre de nuevo
            bool vinculando = De<StackPanel>("Comparar").Visibility == Visibility.Visible || !De<ItemsControl>("ListaCelulares").HasItems;
            if (pagina == "Conectar" ? paso == "Codigo" : pagina != "Celulares" || !vinculando) Cerrar();
        }

        /// <summary>Si se apretó un botón del mouse, en cualquier ventana, desde la última vez que se preguntó.</summary>
        static bool HuboClic() { return (GetAsyncKeyState(1) | GetAsyncKeyState(2)) != 0; }

        void Cerrar()
        {
            if (!abierto) return;
            abierto = false;
            fuera.Stop();
            Suave.Mover(De<TranslateTransform>("Lugar"), TranslateTransform.YProperty, 14, 150);
            Suave.Mover(De<ScaleTransform>("Tamano"), ScaleTransform.ScaleXProperty, 0.98, 150);
            Suave.Mover(De<ScaleTransform>("Tamano"), ScaleTransform.ScaleYProperty, 0.98, 150);
            Suave.Mover(De<Grid>("Raiz"), UIElement.OpacityProperty, 0, 130, delegate { if (!abierto) ventana.Hide(); });
        }

        void Ir(string destino, bool volviendo = false, bool suave = true)
        {
            if (destino == "Principal" && SinAire) destino = "Conectar";
            if (destino == pagina) return;
            FrameworkElement sale = De<FrameworkElement>(pagina), entra = De<FrameworkElement>(destino);
            pagina = destino;
            if (destino == "Ajustes")
            {
                mostrando = true;
                De<CheckBox>("ConWindows").IsChecked = Registry.GetValue(Inicio, "Aire", null) != null;
                mostrando = false;
            }
            entra.Visibility = Visibility.Visible;
            Suave.Mover(entra.RenderTransform, TranslateTransform.XProperty, volviendo ? -36 : 36, 0);
            Suave.Mover(entra, UIElement.OpacityProperty, 0, 0);
            Suave.Mover(entra.RenderTransform, TranslateTransform.XProperty, 0, suave ? 260 : 0);
            Suave.Mover(entra, UIElement.OpacityProperty, 1, suave ? 200 : 0);
            Suave.Mover(sale, UIElement.OpacityProperty, 0, suave ? 90 : 0, delegate { if (sale != De<FrameworkElement>(pagina)) sale.Visibility = Visibility.Collapsed; });
            if (suave) Enfocar();
        }

        /// <summary>En la primera página las flechas cambian la temperatura, y un espacio sin querer no apaga el aire.</summary>
        void Enfocar()
        {
            if (pagina == "Principal") De<Escala>("Escala").Focus();
            else De<FrameworkElement>(pagina == "Conectar" ? "Paso" + paso : pagina).MoveFocus(new TraversalRequest(FocusNavigationDirection.First));
        }

        void AlTeclear(object quien, KeyEventArgs e)
        {
            if (e.Key != Key.Escape) return;
            var volver = De<Button>("Retroceder");
            if (volver.IsVisible) volver.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
            else if (pagina == "Principal" || pagina == "Conectar") Cerrar();
            else Ir(pagina == "Formulario" ? "Horarios" : pagina == "Celulares" ? "Ajustes" : "Principal", true);
            e.Handled = true;
        }

        // --- hablar con el motor ---

        /// <summary>El motor funciona, pero todavía nadie le ha dicho cuál es su aire.</summary>
        bool SinAire { get { return estado != null && !estado.conectado; } }

        async void Actualizar()
        {
            if (leyendo) return;
            leyendo = true;
            try { estado = await Motor.Pedir<Estado>("/estado"); }
            catch (Exception)
            {
                estado = null;
                Motor.Arrancar();
            }
            leyendo = false;
            Mostrar();
        }

        /// <summary>Lo que la persona ya pidió, o si no, lo último que informó el aire.</summary>
        object Ver(string nombre)
        {
            object v;
            return pedidos.TryGetValue(nombre, out v) ? v : estado.aire[nombre];
        }

        void Pedir(string nombre, object valor)
        {
            if (mostrando || estado == null || !estado.responde) return;
            pedidos[nombre] = valor;
            Mostrar();
            if (nombre != "deseada") Enviar();
            else // varios toques seguidos son una sola orden
            {
                espera.Stop();
                espera.Start();
            }
        }

        async void Enviar()
        {
            espera.Stop();
            if (enviando) return; // lo nuevo sale cuando termine lo que va en camino
            enviando = true;
            while (pedidos.Count > 0)
            {
                // Apagar o encender va primero: no espera detrás de un ajuste.
                var p = pedidos.ContainsKey("encendido") ? new KeyValuePair<string, object>("encendido", pedidos["encendido"]) : pedidos.First();
                try
                {
                    var r = await Motor.Pedir<Resultado>("/orden", new { cambios = new Dictionary<string, object> { { p.Key, p.Value } } });
                    if (!r.cumplida) Decir(r.texto);
                    estado = await Motor.Pedir<Estado>("/estado");
                }
                catch (Exception) { Decir(Idioma.T("No se pudo mandar la orden.")); }
                object ahora;
                if (pedidos.TryGetValue(p.Key, out ahora) && ahora.Equals(p.Value)) pedidos.Remove(p.Key); // si la cambió entretanto, falta mandar la nueva
                Mostrar();
            }
            enviando = false;
        }

        async void Mandar(string ruta, object cuerpo)
        {
            De<TextBlock>("ErrorFormulario").Text = "";
            try
            {
                await Motor.Pedir<object>(ruta, cuerpo);
                if (pagina == "Formulario") Ir("Horarios", true);
            }
            catch (ErrorDelMotor e) { De<TextBlock>("ErrorFormulario").Text = e.Message; }
            catch (Exception) { De<TextBlock>("ErrorFormulario").Text = Idioma.T("No se pudo guardar."); }
            horariosVistos = null;
            Actualizar();
        }

        void Decir(string texto)
        {
            mensaje = texto;
            mensajeHasta = DateTime.Now.AddSeconds(8);
        }

        // --- mostrar ---

        void Mostrar()
        {
            mostrando = true;
            bool hay = estado != null && estado.responde;
            string titulo, detalle;
            if (estado == null)
            {
                bool demora = DateTime.Now - inicio > TimeSpan.FromSeconds(25);
                titulo = demora ? Idioma.T("El motor no parte") : Idioma.T("Conectando");
                detalle = demora ? Idioma.T("Escribe en PowerShell ~\\aire-motor\\aire motor para ver por qué.") : Idioma.T("Echando a andar el motor.");
            }
            else if (SinAire)
            {
                titulo = Idioma.T("Falta conectar tu aire");
                detalle = "";
                if (pagina == "Principal") Ir("Conectar");
            }
            else if (!hay)
            {
                titulo = Idioma.T("El aire no responde");
                detalle = Idioma.T("Revisa que esté enchufado y con Wi-Fi.") + (estado.leido == null ? "" : " " + Idioma.T("Respondió por última vez a las {0}.", Hora(estado.leido.Value)));
            }
            else
            {
                titulo = (bool)Ver("encendido") ? encendidoEn[(string)Ver("modo")] : Idioma.T("Apagado");
                long hace = Math.Max(0, estado.ahora - estado.leido.Value);
                detalle = pedidos.Count > 0 ? Idioma.T("Esperando que el aire lo confirme") : DateTime.Now < mensajeHasta ? mensaje : hace < 8 ? Idioma.T("Respondió recién") : Idioma.T("Respondió hace {0} s", hace);
            }
            if (estado != null) inicio = DateTime.Now;
            De<TextBlock>("Titulo").Text = titulo;
            De<TextBlock>("Detalle").Text = detalle;
            De<Button>("AjustesSinAire").Visibility = SinAire ? Visibility.Visible : Visibility.Collapsed;
            De<Button>("Retroceder").Visibility = SinAire && paso == "Codigo" ? Visibility.Collapsed : Visibility.Visible;

            foreach (string parte in new[] { "Encender", "Escala", "MasMenos", "Modo", "Extras" }) De<FrameworkElement>(parte).IsEnabled = hay;
            De<Escala>("Escala").Opacity = De<TextBlock>("PalabraVentilador").Opacity = hay ? 1 : 0.4;
            if (hay)
            {
                bool encendido = (bool)Ver("encendido");
                string modo = (string)Ver("modo");
                int ambiente = Convert.ToInt32(Ver("ambiente"));
                Pintar(Tonos.Fondo(ambiente));
                De<Escala>("Escala").Mostrar(ambiente, Convert.ToInt32(Ver("deseada")), encendido, modo, pedidos.ContainsKey("deseada"));
                De<Escala>("Escala").IsEnabled = De<FrameworkElement>("MasMenos").IsEnabled = modo != "fan";
                AutomationProperties.SetName(De<Escala>("Escala"), Idioma.T("Temperatura pedida. En la habitación hay {0} grados", ambiente)); // para el lector de pantalla
                De<Opciones>("Modo").Elegida = modo;
                De<Opciones>("Ventilador").Elegida = (string)Ver("ventilador");
                De<Opciones>("Ventilador").IsEnabled = modo != "dry"; // en seco va siempre en bajo
                De<CheckBox>("Dormir").IsChecked = (bool)Ver("dormir");
                De<CheckBox>("Dormir").IsEnabled = modo != "fan";
                var boton = De<Button>("Encender");
                boton.Background = encendido ? (Brush)ventana.FindResource("Tinta") : Brushes.Transparent;
                boton.Foreground = encendido ? color : (Brush)ventana.FindResource("Tinta");
                boton.BorderThickness = new Thickness(encendido ? 0 : 1.5);
                if (Keyboard.FocusedElement == ventana) Enfocar(); // el teclado queda en nada si el aire no respondía y volvió
                AutomationProperties.SetName(boton, encendido ? Idioma.T("Apagar") : Idioma.T("Encender"));
            }
            else Pintar(Color.FromRgb(0x4A, 0x46, 0x43));

            string proximo = Idioma.T("Horarios detenidos"), cuando = Idioma.T("hasta que el motor funcione");
            Suceso aviso = null;
            if (estado != null)
            {
                var h = estado.automatizaciones.FirstOrDefault(x => x.activa);
                proximo = h == null ? Idioma.T("Nada programado") : Mayuscula(h.que);
                cuando = h == null ? "" : h.en_curso ? Idioma.T("intentándolo ahora") : h.cuando;
                aviso = estado.avisos.LastOrDefault(a => a.id > avisoVisto);
                MostrarHorarios();
            }
            De<TextBlock>("Proximo").Text = proximo;
            De<TextBlock>("ProximoCuando").Text = cuando == "" ? Idioma.T("Agrega un horario") : cuando;
            De<Grid>("Aviso").Visibility = aviso == null ? Visibility.Collapsed : Visibility.Visible;
            De<Grid>("Banda").IsEnabled = aviso == null;
            if (aviso != null) De<TextBlock>("TextoAviso").Text = (Local(aviso.momento).Date == DateTime.Today ? "" : Mayuscula(Dia(aviso.momento)) + " ") + Hora(aviso.momento) + "  " + aviso.texto;

            string resumen = !hay ? titulo : (string)Ver("modo") == "fan" ? Idioma.T("{0}° en la habitación. {1}.", Ver("ambiente"), titulo) : Idioma.T("{0}° en la habitación, {1}° pedidos. {2}.", Ver("ambiente"), Ver("deseada"), titulo);
            barra.Mostrar(estado, Ver, aviso != null, resumen + "\n" + proximo + " " + cuando);
            mostrando = false;
        }

        void Pintar(Color hasta)
        {
            color.BeginAnimation(SolidColorBrush.ColorProperty, new ColorAnimation(hasta, TimeSpan.FromMilliseconds(abierto && SystemParameters.ClientAreaAnimation ? 700 : 0)));
        }

        class FilaHorario
        {
            public Horario Horario { get; set; }
            public string Hora { get { return Horario.hora; } }
            public string Que { get { return Mayuscula(Horario.que); } }
            public bool Activa { get { return Horario.activa; } }
            public double Fuerza { get { return Activa ? 1 : 0.7; } }
            public string Dias
            {
                get
                {
                    return !Activa ? Idioma.T("En pausa") : Horario.en_curso ? Mayuscula(Idioma.T("intentándolo ahora")) : Horario.dias == "" ? Idioma.T("Solo {0}", Horario.cuando.Split(' ')[0]) : Repite(Horario.dias);
                }
            }
            public string Nombre { get { return Hora + " " + Que + ". " + Dias; } }
            public string NombreActivar { get { return Idioma.T("Activar {0} a las {1}", Que, Hora); } }
        }

        void MostrarHorarios()
        {
            De<TextBlock>("Consejo").Text = estado.consejo;
            De<TextBlock>("Consejo").Visibility = estado.consejo == null ? Visibility.Collapsed : Visibility.Visible;
            De<TextBlock>("NotaHorarios").Text = estado.atrasados == null ? Idioma.T("Se cumplen mientras el PC esté encendido. Si se suspende o cierras la tapa, no.")
                : estado.atrasados.Count == 0 ? Idioma.T("Los cumple este PC. Si se apaga o se suspende, los cumple tu celular, si está en la casa.")
                : Idioma.T("Los cumple este PC. Antes de apagarlo, abre la app en {0}: faltan los últimos cambios.", string.Join(", ", estado.atrasados));
            // Solo si algo cambió: rehacer la lista cada segundo cortaría las animaciones y el foco del teclado.
            string firma = string.Join("|", estado.automatizaciones.Select(h => h.id + h.que + h.hora + h.dias + h.cuando + h.activa + h.en_curso));
            if (firma == horariosVistos) return;
            horariosVistos = firma;
            De<ItemsControl>("ListaHorarios").ItemsSource = estado.automatizaciones.Select(h => new FilaHorario { Horario = h }).ToList();
            De<TextBlock>("SinHorarios").Visibility = estado.automatizaciones.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        }

        async void VerHistorial()
        {
            Ir("Historial");
            List<Suceso> todo;
            try { todo = await Motor.Pedir<List<Suceso>>("/historial"); }
            catch (Exception) { todo = new List<Suceso> { new Suceso { momento = DateTimeOffset.Now.ToUnixTimeSeconds(), texto = Idioma.T("El motor no está funcionando.") } }; }
            De<ItemsControl>("ListaHistorial").ItemsSource = todo.Select(s => new
            {
                Hora = Hora(s.momento),
                Dia = Dia(s.momento),
                Texto = s.texto,
                Color = s.tipo == "aviso" || Regex.IsMatch(s.texto, @"\bNOT? ") ? ventana.FindResource("Ambar") : ventana.FindResource("Tinta")
            }).ToList();
        }

        // --- el formulario de un horario ---

        void PrepararFormulario()
        {
            De<Button>("Agregar").Click += delegate { Editar(null); };
            De<Opciones>("Accion").AlElegir += delegate { MostrarFormulario(); };
            De<Opciones>("ModoProgramado").AlElegir += delegate { MostrarFormulario(); };
            De<Button>("GradosMas").Click += delegate { grados = Math.Min(31, grados + 1); MostrarFormulario(); };
            De<Button>("GradosMenos").Click += delegate { grados = Math.Max(16, grados - 1); MostrarFormulario(); };
            var iniciales = Dias().Select(d => d.Substring(0, 1).ToUpper()).GetEnumerator();
            foreach (ToggleButton d in De<UniformGrid>("Dias").Children)
            {
                iniciales.MoveNext();
                d.Content = iniciales.Current;
                d.Checked += delegate { MostrarFormulario(); };
                d.Unchecked += delegate { MostrarFormulario(); };
            }
            Reloj("Hora", 24, 1);
            Reloj("Minuto", 60, 5);
            De<Button>("Guardar").Click += delegate
            {
                Mandar("/programar", new { cambios = Cambios(), hora = De<TextBox>("Hora").Text + ":" + De<TextBox>("Minuto").Text, dias = DiasElegidos(), id = editando == null ? (int?)null : editando.id });
            };
            De<Button>("Borrar").Click += delegate { Mandar("/borrar", new { editando.id }); };
        }

        /// <summary>Una casilla de la hora: se escribe, se gira con la rueda o las flechas, o se toca más y menos.</summary>
        void Reloj(string nombre, int tope, int paso)
        {
            var caja = De<TextBox>(nombre);
            Action<int> girar = sentido =>
            {
                int v;
                int.TryParse(caja.Text, out v);
                caja.Text = ((v / paso * paso + sentido * paso + tope) % tope).ToString("00");
            };
            De<Button>(nombre + "Mas").Click += delegate { girar(1); };
            De<Button>(nombre + "Menos").Click += delegate { girar(-1); };
            caja.PreviewMouseWheel += (s, e) => { girar(Math.Sign(e.Delta)); e.Handled = true; };
            caja.PreviewKeyDown += (s, e) =>
            {
                if (e.Key != Key.Up && e.Key != Key.Down) return;
                girar(e.Key == Key.Up ? 1 : -1);
                e.Handled = true;
            };
            caja.PreviewTextInput += (s, e) => { e.Handled = !e.Text.All(char.IsDigit); };
            caja.TextChanged += delegate { MostrarFormulario(); };
            caja.GotKeyboardFocus += delegate { caja.Dispatcher.BeginInvoke(new Action(caja.SelectAll)); };
            caja.LostKeyboardFocus += delegate { caja.Text = caja.Text.PadLeft(2, '0'); }; // si es imposible, el motor la rechaza y se explica
        }

        void Editar(Horario h)
        {
            editando = h;
            var c = h == null ? new Dictionary<string, object> { { "encendido", false } } : h.cambios;
            string hora = h == null ? "01:00" : h.hora, dias = h == null ? "0123456" : h.dias;
            object v;
            De<Opciones>("Accion").Elegida = !c.TryGetValue("encendido", out v) ? "poner" : (bool)v ? "encender" : "apagar";
            De<Opciones>("ModoProgramado").Elegida = c.TryGetValue("modo", out v) ? (string)v : "cool";
            grados = c.TryGetValue("deseada", out v) ? (int)v : 22;
            De<TextBox>("Hora").Text = hora.Substring(0, 2);
            De<TextBox>("Minuto").Text = hora.Substring(3);
            for (int i = 0; i < 7; i++) ((ToggleButton)De<UniformGrid>("Dias").Children[i]).IsChecked = dias.Contains(i.ToString());
            De<TextBlock>("TituloFormulario").Text = h == null ? Idioma.T("Nuevo horario") : Idioma.T("Cambiar horario");
            De<TextBlock>("ErrorFormulario").Text = "";
            De<Button>("Borrar").Visibility = h == null ? Visibility.Collapsed : Visibility.Visible;
            MostrarFormulario();
            Ir("Formulario");
        }

        /// <summary>Lo que se le pedirá al aire. Conserva lo que el formulario no muestra, como el ventilador puesto por comando.</summary>
        Dictionary<string, object> Cambios()
        {
            string accion = De<Opciones>("Accion").Elegida, modo = De<Opciones>("ModoProgramado").Elegida;
            if (accion == "apagar") return new Dictionary<string, object> { { "encendido", false } };
            var c = editando == null ? new Dictionary<string, object>() : new Dictionary<string, object>(editando.cambios);
            c.Remove("encendido");
            c.Remove("modo");
            c["deseada"] = grados;
            if (accion == "encender")
            {
                c["encendido"] = true;
                c["modo"] = modo;
                if (modo == "fan") c.Remove("deseada");
            }
            return c;
        }

        string DiasElegidos()
        {
            return string.Concat(De<UniformGrid>("Dias").Children.Cast<ToggleButton>().Select((d, i) => d.IsChecked == true ? i.ToString() : ""));
        }

        void MostrarFormulario()
        {
            string accion = De<Opciones>("Accion").Elegida, dias = DiasElegidos();
            De<TextBlock>("NotaApagar").Visibility = accion == "apagar" ? Visibility.Visible : Visibility.Collapsed;
            De<StackPanel>("ComoQuedar").Visibility = accion == "apagar" ? Visibility.Collapsed : Visibility.Visible;
            De<Opciones>("ModoProgramado").Visibility = accion == "encender" ? Visibility.Visible : Visibility.Collapsed;
            De<StackPanel>("GradosProgramados").Visibility = accion == "encender" && De<Opciones>("ModoProgramado").Elegida == "fan" ? Visibility.Hidden : Visibility.Visible;
            De<TextBlock>("Grados").Text = grados + "°";
            TimeSpan hora;
            bool hoy = TimeSpan.TryParse(De<TextBox>("Hora").Text + ":" + De<TextBox>("Minuto").Text, out hora) && hora > DateTime.Now.TimeOfDay;
            De<TextBlock>("NotaDias").Text = dias != "" ? Repite(dias) : hoy ? Idioma.T("Una sola vez, hoy") : Idioma.T("Una sola vez, mañana");
        }

        // --- conectar el aire ---

        void PrepararConexion()
        {
            De<Button>("Reconectar").Click += delegate { Ir("Conectar"); };
            De<Button>("AjustesSinAire").Click += delegate { Ir("Ajustes"); };
            De<Button>("Retroceder").Click += delegate { if (paso == "Codigo") Ir("Ajustes", true); else Paso("Codigo"); };
            De<Button>("VerQr").Click += delegate { PedirQr(); };
            De<Button>("OtroQr").Click += delegate { PedirQr(); };
            De<Button>("ConClave").Click += delegate { Paso("Clave"); };
            De<Button>("ConectarClave").Click += delegate { Conectar(new { id = De<TextBox>("Id").Text.Trim(), clave = De<TextBox>("Clave").Text.Trim() }); };
            De<ItemsControl>("ListaAires").AddHandler(ButtonBase.ClickEvent, new RoutedEventHandler((s, e) => Conectar(new { ((Equipo)((FrameworkElement)e.OriginalSource).DataContext).id })));
        }

        void Paso(string nuevo)
        {
            intento++; // lo que esperaba el paso anterior ya no importa
            De<FrameworkElement>("Paso" + paso).Visibility = Visibility.Collapsed;
            paso = nuevo;
            De<FrameworkElement>("Paso" + paso).Visibility = Visibility.Visible;
            Explicar(null);
            Mostrar();
            Enfocar();
        }

        void Explicar(string texto, bool problema = true)
        {
            var mensaje = De<TextBlock>("Mensaje" + paso);
            mensaje.Text = texto;
            mensaje.Foreground = (Brush)ventana.FindResource(problema ? "Ambar" : "Tinta");
        }

        /// <summary>Muestra un QR nuevo y espera a que la persona lo escanee y confirme en el celular.</summary>
        async void PedirQr()
        {
            int este = ++intento;
            Explicar(Idioma.T("Pidiendo el código a SmartLife"), false);
            try
            {
                var r = await Motor.Pedir<Resultado>("/qr", new { codigo = De<TextBox>("Codigo").Text.Trim() });
                if (este != intento) return;
                De<Path>("Qr").Data = Geometry.Parse(string.Concat(r.qr.SelectMany((fila, y) => fila.Select((c, x) => c == '1' ? "M" + x + "," + y + "h1v1h-1z" : ""))));
                if (paso != "Qr") Paso("Qr");
                este = intento;
                Explicar(Idioma.T("Esperando que confirmes en el celular"), false);
                var vence = DateTime.Now.AddMinutes(3);
                do
                {
                    await Task.Delay(2000);
                    if (este != intento) return;
                    if (DateTime.Now > vence) throw new ErrorDelMotor(Idioma.T("Este código ya venció. Pide otro."));
                    r = await Motor.Pedir<Resultado>("/aires", new { });
                    if (este != intento) return;
                } while (r.aires == null);
                if (r.aires.Count == 0) throw new ErrorDelMotor(Idioma.T("No hay ningún aire en esa cuenta de SmartLife."));
                De<ItemsControl>("ListaAires").ItemsSource = r.aires;
                Paso("Aires");
                if (r.aires.Count == 1) Conectar(new { r.aires[0].id });
            }
            catch (Exception e)
            {
                if (este == intento) Explicar(e is ErrorDelMotor ? e.Message : Idioma.T("El motor no contestó. Vuelve a intentarlo."));
            }
        }

        async void Conectar(object cual)
        {
            int este = ++intento;
            var parte = De<FrameworkElement>("Paso" + paso);
            parte.IsEnabled = false;
            Explicar(Idioma.T("Buscando el aire en tu red. Tarda unos segundos."), false);
            string problema = Idioma.T("El motor no contestó. Vuelve a intentarlo.");
            try
            {
                await Motor.Pedir<object>("/conectar", cual);
                estado = await Motor.Pedir<Estado>("/estado");
                problema = null;
            }
            catch (ErrorDelMotor e) { problema = e.Message; }
            catch (Exception) { }
            parte.IsEnabled = true;
            if (problema == null)
            {
                De<TextBox>("Clave").Text = ""; // que no quede a la vista
                Paso("Codigo");
                Ir("Principal");
                Mostrar();
            }
            else if (este == intento) Explicar(problema);
        }

        // --- vincular celulares ---

        void PrepararCelulares()
        {
            De<Button>("IrCelulares").Click += delegate { Ir("Celulares"); VerCelulares(); };
            De<Button>("EsElMismo").Click += delegate { VerCelulares("/aceptar", new { numero = De<TextBlock>("Numero").Text }); };
            De<Button>("NoEsElMismo").Click += delegate { VerCelulares("/rechazar", new { }); };
            De<ItemsControl>("ListaCelulares").AddHandler(ButtonBase.ClickEvent, new RoutedEventHandler((s, e) => VerCelulares("/quitar", new { ((FilaCelular)((FrameworkElement)e.OriginalSource).DataContext).id })));
        }

        class FilaCelular
        {
            public int id { get; set; }
            public string nombre { get; set; }
            public string Cuando { get; set; }
            public string Quitar { get { return Idioma.T("Quitar {0}", nombre); } }
        }

        /// <summary>Mientras esta página lo siga preguntando, el motor deja vincular un celular.</summary>
        async void VerCelulares(string ruta = null, object cuerpo = null)
        {
            Vinculados r = null;
            string problema = Idioma.T("El motor no contestó. Vuelve a intentarlo.");
            try
            {
                if (ruta != null) await Motor.Pedir<object>(ruta, cuerpo);
                r = await Motor.Pedir<Vinculados>("/celulares", new { });
                problema = null;
            }
            catch (ErrorDelMotor e) { problema = e.Message; }
            catch (Exception) { }
            var mensaje = De<TextBlock>("MensajeCelulares");
            mensaje.Text = problema ?? Idioma.T("Si Windows pregunta por Python, permítelo: sin eso, el celular no encuentra este PC.");
            mensaje.Foreground = (Brush)ventana.FindResource(problema == null ? "Suave" : "Ambar");
            if (r == null) return;
            De<StackPanel>("Comparar").Visibility = r.pide == null ? Visibility.Collapsed : Visibility.Visible;
            De<TextBlock>("ComoVincular").Visibility = r.pide == null ? Visibility.Visible : Visibility.Collapsed;
            De<TextBlock>("ComoVincular").Text = r.celulares.Count > 0 ? Idioma.T("Para vincular otro, abre ahí la app Aire con el mismo Wi-Fi que este PC.")
                : Idioma.T("Abre la app Aire en tu celular, con el mismo Wi-Fi que este PC. Se encuentran solos, y es una sola vez: después funciona aunque el PC esté apagado.");
            if (r.pide != null)
            {
                De<TextBlock>("QuienPide").Text = Idioma.T("{0} se quiere vincular. Compara este número con el que muestra:", r.pide.nombre);
                De<TextBlock>("Numero").Text = r.pide.numero;
            }
            var filas = r.celulares.Select(c => new FilaCelular { id = c.id, nombre = c.nombre, Cuando = c.en_uso ? Idioma.T("En uso ahora") : char.IsDigit(Dia(c.desde)[0]) ? Idioma.T("Vinculado el {0}", Dia(c.desde)) : Idioma.T("Vinculado {0}", Dia(c.desde)) }).ToList();
            string firma = string.Join("|", filas.Select(f => f.id + f.Cuando));
            if (firma != celularesVistos) De<ItemsControl>("ListaCelulares").ItemsSource = filas; // solo si cambió, para no perder el foco del teclado
            celularesVistos = firma;
        }

        // --- palabras ---

        static string[] Dias() { return Idioma.T("lun,mar,mié,jue,vie,sáb,dom").Split(','); }

        static string Repite(string dias)
        {
            return dias == "0123456" ? Idioma.T("Todos los días") : dias == "01234" ? Idioma.T("De lunes a viernes") : dias == "56" ? Idioma.T("Sábado y domingo") : Mayuscula(string.Join(", ", dias.Select(d => Dias()[d - '0'])));
        }

        static string Mayuscula(string texto) { return char.ToUpper(texto[0]) + texto.Substring(1); }
        static DateTime Local(long momento) { return DateTimeOffset.FromUnixTimeSeconds(momento).LocalDateTime; }
        static string Hora(long momento) { return Local(momento).ToString("HH:mm", CultureInfo.InvariantCulture); }

        static string Dia(long momento)
        {
            int hace = (DateTime.Today - Local(momento).Date).Days;
            return hace == 0 ? Idioma.T("hoy") : hace == 1 ? Idioma.T("ayer") : Local(momento).ToString(Idioma.T("dd-MM"), CultureInfo.InvariantCulture);
        }
    }
}
