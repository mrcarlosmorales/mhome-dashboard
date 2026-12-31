"""Govee leak detectors through Govee's official alert channel. It only listens.

Govee sends an alert when a detector gets wet or dries. It doesn't share what a detector shows
right now, its battery, or whether it's offline, so each one shows only its last report.
"""
import hashlib, json, re, secrets, socket, ssl, struct, threading, time
import certifi
import govee

HOST, PORT = "mqtt.openapi.govee.com", 8883
MODELS = ("H5054","H5055","H5058","H5059")
EVENT = "devices.capabilities.event"
MOST, LARGEST = 40, 262144

class Closed(Exception): pass

def says(sku, capability):
    """True for wet, False for dry, None when an alert is about something else."""
    if not isinstance(capability,dict) or capability.get("type")!=EVENT: return None
    rows = capability.get("state")
    for row in rows if isinstance(rows,list) else [rows]:
        if not isinstance(row,dict): continue
        word = re.sub("[^a-z]","",str(row.get("name") or "").lower())
        if word in ("leaked","unleaked"): return word=="leaked"
        # Govee's presence sensors use the same kind of alert, so the number counts only for a leak detector.
        if sku in MODELS and capability.get("instance")=="bodyAppearedEvent" and row.get("value") in (1,2): return row["value"]==1
    return None

def detects(device):
    """Whether a device in Govee's list is a leak detector."""
    if not device.get("device"): return False
    if device.get("sku") in MODELS: return True
    return any("LEAKED"==o.get("name") for c in device.get("capabilities") or [] for o in (c.get("eventState") or {}).get("options") or [] if isinstance(o,dict))

def packet(kind, body):
    size, length = len(body), b""
    while True:
        size, digit = size//128, size%128
        length += bytes([digit|(128 if size else 0)])
        if not size: return bytes([kind])+length+body

def words(value):
    value = value.encode()
    return struct.pack("!H",len(value))+value

class Channel:
    """Just enough MQTT to sign in, follow one topic and read what arrives."""
    def __init__(self, link):
        self.link, self.data = link, b""

    def open(self, key):
        name = "mhome"+secrets.token_hex(6)
        self.link.sendall(packet(0x10,words("MQTT")+bytes([4,0xC2])+struct.pack("!H",60)+words(name)+words(key)+words(key)))
        kind, body = self.next()
        if kind>>4!=2 or len(body)!=2: raise Closed("no answer")
        if body[1]: raise PermissionError(body[1])
        self.link.sendall(packet(0x82,struct.pack("!H",1)+words("GA/"+key)+b"\x01"))
        kind, body = self.next()
        if kind>>4!=9 or body[-1:]==b"\x80": raise PermissionError("topic")

    def fill(self, count):
        while len(self.data)<count:
            part = self.link.recv(65536)
            if not part: raise Closed("ended")
            self.data += part

    def next(self):
        """The next whole packet. A timeout leaves a half-received one in place for next time."""
        size, place = 0, 1
        while True:
            self.fill(place+1)
            digit = self.data[place]
            size += (digit&127)<<(7*(place-1))
            place += 1
            if digit<128: break
            if place>4: raise Closed("length")
        if size>LARGEST: raise Closed("too large")
        self.fill(place+size)
        kind, body, self.data = self.data[0], self.data[place:place+size], self.data[place+size:]
        return kind, body

    def ping(self): self.link.sendall(b"\xc0\x00")

    def message(self, kind, body):
        """The text of an alert, after telling Govee it arrived."""
        at = 2+struct.unpack("!H",body[:2])[0]
        if kind&6:
            self.link.sendall(packet(0x40,body[at:at+2]))
            at += 2
        return body[at:]

def reach():
    raw = socket.create_connection((HOST,PORT),timeout=15)
    try: link = ssl.create_default_context(cafile=certifi.where()).wrap_socket(raw,server_hostname=HOST)
    except Exception:
        raw.close()
        raise
    link.settimeout(30)
    return link

