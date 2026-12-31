"""Read-only Tesla car and Wall Connector, through Tesla's official Fleet API.

The owner makes an app on Tesla's developer site, then approves it on Tesla's own sign-in page, so MHome never sees
the Tesla password. MHome asks only to view: it has no permission to unlock, drive, wake or locate the car.

Tesla charges for each reading but gives a monthly credit. Readings are counted here and stop before the credit runs out.
"""
import json, re, secrets, threading, time
from datetime import datetime, timezone
from urllib.parse import urlencode
import requests
from logins import Refused

SIGN_IN = "https://auth.tesla.com/oauth2/v3/authorize"
TOKENS = "https://fleet-auth.prd.vn.cloud.tesla.com/oauth2/v3/token"
API = "https://fleet-api.prd.na.vn.cloud.tesla.com"
SCOPES = "openid offline_access vehicle_device_data energy_device_data"
CAR_EVERY, CHARGER_EVERY, STALE = 900, 1800, 3600
# The credit covers about 5,000 readings a month.
MONTHLY = 4600
STATES = {"Charging":"Charging","Starting":"Starting to charge","Complete":"Charging complete","Stopped":"Plugged in, not charging",
          "NoPower":"Plugged in, no power","Disconnected":"Not plugged in"}

class Problem(Exception):
    def __init__(self, code): self.code = code

def number(value, low, high):
    return value if type(value) in (int,float) and low<=value<=high else None

def tenth(value, change=lambda v:v):
    return None if value is None else round(change(value),1)

def warm(value):
    return tenth(number(value,-60,90),lambda c:c*9/5+32)

def car_view(data):
    """Only what the page shows. Leaves out the VIN, location and everything else."""
    charge, climate, car = (data.get(k) if isinstance(data.get(k),dict) else {} for k in ("charge_state","climate_state","vehicle_state"))
    level, doing = number(charge.get("battery_level"),0,100), str(charge.get("charging_state") or "")
    if level is None and doing not in STATES: return None
    at = number(charge.get("timestamp"),1e12,1e14)
    left = number(charge.get("minutes_to_full_charge"),0,6000)
    if not left:
        hours = number(charge.get("time_to_full_charge"),0,100)
        left = round(hours*60) if hours else None
    charging = doing in ("Charging","Starting")
    tires = [tenth(number(car.get("tpms_pressure_"+w),.1,10),lambda bar:bar*14.5038) for w in ("fl","fr","rl","rr")]
    return {"at":int(at/1000) if at else int(time.time()),"name":" ".join(str(car.get("vehicle_name") or "").split())[:30],
            "level":None if level is None else round(level),"range":tenth(number(charge.get("battery_range"),0,1000)),
            "limit":number(charge.get("charge_limit_soc"),1,100),"says":STATES.get(doing,"Unknown"),
            "plugged":doing!="Disconnected" if doing in STATES else None,"charging":charging,"fast":charge.get("fast_charger_present") is True,
            "left":int(left) if charging and left else None,"power":number(charge.get("charger_power"),0,1000) if charging else None,
            "added":tenth(number(charge.get("charge_energy_added"),0,300)) if doing!="Disconnected" else None,
            "inside":warm(climate.get("inside_temp")),"outside":warm(climate.get("outside_temp")),
            "locked":car.get("locked") if type(car.get("locked")) is bool else None,
            "miles":None if number(car.get("odometer"),0,2e6) is None else round(car["odometer"]),
            "tires":tires if any(t is not None for t in tires) else None,
            "soft":any(car.get("tpms_soft_warning_"+w) is True or car.get("tpms_hard_warning_"+w) is True for w in ("fl","fr","rl","rr"))}

def charger_view(data):
    rows = [r for r in data.get("wall_connectors") or [] if isinstance(r,dict)]
    boxes = [r for r in data.get("wall_boxes") or [] if isinstance(r,dict)]
    if not rows and not boxes: return None
    # A resting charger can leave its power out, so that counts as none.
    watts = [number(r.get("wall_connector_power") or 0,0,100000) for r in rows]+[number(r.get("charger_power_watts") or 0,0,100000) for r in boxes]
    if all(w is None for w in watts): return None
    return {"at":int(time.time()),"watts":round(sum(w or 0 for w in watts))}

