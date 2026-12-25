from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import socket, time, json, re, threading
from pathlib import Path

page=Path(__file__).with_name('index.html')
rooms={}
lock=threading.Lock()
RATE=60
HISTORY=RATE*15

def player(d):
    uid=d['id']
    mode=d['mode']
    if not re.fullmatch('[a-z0-9]{5,20}',uid) or mode not in ('team','pvp'):
        raise ValueError
    def number(name,lo,hi):
        return round(max(lo,min(hi,float(d.get(name,0)))),4)
    return dict(id=uid,mode=mode,name=str(d['name'])[:14],skin=int(d['skin'])%643,
                x=number('x',-18,18),y=number('y',0,5),target=number('target',-10.8,10.8),
                m=max(0,int(d['m'])),coins=max(0,int(d['coins'])),done=bool(d['done']),
                flying=bool(d.get('flying')),gate=max(0,int(d.get('gate',0))))

def sync(key,p,cursor,leave,now):
    # A room publishes one immutable sequence of paired steering inputs.
    for code,r in list(rooms.items()):
        for uid,v in list(r['players'].items()):
            if now-v['seen']>12 and not v['done']:
                del r['players'][uid]
        if not r['players'] or now-r['updated']>45:
            del rooms[code]
    uid=p['id']
    if leave and key not in rooms:return {}
    room=rooms.setdefault(key,dict(players={},mode=p['mode'],start=None,updated=now,
                                   history=[],last=-1,barrier=None))
    a=room['players']
    if leave:
        if uid in a:
            # Retain a finished score until the other browser has read it.
            if p['done'] and room['start'] is not None:
                a[uid]=dict(p,seen=now,left=True)
            else:
                del a[uid]
            if all(q.get('left') for q in a.values()):del rooms[key]
        return {}
    if room['mode']!=p['mode']:
        return dict(error='Elige el mismo modo que tu compañero o cambia el código.')
    if uid not in a and room['start'] is not None:
        return dict(error='Sala ocupada. Elige otro código.')
    if room['start'] is not None and len(a)<2:
        return dict(error='El otro jugador se desconectó.')
    if uid in a and a[uid].get('left'):return dict(error='Sala cerrada.')
    if room['start'] is None:
        a[uid]=dict(p,seen=now)
        if len(a)==2:
            room['start']=now+3.5
            room['order']=sorted(a)
    room['updated']=now
    if room['start'] is None:return dict(t=None,peer=None)
    ids=room['order']
    seat=ids.index(uid)
    race_time=now-room['start']
    last=max(-1,int(race_time*RATE) if race_time>=0 else -1)
    if last-cursor>=HISTORY or cursor<room['last']-len(room['history'])+1:
        return dict(error='La conexión se interrumpió demasiado tiempo. Crea otra sala.')
    if last>room['last']:
        inputs=[a[i]['target'] for i in ids]
        count=min(HISTORY,last-room['last'])
        room['history'].extend([inputs]*count)
        del room['history'][:-HISTORY]
        room['last']=last
    a[uid]=dict(p,seen=now)
    peer=a[ids[1-seat]]
    # In PvP the racers can reach a checkpoint at different times. Both
    # receive the same future start frame and the two starting positions.
    gate=p['gate'] or peer['gate']
    if room['mode']=='pvp' and gate and all(q['done'] or q['gate']==gate for q in a.values()):
        if not room['barrier'] or room['barrier']['mark']<gate:
            room['barrier']=dict(mark=gate,go=last+18,x=[a[i]['x'] for i in ids],
                                 pair=not any(v['done'] for v in a.values()))
    start=last-len(room['history'])+1
    return dict(t=race_time,peer=peer,seat=seat,offset=cursor,
                frames=room['history'][cursor-start:],barrier=room['barrier'])

class Game(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,data,mime):
        self.send_response(200)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        path=self.path.partition('?')[0]
        if path in ('/','/index.html'):
            return self.reply(page.read_bytes(),'text/html; charset=utf-8')
        assets={'/manifest.webmanifest':'application/manifest+json','/sw.js':'text/javascript'}
        for size in ('48','180','192','512','seguro'):
            assets['/iconos/miel-'+size+'.png']='image/png'
        if path not in assets:return self.send_error(404)
        self.reply((page.parent/path[1:]).read_bytes(),assets[path])
    def do_POST(self):
        if self.path!='/race' or self.headers.get('Content-Type')!='application/json':
            return self.send_error(400)
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<=2048:raise ValueError
            d=json.loads(self.rfile.read(size))
            key=d['room']
            if not re.fullmatch('[A-Z0-9]{4,8}',key):raise ValueError
            p=player(d)
            cursor=max(0,int(d.get('cursor',0)))
        except (ValueError,KeyError,TypeError,OverflowError):
            return self.send_error(400)
        with lock:
            out=sync(key,p,cursor,d.get('leave'),time.monotonic())
        self.reply(json.dumps(out).encode(),'application/json')

print('Abre en ambos dispositivos la dirección wifi del equipo, puerto 8000:')
try:
    addresses=set(socket.gethostbyname_ex(socket.gethostname())[2])
except OSError:
    addresses=set()
try:
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.connect(('192.0.2.1',80))
        addresses.add(sock.getsockname()[0])
except OSError:
    pass
for ip in sorted(addresses):
    if not ip.startswith('127.'):print('http://'+ip+':8000/')
print('En este equipo también funciona http://localhost:8000/')
ThreadingHTTPServer(('0.0.0.0',8000),Game).serve_forever()
