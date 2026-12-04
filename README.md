videos
## Recursos por mensaje privado («Comenta TUBO y te lo mando»)
Lo hace solo `dm_recursos.py` cada 10 min dentro de `publicar.yml`:
1. Quien te escribe LISTO (o la palabra clave, p. ej. TUBO) por DM: si te sigue, le manda la imagen y las gracias; si no, un solo aviso. Va primero porque **Meta solo deja escribir por la API durante 24 h desde el último mensaje de esa persona**; pasado ese plazo hace falta que vuelva a escribir (una historia «si comentaste TUBO y no te llegó, escríbeme TUBO» sirve).
2. Comentarios con una palabra clave de `recursos.json` en los reels de los últimos 7 días (Meta no deja responder en privado a un comentario más viejo): una respuesta privada («sígueme y contéstame LISTO») a cada persona, una sola vez.
3. Una respuesta pública bajo ese comentario («Mira tu DM»), una vez.
4. Todo queda en `dm.json`: nunca se escribe dos veces lo mismo a nadie; si ya le respondiste a mano, no le escribe.

**Tope y pausas** (`dm_ajustes.json`): `envio_auto` (enviar tras LISTO: sí/no), `tope_dia` y `tope_vuelta` (mensajes y respuestas públicas, todo junto), `pausa_segundos` (espera al azar entre envíos), `aviso_publico`, y cuántas horas se para si Meta pone su límite (#4) o lo frena como spam. Cada vuelta deja en el registro de GitHub una línea «DM resumen» y una línea por envío o error. Los nombres salen recortados porque el registro es público.

Probar sin enviar nada: en GitHub, Actions → **dm-prueba** → Run workflow, modo «prueba» (cuenta sin nombres quién escribió LISTO y quién sigue en plazo, y lista lo que mandaría). En local: `PRUEBA=1 python3 dm_recursos.py` (con IG_TOKEN e IG_USER_ID).

Añadir un recurso nuevo (p. ej. GRUPO): copiar la imagen a `r/<nombre al azar>.jpg` y añadir en `recursos.json` la clave con `imagen`, `pedir` y `gracias`. Instagram solo deja mandar la imagen desde un enlace público, por eso vive en `r/` con un nombre que no se puede adivinar.
