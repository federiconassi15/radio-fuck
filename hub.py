#!/usr/bin/env python3
"""RFuck • local dashboard, per-station authentication and bounded telemetry."""
import collections, hashlib, hmac, http.cookies, http.server, ipaddress, json, math, os, re, secrets
import socket, ssl, statistics, subprocess, sys, threading, time, urllib.parse
from pathlib import Path
from node import DATA, PORT, mac, machine

WEB=Path(__file__).resolve().parent/'web'
HOST=os.getenv('RF_BIND','0.0.0.0')
HTTPS=int(os.getenv("RF_PORT","7443"))
STATE=DATA/'hub.json'
lock=threading.RLock()
pending={}
sessions={}
attempts={}
history=collections.defaultdict(lambda: collections.deque(maxlen=1500))
state={}
MODEL=machine()
capture=None
notice=''
def now():return time.monotonic()
def lan(ip):
    a=ipaddress.ip_address(ip)
    return a.is_loopback or any(a in ipaddress.ip_network(c) for c in ('10.0.0.0/8','192.168.0.0/16','172.16.0.0/12'))
def save():
    temp=DATA/'hub.new'
    temp.write_text(json.dumps(state,allow_nan=False))
    temp.replace(STATE)
def credential(password,salt=None):
    salt=salt or secrets.token_hex(16)
    return [salt,hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=32768,r=8,p=2,maxmem=67108864).hex()]
def addresses():
    try:
        devices=json.loads(subprocess.check_output(['ip','-j','-4','addr','show','scope','global'],text=True,timeout=3,stderr=subprocess.DEVNULL))
        for dev in devices:
            if dev['ifname'].startswith(('docker','veth','br-')):continue
            for addr in dev['addr_info']:
                if lan(addr['local']):yield addr['local']
    except (OSError,ValueError,KeyError,subprocess.SubprocessError):return

def local_names():
    alternatives=['DNS:rfuck.local','DNS:localhost','IP:127.0.0.1']
    alternatives.extend('IP:'+ip for ip in addresses())
    return ','.join(alternatives)

def init():
    global state
    os.umask(0o077)
    DATA.mkdir(mode=0o700,parents=True,exist_ok=True)
    if not STATE.exists():
        state=dict(password=credential("1234"),setup=secrets.token_hex(5),nodes={},plan=dict(w=12,h=9,rooms=[]),devices=[],profiles={})
        save()
    else:state=json.loads(STATE.read_text())
    if not (DATA/'cert.pem').exists() or not (DATA/'key.pem').exists():
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-sha256','-nodes','-days','730',
          '-keyout',str(DATA/'key.pem'),'-out',str(DATA/'cert.pem'),'-subj','/CN=rfuck.local',
          '-addext','subjectAltName='+local_names()],check=True,stderr=subprocess.DEVNULL)
def banner():
    print('RFuck /',MODEL)
    ips=list(addresses())
    for ip in ips or ['<Pi-LAN-IP>']:print('Dashboard on https://'+ip+':'+str(HTTPS))
    print('Verify the local certificate before sign-in.')
    subprocess.run(['openssl','x509','-noout','-fingerprint','-sha256','-in',str(DATA/'cert.pem')])
    if state['setup']:print('First login  1234 / 1234    Setup code  '+state['setup'])
def handle_packet(text,addr):
    if not lan(addr[0]):return
    with lock:
        ts=now()
        if text.startswith('Q '):
            id=text[2:]
            if id not in state['nodes']:return
            for key,entry in list(pending.items()):
                if ts-entry[0]>3:pending.pop(key)
            if len(pending)>256:return
            nonce=secrets.token_hex(12)
            pending[nonce]=(ts,id,addr)
            return nonce
        fields=text.split(' ')
        if len(fields)!=7:return
        id,nonce,rss,ch,csi,limit,signature=fields
        if id not in state['nodes'] or nonce not in pending:return
        issued,who,peer=pending[nonce]
        if who!=id or peer!=addr or ts-issued>3:return
        key=state['nodes'][id]['key']
        if not hmac.compare_digest(signature,mac(key,text.rsplit(' ',1)[0])):return
        del pending[nonce]
        r,c,v,p=map(int,(rss,ch,csi,limit))
        if not (-120<=r<=0 and 0<=c<=233 and -1<=v<=10000 and -1<=p<=100):return
        if not history[id] or ts-history[id][-1][0]>=.4:
            history[id].append((ts,r or None,c,v,p))
        return mac(key,"ok "+nonce)
def udp_loop(sock):
    while True:
        try:
            raw,addr=sock.recvfrom(512)
            response=handle_packet(raw.decode('ascii'),addr)
            if response:sock.sendto(response.encode(),addr)
        except (ValueError,OSError):continue

