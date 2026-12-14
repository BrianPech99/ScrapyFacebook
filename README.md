# ScrapyFacebook

Aplicación de consola en Python que detecta invitaciones de WhatsApp en publicaciones importadas desde un CSV. Guarda las publicaciones y sus enlaces en SQLite para consultarlos y exportarlos.

El buscador de Facebook funciona por separado. Usa Playwright para abrir Chromium, buscar grupos y diagnosticar el filtro de grupos públicos. **La extracción automática de publicaciones sigue pendiente.**

## Instalación en Windows

Ejecuta estos comandos en PowerShell desde la raíz del proyecto. El proyecto se ha probado con Python 3.11. Si ya tienes el entorno `.venv`, omite la primera línea.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Solo necesitas instalar Chromium si vas a usar el buscador de Facebook.

```powershell
python -m playwright install chromium
```

## Importar publicaciones

Puedes probar este flujo sin una cuenta de Facebook. Crea la carpeta `data` si aún no existe y guarda un archivo `data/publications_input.csv` en UTF-8, separado por comas. Usa publicaciones que tengas autorización para procesar.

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

El menú permite listar registros, buscar por plataforma, grupo, texto o URL, y consultar estadísticas. La opción 3 exporta todos los enlaces a `data/whatsapp_links.csv`.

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

Introduce una palabra clave y una ciudad o estado. El buscador combina ambos términos, intenta abrir la categoría Grupos y busca el texto «Grupos públicos» en la interfaz en español. Guarda una captura de diagnóstico en `data/public_filter_debug.png`. Por ahora el filtro no se aplica automáticamente y la búsqueda no alimenta la base de datos.

**Privacidad.** Git ignora `.env` y toda la carpeta `data/`. Evita compartir el perfil del navegador, las capturas y los archivos locales que puedan contener información privada.

## Pruebas

```powershell
python -m unittest discover -s tests -v
```

Las pruebas cubren la detección de enlaces, el procesamiento de publicaciones y el almacenamiento en bases temporales. La navegación en Facebook requiere verificación manual.
