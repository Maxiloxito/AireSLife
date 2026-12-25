using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;

namespace Aire
{
    /// <summary>En qué idioma habla la app. El código y el diseño van en español, y aquí está cada texto en inglés: probar.ps1 revisa que no falte ninguno.</summary>
    static class Idioma
    {
        static readonly string archivo = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "idioma.txt");
        static string actual;

        /// <summary>«es» o «en»: el que eligió la persona o, si no ha elegido, el de Windows.</summary>
        public static string Actual
        {
            get { return actual ?? (actual = File.Exists(archivo) ? File.ReadAllText(archivo).Trim() : CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "es" ? "es" : "en"); }
            set { File.WriteAllText(archivo, actual = value); }
        }

        public static string T(string texto, params object[] datos)
        {
            string traducido;
            if (Actual == "en" && ingles.TryGetValue(texto, out traducido)) texto = traducido;
            return datos.Length == 0 ? texto : string.Format(texto, datos);
        }

        static readonly Dictionary<string, string> ingles = new Dictionary<string, string>
        {
            // La barra de tareas y la primera página
            { "Aire en la barra de tareas", "Aire on the taskbar" },
            { "Conectar aire", "Connect AC" },
            { "Sin señal", "No signal" },
            { "Conectando", "Connecting" },
            { "Echando a andar el motor.", "Starting the Aire service." },
            { "El motor no parte", "The Aire service won’t start" },
            { "Escribe en PowerShell ~\\aire-motor\\aire motor para ver por qué.", "Type ~\\aire-motor\\aire motor in PowerShell to see why." },
            { "Falta conectar tu aire", "Your AC is not connected yet" },
            { "El aire no responde", "The AC is not responding" },
            { "Revisa que esté enchufado y con Wi-Fi.", "Check that it is plugged in and on Wi-Fi." },
            { "Respondió por última vez a las {0}.", "It last answered at {0}." },
            { "Encendido en frío", "On in cool mode" },
            { "Encendido en calor", "On in heat mode" },
            { "Encendido en seco", "On in dry mode" },
            { "Encendido en ventilación", "On in fan mode" },
            { "Encendido en automático", "On in auto mode" },
            { "Apagado", "Off" },
            { "Esperando que el aire lo confirme", "Waiting for the AC to confirm it" },
            { "Respondió recién", "Answered just now" },
            { "Respondió hace {0} s", "Answered {0} s ago" },
            { "No se pudo mandar la orden.", "Could not send the order." },
            { "en la habitación", "in the room" },
            { "pedidos", "set" },
            { "al encender", "when on" },
            { "Sin temperatura\nal ventilar", "No temperature\nin fan mode" },
            { "Temperatura pedida. En la habitación hay {0} grados", "Set temperature. The room is at {0} degrees" },
            { "{0}° en la habitación, {1}° pedidos. {2}.", "{0}° in the room, set to {1}°. {2}." },
            { "{0}° en la habitación. {1}.", "{0}° in the room. {1}." },
            { "Subir un grado", "One degree up" },
            { "Bajar un grado", "One degree down" },
            { "Encender", "Turn on" },
            { "Apagar", "Turn off" },
            { "Modo", "Mode" },
            { "Frío", "Cool" },
            { "Calor", "Heat" },
            { "Seco", "Dry" },
            { "Ventilar", "Fan" },
            { "Ventilador", "Fan speed" },
            { "Bajo", "Low" },
            { "Alto", "High" },
            { "Dormir", "Sleep" },
            { "Entendido", "Got it" },
            { "Horarios detenidos", "Schedules stopped" },
            { "hasta que el motor funcione", "until the Aire service runs" },
            { "Nada programado", "Nothing scheduled" },
            { "Agrega un horario", "Add a schedule" },
            { "intentándolo ahora", "trying right now" },

            // Horarios e historial
            { "Volver", "Back" },
            { "Horarios", "Schedules" },
            { "Agregar", "Add" },
            { "No hay nada programado. Agrega un horario y el aire se apagará o encenderá solo.", "Nothing scheduled. Add a schedule and the AC will turn off or on by itself." },
            { "Se cumplen mientras el PC esté encendido. Si se suspende o cierras la tapa, no.", "They run while the PC is on. If it sleeps or you close the lid, they don’t." },
            { "Los cumple este PC. Si se apaga o se suspende, los cumple tu celular, si está en la casa.", "This PC runs them. If it is off or asleep, your phone does, if it is at home." },
            { "Los cumple este PC. Antes de apagarlo, abre la app en {0}: faltan los últimos cambios.", "This PC runs them. Before you turn it off, open the app on {0}: the latest changes are missing there." },
            { "En pausa", "Paused" },
            { "Solo {0}", "Only {0}" },
            { "Activar {0} a las {1}", "Enable {0} at {1}" },
            { "Todos los días", "Every day" },
            { "De lunes a viernes", "Monday to Friday" },
            { "Sábado y domingo", "Saturday and Sunday" },
            { "lun,mar,mié,jue,vie,sáb,dom", "Mon,Tue,Wed,Thu,Fri,Sat,Sun" },
            { "Lunes", "Monday" },
            { "Martes", "Tuesday" },
            { "Miércoles", "Wednesday" },
            { "Jueves", "Thursday" },
            { "Viernes", "Friday" },
            { "Sábado", "Saturday" },
            { "Domingo", "Sunday" },
            { "Nuevo horario", "New schedule" },
            { "Cambiar horario", "Change schedule" },
            { "Guardar", "Save" },
            { "Borrar", "Delete" },
            { "No se pudo guardar.", "Could not save it." },
            { "Qué hacer", "What to do" },
            { "Temperatura", "Temperature" },
            { "Hora", "Hour" },
            { "Minutos", "Minutes" },
            { "Una hora más", "One hour more" },
            { "Una hora menos", "One hour less" },
            { "Cinco minutos más", "Five minutes more" },
            { "Cinco minutos menos", "Five minutes less" },
            { "Comprueba que se apagó. Si falla, insiste por dos horas y te avisa.", "It checks that the AC turned off. If not, it keeps trying for two hours and tells you." },
            { "Modo programado", "Scheduled mode" },
            { "Un grado más", "One degree more" },
            { "Un grado menos", "One degree less" },
            { "Una sola vez, hoy", "Only once, today" },
            { "Una sola vez, mañana", "Only once, tomorrow" },
            { "Historial", "History" },
            { "hoy", "today" },
            { "ayer", "yesterday" },
            { "dd-MM", "MM/dd" },

            // Ajustes
            { "Ajustes", "Settings" },
            { "Idioma", "Language" },
            { "Abrir al iniciar Windows", "Open when Windows starts" },
            { "Así los horarios siguen después de reiniciar el PC.", "That way the schedules continue after restarting the PC." },
            { "Usar desde el celular", "Use from your phone" },
            { "Vincula tu Android, o quita uno que ya no uses.", "Link your Android, or remove one you no longer use." },
            { "Conectar el aire de nuevo", "Connect the AC again" },
            { "Hace falta si lo volviste a agregar en SmartLife: su clave cambia.", "You need it if you added it again in SmartLife: its key changes." },
            { "Cerrar la app", "Close the app" },
            { "Sale de la barra de tareas. Los horarios se siguen cumpliendo.", "It leaves the taskbar. The schedules keep running." },
            { "Detener todo", "Stop everything" },
            { "Cierra la app. Este PC deja de cumplir los horarios hasta que la abras de nuevo.", "Closes the app. This PC stops running the schedules until you open it again." },

            // Celulares
            { "Abre la app Aire en tu celular, con el mismo Wi-Fi que este PC. Se encuentran solos, y es una sola vez: después funciona aunque el PC esté apagado.", "Open the Aire app on your phone, on the same Wi-Fi as this PC. They find each other, and you do it only once: after that it works even with the PC turned off." },
            { "Para vincular otro, abre ahí la app Aire con el mismo Wi-Fi que este PC.", "To link another one, open the Aire app there, on the same Wi-Fi as this PC." },
            { "{0} se quiere vincular. Compara este número con el que muestra:", "{0} wants to link. Compare this number with the one it shows:" },
            { "Es el mismo número", "It’s the same number" },
            { "Es otro número", "It’s a different number" },
            { "Si Windows pregunta por Python, permítelo: sin eso, el celular no encuentra este PC.", "If Windows asks about Python, allow it: otherwise the phone can’t find this PC." },
            { "En uso ahora", "In use now" },
            { "Vinculado {0}", "Linked {0}" },
            { "Vinculado el {0}", "Linked on {0}" },
            { "Quitar", "Remove" },
            { "Quitar {0}", "Remove {0}" },

            // Conectar el aire
            { "Conecta tu aire", "Connect your AC" },
            { "Tu aire solo obedece a quien tiene su clave, y SmartLife la guarda. Con un código QR se la pedimos una sola vez.", "Your AC only obeys whoever has its key, and SmartLife keeps it. With a QR code we ask for it just once." },
            { "Tu código de usuario de SmartLife", "Your SmartLife user code" },
            { "En SmartLife entra a Yo, toca la rueda de arriba y abre Cuenta y seguridad. Está al final. Las mayúsculas importan.", "In SmartLife go to Me, tap the gear at the top and open Account and Security. It is at the bottom. Upper and lower case matter." },
            { "Mostrar el código QR", "Show the QR code" },
            { "Escribir la clave a mano", "Type the key by hand" },
            { "Pidiendo el código a SmartLife", "Asking SmartLife for the code" },
            { "Esperando que confirmes en el celular", "Waiting for you to confirm on the phone" },
            { "Este código ya venció. Pide otro.", "This code has expired. Ask for another one." },
            { "Pedir otro código", "Ask for another code" },
            { "En SmartLife toca + y luego Escanear. Apunta a este código y confirma en el celular.", "In SmartLife tap + and then Scan. Point it at this code and confirm on the phone." },
            { "SmartLife puede nombrar a Home Assistant: la app usa su permiso, que es público, porque Tuya no explica cómo pedir uno propio. Solo lee la clave del aire y cierra la sesión.", "SmartLife may mention Home Assistant: the app uses its permission, which is public, because Tuya does not explain how to get one of its own. It only reads the AC’s key and signs out." },
            { "No hay ningún aire en esa cuenta de SmartLife.", "There is no AC in that SmartLife account." },
            { "Elige tu aire", "Choose your AC" },
            { "ID del aire", "Device ID" },
            { "Clave local", "Local key" },
            { "Los dos están en la página de Tuya para desarrolladores. La guía de la app explica cómo llegar.", "Both are on Tuya’s site for developers. The app’s guide explains how to get there." },
            { "Conectar", "Connect" },
            { "Buscando el aire en tu red. Tarda unos segundos.", "Looking for the AC on your network. It takes a few seconds." },
            { "El motor no contestó. Vuelve a intentarlo.", "The Aire service did not answer. Try again." },
            { "El motor no está funcionando.", "The Aire service is not running." },
        };
    }
}
