"""Read-only LG ThinQ washers, dryers and refrigerators, through LG's official ThinQ Connect service.

The owner makes an access token on LG's website and pastes it into Settings. Nothing here can control an
appliance: every reading is a GET, and the only other requests sign up for LG's change alerts (lglive.py).
"""
import base64, os, re, threading, time, uuid
import requests
from logins import NotConnected, Refused

# LG's public identifier for this service, published in its own open source client. Not a secret.
APP = "v6GFvkweNo7DK7yD3ylIZ9w52aKBU0eJ7wLXkSR3"
API = "https://api-aic.lgthinq.com/"
KINDS = {"DEVICE_WASHER":"washer","DEVICE_WASHTOWER_WASHER":"washer","DEVICE_WASHCOMBO_MAIN":"washer","DEVICE_WASHCOMBO_MINI":"washer",
         "DEVICE_DRYER":"dryer","DEVICE_WASHTOWER_DRYER":"dryer","DEVICE_WASHTOWER":"tower","DEVICE_REFRIGERATOR":"fridge"}
ENDED, LIMIT, OFFLINE = {"1103","1218","1302"}, "1306", {"1222","2209"}
REASONS = {**{c:"token" for c in ENDED},"1304":"terms","1305":"permission","1309":"permission","1308":"permission","1307":"country",LIMIT:"limit"}

# What the machine is doing, in plain words. Only a running machine has time left.
OFF = {"POWER_OFF":"Off","SLEEP":"Off"}
READY = {"INITIAL":"Ready","POWER_ON":"Ready","STANDBY":"Ready","CHANGE_CONDITION":"Ready","PREFERENCE":"Ready"}
DONE = {"END":"Finished","COMPLETE":"Finished","DONE":"Finished","RUNNING_END":"Finished"}
WAIT = {"RESERVED":"Delay set","PAUSE":"Paused","PAUSED":"Paused","RINSE_HOLD":"Waiting to rinse"}
RUN = {"RUNNING":"Running","DETECTING":"Checking load","CHECKING_TURBIDITY":"Checking load","DISPLAY_LOADSIZE":"Checking load",
       "PREWASH":"Prewashing","SOAKING":"Soaking","RINSING":"Rinsing","SPINNING":"Spinning","DRYING":"Drying","COOL_DOWN":"Cooling down",
       "COOLING":"Cooling down","STEAM_SOFTENING":"Steaming","STEAM":"Steaming","REFRESHING":"Refreshing","WRINKLE_CARE":"Wrinkle care",
       "ADD_DRAIN":"Filling","DISPENSING":"Adding detergent","SOFTENING":"Adding softener"}

class Problem(Exception):
    def __init__(self, code): self.code = code

def whole(value, low, high):
    return int(value) if type(value) in (int,float) and low<=value<=high else None

def text(value, size=30):
    return " ".join(str(value or "").split())[:size]

def rows(state):
    # LG sends one machine as an object, and a machine with two drums as a list.
    return [r for r in (state if isinstance(state,list) else [state]) if isinstance(r,dict)]

def minutes_in(timer, which):
    hours, minutes = whole(timer.get(which+"Hour" if which in ("remain","total") else "relativeHourTo"+which),0,99), whole(timer.get(which+"Minute" if which in ("remain","total") else "relativeMinuteTo"+which),0,59)
    return (hours or 0)*60+(minutes or 0) or None

def laundry(row):
    code = str((row.get("runState") or {}).get("currentState") or "").upper()
    phase = next((p for p,names in (("off",OFF),("ready",READY),("done",DONE),("wait",WAIT),("run",RUN)) if code in names),None)
    if code=="ERROR": phase, says = "error", "Needs attention"
    elif phase: says = {**OFF,**READY,**DONE,**WAIT,**RUN}[code]
    else: phase, says = "other", text(code.replace("_"," ").capitalize()) or "Unknown"
    timer = row.get("timer") or {}
    # The last cycle's time stays behind after a machine turns off, so it only counts while running.
    busy = phase=="run" or code in ("PAUSE","PAUSED")
    left, total = (minutes_in(timer,"remain"), minutes_in(timer,"total")) if busy else (None, None)
    remote = (row.get("remoteControlEnable") or {}).get("remoteControlEnabled")
    # Machines differ in what they share, so anything a machine leaves out is left out here too.
    more = {"total":total if total and left and total>=left else None,
            "starts":minutes_in(timer,"Start") if code=="RESERVED" else None,"ends":minutes_in(timer,"Stop") if code=="RESERVED" else None,
            "remote":remote if type(remote) is bool else None,"cycles":whole((row.get("cycle") or {}).get("cycleCount"),0,99999),
            "soap":text(str((row.get("detergent") or {}).get("detergentSetting") or "").replace("_"," ").capitalize()) or None}
    return {"phase":phase,"says":says,"left":left,**{k:v for k,v in more.items() if v is not None}}

