"""Linux RFuck station. Reports only the current Wi-Fi link on this host."""
import getpass, hashlib, hmac, ipaddress, json, os, re, secrets, shutil, socket, subprocess, sys, time
from pathlib import Path
DATA = Path(os.environ.get("RF_HOME", Path.home()/".local/state/rfuck"))
PORT = int(os.getenv("RF_UDP","7433"))

def machine():
    def read(path):
        try: return Path(path).read_text().strip("\0\n ")
        except OSError: return ""
    m=read('/proc/device-tree/model') or read('/sys/firmware/devicetree/base/model')
    if 'Raspberry Pi' in m: return m
    if socket.gethostname().split('.')[0].lower()=='omabook' or 'EliteBook 640 14 inch G11' in read('/sys/class/dmi/id/product_name'): return 'Omabook'
    return 'Linux'

def link():
    interface=os.getenv("RF_INTERFACE","")
    try:
        for line in Path('/proc/net/wireless').read_text().splitlines()[2:]:
            name,values=line.split(':',1)
            name=name.strip()
            r=int(float(values.split()[2]))
            if (not interface or interface==name) and -120<=r<0: return name,r
    except (OSError,ValueError,IndexError): pass
    if shutil.which("iw"):
        for dev in Path("/sys/class/net").glob("*/wireless"):
            name=dev.parent.name
            if interface and name!=interface: continue
            try:
                line=subprocess.run(['iw','dev',name,'link'],capture_output=True,timeout=1,text=True).stdout
                match=re.search(r'signal:\s*(-\d+) dBm',line)
                if match:return name,int(match[1])
            except (OSError,subprocess.TimeoutExpired):pass
    return '',0

def pair():
    code=getpass.getpass("Paste the Linux pairing string from RFuck > Add node: ").strip()
    parts=code.split("/")
    if len(parts)!=3 or not re.fullmatch('[a-f0-9]{12}',parts[1]) or not re.fullmatch('[a-f0-9]{64}',parts[2]):
        sys.exit("Invalid pairing string.")
    if not ipaddress.IPv4Address(parts[0]).is_private:sys.exit("Use the Pi LAN address.")
    DATA.mkdir(mode=0o700,parents=True,exist_ok=True)
    (DATA/'node.json').write_text(json.dumps(parts))

def mac(key,s):
    return hmac.new(key.encode(),s.encode(),hashlib.sha256).hexdigest()

def send(s,node,key,rssi):
    s.send(('Q '+node).encode())
    challenge=s.recv(128).decode('ascii')
    if not re.fullmatch('[0-9a-f]{24}',challenge):return False
    msg=f'{node} {challenge} {rssi} 0 -1 -1'
    s.send((msg+' '+mac(key,msg)).encode())
    return hmac.compare_digest(s.recv(96),mac(key,"ok "+challenge).encode())

def run():
    host,node,key=json.loads((DATA/'node.json').read_text())
    old=None
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        s.settimeout(.75)
        s.connect((host,PORT))
        while True:
            name,r=link()
            try: ok=send(s,node,key,r)
            except (OSError,UnicodeError):ok=False
            state=(ok,name)
            if state!=old:
                print("Hub online" if ok else "Waiting for hub",name or "no Wi-Fi reading",flush=True)
                old=state
            time.sleep(1)

if __name__=="__main__":
    os.umask(0o077)
    if "--detect" in sys.argv: print(machine())
    elif "--pair" in sys.argv: pair()
    elif "--interface" in sys.argv: print(link()[0])
    else: run()
