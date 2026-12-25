using System;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using System.Threading;
using System.Windows;
using System.Windows.Threading;

[assembly: AssemblyTitle("Aire")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: TargetFramework(".NETFramework,Version=v4.8")] // sin esto, Windows la trata como un programa antiguo y se ve borrosa

namespace Aire
{
    static class Programa
    {
        public const string SoloBarra = "/barra"; // así parte con Windows: sin abrir el panel

        [DllImport("user32.dll")]
        static extern bool AllowSetForegroundWindow(int proceso);

        [STAThread]
        static void Main(string[] opciones)
        {
            bool primera;
            using (var llamado = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\Aire" + Motor.Puerto, out primera))
            {
                if (!primera) // ya está abierta: que esa muestre su panel
                {
                    AllowSetForegroundWindow(-1);
                    llamado.Set();
                    return;
                }
                var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
                // Lo que llega del motor se muestra en el hilo de las ventanas, también lo que se pide antes de app.Run().
                SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext());
                Tablero.Actual = new Tablero();
                ThreadPool.RegisterWaitForSingleObject(llamado, delegate { app.Dispatcher.BeginInvoke(new Action(() => Tablero.Actual.Abrir())); }, null, -1, false);
                if (!opciones.Contains(SoloBarra)) app.Startup += delegate { Tablero.Actual.Abrir(); };
                app.Run();
            }
        }
    }
}
