# ScrapyFacebook

ScrapyFacebook permite buscar grupos públicos de Facebook por tema y ubicación, revisar sus publicaciones y organizar invitaciones de WhatsApp y contactos directos (`wa.me`). El panel web local y el menú de consola comparten la misma base SQLite. También puedes importar publicaciones desde un CSV.

El escáner lee texto, códigos QR y, opcionalmente, texto en imágenes mediante OCR. Conserva las publicaciones de origen para revisar las detecciones y evita duplicar enlaces en los listados únicos. El verificador consulta la vista previa de las invitaciones de grupo. Los números de contacto quedan sin verificar.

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

En **Escáner**, selecciona manualmente cinco grupos públicos guardados, elige **Recorrer el muro**, activa QR y OCR y fija el límite en 10 imágenes por grupo. El máximo es de 50 imágenes. El recorrido puede terminar antes si se agotan las publicaciones o se alcanza otro límite.

La detección de imágenes repetidas se aplica durante el recorrido de cada grupo. Una ejecución posterior puede volver a leer la misma imagen. Para evaluar los resultados, distingue los enlaces nuevos de los que ya estaban guardados y revisa los números reconocidos en sus publicaciones originales.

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

### Categorías de WhatsApp

En la opción 11, elige un número para listar nombres, estado, motivo de clasificación y enlace. Pulsa R para recalcular las categorías desde SQLite y actualizar el CSV consolidado sin acceder a WhatsApp. Pulsa 0 para regresar.

La clasificación automática usa palabras y emojis del nombre verificado. Da prioridad a empleos y educación. Es una estimación del tema. «Otros» indica un nombre ambiguo y «Sin clasificar» incluye invitaciones sin nombre. Una nueva verificación con nombre actualiza la clasificación. Si falta el nombre, se conserva la última categoría conocida. El CSV incluye `category` y `category_reason`.

### Verificación de WhatsApp

En la opción 10, elige 1 para revisar todas las invitaciones únicas de grupos registrados, 2 para comprobar las pendientes o 3 para volver a consultar las anteriores. Las opciones 4 y 5 filtran por estado, 6 muestra el resumen y 7 busca por nombre. Usa 0 para volver.

El verificador utiliza Chromium en segundo plano y un contexto independiente por invitación. Solo lee la vista previa pública, sin iniciar sesión, abrir la aplicación ni solicitar acceso. Un nombre que coincide con el título de la vista previa y el texto de invitación permite clasificarla como probablemente activa. Esto no garantiza el ingreso. Solo un aviso explícito de invalidez o restablecimiento se clasifica como inválido. Una página genérica queda indeterminada.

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

## Buscar grupos en Facebook

Para revisar la sesión, crea un archivo `.env` en la raíz del proyecto. El módulo de sesión exige que ambas variables tengan contenido, pero el inicio de sesión es manual. Puedes usar estos valores de ejemplo sin guardar tu contraseña real.

```dotenv
FACEBOOK_EMAIL=manual
FACEBOOK_PASSWORD=manual
```

```powershell
python -m src.facebook_browser
```

Inicia sesión en Chromium si es necesario y presiona Enter en la consola para cerrar el navegador. El perfil se conserva en `data/facebook_profile/`.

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

Estos son los valores predeterminados. Para revisar un solo grupo pendiente usa `--name "Motos Cancun" --groups 1`. El escáner comprueba «Grupo público» en la interfaz en español y lee mensajes principales con URL verificable. Intenta expandir «Ver más» y comprueba tanto el texto como los enlaces del mensaje. No abre invitaciones ni analiza imágenes o comentarios.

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

Para probar un único grupo público registrado, incluso si ya se revisó hoy, ejecuta:

```powershell
python -m src.group_scanner --name "Motos Cancun" --first-invite --scrolls 5 --posts 30 --idle 3
```

Chromium se abre maximizado. El modo `--first-invite` busca dentro del grupo en el orden indicado arriba. Recorre los resultados de cada término antes de probar el siguiente. El límite de publicaciones se comparte entre las búsquedas. Guarda solo la primera publicación con invitaciones y conserva el estado de revisión diaria. Detectar una URL no confirma la vigencia de la invitación.

```powershell
python -m unittest discover -s tests -v
```

Las pruebas cubren la detección de enlaces, el procesamiento de publicaciones y el almacenamiento en bases temporales. La navegación en Facebook requiere verificación manual.
