# Mundo Católico — actualización automática de 12 canales

**Objetivo:** mostrar el video largo más reciente de cada canal, sin Shorts ni directos activos, manteniendo **exactamente** la distribución, clases y botones de `canales.html`.

## 1. Qué hace el sistema

1. GitHub Actions se ejecuta cada tres horas (`17 */3 * * *`, en horario UTC) y también manualmente.
2. Resuelve una vez el identificador `UC...` de cada canal a partir de su enlace `@handle` y luego lo guarda.
3. Intenta obtener la lista RSS de **videos normales** (`UULF...`) y, si no está disponible, el RSS general del canal.
4. `yt-dlp` consulta los metadatos del video sin descargarlo. Exige al menos **181 segundos**, que no esté en directo ni programado, y que la duración sea conocida.
5. Si encuentra un video válido más reciente, actualiza `data/videos.json`; si no, conserva el video anterior.
6. GitHub guarda un commit **solo si cambian los datos**. Netlify despliega el commit cuando el repositorio está conectado.
7. `js/videos-auto.js` lee el JSON y sustituye solo el `src` del `iframe` de cada tarjeta; los enlaces y diseño permanecen iguales.

## 2. Copia de archivos a tu proyecto

Copia exactamente estas rutas **en la raíz del repositorio**:

```text
mundo-catolico/
├── canales.html                        # Tu archivo ORIGINAL, sin reemplazarlo
├── .github/
│   └── workflows/
│       └── actualizar-videos.yml
├── config/
│   └── canales.json
├── data/
│   └── videos.json
├── scripts/
│   ├── actualizar_videos.py
│   └── requirements.txt
└── js/
    └── videos-auto.js
```

Conserva también todos tus archivos existentes (`css/`, `js/nav.js`, las demás páginas, etc.).

## 3. ÚNICO cambio en `canales.html`

**Antes de `</body>`**, agrega:

```html
<script src="/js/videos-auto.js" defer></script>
```

No reemplaces los 12 bloques `<div class="channel-card">` ni agregues clases nuevas. Cada tarjeta mantiene su iframe HTML original como respaldo.

En los archivos de código adjuntos el script reconoce tus botones actuales, incluyendo:
- Canal EWTN
- Canal Padre Roberto Pasolini
- Canal Padre Carlos Rosell
- Canal Munilla
- Canal Magnificat
- Canal Voz Católica
- Canal Hno. Ariel Zuñiga
- Canal P. Percy Gutiérrez
- Canal Fray Nelson Medina
- Canal Padre Juan Carlos Vásconez
- Canal Robert Barron
- Canal P. Gabriel Romanelli

Si cambias el **texto** de alguno de esos botones más adelante, actualiza su etiqueta en `js/videos-auto.js` y `config/canales.json`.

## 4. Activar el proceso en GitHub

1. Sube los archivos a la **rama principal que Netlify publica** (`main` en muchos proyectos).
2. En GitHub, abre el repositorio → **Actions**.
3. Selecciona el workflow **Actualizar videos de canales catolicos**.
4. Pulsa **Run workflow** para ejecutar una revisión manual inicial.
5. Abre el log de `Revisar canales de YouTube` para comprobar cada canal.
6. Si se detectaron videos válidos, aparecerá un commit de `mundo-catolico-bot` que actualiza `data/videos.json`.
7. Cuando Netlify publique ese commit, visita `https://mundo-catolico.netlify.app/canales` y recarga la página.

**Permisos:** el workflow solicita `contents: write` para realizar el commit con `GITHUB_TOKEN`. Si recibe un error 403 al hacer push, verifica la política de permisos de **Settings → Actions → General → Workflow permissions** y cualquier regla de protección de la rama. No hace falta crear un token personal ni publicar ninguna clave.

**Importante:** los workflows programados se ejecutan desde la rama por defecto del repositorio. Si Netlify publica una rama distinta, habrá que ajustar esa configuración.

## 5. Netlify: sin configuración adicional normalmente

Como tu web ya publica desde GitHub, el cambio de `data/videos.json` debería activar un despliegue de Netlify. **No necesitas instalar un plugin ni crear un servidor**.

Si los commits automáticos del bot no activan Netlify en tu configuración:

1. En Netlify, abre el sitio → **Build & deploy → Build hooks** (los nombres pueden cambiar en la interfaz).
2. Crea un nuevo hook vinculado a la rama de producción.
3. Copia la URL secreta del hook.
4. En GitHub → repositorio → **Settings → Secrets and variables → Actions → New repository secret**, crea `NETLIFY_BUILD_HOOK_URL` y pega el valor.
5. El workflow hará una solicitud a ese hook **solo cuando detecte cambios**.

No coloques esa URL ni claves en un archivo `.js`, `.html`, JSON o en un commit de GitHub.

## 6. Comprobación local (opcional)

Para probar la generación en una terminal con Internet:

```bash
python -m pip install -r scripts/requirements.txt
python scripts/actualizar_videos.py --dry-run
python scripts/actualizar_videos.py
```

Se recomienda tener **Deno 2.x** instalado para los desafíos JavaScript de YouTube.

Para visualizar el frontend usa **Live Server** o Netlify, no `file://`: en local, el `fetch('/data/videos.json')` requiere servidor HTTP.

## 7. Límites importantes

- **Shorts:** no hay una señal RSS fiable que distinga absolutamente todos los Shorts. Se usa la lista `UULF` de videos normales cuando está disponible y un filtro adicional de **duración superior a 180 segundos**. Por ello, un video normal de 2 minutos también se excluirá. Puedes cambiar `min_duration_seconds` en `config/canales.json`.
- **Directos activos:** se excluyen `is_live`, `is_upcoming` y `post_live`. Una grabación de un directo ya finalizado (`was_live`) puede aparecer, porque ya no es un directo activo.
- **YouTube puede bloquear yt-dlp o las consultas RSS en GitHub:** si no se pueden verificar metadatos, el sistema no reemplaza el video anterior. Esto hace que la automatización sea conservadora, no infalible.
- **Videos que prohíben insertar:** la verificación intenta descartar una prohibición explícita cuando el metadato existe, pero no garantiza que todo iframe se pueda reproducir en tu dominio. Los botones del canal originales quedan como alternativa.
- **RSS normalmente expone un conjunto limitado de publicaciones recientes**, no el historial completo; la pestaña `/videos` sirve como respaldo cuando se necesite.
- **GitHub Actions programado** puede retrasarse y en repositorios públicos inactivos por 60 días puede desactivarse automáticamente. El botón **Run workflow** sigue siendo útil para pruebas.

## 8. Qué no cambia

- Colores y diseño oscuro/dorado.
- Filas y tamaños de las tarjetas.
- Orden de los canales.
- Botones `channel-button` y sus destinos.
- Menú de navegación y resto de secciones de la página.
- Archivos CSS y HTML de otras páginas.

## 9. Si uno de los canales no se actualiza

Abre el log del workflow. Si la resolución del ID `UC...` falla, puedes encontrar el identificador real de ese canal y agregar la propiedad `"channel_id": "UC..."` en la entrada correspondiente de `config/canales.json`. Evita usar IDs de otros canales: afectarían solo a esa tarjeta.

## 10. Próxima mejora opcional

Si YouTube modifica sus páginas o limita las consultas automáticas desde GitHub, el siguiente paso sería usar la **YouTube Data API** con una clave almacenada exclusivamente como GitHub Secret. Esta implementación inicial **no necesita API key**.
