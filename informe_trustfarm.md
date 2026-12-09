# Informe de ingeniería inversa — TrustFarm 2.29.4

**Objetivo analizado:** `C:\Users\DATA\AppData\Local\TrustFarm` (y los datos que la app crea en el perfil del usuario)
**Fecha del análisis:** 26-10-2026
**Método:** análisis estático de los binarios (cadenas, metadatos PE/Rust), extracción y lectura del frontend web embebido, lectura de logs/bases de datos locales y consultas **solo de lectura (GET)** a la API local del agente que ya estaba en ejecución. No se ejecutó ni modificó nada en los teléfonos, no se desensambló función por función y no se capturó tráfico de red.

> Convención: **[Observado]** = visto directamente en archivos, logs o respuestas; **[Inferido]** = deducido de la evidencia; **[Desconocido]** = no se pudo verificar.

---

## 1. Resumen ejecutivo

TrustFarm es un **gestor de "granjas" de teléfonos Android** para automatizar cuentas de **TikTok, Instagram, Facebook, Spotify, YouTube y Gmail** desde un PC con Windows. Controla los teléfonos por **ADB** (USB o Wi‑Fi, puerto 5555), muestra sus pantallas en vivo con **scrcpy** y ejecuta "scripts" que imitan a un humano: calentamiento de cuentas (ver videos, likes, follows, guardados, comentarios), publicación masiva, follow/unfollow, DMs masivos, comentarios generados por IA, reposts, Marketplace, reproducción de canciones en Spotify, vistas en YouTube, registro/login de cuentas y SEO en Google.

Se compone de tres piezas:

| Pieza | Tecnología | Función |
|---|---|---|
| `TrustFarm.exe` (40 MB) | Rust + **Tauri 1.x** + WebView2, frontend **Vue 3** embebido | Ventana/GUI, actualizaciones, licencia, nube, lanza y vigila al agente |
| `agent-bin\agent.exe` (16 MB) | Rust (tokio, warp, rusqlite, reqwest, tungstenite) — "TrustFarm Agent v2" | Servidor local HTTP `127.0.0.1:50809` + WebSocket `51630`; ejecuta TODAS las automatizaciones en los teléfonos |
| `adb.exe` + `AdbWin*.dll` + `scrcpy-server` | Android Platform‑Tools + scrcpy 3.1 | Transporte hacia los teléfonos y espejo de pantalla |

**Procedencia [Observado]:** es un **fork/rebrand de TikMatrix** (producto chino de granjas de TikTok). Evidencias: el `<title>` del frontend es `Tik Matrix`; el agente busca `com.tikmatrix\scrcpy-server` y `com.tikmatrix\adb.exe`; el shell busca `C:\Program Files\TikMatrix\TikMatrix.exe`; variables `MATRIX_APP_WORK_DIR`, `MATRIX_APP_NAME`, `MATRIX_TARGET_APP`; endpoints heredados (Stripe, Alipay, cripto, `api.niostack.com`); i18n en chino y ruso de origen. Fue reescrito/extendido mayoritariamente **en español** (logs, errores y comentarios internos en español rioplatense/peruano) por el publicador **trustmind.online** (repositorio de releases `github.com/danteod99/trustfarm-releases`, soporte WhatsApp +51 955 477 423 — Perú). Compilado en una máquina cuyo usuario es `C:\Users\Usuario` (rutas de Cargo embebidas).

---

## 2. Identificación de los archivos

| Archivo | Tamaño | SHA‑256 | Notas |
|---|---|---|---|
| `TrustFarm.exe` | 40 246 784 | `a0a283d0…82f44e2f` | v2.29.4, "TrustFarm Device Farm Manager by trustmind.online", **sin firma Authenticode**. Compilador rustc commit `58cf8f9c35b3…` |
| `agent-bin\agent.exe` | 16 387 584 | `93e81e9c…ae9f360` | Sin metadatos de versión; se identifica como "TrustFarm Agent v2" |
| `agent-bin\adb.exe` | 5 969 000 | `0e606318…e8d856af7` | ADB oficial de Google |
| `agent-bin\AdbWinApi.dll` / `AdbWinUsbApi.dll` | 108 136 / 73 320 | — | Drivers ADB |
| `agent-bin\scrcpy-server` | 90 640 | `958f0944…b86c0` | scrcpy‑server 3.1 (jar que se sube al teléfono) |
| `i18n\en.json`, `zh.json` | 57 c/u | — | Restos de plantilla ("Hello/Goodbye"); no se usan |
| `uninstall.exe` | 76 257 | — | Desinstalador NSIS (bundler de Tauri) |

**Stack de Tauri [Observado]:** `tauri-utils 1.5.4`, `tauri-runtime 0.14.3`, `tao 0.16.9`, WebView2 (`EBWebView`), plugin `tauri_plugin_deep_link`, updater con firma **minisign**, logger `flexi_logger`.
**Crates del agente [Observado]:** tokio 1.51, warp 0.3.7, hyper 0.14/1.9, reqwest 0.13.2, rusqlite 0.39 (SQLite embebido), tokio‑tungstenite 0.21, rustls 0.23 + aws‑lc‑rs, image 0.25 / png 0.18, regex 1.12, serde_json, sha2, curve25519‑dalek (verificación Ed25519 de licencias), windows‑registry.

---

## 3. Arquitectura general

```
┌──────────────────────── PC Windows ────────────────────────────────────┐
│  TrustFarm.exe (Tauri 1 + WebView2)                                     │
│   ├─ GUI Vue 3 (embebida, protocolo tauri://localhost)                  │
│   │    ├─ HTTP  → http://localhost:50809/api/...   (tareas, equipos…)  │
│   │    ├─ WS    → ws://127.0.0.1:51630              (video + control)   │
│   │    └─ HTTPS → Supabase jlxaubqvgjahcsnotvih    (cuenta, licencia,   │
│   │               cuentas, acceso remoto, métricas)                     │
│   └─ Núcleo Rust: actualizaciones, aprovisiona/lanza/vigila agent.exe, │
│                   cifrado DPAPI, deep links trustfarm://, IPC           │
│                                                                         │
│  agent.exe (Rust)  127.0.0.1:50809 (HTTP/warp) + :51630 (WebSocket)     │
│   ├─ tasks.db / groups.db (SQLite)                                      │
│   ├─ motor de automatización (uiautomator + input + ADBKeyboard + IA)   │
│   ├─ scrcpy manager (adb reverse + app_process)                         │
│   └─ adb.exe  ──────────────────────────────────────────────┐          │
└──────────────────────────────────────────────────────────────┼──────────┘
                                                               │ ADB (USB o TCP :5555)
                                    ┌──────────────────────────▼─────────────┐
                                    │ Teléfonos Android (aquí: 7× Galaxy S9  │
                                    │ SM‑G960U en 192.168.1.51‑64:5555)      │
                                    │  TikTok / Instagram / Facebook /       │
                                    │  Spotify / YouTube / Gmail / Chrome    │
                                    └────────────────────────────────────────┘
Servicios externos: GitHub releases (updates), Anthropic/OpenAI/Gemini (IA),
Google Analytics (G‑Q561BCJ3LJ), apkpure/github (APKs auxiliares).
```

