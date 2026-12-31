"""LG's own alert line, so a finished load shows within seconds.

LG sends a message when an appliance changes. MHome only uses it as a nudge to read that appliance again,
so what it shows always comes from the same place. Signing up for alerts is the only thing sent to LG here;
nothing in this file or in thinq.py can control an appliance.
"""
import base64, json, os, re, socket, ssl, struct, tempfile, threading, time
import certifi
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
import leaks, thinq

SERVICE = "SVC202"
ALREADY = "1207"
MOST_READS = 90

class NotAllowed(Exception): pass

class Channel(leaks.Channel):
    def open(self, client, topic):
        self.link.sendall(leaks.packet(0x10,leaks.words("MQTT")+bytes([4,0x02])+struct.pack("!H",60)+leaks.words(client)))
        kind, body = self.next()
        if kind>>4!=2 or len(body)!=2: raise leaks.Closed("no answer")
        if body[1]: raise leaks.Closed("refused %d"%body[1])
        self.link.sendall(leaks.packet(0x82,struct.pack("!H",1)+leaks.words(topic)+b"\x01"))
        kind, body = self.next()
        if kind>>4!=9 or body[-1:]==b"\x80": raise leaks.Closed("topic")

def certificate_request():
    key = rsa.generate_private_key(public_exponent=65537,key_size=2048)
    ask = x509.CertificateSigningRequestBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"lg_thinq")])).sign(key,hashes.SHA512())
    secret = key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
    return secret, base64.b64encode(ask.public_bytes(serialization.Encoding.DER)).decode()

def reach(host, port, secret, certificate):
    context = ssl.create_default_context(cafile=certifi.where())
    # Python reads a certificate only from a file, so this one exists for a moment and only this program can open it.
    handle, path = tempfile.mkstemp()
    try:
        with os.fdopen(handle,"wb") as file: file.write(secret+certificate.encode())
        context.load_cert_chain(path)
    finally: os.unlink(path)
    if port==443: context.set_alpn_protocols(["x-amzn-mqtt-ca"])
    raw = socket.create_connection((host,port),timeout=15)
    try: link = context.wrap_socket(raw,server_hostname=host)
    except Exception:
        raw.close()
        raise
    link.settimeout(30)
    return link

class Live:
    def __init__(self, lg, refresh, reach=reach):
        self.lg, self.refresh, self.reach = lg, refresh, reach
        self.lock, self.wake, self.news = threading.Lock(), threading.Event(), threading.Event()
        self.running, self.state, self.link, self.turn, self.heard = False, "", None, 0, float("-inf")
        self.waiting, self.reads = set(), []

    def start(self):
        with self.lock:
            if self.running: return
            self.running = True
        for job in (self.run,self.follow): threading.Thread(target=job,daemon=True).start()

    def restart(self):
        """Use a new token right away, or stop using an old one."""
        with self.lock: self.turn, self.state, self.heard, link = self.turn+1, "", float("-inf"), self.link
        if link:
            try: link.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        self.wake.set()

    def run(self):
        wait = 5
        while True:
            turn, began, state = self.turn, time.monotonic(), ""
            try:
                saved = self.lg.vault.token("lg")
                if saved: self.listen(saved,turn)
                wait = 300
            except NotAllowed:
                # The token was made without permission for alerts. Only a new token changes that.
                print("LG alerts not allowed by the token",flush=True)
                state, wait = "permission", 21600
            except Exception as error:
                print("LG alerts",getattr(error,"code",None) or type(error).__name__,flush=True)
                wait = 5 if time.monotonic()-began>120 else min(max(wait,5)*2,900)
            with self.lock:
                self.link = None
                if turn==self.turn: self.state = state
            if turn==self.turn: self.wake.wait(wait)
            else: wait = 5
            self.wake.clear()

    def sign_up(self, saved):
        """Ask LG to send this home's changes. Returns how many appliances it agreed to."""
        agreed, refused = 0, 0
        for ident,_,_ in self.lg.devices or self.lg.list(saved):
            for path,body in (("event",{"expire":{"unit":"HOUR","timer":4464}}),("push",None)):
                try: self.lg.sign_up(saved,path+"/"+ident+"/subscribe",body)
                except thinq.Problem as problem:
                    if problem.code!=ALREADY:
                        print("LG alerts",path,problem.code,flush=True)
                        refused += thinq.REASONS.get(problem.code)=="permission"
                        continue
                agreed += 1
        if not agreed and refused: raise NotAllowed()
        if not agreed: raise ValueError("none")
        return agreed

    def listen(self, saved, turn):
        route = str((self.lg.get(saved,"route") or {}).get("mqttServer") or "")
        found = re.fullmatch(r"(?:mqtts://)?([A-Za-z0-9.-]{4,200})(?::(443|8883))?/?",route)
        if not found: raise ValueError("route")
        try:
            self.lg.sign_up(saved,"client",{"type":"MQTT","service-code":SERVICE,"device-type":"607","allowExist":True})
            secret, ask = certificate_request()
            given = (self.lg.sign_up(saved,"client/certificate",{"service-code":SERVICE,"csr":ask}) or {}).get("result") or {}
        except thinq.Problem as problem:
            if thinq.REASONS.get(problem.code)=="permission": raise NotAllowed()
            raise
        self.sign_up(saved)
        link = self.reach(found[1],int(found[2] or 8883),secret,given["certificatePem"])
        try:
            channel = Channel(link)
            channel.open(saved["client"],given["subscriptions"][0])
            with self.lock:
                if turn!=self.turn: return
                self.link, self.state = link, "on"
            print("LG alerts listening",flush=True)
            # Anything that changed while the line was down.
            self.note(*[d[0] for d in self.lg.devices or []])
            asked, checked, renew = False, time.monotonic(), time.monotonic()+86400
            while turn==self.turn:
                try: kind, body = channel.next()
                except socket.timeout: kind, body = 0, b""
                if not kind or time.monotonic()-checked>=30:
                    if not kind and asked: raise leaks.Closed("silent")
                    channel.ping()
                    checked = time.monotonic()
                asked = not kind
                if time.monotonic()>renew:
                    renew = time.monotonic()+86400
                    self.sign_up(saved)
                if kind>>4!=3: continue
                try: note = json.loads(channel.message(kind,body))
                except (ValueError,struct.error): continue
                if isinstance(note,dict): self.hear(str(note.get("deviceId") or ""))
        finally: link.close()

    def hear(self, ident):
        # The account can hold appliances MHome doesn't show.
        if ident not in {d[0] for d in self.lg.devices or []}: return
        self.heard = time.monotonic()
        self.note(ident)

    def note(self, *idents):
        with self.lock: self.waiting.update(idents)
        self.news.set()

    def follow(self):
        while True:
            self.news.wait()
            # Changes arrive in bursts, so give each burst one reading.
            time.sleep(1)
            self.news.clear()
            with self.lock: idents, self.waiting = self.waiting, set()
            for pause in (0,12):
                # LG can send the alert before its own record changes, so look once more shortly after.
                time.sleep(pause)
                now = time.monotonic()
                self.reads = [t for t in self.reads if now-t<3600]
                # LG limits how often it can be asked. Past this, the regular checks carry on alone.
                if len(self.reads)>=MOST_READS: break
                self.reads.append(now)
                self.lg.mark(idents)
                self.refresh()
            print("LG alert used",flush=True)
