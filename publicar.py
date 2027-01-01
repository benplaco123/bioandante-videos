#!/usr/bin/env python3
"""Se ejecuta en GitHub cada 15 min. Publica lo de cola.json cuya hora ya ha llegado.

Cada entrada: {"nombre", "hora": "2026-11-17T20:45:00+01:00", "video": "<archivo en la release 'cola'>",
  "texto", "portada_ms" (opcional), "prueba": false, "facebook": true, "youtube": false, "titulo" (para YouTube),
  "comentario" (opcional): primer comentario, con las fuentes, que se pone en cada red nada más publicar}
Los vídeos esperan como archivos de la release 'cola'; tras publicarse se borran.
Las claves vienen de los secretos del repositorio y nunca se imprimen.
"""
import os, sys, json, time, subprocess, datetime, urllib.request, urllib.parse

REPO = os.environ['GITHUB_REPOSITORY']
API = 'https://graph.facebook.com/v23.0/'
IGT, IGID = os.environ['IG_TOKEN'], os.environ['IG_USER_ID']
PT, PID = os.environ.get('PAGE_TOKEN', ''), os.environ.get('PAGE_ID', '')

def call(path, data=None, tok=IGT):
    url = API + path; body = None
    if data is not None: body = urllib.parse.urlencode(dict(data, access_token=tok)).encode()
    else: url += ('&' if '?' in url else '?') + 'access_token=' + tok
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=120).read())
    except urllib.error.HTTPError as e: raise RuntimeError(path.split('?')[0] + ': ' + e.read().decode()[:300])

NOTAS = {}   # what happened with each cover, saved in hecho.json
IDS = {}     # id of what has just been published on each network, for the first comment

def primer_comentario(k, e):
    """First comment (sources and credits). If it fails, the video stays published and is NOT retried: only noted."""
    t = (e.get('comentario') or '').strip()
    if not t or k not in IDS: return
    err = ''
    for i in range(4):   # a reel just published may take a moment to accept comments
        if i: time.sleep(20)
        try:
            if k == 'youtube':
                vid, a = IDS[k]
                urllib.request.urlopen(urllib.request.Request('https://www.googleapis.com/youtube/v3/commentThreads?part=snippet', method='POST',
                    data=json.dumps({'snippet': {'videoId': vid, 'topLevelComment': {'snippet': {'textOriginal': t}}}}).encode(),
                    headers={'Authorization': 'Bearer ' + a, 'Content-Type': 'application/json'}), timeout=60).read()
            else: call(f'{IDS[k]}/comments', {'message': t}, tok=IGT if k == 'instagram' else PT)
            NOTAS[k + '_comentario'] = 'ok'; print(k, 'comentario OK'); return
        except urllib.error.HTTPError as x: err = f'{x.code} {x.read()[:200]!r}'
        except TimeoutError as x: err = 'sin respuesta: puede que esté puesto'; break   # never risk posting it twice
        except Exception as x:
            err = str(x)[:200]
            if 'timed out' in err: break
    # not the word used for failed networks: programar.py and the clean-up look for that one
    NOTAS[k + '_comentario'] = 'no se pudo: ' + err; print(k, 'comentario: no se pudo', err)

def portada_de_instagram(e):
    """Facebook/YouTube catch-up of a reel that is already on Instagram: take the cover it has there (same caption)."""
    norm = lambda t: ' '.join((t or '').split())[:80]
    url = f'{IGID}/media?fields=caption,thumbnail_url&limit=100'
    for _ in range(5):
        r = call(url)
        for m in r.get('data', []):
            if m.get('thumbnail_url') and norm(m.get('caption')) == norm(e['texto']): return m['thumbnail_url']
        nxt = r.get('paging', {}).get('next')
        if not nxt: return None
        q = urllib.parse.urlsplit(nxt)
        url = q.path.split('/v23.0/', 1)[1] + '?' + urllib.parse.urlencode([(k, v) for k, v in urllib.parse.parse_qsl(q.query) if k != 'access_token'])
    return None

def fb_portada(vid):
    """The reel must be processed before Facebook takes a thumbnail: try for ~3 min, and keep the answer."""
    out = ''
    for _ in range(9):
        out = subprocess.run(['curl', '-s', '-X', 'POST', f"{API}{vid}/thumbnails", '-F', f'access_token={PT}', '-F', 'is_preferred=true', '-F', 'source=@p.jpg'], capture_output=True, text=True).stdout
        if '"success":true' in out.replace(' ', ''): return 'ok'
        time.sleep(20)
    return 'FALLO ' + out[:200]