- La GUI **nunca toca ADB directamente**: todo pasa por la API REST del agente o por comandos IPC de Tauri.
- El agente escucha **solo en 127.0.0.1**; el WebSocket rechaza conexiones que no vengan "de la app de esta PC" (verificación de `Origin`, módulo `origen.rs`).
- Un tercer puerto (`wssport.txt`, valor 0) está reservado y sin uso en esta instalación.

---

## 4. Archivos y carpetas que crea en el sistema

| Ruta | Contenido |
|---|---|
| `%LOCALAPPDATA%\TrustFarm\` | Programa instalado (sección 2) |
| `%APPDATA%\com.trustfarm\bin\` | Copia "aprovisionada" de `agent.exe`, `adb.exe`, DLLs, `scrcpy-server` (+ `*.old` de la versión anterior) y `.agent-runtime-stamp` (nombre:tamaño:mtime de cada binario) |
| `%APPDATA%\com.trustfarm\data\tasks.db` | SQLite: `tasks`, `task_logs`, `interaction_events` |
| `…\data\groups.db` | SQLite: `groups`, `device_group` |
| `…\data\app_state.json` | Estado de la GUI (ver abajo) |
| `…\data\known_devices.json` | IP:puerto de los equipos conocidos (para reconexión) |
| `…\data\follow_back_settings.json`, `*_settings.json` | Última configuración de cada formulario/script |
| `…\data\interaction_salt` | Sal (64 hex) para anonimizar el "actor" de las interacciones |
| `…\cloud_keys\<md5>` + `cloud_keys.dpapi` | Claves privadas ADB descargadas de la nube (copia cifrada con DPAPI) |
| `…\license_last_good.token`, `license_last_seen_now.txt` | Último token de licencia válido y anti‑retroceso de reloj |
| `…\port.txt` (50809), `wsport.txt` (51630), `wssport.txt` (0), `agent.pid` | Coordinación GUI↔agente |
| `…\logs\agent.log`, `TrustFarm_rCURRENT.log` | Logs (rotación por tamaño, `LOG_ROTATE_MAX_MB`, `LOG_ROTATE_KEEP_FILES`) |
| `…\upload\{apk,avatar,material,ui}`, `download\`, `tmp\` | Material subido, resultados de scraping (`download/…`), descargas de actualización |
| `%LOCALAPPDATA%\com.trustfarm\EBWebView\` | Perfil WebView2 de la GUI |
| `%USERPROFILE%\.trustfarm\device.cfg`, `%LOCALAPPDATA%\.trustfarm\device.cfg` (y `%PROGRAMDATA%`) | **"Candado" de licencia por equipo** replicado en 3 lugares (`device_licensing/replicas.rs`), contenido ofuscado (hex) |
| Registro `HKCU\Software\Classes\trustfarm\shell\open\command` | Protocolo `trustfarm://` (login con Google desde el navegador → `trustfarm://auth`) |

`app_state.json` guarda (solo nombres de campos, [Observado]): `app_machine_id`, `license_token`, `license_cache`, `identity.user`, `supabase.session` (**cifrada `sealed:v1:` con DPAPI**), verificadores PKCE de Supabase (cifrados), `device_fp_map`, `device_order`, `free_device_lock`, `scrcpy`, `gridCardHeight`, `locale`, `isDark`, `ip_1…ip_5`/`scan_port` (último rango escaneado), `update_postpone_state`, `accounts.failwatch.v1.<user>`, `accounts.periodicCheck.v1.<user>`, `tutorial_welcome_seen`, `agent`.

---

## 5. Secuencia de arranque (reconstruida de los logs)

1. `TrustFarm.exe` detecta proxy del sistema (registro `Internet Settings`, `netsh winhttp show proxy`, variables `HTTP(S)_PROXY`/`NO_PROXY`); las llamadas a `localhost:50809` siempre saltan el proxy.
2. Mata procesos previos `agent.exe` y `script.exe` (`taskkill`). *(`script.exe` es un resto de TikMatrix.)*
3. Lee el **código de distribuidor** (`distributor.txt` en recursos o junto al exe; si no hay → `OFFICIAL`). Sirve para atribuir instalaciones a revendedores.
4. Carga la página (Vue) y llama a `initialize_app{check_updates, silent, check_tauri_update}`.
5. **Actualización de la app**: consulta `…/trustfarm-releases/releases/latest/download/latest.json` (firma minisign; instalación MSI vía PowerShell `msiexec /i … /passive /promptrestart`).
6. **Actualización de "librerías"**: descarga `libs.json?time=<epoch>` (cabecera `X-App-Id`). Librerías conocidas: `agent`, `scrcpy`, `platform-tools` (adb), `PaddleOCR-json`. Si la versión remota difiere, descarga a `tmp\`, **pausa el monitor del agente**, mata el agente, copia a `bin\` ("copia verificada": compara hash con lo descargado), relanza y espera a que responda en el puerto antes de guardar la versión. Si el agente no responde, descarta la marca y reinstala en el próximo arranque.
7. Aprovisiona el runtime del agente (`agent-bin` → `%APPDATA%\com.trustfarm\bin`), comprueba **Visual C++ Redistributable** (`vcruntime140*.dll`) y lanza `agent.exe` (guarda PID).
8. **Agente**: barrido de "assets huérfanos", localiza adb, restaura las **claves ADB de la nube** y las ofrece a adb vía `ADB_VENDOR_KEYS` (reinicia el servidor adb), arranca `adb start-server`, comprueba gnirehtet (tethering USB inverso, apagado salvo que exista `tether_usb.flag`), abre WebSocket y HTTP, escribe `port.txt`/`wsport.txt`, marca como `failed` las tareas que quedaron "running" (`orphaned (agent restart)`), carga `known_devices.json` y el **watchdog** reconecta por IP los equipos caídos.
9. La GUI espera `readiness` (sondea `port.txt` + HTTP), reporta la instalación del distribuidor (`/api/report_distributor_install`), pide `adb_keys`, `scrcpy_max_sessions`, `settings`, `group`, `device`, `running_task`, y empieza a sondear `running_task/detail` cada **2 s** y `task` cada **60 s**.
10. El **monitor** del agente (AgentMonitorConfig: `check_interval_seconds`, `max_restart_attempts`, `restart_cooldown_seconds`) lo reinicia si muere; si supera el máximo muestra "agentGaveUp".
11. Bucles permanentes del agente: **keep‑alive** cada ~50 s (`input keyevent KEYCODE_WAKEUP`, `wm dismiss-keyguard`, `settings put global stay_on_while_plugged_in 7`), `device_watch` (cambios en `adb devices`), `ADB health-check`, `wifi-guard`, `locale-guard`.
12. Al cerrar la ventana: si hay tareas corriendo, pregunta ("closeWithTasks…"); al confirmar, mata agente y procesos.

---

## 6. Interfaz gráfica (GUI)

### 6.1 Tecnología
- **Vue 3** (mayormente Options API, 113 componentes con nombre) empaquetado con **Vite** (`index-D5jFxueQ.js`, 7,1 MB; `index-C9LBtHKd.css`, 259 KB). Embebido comprimido con Brotli dentro de `TrustFarm.exe` y servido por `tauri://localhost`.
- **Tailwind CSS v4 + DaisyUI** (clases `btn`, `modal`, `drawer`, `tabs`, `select-bordered`…), temas `[data-theme=trustfarm]` y `[data-theme=dark]`; fuentes del sistema y JetBrains Mono/Cascadia Code para consolas.
- **Font Awesome** (iconos `fa-solid`/`fa-brands`).
- **vue‑i18n** con **21 idiomas**: en, zh‑CN, ru, ar, de, **es ("Español Latinoamericano")**, fr, he, hi, id, it, ja, ko, nl, pl, pt, sv, th, tr, uk, vi (2 224 textos por idioma).
- **Supabase JS** (auth + base de datos + realtime + storage).
- **SheetJS (xlsx)** para importar/exportar Excel/CSV/ODS; **marked** (Markdown de changelogs); **Tesseract.js** WASM (OCR en el navegador, varias variantes SIMD/LSTM); **QR code**; **WebCodecs `VideoDecoder`** (H.264 `avc1.42001f`, aceleración por hardware) para el espejo de pantallas.
- **Google Analytics** `G-Q561BCJ3LJ` cargado en `index.html` (telemetría de uso).
- Imágenes propias: `panelInstagram`, `panelFacebook`, `panelSpotify`, `panelGmail`, `panelAutomatizaciones`, `agregarEquipos`.

