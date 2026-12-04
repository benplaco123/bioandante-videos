#!/usr/bin/env python3
"""Cada vuelta en GitHub: manda por mensaje privado los recursos que se piden en comentarios («Comenta TUBO…»).

1. Quien escribe LISTO (o TUBO) por DM tras el pedido → si te sigue, recibe la imagen y las gracias; si no, un único aviso.
   Va primero porque Meta solo deja escribirle durante 24 h desde su último mensaje.
2. Comentario con la palabra clave (recursos.json) → una sola respuesta privada: «sígueme y contéstame LISTO» (hasta 7 días).
3. Un aviso público bajo ese comentario («Mira tu DM»), una vez.
Todo con un tope diario y pausas entre envíos (dm_ajustes.json), y todo queda en dm.json para no escribir dos veces a nadie.
PRUEBA=1 no manda nada: dice lo que haría. DIAG=1 (no manda nada) cuenta, sin nombres, quién escribió LISTO y quién sigue en plazo.
"""
import os, time, json, re, random, unicodedata, datetime, urllib.request, urllib.parse, urllib.error
API = 'https://graph.facebook.com/v23.0/'
T, U = os.environ['IG_TOKEN'], os.environ['IG_USER_ID']
REPO = os.environ.get('GITHUB_REPOSITORY', 'benplaco123/bioandante-videos')
WEB = f"https://{REPO.split('/')[0]}.github.io/{REPO.split('/')[1]}/"
DIAG = os.environ.get('DIAG') == '1'
PRUEBA = os.environ.get('PRUEBA') == '1' or DIAG
REPASO = os.environ.get('REPASO') == '1'   # one-off: read ~2 months of DMs and record in dm.json who already got it by hand; sends nothing
REINTENTO = os.environ.get('REINTENTO') == '1'   # one-off, asked by the user: also try those whose 24 h already closed (Meta usually refuses)
NO_SIGUE = 'Aún no me sigues 🙂 Sígueme en @bio.andante y vuelve a escribirme «LISTO», y te lo mando.'
AHORA = datetime.datetime.now(datetime.timezone.utc)
ahora = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
hace = lambda h: (AHORA - datetime.timedelta(hours=h)).isoformat()[:19]
HOY = AHORA.strftime('%Y-%m-%d')
norm = lambda s: unicodedata.normalize('NFD', (s or '')).encode('ascii', 'ignore').decode().upper()
oc = lambda u: (u or '?')[:3] + '…'   # the run logs are public (public repo): never a full username
quien = lambda u, sid: f'{oc(u)} [{sid}]' if REINTENTO else oc(u)   # the IG id means nothing outside dm.json: lets the user find them

# settings: dm_ajustes.json; each one can be overridden by an environment variable for a single test
A = {'envio_auto': False, 'tope_dia': 80, 'tope_vuelta': 4, 'pausa_segundos': [20, 50], 'aviso_publico': True,
     'horas_parado_si_limite': 3, 'horas_parado_si_bloqueo': 24}
if os.path.exists('dm_ajustes.json'): A.update(json.load(open('dm_ajustes.json')))
sino = lambda env, v: os.environ.get(env, '1' if v else '0') == '1'
ENVIO_AUTO, AVISO_PUBLICO = sino('ENVIO_AUTO', A['envio_auto']), sino('AVISO_PUBLICO', A['aviso_publico'])
TOPE_DIA, TOPE_VUELTA = int(os.environ.get('TOPE_DIA', A['tope_dia'])), 0 if REPASO else int(os.environ.get('TOPE', A['tope_vuelta']))

def abre(req):
    try: return json.loads(urllib.request.urlopen(req, timeout=60).read())
    except urllib.error.HTTPError as e: return {'error': e.read().decode()[:300]}
    except Exception as e: return {'error': f'{type(e).__name__}: {e}'[:300]}

def call(path, data=None, **q):
    q['access_token'] = T
    if data is None: return abre(urllib.request.Request(API + path + '?' + urllib.parse.urlencode(q)))
    return abre(urllib.request.Request(API + path, data=urllib.parse.urlencode({**data, **q}).encode()))

