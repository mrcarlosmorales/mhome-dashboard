"""Read-only ecobee thermostats.

ecobee no longer gives out developer keys, so this signs in the way its website does. Nothing here can
change a thermostat: it only asks for permission to read, and the only thermostat request is a GET.
"""
import base64, hashlib, json, re, secrets, threading, time
from urllib.parse import parse_qs, urljoin, urlsplit
import requests
from logins import NotConnected, Refused

AUTH = "https://auth.ecobee.com"
API = "https://api.ecobee.com/1/thermostat"
# The public identifiers of ecobee's own website, not secrets.
CLIENT = "183eORFPlXyz9BbDZwqexHPBQoVjgadh"
CALLBACK = "https://www.ecobee.com/home/authCallback"
AUDIENCE = "https://prod.ecobee.com/api/v1"
SCOPE = "openid offline_access smartRead"

def field(url, name):
    return (parse_qs(urlsplit(url).query).get(name) or [""])[0]

def degrees(value):
    # Tenths of a degree Fahrenheit. ecobee sends about -500 when it doesn't know.
    try: value=int(value)/10
    except (TypeError,ValueError): return None
    return value if -80<=value<=200 else None

def percent(value):
    try: value=int(value)
    except (TypeError,ValueError): return None
    return value if 0<=value<=100 else None

def text(value, size=40):
    return " ".join(str(value or "").split())[:size]

RUNNING = [("heating",("heatpump","auxheat")),("cooling",("compcool",))]
MODES = {"heat":"Heat","auxHeatOnly":"Aux heat","cool":"Cool","auto":"Auto","off":"Off"}

def thermostat(row):
    """Only what the page shows. Leaves out serial numbers, the address and account details."""
    runtime, settings, program = (row.get(k) or {} for k in ("runtime","settings","program"))
    online = runtime.get("connected") is not False
    parts = [p.strip().lower() for p in str(row.get("equipmentStatus") or "").split(",") if p.strip()]
    doing = next((name for name,starts in RUNNING if any(p.startswith(starts) for p in parts)),"fan" if "fan" in parts else "idle")
    mode = settings.get("hvacMode")
    names = {c.get("climateRef"):text(c.get("name")) for c in program.get("climates") or []}
    event = next((e for e in row.get("events") or [] if e.get("running")),None)
    comfort, hold = names.get(program.get("currentClimateRef"),""), None
    if event:
        kind = str(event.get("type") or "")
        hold = "vacation" if kind=="vacation" else "smart" if kind in ("autoAway","autoHome") else "hold"
        comfort = names.get(event.get("holdClimateRef"),"") or {"vacation":"Vacation","autoAway":"Away","autoHome":"Home"}.get(kind,"")
    sensors = []
    for sensor in row.get("remoteSensors") or []:
        has = {c.get("type"):c.get("value") for c in sensor.get("capability") or []}
        if "temperature" in has:
            sensors.append({"name":text(sensor.get("name")) or "Sensor","temp":degrees(has["temperature"]),
                            "humidity":percent(has.get("humidity")),
                            "occupied":{"true":True,"false":False}.get(str(has.get("occupancy")).lower())})
    return {"name":text(row.get("name")) or "Thermostat","online":online,
            "temp":degrees(runtime.get("actualTemperature")) if online else None,
            "humidity":percent(runtime.get("actualHumidity")) if online else None,
            "mode":MODES.get(mode,""),"doing":doing if online else None,
            "heat":degrees(runtime.get("desiredHeat")) if mode in ("heat","auxHeatOnly","auto") else None,
            "cool":degrees(runtime.get("desiredCool")) if mode in ("cool","auto") else None,
            "fan":{"on":"On","auto":"Auto"}.get(runtime.get("desiredFanMode"),""),"fanning":"fan" in parts,
            "comfort":comfort,"hold":hold,"sensors":sensors[:32],
            "alerts":[text(a.get("text"),200) for a in row.get("alerts") or [] if a.get("text")][:5]}