def shares(kind, state):
    """The names of the details a machine sends, never their values, so the log can show what a page could use."""
    parts = [state.get(k) for k in ("washer","dryer")] if kind=="tower" and isinstance(state,dict) else [state]
    return ", ".join(sorted({text(k,30) for part in parts for row in rows(part) for k in row if k!="location"}))

def fridge(row):
    def set_to(place):
        for t in row.get("temperatureInUnits") or []:
            if t.get("locationName")!=place: continue
            f, c = t.get("targetTemperatureF"), t.get("targetTemperatureC")
            return whole(f,-30,70) if f is not None else whole(c*9/5+32 if type(c) in (int,float) else None,-30,70)
    doors = [str(d.get("doorState") or "").upper() for d in row.get("doorStatus") or []]
    water = row.get("waterFilterInfo") or {}
    left = [p for p in (whole(water.get("waterFilter%dRemainPercent"%n),0,100) for n in (1,2,3)) if p is not None]
    cold, on = row.get("refrigeration") or {}, lambda place,key: (row.get(place) or {}).get(key)
    words = lambda value: text(str(value or "").replace("_"," ").capitalize()) or None
    used = whole(water.get("usedTime"),0,9999)
    more = {"quick":cold.get("rapidFreeze"),"express":cold.get("expressMode"),"cool":cold.get("expressFridge"),
            "saving":on("powerSave","powerSaveEnabled"),"sabbath":on("sabbath","sabbathMode")}
    more = {k:v for k,v in more.items() if type(v) is bool}
    air = {"air":words(cold.get("freshAirFilter")),"airleft":whole(cold.get("freshAirFilterRemainPercent"),0,100),
           "water":words(water.get("waterFilterState")),"used":[used,words(water.get("unit"))] if used is not None and water.get("unit") else None}
    return {"fridge":set_to("FRIDGE"),"freezer":set_to("FREEZER"),
            "door":"open" if "OPEN" in doors else "closed" if "CLOSE" in doors or "CLOSED" in doors else None,
            "filter":min(left) if left else None,**more,**{k:v for k,v in air.items() if v is not None}}

def appliance(kind, name, state):
    """Only what the page shows. Leaves out IDs and model numbers."""
    if kind=="fridge":
        found = rows(state)
        return [dict(fridge(found[0]),kind=kind,name=name)] if found else []
    if kind=="tower" and isinstance(state,dict):
        return [dict(laundry(r),kind=k,name=k.capitalize()) for k in ("washer","dryer") for r in rows(state.get(k))[:1]]
    mini = lambda r: str((r.get("location") or {}).get("locationName") or "").upper()=="MINI"
    return [dict(laundry(r),kind="washer" if kind=="tower" else kind,name=name+(" mini" if mini(r) else "")) for r in rows(state)]

