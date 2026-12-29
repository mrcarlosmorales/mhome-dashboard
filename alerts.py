"""Phone alerts for the freezer, home internet and laundry, sent straight through Apple's notification service.

decide() works out what is worth saying from one set of readings. Everything else is remembering and sending.
"""
import base64, hashlib, json, re, threading, time
import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from logins import Refused

KINDS = ("temps","internet","laundry")
TOPIC = "com.mrcarlosmorales.mhome"
# An app installed from Xcode uses the first, and one from the App Store or TestFlight the second.
HOSTS = {"sandbox":"https://api.sandbox.push.apple.com","production":"https://api.push.apple.com"}
PHONES, KEPT = "mhome:phones:v1", "mhome:alerts:v1"
EVERY, WARM, AGAIN, LOST, DOWN = 300, 1800, 4*3600, 1800, 300

def start_rule(name):
    """What to watch before an owner changes it. Other sensors start off."""
    name = name.lower()
    if "freezer" in name: return {"on":True,"above":15}
    if "fridge" in name or "refrigerator" in name: return {"on":True,"above":45}
    return {"on":False,"above":90}

def lasted(seconds):
    minutes = max(1,round(seconds/60))
    if minutes<60: return f"{minutes} minute"+("" if minutes==1 else "s")
    hours = round(minutes/60)
    return f"{hours} hour"+("" if hours==1 else "s")

def degrees(value): return f"{value:g}°F"

def decide(old, seen, rules, now):
    """The new memory and the alerts to send. A reading that is missing changes nothing."""
    state, out = {k:dict(old.get(k) or {}) for k in KINDS}, []
    def say(kind, title, body, page): out.append({"kind":kind,"title":title,"body":body,"page":page,"at":int(now)})
    net = (seen.get("internet") or {}).get("state")
    was = state["internet"]
    if net=="down":
        was.setdefault("since",int(now))
        if now-was["since"]>=DOWN and not was.get("told"):
            was["told"] = True
            say("internet","Home internet looks down","MHome lost contact with your home. Temperature alerts can’t update until it’s back.","internet")
    elif net=="online":
        if was.get("told"): say("internet","Home internet is back","It was out for about "+lasted(now-was["since"])+".","internet")
        state["internet"] = {}
    temps = seen.get("temps") or {}
    if temps.get("state")=="ok":
        listed = {}
        for row in temps.get("list") or []:
            name, rule = row["name"], rules.get(row["name"]) or start_rule(row["name"])
            if not rule["on"]: continue
            kept = listed[name] = dict(state["temps"].get(name) or {})
            if row.get("online") is False or row.get("age") is None or row["age"]>120 or row.get("temp") is None:
                # With the internet out, every sensor goes quiet. One alert about that is enough.
                if net=="down" or was.get("told"): kept.pop("lost",None); continue
                kept.setdefault("lost",int(now))
                if now-kept["lost"]>=LOST and not kept.get("quiet"):
                    kept["quiet"] = True
                    say("temps",name+" sensor stopped reporting","MHome can’t watch its temperature. Check the sensor’s battery and hub.","home")
                continue
            if kept.pop("quiet",None): say("temps",name+" sensor is back","It reads "+degrees(row["temp"])+" now.","home")
            kept.pop("lost",None)
            if row["temp"]>rule["above"]:
                kept.setdefault("since",int(now))
                if now-kept["since"]>=WARM and now-kept.get("told",-AGAIN)>=AGAIN:
                    say("temps",name+(" is still" if "told" in kept else " is")+" too warm",
                        f"It reads {degrees(row['temp'])}, and has been above {degrees(rule['above'])} for {lasted(now-kept['since'])}.","home")
                    kept["told"] = int(now)
            else:
                if "told" in kept: say("temps",name+" is back to normal","It reads "+degrees(row["temp"])+" now.","home")
                kept.pop("since",None); kept.pop("told",None)
        state["temps"] = {k:v for k,v in listed.items() if v}
    lg = seen.get("laundry") or {}
    if lg.get("state")=="ok":
        running = {}
        for row in lg.get("list") or []:
            if row.get("kind") not in ("washer","dryer"): continue
            name, phase, before = row["name"], row.get("phase"), state["laundry"].get(row["name"])
            if phase in ("run","wait"): running[name] = "near" if phase=="run" and row.get("left") and row["left"]<=20 else "on"
            elif phase=="error":
                running[name] = "error"
                if before!="error": say("laundry",name+" needs attention","Check the machine or the ThinQ app.","appliances")
            # A machine can turn itself off between checks, so "off" counts as done if it was nearly finished.
            elif phase=="done" and before or phase in ("off","ready") and before=="near":
                say("laundry",name+" is done","It’s ready to unload.","appliances")
            elif phase=="other" and before: running[name] = before
        state["laundry"] = running
    return state, out

