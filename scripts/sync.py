"""setup: login no Garmin (1x, no seu computador). update: usado pelo GitHub Actions."""
import sys, os, re, math, json, base64, getpass, secrets
from datetime import date, datetime, timedelta, timezone
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from garminconnect import Garmin

ITER, DATA, TOK, START = 600000, 'docs/data.enc.json', 'data/tokens.enc.json', '2026-01-01'

def key(pw, salt, it=ITER): return PBKDF2HMAC(hashes.SHA256(), 32, salt, it).derive(pw.encode())
def b(x): return base64.b64encode(x).decode()

def save(path, obj, pw):
    salt, iv = os.urandom(16), os.urandom(12)
    ct = AESGCM(key(pw, salt, ITER)).encrypt(iv, json.dumps(obj, ensure_ascii=False).encode(), None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump({'i': ITER, 's': b(salt), 'n': b(iv), 'c': b(ct)}, open(path, 'w'))

def load(path, pw):
    d = json.load(open(path)); a = lambda k: base64.b64decode(d[k])
    return json.loads(AESGCM(key(pw, a('s'), d.get('i', ITER))).decrypt(a('n'), a('c'), None))

def dia(g, d):
    out = {}
    try:
        x = g.get_sleep_data(d)['dailySleepDTO']
        if x.get('sleepTimeSeconds'):
            out['sono'] = {'t': x['sleepTimeSeconds'], 'deep': x.get('deepSleepSeconds'), 'rem': x.get('remSleepSeconds'),
                           'light': x.get('lightSleepSeconds'), 'score': ((x.get('sleepScores') or {}).get('overall') or {}).get('value')}
    except Exception as e: print('sono', d, e)
    try:
        h = g.get_hydration_data(d) or {}
        out['agua'] = {'ml': round(h.get('valueInML') or 0), 'meta': round(h.get('goalInML') or 0)}
    except Exception as e: print('água', d, e)
    return out

def conserta(x):
    """Desfaz texto com acentos quebrados (UTF-8 lido como Windows-1252)."""
    if isinstance(x, str):
        try: return x.encode('cp1252').decode('utf-8')
        except (UnicodeEncodeError, UnicodeDecodeError): return x
    if isinstance(x, list): return [conserta(i) for i in x]
    if isinstance(x, dict): return {k: conserta(v) for k, v in x.items()}
    return x

def rota_privada(pts, corte=200):
    """Tira os primeiros e últimos 200 m e devolve metros relativos ao centro (sem coordenadas reais)."""
    if len(pts) < 10: return []
    def d(a, b):
        p1, p2 = math.radians(a[0]), math.radians(b[0])
        return 6371000 * math.hypot(math.radians(b[1] - a[1]) * math.cos((p1 + p2) / 2), p2 - p1)
    acc = [0.0]
    for i in range(1, len(pts)): acc.append(acc[-1] + d(pts[i - 1], pts[i]))
    tot = acc[-1]
    if tot < 4 * corte: return []
    keep = [p for p, x in zip(pts, acc) if corte <= x <= tot - corte]
    if len(keep) < 5: return []
    la = sum(p[0] for p in keep) / len(keep); lo = sum(p[1] for p in keep) / len(keep); k = math.cos(math.radians(la))
    return [[round((p[1] - lo) * 111320 * k), round((p[0] - la) * 111320)] for p in keep]

def detalhes(g, aid, fora=False, tem_z=False):
    out = {}
    if not tem_z:
        try:
            z = g.get_activity_hr_in_timezones(aid)
            z = z if isinstance(z, list) else (z.get('hrTimeInZones') or [])
            out['z'] = [round(x.get('secsInZone') or 0) for x in sorted(z, key=lambda x: x.get('zoneNumber', 0))][:5]
        except Exception as e: print('zonas', aid, e)
        try:
            out['sp'] = [[round(l.get('distance') or 0), round(l.get('duration') or 0), l.get('averageHR')]
                         for l in (g.get_activity_splits(aid).get('lapDTOs') or [])]
        except Exception as e: print('parciais', aid, e)
    if fora:
        try:
            dd = g.get_activity_details(aid, maxchart=1, maxpoly=150)
            pts = [(q['lat'], q['lon']) for q in ((dd.get('geoPolylineDTO') or {}).get('polyline') or []) if q.get('lat') is not None and q.get('lon') is not None]
            out['r'] = rota_privada(pts)
        except Exception as e: print('rota', aid, e)
    return out

def fetch(g, prev=None):
    acts = [{'id': a['activityId'], 'd': a['startTimeLocal'][:16], 'nome': a.get('activityName'),
             'tipo': (a.get('activityType') or {}).get('typeKey'), 'km': round((a.get('distance') or 0) / 1000, 2),
             's': round(a.get('duration') or 0), 'fc': a.get('averageHR'), 'fcmax': a.get('maxHR'), 'vo2': a.get('vO2MaxValue')}
            for a in g.get_activities_by_date(START, date.today().isoformat())]
    antigo = {a['id']: a for a in (prev or {}).get('atividades', [])}
    limite = (date.today() - timedelta(days=45)).isoformat(); n = 0
    for a in acts:
        for k in ('z', 'sp', 'r'):
            if k in antigo.get(a['id'], {}): a[k] = antigo[a['id']][k]
        t = a['tipo'] or ''
        fora = bool(re.search(r'running|cycl|bik|ride|walk|hik', t)) and not re.search(r'treadmill|indoor|virtual', t)
        if ('z' not in a or (fora and 'r' not in a)) and a['d'][:10] >= limite and n < 8:
            n += 1; a.update(detalhes(g, a['id'], fora, 'z' in a))
    out = {'atualizado': datetime.now(timezone.utc).isoformat(), 'atividades': acts}
    try: out['previsoes'] = g.get_race_predictions()
    except Exception as e: print('sem previsões:', e)
    bem = dict((prev or {}).get('bem') or {})
    for i in range(2 if bem else 14):
        d = (date.today() - timedelta(days=i)).isoformat(); r = dia(g, d)
        if r: bem[d] = r
    out['bem'] = {k: bem[k] for k in sorted(bem)[-60:]}
    return out

if __name__ == '__main__':
    if sys.argv[1] == 'setup':
        pw = getpass.getpass('Crie a senha do site (mínimo 16 caracteres; use 5 palavras aleatórias): ')
        assert len(pw) >= 16, 'senha curta demais'
        tk = secrets.token_urlsafe(32)
        g = Garmin(input('E-mail do Garmin: '), getpass.getpass('Senha do Garmin: '), prompt_mfa=lambda: input('Código MFA: '))
        g.login(); plano = json.load(open('plan.seed.json', encoding='utf-8')); prev = None
    else:
        pw = os.environ['SYNC_PASSPHRASE']; tk = os.environ['TOKENS_KEY']
        prev = load(DATA, pw); plano = conserta(prev['plano'])
        g = Garmin(); g.login(tokenstore=load(TOK, tk)['t'])
    save(DATA, {**fetch(g, prev), 'plano': plano}, pw)
    save(TOK, {'t': g.client.dumps()}, tk)
    print('ok:', DATA, TOK)
    if sys.argv[1] == 'setup':
        print('\nGUARDE esta chave como o segredo TOKENS_KEY no GitHub (não envie print desta tela a ninguém):\n' + tk)
