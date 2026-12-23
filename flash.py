#!/usr/bin/python3 -B
"""Provision RFuck ESP32 nodes, one USB board at a time."""
import fcntl
import getpass
import hashlib
import http.client
import ipaddress
import json
import os
import platform
import re
import shutil
import ssl
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

import hub

ROOT = Path(__file__).resolve().parent
CACHE = Path.home()/'.cache/rfuck'
INDEX = 'https://espressif.github.io/arduino-esp32/package_esp32_index.json'
CLI = CACHE/'arduino-cli'
TOOLS = CACHE/'data/packages/esp32/tools/esptool_py/5.3.1'
RELEASES = {
    'aarch64': ('ARM64', '99d1399218d0ff6979356c922a90758829537ca69835dc0cd85244cf6bb985c6'),
    'x86_64': ('64bit', 'dfc19ec8da960ac5ab8b527a8964ce1ba9252b29bf025971c496efc3294f24c4')
}
BOARDS = {
    'C5': ('C5', 'esp32c5', 'ESP32-C5'),
    'C6': ('C6', 'esp32c6', 'ESP32-C6'),
    'WROOM': ('WROOM', 'esp32', 'original ESP32-WROOM-32'),
    'S3': ('S3_ePaper', 'esp32s3', 'Waveshare ESP32-S3-ePaper-1.54 only')
}
USB = {'303a:1001','303a:0002','303a:4001','10c4:ea60','10c4:ea70',
       '1a86:7523','1a86:55d4','1a86:55d3','1a86:55d5','0403:6001'}


def yes(question):
    return input(question+' [y/N] ').strip().lower() in ('y','yes')


class Hub:
    def __init__(self, host, port=7443):
        self.host, self.port = host, port
        self.pin = self.cookie = None

    def request(self, route, payload=None):
        # The hub has a self-signed certificate. Pin the verified DER hash
        # on every connection before sending any HTTP request or cookie.
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        conn = http.client.HTTPSConnection(self.host, self.port, timeout=6, context=ctx)
        try:
            conn.connect()
            digest = hashlib.sha256(conn.sock.getpeercert(binary_form=True)).digest().hex(':').upper()
            if self.pin is None:
                print('Pi SHA-256 fingerprint\n'+digest)
                if not yes('Does this match the fingerprint printed by the Pi installer?'):
                    raise RuntimeError('Fingerprint not verified. Stopping.')
                self.pin = digest
                # The server may have timed out while the user compared fingerprints.
                conn.close()
                return self.request(route,payload)
            if self.pin != digest:
                raise RuntimeError('Pi certificate changed. Stopping.')
            headers = {'Content-Type':'application/json','X-RFuck':'1'}
            if self.cookie:
                headers['Cookie'] = self.cookie
            body = json.dumps(payload) if payload is not None else None
            conn.request('POST' if body else 'GET','/api/'+route,body,headers)
            res = conn.getresponse()
            result = json.loads(res.read())
            if res.status != 200:
                raise RuntimeError(result.get('error','Hub rejected request'))
            if route == 'login':
                self.cookie = res.getheader('Set-Cookie').split(';')[0]
            return result
        finally:
            conn.close()

    def login(self):
        if self.request('setup')['setup']:
            code = getpass.getpass('First-run code printed on Pi: ').strip()
            password = getpass.getpass('New RFuck password (12–256 characters): ')
            if password != getpass.getpass('Repeat new password: '):
                raise ValueError('Passwords differ.')
            self.request('login',dict(username='1234',password='1234',code=code,new=password))
        else:
            self.request('login',dict(username='1234',password=getpass.getpass('RFuck password: ')))


def prepare():
    if platform.machine() not in RELEASES:
        raise RuntimeError('USB setup requires 64-bit ARM or x86 Linux.')
    os.environ.update(ARDUINO_DIRECTORIES_DATA=str(CACHE/'data'),
                      ARDUINO_DIRECTORIES_USER=str(CACHE/'book'),
                      ARDUINO_DIRECTORIES_DOWNLOADS=str(CACHE/'downloads'),
                      ARDUINO_BOARD_MANAGER_ADDITIONAL_URLS=INDEX)
    if (CACHE/'ready-1.6.1-4.0.0').exists() and CLI.exists() and (TOOLS/'esptool').exists():
        return
    print('Installing Arduino CLI and ESP32 tools into', CACHE,flush=True)
    target, expected = RELEASES[platform.machine()]
    url = f'https://downloads.arduino.cc/arduino-cli/arduino-cli_1.6.1_Linux_{target}.tar.gz'
    with tempfile.TemporaryDirectory(dir=CACHE) as d:
        archive = Path(d)/'cli.tar.gz'
        sp.run(['curl','-fsSL','--retry','3','--proto','=https','--proto-redir','=https',
                '-o',archive,url],check=True)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
            raise RuntimeError('Arduino CLI checksum mismatch')
        sp.run(['tar','-xzf',archive,'-C',d,'arduino-cli'],check=True)
        (Path(d)/'arduino-cli').replace(CLI)
    sp.run([CLI,'core','update-index'],check=True)
    sp.run([CLI,'core','install','esp32:esp32@4.0.0'],check=True)
    sp.run([CLI,'lib','install','GxEPD2@1.6.9'],check=True)
    if not (TOOLS/'esptool').is_file():
        raise RuntimeError('Missing esptool in '+str(TOOLS))
    (CACHE/'ready-1.6.1-4.0.0').touch()