def todo(path, maxn=1000, **q):   # every page of a list (comments), not just the first
    r = call(path, **q); out = r.get('data', [])
    while r.get('paging', {}).get('next') and len(out) < maxn:
        r = abre(r['paging']['next']); out += r.get('data', [])
    return out

def tipo_error(r):
    s = str(r.get('error', '')); low = s.lower()
    code = int((re.search(r'"code":\s*(\d+)', s) or [0, 0])[1]); sub = (re.search(r'"error_subcode":\s*(\d+)', s) or [0, ''])[1]
    if code in (4, 17, 32, 613) or 'request limit' in low or '"is_transient":true' in low: return 'límite'
    if code == 368 or 'temporarily blocked' in low or 'spam' in low: return 'bloqueo'
    if sub in ('2534022', '2018278', '2018108') or 'outside of allowed window' in low or 'window' in low: return 'fuera de plazo'
    if code == 551 or sub == '1545041': return 'no disponible'
    return 'otro'

st = json.load(open('dm.json')) if os.path.exists('dm.json') else {'comentarios': {}, 'personas': {}}
st.setdefault('envios', {})
N = {'hoy': st['envios'].get(HOY, 0), 'vuelta': 0}
PARADO = [None]
if st.get('pausa_hasta', '') > ahora():
    PARADO[0] = f"parado hasta {st['pausa_hasta'][:16]} UTC: {st.get('pausa_motivo')}"
    if PRUEBA: print('(prueba) ignoro la pausa:', PARADO[0]); PARADO[0] = None
quedan = lambda: 0 if PARADO[0] else min(TOPE_VUELTA - N['vuelta'], TOPE_DIA - N['hoy'])

def parar(motivo, horas):
    PARADO[0] = motivo
    if not PRUEBA: st['pausa_hasta'], st['pausa_motivo'] = (AHORA + datetime.timedelta(hours=horas)).isoformat(timespec='seconds'), motivo
    print(f'DM PARADO {horas} h: {motivo}')

def escribe(path, data, que):
    """One write to Meta (DM or public reply): counts against the caps, waits between sends, logs the result."""
    if quedan() <= 0: return None
    if N['vuelta'] and not PRUEBA: time.sleep(random.uniform(*A['pausa_segundos']))   # spaced out: bursts are what Meta cuts
    N['vuelta'] += 1; N['hoy'] += 1
    if PRUEBA: print('  (prueba) mandaría', que); return {'message_id': 'prueba', 'id': 'prueba'}
    r = call(path, data)
    if 'error' in r:
        t = r['tipo'] = tipo_error(r)
        print(f'  ERROR {que}: {t} · {r["error"][:200]}')
        if t == 'límite': parar('límite de llamadas de Meta (#4)', A['horas_parado_si_limite'])
        elif t == 'bloqueo': parar('Meta lo frena como spam o bloqueo temporal', A['horas_parado_si_bloqueo'])
    else: print('  ok', que)
    return r

manda = lambda sid, message, que, **extra: escribe(f'{U}/messages', {'recipient': json.dumps(sid), 'message': json.dumps(message), **extra}, que)
HUMANO = {'messaging_type': 'MESSAGE_TAG', 'tag': 'HUMAN_AGENT'}   # Meta allows a person's own reply up to 7 days, if the app has that permission

R = json.load(open('recursos.json'))
# TUBO, but also Tuboo, Tubi, Tuboooo, Tubooo9, tubos (19 nov: seven people wrote it like that and never got their DM); not tuberculosis
def pide(k, text): return any(w.startswith(k[:-1]) and len(w) <= len(k) + 3 for w in re.findall(r'\w+', norm(text)))
clave_en = lambda text: next((k for k in R if pide(k, text)), None)
LISTO_RE = r'\b(LISTO|LISTA|LISTOO+|YA|HECHO|TE SIGO|YA TE SIGO|SIGUIENDO|DONE|OK)\b'
hace7 = hace(24 * 7)[:16]

