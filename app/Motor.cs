using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Net.NetworkInformation;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace Aire
{
    // Lo que entrega el motor. Los nombres son los del JSON.
    class Estado
    {
        public long ahora { get; set; }
        public long? leido { get; set; }
        public bool conectado { get; set; }
        public bool responde { get; set; }
        public Dictionary<string, object> aire { get; set; }
        public List<Horario> automatizaciones { get; set; }
        public List<Suceso> avisos { get; set; }
        public string consejo { get; set; } // null si no hay
        public List<string> atrasados { get; set; } // los celulares sin los últimos cambios; null si no hay celulares
    }

    class Horario
    {
        public int id { get; set; }
        public Dictionary<string, object> cambios { get; set; }
        public string que { get; set; }
        public string hora { get; set; }
        public string dias { get; set; }
        public string cuando { get; set; }
        public bool activa { get; set; }
        public bool en_curso { get; set; }
    }

    class Suceso
    {
        public int id { get; set; }
        public long momento { get; set; }
        public string tipo { get; set; }
        public string texto { get; set; }
    }

    class Resultado
    {
        public bool cumplida { get; set; }
        public string texto { get; set; }
        public string error { get; set; }
        public List<string> qr { get; set; }
        public List<Equipo> aires { get; set; }
    }

    class Equipo
    {
        public string id { get; set; }
        public string nombre { get; set; }
    }

    class Vinculados
    {
        public List<Celular> celulares { get; set; }
        public Celular pide { get; set; }
    }

    class Celular
    {
        public int id { get; set; }
        public string nombre { get; set; }
        public string numero { get; set; }
        public long desde { get; set; }
        public bool en_uso { get; set; }
    }

    class ErrorDelMotor : Exception
    {
        public ErrorDelMotor(string texto) : base(texto) { }
    }

    /// <summary>Habla con el motor, que es el único que habla con el aire.</summary>
    static class Motor
    {
        public static readonly int Puerto = int.Parse(Environment.GetEnvironmentVariable("AIRE_PUERTO") ?? "8765");
        // La contraseña interna: el motor pone otra cada vez que parte, y solo la puede leer esta cuenta de Windows
        static readonly string permiso = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), @"aire-motor\permiso-" + Puerto + ".txt");
        static readonly HttpClient cliente = new HttpClient(new HttpClientHandler { UseProxy = false }) { Timeout = TimeSpan.FromSeconds(40) };
        static readonly JavaScriptSerializer json = new JavaScriptSerializer();
        static DateTime arrancado;

        public static async Task<T> Pedir<T>(string ruta, object cuerpo = null)
        {
            if (!Escucha()) throw new ErrorDelMotor(Idioma.T("El motor no está funcionando.")); // sin esto, Windows tarda dos segundos en decirlo
            var pedido = new HttpRequestMessage(cuerpo == null ? HttpMethod.Get : HttpMethod.Post, "http://127.0.0.1:" + Puerto + ruta);
            pedido.Headers.AcceptLanguage.ParseAdd(Idioma.Actual);
            pedido.Headers.Authorization = new AuthenticationHeaderValue("Bearer", File.ReadAllText(permiso));
            if (cuerpo != null)
            {
                pedido.Content = new StringContent(json.Serialize(cuerpo));
                pedido.Content.Headers.ContentType = new MediaTypeHeaderValue("application/json");
            }
            var respuesta = await cliente.SendAsync(pedido);
            string texto = (await respuesta.Content.ReadAsStringAsync()).Replace(" °C", "°"); // como en el resto del panel; «22 °C» se partía en dos líneas
            if (!respuesta.IsSuccessStatusCode) throw new ErrorDelMotor(json.Deserialize<Resultado>(texto).error);
            return json.Deserialize<T>(texto);
        }

        static bool Escucha()
        {
            return IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners().Any(e => e.Port == Puerto);
        }

        /// <summary>Echa a andar el motor si no está andando.</summary>
        public static void Arrancar()
        {
            string carpeta = AppDomain.CurrentDomain.BaseDirectory, python = Path.Combine(carpeta, @"venv\Scripts\pythonw.exe");
            if (Escucha() || DateTime.Now - arrancado < TimeSpan.FromSeconds(20) || !File.Exists(python)) return;
            arrancado = DateTime.Now;
            Process.Start(new ProcessStartInfo(python, "-X utf8 mando.py motor") { WorkingDirectory = carpeta, UseShellExecute = false });
        }
    }
}