def ports():
    found = {}
    for tty in Path('/sys/class/tty').iterdir():
        if not re.fullmatch(r'tty(?:USB|ACM)\d+',tty.name):
            continue
        dev = Path('/dev')/tty.name
        if not dev.is_char_device():
            continue
        for parent in tty.resolve().parents:
            try:
                pair = ':'.join((parent/k).read_text().strip().lower() for k in ('idVendor','idProduct'))
            except OSError:
                continue
            if pair in USB:
                found[str(dev)] = (pair,parent.name)
            break
    return found


def identify(output):
    plain = re.sub(r'\x1b\[[0-9;]*m','',output)
    chip = re.search(r'(?:Chip type:\s*|Chip is |Connected to )(ESP32[\w-]*)',plain,re.I)
    addr = re.search(r'\bMAC:\s*((?:[0-9a-f]{2}:){5,7}[0-9a-f]{2})\b',plain,re.I)
    if not chip or not addr:
        raise ValueError('Cannot identify chip and MAC. Check BOOT/RESET and USB data cable.')
    name = chip[1].upper()
    kind = {'ESP32-C5':'C5','ESP32-C6':'C6','ESP32-S3':'S3'}.get(name)
    if re.fullmatch(r'ESP32(?:-(?:D0WD|D2WD|U4WDH|PICO)[A-Z0-9-]*)?',name):
        kind = 'WROOM'
    if not kind:
        raise ValueError('Unsupported chip '+name)
    return kind,addr[1].lower()


def probe(port):
    if not os.access(port,os.R_OK|os.W_OK):
        print('Requesting temporary serial access to',port)
        sp.run(['sudo','setfacl','-m',f'u:{os.getuid()}:rw',port],check=True)
    r = sp.run([TOOLS/'esptool','--port',port,'read-mac'],stdout=sp.PIPE,
               stderr=sp.STDOUT,text=True,errors='replace',timeout=30)
    if r.returncode:
        raise RuntimeError('Probe failed. Close Serial Monitor. Hold BOOT, tap RESET and retry.')
    return identify(r.stdout)


def settings(ssid,password,host,pair):
    values = dict(WIFI_NAME=ssid,WIFI_PASSWORD=password,HUB_IP=host,
                  NODE_ID=pair['id'],NODE_KEY=pair['key'])
    lines = ['#pragma once']
    for name,value in values.items():
        escaped = ''.join('\\%03o'%b for b in value.encode())
        lines.append(f'const char {name}[] = "{escaped}";')
    return '\n'.join(lines)+'\n#define PAPER_ROTATION 0\n'


def check_port(port,original):
    if ports() != {port:original}:
        raise RuntimeError('USB selection changed. Connect only the selected board.')


def build_upload(port, original, identity, config):
    folder,board,_ = BOARDS[identity[0]]
    src = ROOT/'arduino'/('RFuck_'+folder)
    with tempfile.TemporaryDirectory(prefix='build-',dir=CACHE) as d:
        work = Path(d)
        sketch = work/src.name
        sketch.mkdir()
        for f in src.iterdir():
            if f.suffix in ('.h','.ino') and f.name!='settings.h':
                shutil.copyfile(f,sketch/f.name)
        (sketch/'settings.h').write_text(config)
        env = dict(os.environ,TMPDIR=d,ARDUINO_BUILD_CACHE_PATH=str(work/'cache'))
        opts = ['-b','esp32:esp32:'+board,'--build-path',work/'build',sketch]
        print('Compiling',board,'… Leave this board connected.',flush=True)
        result = sp.run([CLI,'compile','-j','2',*opts],env=env,stdout=sp.PIPE,stderr=sp.STDOUT)
        if result.returncode:
            # Do not echo diagnostics that might include the generated header.
            errors = [line for line in result.stdout.decode(errors='replace').splitlines()
                      if 'error:' in line and 'settings.h' not in line and '\\0' not in line]
            raise RuntimeError('Compilation failed. '+(' '.join(errors[:2])[:350] or 'Check disk space and Arduino tools.'))
        check_port(port,original)
        if probe(port) != identity:
            raise RuntimeError('Board identity changed during compilation. Upload cancelled.')
        time.sleep(2)
        check_port(port,original)
        if not os.access(port,os.R_OK|os.W_OK):
            sp.run(['sudo','setfacl','-m',f'u:{os.getuid()}:rw',port],check=True)
        sp.run([CLI,'upload','--port',port,*opts],env=env,check=True)