### 6.2 Estructura de pantallas y componentes
- **TitleBar / Sidebar / SidebarProfile / RightBars**: barra propia, navegación (Dispositivos, Tareas, Cuentas, Grupos, Material, Ajustes, Soporte, Tutoriales), perfil del usuario TrustMind y licencia (`LicenseBadge`).
- **DeviceGrid / Device**: rejilla de teléfonos con video en vivo; selección por clic o arrastre (`MarqueeSelect`), numeración de equipos, ocultar equipos, grupos, orden personalizado, altura de tarjeta, modo "Big Screen" (ventana separada o acoplada).
- **Paneles por plataforma (`PlatformActions`)**: pestañas TikTok, Instagram, Facebook, Gmail, Spotify, YouTube con botones agrupados por secciones *Cuenta, Contenido, Crecimiento, Marketplace, Escuchar, Promoción, Datos* (detalle en §7).
- **Diálogos de cada script** (uno por automatización): `AccountWarmup*FormFields`, `PostFormFields`, `ReelFormFields`, `MultiPostDialog`, `FollowBack`, `Unfollow`, `UnFollowAll`, `MassDM`, `MassDMIg`, `FbMassMessageDialog`, `FbConnectDialog`, `AICommentDialog`, `BoostComments`, `BoostPosts`, `SuperMarketingDialog`, `InteractUser`, `MatchAccounts`, `SwitchAccountDialog`, `ScrapeAdsCodeDialog`, `SpotifyLoginDialog`, `SpotifyRegisterDialog`, `SpotifyLibraryDialog`, `TiktokRegisterDialog`, `TiktokEmailRegisterDialog`, `TiktokGoogleRegisterDialog`, `YoutubeSearchWatchDialog`, `YoutubeWatchLinksDialog`, `SeoSearchAutomation`, `TestScriptDialog`.
- **Herramientas de depuración**: `DeviceDebugDialog`, `DeviceElementInspector`, `DeviceHierarchyViewer`, `DeviceScreenCanvas`, `TreeNode` (vuelca el árbol uiautomator, busca nodos, copia bounds/resource‑id/text, doble clic = tap, descarga XML).
- **Macros y pipelines**: grabador de macros (grabar lo que haces a mano en la vista grande y repetirlo → `replayRecording`), "Pipeline Builder" que encadena acciones/comandos ADB con retardos (guardado en `trustfarm_pipelines`).
- **Comandos ADB personalizados** y terminal ADB (abre PowerShell con adb en el PATH).
- **Account Manager**: lista de cuentas (sincronizada con "My accounts" de trustmind.online), importación masiva (`user:pass`, `user:pass:2fa`, `email:pass`, `user:pass:email:emailpass:2fa`), estados (asignada, bloqueada, 2FA inválido, contraseña incorrecta, verificación…), detección de sesiones abiertas en los teléfonos, comprobación periódica de sesión.
- **Tareas**: lista paginada, filtros, logs por tarea, pausar/reanudar/detener, reintentar fallidas, "Stop all".
- **Plantillas de horario** (`ManageScheduleTemplates`, `EditScheduleTemplate`, `TimeSlotsDialog`): días de la semana + franjas horarias + script.
- **Ajustes** (`Settings`, `SettingsSections`, `General`): idioma, apariencia, **Screen Cast** (resolución de grilla/vista grande, fps, vistas simultáneas 4–60, apagar pantalla al espejar), **IA** (proveedor/URL/modelo/API key), **Proxy rotation** (URL de rotación y prueba), **Device Provisioning** (zona horaria según proxy, bloqueo de fuga de IP/WebRTC con Magisk), **Publication stats**, **Interaction sync**, **Periodic session check**, **Spotify auto‑login**, **Remote access**, **ADB keys (admin)**, **White label** (logo, nombre, web, email/Telegram/WhatsApp de soporte), opciones de tareas (reintentos automáticos, orden aleatorio, intervalos).
- **Licencia y pagos** (heredado de TikMatrix): `LicenseActivation`, `LicenseGate`, `LicenseManagementDialog`, `LicenseMigrationDialog` (migrar a otro Machine ID), `PricingTable`, `PlanCard`, `PaymentButtons` (Stripe, Alipay, cripto/USDT con QR), `SubscriptionStatus`.
- **Soporte** (`SupportCenter`, `SupportForm`, `ContactSupport`): tickets con adjuntos y logs de los equipos. *En esta versión el agente responde "Unimplemented" a `/agent/api/support/*`.*
- **Tutoriales** (`TutorialCenter`, `TourOverlay`, `WelcomeInvitation`) y **actualizaciones** (`UpdateBanner`, `UpdateDialog`).