def conversaciones(horas, maxn):
    """Most recent DM conversations first, until they are older than `horas` (Meta only lets you write within 24 h)."""
    r = call(f'{U}/conversations', platform='instagram', limit=50,
             fields='participants,updated_time,messages.limit(10){message,from,created_time}')
    out, corte = [], hace(horas)
    while True:
        if 'error' in r:
            print('DM: no pude leer las conversaciones:', tipo_error(r), r['error'][:160])
            if tipo_error(r) == 'límite': parar('límite de llamadas de Meta (#4) al leer los DM', A['horas_parado_si_limite'])
            break
        d = r.get('data', []); out += d
        if not d or len(out) >= maxn or d[-1].get('updated_time', '')[:19] < corte or not r.get('paging', {}).get('next'): break
        r = abre(r['paging']['next'])
    return out

def otro_de(c):
    return next((x for x in c.get('participants', {}).get('data', []) if x.get('id') != U and x.get('username') != 'bio.andante'), None)

# 1 · who wrote LISTO (or the keyword) by DM: deliver, the window that closes first goes first
pend = {sid: p for sid, p in st['personas'].items() if not p.get('enviado')}
cands, fuera, a_mano = [], 0, 0
conv = [] if PARADO[0] else conversaciones(24 * 60 if DIAG or REPASO or REINTENTO else 24, 1200 if DIAG or REPASO or REINTENTO else 300)
lim24 = hace(23.5)   # a margin: Meta counts 24 h from their last message, and a run takes minutes
diag = {'conversaciones leídas': len(conv), 'pendientes': len(pend), 'pendientes con conversación': 0, 'nunca contestaron': 0,
        'contestaron otra cosa': 0, 'escribieron LISTO o TUBO': 0, 'de esos, aún en plazo (24 h)': 0,
        'último mensaje suyo por semana': {}}
for c in conv:
    o = otro_de(c)
    if not o: continue
    sid = o['id']; p = st['personas'].get(sid)
    if p and p.get('enviado'): continue
    msgs = c.get('messages', {}).get('data', [])
    desde = (p or {}).get('pedido', '')[:19]
    suyos = [m for m in msgs if (m.get('from') or {}).get('id') == sid and m['created_time'][:19] > desde]
    if p: diag['pendientes con conversación'] += 1
    if not suyos:
        if p: diag['nunca contestaron'] += 1
        continue
    ultimo = max(m['created_time'][:19] for m in suyos)   # the 24 h window counts from their last message, whatever it says
    if p:
        sem = datetime.date.fromisoformat(ultimo[:10]); sem = str(sem - datetime.timedelta(days=sem.weekday()))
        diag['último mensaje suyo por semana'][sem] = diag['último mensaje suyo por semana'].get(sem, 0) + 1
    piden = [m for m in suyos if clave_en(m.get('message')) or (p and re.search(LISTO_RE, norm(m.get('message'))))]
    if not piden:
        if p: diag['contestaron otra cosa'] += 1
        continue
    clave = p['clave'] if p else clave_en(piden[0].get('message'))
    # answered by hand (an image or any message of ours that the script did not write) → never send again
    auto = {R[clave]['pedir'], NO_SIGUE}
    primero = desde if p else min(m['created_time'][:19] for m in piden)
    if any((m.get('from') or {}).get('id') != sid and m['created_time'][:19] > primero and (m.get('message') or '') not in auto for m in msgs):
        a_mano += 1
        if DIAG:
            for m in msgs:
                if (m.get('from') or {}).get('id') != sid and m['created_time'][:19] > primero and (m.get('message') or '') not in auto:
                    k = 'nuestro: ' + ((m.get('message') or '(sin texto: imagen)')[:45]) + (' | pedido ' + (p or {}).get('pedido', '')[:10])
                    diag.setdefault('a mano', {})[k] = diag.setdefault('a mano', {}).get(k, 0) + 1
        if p and not PRUEBA: p['enviado'] = 'a mano'
        continue
    if p: diag['escribieron LISTO o TUBO'] += 1
    if ultimo < lim24:
        fuera += 1
        if not REINTENTO: continue
    if p: diag['de esos, aún en plazo (24 h)'] += 1
    cands.append((ultimo, sid, clave, o.get('username') or (p or {}).get('usuario'), piden))
