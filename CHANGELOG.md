# Cambios

## 3.1 — 2026-12-17
- **⬆️ Prompt para actualizar mi proyecto** (en 📦 Formato): un prompt corto que el usuario copia a su IA junto con el ZIP de su proyecto (o sin ZIP, si es el mismo chat donde se hizo). La IA lee las fuentes más recientes (documentación oficial y su changelog, y el handbook de GitHub), revisa el proyecto y devuelve una tabla con las novedades de Serverless que puede aprovechar, con riesgo y esfuerzo. No toca nada hasta que el usuario elige; entonces entrega un ZIP parcial en formato Builder Hub. El prompt es autocontenido (no depende de ningún archivo nuevo del repo) y manda a la IA a leer la documentación oficial y el handbook, así que se mantiene al día con lo que se vaya añadiendo al handbook, sin tocar el bot.
- Corrige el número de versión del pie del menú, que se había quedado en 2.9 (la 3.0 no llegó a desplegarse).
- **Corrige el nombre del bot en el prompt principal:** decía @BuilderHubBot y el bot es @BuildHubApp.
- Los prompts cortos del chat dicen que, si las instrucciones completas del repo (que aún no hablan de tareas) contradicen el resumen, manda el resumen y la documentación oficial.
- Todo lo de la 3.0 (abajo) sigue igual.

## 3.0 — 2026-12-17
- **Tareas en segundo plano y schedules de Telegram Serverless** (novedad oficial del 8-dic-2026). El validador ahora entiende `tgcloud/tasks/<nombre>.js` (plano, con `export default`) y el módulo `sdk/tasks`, y revisa el bloque `"schedules"` de `tgcloud.jsonc`: nombre válido, que la tarea exista, cron de 5 campos en UTC (sin segundos ni `@daily`), `input` objeto y `enabled` booleano.
- Aviso nuevo si el código usa `setTimeout`/`setInterval` (no existen en Serverless): para «más tarde» hay que usar `tasks.enqueue`.
- **CLI oficial fijado en `@tgcloud/cli@0.3.0`** (la que trae `tasks`). Cambia el Dockerfile, así que hay que reconstruir.
- Prompts (`build-for-builder-hub.md` y los dos `chat-short`) y `docs/FORMAT.md`: ya no dicen «no hay cron»; explican tareas, límites (24 h máx., una sola ejecución sin reintentos, UTC) y los almacenes `cache` y `kv`.
- **Validación de cron más fina:** rechaza rangos invertidos (`5-1`) y fechas imposibles (`0 0 31 2 *`), y los nombres de schedule pasan a 1–64 caracteres, como hace el CLI. Aviso nuevo si hay muchas llamadas `api.*` dentro de un bucle (pueden morir en silencio).
- **Límites medidos** (10 encolados por ejecución, `input` ≤ 32 KB, 30 s de reloj, 3 s de CPU, 5 a la vez, sin reintentos) en los prompts y en `docs/FORMAT.md`.
- **📤 Exportar lo publicado** ahora incluye los schedules del bot en `tgcloud.jsonc`, si el CLI los trae.
- Tests nuevos de tareas, schedules, cron y exportación.

## 2.9 — 2026-11-28
- **Nueva imagen de marca con la paleta de Teleprojects:** el fondo del logo pasa del naranja/coral al degradado violeta → azul de Teleprojects, con su brillo arriba a la izquierda. La caja y la flecha siguen igual, en blanco.
- **La foto de perfil se actualiza sola** al arrancar (el bot detecta que la imagen cambió). Si no se aplicara, está en 🛡 Panel → 🎨 Perfil del bot.
- **Imagen del chat vacío** (`brand/banner-es-640x360.png` y `banner-en-640x360.png`): recoloreada con la misma paleta. Telegram no deja ponerla por código: súbela a mano en @BotFather → tu bot → Edit Bot → Edit Description Picture.
- Fuentes de la marca (`logo.svg`, `banner-*.html`) y `brand/README.md` con los colores nuevos.
## 2.8 — 2026-11-20
- **Aviso de acceso a Serverless:** Telegram Serverless sigue en beta y no está abierto a todos. Nuevo botón **❓ ¿No tienes Serverless?** en el menú principal: explica que se puede pedir acceso anticipado desde la web app de @BotFather (configuración de cualquiera de tus bots, o de uno nuevo → menú Serverless → Get access to Serverless) y envía dos capturas del proceso. El paso del token lleva además una nota breve.