### 6.3 Espejo de pantalla
1. La GUI abre `ws://127.0.0.1:51630` y envía el serial del equipo.
2. El agente crea `adb reverse localabstract:scrcpy_<scid> → tcp:<puerto>`, sube `/data/local/tmp/scrcpy-server.jar` y ejecuta `CLASSPATH=… app_process / com.genymobile.scrcpy.Server 3.1 scid=… video=true audio=false control=true max_size=360|720 …`.
3. Recibe el socket de video (H.264) y el de control; reenvía el video por WS a la GUI, que lo decodifica con WebCodecs. Toques/teclas de la GUI viajan por el socket de control de scrcpy.
4. Calidades: rejilla 200×360 @15 fps; vista grande 408×720 @24 fps (configurable). Límite de sesiones simultáneas (`scrcpy_max_sessions`, aquí 60).
5. Hay una segunda instancia de scrcpy **solo de control/portapapeles** (`trustfarm-analytics-scrcpy.jar`, `video=false … clipboard_autosync=false`) usada para leer enlaces copiados (`trustfarm:waiting-for-post-link`) y el portapapeles del teléfono ("Copy from phone").

---

## 7. Catálogo de tareas y cómo se ejecuta cada una

### 7.1 Cómo se lanza una tarea
1. El usuario pulsa un botón → se abre el diálogo del script → se guardan sus valores en `<script>_settings.json`.
2. La GUI envía `POST /api/task/run_now_by_account` con `{script_name, serials[], script_args(JSON string)}`. A `script_args` se le añaden `_license` (token `tfl1`) y `_machine_id` (**"signExecution"**), además de `batch_index`, `batch_size`, `caption_offset`, `enable_multi_account`, `rotate_proxy`, `platform`, etc.
3. El agente valida la licencia (plan, nº de equipos, plataformas permitidas), **descarta equipos que ya tienen una tarea corriendo** ("ya tiene una tarea corriendo; se omite"), recorta a la cantidad permitida y crea una fila en `tasks` por equipo (`batch_id` = `<script>_<HHMM>`).
4. Ejecución por equipo en hilo propio: arranque escalonado (`stagger_seconds`, `stagger_group`), espera si es programada (`start_at`), "Starting task…", despierta la pantalla, `am force-stop` de la app objetivo ("for clean start"), concede permisos con `pm grant` (cámara, micrófono, almacenamiento, `READ_MEDIA_*`, ubicación), y ejecuta la rutina.
5. Cada paso escribe en `task_logs`; al terminar: `UPDATE tasks SET status, result, error, completed_at`. Estados: **0 pendiente, 1 corriendo, 2 completada, 3 fallida**. Soporta pausa/reanudación/detención (por id o por serial), reintentos (`retry_all`, máx. configurable) y panics capturados (marca `failed`).
6. Código de respuesta `40004` = "no hay cuentas asignadas"; si el script no existe → `Unknown task type`.

### 7.2 Primitivas de automatización (motor del agente)
- **Leer pantalla**: `uiautomator dump /sdcard/_tf_uidump.xml` (o `exec-out uiautomator dump /dev/tty`) con reintentos "robusto/paciente" (detecta uiautomator muerto `137/Killed` o sin *idle* cuando hay video); parsea `<node bounds resource-id text class content-desc clickable…>`. Mata servicios uiautomator ajenos (Appium, GenFarmer) que bloquean el dump.
- **Selectores propios** (mini‑lenguaje): `id:<resource-id>`, `desc:`/`dc:` (content‑desc exacto/contiene), `text:`/`tc:` (texto exacto/contiene), `class:`, `desc_contains:`, alternativas con `|`. Incluyen variantes en **español, inglés y chino** y los *resource‑id* ofuscados de cada versión de TikTok (p. ej. `com.zhiliaoapp.musically:id/ef2|cf9|…`).
- **Actuar**: `input tap`, `input swipe`, `input keyevent` (BACK, HOME, ENTER, DEL, MEDIA_PLAY/PAUSE/NEXT, WAKEUP…), `am start -n …`, `monkey -p <pkg> -c LAUNCHER 1`, deep links (`am start -a VIEW -d fb://reels`, `instagram://user?username=`, `spotify:search:`, URLs de TikTok/IG/FB/YouTube).
- **Escribir texto**: instala/activa **ADBKeyboard** (`com.android.adbkeyboard/.AdbIME`, descargado de GitHub `senzhk/ADBKeyBoard`) y escribe por `am broadcast` en tandas (soporta emojis/acentos); borra con `ADB_CLEAR_TEXT` o con teclas; *fallback* `input text`.
- **Verificar primer plano**: `dumpsys window | grep mCurrentFocus`, `dumpsys activity activities | grep mResumedActivity`, `pidof`; si otra app tapa la objetivo, la reabre o aborta "para no tocar la app equivocada".
- **Cerrar popups**: busca botones "Ahora no / Not now / Cerrar / Permitir / Aceptar y continuar…", hojas de Meta AI, avisos de cuenta restringida, captchas (aborta si aparece "no eres un robot").
- **Perfiles de dispositivo** (`device_profiles.json`, `profile.rs`): modelo, tamaño de pantalla, densidad, relación de aspecto, *preset* de coordenadas (p. ej. "16:9 Note8 nativo"), detección de plegables (`feature:hinge_angle`). Tarea `calibrateSelectors` verifica qué selectores resuelven en la pantalla actual.
- **Coordenadas de respaldo**: si no encuentra un nodo, toca por fracción de pantalla del *preset* ("xtap_radius fallback", "por coordenada del preset").
- **OCR**: Tesseract.js (GUI) y PaddleOCR‑json (librería descargable) para leer resultados no accesibles (p. ej. SEO).
- **IA de visión** (`vision.rs`): toma `screencap`, la envía a **Anthropic `claude-haiku-4-5-20251001`** (`https://api.anthropic.com/v1/messages`) con prompts "Find the … on this Android screenshot" y "decide whether the following has succeeded… return JSON {success, reason}". Si no hay clave, usa coordenadas fijas.
- **Navegación por IA** (login): si el flujo fijo falla, entra en "AI nav recovery" (máx. 8 pasos): la IA devuelve JSON `{"action":"tap|type|key|swipe|done|fail",…}` y escribe credenciales mediante centinelas `<username>`, `<password>`, `<2fa>` (no se envía la credencial literal al modelo).
- **Generación de texto IA** (`generate_comment`, `generate_dm`, `generate_text`): proveedores compatibles OpenAI (`/v1/chat/completions`), Anthropic (`/v1/messages`) y Gemini (`generativelanguage.googleapis.com/v1beta/openai`); prompt con persona, idioma, tema, "variante #N", lista de comentarios ya usados para no repetir; reintenta si el proveedor está saturado; textos de respaldo si falla.
- **Humanización**: probabilidades por acción (like/follow/save/comment/repost), "intensidad" por dispositivo estable por serial, variabilidad entre equipos, **ruido ±** en cada decisión, distribución del tiempo de vista (uniforme, **beta**, **exponencial**), intervalos aleatorios entre videos/tareas, orden aleatorio de tareas, arranque escalonado.
- **Material/medios** (`assets.rs`): sube videos/imágenes a `/sdcard/DCIM/TrustFarm…` o `DCIM/Camera`, fuerza `MEDIA_SCANNER_SCAN_FILE` / `content update … is_pending=0`, reparte archivos de un "pool" con *claim* exclusivo o reutilizable, mueve a `usados`, devuelve huérfanos al pool, y limpia la galería (`content delete …`, `rm -rf /sdcard/DCIM/*`…). Captions desde `.txt` gemelo o desde la GUI (multilínea o **spintax** `{a|b}`).
- **Registro de interacciones** (`interaction_log`): cada like/comentario/repost queda en `interaction_events` (outcome `confirmed/attempted/already_done/failed`) para **no repetir** (los botones de like/repost son *toggles*) y opcionalmente sincronizar a la nube.