def instagram(url, e):
    d = {'media_type': 'REELS', 'video_url': url, 'caption': e['texto'], 'share_to_feed': 'true'}
    if e.get('portada'): d['cover_url'] = f"https://github.com/{REPO}/releases/download/cola/{e['portada']}"
    elif e.get('portada_ms') is not None: d['thumb_offset'] = str(e['portada_ms'])
    if e.get('prueba'): d['trial_params'] = json.dumps({'graduation_strategy': 'MANUAL'})
    c = call(f'{IGID}/media', d)
    for _ in range(90):
        st = call(f"{c['id']}?fields=status_code,status")
        if st.get('status_code') == 'FINISHED': break
        if st.get('status_code') == 'ERROR': raise RuntimeError('Instagram: ' + str(st.get('status')))
        time.sleep(10)
    p = call(f'{IGID}/media_publish', {'creation_id': c['id']}); IDS['instagram'] = p['id']
    return call(f"{p['id']}?fields=permalink").get('permalink')

def carrusel(e):
    U = f"https://github.com/{REPO}/releases/download/cola/"
    # una lámina .mp4 va como vídeo (Instagram la procesa antes de juntarlas); las demás, como foto
    kids = [call(f'{IGID}/media', {'media_type': 'VIDEO', 'video_url': U + i, 'is_carousel_item': 'true'} if i.endswith('.mp4')
                 else {'image_url': U + i, 'is_carousel_item': 'true'})['id'] for i in e['imagenes']]
    for k in kids:
        for _ in range(60):
            st = call(f"{k}?fields=status_code,status")
            if st.get('status_code') == 'FINISHED': break
            if st.get('status_code') == 'ERROR': raise RuntimeError('Instagram (lámina): ' + str(st.get('status')))
            time.sleep(5)
    c = call(f'{IGID}/media', {'media_type': 'CAROUSEL', 'children': ','.join(kids), 'caption': e['texto']})
    for _ in range(30):
        if call(f"{c['id']}?fields=status_code").get('status_code') == 'FINISHED': break
        time.sleep(5)
    p = call(f'{IGID}/media_publish', {'creation_id': c['id']}); IDS['instagram'] = p['id']
    return call(f"{p['id']}?fields=permalink").get('permalink')

def carrusel_fb(e):
    U = f"https://github.com/{REPO}/releases/download/cola/"
    fija = lambda i: i[:-4] + '.jpg' if i.endswith('.mp4') else i   # Facebook no admite vídeo en un álbum: usa la lámina fija
    ids = [call(f'{PID}/photos', {'url': U + fija(i), 'published': 'false'}, tok=PT)['id'] for i in e['imagenes']]
    d = {'message': e['texto']}
    for n, i in enumerate(ids): d[f'attached_media[{n}]'] = json.dumps({'media_fbid': i})
    return 'https://www.facebook.com/' + call(f'{PID}/feed', d, tok=PT)['id']

def facebook(path, e):
    s = call(f'{PID}/video_reels', {'upload_phase': 'start'}, tok=PT)
    r = subprocess.run(['curl', '-s', '-X', 'POST', s['upload_url'], '-H', 'Authorization: OAuth ' + PT, '-H', 'offset: 0',
        '-H', f'file_size: {os.path.getsize(path)}', '--data-binary', '@' + path], capture_output=True, text=True)
    if '"success":true' not in r.stdout: raise RuntimeError('Facebook: ' + r.stdout[:200])
    call(f'{PID}/video_reels', {'upload_phase': 'finish', 'video_id': s['video_id'], 'video_state': 'PUBLISHED',
        'description': e['texto']}, tok=PT)
    IDS['facebook'] = s['video_id']
    if os.path.exists('p.jpg'): NOTAS['facebook_portada'] = fb_portada(s['video_id'])
    return 'https://www.facebook.com/reel/' + s['video_id']

def youtube(path, e):
    c = json.loads(os.environ['YT_CLIENT'])['installed']
    try: a = json.loads(urllib.request.urlopen(c['token_uri'], urllib.parse.urlencode(dict(refresh_token=os.environ['YT_REFRESH'].strip(),
        client_id=c['client_id'], client_secret=c['client_secret'], grant_type='refresh_token')).encode()).read())['access_token']
    except urllib.error.HTTPError as x: raise Exception(f"clave {x.code} {x.read()[:200]!r} cliente …{c['client_id'][-12:]}")
    meta = {'snippet': {'title': e.get('titulo', e['nombre'])[:100], 'description': e.get('texto_youtube', e['texto']).replace('<', '‹').replace('>', '›')[:4900], 'categoryId': str(e.get('categoria_youtube', '28')),
        **({'tags': e['etiquetas'][:30], 'defaultLanguage': 'es', 'defaultAudioLanguage': 'es'} if e.get('etiquetas') else {})},
        'status': {'privacyStatus': 'public', 'selfDeclaredMadeForKids': False}}
    r = urllib.request.Request('https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',
        data=json.dumps(meta).encode(), headers={'Authorization': 'Bearer ' + a, 'Content-Type': 'application/json',
        'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': str(os.path.getsize(path))})
    try: loc = urllib.request.urlopen(r).headers['Location']
    except urllib.error.HTTPError as x: raise Exception(f"subida {x.code} {x.read()[:300]!r}")
    out = subprocess.run(['curl', '-s', '-X', 'PUT', loc, '-H', 'Authorization: Bearer ' + a, '-H', 'Content-Type: video/mp4',
        '--data-binary', '@' + path], capture_output=True, text=True).stdout
    vid = json.loads(out)['id']; IDS['youtube'] = (vid, a)
    if os.path.exists('p.jpg'):
        t = subprocess.run(['curl', '-s', '-X', 'POST', f'https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}', '-H', 'Authorization: Bearer ' + a, '-H', 'Content-Type: image/jpeg', '--data-binary', '@p.jpg'], capture_output=True, text=True).stdout
        NOTAS['youtube_portada'] = 'ok' if '"items"' in t else 'FALLO ' + t[:200]
    return ('https://youtube.com/watch?v=' if e.get('tipo') == 'clase' else 'https://youtube.com/shorts/') + vid

