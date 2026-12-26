# AireSLife

[Español](README.md) | **English**

An app to replace SmartLife. It controls a portable air conditioner with Tuya Wi-Fi from the Windows taskbar and from an Android phone, straight over your home network and without going through the cloud. It is made for the Master-G MGAC12PORWF, in Spanish and English.

![The main panel, the schedules and a new schedule. Below, what you see in the taskbar](docs/en/app.png)

The problem: SmartLife is slow, its features fall short and you can't rely on its automations. You schedule "turn off at 1:00" and you don't know if it will happen, or if it did. At least that's how it was for me.

## What it does

- **Shows two temperatures next to the clock:** the room's and the one you set, in °C.
- **Click them to open the panel.** Turn the AC on, change the temperature and the mode, choose the fan speed or turn on sleep. A change shows as done only when the AC confirms it.
- **Runs your schedules and checks them.** It turns the AC off or on, or changes the temperature, every day, on some days or just once. If the AC doesn't obey, it keeps trying and tells you.
- **Warns you if your schedules would start the AC too often,** because that wears out the compressor.
- **Keeps a history** of what was done and what wasn't.

**If something fails, you can tell.** Here the AC was disconnected when it was time to turn it off. The app said so, kept trying and turned it off when it came back.

![The notice that it couldn't turn off the AC, and that night's history](docs/en/avisos.png)

**The color follows the room temperature,** from blue when it's cold to deep red when it's hot.

![The panel at 17, 23, 26 and 32 degrees](docs/en/colores.png)

**It's the same on your phone, even with the PC off.** You link the Android app with the PC once. After that, if the PC isn't there, it talks straight to the AC and runs the schedules itself. It works inside your home.

![The Android app with the PC off: the panel, the schedules and a new schedule](docs/en/celular.png)

**What still needs testing.** The Android app has been used on a real phone, with and without the PC, and it ran a night's schedules while the PC was asleep. We still have to try it on other phones, test connecting with a real SmartLife account, find out what happens when the internet is down, and measure how much power the AC uses. The details are in the [plan](docs/plan.md).

This guide is in English. The documents in `docs/`, the comments in the code and the PowerShell commands are in Spanish.

## How it works

