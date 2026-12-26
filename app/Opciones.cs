using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;

namespace Aire
{
    /// <summary>Opciones en fila, con una marca que se desliza hasta la elegida.</summary>
    public class Opciones : Grid
    {
        readonly Border marca = new Border { CornerRadius = new CornerRadius(10), HorizontalAlignment = HorizontalAlignment.Left, RenderTransform = new TranslateTransform() };
        RadioButton[] botones;
        string elegida;

        /// <summary>Solo cuando elige la persona, no cuando cambia por código.</summary>
        public event Action<string> AlElegir;

        protected override void OnInitialized(EventArgs e)
        {
            base.OnInitialized(e);
            marca.SetResourceReference(Border.BackgroundProperty, "Velo");
            botones = Children.OfType<RadioButton>().ToArray();
            SetColumnSpan(marca, botones.Length);
            Children.Insert(0, marca);
            for (int i = 0; i < botones.Length; i++)
            {
                ColumnDefinitions.Add(new ColumnDefinition());
                SetColumn(botones[i], i);
                var boton = botones[i];
                boton.Checked += delegate
                {
                    if ((string)boton.Tag == elegida) return;
                    Elegida = (string)boton.Tag;
                    if (AlElegir != null) AlElegir(elegida);
                };
            }
            SizeChanged += delegate { Marcar(false); };
        }

        public string Elegida
        {
            get { return elegida; }
            set
            {
                if (value == elegida) return; // la app la repite cada segundo, y animar la marca sin moverla era la mitad de lo que gastaba
                bool primera = elegida == null;
                elegida = value;
                foreach (var b in botones) b.IsChecked = (string)b.Tag == value;
                Marcar(!primera);
            }
        }

        void Marcar(bool suave)
        {
            int cual = Array.FindIndex(botones, b => (string)b.Tag == elegida);
            marca.Opacity = cual < 0 ? 0 : 1;
            marca.Width = ActualWidth / botones.Length;
            if (cual >= 0) Suave.Mover(marca.RenderTransform, TranslateTransform.XProperty, cual * marca.Width, suave ? 260 : 0);
        }
    }

    /// <summary>Un solo tipo de movimiento para toda la app: parte rápido y llega despacio.</summary>
    static class Suave
    {
        public static void Mover(IAnimatable que, DependencyProperty propiedad, double hasta, int milisegundos, Action alTerminar = null)
        {
            if (!SystemParameters.ClientAreaAnimation) milisegundos = 0; // Windows tiene las animaciones apagadas
            var a = new DoubleAnimation(hasta, TimeSpan.FromMilliseconds(milisegundos)) { EasingFunction = new QuinticEase() };
            if (alTerminar != null) a.Completed += delegate { alTerminar(); };
            que.BeginAnimation(propiedad, a);
        }
    }

    /// <summary>Qué tan redondas son las esquinas de un botón.</summary>
    public static class Forma
    {
        public static readonly DependencyProperty RadioProperty = DependencyProperty.RegisterAttached("Radio", typeof(CornerRadius), typeof(Forma), new PropertyMetadata(new CornerRadius(10)));
        public static CornerRadius GetRadio(DependencyObject o) { return (CornerRadius)o.GetValue(RadioProperty); }
        public static void SetRadio(DependencyObject o, CornerRadius valor) { o.SetValue(RadioProperty, valor); }
    }
}