## 2.7 — 2026-11-19
- **🩺 Estado** (en cada proyecto): informe de solo lectura de un bot publicado: módulos y revisión, handlers/endpoints, webhook (sincronizado, mensajes pendientes, último error), Mini App y si su botón de menú la abre, tablas, cambios de base de datos pendientes y comandos. Termina con una lista «A revisar». Usa el acceso guardado o pide el token una vez.
- **Errores con el trozo de código:** cada error del informe para la IA lleva el archivo, la línea y las líneas de alrededor (también los errores de sintaxis), y termina pidiendo que cambie **solo esos archivos**.
- **ZIP parcial** (`"partial": true` en `builderhub.json`): el hub conserva los módulos publicados que el ZIP no trae y solo cambia lo que trae; la versión se guarda como el proyecto **combinado y completo** (así se puede restaurar) y su CHANGELOG se completa con los bloques anteriores.
- **🧩 Mantener el resto:** si un ZIP no parcial borraría módulos, el hub avisa y ofrece tratarlo como parcial con un botón.
- Prompts y `docs/FORMAT.md`: la IA devuelve un ZIP parcial al corregir errores.

## 2.6 — 2026-11-19
- **📦 Exportar versiones:** manda un ZIP con **todas las versiones guardadas** de un proyecto (varios archivos si pasan de ~40 MB), cada una como proyecto completo, más `HISTORY.md` con sus novedades. También en la pantalla de eliminar: «📦 Exportar todo antes de eliminar», y tras exportar se confirma el borrado.
- **📤 Exportar lo publicado** (en cada proyecto) y **📤 Exportar un bot** (en el menú, por token): trae el código y la Mini App que un bot tiene **publicados ahora** en Telegram, en formato Builder Hub, aunque no se publicara con el hub o ya se haya eliminado de aquí. Se prueba que el ZIP recargado da «nada que cambiar».
- **📤 Publicar en otro bot** (en cada versión): lleva esa versión a otro bot pidiendo su token (se copia el código, no los datos).
- Cualquier ZIP exportado se manda al hub con el token de otro bot para ejecutarlo allí.

## 2.5 — 2026-11-19
- **Botón «📱 Activar botón de la Mini App»** al terminar de publicar un proyecto con Mini App, con un aviso: «si en el chat de tu bot no te aparece el botón para abrir la Mini App, púlsalo y lo pongo yo». Sirve cuando la IA no puso el botón en el código y la activación automática no bastó. Usa el acceso guardado; si no lo hay, el token recién usado (se conserva solo en memoria 15 minutos) o se lo pide al usuario.
- Al pulsarlo se pone el botón de menú aunque el bot ya tuviera otro (la activación automática respeta el que ya existía).

## 2.4 — 2026-11-19
- **La foto de perfil se aplica sola** al arrancar (si nunca se puso o si cambió la imagen), junto con los textos y comandos; antes había que pulsar 🛡 Panel → 🎨. El resultado (o el motivo del fallo) queda en el registro.
- Sigue sin poderse poner por código la imagen del chat vacío: solo en @BotFather (`brand/banner-es-640x360.png`).

## 2.3 — 2026-11-19
- Primera versión entregada por el Actualizador (la 2.1 ya estaba instalada). Sin cambios de funcionamiento: sirve para comprobar el camino de entrega y que «Permitir proyecto» funciona.
- La versión que muestra el bot (pie del menú) pasa a 2.3.

## 2.1 — 2026-11-19
- **Tus proyectos, reconocidos:** cada bot que publicas queda apuntado (por su ID público de app y tu usuario). Al mandar un ZIP, el bot reconoce de qué proyecto es por su nombre; si tienes varios y no está claro, te pregunta cuál (o «Otro bot»). En cada proyecto, «📦 Actualizar».
- **🔑 Recordar acceso** (opcional, activado por defecto en la revisión): el token se guarda **cifrado** y las siguientes actualizaciones y vueltas atrás no lo piden. «Olvidar acceso» lo borra.
- **Acceso perdido:** si el token se regenera o revoca, el proyecto se sigue viendo (versiones, historial, descargas) pero para tocar el bot se pide el token nuevo.
- **🧾 Historial por proyecto** (publicaciones, actualizaciones, restauraciones y fallos).
- **🗑 Eliminar del bot:** borra versiones, copias del canal, historial y acceso guardado, con confirmación. El bot del usuario sigue funcionando.
- **Marca:** logotipo, foto de perfil, banners (es/en), nombre, descripciones y comandos; textos y comandos se ponen solos al arrancar y la foto desde 🛡 Panel → 🎨 Perfil del bot.
- Comandos nuevos: /projects, /prompt, /contact, /help.