![The engine, on the PC, sends the orders to the AC and checks that they were carried out. The Android app asks the engine and, if the PC is off, talks straight to the AC and runs the schedules. SmartLife is used only once, to get the AC's key](docs/en/funciona.svg)

The **engine** is a program with no window. It keeps the schedules, sends the orders to the AC and checks that they were carried out. Opening the PC app starts the engine, and if you close the app your schedules still run.

**Who runs the schedules:**

| | With a linked phone | Only with the PC |
|---|---|---|
| The PC is on | The PC | The PC |
| The PC is off, asleep or with the lid closed | The phone, if it's at home and has battery | Nobody |

The reasons and the alternatives are in [docs/arquitectura.md](docs/arquitectura.md).

## How much the app uses

Very little. Measured on December 26, 2026 with the real AC, on a Windows 11 laptop and an Android 17 phone:

| | Of the whole processor | Memory |
|---|---|---|
| PC, panel closed | 0.04% (0.07% unplugged) | 83 MB |
| PC, panel open | 0.2% (0.6% unplugged) | 84 MB |
| Phone, app open | 1.1% | 105 MB |
| Phone, app closed | 0% | 31 MB, until Android closes it |

On the phone the app doesn't stay running: it wakes up twice per schedule, for a few seconds, and goes back to sleep. In 12 hours of normal use it took 1.8 mAh, 0.05% of what the phone used.

This is what the app uses, not the AC, which doesn't report its power use. The details are in [docs/arquitectura.md](docs/arquitectura.md#10-cuánto-gasta-la-app).

## Install

You need:

- Windows 10 or 11 and [Python](https://www.python.org/downloads/) 3.10 or newer. It has only been tested with Windows 11 and Python 3.13. Keep Python up to date: it encrypts what the phone and the PC say to each other.
- The AC already added in SmartLife, and the PC connected to the same router as the AC.

1. Download this folder with **Code** and **Download ZIP**, unzip it, open PowerShell in it and run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File instalar.ps1
   ```

   It installs the engine in `%USERPROFILE%\aire-motor`, compiles the app with what Windows already includes, and adds it to the Start menu as **Aire**. To update, run it again: it keeps your schedules, the history and the connection with the AC.

2. The app opens and asks you to connect your AC. Type your SmartLife user code, scan a QR code with SmartLife and choose your AC.

   ![The three steps to connect the AC: the user code, the QR code and choosing the AC](docs/en/conectar.png)

   When you confirm, SmartLife may name Home Assistant instead of this app. Tuya only gives out the AC's key this way to programs with a permit, and this app uses Home Assistant's, which is public. [docs/tuya.md](docs/tuya.md) explains it, and also how to connect without the QR code.

For now the app knows a single model, the Master-G MGAC12PORWF. If yours arranges its data in another way, the app tells you and doesn't connect. The data of this model is in [docs/dispositivo.md](docs/dispositivo.md), and you can change it in `motor/conexion.py` and `motor/ajustes.py`.

To start it with Windows, turn on **Open when Windows starts** in its settings. You can change the language there too: at first it uses the one Windows has. To remove the app, turn that off, choose **Stop everything**, and delete the Start menu shortcut and the folder `%USERPROFILE%\aire-motor`, which holds the key.

### On your phone

You need Android 8 or newer, and the PC app already connected to your AC.

1. On your phone, download **[aire.apk](../../releases/latest/download/aire.apk)** and open it. Android asks for your permission to install it, because it doesn't come from its store. To update, do the same.
2. On the PC, check in the Windows settings that your home Wi-Fi is a **private network**. That way the entrance for your phone opens at home, and not on a café's network. Then open the app's settings and choose **Use from your phone**. If Windows asks about Python, allow it only on private networks.
3. Open Aire on your phone, on the same Wi-Fi as the PC. Both show a number: if it's the same one, accept it on both. You do this only once, and then you can turn off the PC. With the app open, the phone may take 10 seconds or more to carry on by itself.

If it can't find the PC, search for "firewall" in the Start menu, open the list of allowed apps and check that Python is allowed on private networks.

**So that it runs the schedules with the PC off:**

- Leave the phone at home, with battery and Wi-Fi. Accept its notifications: that's how it tells you if something fails.
- Before you turn off the PC, open the phone app if you changed schedules on the PC. The PC tells you which phone doesn't have them yet.
- If the phone restarts, unlock it: Android doesn't let the app start before that.
- Some brands close apps to save battery. If that happens, remove that restriction for Aire in the phone's settings.

You'll see an alarm icon on your phone. It's for the next schedule, and it makes no sound. The app uses your phone's language. From Android 13 on, you can choose another one just for this app in Android's settings.

**If you'd rather build it yourself,** install [Android Studio](https://developer.android.com/studio) with its Android 16 SDK (API 36) and run this. The app is saved as `%USERPROFILE%\aire-celular\aire.apk`:

```powershell
powershell -ExecutionPolicy Bypass -File celular\compilar.ps1
```

That one is signed with another key, so you have to uninstall the downloaded app before you install it. If you are going to give it to others, add `-Publicar`: it signs the app with a key of your own, created the first time. Keep a copy of `%USERPROFILE%\aire-llave` and its password outside the PC. Without them, people who already have your app would have to uninstall it to get a new version.

## Do you have a Master-G? Try it

We have only tested it with one AC, ours, and they aren't cheap enough to buy another. If you have a Master-G, or another portable AC with Tuya Wi-Fi, and you're interested, try it and [tell us how it went](../../issues/new/choose), even if it didn't work. That way it will be useful to more people. Thank you very much!

What helps us most is to know if you could connect it with the QR code, because we have only tested that with a simulated account. If it doesn't work for you, you can also [type the key by hand](docs/tuya.md#a-mano-con-la-página-de-tuya).

When it connects, the app first reads how your AC arranges its data. If it doesn't recognize it, it tells you and sends it no orders.

## From PowerShell too

| PowerShell command | What it does |
|---|---|
| `~\aire-motor\aire estado` | How the AC is, what comes next and the new notices |
| `~\aire-motor\aire apagar` | Turns it off and checks that it did |
| `~\aire-motor\aire encender frio 22 alto` | Turns it on in cool mode, at 22 °C and high fan speed |
| `~\aire-motor\aire programar apagar 01:00` | Turns it off at 01:00 every day. You can end with `lun,mar,vie` (Monday, Tuesday, Friday) or `una-vez` (just once) |
| `~\aire-motor\aire` | Shows all the commands |

## Testing changes

The tests use a simulated AC and don't touch the real one. The second one drives the installed app, so run `instalar.ps1` first.

```powershell
~\aire-motor\venv\Scripts\python -X utf8 motor\probar.py
```

```powershell
powershell -ExecutionPolicy Bypass -File app\probar.ps1
```

The Android test takes about five minutes and needs an Android Studio emulator running Android 13 or newer. It builds a separate app, "Aire de prueba", which doesn't connect to the real engine or the real AC:

```powershell
powershell -ExecutionPolicy Bypass -File celular\compilar.ps1 -Prueba
```

```powershell
~\aire-motor\venv\Scripts\python -X utf8 celular\probar.py
```

## Privacy

- The AC's key and its address are kept in `%USERPROFILE%\aire-motor\aire.json`, outside this folder. They don't appear in the code or in the history, which keeps 30 days.
- Each phone you link gets that key, so that it can use the AC without the PC. It stays inside the app, where other apps can't read it. It isn't included in backups and doesn't move to a new phone: you have to link that one. If you remove the phone on the PC, it deletes the key the next time it finds the PC, if that's within a month. **If you lose the phone,** remove it on the PC. To make that key useless, add the AC to SmartLife again and connect it again in the app.
- The engine only listens inside the PC, and only obeys the programs you open with your Windows account: they use an internal password, which changes every time the engine starts. If you link a phone, it also opens an encrypted entrance on your home network, which only obeys the phones you accepted. It closes when the phones you removed have found out, or after a month.
- It goes out to the internet only when you connect the AC with the QR code. It asks Tuya for the list of your devices, saves the key of the AC you chose and closes the session.
- The Android app talks only to your PC and to the AC, inside your home.
- **Tuya still sees the AC,** even if you don't use SmartLife: its Wi-Fi board connects to Tuya's servers by itself. The app can't prevent it ([what you can do](docs/tuya.md#podemos-desvincularnos-de-tuya)).
- The pictures in this guide were made with a simulated AC and a simulated account.

## What's in this folder

| Where | What |
|---|---|
| `app/` | The taskbar app, in C# |
| `celular/` | The Android app, in Java |
| `motor/` | The engine, in Python |
| `instalar.ps1` | Installs or updates the engine and the PC app |
| [docs/requisitos.md](docs/requisitos.md) | What the app must do and how we'll know it's ready |
| [docs/dispositivo.md](docs/dispositivo.md) | The AC's data and what it really accepts |
| [docs/tuya.md](docs/tuya.md) | How to get the AC's key, with the QR code or by hand, and what to be careful with |
| [docs/arquitectura.md](docs/arquitectura.md) | How it's built and why, alternatives and risks |
| [docs/plan.md](docs/plan.md) | Phases and tasks |
| `CLAUDE.md` | Context to continue the project with Claude Code |

## License

You can use it, change it and share it for free, but you can't sell it or use it to make money. It's the [PolyForm Noncommercial 1.0.0](LICENSE.md).

AireSLife is an independent project. It isn't related to Tuya, SmartLife or Master-G.