def provision(api,port,original,identity,wifi):
    kind,addr = identity
    name = kind+'-'+addr.replace(':','')[-6:]
    pair = api.request('add',dict(kind=kind,name=name,x=.5,y=.5,unplaced=True))
    try:
        build_upload(port,original,identity,settings(*wifi,api.host,pair))
    except BaseException:
        try:
            api.request('remove',dict(id=pair['id']))
        except Exception:
            print('Remove the incomplete pairing for',name,'from the dashboard.')
        raise
    print(name,'uploaded. Waiting for the Pi to receive a signed reading…',flush=True)
    for _ in range(25):
        time.sleep(1)
        for n in api.request('state')['nodes']:
            if n['id']==pair['id'] and n['online']:
                print(name,'online,',n['rssi'],'dBm. Set its position in Node settings.')
                return
    print('Upload finished but the Pi has no reading yet. Tap RESET, check Wi-Fi and UDP 7433.')
    print('Pairing kept. Remove it in Node settings before reflashing.')


def session(api,wifi):
    seen = set()
    print('Connect one ESP32 with a USB data cable. Ctrl+C ends the session.')
    print('Unplug other serial adapters first. A probe resets the attached board.')
    print('Adding a node clears room calibration. Back up any firmware you want to keep.')
    previous = None
    while True:
        candidates = ports()
        if len(candidates)!=1:
            if len(candidates)!=previous:
                print('Waiting for one supported USB serial port…' if not candidates else
                      'Multiple serial ports detected. Leave only one plugged in.',flush=True)
                previous = len(candidates)
            time.sleep(.6)
            continue
        port,original = next(iter(candidates.items()))
        previous = None
        time.sleep(1)
        try:
            check_port(port,original)
            print('Probing',port,original[0],flush=True)
            identity = probe(port)
            kind,addr = identity
            print('Detected',kind if kind!='WROOM' else 'ESP32',addr)
            if identity in seen:
                print('Already flashed this session. Skipping.')
            elif yes('Confirm '+BOARDS[kind][2]+' and replace its firmware?'):
                provision(api,port,original,identity,wifi)
                seen.add(identity)
        except (ValueError,RuntimeError,sp.SubprocessError,OSError,http.client.HTTPException) as e:
            print('Board stopped:',e)
        print('Unplug the board, then plug in the next one. Ctrl+C to finish.',flush=True)
        while port in ports():
            time.sleep(.4)


def main():
    if os.geteuid()==0 or not sys.stdin.isatty():
        sys.exit('Run rfuck-flash as your normal user in a terminal.')
    os.umask(0o077)
    CACHE.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (CACHE/'lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prepare()
        own = next(hub.addresses(),'') if 'Raspberry Pi' in hub.MODEL else ''
        host = input('Pi LAN IPv4'+(' ['+own+']' if own else '')+': ').strip() or own
        if not hub.lan(host) or ipaddress.IPv4Address(host).is_loopback:
            raise ValueError('Enter the Pi LAN IPv4 address.')
        api = Hub(host)
        api.login()
        try:
            ssid = input('Wi-Fi name (2.4 GHz): ')
            password = getpass.getpass('Wi-Fi password: ')
            if not 1<=len(ssid.encode())<=32 or len(password.encode())>64:
                raise ValueError('Check Wi-Fi name and password lengths.')
            session(api,(ssid,password))
        finally:
            try:
                api.request('logout',{})
            except Exception:
                print('Could not sign out. The session expires automatically.')


if __name__=='__main__':
    try:
        main()
    except (KeyboardInterrupt,EOFError):
        print('\nSession closed.')
    except (RuntimeError,ValueError,OSError,sp.SubprocessError,http.client.HTTPException) as e:
        sys.exit('RFuck: '+str(e))