### 7.3 TikTok (paquetes `com.zhiliaoapp.musically` global / `com.ss.android.ugc.trill` Asia)
| Botón | script | Qué hace y cómo |
|---|---|---|
| Login | `login` | Abre TikTok, flujo "usar teléfono/correo/usuario", escribe credenciales, 2FA; recuperación por IA si falla. Aviso: captchas/códigos los resuelve el usuario. |
| Register | `register` / `registerGoogle` | Alta con email+contraseña generada (8–20, letras y números; el usuario resuelve código y captcha, espera `captcha_wait_secs`) o con un Gmail del equipo (elige cuenta Google, fecha de nacimiento ≥18, nombre de usuario opcional). Guarda la cuenta en Accounts. |
| Fill Profile | `profile` | Cambia avatar (desde carpeta; exige galería limpia), apodo, bio, etc. |
| Switch Account | `switchAccount` | Abre el selector de cuentas del perfil, toca la cuenta objetivo o rota a otra; **verifica con IA** que el perfil activo sea el esperado. |
| Match Account | `matchAccount` | Detecta las cuentas logueadas en cada equipo para el modo multi‑cuenta. |
| Mass post | `post` / `pushMedia` | Sube un video distinto por equipo (orden, carpeta o manual), pega caption con ADBKeyboard, sonido opcional (favoritear y usar), etiqueta IA, producto, privacidad; toca Publicar, espera subida y **verifica** contando miniaturas del perfil antes/después. Modo *dry run*. |
| Warmup | `accountWarmup`/`account_warmup` | Ve el feed "Para ti" o busca temas (filtro Videos/Usuarios/Hashtags…), mira cada video un tiempo aleatorio, y según probabilidades da like (doble tap/corazón), sigue al autor, guarda en Favoritos, comenta (plantillas o IA), pausa/reanuda. Resume "Warmup complete: processed N". |
| AI Comment | `aiComment` (`ai_comment`) | Abre cada enlace de post (o llega por el perfil y localiza el video por **fecha**), da like (sin quitar uno existente), abre la barra "Agregar comentario", genera texto con IA (persona/idioma/tema), lo escribe, relee antes de publicar y confirma en pantalla. Reparte N comentarios por equipo × URLs. |
| Boost Lives | `boostLives`/`boost_live` | Busca `@usuario` o término, entra al LIVE (`LivePlayActivity`), mira X segundos, ráfagas de likes con *jitter* hasta un objetivo/ritmo por minuto, comentarios periódicos (orden aleatorio/secuencial, emojis). |
| Follow | `followBack` | Pestañas: "Follow back" (abre Seguidores y sigue de vuelta hasta un tope, mensaje de bienvenida opcional) y "Follow by username" (busca cada @, filtro Usuarios, confirma el @ en el perfil, toca Seguir; no deja de seguir si ya sigue). |
| Unfollow | `unFollowAll` / `unfollow_accounts` | Deja de seguir a todos o a una lista, confirmando el @ antes de tocar. |
| Scrape Users | `scrapeUsers` | Junta handles de seguidores/seguidos de un usuario o por palabra clave (~50 por limitación de TikTok) → `.txt` en `download/`. |
| Interact User | `interactUser` | Abre el perfil de un usuario, recorre sus videos y da like/guarda según porcentajes. |
| View user videos | `view_user_videos` | Entra por **enlace directo** al video objetivo (o cuenta posiciones en la grilla), mira X s, "paradas del cubo" (swipes abajo/arriba) saltando anuncios y videos ajenos, re‑entradas con espera base +1–35 %. |
| Repost | `tkShareRepost` | Abre cada video, verifica que es el correcto y pulsa "Repost" una sola vez (es un interruptor). |
| (otros) | `deletePost`, `privacySettings`, `boost_comment`, `superMarketing`, `collectPostAnalytics`, `scrapeAdsCode` | Borrar posts con ≤ N vistas; cambiar privacidad/comentarios/reutilización en posts filtrados por vistas; like/reply a comentarios objetivo; "Super Marketing" (dataset de usuarios/enlaces → follow, DM, comentario); recoger métricas de publicaciones; extraer códigos de anuncio de posts. |

### 7.4 Instagram (`com.instagram.android`)
| Botón | script | Detalle |
|---|---|---|
| Login | `login` (platform=instagram) | Máquina de estados (`Welcome`, `have_profile`, `Form`, `AccountSwitcher`, `SaveLoginInfo`, `CodeRequired`, `WrongPassword`…), máx. 14 pantallas; o abre la app (`monkey`). |
| Logout | ADB `pm clear com.instagram.android` | Borra datos de la app. |
| Post | `post` | Reel/Historia/Feed: botón "+", elige celda de galería, "Siguiente", caption, etiqueta IA, **programación** (elige fecha/hora en el calendario de IG), publica y confirma en el perfil. |
| Mass post | `post` (multipost) | Un video por equipo. |
| Warmup | `accountWarmupIg` (`account_warmup_ig`) | Reels por tema o feed: like (confirmado), seguir autor, guardar, repost, comentar. |
| Follow | `followBack` | Follow back (abre lista de seguidores desde el contador) o seguir por usuario (buscador o enlace `instagram.com/<user>`). |
| Unfollow | `unfollow` | Busca en "Seguidos" con el buscador o recorre la lista; confirma nombre antes de dejar de seguir. |
| Scrape Followers | `scrapeFollowers` | Junta seguidores → `.txt`. |
| Mass DM | `massDmIg` | Abre el perfil (búsqueda o `ig.me/m/`), botón Mensaje, escribe un mensaje distinto por equipo (o IA), Enviar; los no contactables van a `ig_dm_no_enviados_<serial>.txt`. |
| Mass Comment | `massComment` | Comentarios únicos repartidos entre cuentas y posts objetivo. |
| Repost | `igShareRepost` | Repost de reels (interruptor; recuerda lo ya hecho). |