def main():
    cola = json.load(open('cola.json'))
    now = datetime.datetime.now(datetime.timezone.utc)
    hecho = json.load(open('hecho.json')) if os.path.exists('hecho.json') else []
    toca = [e for e in cola if datetime.datetime.fromisoformat(e['hora']) <= now]
    if not toca: print('Nada que publicar'); return
    e = toca[0]  # una por pasada
    url = f"https://github.com/{REPO}/releases/download/cola/{e.get('video', '')}"   # los carruseles no llevan vídeo
    res = {'nombre': e['nombre'], 'hora_real': now.isoformat()}
    if e.get('tipo') == 'carrusel':
        for k, f in (('instagram', carrusel), ('facebook', carrusel_fb)):
            if not e.get(k, k == 'instagram' and e.get('tipo') != 'clase'): continue
            try: res[k] = f(e); print(k, 'OK', res[k])
            except Exception as x: res[k] = 'FALLO ' + str(x); print(k, 'FALLO', x)
        cola.remove(e); hecho.append(res)
        json.dump(cola, open('cola.json', 'w'), ensure_ascii=False, indent=1)
        json.dump(hecho, open('hecho.json', 'w'), ensure_ascii=False, indent=1)
        if 'FALLO' not in json.dumps(res):
            for a in {x for i in e['imagenes'] for x in (i, i[:-4] + '.jpg')}: subprocess.run(['gh', 'release', 'delete-asset', 'cola', a, '-y', '-R', REPO])
        return
    subprocess.run(['curl', '-sL', '-o', 'v.mp4', url], check=True)
    if e.get('portada'): subprocess.run(['curl', '-sL', '-o', 'p.jpg', f"https://github.com/{REPO}/releases/download/cola/{e['portada']}"])
    elif not e.get('instagram', e.get('tipo') != 'clase') and (e.get('facebook') or e.get('youtube')):
        try:
            u = portada_de_instagram(e)
            if u: subprocess.run(['curl', '-sL', '-o', 'p.jpg', u]); print('portada: la de Instagram')
        except Exception as x: print('sin portada de Instagram:', x)
    for k, f, arg in (('instagram', instagram, url), ('facebook', facebook, 'v.mp4'), ('youtube', youtube, 'v.mp4')):
        if not e.get(k, k == 'instagram' and e.get('tipo') != 'clase'): continue
        try: res[k] = f(arg, e); print(k, 'OK', res[k])
        except Exception as x: res[k] = 'FALLO ' + str(x); print(k, 'FALLO', x)
    for k in ('instagram', 'facebook', 'youtube'):
        if k in res and not res[k].startswith('FALLO'): primer_comentario(k, e)
    res.update(NOTAS); print('portadas', NOTAS)
    cola.remove(e); hecho.append(res)
    # a failed network is tried again 20 min later, up to 3 times, only on the networks that failed (Instagram's 2207076 is often transient)
    mal = [k for k in ('instagram', 'facebook', 'youtube') if str(res.get(k, '')).startswith('FALLO')]
    if mal and e.get('intentos', 0) < 3:
        r = dict(e, hora=(now + datetime.timedelta(minutes=20)).isoformat(timespec='seconds'), intentos=e.get('intentos', 0) + 1)
        for k in ('instagram', 'facebook', 'youtube'): r[k] = k in mal
        cola.append(r); print('reintento', r['intentos'], mal)
    json.dump(cola, open('cola.json', 'w'), ensure_ascii=False, indent=1)
    json.dump(hecho, open('hecho.json', 'w'), ensure_ascii=False, indent=1)
    if 'FALLO' not in json.dumps({k: v for k, v in res.items() if not k.endswith('_portada')}) and not any(x['video'] == e['video'] for x in cola):
        for a in (e['video'], e.get('portada')):
            if a: subprocess.run(['gh', 'release', 'delete-asset', 'cola', a, '-y', '-R', REPO])

if __name__ == '__main__': main()