cands.sort()
if DIAG or REPASO: print('DM diagnóstico:', json.dumps(diag, ensure_ascii=False, sort_keys=False))

for ultimo, sid, clave, usuario, piden in cands if ENVIO_AUTO else []:
    if quedan() <= 0: break
    p = st['personas'].get(sid)
    nuevo = max(m['created_time'][:19] for m in piden)
    # the follow check uses Meta's tiny per-app quota: only ask again with a NEW LISTO, or every 3 h after the notice
    if p and p.get('visto') and nuevo <= p['visto'] and p.get('revisado', '') > hace(3): continue
    if not p and not PRUEBA:   # someone who never commented and asks by DM (e.g. after a story)
        p = st['personas'][sid] = {'usuario': usuario, 'clave': clave, 'pedido': min(m['created_time'][:19] for m in piden), 'origen': 'dm'}
    p = p if p is not None else {}
    fr = call(sid, fields='is_user_follow_business')
    if 'error' in fr and tipo_error(fr) != 'límite': print('  no se pudo mirar si sigue', quien(usuario, sid), fr['error'][:120]); continue
    # the user (17 nov): trust LISTO. Meta often refuses this one check for hours (a tiny per-app quota) while messages still go out
    sigue = True if 'error' in fr else fr.get('is_user_follow_business')
    if REINTENTO: print('  sigue:', 'no se sabe (límite de Meta)' if 'error' in fr else ('sí' if sigue else 'NO'), quien(usuario, sid))
    if not PRUEBA: p['visto'], p['revisado'] = nuevo, ahora()[:19]
    rec = R[clave]
    if sigue:
        if quedan() < (1 if rec.get('enlace') else 2): break   # image and thanks go together or not at all
        if rec.get('enlace'):   # HTML tool: the link goes inside the thanks ({enlace})
            r = manda({'id': sid}, {'text': rec['gracias'].replace('{enlace}', rec['enlace'] if rec['enlace'].startswith('http') else WEB + rec['enlace'])}, f'{clave} (enlace) a {oc(usuario)}')
        else:
            img = {'attachment': {'type': 'image', 'payload': {'url': WEB + rec['imagen']}}}
            r = manda({'id': sid}, img, f'{clave} (imagen) a {quien(usuario, sid)}')
            extra = {}
            if REINTENTO and r and r.get('tipo') == 'fuera de plazo' and ultimo > hace(24 * 7):
                extra = HUMANO; r = manda({'id': sid}, img, f'{clave} (imagen, respuesta personal) a {quien(usuario, sid)}', **extra)
            if r and 'error' not in r: manda({'id': sid}, {'text': rec['gracias']}, f'{clave} (gracias) a {quien(usuario, sid)}', **extra)
        if r and 'error' not in r:
            if not PRUEBA: p['enviado'] = ahora()
        elif r and r.get('tipo') in ('fuera de plazo', 'no disponible') and not PRUEBA: p['sin_entrega'] = r['tipo']
    elif not p.get('aviso_no_sigue'):
        r = manda({'id': sid}, {'text': NO_SIGUE}, f'aún no sigue: {quien(usuario, sid)}')
        if r and 'error' not in r and not PRUEBA: p['aviso_no_sigue'] = ahora()
    else: print('  sigue sin seguir', quien(usuario, sid))
    if PARADO[0]: break

