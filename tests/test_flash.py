import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import flash
from test_hub import freeport

PORT='/dev/ttyACM0'
USB=('303a:1001','1-2')
MAC='aa:bb:cc:dd:ee:ff'


class FlashTests(unittest.TestCase):
    def test_probe_formats(self):
        for model,expected in [('C5','C5'),('C6','C6'),('S3','S3'),('D0WD-V3','WROOM')]:
            s=f'Chip type:          ESP32-{model} (revision v0.2)\nMAC:                {MAC}'
            self.assertEqual(flash.identify(s),(expected,MAC))
        self.assertEqual(flash.identify('Connected to ESP32-C6 on /dev/ttyACM0:\nMAC: '+MAC+':ab:cd'),('C6',MAC+':ab:cd'))
        for chip in ('ESP32-C3','ESP32-C61','ESP8266','ESP32-H2'):
            with self.assertRaises(ValueError):
                flash.identify('Connected to '+chip+' on port\nMAC: '+MAC)

    def test_pipeline(self):
        for kind in flash.BOARDS:
            config=flash.settings('Tést"\\','secret-sample','192.168.1.3',dict(id='1'*12,key='a'*64))
            self.assertNotIn('secret-sample',config)
            self.assertIn(r'\124\303\251\163\164\042\134',config)
            calls=[]
            def run(args,**kw):
                self.assertEqual((args[-1]/'settings.h').read_text(),config)
                self.assertTrue((args[-1]/(args[-1].name+'.ino')).is_file())
                self.assertIn('esp32:esp32:'+flash.BOARDS[kind][1],args)
                self.assertNotIn('secret-sample',str(args)+str(kw['env'].get('TMPDIR')))
                calls.append(args)
                return subprocess.CompletedProcess(args,0)
            with tempfile.TemporaryDirectory() as d, patch.object(flash,'CACHE',Path(d)), \
                    patch.object(flash,'ports',return_value={PORT:USB}),patch.object(flash,'probe',return_value=(kind,MAC)), \
                    patch('time.sleep'), patch('os.access',return_value=True),patch('subprocess.run',side_effect=run):
                flash.build_upload(PORT,USB,(kind,MAC),config)
                self.assertEqual([x[1] for x in calls],['compile','upload'])
                self.assertFalse(list(Path(d).iterdir()))

    def test_swap(self):
        with tempfile.TemporaryDirectory() as d,patch.object(flash,'CACHE',Path(d)), \
                patch.object(flash,'ports',return_value={PORT:USB}),patch.object(flash,'probe',return_value=('C6','different')), \
                patch('subprocess.run',return_value=subprocess.CompletedProcess([],0)) as run:
            with self.assertRaisesRegex(RuntimeError,'identity changed'):
                flash.build_upload(PORT,USB,('C6',MAC),'dummy')
            self.assertEqual(run.call_count,1)
            self.assertFalse(list(Path(d).iterdir()))

    def test_multiple(self):
        with patch.object(flash,'ports',return_value={PORT:USB,'/dev/ttyUSB0':USB}):
            with self.assertRaises(RuntimeError):
                flash.check_port(PORT,USB)

    def test_loop(self):
        device={PORT:USB}
        with patch.object(flash,'ports',side_effect=[device,device,{},device,device,{},device,device,{},KeyboardInterrupt]), \
                patch.object(flash,'probe',side_effect=[('C5',MAC),('C5',MAC),('S3','second')]), \
                patch.object(flash,'yes',return_value=True),patch('time.sleep'),patch.object(flash,'provision') as provision:
            with self.assertRaises(KeyboardInterrupt):
                flash.session(Mock(),('ssid','pw'))
            self.assertEqual([c.args[3][0] for c in provision.call_args_list],['C5','S3'])

    def test_live_pairing(self):
        port=freeport(socket.SOCK_STREAM)
        with tempfile.TemporaryDirectory() as d:
            env=dict(os.environ,RF_HOME=d,RF_PORT=str(port),RF_UDP='0',RF_BIND='127.0.0.1')
            proc=subprocess.Popen([sys.executable,'-B',str(flash.ROOT/'hub.py')],env=env)
            try:
                for _ in range(120):
                    try:
                        with socket.create_connection(('127.0.0.1',port),.2):break
                    except OSError:time.sleep(.05)
                self.assertIsNone(proc.poll())
                api=flash.Hub('127.0.0.1',port)
                code=json.loads((Path(d)/'hub.json').read_text())['setup']
                with patch.object(flash,'yes',return_value=True),patch('getpass.getpass',side_effect=[code,'temporary-password','temporary-password']):
                    api.login()
                with patch.object(flash,'build_upload',side_effect=RuntimeError('test error')):
                    with self.assertRaisesRegex(RuntimeError,'test error'):
                        flash.provision(api,PORT,USB,('S3',MAC),('a','b'))
                self.assertEqual(api.request('state')['nodes'],[])
                node=api.request('add',dict(kind='C5',name='Test',unplaced=True,x=.5,y=.5))
                self.assertTrue(api.request('state')['nodes'][0]['unplaced'])
                api.request('place',dict(id=node['id'],name='Test',x=.3,y=.4))
                self.assertFalse(api.request('state')['nodes'][0]['unplaced'])
                api.request('logout',{})
                api.pin='wrong'
                with self.assertRaisesRegex(RuntimeError,'certificate changed'):
                    api.request('setup')
            finally:
                proc.terminate()
                proc.wait(timeout=5)
