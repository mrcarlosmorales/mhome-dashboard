"""Govee lights through Govee's official developer service. It reads them, turns them on or
off, and sets their color, white tone and brightness. Nothing else.

The owner asks for a key in the Govee Home app and pastes it into Settings.
"""
import re, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
import requests
from logins import Refused

API = "https://openapi.api.govee.com/router/api/v1/"
POWER = ("devices.capabilities.on_off","powerSwitch")
# What else can be set: a color as one number, a white tone in kelvin, and brightness in percent.
EXTRAS = {"color":("devices.capabilities.color_setting","colorRgb"),"kelvin":("devices.capabilities.color_setting","colorTemperatureK"),
          "bright":("devices.capabilities.range","brightness")}
WIDEST = {"color":(0,0xffffff),"kelvin":(1000,12000),"bright":(0,100)}
MOST = 10

class Problem(Exception):
    def __init__(self, code): self.code = code

def text(value, size=30):
    return " ".join(str(value or "").split())[:size]

def ask(key, path, payload=None):
    head = {"Govee-API-Key":key,"Content-Type":"application/json"}
    if payload is None: answer = requests.get(API+path,headers=head,timeout=10,allow_redirects=False)
    else: answer = requests.post(API+path,headers=head,timeout=10,allow_redirects=False,json={"requestId":str(uuid.uuid4()),"payload":payload})
    try: data = answer.json()
    except ValueError: data = {}
    code = data.get("code",answer.status_code) if isinstance(data,dict) else answer.status_code
    if answer.status_code!=200 or code!=200: raise Problem(answer.status_code if answer.status_code!=200 else code)
    return data

def limits(capabilities):
    """What this light lets you set, with the lowest and highest value Govee allows."""
    found = {}
    for c in capabilities:
        for name,kind in EXTRAS.items():
            if (c.get("type"),c.get("instance"))!=kind: continue
            span, (low,high) = (c.get("parameters") or {}).get("range") or {}, WIDEST[name]
            least, most = span.get("min"), span.get("max")
            if type(least) is int and type(most) is int and low<=least<most<=high: found[name] = [least,most]
    return found

def find(key):
    """Lights that can be turned on and off. Leaves out groups, which Govee lists as if they were devices."""
    lights, names = [], set()
    for d in ask(key,"user/devices").get("data") or []:
        can = [(c.get("type"),c.get("instance")) for c in d.get("capabilities") or []]
        if d.get("type")!="devices.types.light" or POWER not in can or not d.get("sku") or not d.get("device"): continue
        base = name = text(d.get("deviceName")) or "Govee light"
        n = 2
        # Each name has to be different, because the page says which light to switch by its name.
        while name in names: name, n = base[:26]+" "+str(n), n+1
        names.add(name)
        lights.append({"name":name,"at":{"sku":d["sku"],"device":d["device"]},"can":limits(d["capabilities"])})
    return lights[:MOST]

def look(key, at):
    """Whether it's on, and how it looks. On is None when the light is offline or Govee doesn't know."""
    found = {(c.get("type"),c.get("instance")):(c.get("state") or {}).get("value")
             for c in (ask(key,"device/state",at).get("payload") or {}).get("capabilities") or []}
    if found.get(("devices.capabilities.online","online")) is False: return None, {}
    value = found.get(POWER)
    shows = {}
    for name,kind in EXTRAS.items():
        number, (low,high) = found.get(kind), WIDEST[name]
        # Govee sends 0 for the color of a light showing white, and 0 kelvin for one showing a color.
        if type(number) is int and max(low,1)<=number<=high: shows[name] = number
    if "kelvin" in shows: shows.pop("color",None)
    return (bool(value) if value in (0,1) and value!="" else None), shows