# 2 · comments that ask for a resource (Instagram only lets you answer privately within 7 days)
nuevos = 0
for m in [] if quedan() <= 0 else call(f'{U}/media', fields='id,timestamp,comments_count', limit=25).get('data', []):
    if quedan() <= 0: break
    if not m.get('comments_count') or m['timestamp'][:16] < hace7: continue
    for c in sorted(todo(m['id'] + '/comments', fields='id,username,text,timestamp', limit=100), key=lambda c: c['timestamp']):   # oldest first
        if c['id'] in st['comentarios'] or c.get('username') == 'bio.andante' or c['timestamp'][:16] < hace7: continue
        clave = clave_en(c.get('text'))
        if not clave: continue
        if any(p.get('usuario') == c.get('username') and p.get('clave') == clave for p in st['personas'].values()):
            if not PRUEBA: st['comentarios'][c['id']] = 'ya pedido antes'
            continue
        r = manda({'comment_id': c['id']}, {'text': R[clave]['pedir']}, f'pedido {clave} a {oc(c.get("username"))}')
        if r is None: break
        nuevos += 1
        if PRUEBA: continue
        if 'error' not in r:
            st['comentarios'][c['id']] = 'pedido'
            if r.get('recipient_id'): st['personas'][r['recipient_id']] = {'usuario': c.get('username'), 'clave': clave, 'pedido': ahora()}
        elif r.get('tipo') in ('límite', 'bloqueo'): break   # stays unanswered: retried next run
        else: st['comentarios'][c['id']] = f"fallo ({r.get('tipo')}): " + r['error'][:120]
        if PARADO[0]: break

# 3 · a public reply under each comment already answered in private, once, within the same daily cap
PUBLICOS = ['¡Te lo he mandado por mensaje privado! 📩 Y si te ha gustado, compártelo con 🔁 para que le llegue a más gente del labo 🙌',
  '¡Mira tu DM! 📩 Te lo acabo de mandar. Si te ha servido, compártelo con 🔁 🙌',   # several wordings, so they don't look like spam
  'Te lo he enviado por privado 📩 ¿Me ayudas compartiendo el vídeo con 🔁? ¡Gracias! 🙌',
  '¡Enviado a tu DM! 🧪 Y si conoces a alguien del labo que lo necesite, compártelo con 🔁',
  '¡Ya lo tienes en mensajes! 📩 Si te gusta, dale a 🔁 para que llegue a más gente 🙌']
espera = [cid for cid, e in st['comentarios'].items() if e == 'pedido']
if AVISO_PUBLICO and espera and quedan() > 0:
    try: YA = {c['id'] for c in json.load(open('comentarios.json')) if any('bio' in (x.get('quien') or '') and 'andante' in (x.get('quien') or '') for x in c.get('respuestas') or [])}
    except Exception: YA = set()
    for cid in espera:
        if cid in YA:
            if not PRUEBA: st['comentarios'][cid] = 'pedido + respondido a mano'   # never answer the same comment twice
            continue
        r = escribe(f'{cid}/replies', {'message': PUBLICOS[int(cid) % len(PUBLICOS)]}, f'aviso público {cid}')
        if r is None or PARADO[0]: break
        if not PRUEBA: st['comentarios'][cid] = 'pedido + aviso público' if 'error' not in r else 'pedido (aviso público falló)'

# always one line in the run log, even when there is nothing to do
npend = sum(1 for p in st['personas'].values() if not p.get('enviado'))
print(f"DM resumen{' (prueba)' if PRUEBA else ''}: envíos hoy {N['hoy']}/{TOPE_DIA} (esta vuelta {N['vuelta']}/{TOPE_VUELTA}) · "
      f"pedidos nuevos {nuevos} · sin recurso aún {npend} · LISTO por DM en plazo {len(cands)} · LISTO fuera de plazo (24 h) {fuera} · "
      f"respondidos a mano {a_mano} · avisos públicos en espera {len(espera)} · envío tras LISTO {'sí' if ENVIO_AUTO else 'APAGADO'}"
      + (f' · {PARADO[0]}' if PARADO[0] else ''))
if not PRUEBA:
    st['envios'][HOY] = N['hoy']
    st['envios'] = dict(sorted(st['envios'].items())[-14:])
    json.dump(st, open('dm.json', 'w'), ensure_ascii=False, indent=1)