def features(at,seconds):
    # Compare windows of RSSI dispersion and optional CSI change on the same link.
    f={}
    for id,q in history.items():
        rows=[s for s in q if at-seconds<=s[0]<=at and s[1] is not None]
        if len(rows)<max(4,int(seconds*.55)) or rows[-1][0]<at-3:continue
        vals=[s[1] for s in rows]
        f[id]=round(statistics.pstdev(vals),3)
        v=[s[3] for s in rows if s[3]>=0]
        if len(v)>=len(rows)*.6:f[id+'/csi']=round(statistics.median(v)/100,3)
    return f
def classify(at):
    base=state['profiles'].get('idle',{})
    current=features(at,8)
    if not base:return 'Needs quiet baseline',None
    if not base.keys()<=current.keys():return 'Waiting for links',None
    def vec(f):
        return [max(0,(f[k]-base[k])/max(.8,base[k])) for k in base]
    x=vec(current)
    if max(x,default=0)<1.25:return 'Near baseline',None
    if len([k for k in base if '/' not in k])<2:return 'Signal change',None
    ranks=[]
    for room,profile in state['profiles'].items():
        if room=='idle' or not base.keys()<=profile.keys():continue
        y=vec(profile)
        if max(y,default=0)<1.25:continue
        ranks.append((math.dist(x,y)/max(1,math.hypot(*y)),room))
    ranks.sort()
    if len(ranks)<2 or ranks[0][0]>.65 or ranks[1][0]-ranks[0][0]<.25:return 'Change · zone unclear',None
    return 'Possible activity',ranks[0][1]
def finish():
    global capture,notice
    if not capture or capture[1]>now():return
    name,end=capture
    featureset=features(end,20)
    capture=None
    if not featureset or (name!='idle' and not state['profiles']['idle'].keys()<=featureset.keys()):
        notice='Not enough samples. Check links and try again.'
        return
    if name=='idle':state['profiles'].clear()
    state['profiles'][name]=featureset
    save()
    notice='Saved quiet baseline' if name=='idle' else 'Saved zone sample'
def snapshot(offset):
    finish()
    ts=now()-offset
    nodes=[]
    for id,n in state['nodes'].items():
        rows=[s for s in history[id] if s[0]<=ts]
        last=rows[-1] if rows else None
        age=int(ts-last[0]) if last else None
        online=age is not None and age<6
        series=[None]*61
        for t,r,*_ in rows:
            if ts-t<=60:series[60-int(ts-t)]=r
        nodes.append({k:v for k,v in n.items() if k!='key'}|dict(id=id,age=age,online=online,
            rssi=last[1] if online else None,channel=last[2] if online else 0,csi=last[3] if online else -1,
            limit=last[4] if online else -1,series=series))
    status,zone=classify(ts)
    return dict(model=MODEL,nodes=nodes,devices=state['devices'],plan=state['plan'],status=status,zone=zone,
        profiles=list(state['profiles']),notice=notice,remaining=max(0,math.ceil(capture[1]-now())) if capture else 0,
        at=int(time.time())-offset,offset=offset)

def label(x):
    if not isinstance(x,str) or not re.fullmatch(r'[\w .()+/-]{1,32}',x.strip()):raise ValueError()
    return x.strip()
def num(x,lo,hi):
    if type(x) not in (int,float) or not lo<=x<=hi:raise ValueError()
    return round(x,2)
def change(route,d):
    global capture,notice
    if route=='calibrate':
        mode=d['id']
        if capture:raise ValueError("Sampling already in progress")
        if mode!='idle' and ('idle' not in state['profiles'] or mode not in [r['id'] for r in state['plan']['rooms']]):raise ValueError('Record a quiet baseline first')
        if not features(now(),8):raise ValueError('Wait for at least 8 seconds of Wi-Fi data')
        capture=(mode,now()+23)
        notice='Settling for 3 seconds, then recording 20 seconds'
        return {}
    if route=='devices':
        if not isinstance(d['items'],list) or len(d['items'])>128:raise ValueError()
        state['devices']=[label(x) for x in d['items']]
        save()
        return {}
    if capture:raise ValueError('Wait for the current sample to finish')
    result={}
    if route=='add':
        if len(state['nodes'])>=32:raise ValueError('32 node limit')
        id=secrets.token_hex(6)
        key=secrets.token_hex(32)
        kind=d['kind']
        if kind not in ['Linux','C5','C6','S3','WROOM']:raise ValueError()
        state['nodes'][id]=dict(name=label(d['name']),kind=kind,key=key,unplaced=d.get('unplaced') is True,x=num(d['x'],0,1),y=num(d['y'],0,1))
        result=dict(id=id,key=key)
    elif route=='remove':
        id=d['id']
        del state['nodes'][id]
        history.pop(id,None)
    elif route=='place':
        n=state['nodes'][d['id']]
        n.update(unplaced=False,name=label(d['name']),x=num(d['x'],0,1),y=num(d['y'],0,1))
    elif route=='plan':
        w=num(d['w'],1,100)
        h=num(d['h'],1,100)
        if not isinstance(d['rooms'],list) or len(d['rooms'])>24:raise ValueError()
        rooms=[]
        for i,r in enumerate(d['rooms']):
            x,y=num(r['x'],0,w),num(r['y'],0,h)
            rooms.append(dict(id=str(i),name=label(r['name']),x=x,y=y,w=num(r['w'],.1,w-x+1e-6),h=num(r['h'],.1,h-y+1e-6)))
        state['plan']=dict(w=w,h=h,rooms=rooms)
    else:raise ValueError()
    state['profiles'].clear()
    notice=''
    save()
    return result

