"""Govee lights through Govee's official developer service. It reads them and turns them on or off, nothing else.

The owner asks for a key in the Govee Home app and pastes it into Settings.
"""
import re, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
import requests
from logins import Refused

API = "https://openapi.api.govee.com/router/api/v1/"
POWER = ("devices.capabilities.on_off","powerSwitch")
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
        lights.append({"name":name,"at":{"sku":d["sku"],"device":d["device"]}})
    return lights[:MOST]

def power(key, at):
    """True, False, or None when the light is offline or Govee doesn't know."""
    found = {(c.get("type"),c.get("instance")):(c.get("state") or {}).get("value")
             for c in (ask(key,"device/state",at).get("payload") or {}).get("capabilities") or []}
    if found.get(("devices.capabilities.online","online")) is False: return None
    value = found.get(POWER)
    return bool(value) if value in (0,1) and value!="" else None

class Govee:
    def __init__(self, vault, changed=lambda:None):
        self.vault, self.changed, self.lock = vault, changed, threading.RLock()
        self.clear()

    def clear(self):
        with self.lock:
            self.lights, self.listed, self.states, self.held, self.next, self.state = None, 0, {}, {}, 0, "loading"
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
            return [{"name":l["name"],"on":self.states.get(l["name"]),"via":"govee"} for l in self.lights or []]

    def read(self):
        """Take a reading if one is due. Govee allows 10,000 requests a day, so more lights means fewer readings."""
        with self.lock:
            now, turn = time.monotonic(), self.turn
            if now<self.next: return {"state":self.state}
            lights, listed = self.lights, self.listed
        key = self.vault.token("govee")
        if not key: return {"state":"connect"}
        wait = 120
        try:
            if lights is None or now>=listed: lights, listed = find(key), now+3600
            def one(light):
                try: return power(key,light["at"])
                except Problem as problem:
                    if problem.code in (401,403,429): raise
                    return None
            with ThreadPoolExecutor(4) as pool: values = list(pool.map(one,lights))
            state, wait = ("ok" if any(v is not None for v in values) else "offline") if lights else "missing", max(60,11*len(lights))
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
                self.states = {l["name"]:v for l,v in zip(lights,values)}
                # Govee can keep reporting the old state for a few seconds after a change.
                self.held = {n:h for n,h in self.held.items() if h[1]>now}
                for name,(on,_) in self.held.items():
                    if self.states.get(name) is not None: self.states[name] = on
            print("Govee lights",len([v for v in self.states.values() if v is not None]),"of",len(self.lights or []),flush=True)
            new = self.list()!=before
        if new: self.changed()
        return {"state":state}

    def switch(self, name, on):
        """Turn one light on or off. Returns why it couldn't, or None."""
        with self.lock:
            now, turn = time.monotonic(), self.turn
            self.switched = [t for t in self.switched if now-t<60]
            if len(self.switched)>=20: return "busy"
            light = next((l for l in self.lights or [] if l["name"]==name),None)
            if not light: return "changed"
            if self.states.get(name) is None: return "offline"
            self.switched.append(now)
        try: ask(self.vault.token("govee"),"device/control",dict(light["at"],capability={"type":POWER[0],"instance":POWER[1],"value":int(on)}))
        except Exception as error:
            print("Govee switch",getattr(error,"code",type(error).__name__),flush=True)
            return "busy" if getattr(error,"code",0)==429 else "failed"
        with self.lock:
            if turn==self.turn:
                now = time.monotonic()
                self.states[name], self.held[name], self.next = on, (on,now+10), min(self.next,now+11)
        print("Govee switched",flush=True)
        return None