class Tesla:
    def __init__(self, vault, recall, keep, domain, back):
        """recall and keep hold the last reading and this month's count, so a restart doesn't ask Tesla again."""
        self.vault, self.recall, self.keep, self.domain, self.back = vault, recall, keep, domain, back
        self.lock, self.access, self.until, self.waiting, self.memory = threading.RLock(), "", 0, {}, None

    # Connecting
    def ask_token(self, **more):
        answer = requests.post(TOKENS,data=more,timeout=15,allow_redirects=False)
        try: data = answer.json()
        except ValueError: data = {}
        if answer.status_code==200 and isinstance(data,dict) and data.get("access_token"): return data
        raise Problem("refused" if answer.status_code in (400,401,403) else str(answer.status_code))

    def begin(self, client, secret):
        """Check the owner's Tesla app, register it, and return the page where the owner approves it."""
        client, secret = client.strip(), secret.strip()
        if not re.fullmatch(r"[A-Za-z0-9-]{8,80}",client) or not re.fullmatch(r"[!-~]{8,300}",secret): raise Refused("token")
        try: app = self.ask_token(grant_type="client_credentials",client_id=client,client_secret=secret,audience=API,scope="openid vehicle_device_data energy_device_data")
        except Problem as problem:
            print("Tesla app",problem.code,flush=True)
            if problem.code=="refused": raise Refused("token")
            raise ValueError("Unavailable")
        # Tesla wants each app registered once. Doing it again changes nothing.
        answer = requests.post(API+"/api/1/partner_accounts",json={"domain":self.domain},headers={"Authorization":"Bearer "+app["access_token"]},timeout=20,allow_redirects=False)
        print("Tesla register",answer.status_code,flush=True)
        if answer.status_code>=500: raise ValueError("Unavailable")
        if answer.status_code>=300: raise Refused("site")
        with self.lock:
            now = time.monotonic()
            self.waiting = {s:w for s,w in self.waiting.items() if w[2]>now}
            state = secrets.token_urlsafe(32)
            self.waiting[state] = (client,secret,now+900)
        return SIGN_IN+"?"+urlencode({"response_type":"code","client_id":client,"redirect_uri":self.back,"scope":SCOPES,"state":state,"prompt_missing_scopes":"true"})

    def finish(self, state, code):
        """Tesla sends the owner back here after they approve. Each approval works once."""
        with self.lock:
            waiting = self.waiting.pop(state,None)
            if not waiting or waiting[2]<time.monotonic(): return "late"
            if not re.fullmatch(r"[!-~]{4,2000}",code or ""): return "declined"
            client, secret, _ = waiting
            try:
                got = self.ask_token(grant_type="authorization_code",client_id=client,client_secret=secret,code=code,audience=API,redirect_uri=self.back)
                if not got.get("refresh_token"): return "permission"
                self.use(got)
                # Prefer a Model Y, because that is the car in the picture.
                cars = sorted((str(c.get("vin")) for c in self.get("/api/1/vehicles") or [] if re.fullmatch("[A-Z0-9]{17}",str(c.get("vin")))),key=lambda v:v[3]!="Y")
                if not cars: return "none"
                home = None
                try:
                    for p in self.get("/api/1/products") or []:
                        if p.get("energy_site_id") and (p.get("components") or {}).get("wall_connectors"): home = str(int(p["energy_site_id"])); break
                except Problem as problem: print("Tesla charger",problem.code,flush=True)
            except Problem as problem:
                print("Tesla approval",problem.code,flush=True)
                self.access = ""
                return "permission" if problem.code=="403" else "failed"
            self.vault.save("tesla",{"client":client,"secret":secret,"refresh":got["refresh_token"],"car":cars[0],"home":home},True)
            used = self.load().get("used",0)
            self.store({"month":self.month(),"used":used})
            print("Tesla connected, charger",bool(home),flush=True)
            return "ok"

    def use(self, got):
        life = got.get("expires_in")
        self.access, self.until = got["access_token"], time.monotonic()+max(60,(life if type(life) in (int,float) else 3600)-300)

    def forget(self):
        with self.lock:
            self.vault.forget("tesla")
            self.access, self.until = "", 0
            self.store({"month":self.month(),"used":self.load().get("used",0)})

    # Reading
    def month(self): return datetime.now(timezone.utc).strftime("%Y-%m")

    def load(self):
        if self.memory is None: self.memory = self.recall() or {}
        if self.memory.get("month")!=self.month(): self.memory = dict(self.memory,month=self.month(),used=0)
        return self.memory

    def store(self, value):
        self.memory = value
        try: self.keep(value)
        except Exception as error: print("Tesla keep",type(error).__name__,flush=True)

    def renew(self):
        saved = self.vault.token("tesla")
        if not saved: raise Problem("ended")
        # Tesla replaces the connection each time it is renewed, and the old one stops working.
        try: got = self.ask_token(grant_type="refresh_token",client_id=saved["client"],refresh_token=saved["refresh"])
        except Problem as problem: raise Problem("ended") if problem.code=="refused" else problem
        self.use(got)
        if got.get("refresh_token"): self.vault.save("tesla",dict(saved,refresh=got["refresh_token"]))

    def get(self, path, again=True):
        if (not self.access or time.monotonic()>=self.until) and again: self.renew()
        answer = requests.get(API+path,headers={"Authorization":"Bearer "+self.access},timeout=20,allow_redirects=False)
        # Count what Tesla counts: everything except these.
        if answer.status_code<500 and answer.status_code not in (301,302,401,403,404,429): self.load()["used"] = self.load().get("used",0)+1
        if answer.status_code==401 and again:
            self.renew()
            return self.get(path,False)
        if answer.status_code!=200: raise Problem(str(answer.status_code))
        return answer.json().get("response")

    def read_car(self, vin, direct=False):
        # The car's last report. This never wakes it.
        if not direct:
            try: return car_view(self.get("/api/1/vehicles/"+vin+"/vehicle_data_cached") or {})
            except Problem as problem:
                if problem.code not in ("404","412"): raise
        # This one asks the car itself, for when there is no saved report or it is old. A sleeping car stays asleep.
        try: return car_view(self.get("/api/1/vehicles/"+vin+"/vehicle_data?endpoints=charge_state%3Bclimate_state%3Bvehicle_state") or {})
        except Problem as problem:
            if problem.code!="408": raise
        return None

    def read_charger(self, home):
        base = "/api/1/energy_sites/"+home
        try: return charger_view(self.get(base+"/charger_live_status") or {})
        except Problem as problem:
            if problem.code!="404": raise
        return charger_view(self.get(base+"/live_status") or {})

    def view(self, kept, **more):
        if not kept.get("car"): return dict({"state":"asleep"},**more)
        return dict({"state":"ok","car":kept["car"],"charger":kept.get("charger")},**more)

    def read(self):
        with self.lock:
            saved = self.vault.token("tesla")
            if not saved: return {"state":"connect"}
            kept, now = dict(self.load()), time.time()
            if kept.get("used",0)>=MONTHLY: return self.view(kept,paused=True)
            if now<kept.get("wait",0): return self.view(kept,**({"old":kept["car"]["at"]} if kept.get("car") else {}))
            # A clock that jumped back shouldn't stop readings.
            due = lambda name,every: not 0<=now-kept.get(name,0)<every-5
            if not due("asked",CAR_EVERY) and not (saved.get("home") and due("plug",CHARGER_EVERY)): return self.view(kept)
            try:
                if due("asked",CAR_EVERY):
                    kept["asked"] = now
                    old = kept.get("car")
                    # An awake car can go hours without a new saved report. Tesla wants direct readings to be rare,
                    # so ask at most once an hour, in place of the usual check so it doesn't use more of the credit.
                    direct = bool(old) and now-old["at"]>STALE and not 0<=now-kept.get("direct",0)<STALE-5
                    if direct: kept["direct"] = now
                    new = self.read_car(saved["car"],direct)
                    # The saved report can be older than what the car just said.
                    if new and (not old or new["at"]>=old["at"]): kept["car"] = new
                if saved.get("home") and due("plug",CHARGER_EVERY):
                    kept["plug"] = now
                    try: kept["charger"] = self.read_charger(saved["home"])
                    except Problem as problem:
                        if problem.code in ("ended","402","429"): raise
                        print("Tesla charger",problem.code,flush=True)
                        kept["charger"] = None
            except Problem as problem:
                print("Tesla",problem.code,flush=True)
                kept["used"] = self.memory.get("used",0)
                if problem.code in ("402","429"): kept["wait"] = now+(21600 if problem.code=="402" else 1800)
                self.store(kept)
                if problem.code in ("ended","403"): return {"state":"connect"}
                if problem.code in ("402","429") and kept.get("car"): return self.view(kept,old=kept["car"]["at"])
                raise ValueError("Unavailable")
            except Exception:
                kept["used"] = self.memory.get("used",0)
                self.store(kept)
                raise
            kept["used"] = self.memory.get("used",0)
            self.store(kept)
            return self.view(kept)