class Ecobee:
    def __init__(self, vault):
        self.vault = vault
        self.lock = threading.Lock()
        self.access, self.until = "", 0
        self.refresh = ""
        self.waiting = None
        self.shown, self.status = "", 0

    def forget(self):
        """Delete the saved login, and ask ecobee to end it too. Returns whether ecobee agreed."""
        with self.lock:
            ended = False
            try:
                saved = self.refresh or self.vault.token("ecobee")
                if saved: ended = requests.post(AUTH+"/oauth/revoke",timeout=8,allow_redirects=False,data={"client_id":CLIENT,"token":saved}).status_code==200
            except Exception as error: self.report("could not be ended",error)
            self.waiting, self.access, self.until, self.refresh = None, "", 0, ""
            self.vault.forget("ecobee")
            return ended

    # Signing in. Only an owner can start it, from Settings, because it can send a text message.
    # The email and password are only used here and are never kept.
    def connect(self, email, password):
        with self.lock:
            self.waiting = None
            verifier = secrets.token_urlsafe(64)
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
            web = requests.Session()
            try:
                page = self.follow(web,web.get(AUTH+"/authorize",timeout=10,allow_redirects=False,params={
                    "response_type":"code","client_id":CLIENT,"redirect_uri":CALLBACK,"audience":AUDIENCE,
                    "scope":SCOPE,"code_challenge":challenge,"code_challenge_method":"S256"}))
                if "/u/login/identifier" not in page: raise ValueError("Sign-in page")
                page = self.send(web,page,{"username":email})
                if "/u/login/password" not in page: raise Refused(self.why("email"))
                # Don't send the password when ecobee wants a person to prove they're not a robot.
                if self.robot(): raise Refused("robot")
                page = self.send(web,page,{"username":email,"password":password})
                if "/u/login/" in page: raise Refused(self.why("password"))
                return self.next(web,page,verifier)
            except Refused as error: return self.report(str(error))
            except Exception as error: return self.report("failed",error)

    def code(self, digits):
        with self.lock:
            waiting = self.waiting
            if not waiting or time.monotonic()>waiting["until"]:
                self.waiting = None
                return "expired"
            waiting["tries"] -= 1
            if waiting["tries"]<=0: self.waiting = None
            try:
                page = self.send(waiting["web"],waiting["page"],{"code":digits})
                if "/u/mfa-" in page:
                    if self.waiting: waiting["page"] = page
                    return "code" if self.waiting else "expired"
                return self.next(waiting["web"],page,waiting["verifier"])
            except Refused as error: return self.report(str(error))
            except Exception as error: return self.report("failed",error)

    def report(self, why, error=None):
        print("ecobee sign-in",why,type(error).__name__ if error else "",flush=True)
        return why

    def robot(self):
        return bool(re.search(r"data-captcha-(sitekey|provider)=",self.shown))

    def why(self, step):
        """Why ecobee stayed on its sign-in page. Only its own error names are logged, never what was typed."""
        codes = [c[:60] for c in re.findall(r'data-error-code="([a-z0-9_-]+)"',self.shown)][:3]
        print("ecobee refused the",step,self.status,*codes,"robot check" if self.robot() else "",flush=True)
        if any("blocked" in c or "too-many" in c for c in codes): return "blocked"
        if any("wrong" in c for c in codes): return "login"
        return "robot" if self.robot() or any("captcha" in c for c in codes) else "login"

    def follow(self, web, response):
        """Where ecobee's sign-in goes next. Never opens anything outside auth.ecobee.com."""
        url = response.url
        for _ in range(10):
            if not response.is_redirect:
                if response.status_code>=500 or response.status_code in (403,429): raise Refused("blocked" if response.status_code==429 else "refused" if response.status_code==403 else "failed")
                # Without scripts, which mention robot checks even when there is none.
                self.shown, self.status = re.sub(r"<(script|style)[\s\S]*?</\1>","",response.text or ""), response.status_code
                return url
            url = urljoin(url,response.headers["Location"])
            if not url.startswith(AUTH+"/"): return url
            response = web.get(url,timeout=10,allow_redirects=False)
        raise ValueError("Too many steps")

    def send(self, web, page, data):
        return self.follow(web,web.post(page,data=dict(data,state=field(page,"state")),timeout=10,allow_redirects=False))

    def next(self, web, page, verifier):
        if "/u/mfa-sms-challenge" in page or "/u/mfa-otp-challenge" in page:
            self.waiting = {"web":web,"page":page,"verifier":verifier,"until":time.monotonic()+600,"tries":4}
            return "text" if "sms" in page else "app"
        if "/u/mfa-" in page: raise Refused("method")
        if "/u/custom-prompt" in page: raise Refused("prompt")
        code = field(page,"code") if page.startswith(CALLBACK+"?") else ""
        if not code: raise ValueError("Unexpected step")
        data = requests.post(AUTH+"/oauth/token",timeout=10,allow_redirects=False,data={
            "grant_type":"authorization_code","code":code,"code_verifier":verifier,"client_id":CLIENT,"redirect_uri":CALLBACK})
        if data.status_code!=200: raise ValueError("Token")
        self.waiting = None
        self.keep(data.json(),True)
        return "ok"

    def keep(self, data, new=False):
        self.access, self.until = data["access_token"], time.monotonic()+max(60,int(data.get("expires_in") or 3600)-120)
        # ecobee replaces the saved login each time it is used.
        if data.get("refresh_token") and data["refresh_token"]!=self.refresh:
            self.refresh = data["refresh_token"]
            self.vault.save("ecobee",self.refresh,new)

    def renew(self):
        for again in (False,True):
            if again or not self.refresh:
                saved = self.vault.token("ecobee",again)
                # Another copy of the service may have just replaced it, as during a deploy.
                if not saved or again and saved==self.refresh: break
                self.refresh = saved
            answer = requests.post(AUTH+"/oauth/token",timeout=10,allow_redirects=False,
                                   data={"grant_type":"refresh_token","refresh_token":self.refresh,"client_id":CLIENT})
            if answer.status_code==200: return self.keep(answer.json())
            # A turned-away or overloaded server isn't an ended login. Only ecobee's own answer counts.
            try: said = str(answer.json().get("error") or "")
            except (ValueError,AttributeError): said = ""
            if answer.status_code not in (400,401,403) or said not in ("invalid_grant","invalid_token","unauthorized_client","access_denied"): raise ValueError("Unavailable")
        self.access, self.until = "", 0
        raise NotConnected()

    def fetch(self):
        ask = {"selection":dict({"selectionType":"registered","selectionMatch":""},**{"include"+k:True for k in
               ("Runtime","Settings","Program","Events","EquipmentStatus","Sensors","Alerts")})}
        answer = requests.get(API,params={"json":json.dumps(ask)},timeout=12,allow_redirects=False,
                              headers={"Authorization":"Bearer "+self.access,"Content-Type":"application/json;charset=UTF-8"})
        try: data = answer.json()
        except ValueError: data = {}
        status = (data.get("status") or {}).get("code")
        # ecobee reports an ended login as code 14, sometimes with a server error.
        if answer.status_code==401 or status in (1,14,16): return None
        if answer.status_code!=200 or status!=0: raise ValueError("Unavailable")
        return data["thermostatList"]

    def read(self):
        with self.lock:
            try:
                if time.monotonic()>=self.until: self.renew()
                rows = self.fetch()
                if rows is None:
                    self.renew()
                    rows = self.fetch()
                if rows is None: raise ValueError("Unavailable")
            except NotConnected: return {"state":"connect"}
            print("ecobee thermostats",len(rows),flush=True)
            found = [thermostat(r) for r in rows][:8]
            if not found: return {"state":"missing"}
            return {"state":"ok" if any(t["online"] for t in found) else "offline","seen":int(time.time()),"list":found}