## 2.0 — 2026-11-19
- **Actualizar con novedades:** manda el ZIP nuevo cuando quieras (sin pulsar nada): el bot enseña las novedades de su `CHANGELOG.md` desde la versión publicada (`v1.2 → v1.3`), pide el token y muestra la revisión con ✅ Actualizar / ✖️ Cancelar.
- **🗂 Mis proyectos:** historial de versiones de cada bot con fecha, novedades y SHA-256; ⬅️ volver a la anterior, ➡️ ir a la siguiente, restaurar cualquiera y 📥 descargar su ZIP.
- **Restaurar de forma segura:** solo se descarga esa versión (a memoria), se comprueba su SHA-256, se valida otra vez y se enseña el plan antes de tocar nada; al terminar se borra.
- **Anti-rollback:** `no_rollback_before` en `builderhub.json` impide volver más atrás y el bot dice hasta qué versión se puede; también bloquea si hiciera falta un cambio manual en la base de datos y avisa si alguna versión borró datos. Subir un ZIP más antiguo cuenta como volver atrás.
- **Si una actualización falla:** botón para volver a la versión que había, con el mismo token.
- **Copias en Telegram:** canal privado configurable desde el panel (💾); sin canal, la copia es el propio ZIP del usuario. Los ZIP del chat no se borran nunca.
- **Botón de menú de la Mini App activado solo** al publicar (sin pasar por @BotFather).
- **Cola con posición** cuando hay más publicaciones que huecos; huecos a la vez configurables en el panel (1–4).
- **Contacto con el propietario:** tipos, hilo, bandeja con filtros, respuestas rápidas, notas, destacados, resolver y avisar, retirar la última respuesta (48 h) y bloquear.
- Formato: `CHANGELOG.md` y `builderhub.json` documentados en `docs/FORMAT.md` y en los prompts; ejemplo actualizado.
- Corregido: la URL de la Mini App no salía si sus archivos no cambiaban.

## 1.1 — 17-11-2026
- Botón «Copiar prompt para la IA» en 📦 Formato: envía un prompt corto en un solo mensaje (es/en según el usuario) que manda a la IA a leer el completo en GitHub.
- Módulo de mensajes enriquecidos en los prompts (pregunta al usuario) y guía `docs/RICH-MESSAGES.md` con todas las etiquetas, límites, botones, errores típicos y patrón con respaldo.
- Manejador de errores y registro de cada mensaje recibido (sin contenido) para diagnosticar.

## 1.0 — 2026-11-17
- Primera versión de **Builder Hub** (*Ship your Telegram Serverless bot from any AI chat*).
- Publicación en 3 pasos desde el chat: token de acceso de Serverless (el mensaje se borra al momento) → ZIP del proyecto → revisión de cambios → publicar.
- Validación antes de publicar: estructura de `tgcloud/`, nombres de handlers (lista oficial de Telegram), endpoints, importaciones, `export default`, `require`, claves foráneas, sintaxis con `node --check` y Mini App. Informe de errores en inglés listo para pegárselo a la IA.
- Plan con módulos nuevos, cambiados y **borrados**, cambios de base de datos seguros, destructivos (con doble confirmación) y manuales.
- Publicación con el CLI oficial `@tgcloud/cli@0.2.0` (`push` + `migrate --safe`/`--yes`) e informe final (Mini App, webhook, recordatorio de regenerar el token).
- Seguridad: tokens solo en memoria y enmascarados en los registros; contenedor sin root, de solo lectura, sin capacidades y con los proyectos en memoria.
- Panel de administración: registro abierto/cerrado, tamaño máximo del ZIP, límite diario, bloqueos y estadísticas. Español e inglés.
- Documentación: `docs/FORMAT.md`, prompt para cualquier IA (`prompts/build-for-builder-hub.md`) y proyecto de ejemplo (`examples/hello-bot`).