class Web(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,obj,code=200,cookie=None,mime='application/json'):
        data=json.dumps(obj).encode() if mime=='application/json' else obj
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header('X-Content-Type-Options','nosniff')
        if cookie is not None:self.send_header('Set-Cookie','__Host-rf='+cookie+'; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age='+('28800' if cookie else '0'))
        self.end_headers()
        self.wfile.write(data)
    def session(self):
        cookies=http.cookies.SimpleCookie(self.headers.get('Cookie',''))
        token=cookies['__Host-rf'].value if '__Host-rf' in cookies else ''
        return token if sessions.get(token,0)>now() else None
    def do_GET(self):
        url=urllib.parse.urlsplit(self.path)
        if url.path in ('/','/style.css','/app.js'):
            name,mime={'/':('index.html','text/html; charset=utf-8'),'/style.css':('style.css','text/css'),'/app.js':('app.js','application/javascript')}[url.path]
            return self.reply((WEB/name).read_bytes(),mime=mime)
        if url.path=='/api/setup':return self.reply({'setup':bool(state['setup'])})
        if url.path!='/api/state':return self.reply({},404)
        if not self.session():return self.reply({'error':'Sign in again'},401)
        try:offset=int(urllib.parse.parse_qs(url.query).get('ago',['0'])[0])
        except ValueError:return self.reply({},400)
        with lock:result=snapshot(max(0,min(600,offset)))
        self.reply(result)
    def do_POST(self):
        if self.headers.get('Content-Type')!='application/json' or self.headers.get('X-RFuck')!='1' or self.headers.get('Origin','https://'+self.headers.get('Host',''))!='https://'+self.headers.get('Host',''):
            return self.reply({},403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=24000:raise ValueError()
            d=json.loads(self.rfile.read(size))
            if type(d)!=dict:raise ValueError()
            if self.path=='/api/login':return self.login(d)
            token=self.session()
            if not token:return self.reply({'error':'Sign in again'},401)
            if self.path=='/api/logout':
                sessions.pop(token,None)
                return self.reply({},cookie='')
            if not self.path.startswith('/api/'):return self.reply({},404)
            with lock:result=change(self.path[5:],d)
            self.reply(result)
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError) as e:
            self.reply({'error':str(e) if type(e)==ValueError and str(e) in ['Wait for at least 8 seconds of Wi-Fi data','Wait for the current sample to finish','Record a quiet baseline first','Sampling already in progress','32 node limit'] else 'Check names and coordinates. Rooms must fit inside the floor.'},400)
    def login(self,d):
        if not all(isinstance(d.get(k,''),str) for k in ('username','password','code','new')):
            return self.reply({'error':'Invalid sign-in fields.'},400)
        ip=self.client_address[0]
        with lock:
            attempts[ip]=[s for s in attempts.get(ip,[]) if s>now()-60]
            if len(attempts[ip])>=6:return self.reply({'error':'Too many attempts. Wait one minute.'},429)
            attempts[ip].append(now())
            salt,digest=state['password']
            if not hmac.compare_digest(credential(d['password'],salt)[1],digest) or d['username']!='1234' or (state['setup'] and not hmac.compare_digest(d.get('code',''),state['setup'])):
                return self.reply({'error':'Check your credentials and setup code.'},401)
            if state['setup']:
                if not isinstance(d.get('new'),str) or not 12<=len(d.get('new',''))<=256:return self.reply({'error':'Choose a password of 12–256 characters.'},400)
                state.update(password=credential(d['new']),setup='')
                save()
            for k,v in list(sessions.items()):
                if v<=now():sessions.pop(k)
            token=secrets.token_hex(32)
            sessions[token]=now()+28800
            attempts.pop(ip,None)
        self.reply({},cookie=token)

class Server(http.server.ThreadingHTTPServer):
    def handle_error(self,request,address):
        if isinstance(sys.exc_info()[1],(ssl.SSLError,ConnectionError,TimeoutError)):return
        super().handle_error(request,address)
    def verify_request(self,request,address):return lan(address[0])
    def get_request(self):
        sock,peer=super().get_request()
        sock.settimeout(6)
        return context.wrap_socket(sock,server_side=True,do_handshake_on_connect=False),peer

if __name__=='__main__':
    init()
    if '--init' in sys.argv:banner();sys.exit()
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(DATA/'cert.pem',DATA/'key.pem')
    udp=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    udp.bind((HOST,PORT))
    server=Server((HOST,HTTPS),Web)
    threading.Thread(target=udp_loop,args=(udp,),daemon=True).start()
    server.serve_forever()