def b64(raw): return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

class Alerts:
    def __init__(self, db, vault, read, allowed):
        """read() gives the latest readings. allowed(ident) says whether that login still has access."""
        self.db, self.vault, self.read, self.allowed = db, vault, read, allowed
        self.lock, self.going = threading.RLock(), threading.Event()
        self.memory, self.checked, self.problem, self.pass_, self.queue, self.client = None, None, None, None, [], None

    # Apple
    def post(self, saved, env, token, body, ident=None):
        """Apple's answer to one alert: "ok", or its reason for refusing."""
        now = time.time()
        if not self.pass_ or self.pass_[0]!=saved["id"] or now-self.pass_[1]>3000:
            key = serialization.load_pem_private_key(saved["key"].encode(),None)
            head = b64(json.dumps({"alg":"ES256","kid":saved["id"]}).encode())+"."+b64(json.dumps({"iss":saved["team"],"iat":int(now)}).encode())
            r, s = utils.decode_dss_signature(key.sign(head.encode(),ec.ECDSA(hashes.SHA256())))
            self.pass_ = (saved["id"],now,head+"."+b64(r.to_bytes(32,"big")+s.to_bytes(32,"big")))
        if self.client is None: self.client = httpx.Client(http2=True,timeout=10)
        headers = {"authorization":"bearer "+self.pass_[2],"apns-topic":TOPIC,"apns-push-type":"alert","apns-priority":"10",
                   "apns-expiration":str(int(now)+4*3600)}
        if ident: headers["apns-collapse-id"] = ident
        answer = self.client.post(HOSTS[env]+"/3/device/"+token,json=body,headers=headers)
        if answer.status_code==200: return "ok"
        try: return str(answer.json().get("reason") or answer.status_code)
        except ValueError: return str(answer.status_code)

    def connect(self, key, ident, team):
        key, ident, team = (str(v or "").strip() for v in (key,ident,team))
        if not re.fullmatch("[A-Z0-9]{10}",ident) or not re.fullmatch("[A-Z0-9]{10}",team): raise Refused("ids")
        try:
            loaded = serialization.load_pem_private_key(key.encode(),None)
            if not isinstance(loaded,ec.EllipticCurvePrivateKey) or loaded.curve.name!="secp256r1": raise ValueError
        except (ValueError,TypeError): raise Refused("file")
        saved = {"key":key,"id":ident,"team":team}
        with self.lock:
            self.pass_ = None
            # Apple checks the key before the phone, so a made-up phone shows whether the key works.
            answers = {env:self.post(saved,env,"0"*64,{"aps":{}}) for env in HOSTS}
            if "BadDeviceToken" not in answers.values():
                self.pass_ = None
                print("Alert key refused",sorted(set(answers.values())),flush=True)
                raise Refused("key")
            self.vault.save("apple",saved,True)
            self.problem = None
        return "ok"

    def forget(self):
        with self.lock:
            self.vault.forget("apple")
            self.pass_ = self.problem = None

    def send(self, spot, alert):
        """Send one alert to one phone. True when there is nothing more to try."""
        row = self.db("HGET",PHONES,spot)
        if not row: return True
        phone, saved = json.loads(row), self.vault.token("apple")
        if not saved: return False
        if not self.allowed(phone["ident"]):
            self.db("HDEL",PHONES,spot)
            return True
        body = {"aps":{"alert":{"title":alert["title"],"body":alert["body"]},"sound":"default","thread-id":alert["kind"]},"page":alert["page"]}
        first = phone.get("env") or "sandbox"
        reason = None
        for env in (first,next(e for e in HOSTS if e!=first)):
            try: reason = self.post(saved,env,phone["token"],body)
            except httpx.HTTPError as error:
                print("Alert not sent",type(error).__name__,flush=True)
                self.client = None
                return False
            if reason=="ok":
                self.problem = None
                if phone.get("env")!=env: self.db("HSET",PHONES,spot,json.dumps(dict(phone,env=env)))
                return True
            if reason!="BadDeviceToken": break
        print("Alert refused",reason,flush=True)
        if reason in ("BadDeviceToken","Unregistered","ExpiredToken"):
            self.db("HDEL",PHONES,spot)
            return True
        if reason in ("InvalidProviderToken","ExpiredProviderToken","MissingProviderToken"): self.problem, self.pass_ = "key", None
        return False

    # Watching
    def recall(self):
        if self.memory is None:
            row = self.db("HGET",KEPT,"memory")
            self.memory = json.loads(row) if row else {}
        return self.memory

    def rules(self):
        row = self.db("HGET",KEPT,"rules")
        return json.loads(row) if row else {}

    def phones(self):
        rows = self.db("HGETALL",PHONES) or []
        return {spot:json.loads(row) for spot,row in zip(rows[::2],rows[1::2])}

    def check(self):
        wanted = {k for p in self.phones().values() for k in p["wants"]}
        seen = self.read(wanted) if wanted else None
        with self.lock:
            now, phones = time.time(), self.phones()
            if wanted:
                new, found = decide(self.recall(),seen,self.rules(),now)
                # Written down before sending, so a restart can't send the same alert twice.
                if new!=self.memory:
                    self.db("HSET",KEPT,"memory",json.dumps(new))
                    self.memory = new
                self.queue += [(spot,a) for a in found for spot,p in phones.items() if a["kind"] in p["wants"]]
                self.queue = [(spot,a) for spot,a in self.queue if now-a["at"]<2*3600 and not self.send(spot,a)]
            self.checked = time.time()

    def loop(self):
        while True:
            try: self.check()
            except Exception as error: print("Alert check",type(error).__name__,flush=True)
            time.sleep(EVERY)

    def start(self):
        if self.going.is_set(): return
        with self.lock:
            if self.going.is_set(): return
            self.going.set()
        threading.Thread(target=self.loop,daemon=True).start()

    # Settings
    def page(self, owner, token, sensors):
        rules, spot = self.rules(), self.spot(token)
        row = self.db("HGET",PHONES,spot) if spot else None
        info = {"ready":bool(self.vault.token("apple")),"problem":self.problem,"wants":json.loads(row)["wants"] if row else None,
                "checked":round(time.time()-self.checked) if self.checked else None,
                "sensors":[dict(rules.get(n) or start_rule(n),name=n) for n in sensors]}
        if owner: info["phones"] = len(self.phones())
        return info

    @staticmethod
    def spot(token):
        ok = isinstance(token,str) and re.fullmatch("[0-9a-f]{64,200}",token)
        return hashlib.sha256(token.encode()).hexdigest()[:32] if ok else None

    def step(self, ask, ident, owner, sensors):
        """One request from the Alerts page. Returns a result word."""
        step, spot = ask.get("step"), self.spot(ask.get("phone"))
        if step in ("phone","off","test") and not spot: return "phone"
        if step=="phone":
            wants = [k for k in KINDS if k in (ask.get("wants") or [])]
            row = self.db("HGET",PHONES,spot)
            if not row and len(self.phones())>=20: return "full"
            self.db("HSET",PHONES,spot,json.dumps({"token":ask["phone"],"ident":ident,"wants":wants,"env":json.loads(row).get("env") if row else None}))
            return "ok"
        if step=="off":
            self.db("HDEL",PHONES,spot)
            return "ok"
        if step=="test":
            if not self.vault.token("apple"): return "setup"
            if not self.vault.allowed("test "+spot): return "wait"
            sent = self.send(spot,{"kind":"test","title":"MHome alerts are working","body":"This is a test. Everything at home is fine.","page":"home"})
            return "ok" if sent and self.db("HGET",PHONES,spot) else "failed"
        if not owner: return "owner"
        if step=="rule":
            name, above = ask.get("name"), ask.get("above")
            if name not in sensors or type(ask.get("on")) is not bool or type(above) not in (int,float) or not -40<=above<=150: return "number"
            with self.lock: self.db("HSET",KEPT,"rules",json.dumps(dict(self.rules(),**{name:{"on":ask["on"],"above":round(above,1)}})))
            return "ok"
        if step=="key":
            if not self.vault.allowed("apple"): return "wait"
            return self.connect(ask.get("key"),ask.get("id"),ask.get("team"))
        if step=="forget":
            self.forget()
            return "ok"
        return "failed"