### 7.5 Facebook (`com.facebook.katana`, Messenger `com.facebook.orca`)
| Botón | script | Detalle |
|---|---|---|
| Login / Logout | ADB `am start …LoginActivity` / `pm clear` | — |
| Post Reel | `fbPostReel` | Sube un video ya editado como reel, caption, audiencia; confirma por contador del perfil. |
| Post Story / Post Status | `postStory` / `postStatus` | Historia con imagen; estado de texto con audiencia (detecta "cuenta restringida"). |
| Warmup | `accountWarmupFb` (`account_warmup_fb`) | Reels por tema (o `fb://reels`), reacciones, seguir, guardar, comentar con IA. |
| Follow & Join | `fbConnect` | Busca personas/páginas/grupos/eventos por nombre exacto: seguir, unirse a grupos, marcar interés, o deshacer; lo no procesado va a un `.txt`. |
| Scrape Users | `scrapeUsers` | Personas desde resultados. |
| Mass Message | `fbMassMessage` | Busca a la persona, abre el primer perfil, verifica el nombre en el chat, escribe (texto o IA "primer mensaje"), envía; `fb_mm_no_enviados_*`. |
| Mass Comment / Like Post | `fbMassComment` / `fbPostLike` | Abre cada post o reel, localiza la fila de acciones leyendo la pantalla, reacción (Like/Love/Haha/Wow/Sad/Angry/Care), comentario con IA; repeticiones con refresco. |
| Share to profile | `fbShareRepost` | Comparte cada reel/video en el perfil una sola vez por enlace. |
| Marketplace Search | `fbMarketplaceSearch` | Busca, hace scroll y guarda N anuncios (`posts.md`, `posts.json`, fotos) en `download/posts-marketplace`. |
| Marketplace Sell | `fbMarketplaceSell` | Crea un anuncio (título, precio, categoría, estado, descripción, hasta 10 fotos), ocultar a amigos, respuesta automática, *boost*. |
| (otros en el agente) | `join_groups`, `add_friends`, `marketplace_browse/message/save` | Unirse a grupos por nombre; navegar Marketplace; escribir a vendedores ("Hi, is this still available?"); guardar anuncios. |

### 7.6 Gmail / Google (y SEO)
- **Login / Add account / Open inbox / Switch account**: tareas ADB que abren `ADD_ACCOUNT_SETTINGS (com.google)`, `ConversationListActivityGmail` o `SYNC_SETTINGS` para que el operador actúe.
- **Device Provisioning**: zona horaria acorde al proxy y bloqueo opcional de fuga de IP (requiere Magisk).
- **SEO / Search Positioning** (`seoRun`): en Chrome o la app de Google, busca palabras clave (rotación por equipo, importables desde Excel/CSV), recorre páginas hasta encontrar el dominio/ruta objetivo (por **Chrome DevTools**: `adb forward tcp:0 localabstract:chrome_devtools_remote` + `Runtime.evaluate`, o por **OCR**), hace clic, navega X segundos con scroll aleatorio y vuelve a HOME. Opciones: excluir/solo patrocinados, *fallback* primer resultado, inicio escalonado.

### 7.7 Spotify (`com.spotify.music`)
| Botón | script | Detalle |
|---|---|---|
| Open / Logout / Close popups | ADB / `pm clear` / `dismissAppPopups` | — |
| Log in | `login` (platform=spotify) | Con cuenta de Accounts (email:pass) o con el Google del equipo (`use_google`, `stop_if_new`). |
| Sign up | `spotifyRegister` | Alta por email o Gmail del equipo: nombre, fecha (≥18), género, artistas favoritos (datos aleatorizables). |
| Warmup (Listen) | `accountWarmup` (spotify) | Reproduce fuentes (playlist/URI o búsqueda por tema), ~31 s por canción (Spotify cuenta el *stream* a los 30 s) o canciones completas, like a canciones, salta anuncios. |
| Follow / Unfollow Artists | `followBack` (`unfollow:true`) | Busca cada artista con el filtro Artistas y sigue/deja de seguir sin tocar los ya en ese estado. |
| Promote song | `spotifyPromote` | Reproduce una canción por enlace o nombre y la mantiene sonando; re‑busca cada N min; guardar/seguir artista una vez. |
| Create playlist | `spotifyCreatePlaylist` | Busca cada canción, la reproduce y la añade a la playlist (crea si no existe, sin duplicar). |
| Library | `spotify_scrape_library` | Lee cuenta, canciones que te gustan y artistas seguidos → exportable a CSV/JSON. |
| (otros) | `spotify_like_tracks`, `spotify_skip_tracks`, `spotify_search_play`, `spotify_play_playlist`, `spotify_shuffle_play`, `spotify_open_library` | Utilidades internas. |

### 7.8 YouTube (`com.google.android.youtube`)
- **Open**, **Log in** (`youtubeLogin`: usa la cuenta Google del equipo), **Log out** (`youtubeLogout`: modo incógnito, no toca Gmail/Spotify).
- **Search and watch** (`youtubeSearchWatch`): busca una palabra clave al azar, hace scroll hasta encontrar el video por título o canal (respaldo: busca por título), lo mira; los anuncios no cuentan.
- **Watch by link** (`youtubeWatchLinks`): abre enlaces (videos/Shorts/youtu.be) y mira un % aleatorio (mínimo 30 s); like/suscribir/comentar por probabilidad (comentarios fijos o IA).

### 7.9 Herramientas generales
`initDevice`/`grant_config` (lee resolución/densidad/preset una vez), `install_apk`/`uninstall_apk`, `clear_gallery`, `set_text`/`get_clipboard` (pegar texto del PC en todos los equipos o copiar del teléfono), `open_tiktok`/`stop_tiktok`/`clear_data`/`grant_tiktok`, cambio de idioma del sistema (APK `net.sanapeli.adbchangelanguage` + `setprop persist.sys.locale`), conexión Wi‑Fi (APK `com.steinwurf.adbjoinwifi`), **testScript** (toca centro, swipe, back), **replayRecording** (macros), comando ADB libre en varios equipos.