class Leaks:
    def __init__(self, key, load, save, changed=lambda:None, reach=reach):
        # load and save keep each detector's last report, so a restart doesn't lose a leak.
        self.key, self.load, self.save, self.changed, self.reach = key, load, save, changed, reach
        self.lock, self.saving, self.wake = threading.RLock(), threading.Lock(), threading.Event()
        self.rows, self.loaded, self.unsaved = {}, False, False
        self.running, self.live, self.link, self.turn, self.listed = False, False, None, 0, 0

    def start(self):
        with self.lock:
            if self.running: return
            self.running = True
        threading.Thread(target=self.run,daemon=True).start()

    def restart(self):
        """Use a new key right away."""
        with self.lock: self.turn, self.live, self.listed, link = self.turn+1, False, 0, self.link
        if link:
            # Wakes the thread that is waiting on it.
            try: link.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        self.wake.set()

    def forget(self):
        with self.lock: self.rows, self.loaded, self.unsaved = {}, True, True
        self.restart()
        self.store()
        self.changed()

    def run(self):
        wait = 5
        while True:
            turn, began = self.turn, time.monotonic()
            try:
                key = self.key()
                with self.lock:
                    if not key:
                        self.running = False
                        return
                self.listen(key,turn)
            except Exception as error: print("Leak alerts",type(error).__name__,flush=True)
            finally:
                with self.lock: self.live, self.link = False, None
            wait = 5 if turn!=self.turn or time.monotonic()-began>120 else min(wait*2,300)
            self.wake.wait(wait)
            self.wake.clear()

    def listen(self, key, turn):
        self.remember()
        self.look(key,turn)
        link = self.reach()
        try:
            channel = Channel(link)
            channel.open(key)
            with self.lock:
                if turn!=self.turn: return
                self.link, self.live = link, True
            print("Leak alerts listening",flush=True)
            asked, checked = False, time.monotonic()
            while turn==self.turn:
                try: kind, body = channel.next()
                except socket.timeout: kind, body = 0, b""
                # Govee hangs up unless it hears from us, even while alerts are coming in.
                if not kind or time.monotonic()-checked>=30:
                    # Two quiet waits in a row without an answer means the line is dead.
                    if not kind and asked: raise Closed("silent")
                    channel.ping()
                    checked = time.monotonic()
                    self.remember()
                    self.store()
                    self.look(key,turn)
                asked = not kind
                if kind>>4!=3: continue
                try: note = json.loads(channel.message(kind,body))
                except (ValueError,struct.error): continue
                self.hear(note,turn,bool(kind&1))
        finally: link.close()

    def look(self, key, turn):
        """Read the names of the detectors once an hour. Govee leaves some of them out, and those are added when they report."""
        if time.monotonic()<self.listed: return
        self.listed = time.monotonic()+3600
        try: found = [d for d in govee.ask(key,"user/devices").get("data") or [] if detects(d)]
        except Exception as error:
            self.listed = time.monotonic()+600
            return print("Leak detector list",getattr(error,"code",type(error).__name__),flush=True)
        print("Leak detectors listed",len(found),flush=True)
        with self.lock:
            if turn!=self.turn: return
            new = False
            for d in found: new = self.note(str(d["device"]),d.get("deviceName")) or new
        if new: self.settle()

    def note(self, device, name, **report):
        """Add or update one detector. Returns whether anything changed."""
        row = self.rows.get(device)
        if row is None and len(self.rows)>=MOST: return False
        fresh = dict(row or {"name":"Leak detector","wet":None,"at":None},**report)
        if govee.text(name): fresh["name"] = govee.text(name)
        self.rows[device] = fresh
        return fresh!=row

    def hear(self, note, turn=None, kept=False):
        if not isinstance(note,dict) or not note.get("device"): return
        sku, device = str(note.get("sku") or ""), str(note["device"])[:80]
        for capability in note.get("capabilities") or []:
            wet = says(sku,capability)
            if wet is None: continue
            with self.lock:
                if turn is not None and turn!=self.turn: return
                before = self.rows.get(device) or {}
                # A copy the channel had stored doesn't say when it happened.
                if kept and before.get("wet") is not None: continue
                if not self.note(device,note.get("deviceName"),wet=wet,at=None if kept else int(time.time())): continue
            print("Leak alert","wet" if wet else "dry",flush=True)
            self.settle()

    def settle(self):
        with self.lock: self.unsaved = True
        self.changed()
        self.store()

    def remember(self):
        if self.loaded: return
        try: saved = self.load()
        except Exception as error: return print("Leak memory",type(error).__name__,flush=True)
        with self.lock:
            if self.loaded: return
            # Anything heard while the database was away is newer.
            self.rows = {**(saved if isinstance(saved,dict) else {}),**{k:v for k,v in self.rows.items() if v["wet"] is not None}}
            self.loaded = True
        self.changed()

    def store(self):
        with self.saving:
            with self.lock:
                # Never write over reports that couldn't be read yet.
                if not self.unsaved or not self.loaded: return
                rows, self.unsaved = dict(self.rows), False
            try: self.save(rows)
            except Exception as error:
                self.unsaved = True
                print("Leak memory",type(error).__name__,flush=True)

    def list(self):
        with self.lock:
            rows = [dict(id=hashlib.sha256(d.encode()).hexdigest()[:12],name=r["name"],wet=r["wet"],at=r["at"]) for d,r in self.rows.items()]
        return sorted(rows,key=lambda r:(r["wet"] is not True,r["name"].lower()))

    def dry(self, ident, at):
        """Someone checked and it's dry. Doesn't clear a newer alert they haven't seen. Returns why not, or None."""
        with self.lock:
            row = next((r for d,r in self.rows.items() if hashlib.sha256(d.encode()).hexdigest()[:12]==ident),None)
            if not row or row["wet"] and row["at"]!=at: return "changed"
            if not row["wet"]: return None
            row = next(d for d in self.rows if hashlib.sha256(d.encode()).hexdigest()[:12]==ident)
            self.rows[row] = dict(self.rows[row],wet=False,at=int(time.time()))
        self.settle()
        return None
