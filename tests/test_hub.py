import json, os, socket, ssl, subprocess, sys, tempfile, time, unittest, http.client
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import hub,node

def freeport(kind):
    with socket.socket(type=kind) as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]

class RFTests(unittest.TestCase):
    def test_detect(self):
        with patch.object(Path,'read_text',return_value='Raspberry Pi 5 Model B Rev 1.0\0'):
            self.assertTrue(node.machine().startswith('Raspberry Pi 5'))
        with patch.object(Path,'read_text',return_value=''), patch.object(socket,'gethostname',return_value='omabook'):
            self.assertEqual(node.machine(),'Omabook')

    def test_signal(self):
        with patch.object(hub,'state',{'profiles':{'idle':{'a':0.1,'b':0.1},'0':{'a':3,'b':0.2},'1':{'b':3,'a':0.2}}}):
            with patch.object(hub,'features',return_value={'a':3,'b':.14}):
                self.assertEqual(hub.classify(8)[1],'0')
            for invalid in [{},{'a':3},{'a':.2,'b':.3},{'a':3,'b':3}]:
                with patch.object(hub,'features',return_value=invalid):
                    self.assertIsNone(hub.classify(8)[1])

    def test_live(self):
        tcp=freeport(socket.SOCK_STREAM)
        udp=freeport(socket.SOCK_DGRAM)
        with tempfile.TemporaryDirectory() as tmp:
            env=dict(os.environ,RF_HOME=tmp,RF_PORT=str(tcp),RF_BIND='127.0.0.1',RF_UDP=str(udp))
            proc=subprocess.Popen([sys.executable,'-B',str(ROOT/'hub.py')],env=env)
            try:
                for _ in range(120):
                    try:
                        with socket.create_connection(('127.0.0.1',tcp),.2):break
                    except OSError:time.sleep(.05)
                self.assertIsNone(proc.poll())
                setup=json.loads((Path(tmp)/'hub.json').read_text())['setup']
                cookie=''
                def req(path,d=None,expected=200,origin=None):
                    nonlocal cookie
                    ctx=ssl.create_default_context(cafile=str(Path(tmp)/'cert.pem'))
                    c=http.client.HTTPSConnection('127.0.0.1',tcp,context=ctx,timeout=4)
                    hdr={'Cookie':cookie,'X-RFuck':'1','Content-Type':'application/json'}
                    if origin:hdr['Origin']=origin
                    c.request('POST' if d is not None else 'GET','/api/'+path,None if d is None else json.dumps(d),hdr)
                    res=c.getresponse()
                    self.assertEqual(res.status,expected)
                    if res.getheader('Set-Cookie'):cookie=res.getheader('Set-Cookie').split(';')[0]
                    out=json.loads(res.read())
                    c.close()
                    return out
                req('state',expected=401)
                user=dict(username='1234',password='1234',new='strong-test-pass')
                req('login',user,401)
                req('login',dict(user,code=setup))
                self.assertFalse(req('setup')['setup'])
                req('add',{},403,'https://different.invalid')
                pair=req('add',dict(kind='C5',name='Test',x=.5,y=.7))
                self.assertNotIn('key',req('state')['nodes'][0])
                with socket.socket(type=socket.SOCK_DGRAM) as s:
                    s.connect(('127.0.0.1',udp));s.settimeout(.35)
                    self.assertTrue(node.send(s,pair['id'],pair['key'],-52))
                    n=req('state')['nodes'][0]
                    self.assertTrue(n['online']);self.assertEqual(n['rssi'],-52)
                    self.assertIsNone(req('state?ago=60')['nodes'][0]['rssi'])
                    time.sleep(.5)
                    s.send(('Q '+pair['id']).encode())
                    challenge=s.recv(48).decode()
                    m=pair['id']+' '+challenge+' -55 6 123 76'
                    msg=(m+' '+node.mac(pair['key'],m)).encode()
                    s.send(msg)
                    self.assertEqual(s.recv(96).decode(),node.mac(pair['key'],'ok '+challenge))
                    self.assertEqual(req('state')['nodes'][0]['csi'],123)
                    s.send(msg)
                    with self.assertRaises(socket.timeout):s.recv(96)
                    with self.assertRaises(socket.timeout):node.send(s,pair['id'],'0'*64,-24)
                    req('remove',dict(id=pair['id']))
                    self.assertFalse(req('state')['nodes'])
                    with self.assertRaises(socket.timeout):node.send(s,pair['id'],pair['key'],-35)
                req('plan',dict(w=3,h=4,rooms=[dict(name='Room',x=0,y=0,w=6,h=4)]),400)
                req('logout',{})
                req('state',expected=401)
                req('login',user,401)
                req('login',dict(username='1234',password=user['new']))
            finally:
                proc.terminate();proc.wait(timeout=5)

if __name__=='__main__':unittest.main()