class ThinQ:
    def __init__(self, vault):
        self.vault, self.lock = vault, threading.RLock()
        self.clear()

    def clear(self):
        self.devices, self.listed, self.last, self.pause, self.told, self.opened = None, 0, None, 0, set(), {}
        self.parts, self.full, self.marked = {}, 0, set()

    def headers(self, saved):
        return {"Authorization":"Bearer "+saved["token"],"x-country":os.getenv("HOME_COUNTRY","US"),"x-client-id":saved["client"],
                "x-message-id":base64.urlsafe_b64encode(uuid.uuid4().bytes)[:-2].decode(),"x-api-key":APP,"x-service-phase":"OP"}

    def get(self, saved, path):
        return self.answer(requests.get(API+path,timeout=12,allow_redirects=False,headers=self.headers(saved)))

    def sign_up(self, saved, path, body=None):
        """Sign up for LG's alerts. Refuses any other address, so this can never start or stop a machine."""
        if not re.fullmatch(r"client|client/certificate|(event|push)/[A-Za-z0-9_-]{1,100}/subscribe",path): raise ValueError("Not allowed")
        return self.answer(requests.post(API+path,json=body,timeout=12,allow_redirects=False,headers=self.headers(saved)))

    def answer(self, answer):
        try: data = answer.json()
        except ValueError: data = {}
        if answer.status_code==200: return data.get("response")
        raise Problem(str((data.get("error") or {}).get("code") or ("1103" if answer.status_code==401 else answer.status_code)))

    def list(self, saved):
        found = []
        for d in self.get(saved,"devices") or []:
            info, ident = d.get("deviceInfo") or {}, str(d.get("deviceId") or "")
            kind = KINDS.get(info.get("deviceType"))
            if kind and re.fullmatch(r"[A-Za-z0-9_-]{1,100}",ident): found.append((ident,kind,text(info.get("alias")) or kind.capitalize()))
        return found[:8]

    def connect(self, token):
        token = token.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.~+/=-]{20,1000}",token): raise Refused("token")
        with self.lock:
            saved = {"token":token,"client":"mhome-"+str(uuid.uuid4())}
            try:
                found = self.list(saved)
                if not found: raise Refused("none")
                # Listing and reading are separate permissions, so check that reading works too.
                try: self.get(saved,"devices/"+found[0][0]+"/state")
                except Problem as problem:
                    if problem.code in REASONS: raise
            except Problem as problem:
                print("LG login refused",problem.code,flush=True)
                if problem.code in REASONS: raise Refused(REASONS[problem.code])
                raise ValueError("Unavailable")
            self.vault.save("lg",saved,True)
            self.clear()
            return "ok"

    def forget(self):
        with self.lock:
            self.vault.forget("lg")
            self.clear()

    def mark(self, idents):
        """Read these appliances next, without asking about the others."""
        with self.lock: self.marked.update(idents)

    def running(self):
        """The appliances in the middle of a load."""
        return {i for i,rows in list(self.parts.items()) if any(r.get("phase")=="run" for r in rows)}

    def read(self):
        with self.lock:
            saved = self.vault.token("lg")
            if not saved: return {"state":"connect"}
            now = time.monotonic()
            if now<self.pause: return self.last or {"state":"unavailable"}
            try:
                # The list of appliances rarely changes, so it is asked for once an hour.
                if self.devices is None or now>=self.listed: self.devices, self.listed = self.list(saved), now+3600
                # Between full readings, ask only about what changed or is running.
                some = (self.marked|self.running())&set(self.parts) if now<self.full else set()
                self.marked = set()
                if not some: self.parts, self.full = {}, now+170
                for ident,kind,name in self.devices:
                    if some and ident not in some: continue
                    found = self.parts[ident] = []
                    try:
                        state = self.get(saved,"devices/"+ident+"/state")
                        for one in appliance(kind,name,state):
                            # LG doesn't say when a door opened, so remember when MHome first saw it open.
                            if one.get("door")=="open": one["opened"] = self.opened.setdefault(ident,int(time.time()))
                            elif kind=="fridge": self.opened.pop(ident,None)
                            found.append(one)
                        if ident not in self.told: self.told.add(ident); print("LG",kind,"shares",shares(kind,state),flush=True)
                    except Problem as problem:
                        if problem.code in ENDED or problem.code==LIMIT: raise
                        print("LG appliance",problem.code,flush=True)
                        found.append({"kind":"washer" if kind=="tower" else kind,"name":name,"offline":problem.code in OFFLINE,"failed":True})
                found = [one for ident,_,_ in self.devices for one in self.parts.get(ident,[])]
            except Problem as problem:
                print("LG",problem.code,flush=True)
                if problem.code in ENDED: return {"state":"connect"}
                if problem.code!=LIMIT: raise ValueError("Unavailable")
                # LG limits how often it can be asked. Keep the last reading and its time for half an hour.
                self.pause = now+1800
                return self.last or {"state":"unavailable"}
            print("LG appliances",len(found),flush=True)
            if not found: return {"state":"missing"}
            self.last = {"state":"ok","seen":int(time.time()),"list":found}
            return self.last if any(not f.get("failed") for f in found) else {"state":"unavailable" if not all(f.get("offline") for f in found) else "offline"}
