# ScrapyFacebook

ScrapyFacebook permite buscar grupos públicos de Facebook por tema y ubicación, revisar sus publicaciones y organizar invitaciones de WhatsApp y contactos directos (`wa.me`). El panel web local y el menú de consola comparten la misma base SQLite. También puedes importar publicaciones desde un CSV.

El escáner lee texto, códigos QR y, opcionalmente, texto en imágenes mediante OCR. Conserva las publicaciones de origen para revisar las detecciones y evita duplicar enlaces en los listados únicos. El verificador consulta la vista previa de las invitaciones de grupo. Los números de contacto quedan sin verificar.

## Inicio rápido

Elige un entorno y ejecuta los comandos desde la raíz del repositorio. Windows y Docker mantienen bases de datos y sesiones independientes. Si inicializas Docker con una copia de SQLite, los cambios posteriores de cada entorno quedan separados.

| Entorno | Panel | Dónde iniciar sesión en Facebook |
| --- | --- | --- |
| [Docker Desktop](#docker-desktop-en-windows) | [localhost:5051](http://127.0.0.1:5051) | [Escritorio noVNC](http://127.0.0.1:7900/vnc.html) |
| [Windows con Python 3.11](#instalación-en-windows) | [localhost:5050](http://127.0.0.1:5050) | Ventana de Chromium en Windows |

Para comenzar, abre **Buscar grupos**, revisa la sesión de cada perfil y guarda los grupos que te interesen. En **Escáner** puedes [repartir el lote entre cuentas](#escaneo-simultáneo-de-grupos). El [historial SHA-256](#historial-de-imágenes-sha-256) permite reutilizar lecturas de QR y OCR entre cuentas del mismo entorno.

## Docker Desktop en Windows

Inicia Docker Desktop con el motor Linux y abre una terminal nueva de PowerShell. La primera construcción descarga Python, Chromium, el escritorio virtual y las bibliotecas de reconocimiento.

```powershell
docker compose up -d --build
docker compose ps
docker compose exec panel cat /tmp/desktop-key-1
docker compose exec panel cat /tmp/desktop-key-2
```

1. Espera a que el servicio `panel` indique `healthy`. Si tarda en iniciar, revisa `docker compose logs --tail 40 panel`.
2. Abre el escritorio correspondiente, pulsa **Conectar** y usa su clave. Las claves cambian al arrancar el contenedor. Mantén los puertos limitados al equipo local.
3. En [Buscar grupos](http://127.0.0.1:5051/buscar), elige el número de cuenta y pulsa **Revisar sesión**. Inicia sesión en su escritorio y cierra la pestaña de Chromium al terminar. Repite el proceso para cada cuenta.

| Cuenta | Escritorio virtual | Clave dentro del contenedor |
| --- | --- | --- |
| 1 | [noVNC 7900](http://127.0.0.1:7900/vnc.html) | `/tmp/desktop-key-1` (también `/tmp/desktop-key`) |
| 2 | [noVNC 7901](http://127.0.0.1:7901/vnc.html) | `/tmp/desktop-key-2` |

Cada cuenta usa su propio Xvfb y Openbox para evitar que Chromium se superponga a la otra ventana. Los escritorios comparten el contenedor, SQLite y el motor OCR. La selección de pantalla se aplica también a la búsqueda y al menú de consola. Windows nativo conserva su escritorio normal.

Para habilitar una tercera cuenta, cambia `FB_DESKTOPS` a `"3"` y añade `- "127.0.0.1:7902:7902"` en `ports` de `compose.yaml`. Aplica los cambios con `docker compose up -d --build`. El escritorio de la cuenta N usa el puerto 7899 + N y la clave `/tmp/desktop-key-N`. Cada escritorio consume memoria incluso en reposo. Los perfiles guardados permanecen en el volumen aunque reduzcas el número de escritorios.

### Operación y almacenamiento

| Tarea | Comando |
| --- | --- |
| Detener y reanudar | `docker compose stop` y después `docker compose start` |
| Aplicar cambios de código | `docker compose up -d --build` |
| Abrir el menú de consola | `docker compose exec panel python -m src.main` |
| Copiar los CSV ya generados | `docker compose cp panel:/app/data/exports ./data/exports_docker` |

El volumen `registros` contiene SQLite y las exportaciones en `/app/data`. El volumen `perfiles` guarda las sesiones de Chromium en `/profiles`. Una instalación nueva empieza sin registros. **Evita `docker compose down -v` si quieres conservar los datos y las sesiones.** La configuración usa la zona horaria `America/Cancun` para las revisiones diarias.

Para respaldar la base de Docker, espera a que finalicen las tareas. Estos comandos detienen el servicio, guardan una copia con fecha y hora en Windows y lo vuelven a iniciar.

```powershell
New-Item -ItemType Directory -Force data/backups
docker compose stop
docker compose cp panel:/app/data/scrapyfacebook.db "./data/backups/docker_$(Get-Date -Format yyyyMMdd_HHmmss).db"
docker compose start
```

## Instalación en Windows

Ejecuta estos comandos en PowerShell desde la raíz del proyecto. El proyecto se ha probado con Python 3.11. Si ya tienes el entorno `.venv`, omite la primera línea.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Instala Chromium para usar Facebook o verificar invitaciones de WhatsApp. Puedes omitir este paso si solo vas a importar y consultar datos locales.

```powershell
python -m playwright install chromium
```

## Datos locales y copias de seguridad

Git excluye `.env` y la carpeta `data/`. Una copia del repositorio incluye el código y las pruebas. Para conservar los registros al cambiar de equipo, cierra el panel y la consola antes de copiar `data/scrapyfacebook.db`. Guarda también `data/reports/` si necesitas los informes históricos. Mantén en privado el perfil de sesión de `data/facebook_profile/` y los CSV con contactos.

## Panel web local

Con el entorno virtual activo y las dependencias instaladas, ejecuta `python -m src.web` desde la raíz. Abre [el panel local](http://127.0.0.1:5050) en tu navegador. Deja la terminal abierta y usa Ctrl+C para detener el servidor cuando terminen las tareas. También puedes arrancarlo sin activar el entorno con `.\.venv\Scripts\python.exe -m src.web`. El servidor escucha únicamente en la interfaz local. No lo expongas a internet.

Flask sirve Bootstrap 5, Chart.js y Lucide desde `src/static/vendor`. La consola y la web comparten SQLite, el perfil de Facebook y los archivos de exportación. Evita abrir el mismo perfil desde la consola mientras se usa en el panel.

1. En **Buscar grupos**, revisa la sesión de Facebook si es necesario. Cierra la pestaña de Chromium al terminar de iniciar sesión. Introduce tema y ubicación para descubrir grupos públicos.
2. En **Escáner**, elige pendientes o un grupo concreto, el modo de búsqueda y los límites. En **Historial** puedes seguir las tareas lanzadas desde la web. Las tareas no se reanudan automáticamente si apagas el servidor.
3. En **Verificación**, consulta las vistas previas de invitaciones. En **Invitaciones**, filtra resultados, despliega sus fuentes o pulsa una categoría para corregirla. Las correcciones manuales se conservan al reclasificar y verificar hasta que elijas **Automática**.
4. En **Archivos CSV**, descarga las tres exportaciones, filtra por grupo o importa publicaciones. En **Configuración**, ajusta los límites predeterminados de la web.

En **Historial**, la papelera elimina un registro con estado **Error**. **Limpiar errores** incluye todos los errores del historial, incluso los anteriores a las 100 tareas visibles. Ambas acciones piden confirmación y conservan los datos recopilados y las tareas con otros estados.

### Selección y progreso del escáner web

El recorrido cuenta las publicaciones con imagen aunque no tengan texto ni enlaces. Una imagen nueva reinicia el contador de lecturas sin novedades. Con OCR habilitado se detectan números escritos inmediatamente antes o después de «WhatsApp», incluso en la línea contigua. Se asume México (+52) para números locales de diez dígitos. Los enlaces generados se muestran como contactos directos y requieren comprobación visual.

En **Configuración** puedes guardar los valores de lectura de imágenes. En **Escáner** puedes cambiarlos para una ejecución. ZXing lee QR por defecto. RapidOCR es opcional y se carga con la primera imagen. Se procesan hasta 20 imágenes distintas por grupo entre todas sus búsquedas. Con 0 se omite esta etapa. El límite se reinicia en el siguiente grupo.

En consola usa `python -m src.group_scanner --all-invites --images 20 --ocr`. Añade `--no-qr` para desactivar ZXing. El modo **Recorrer el muro** permite detectar publicaciones sin texto que no figuren en búsquedas por frase.

El escáner analiza localmente imágenes visibles en las tarjetas con enlace de publicación identificable. No guarda los archivos de imagen ni abre los destinos de los QR. Las fuentes indican QR u OCR. El OCR puede confundir caracteres o dígitos. Revisa los enlaces y números con la publicación antes de utilizarlos. Las imágenes pequeñas, recortadas o sin cargar pueden no reconocerse.

En **Escáner** puedes procesar todos los pendientes del día, limitar la cantidad, elegir un grupo específico o marcar varios grupos. El filtro de la lista manual conserva las selecciones al cambiar de búsqueda. Los lotes manuales pueden incluir grupos ya revisados y actualizan su fecha de revisión. El modo de primera invitación requiere un solo grupo.

Mientras se ejecuta el escaneo, el panel muestra el grupo, la frase, las invitaciones nuevas y los errores. La barra avanza al terminar cada grupo, incluidos los intentos fallidos. El porcentaje indica cuánto del lote ya se procesó. Los resultados parciales se conservan al recargar la página.

### Prueba con imágenes de cinco grupos

1. En **Escáner**, marca dos cuentas con sesión iniciada y selecciona los cinco grupos públicos guardados.
2. Elige **Recorrer el muro**, activa **Completar una muestra**, QR y OCR, y fija 10 imágenes por grupo y 2 reintentos.
3. Inicia el lote. Una muestra completa suma 50 imágenes contadas por grupo. Un mismo archivo puede aparecer en varios grupos y requerir una sola lectura.
4. Para comprobar la reutilización, repite la selección sin forzar el análisis ni borrar el historial. Compara las imágenes encontradas, analizadas y reutilizadas. Facebook puede cambiar el orden y el contenido del muro entre recorridos.

Sin **Completar una muestra**, el límite de 10 se aplica a las imágenes que se intentan analizar. Las recuperadas íntegramente del historial no consumen ese cupo. En ambos modos el recorrido puede terminar antes si se agotan las publicaciones o se alcanza otro límite.

### Navegación y tiempos de espera

Después de confirmar que el grupo es público, el escáner espera hasta 2.5 segundos a que aparezca contenido en el muro. Si sigue vacío, intenta acercarlo a la pantalla sin reiniciar el plazo de carga. El avance se ajusta a la posición de la última tarjeta con contenido y se limita a dos alturas de pantalla desde la posición de referencia.

Después de desplazarse, el navegador comprueba cada 150 ms si aparecieron textos o imágenes cargadas. La espera termina al detectar cambios. El plazo inicial de 1.8 segundos aumenta hasta 3 segundos si no hay novedades. El tiempo real puede ser mayor cuando el navegador está ocupado.

### Historial de imágenes SHA-256

SQLite conserva el SHA-256 de los bytes de la imagen recibida de Facebook antes de convertirla para OCR o QR, las publicaciones de origen y los enlaces del último análisis correcto por método. El navegador reutiliza la respuesta de red sin otra descarga. Cambiar la URL o el tamaño en pantalla conserva el hash si los bytes son idénticos. Facebook puede recomprimir el archivo del autor y generar otro hash.

El panel distingue **Originales** de **Capturas**. Se usa una captura de respaldo si falta la respuesta, falla su validación o supera 12 MiB o 16 megapíxeles. El historial de capturas anteriores se conserva. La primera lectura del archivo recibido puede requerir otro análisis aunque ya exista una captura.

Al repetir una búsqueda o cambiar de grupo, el escáner reutiliza las lecturas correctas, incluso las vacías. Si activas OCR después de usar QR, solo se ejecuta OCR. Un fallo deja pendiente ese método para el siguiente recorrido y conserva el resultado anterior si existe. Para repetir los métodos activos usa **Forzar nuevo análisis** en el panel o el menú, o añade `--force-images` en consola. La opción dura un escaneo.

El cupo se consume al intentar analizar una imagen, aunque se ejecuten dos métodos o falle la lectura. Incluso al agotarlo, se siguen consultando las imágenes visibles para recuperar resultados conocidos. El valor 0 omite también el historial.

Los contadores se acumulan por grupo y cuentan cada hash una vez dentro del grupo. Una misma imagen en dos publicaciones conserva ambas fuentes. Volver a ver la misma tarjeta durante el desplazamiento no aumenta las apariciones.

- **Encontradas** incluye todas las imágenes distintas. **Analizadas** incluye intentos nuevos, parciales y forzados. **Nuevas** cuenta las analizadas sin una lectura correcta previa.
- **Ya procesadas** tenía todos los métodos solicitados completos al llegar. **Reutilizadas** recuperó al menos un resultado guardado, incluso vacío. Estos contadores pueden coincidir. **Pendientes por límite** indica cuántas requerían análisis y quedaron sin cupo.
- **Contactos OCR** y **enlaces QR** cuentan cada URL una vez por imagen y método, incluidas las recuperadas. Los contactos e invitaciones nuevos se calculan por separado. Los errores incluyen fallos de captura, apertura y reconocimiento. El tiempo en segundos corresponde al lote.

## Menú principal

Desde la raíz del proyecto, con el entorno virtual activo, ejecuta `python -m src.main`. También puedes iniciarlo en PowerShell sin activar el entorno con `.\.venv\Scripts\python.exe -m src.main`.

1. Busca grupos públicos por palabra clave y ciudad o estado. Ajusta el máximo de resultados.
2. Procesa los grupos pendientes con ocho frases.
3. Amplía la búsqueda en pendientes a trece frases.
4. Elige un grupo y escribe tus propias frases, incluso si ya se revisó hoy.
5. Consulta grupos por nombre o ubicación. Usa `?` para ver los pendientes.
6. Busca invitaciones por grupo, texto o enlace.
7. Exporta los grupos, los enlaces con sus publicaciones, el consolidado de invitaciones únicas o los tres CSV.
8. Consulta estadísticas.
9. Sal del programa.
10. Verifica invitaciones de WhatsApp, consulta estadísticas y busca por nombre.
11. Consulta categorías de WhatsApp y actualiza la clasificación.
12. Selecciona una cuenta o varias separadas por comas.

La opción **0** abre las herramientas de sesión, importación y escaneo.

### Categorías de WhatsApp

En la opción 11, elige un número para listar nombres, estado, motivo de clasificación y enlace. Pulsa R para recalcular las categorías desde SQLite y actualizar el CSV consolidado sin acceder a WhatsApp. Pulsa 0 para regresar.

La clasificación automática usa palabras y emojis del nombre verificado. Da prioridad a empleos y educación. Es una estimación del tema. «Otros» indica un nombre ambiguo y «Sin clasificar» incluye invitaciones sin nombre. Una nueva verificación con nombre actualiza la clasificación. Si falta el nombre, se conserva la última categoría conocida. El CSV incluye `category` y `category_reason`.

### Verificación de WhatsApp

En la opción 10, elige 1 para revisar todas las invitaciones únicas de grupos registrados, 2 para comprobar las pendientes o 3 para volver a consultar las anteriores. Las opciones 4 y 5 filtran por estado, 6 muestra el resumen y 7 busca por nombre. Usa 0 para volver.

El verificador abre Chromium completo en segundo plano con un contexto independiente por invitación. Es compatible con la instalación de Docker que usa `--no-shell`. Solo lee la vista previa pública, sin iniciar sesión, abrir la aplicación ni solicitar acceso. Un nombre que coincide con el título de la vista previa y el texto de invitación permite clasificarla como probablemente activa. Esto no garantiza el ingreso. Solo un aviso explícito de invalidez o restablecimiento se clasifica como inválido. Una página genérica queda indeterminada.

Cada consulta actualiza SQLite y al finalizar se regenera `data/exports/invitaciones_unicas.csv` con el último nombre confirmado, estado, fecha UTC, número de consultas y motivo. Si una revisión posterior no muestra nombre, se conserva el último conocido. La revisión es manual y no elimina enlaces.

La opción **0** permite revisar la sesión de Facebook, importar un CSV, recorrer el muro o buscar la primera invitación. Usa Enter para aceptar un valor entre corchetes y `/volver` para cancelar un formulario. Los comandos individuales siguen disponibles.

## Importar publicaciones

Puedes probar este flujo sin una cuenta de Facebook. Crea la carpeta `data/imports` si aún no existe y guarda un archivo `data/imports/publications_input.csv` en UTF-8, separado por comas. Usa publicaciones que tengas autorización para procesar.

```csv
platform,post_url,post_text,source_group_name,published_at
Facebook,https://example.org/posts/1,"Únete al grupo, visita https://chat.whatsapp.com/Ejemplo123",Grupo de prueba,2026-12-14
```

Los encabezados `platform`, `post_url` y `post_text` son obligatorios. Cada fila debe incluir una plataforma y una URL. Los campos `source_group_name` y `published_at` son opcionales.

```powershell
python -m src.importer
```

El importador crea `data/scrapyfacebook.db` y muestra cuántas publicaciones procesó, cuántos enlaces detectó, cuántos guardó y qué filas tuvieron errores.

- La plataforma y la URL identifican cada publicación. Volver a importarla conserva el texto original y permite agregar enlaces nuevos.
- Una invitación se guarda una sola vez por publicación. Puede aparecer en varias publicaciones.
- El detector reconoce enlaces de `chat.whatsapp.com` con códigos alfanuméricos. No comprueba si siguen vigentes.

## Consultar y exportar

```powershell
python -m src.manager
```

El menú permite listar registros, buscar por plataforma, grupo, texto o URL, y consultar estadísticas. La opción 3 exporta todos los enlaces a `data/exports/whatsapp_links.csv`.

## Escaneo simultáneo de grupos

Inicia sesión por separado en cada perfil. En **Escáner**, marca las cuentas, los grupos y el máximo de reintentos. En la consola usa **12** y escribe `1,2`. La primera cuenta se usa para buscar grupos y revisar la sesión.

```powershell
python -m src.group_scanner --accounts 1 2 --groups 5 --images 10 --ocr --sample --retries 2
```

La opción `--groups` limita el lote completo de pendientes. Para elegir cinco grupos concretos, usa **Seleccionar varios grupos** en el panel. El modo **Recorrer el muro → Completar una muestra** cuenta las imágenes distintas de cada grupo, incluidas las recuperadas del historial. Sin `--sample`, el cupo solo limita el trabajo de los lectores. Encontrar menos imágenes que el máximo es normal fuera del modo de muestra.

### Cola dinámica e hilos

Cada cuenta activa conserva su hilo, navegador y escritorio. Al terminar un grupo, el hilo toma el siguiente de una cola compartida en memoria. Los grupos se deduplican por ID dentro del lote y solo un hilo puede trabajar en cada grupo a la vez. El número final de grupos por cuenta depende de la velocidad de cada recorrido. Con OCR activo, los navegadores envían los bytes de las imágenes a una cola compartida. Un único hilo procesa SHA-256, historial, QR y OCR en orden. Solo se transfieren bytes y referencias de publicación, nunca objetos de Playwright. El panel contabiliza los grupos una vez al finalizar, incluso si hubo varios intentos. La exportación se realiza al acabar el lote.

La cola admite hasta cuatro tareas de imagen en total, incluida la que se está procesando. Si se llena, el navegador espera hasta que haya espacio. Al finalizar el muro o una frase, cada navegador espera sus propios resultados y vincula los enlaces a todas sus publicaciones antes de guardar. Los reintentos conservan la caché del grupo. Con solo QR o en **Primera invitación** la lectura es síncrona para evitar esperar a un recorrido completo.

Los tiempos de espera, algunos errores de red, la falta de publicaciones verificables y las muestras incompletas devuelven el grupo al final de la cola. Se admiten de 0 a 3 reintentos adicionales (2 por defecto), con esperas mínimas de 2, 4 y 8 segundos desde cada fallo. Cada reintento abre otra pestaña y amplía la espera del muro de 35 a 60 segundos. El siguiente intento puede corresponder a otra cuenta y conserva los hashes registrados y el cupo del grupo. En una muestra parcial se omiten las publicaciones con imágenes ya contabilizadas y se permiten al menos seis iteraciones sin novedades en el reintento. Un grupo sin suficientes imágenes puede terminar incompleto.

Si se cierra un navegador, las demás cuentas pueden tomar el trabajo pendiente. El lote no se reanuda automáticamente si se detiene el proceso. Evita iniciar otros lotes sobre los mismos grupos desde la consola mientras se ejecuta el panel.

## Buscar grupos en Facebook

### Varias cuentas de Facebook

En **Buscar grupos → Sesión de Facebook**, escribe 2 y pulsa **Revisar sesión**. Inicia sesión directamente en Chromium y cierra la pestaña. Para agregar otra cuenta usa un número distinto, por ejemplo 3. Cada número identifica un perfil local, sin comprobar qué usuario inició sesión. Comprueba la identidad en Chromium antes de utilizarlo.

Elige el perfil en **Buscar grupos** o **Escáner** antes de iniciar cada tarea. El panel recuerda la primera cuenta seleccionada en ese navegador y registra el número en el historial. En consola usa la opción 12 para cambiar de cuenta y luego 0 → 1 para revisar la sesión. El menú empieza con la cuenta 1.

```powershell
python -m src.facebook_browser --account 2
python -m src.facebook_search --account 2
python -m src.group_scanner --account 2 --groups 1
```

Sin `--account` se conserva el perfil original `data/facebook_profile/`. Los demás usan `data/facebook_profile_2/`, `data/facebook_profile_3/`, etc. Protege esas carpetas privadas. No necesitas guardar credenciales en `.env`. Evita abrir el mismo perfil desde dos procesos. Los grupos, pendientes diarios, contactos y resultados SHA-256 se comparten en SQLite.

```powershell
python -m src.facebook_search
```

Introduce una palabra clave y una ciudad o estado. El buscador combina ambos términos, intenta abrir la categoría Grupos y verifica el estado del interruptor «Grupos públicos» en la interfaz en español. Guarda una captura de diagnóstico en `data/screenshots/public_filter_debug.png`. Si está apagado, intenta activarlo y confirma el cambio en la consola. Solo si se confirma el filtro se procesan las tarjetas cargadas que indican explícitamente «Público».

**Privacidad.** Git ignora `.env` y toda la carpeta `data/`. Evita compartir el perfil del navegador, las capturas y los archivos locales que puedan contener información privada.

## Guardar grupos públicos

Ejecuta `python -m src.facebook_search --limit 20` para guardar hasta 20 grupos de los resultados cargados. El límite predeterminado es 10. Puede haber menos resultados porque esta etapa no desplaza la página ni entra en los grupos.

SQLite identifica cada grupo por su URL normalizada. Al repetir una búsqueda se actualizan los metadatos y los últimos términos de búsqueda sin reiniciar el estado de revisión. Las cifras abreviadas de miembros son aproximadas y «90+» indica un mínimo. El CSV conserva también los textos originales.

Los grupos nuevos quedan en estado `pending`. La columna opcional `publications.group_id` permite relacionar futuras publicaciones con el grupo, sin asignar automáticamente registros anteriores. La exportación de enlaces incluye la URL del grupo cuando existe esa relación.

Cada búsqueda con resultados exporta todos los grupos guardados a `data/exports/facebook_groups.csv`. Puedes regenerarlo sin abrir Facebook con `python -m src.group_extractor`.

## Revisiones diarias

La opción 6 de `python -m src.manager` lista grupos pendientes, con errores o revisados antes de hoy según la fecha local. No inicia la navegación. La función `review_group` recibe un lote de publicaciones y registra el fin de la revisión tras procesarlo. La ejecución diaria no está programada. Con la sesión iniciada y el navegador del perfil cerrado, ejecuta desde la raíz:

```powershell
python -m src.group_scanner --groups 3 --posts 50 --scrolls 15 --idle 3
```

Estos son los valores predeterminados. Para revisar un solo grupo pendiente usa `--name "Motos Cancun" --groups 1`. El escáner comprueba «Grupo público» en la interfaz en español y lee mensajes principales con URL verificable. Intenta expandir «Ver más» y comprueba tanto el texto como los enlaces del mensaje. No abre invitaciones ni analiza comentarios.

Se detiene por límite de publicaciones, desplazamientos o lecturas consecutivas sin novedades. Una revisión completada corresponde solo a esa muestra. Si no identifica ninguna publicación o no confirma la privacidad, deja el grupo para reintento. Usa la opción 3 de `python -m src.manager` para exportar los enlaces guardados y su procedencia.

Al importar publicaciones, se muestran por separado las nuevas apariciones y las URL de invitación vistas por primera vez en toda la base. Se vuelve a analizar el texto recibido aunque la publicación ya exista. Se conserva el texto original y el historial de enlaces.

## Probar frases propias en un grupo registrado

```powershell
python -m src.group_scanner --interactive --scrolls 5 --posts 30 --idle 3
```

Elige el número del grupo. Presiona Enter para usar solo tus frases, o selecciona 2 para partir de las ocho habituales y 3 para incluir las cinco adicionales. Escribe las frases separadas por comas, por ejemplo `grupo de vecinos, enlace para unirme`. Se eliminan duplicados y se conserva el orden. Las frases se usan solo en esa ejecución. La prueba guarda los resultados sin cambiar la revisión diaria.

Las búsquedas por palabras usan estas ocho frases en orden: `chat.whatsapp.com`, `únete a nuestro grupo`, `únete al grupo`, `enlace de invitación`, `grupo de WhatsApp`, `grupo de wpp`, `WhatsApp` y `wa.me`.

En **Contactos directos** puedes buscar por número o grupo de origen y exportar los resultados bajo demanda. Se reconocen enlaces numéricos de wa.me y enlaces de api.whatsapp.com/send o web.whatsapp.com/send con el parámetro phone. Se guarda una URL por número y se conservan las fuentes. El detector no infiere si el número es personal o comercial, no abre chats ni verifica los números. La consola los muestra en la opción 6 y permite exportarlos desde la opción 7.

Añade `--deep` a `--all-invites` o `--first-invite` para incluir `link del grupo`, `grupo de whats`, `grupo de wsp`, `grupo de wasap` y `comunidad de WhatsApp`.

## Buscar invitaciones en los grupos pendientes

```powershell
python -m src.group_scanner --all-invites --scrolls 5 --posts 30 --idle 3
```

Sin `--name`, el modo `--all-invites` procesa todos los grupos pendientes de revisión. Usa `--groups 2` para limitar el lote. Cada grupo completado vuelve a estar disponible al día siguiente. La búsqueda con nombre permite repetir una prueba sin cambiar la fecha de revisión.

El consolidado `data/exports/invitaciones_unicas.csv` contiene una fila por código de invitación registrado en los grupos de Facebook. Las URL de grupo y publicación se corresponden por posición. Para regenerarlo desde SQLite sin abrir el navegador, ejecuta `python -m src.group_scanner --export-unique`.

Puedes añadir `--extra-term "grupo de vecinos"`. Los términos adicionales se ejecutan después de los términos seleccionados. El contador de adicionales indica cuántas invitaciones aportó cada término respecto a las búsquedas anteriores del mismo grupo durante esa ejecución.

## Buscar todas las invitaciones en un grupo

```powershell
python -m src.group_scanner --name "Motos Cancun" --all-invites --scrolls 5 --posts 30 --idle 3
```

Este modo ejecuta todos los términos seleccionados aunque encuentre invitaciones en el primero. Los límites se aplican por término. Solo considera las publicaciones que Facebook muestra y para las que se puede confirmar una URL. Conserva en SQLite cada publicación con invitaciones y mantiene el estado de revisión diaria.

El escáner actualiza los tres CSV consolidados en `data/exports/` al terminar. Para generar un CSV de un solo grupo, elige 7 y luego 5 en el menú principal e introduce su ID. Se exporta el historial de ese grupo en SQLite. Los reportes históricos se conservan en `data/reports/` y las capturas en `data/screenshots/`. Las invitaciones no se abren.

## Pruebas

### Pruebas automatizadas sin Facebook

En Windows, con el entorno virtual activo, ejecuta `python -m unittest discover -s tests -v`. En Docker, tras construir la imagen, usa un contenedor temporal con almacenamiento aislado.

```powershell
docker compose run --rm --no-deps -v /app/data -v /profiles panel python -m unittest discover -s tests -v
```

Las pruebas cubren extracción de enlaces, migración de SQLite, reutilización de bytes idénticos con distintas URL, capturas de respaldo, perfiles independientes, reparto dinámico, esperas del muro, reintentos, cola de OCR, verificación de invitaciones y progreso del panel.

### Prueba manual en Facebook

Para probar un único grupo público registrado, incluso si ya se revisó hoy, ejecuta:

```powershell
python -m src.group_scanner --name "Motos Cancun" --first-invite --scrolls 5 --posts 30 --idle 3
```

Chromium se abre maximizado. El modo `--first-invite` busca dentro del grupo en el orden indicado arriba. Recorre los resultados de cada término antes de probar el siguiente. El límite de publicaciones se comparte entre las búsquedas. Guarda solo la primera publicación con invitaciones y conserva el estado de revisión diaria. Detectar una URL no confirma la vigencia de la invitación.