---

## 8. Gestión de dispositivos

- **Conexión**: USB o ADB por Wi‑Fi (`adb connect IP:5555`); **escaneo TCP** de rangos (`/agent/api/tcp_scan`), **teléfonos en la nube** guardados (`cloud_phone_connect`, campo "Auth Code" para GeeLark).
- **Claves ADB de la nube** (`cloud_keys.rs`, `/agent/api/adb_keys`): los administradores suben archivos `adbkey` privados en la web; se distribuyen a todas las licencias (o a las asignadas) y el agente los entrega a adb con `ADB_VENDOR_KEYS`. Así una PC nueva queda autorizada en teléfonos que ya confiaban en esa clave.
- **Watchdog**: reconecta automáticamente por IP los equipos conocidos caídos.
- **wifi‑guard**: vigila `dumpsys wifi` (estado del suplicante) y cuenta "ticks" desconectados.
- **locale‑guard**: restaura el idioma del sistema si cambia (los flujos dependen de textos en es/en).
- **gnirehtet** (opcional, `tether_usb.flag`): internet por USB inverso, acepta el diálogo VPN.
- **Grupos** (`groups.db`) para repartir configuraciones distintas (p. ej. warmup por grupo).
- **Bloqueo por plan**: `free_device_lock`, `device_fp_map`, "DeviceLimitDialog".

---

## 9. API local del agente (`http://127.0.0.1:50809`)

Respuestas `{code, data}`. Rutas implementadas (lista de rutas del binario + uso en la GUI):

- **Tareas**: `GET/POST/DELETE /api/task`, `/api/task/run_now_by_account`, `/api/task/logs`, `/api/task/pause`, `/api/task/resume`, `/api/task/stop`, `/api/task/retry_all`, `/api/task/count_by_status`, `/api/task/delete_all`, `/api/running_task`, `/api/running_task/detail`, `/api/scrape_now`, `/api/task/external/{start,log,finish}` (tareas externas/API), `/agent/api/stop_task`.
- **Equipos**: `/api/device`, `/api/device/{index,count_online,move_to_group,grant_config,set_text,tap,google_accounts}`, `/agent/api/adb_command`, `/api/install_apk`, `/api/clear_gallery`, `/api/get_clipboard`, `/api/open_tiktok`, `/api/stop_tiktok`, `/agent/api/tcp_scan(_details)`, `/agent/api/detect_package`.
- **Grupos**: `/api/group`, `/api/group/get_by_id`, `/api/group/{get,save}_config_file`.
- **Espejo/depuración**: `/agent/api/scrcpy_max_sessions`, `/agent/api/devtools_eval`, `/agent/api/devtools_close_tabs`.
- **Grabaciones**: `/api/record/{start,stop,list,get,steps,delete}`.
- **IA**: `/api/ai_config` (clave cifrada en `ai_config.json`), `/api/ai/generate_text`.
- **Interacciones/analítica**: `/api/interactions/pending`, `/api/interactions/mark_synced`, `/agent/api/analytics/tasks`.
- **Licencia/compatibilidad**: `/api/get_license`, `/api/license/concurrency_limit`, `/agent/api/adb_keys`, `/api/auth`.

**Rutas heredadas de TikMatrix sin implementar** (devuelven `{code:200,data:[]}` o "Unimplemented"): `/api/menus`, `/api/plan`, `/api/material/*`, `/api/tag/*`, `/api/schedule_template`, `/api/dialog_watcher`, `/api/report_distributor_install`, `/agent/api/support/*`, órdenes/pagos (`create_order`, Stripe, Alipay, cripto), `/api/chatgpt_completion`, `/api/super_marketing/datasets`, etc.
*Observación:* `/api/get_license` responde un objeto fijo (`plan_name "TrustFarm Pro"`, `expired_at 2099-12-31`, `concurrency_limit 100`) solo para que la GUI heredada no bloquee; el control real de la licencia es el token `tfl1` (sección 10.2).

**Comandos IPC de Tauri (GUI → núcleo Rust):** `initialize_app`, `wait_for_agent_ready`, `start/stop_agent_monitoring`, `get_agent_monitor_state`, `check_agent_status`, `agent_request` (proxy HTTP al agente), `http_request`, `ws_connect`/`ws_disconnect`/`ws_reset_reconnect`, `check_tauri_update`, `install_and_relaunch_update`, `check_libs_update`, `process_lib_update`, `get_local_lib_version`, `get/…_auto_update_state`, `download_file(_with_version)`, `remote_inbox_download`, `read/write_settings_file(_generic)`, `write_post_settings_file`, `get/set/remove_storage_item`, `clear_storage`, `get_storage_snapshot`, `device_lock_read/write`, `get_distributor_code/keys`, `grant_permission`, `kill_process`, `open_dir`, `open_path`, `open_adb_terminal`, `unzip_file`, `get_env`. Módulos Tauri habilitados: fs, http, shell, dialog, notification, clipboard, globalShortcut, path, process, updater. Alcance HTTP permitido: `$APPDATA/upload/**`, `localhost:50809`, `localhost:8787`, `api.niostack.com` (resto TikMatrix).

---

## 10. Nube y servicios externos

### 10.1 Supabase (`https://jlxaubqvgjahcsnotvih.supabase.co`, `VITE_APP_ID=trustfarm`)
- **Autenticación** de la cuenta TrustMind: email+contraseña o **Google** (abre `trustmind.online/auth/desktop?start=1` en el navegador y vuelve por `trustfarm://auth`, PKCE). Sesión guardada cifrada con DPAPI.
- **Licencia**: RPC `my_license`, `heartbeat`, `release_machine`; Edge Function `issue-license-token`; tabla pública `app_settings`.
- **Cuentas** ("My accounts" en trustmind.online): RPC `account_credentials`, `account_import`, `account_report_status`, `account_set_device_labels`, `account_delete`; tabla `account_events` (historial de estados).
- **Permisos**: RPC `my_permissions` (p. ej. admin de claves ADB, "equipo interno").
- **Métricas**: tabla `social_posts`, RPC `record_social_metrics` (estadísticas de publicaciones, opcional) y `record_interaction_events` ("Upload my interactions to TrustAPI", **apagado por defecto**; envía enlace, resultado, hora y texto del comentario con un `actor_hash` salado, nunca el serial ni la cuenta).
- **Acceso remoto** (controlar la granja desde `trustmind.online/app/granjas`): RPC `remote_host_register/touch/update`, `remote_job_update`; tabla `remote_jobs`; canal **Realtime privado** por host con eventos `cmd`/`res`/`evt`/`job` y presencia; *bucket* de Storage `farm-inbox` (archivos remotos descargados a `remote-inbox/<job_id>`). Presets remotos: warmup de TikTok/Instagram/Facebook y post de Instagram, usando la última configuración guardada en el PC.