class Govee:
    def __init__(self, vault, changed=lambda:None, load=lambda:None, save=lambda value:None):
        # load and save keep which light is on the roof of the house drawing. None means it isn't known yet.
        self.vault, self.changed, self.load, self.save, self.lock, self.top = vault, changed, load, save, threading.RLock(), None
        self.clear()

    def clear(self):
        with self.lock:
            self.lights, self.listed, self.states, self.looks, self.held, self.next, self.state = None, 0, {}, {}, {}, 0, "loading"
            self.switched, self.turn = [], getattr(self,"turn",0)+1

    def connect(self, key):
        key = key.strip()
        if not re.fullmatch(r"[A-Za-z0-9-]{20,100}",key): raise Refused("token")
        try: found = find(key)
        except Problem as problem:
            print("Govee login refused",problem.code,flush=True)
            if problem.code in (400,401,403): raise Refused("token")
            if problem.code==429: raise Refused("limit")
            raise ValueError("Unavailable")
        if not found: raise Refused("none")
        self.vault.save("govee",key,True)
        self.clear()
        return "ok"

    def forget(self):
        self.vault.forget("govee")
        self.clear()

    def list(self):
        with self.lock:
            return [{"name":l["name"],"on":self.states.get(l["name"]),"via":"govee","can":l["can"],"look":dict(self.looks.get(l["name"]) or {}),
                     "roof":bool(self.top) and l["at"]["device"]==self.top}
                    for l in self.lights or []]

    def roof(self, name):
        """Choose which light is drawn along the roof, or none with an empty name. Returns why it couldn't, or None."""
        with self.lock: light = next((l for l in self.lights or [] if l["name"]==name),None)
        if name!="" and not light: return "changed"
        top = light["at"]["device"] if light else ""
        self.save(top)
        with self.lock: self.top = top
        self.changed()
        return None

    def read(self):
        """Take a reading if one is due. Govee allows 10,000 requests a day, so more lights means fewer readings."""
        with self.lock:
            now, turn = time.monotonic(), self.turn
            if now<self.next: return {"state":self.state}
            lights, listed = self.lights, self.listed
        key = self.vault.token("govee")
        if not key: return {"state":"connect"}
        wait = 120
        if self.top is None:
            try:
                top = self.load() or ""
                with self.lock:
                    if self.top is None: self.top = top
            except Exception as error: print("Roof choice",type(error).__name__,flush=True)
        try:
            if lights is None or now>=listed: lights, listed = find(key), now+3600
            def one(light):
                try: return look(key,light["at"])
                except Problem as problem:
                    if problem.code in (401,403,429): raise
                    return None, {}
            with ThreadPoolExecutor(4) as pool: values = list(pool.map(one,lights))
            state, wait = ("ok" if any(on is not None for on,_ in values) else "offline") if lights else "missing", max(60,11*len(lights))
        except Problem as problem:
            print("Govee",problem.code,flush=True)
            state, values = "connect" if problem.code in (401,403) else "unavailable", None
            wait = 1800 if problem.code==429 else 600 if state=="connect" else 120
        except requests.RequestException as error:
            print("Govee",type(error).__name__,flush=True)
            state, values = "unavailable", None
        with self.lock:
            # Someone may have connected again or disconnected while this was being read.
            if turn!=self.turn: return {"state":self.state}
            now, before = time.monotonic(), self.list()
            # One failed reading is often a blip, so keep showing the last one until a second fails.
            if values is None and (self.state!="ok" or state=="connect"): self.states = {}
            self.state, self.next = state, now+wait
            if values is None: pass
            else:
                self.lights, self.listed = lights, listed
                self.states = {l["name"]:v[0] for l,v in zip(lights,values)}
                self.looks = {l["name"]:v[1] for l,v in zip(lights,values)}
                # Govee can keep reporting the old state for a few seconds after a change.
                self.held = {k:h for k,h in self.held.items() if h[1]>now}
                for (name,what),(value,_) in self.held.items():
                    if self.states.get(name) is not None: self.show(name,what,value)
            print("Govee lights",len([v for v in self.states.values() if v is not None]),"of",len(self.lights or []),flush=True)
            new = self.list()!=before
        if new: self.changed()
        return {"state":state}

    def show(self, name, what, value):
        if what=="on": self.states[name] = value
        else:
            shown = self.looks.setdefault(name,{})
            shown[what] = value
            # A light shows either a color or a white tone, never both.
            if what!="bright": shown.pop("kelvin" if what=="color" else "color",None)

    def switch(self, name, on):
        return self.change(name,"on",on)

    def change(self, name, what, value):
        """Set one thing on one light. Returns why it couldn't, or None."""
        with self.lock:
            now, turn = time.monotonic(), self.turn
            self.switched = [t for t in self.switched if now-t<60]
            if len(self.switched)>=30: return "busy"
            light = next((l for l in self.lights or [] if l["name"]==name),None)
            if not light: return "changed"
            if self.states.get(name) is None: return "offline"
            if what!="on":
                span = light["can"].get(what)
                if not span or type(value) is not int or not span[0]<=value<=span[1]: return "changed"
            self.switched.append(now)
        kind = POWER if what=="on" else EXTRAS[what]
        try: ask(self.vault.token("govee"),"device/control",dict(light["at"],capability={"type":kind[0],"instance":kind[1],"value":int(value)}))
        except Exception as error:
            print("Govee switch",getattr(error,"code",type(error).__name__),flush=True)
            return "busy" if getattr(error,"code",0)==429 else "failed"
        with self.lock:
            if turn==self.turn:
                now = time.monotonic()
                if what in ("color","kelvin"): self.held.pop((name,"kelvin" if what=="color" else "color"),None)
                self.held[name,what], self.next = (value,now+10), min(self.next,now+11)
                self.show(name,what,value)
        print("Govee changed",what,flush=True)
        return None
