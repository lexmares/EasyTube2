# EasyTube 2

Aplicación de escritorio para descargar música y videos, con interfaz gráfica
(PySide6) y [yt-dlp](https://github.com/yt-dlp/yt-dlp) usado directamente como
librería de Python. Funciona en **Windows** y **Linux**.

## Características

- **Vista previa** con título, autor, duración y miniatura al pegar un enlace.
- **Cola de descargas**: agrega varios enlaces y se descargan uno tras otro;
  cada elemento se puede cancelar, quitar, reintentar o abrir en su carpeta.
- Descarga de **canciones**, **álbumes / playlists de música**, **videos** y
  **playlists de videos**.
- **Sincronizar playlists** («Solo lo nuevo»): al volver a descargar una playlist
  solo se bajan los elementos nuevos. Cada playlist lleva su propio registro.
- **Elegir qué elementos** de una playlist o álbum descargar (el número de pista
  del álbum se conserva).
- **Normalizar el volumen** de la música a -14 LUFS (opcional).
- **SponsorBlock** (opcional): quita patrocinios, autopromoción y, en música,
  las partes sin música. Solo YouTube.
- **Historial de descargas** (*Archivo → Historial*, `Ctrl+H`): buscar, abrir la
  carpeta y volver a descargar.
- Tema oscuro propio, igual en Windows y Linux.
- Audio en OPUS, MP3, M4A, FLAC o WAV, con calidad ajustable.
- Video hasta 480p–2160p en MP4, MKV o WEBM.
- Portada incrustada y metadatos (título, artista, álbum). En música la
  portada se recorta a **cuadrado** (centro de la miniatura, sin reescalar);
  los videos conservan la miniatura rectangular. Se puede desactivar en Configuración.
- En álbumes y playlists de música, cada archivo lleva el **número de pista**
  en sus metadatos (no solo en el nombre).
- Barra de progreso con velocidad y tiempo restante, y botón para **cancelar**.
- En playlists, un video borrado o privado no detiene el resto.
- Revisa al iniciar si faltan FFmpeg o el runtime de JavaScript.
- **La cola se guarda** al cerrar y se recupera al abrir (en pausa, con un botón
  para reanudar). Una descarga interrumpida continúa desde donde se quedó.
- **Actualiza yt-dlp desde la app**: avisa cuando hay versión nueva y la instala
  con un botón (*Ayuda → Buscar actualizaciones de yt-dlp*).
- **Notificaciones del sistema** al terminar cada descarga o la cola completa,
  cuando la ventana no está al frente.
- **Arrastrar y soltar** enlaces desde el navegador (uno va al campo con vista
  previa; varios se agregan directo a la cola).
- **Detecta enlaces copiados** al volver a la ventana y ofrece pegarlos.

## Requisitos

| Herramienta | Cómo se obtiene |
|---|---|
| Python 3.10 o superior | python.org o el gestor de paquetes |
| yt-dlp, yt-dlp-ejs, mutagen | Se instalan solos con `pip install -e .` |
| **Deno** (runtime de JavaScript) | Se instala solo con `pip install -e .` (extra `yt-dlp[deno]`) |
| **FFmpeg** | Hay que instalarlo aparte (ver abajo) |

YouTube exige resolver retos de JavaScript, por eso yt-dlp necesita Deno.
Si Deno no está disponible, EasyTube intenta usar Node.js como respaldo.

### Instalar FFmpeg

- **Windows:** `winget install Gyan.FFmpeg`
- **Fedora:** `sudo dnf install ffmpeg` (en Silverblue/Bazzite, dentro de un toolbox o con rpm-ostree)
- **Debian/Ubuntu:** `sudo apt install ffmpeg`

También puedes indicar la ruta de `ffmpeg` en *Archivo → Configuración*.

## Instalación

```bash
git clone https://github.com/lexmares/EasyTube2.git
cd EasyTube2

python -m venv .venv
# Linux:
source .venv/bin/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1

pip install -e .
```

## Uso

```bash
easytube           # comando instalado; en Windows no abre consola
python -m easytube # alternativa
```

1. Pega el enlace (o usa el botón **Pegar**): aparece la vista previa.
2. Elige **Canción**, **Álbum / playlist**, **Video** o **Playlist de videos**
   (si pegas una playlist estando en Canción o Video, el modo cambia solo).
3. Presiona **Agregar** (o Enter). La descarga empieza sola y puedes seguir
   agregando enlaces mientras tanto.

Carpetas por defecto (se cambian en Configuración):

- Música: `~/Música/EasyTube` (`Singles/` para canciones sueltas, una carpeta por playlist)
- Videos: `~/Vídeos/EasyTube` (una carpeta numerada por cada playlist de videos)

## Ejecutable e instalador

EasyTube se puede distribuir sin que la otra persona instale Python, FFmpeg ni
Deno: todo va incluido.

| Sistema | Archivo | Uso |
|---|---|---|
| Windows | `EasyTube-2.0.0-Setup.exe` | Instalador (no pide administrador; crea acceso en el menú Inicio) |
| Windows | `EasyTube-2.0.0-windows-portable.zip` | Descomprimir y abrir `EasyTube.exe` |
| Linux | `EasyTube-2.0.0-x86_64.AppImage` | `chmod +x` y doble clic (no requiere instalar nada) |
| Linux | `EasyTube-2.0.0-linux-x86_64.tar.gz` | Descomprimir y abrir `EasyTube/EasyTube` |

### Opción A: generarlos en GitHub (recomendada)

El flujo `.github/workflows/build.yml` corre las pruebas y genera los
ejecutables de **Windows y Linux** en la nube:

- **Manual:** pestaña *Actions* → *Build* → *Run workflow*. Al terminar, los
  archivos se descargan desde la sección *Artifacts* de esa ejecución.
- **Release:** al subir una etiqueta, se publica una *Release* con todo:

  ```bash
  git tag v2.0.0
  git push origin v2.0.0
  ```

### Opción B: generarlos en tu computadora

PyInstaller solo genera ejecutables para el sistema donde corre (en Linux
sale el AppImage; en Windows, el instalador).

```bash
pip install -e ".[build]"
python packaging/build.py
```

El script descarga una vez FFmpeg (compilación compartida LGPL) y la herramienta `appimagetool`
(Linux), los guarda en `packaging/.cache/`, ejecuta PyInstaller, hace una
prueba rápida del ejecutable y deja todo en `dist/`. En Windows, el instalador
requiere [Inno Setup 6](https://jrsoftware.org/isdl.php)
(`winget install JRSoftware.InnoSetup`); sin él solo se genera la versión portable.

Opciones: `--ffmpeg-dir CARPETA` (usar tu propio FFmpeg), `--skip-package`
(solo `dist/EasyTube/`), `--skip-smoke-test`.

### Publicar una versión a mano

```bash
python packaging/bump_version.py patch   # 2.0.3 -> 2.0.4 (o minor, major, X.Y.Z)
git commit -am "Versión 2.0.4"
git push
git tag v2.0.4 && git push origin v2.0.4
```

`packaging/ytdlp-version.txt` guarda la versión de yt-dlp de la última Release
automática; el flujo semanal la compara con PyPI.

### Notas

- **Windows SmartScreen** puede advertir que la app es de un editor desconocido
  porque el instalador no está firmado: *Más información → Ejecutar de todas formas*.
- **Linux:** para que el AppImage aparezca en el menú de aplicaciones, puedes
  usar [Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) (Flathub).
- En la versión empaquetada, yt-dlp viene incluido. Para mantenerla al día:
  - **La app avisa cuando hay una Release nueva** y se actualiza con un botón:
    el AppImage se reemplaza en el mismo lugar y se reinicia; en Windows se
    descarga y abre el instalador nuevo. Las versiones portables abren la página
    de descargas. Cada descarga se verifica con la huella SHA-256 de GitHub.
  - **Cada lunes, el flujo "Actualizar yt-dlp"** revisa si salió un yt-dlp nuevo
    y, si es así, sube la versión de EasyTube, crea la etiqueta y publica la
    Release automáticamente. También se puede correr a mano desde *Actions*.
- Los ejecutables incluyen FFmpeg (compilación LGPL compartida) y Deno (licencia MIT) como
  programas aparte.

## Configuración

Se guarda automáticamente en:

- Linux: `~/.config/EasyTube/settings.json`
- Windows: `%LOCALAPPDATA%\EasyTube\settings.json`

Si el archivo se daña, se respalda como `settings.json.bak` y se crea uno nuevo.

La cola guardada (`queue.json`), el historial (`history.json`) y los registros de
sincronización de cada playlist (`archives/`) viven en `~/.local/share/EasyTube/`
(Linux) o `%LOCALAPPDATA%\EasyTube\` (Windows). Para que una playlist se vuelva a
descargar completa: *Historial → Reiniciar sincronización*.

## Estructura

```text
src/easytube/
├── core/                 # lógica, no depende de la interfaz
│   ├── config.py         # Settings + carga/guardado tolerante
│   ├── options.py        # Settings + modo -> opciones de YoutubeDL
│   ├── downloader.py     # descarga con hooks de progreso y cancelación
│   ├── info.py           # vista previa: información y miniatura
│   ├── queue.py          # modelo de la cola de descargas
│   ├── queue_store.py    # guarda/recupera la cola en disco
│   ├── updater.py        # versión nueva de yt-dlp en PyPI (versión con Python)
│   ├── app_updater.py    # versión nueva de EasyTube en GitHub (versión empaquetada)
│   ├── square_cover.py   # postprocesador: portada cuadrada para música
│   ├── normalize.py      # postprocesador: volumen parejo (loudnorm)
│   ├── sync.py           # sincronizar playlists y selección de elementos
│   ├── history.py        # historial de descargas
│   └── system_check.py   # FFmpeg, Deno, Node, versiones
└── gui/                  # PySide6
    ├── app.py            # punto de entrada
    ├── main_window.py
    ├── settings_dialog.py
    ├── theme.py          # paleta y hoja de estilos (QSS)
    ├── widgets.py        # tarjeta de vista previa, elementos de la cola
    ├── tasks.py          # tareas cortas en segundo plano
    ├── icon.py           # ícono de la app (dibujado con QPainter)
    ├── notifier.py       # notificaciones del sistema
    ├── selection_dialog.py  # elegir elementos de una playlist
    ├── history_dialog.py    # ventana del historial
    └── worker.py         # QThread que ejecuta el Downloader
packaging/                # ejecutable: PyInstaller, Inno Setup, AppImage
├── build.py              # script de construcción
├── easytube.spec         # receta de PyInstaller
├── make_icons.py         # genera assets/easytube.png y .ico
├── bump_version.py       # sube el número de versión
├── assets/  windows/  linux/
.github/workflows/build.yml          # genera los ejecutables y la Release
.github/workflows/yt-dlp-update.yml  # cada lunes: Release nueva si hay yt-dlp nuevo
tests/                    # pytest
```

## Desarrollo

```bash
pip install -e ".[dev]"
pytest
```

Para mantener yt-dlp al día (YouTube cambia seguido):

```bash
pip install -U "yt-dlp[default,deno]"
```

## Pendiente

- Historial.
- Tema claro opcional.

## Nota de uso

EasyTube usa yt-dlp. Úsalo respetando los términos de servicio de cada
plataforma y las leyes aplicables en tu país.

## Autor

Desarrollado por [lexmares](https://github.com/lexmares).