### 10.2 Licenciamiento
- Token **`tfl1.<payload base64url>.<firma>`** firmado **Ed25519** (verificado en el agente, `license/infrastructure/ed25519.rs`). Campos: `sub`, `email`, `app_id`, `plan` (free/full/custom), `max_devices`, `allowed_platforms`, `status`, `iat`, `exp`, `refresh_by`, `machine_id`.
- Se adjunta a **cada tarea** (`_license`, `_machine_id`); el agente aplica plan/limitaciones y, si no hay token o está vencido, aplica **plan gratis** con un periodo de **gracia** (frontend: 168 h sin conexión). Protecciones: `license_last_seen_now.txt` (detecta reloj atrasado), `license_last_good.token`, "candado" `device.cfg` replicado.
- En este equipo [Observado]: plan **free**, `max_devices = 3`, licencia activa ligada a un Machine ID.

### 10.3 Actualizaciones
`latest.json` (app, firma minisign), `libs.json` (agente/scrcpy/adb/PaddleOCR), `changelog.json` — todos en `github.com/danteod99/trustfarm-releases`. Auto‑actualización solo cuando el sistema está inactivo, no hay scripts corriendo y pasó el intervalo mínimo.

### 10.4 Otros
- **IA**: Anthropic, OpenAI, Gemini o URL propia; la clave se configura en Ajustes y se guarda cifrada (no se envía a un servidor distinto del configurado).
- **Telemetría**: Google Analytics y reporte de instalación por distribuidor.
- **APKs auxiliares descargados en tiempo de ejecución**: ADBKeyboard (GitHub), adb‑join‑wifi (GitHub), adbchangelanguage (**apkpure.com**).
- **Soporte**: WhatsApp de ventas, Telegram/email configurables por *white label*.

---

## 11. Bases de datos locales

```sql
-- tasks.db
tasks(id, name, type, status DEFAULT 'pending', device_serial, config '{}', result, error,
      batch_id, created_at, started_at, completed_at, analytics_result '{}', analytics_post_id)
task_logs(id, task_id, level, message, created_at)
interaction_events(id, task_id, device_serial, platform, kind, post_key, post_url, outcome,
      comment_text, account, detail, attempt, occurred_at_ms, synced_at_ms, event_uid, actor_hash)
-- groups.db
groups(id, name, created_at);  device_group(serial PRIMARY KEY, group_id)
```

---

## 12. Estado observado en esta PC

- 7 teléfonos **Samsung Galaxy S9 (SM‑G960U, "starqltesq")** por Wi‑Fi: `192.168.1.51, .52, .53, .57, .61, .63, .64 :5555`, sin grupos.
- 3 tareas, todas **fallidas** (20‑10‑2026):
  1. `login` Instagram en .51 — "no terminó en 14 pantallas": la app pidió ubicación y el flujo terminó en Ajustes/escritorio (pasos 1‑8 "desconocida").
  2. `login` Instagram en .63 — faltaban usuario/contraseña (había 1 cuenta para 2 equipos).
  3. `follow_back` Instagram en .51 — "Instagram no tiene ninguna sesión iniciada" (no tocó nada más).
- Hoy (26‑10) solo se abrió Instagram en 3 equipos por comando ADB y se usó el espejo.
- Contadores: 0 cuentas en el agente, 0 grupos, 0 tareas en curso.

---

## 13. Hallazgos de seguridad y privacidad

1. **Credenciales en texto plano**: la contraseña de la cuenta de Instagram usada en el login quedó guardada en claro en `tasks.db` (`config`) y es legible por cualquiera vía `GET http://127.0.0.1:50809/api/task` (API local **sin autenticación**). Se recomienda borrar esas tareas y cambiar esa contraseña. *(No se reproduce aquí.)*
2. El **token de licencia** también se copia dentro de cada tarea en `tasks.db`.
3. **Claves ADB privadas centralizadas**: quien administre la nube puede distribuir claves que autorizan acceso total por ADB a los teléfonos de la granja.
4. **Acceso remoto**: cuando está activado, comandos y trabajos llegan desde la nube (Supabase Realtime) y se ejecutan en el PC/teléfonos.
5. El ejecutable **no está firmado** (Authenticode) y descarga binarios/APKs en tiempo de ejecución (las actualizaciones de la app sí van firmadas con minisign; las "librerías" se verifican por copia/hash pero no por firma visible).
6. **Telemetría** a Google Analytics.
7. Lo positivo: agente solo en loopback, control de `Origin` en el WebSocket, sesión de Supabase y clave de IA cifradas con DPAPI, log "saneado" que borra credenciales al registrar altas de cuentas, sincronización de interacciones desactivada por defecto.
8. Contexto de uso: las automatizaciones (cuentas masivas, likes/follows/vistas/reproducciones automatizadas, DMs y comentarios masivos, registro automatizado) **violan los términos de servicio** de TikTok, Instagram, Facebook, Spotify, YouTube y Google y pueden acarrear bloqueos de cuentas.

---

## 14. Limitaciones del análisis

- No se descompiló función por función: el flujo de cada tarea se reconstruyó a partir de cadenas, mensajes de log, la GUI y la API. Algunos nombres de tarea cortos no aparecen como texto en el binario (el compilador los compara como enteros), por lo que la correspondencia botón→rutina de §7 es **[Inferido]** a partir de los mensajes de cada rutina.
- No se capturó tráfico de red real hacia Supabase/IA/GitHub; los endpoints provienen del código.
- No se analizó el contenido ofuscado de `device.cfg` ni se intentó descifrar datos DPAPI.
- `trustmind-desktop` (otra app Electron de TrustMind en `%APPDATA%\trustmind-desktop`) quedó fuera de alcance.

## 15. Evidencia y artefactos de trabajo

- REA: `ev_b6ea065e…` (metadatos Rust de TrustFarm.exe), `ev_759d5b32…` (agent.exe).
- Frontend extraído, cadenas y volcados: `C:\Users\DATA\AppData\Local\Temp\claude\C--Users-DATA-Downloads-controlbot\a4a36254-36b4-4d9b-9886-59c2292f7de7\scratchpad\` (`frontend\`, `scan\i18n_en.txt`, `scan\agent_app_clean2.txt`, `scan\tf_app_clean.txt`, `live\*.json`, `db\`).
