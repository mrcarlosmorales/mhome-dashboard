import base64, hmac, json, os, ssl, threading, time, traceback
import certifi, secrets
pair_lock = threading.Lock()
pending = {}

def sign(key, value):
    return hmac.digest(key.encode(), b"read-watts:"+value, "sha256").hex()

def valid_reader(key, token):
    if len(token)!=97 or token[32:33]!=b".": return False
    return (hmac.compare_digest(sign(key,token[:32]).encode(),token[33:])
            and int(token[:8],16)>time.time())

import sense_energy.senseable as api
from websocket import create_connection

# Require certificate verification on legacy monitors too.
def secure_connection(url, **kwargs):
    kwargs["sslopt"] = {"cert_reqs": ssl.CERT_REQUIRED, "check_hostname": True,
                        "ca_certs": certifi.where()}
    return create_connection(url, **kwargs)

api.create_connection = secure_connection
lock = threading.Lock()
client = None
next_read = 0
reading = None
sense_state = "unavailable"
# How long an old reading may stand in while a service isn't answering. It is always shown with its time.
KEEP = 1800
sense_last = {"watts":None,"at":0,"live":None,"misses":0}

import logins
from sense_energy.sense_exceptions import SenseMFARequiredException
vault = logins.Vault(lambda *a:db(*a))

# These connect with a key the owner makes. The keys used to be kept in Render, under these names.
RENDER_KEYS = {"unifi":("UNIFI_API_KEY",),"mocreo":("MOCREO_API_KEY","MOCREO_ASSET_ID"),"lights":("TUYA_LIGHTS",)}
copy_lock, copy_tried = threading.Lock(), {}

def render_key(name):
    """The copy in Render, or None if it isn't there or isn't complete."""
    values=[(os.getenv(k) or "").strip() for k in RENDER_KEYS[name]]
    if not all(values): return None
    if name=="unifi": return values[0]
    if name=="mocreo": return {"key":values[0],"home":values[1]}
    try: cfg=json.loads(values[0])
    except ValueError: return None
    whole=isinstance(cfg,dict) and isinstance(cfg.get("lights"),dict) and all(isinstance(cfg.get(k),str) for k in ("client","secret"))
    return cfg if whole else None

def service_key(name):
    """The saved key. One that is still only in Render is copied into the encrypted store first."""
    backup=render_key(name)
    try:
        saved=vault.token(name)
        if saved or not backup: return saved
        copy_key(name,backup)
    except Exception as error:
        print("Saved key",name,type(error).__name__,flush=True)
        if not backup: raise
    return backup

def copy_key(name, backup):
    with copy_lock:
        if time.monotonic()-copy_tried.get(name,-999)<60: return
        copy_tried[name]=time.monotonic()
        vault.save(name,backup,True)
        # Read it back, so the owner is never told to delete the only good copy.
        print("Key copied from Render",name,vault.token(name,True)==backup,flush=True)

def in_render(name):
    """Whether a password or key is still kept in Render, from before MHome could do without it."""
    if name in RENDER_KEYS: return any(os.getenv(k) for k in RENDER_KEYS[name])
    return bool(os.getenv(name.upper()+"_EMAIL") and os.getenv(name.upper()+"_PASSWORD"))

def saved_login(name, fresh=False):
    try: return vault.token(name,fresh)
    except Exception as error:
        print("Saved login",name,type(error).__name__,flush=True)
        # With a password to fall back on, a database problem doesn't stop the readings.
        if in_render(name): return None
        raise

def set_up(name):
    if name in RENDER_KEYS:
        try: return bool(service_key(name)) or vault.record(name) is not None
        except Exception: return True
    if in_render(name): return True
    try: return vault.record(name) is not None
    except Exception: return True

class SenseLogin(api.Senseable):
    """Saves each renewed connection, because Sense replaces it every time."""
    fresh = False
    def _set_auth_data(self, data):
        super()._set_auth_data(data)
        if getattr(self,"sense_monitor_id",None): self.remember()
    def set_monitor_id(self, monitor):
        super().set_monitor_id(monitor)
        if self.fresh: self.remember()
    def remember(self):
        try: vault.save("sense",{"access":self.sense_access_token,"user":self.sense_user_id,"device":self.device_id,
                                 "refresh":self.refresh_token,"monitor":self.sense_monitor_id},self.fresh)
        except Exception as error: print("Saving Sense",type(error).__name__,flush=True)
        self.fresh = False
    def renew_auth(self):
        try: super().renew_auth()
        except api.SenseAuthenticationException as error:
            if any(code in str(error) for code in ("400","401","403")): raise logins.NotConnected()
            raise

def sense_from(saved):
    made = SenseLogin()
    made.rate_limit = 25
    made.load_auth(saved["access"],saved["user"],saved["device"],saved["refresh"])
    made.set_monitor_id(saved["monitor"])
    return made

def sense_with_password(email, password):
    made = SenseLogin()
    made.rate_limit = 25
    made.fresh = True
    made.authenticate(email,password)
    return made

def sense_read():
    global client
    tried = None
    for again in (False,True):
        if client is None:
            saved = saved_login("sense",again)
            # Another copy of the service may have just renewed it, as during a deploy.
            if saved and saved["refresh"]!=tried: client = sense_from(saved)
            elif in_render("sense"): client = sense_with_password(os.environ["SENSE_EMAIL"],os.environ["SENSE_PASSWORD"])
            else: raise logins.NotConnected()
        try:
            client.update_realtime()
            return round(client._realtime["w"])
        except logins.NotConnected:
            tried, client = client.refresh_token, None
    if in_render("sense"):
        client = sense_with_password(os.environ["SENSE_EMAIL"],os.environ["SENSE_PASSWORD"])
        client.update_realtime()
        return round(client._realtime["w"])
    raise logins.NotConnected()

def current():
    global client, next_read, reading, sense_state
    with lock:
        if time.monotonic() >= next_read:
            try:
                reading, sense_state = sense_read(), "ok"
                sense_last.update(watts=reading,at=int(time.time()),misses=0,live=None)
                next_read = time.monotonic() + 28
            except Exception as error:
                print("Sense check",type(error).__name__,flush=True)
                client = reading = None
                sense_state = "connect" if isinstance(error,logins.NotConnected) and set_up("sense") else "unavailable"
                if sense_state=="connect": sense_last["watts"] = None
                sense_last["misses"] += 1
                next_read = time.monotonic() + (300 if sense_state=="connect" else (30,60,120)[sense_last["misses"]-1] if sense_last["misses"]<4 else 300)
        return reading

def sense_kept():
    """The last reading, while Sense isn't answering. None once it is too old to be useful."""
    if reading is None and sense_state=="unavailable" and sense_last["watts"] is not None and time.time()-sense_last["at"]<KEEP:
        return {"watts":sense_last["watts"],"at":sense_last["at"]}

import requests


periods = {"Echo Show":0, "Mac":90, "iPhone":90, "Tesla":30, "Other":30}
registry = "mhome:devices:v1"

def db(*args):
    url = os.environ["UPSTASH_REDIS_REST_URL"].rstrip("/")
    if not url.startswith("https://") or not url.endswith(".upstash.io"):
        raise ValueError("Invalid database host")
    # Repeating one of these can't do anything twice, so one lost reply is tried again.
    for again in (args[0] in ("HGET","HGETALL","HSET","HDEL","LRANGE"),False):
        try:
            response = requests.post(url,headers={"Authorization":"Bearer "+os.environ["UPSTASH_REDIS_REST_TOKEN"]},
                                     json=list(args),timeout=5,allow_redirects=False)
            if not again or response.status_code<500: break
        except requests.RequestException:
            if not again: raise
        time.sleep(.3)
    response.raise_for_status()
    return response.json()["result"]

def identifier(key, token):
    return hmac.digest(key.encode(),b"device:"+token,"sha256").hex()[:32]

def device_type(ua):
    for keyword,kind in [("Tesla","Tesla"),("iPhone","iPhone"),("Silk/","Echo Show"),("Macintosh","Mac")]:
        if keyword in ua: return kind
    return "Other"

def register(key,token,kind,created,user=None):
    days = 30 if user else periods[kind]
    data = dict(kind=kind,created=created,expires=created+86400*days if days else 0)
    if user: data["user"] = user
    db("HSETNX",registry,identifier(key,token),json.dumps(data))

def permitted(key,token,ua):
    if len(token)==64:
        if not hmac.compare_digest(token[32:],sign(key,b"reader:"+token[:32]).encode()[:32]): return False
    elif len(token)!=97 or not hmac.compare_digest(token[33:],sign(key,token[:32]).encode()): return False
    ident = identifier(key,token)
    row = db("HGET",registry,ident)
    # Existing 30-day signed tokens migrate once. Never replace a revoked record.
    if row is None and valid_reader(key,token):
        register(key,token,device_type(ua),int(token[:8],16)-30*86400)
        row = db("HGET",registry,ident)
    if not row: return False
    record = json.loads(row)
    if record.get("revoked") or (record["expires"] and record["expires"]<=time.time()): return False
    note_seen(ident)
    return True

# Keep this the same as the version in settings.html, so About can tell when Render needs a deploy.
VERSION = "1.21.0"

def owner_login(key,token):
    """Whether this login belongs to an owner. Paired displays have no person, so they never do."""
    row=db("HGET",registry,identifier(key,token))
    record=json.loads(row) if row else {}
    user=people.row(accounts.USERS,record["user"]) if record.get("user") and not record.get("revoked") else None
    return bool(user) and user["role"]=="owner"

CONFIRM_SECONDS = 900
def just_logged_in(key,token):
    """Whether this login was made with a passkey in the last few minutes. The app confirms this way."""
    row=db("HGET",registry,identifier(key,token))
    record=json.loads(row) if row else {}
    return bool(record.get("user")) and not record.get("revoked") and 0<=time.time()-record.get("created",0)<CONFIRM_SECONDS

def confirmed(key,token,proof):
    """Connecting or disconnecting a service needs a fresh Face ID or passkey, not just an open screen."""
    if just_logged_in(key,token): return True
    user=people.owner(key,proof.encode("ascii","ignore")) if isinstance(proof,str) else None
    row=db("HGET",registry,identifier(key,token))
    return bool(user) and bool(row) and json.loads(row).get("user")==user

def connections():
    """How each service is doing. No logins, keys or IDs."""
    if unifi_ready(): unifi_live.start()
    if mocreo_ready(): mocreo_live.start()
    if set_up("ecobee"): climate_live.start()
    if set_up("lg"): lg_live.start()
    if set_up("tesla"): tesla_live.start()
    if set_up("govee"): govee_live.start()
    climate=climate_live.get(1) if set_up("ecobee") else {}
    extra=govee_lights.list()
    if set_up("govee"): leak_alerts.start()
    appliances=lg_live.get(1) if set_up("lg") else {}
    def service(ready,row,**more): return dict(more,state=row.get("state","unavailable") if ready else "off",**({"old":row["old"]} if ready and row.get("old") else {}))
    watts,lights,heater=current(),light_data(),rheem_data()
    net=unifi_live.get(1) if unifi_ready() else {}
    temps=mocreo_live.get(1) if mocreo_ready() else {}
    sensors=temps.get("list") or []
    fans=fans_data() or {}
    kept=sense_kept()
    return {
        "sense":service(set_up("sense"),{"state":"ok","old":kept["at"]} if kept else {"state":"ok" if watts is not None else sense_state},watts=kept["watts"] if kept else watts),
        "rheem":service(heater is not None,heater or {}),
        "ecobee":service(set_up("ecobee"),climate,total=len(climate.get("list") or [])),
        "lg":service(set_up("lg"),appliances,total=len(appliances.get("list") or []),alerts=lg_alerts.state),
        "tesla":tesla_facts(service),
        "govee":service(set_up("govee"),govee_live.get(1) if set_up("govee") else {},total=len(extra),known=sum(x["on"] is not None for x in extra),
            leaks={"live":leak_alerts.live,"total":len(leak_alerts.list())},lights=[x["name"] for x in extra],roof=next((x["name"] for x in extra if x["roof"]),"")),
        "unifi":service(unifi_ready(),net,isp=net.get("isp")),
        "mocreo":service(mocreo_ready(),temps,total=len(sensors),offline=sum(s.get("online") is False for s in sensors)),
        "lights":service(set_up("lights"),{"state":"ok" if any(x["on"] is not None for x in lights) else "unavailable"},
                         total=len(lights),known=sum(x["on"] is not None for x in lights),live=connected.is_set()),
        "fans":service(bool(fans),{"state":"ok"},total=len(fans.get("list") or []),seen=fans.get("seen")),
    }

def reader_token(key):
    nonce=secrets.token_hex(16)
    return nonce+sign(key,b"reader:"+nonce.encode())[:32]

last_seen = {}
def note_seen(ident):
    # Record use at most once an hour to save database commands.
    now=time.time()
    if now-last_seen.get(ident,0)<3600: return
    last_seen[ident]=now
    db("HSET","mhome:seen:v1",ident,int(now))

def open_session(key,user,kind):
    token=reader_token(key)
    register(key,token.encode(),kind,int(time.time()),user)
    return token

def close_sessions(user):
    rows=db("HGETALL",registry)
    for ident,row in zip(rows[::2],rows[1::2]):
        record=json.loads(row)
        if record.get("user")==user and not record.get("revoked"):
            db("HSET",registry,ident,json.dumps(dict(record,revoked=True)))

def close_session(key,token):
    # Log out only a genuine login session. Paired displays are removed by the owner.
    if len(token)!=64 or not hmac.compare_digest(token[32:],sign(key,b"reader:"+token[:32]).encode()[:32]): return
    ident=identifier(key,token)
    row=db("HGET",registry,ident)
    if row and json.loads(row).get("user"): db("HSET",registry,ident,json.dumps(dict(json.loads(row),revoked=True)))

import accounts
people = accounts.Accounts(lambda *a:db(*a),open_session,close_sessions,close_session,device_type)

def site(env):
    origin=env.get("HTTP_ORIGIN","")
    return origin if origin in accounts.ORIGINS else accounts.ORIGINS[0]

ROUTES = ("/sense","/events","/internet","/unifi","/energy","/water","/light","/govee","/leaks","/laundry","/tesla","/fans","/climate","/temps","/login","/connections","/lights","/code","/pair","/devices","/revoke")+accounts.PATHS
HERE = os.path.dirname(os.path.abspath(__file__))

def application(env,start):
    try: return handle(env,start)
    except Exception as error:
        # What kind of error and where, never its message, which could hold something private.
        spot=traceback.extract_tb(error.__traceback__)[-1:]
        ours=[f for f in traceback.extract_tb(error.__traceback__) if os.path.dirname(os.path.abspath(f.filename))==HERE] or spot
        print("Error",env.get("PATH_INFO") if env.get("PATH_INFO") in ROUTES else "other",type(error).__name__,
              " < ".join(os.path.basename(f.filename)+":"+str(f.lineno) for f in reversed(ours[-3:])),flush=True)
        start("503 Service Unavailable",[("Cache-Control","no-store"),("Access-Control-Allow-Origin",site(env)),("Vary","Origin")])
        return [b'{}']

def handle(env,start):

    def reply(status, data=None):
        start(status, [("Content-Type","application/json"),("Cache-Control","no-store"),
                       ("Access-Control-Allow-Origin",site(env)),("Vary","Origin"),
                       ("Access-Control-Allow-Headers","Authorization"),
                       ("Access-Control-Allow-Methods","GET, POST, OPTIONS")])
        return [json.dumps(data).encode() if data is not None else b""]
    path = env["PATH_INFO"]
    if path not in ROUTES:
        return reply("404 Not Found")
    if env["REQUEST_METHOD"] == "OPTIONS":
        return reply("204 No Content")
    key = os.getenv("DASHBOARD_KEY","")
    if len(key)<20: return reply("503 Service Unavailable")
    header = env.get("HTTP_AUTHORIZATION","").encode()
    token = header[7:] if header.startswith(b"Bearer ") else b""
    master = admin = hmac.compare_digest(token,key.encode())
    if path in accounts.PATHS:
        if env["REQUEST_METHOD"]!="POST": return reply("405 Method Not Allowed")
        size=int(env.get("CONTENT_LENGTH") or 0)
        if not 0<=size<=16384: return reply("413 Content Too Large")
        me=people.owner(key,token) if path in accounts.ADMIN and not master else None
        return reply(*people.handle(path,key,token,master,me,env["wsgi.input"].read(size).decode("utf-8","replace"),
                                    env.get("HTTP_USER_AGENT",""),site(env)))
    if path=="/govee":
        # The page for one Govee light. Anyone who can see the dashboard can use it, as with switching.
        if env["REQUEST_METHOD"]!="POST": return reply("405 Method Not Allowed")
        if not master and not permitted(key,token,env.get("HTTP_USER_AGENT","")): return reply("401 Unauthorized")
        size=int(env.get("CONTENT_LENGTH") or 0)
        if not 0<size<=4096: return reply("413 Content Too Large")
        try: ask=json.loads(env["wsgi.input"].read(size))
        except ValueError: ask=None
        if not isinstance(ask,dict) or not isinstance(ask.get("light"),str): return reply("400 Bad Request")
        return reply("200 OK",govee_page(ask))
    if path=="/tesla" and "state=" in env.get("QUERY_STRING",""):
        # Tesla sends the owner's browser back here. The one-time state proves an owner started it.
        if env["REQUEST_METHOD"]!="GET": return reply("405 Method Not Allowed")
        return tesla_back(start,env.get("QUERY_STRING",""))
    if path=="/leaks":
        # Anyone who can see a leak warning can say it has been dealt with.
        if env["REQUEST_METHOD"]!="POST": return reply("405 Method Not Allowed")
        if not master and not permitted(key,token,env.get("HTTP_USER_AGENT","")): return reply("401 Unauthorized")
        try: ask=json.loads(env["wsgi.input"].read(min(512,int(env.get("CONTENT_LENGTH") or 0))))
        except ValueError: ask=None
        if not isinstance(ask,dict) or not isinstance(ask.get("id"),str): return reply("400 Bad Request")
        why=leak_alerts.dry(ask["id"],ask.get("at"))
        return reply("200 OK",{"ok":not why,"why":why,"leaks":leaks_now()})
    if path=="/light":
        if env["REQUEST_METHOD"]!="POST": return reply("405 Method Not Allowed")
        # Anyone who can see the dashboard can switch the lights.
        if not master and not permitted(key,token,env.get("HTTP_USER_AGENT","")): return reply("401 Unauthorized")
        try: ask=json.loads(env["wsgi.input"].read(min(512,int(env.get("CONTENT_LENGTH") or 0))))
        except ValueError: ask=None
        if not isinstance(ask,dict) or type(ask.get("light")) is not int or type(ask.get("on")) is not bool:
            return reply("400 Bad Request")
        if ask.get("via")=="govee": why=govee_lights.switch(ask.get("name"),ask["on"])
        else: why=switch_light(ask["light"],ask.get("name"),ask["on"])
        if not why: announce()
        return reply("200 OK",{"ok":not why,"why":why,"lights":all_lights()})
    if path=="/fans" and env["REQUEST_METHOD"]=="POST":
        # Bond only answers on the home Wi-Fi, so the MHome app passes along what it read there.
        if not master and not permitted(key,token,env.get("HTTP_USER_AGENT","")): return reply("401 Unauthorized")
        size=int(env.get("CONTENT_LENGTH") or 0)
        if not 0<size<=8192: return reply("413 Content Too Large")
        try: fans=clean_fans(json.loads(env["wsgi.input"].read(size)))
        except ValueError: fans=None
        if fans is None: return reply("400 Bad Request")
        fans_data()
        return reply("200 OK",{"fans":save_fans(fans)})
    if path=="/lights":
        # Choosing which lights appear. Only an owner can see the list or change it.
        if not master:
            if not permitted(key,token,env.get("HTTP_USER_AGENT","")): return reply("401 Unauthorized")
            if not owner_login(key,token): return reply("403 Forbidden")
        if env["REQUEST_METHOD"]=="GET": return reply("200 OK",light_choices(key))
        if env["REQUEST_METHOD"]!="POST": return reply("405 Method Not Allowed")
        size=int(env.get("CONTENT_LENGTH") or 0)
        if not 0<size<=4096: return reply("413 Content Too Large")
        try: ask=json.loads(env["wsgi.input"].read(size))
        except ValueError: ask=None
        why=choose_lights(key,ask.get("lights") if isinstance(ask,dict) else None)
        if not why: announce()
        return reply("200 OK",{"ok":not why,"why":why})
    if path=="/login":
        # Logging in to, or disconnecting, one of the services. Only an owner can.
        if env["REQUEST_METHOD"]!="POST": return reply("405 Method Not Allowed")
        if not master:
            if not permitted(key,token,env.get("HTTP_USER_AGENT","")): return reply("401 Unauthorized")
            if not owner_login(key,token): return reply("403 Forbidden")
        size=int(env.get("CONTENT_LENGTH") or 0)
        if not 0<size<=2048: return reply("413 Content Too Large")
        try: ask=json.loads(env["wsgi.input"].read(size))
        except ValueError: ask=None
        ask=ask if isinstance(ask,dict) else {}
        if not master and ask.get("step") in ("login","code","disconnect") and not confirmed(key,token,ask.get("confirm")):
            return reply("200 OK",{"result":"confirm"})
        result=login_step(ask)
        if result.startswith(tesla.SIGN_IN): return reply("200 OK",{"result":"open","url":result})
        return reply("200 OK",{"result":result})
    if path not in ("/sense","/events","/internet","/unifi","/energy","/water","/fans","/climate","/laundry","/tesla","/temps","/connections"):
        if env["REQUEST_METHOD"]!="POST": return reply("405 Method Not Allowed")
        if path!="/pair" and not admin:
            admin=bool(people.owner(key,token))
            if not admin: return reply("401 Unauthorized")
        arg=env["wsgi.input"].read(min(128,int(env.get("CONTENT_LENGTH") or 0))).decode()
        if path=="/devices":
            rows=db("HGETALL",registry)
            devices=[dict(json.loads(row),id=ident) for ident,row in zip(rows[::2],rows[1::2])]
            seen=db("HGETALL","mhome:seen:v1")
            seen=dict(zip(seen[::2],seen[1::2]))
            return reply("200 OK",{"devices":[dict(d,seen=int(seen.get(d["id"],0))) for d in devices]})
        if path=="/revoke":
            row=db("HGET",registry,arg)
            if not row: return reply("404 Not Found")
            db("HSET",registry,arg,json.dumps(dict(json.loads(row),revoked=True)))
            return reply("200 OK",{"ok":True})
        with pair_lock:
            if path=="/code":
                if not admin: return reply("401 Unauthorized")
                code = f"{secrets.randbelow(1000000):06}"
                if arg and arg not in periods: return reply("400 Bad Request")
                pending.update(kind=arg,code=code.encode(),until=time.monotonic()+300,tries=5)
                return reply("200 OK",{"code":code})
            if pending.get("tries",0)>0 and time.monotonic()<pending["until"]:
                pending["tries"]-=1
                if hmac.compare_digest(token,pending["code"]):
                    kind=pending["kind"] or device_type(env.get("HTTP_USER_AGENT",""))
                    pending.clear()
                    reader=reader_token(key)
                    register(key,reader.encode(),kind,int(time.time()))
                    return reply("200 OK",{"token":reader})
            return reply("401 Unauthorized")
    if env["REQUEST_METHOD"]!="GET": return reply("405 Method Not Allowed")
    if not admin and not permitted(key,token,env.get("HTTP_USER_AGENT","")):
        return reply("401 Unauthorized")
    start_channel()
    if path=="/events":
        return stream(start,token,key,env.get("HTTP_USER_AGENT",""),site(env))
    if path=="/energy": return reply("200 OK",energy_page(env.get("QUERY_STRING","")))
    if path=="/water": return reply("200 OK",water_page())
    if path=="/fans": return reply("200 OK",{"fans":fans_data()})
    if path=="/climate": return reply("200 OK",{"climate":climate_live.get(12) if set_up("ecobee") else {"state":"off"}})
    if path=="/laundry":
        # The refrigerator page also shows the owner's own sensors in a fridge or freezer, found by their names.
        inside=[s for s in (mocreo_live.get(1) if mocreo_ready() else {}).get("list") or [] if re.search("fridge|freezer|refrigerator",str(s.get("name")),re.I)]
        return reply("200 OK",{"lg":lg_live.get(12) if set_up("lg") else {"state":"off"},
                               "inside":[{k:s.get(k) for k in ("name","temp","online","seen")} for s in inside]})
    if path=="/tesla": return reply("200 OK",{"tesla":tesla_live.get(12) if set_up("tesla") else {"state":"off"}})
    if path=="/temps": return reply("200 OK",temps_page(env.get("QUERY_STRING","")))
    if path=="/internet":
        return reply("200 OK",internet_page(env.get("QUERY_STRING","")))
    if path=="/unifi": return reply("200 OK",unifi_page())
    if path=="/connections":
        owner,services=admin or owner_login(key,token),connections()
        if owner:
            for name in LOGINS: services[name].update(login_facts(name))
            services["lights"]["ends"]=plan_end()
        return reply("200 OK",{"owner":owner,"services":services,"version":VERSION,"confirmed":owner and (admin or just_logged_in(key,token))})
    # Start the UniFi reading first so it runs while Sense and lights are read.
    if unifi_ready():
        unifi_live.start()
        unifi_clients.start()
    if mocreo_ready(): mocreo_live.start()
    if set_up("ecobee"): climate_live.start()
    if set_up("lg"): lg_live.start()
    if set_up("tesla"): tesla_live.start()
    if set_up("govee"): govee_live.start()
    watts, lights, rheem = current(), light_data(), rheem_data()
    govee_state=govee_live.get(1) if set_up("govee") else None
    return reply("200 OK", {"watts":watts,"kept":sense_kept(),"govee":govee_state,"sense":"ok" if watts is not None else sense_state if set_up("sense") else "off","lights":lights+govee_lights.list(),"smart":set_up("lights"),"control":True,"plan":plan_end(),"leaks":leaks_now(),"rheem":rheem,"fans":fans_data(),
                            "internet":unifi_live.get(1) if unifi_ready() else None,
                            "unifi":unifi_summary(),
                            "temps":mocreo_live.get(1) if mocreo_ready() else None,
                            "climate":climate_live.get(1) if set_up("ecobee") else None,
                            "tesla":tesla_live.get(1) if set_up("tesla") else None,
                            "lg":lg_live.get(1) if set_up("lg") else None})

# The last fan reading the app passed along. It is kept in the database so a restart doesn't lose it.
fans_key = "mhome:fans:v1"
fans_lock = threading.Lock()
fans_state = {"value":None,"saved":None,"wrote":-999,"tried":-999}

def clean_fans(ask):
    """Keep only the expected fields. Returns None if the reading doesn't look right."""
    rows=ask.get("fans") if isinstance(ask,dict) else None
    if not isinstance(rows,list) or len(rows)>20: return None
    fans=[]
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("name"),str): return None
        fan={k:" ".join(str(row.get(k) or "").split())[:40] for k in ("name","room")}
        fan["name"]=fan["name"] or "Fan"
        for k in ("on","light","breeze"): fan[k]=row.get(k) if isinstance(row.get(k),bool) else None
        for k in ("speed","top"): fan[k]=row.get(k) if type(row.get(k)) is int and 0<=row[k]<=100 else None
        # The buttons Bond has for this fan. Older versions of the app don't send them.
        names=row.get("buttons")
        if isinstance(names,list): fan["buttons"]=[n for n in names[:40] if isinstance(n,str) and re.fullmatch("[A-Za-z0-9 ]{1,20}",n)]
        fans.append(fan)
    return fans

def fans_data():
    with fans_lock:
        now=time.monotonic()
        if fans_state["value"] is None and now-fans_state["tried"]>60:
            fans_state["tried"]=now
            try:
                row=db("HGET",fans_key,"home")
                if row: fans_state["value"]=json.loads(row)
                else: fans_state["tried"]=float("inf")
            except Exception as error: print("Fans read",type(error).__name__,flush=True)
        return fans_state["value"]

def save_fans(fans):
    with fans_lock:
        now=time.monotonic()
        # A reading without buttons, as when the app has just opened, keeps the ones already known.
        before={f["name"]:f["buttons"] for f in (fans_state["value"] or {}).get("list",[]) if "buttons" in f}
        fans=[dict(f,buttons=before[f["name"]]) if "buttons" not in f and f["name"] in before else f for f in fans]
        value=fans_state["value"]={"list":fans,"seen":int(time.time())}
        # Save changes, but at most every 10 seconds, and otherwise every 5 minutes, to save database commands.
        since=now-fans_state["wrote"]
        if since>(10 if fans!=fans_state["saved"] else 300):
            fans_state["wrote"]=now
            try:
                db("HSET",fans_key,"home",json.dumps(value))
                fans_state["saved"]=fans
            except Exception as error: print("Fans save",type(error).__name__,flush=True)
        return value

# Only read and switch the lights the owner chose.
import hashlib
import re
from urllib.parse import quote
lamp_lock = threading.Lock()
lamp_cache = []
lamp_next = token_until = 0
tuya_token = ""
status_only = False

lamp_codes = {}
lamp_ids = []
lamp_times = {}
lamp_good = {"at":float("-inf"),"misses":0}
switched = []

class LightDenied(ValueError): pass
class LightRefused(ValueError):
    """Tuya answered, but said no."""

def tuya_get(cfg, path, token="", command=None):
    # Everything is a GET except the one on or off command sent by switch_light.
    body = json.dumps(command).encode() if command else b""
    stamp = str(int(time.time()*1000))
    signed = cfg["client"] + token + stamp + ("POST" if command else "GET") + "\n" + hashlib.sha256(body).hexdigest() + "\n\n" + path
    headers = {"client_id":cfg["client"],"t":stamp,"sign_method":"HMAC-SHA256",
               "sign":hmac.digest(cfg["secret"].encode(),signed.encode(),"sha256").hex().upper()}
    if token: headers["access_token"]=token
    if command:
        headers["Content-Type"]="application/json"
        response = requests.post("https://openapi.tuyaus.com"+path,headers=headers,data=body,timeout=8,allow_redirects=False)
    else: response = requests.get("https://openapi.tuyaus.com"+path,headers=headers,timeout=5,allow_redirects=False)
    data = response.json()
    if not data.get("success"):
        print("Lighting API", "status" if token else "auth",str(data.get("code"))[:8],flush=True)
        if command and data.get("code")==1106: raise LightDenied()
        raise LightRefused(data.get("code"))
    return data["result"]

def lamp_code(row):
    if row.get("online") is False: return None
    values = {x["code"]:x.get("value") for x in row.get("status",[])}
    return next((code for code in ("switch_led","switch_1","switch","switch_led_1") if isinstance(values.get(code),bool)),None)

def lamp_state(row):
    code = lamp_code(row)
    return next(x["value"] for x in row["status"] if x["code"]==code) if code else None

# The owner can choose the lights in Settings. Until then the ones saved with the key are used.
LIGHT_KINDS = {"kg","tgkg","tgq","dj","dd","dc","xdd","fwd","tyndj"}
MAX_LIGHTS = 10
lamps_key = "mhome:lights:v1"
lamps_chosen = {"value":None,"tried":-999}

def lamp_config():
    cfg=dict(service_key("lights") or {})
    if not cfg: raise ValueError("No key")
    now=time.monotonic()
    if lamps_chosen["value"] is None and now-lamps_chosen["tried"]>60:
        lamps_chosen["tried"]=now
        try:
            row=db("HGET",lamps_key,"home")
            if row: lamps_chosen["value"]=json.loads(row)
            else: lamps_chosen["tried"]=float("inf")
        except Exception as error: print("Light choices",type(error).__name__,flush=True)
    if lamps_chosen["value"]: cfg["lights"]=lamps_chosen["value"]
    return cfg

# Tuya's free plan has to be renewed, and its service doesn't tell MHome when it ends. The owner saves the date.
plan_key = "mhome:plan:v1"
plan_saved = {"value":None,"tried":-999}

def plan_end():
    """The day the free plan ends, or "" if that can't be read right now."""
    if not set_up("lights"): return ""
    now=time.monotonic()
    if plan_saved["value"] is None and now-plan_saved["tried"]>60:
        plan_saved["tried"]=now
        try: plan_saved["value"]=db("HGET",plan_key,"tuya") or "2027-01-28"
        except Exception as error: print("Plan date",type(error).__name__,flush=True)
    return plan_saved["value"] or ""

def save_plan(day):
    """Save the new end date. Returns why it couldn't, or None."""
    try: left=(date.fromisoformat(day)-date.today()).days if re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}",day) else -1
    except (TypeError,ValueError): left=-1
    # A renewal always ends later than today. More than two years is a slip of the keyboard.
    if not 0<left<=731: return "date"
    db("HSET",plan_key,"tuya",day)
    plan_saved["value"]=day

def light_ref(key, ident):
    # Stands in for the real device ID, which never leaves the server.
    return hmac.digest(key.encode(),b"light:"+ident.encode(),"sha256").hex()[:24]

def linked_lights():
    """Every light and wall switch in the linked Smart Life account. Plugs and other devices are left out."""
    light_data()
    with lamp_lock:
        cfg=lamp_config()
        return cfg["lights"],account_lights(cfg,tuya_token)

def account_lights(cfg, token):
    found,after={},""
    for _ in range(6):
        page=tuya_get(cfg,"/v1.0/iot-01/associated-users/devices?"+("last_row_key="+quote(after,safe="")+"&" if after else "")+"size=50",token)
        for row in page.get("devices") or []:
            ident=str(row.get("id",""))
            if row.get("category") in LIGHT_KINDS and re.fullmatch("[a-zA-Z0-9]{18,26}",ident) and lamp_code(dict(row,online=True)):
                found[ident]={"name":" ".join(str(row.get("name") or "Light").split())[:30],"online":row.get("online") is not False}
        after=page.get("last_row_key") or ""
        if not page.get("has_more") or not after: break
    return found

def light_choices(key):
    try: chosen,found=linked_lights()
    except Exception as error:
        print("Light list",type(error).__name__,flush=True)
        return {"state":"unavailable"}
    rows=[dict(ref=light_ref(key,i),name=n,on=True,online=found.get(i,{}).get("online",False)) for i,n in chosen.items()]
    rows+=[dict(ref=light_ref(key,i),name=d["name"],on=False,online=d["online"]) for i,d in found.items() if i not in chosen]
    return {"state":"ok","max":MAX_LIGHTS,"lights":rows}

def choose_lights(key, rows):
    """Save which lights appear, in order. Returns why it couldn't, or None."""
    global lamp_next
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_LIGHTS: return "count"
    try: chosen,found=linked_lights()
    except Exception as error:
        print("Light list",type(error).__name__,flush=True)
        return "failed"
    known={light_ref(key,i):i for i in {**found,**chosen}}
    new={}
    for row in rows:
        name=" ".join(row["name"].split()) if isinstance(row,dict) and isinstance(row.get("name"),str) else ""
        ident=known.get(row.get("ref")) if isinstance(row,dict) and isinstance(row.get("ref"),str) else None
        if not ident or ident in new: return "changed"
        if not 1<=len(name)<=30 or name in new.values(): return "name"
        new[ident]=name
    try: db("HSET",lamps_key,"home",json.dumps(new))
    except Exception as error:
        print("Light choices",type(error).__name__,flush=True)
        return "failed"
    with lamp_lock: lamps_chosen["value"],lamp_next=new,0
    light_data()
    return None

def switch_light(index, name, on):
    """Turn one of the chosen lights on or off. Returns why it couldn't, or None."""
    global lamp_next, token_until
    light_data()
    with lamp_lock:
        now=time.monotonic()
        switched[:]=[t for t in switched if now-t<60]
        if len(switched)>=20: return "busy"
        # The name must still match, so a stale page can't switch a different light.
        if not 0<=index<len(lamp_cache) or lamp_cache[index]["name"]!=name: return "changed"
        if lamp_cache[index]["on"] is None: return "offline"
        switched.append(now)
        try:
            cfg=lamp_config()
            ident=list(cfg["lights"])[index]
            done=tuya_get(cfg,"/v1.0/iot-03/devices/"+ident+"/commands",tuya_token,{"commands":[{"code":lamp_codes[ident],"value":on}]})
            if done is not True: raise ValueError("Refused")
        except Exception as error:
            print("Light switch",type(error).__name__,flush=True)
            if isinstance(error,LightDenied): return "denied"
            # A command can arrive even when its reply is lost, so read the lights again soon.
            token_until, lamp_next = 0, now+2
            return "failed"
        lamp_cache[index]=dict(lamp_cache[index],on=on)
        # Accepted isn't the same as done, so check the real light on the next reading.
        lamp_next=now+2
        print("Light switched",flush=True)
    return None

def light_data():
    global lamp_next, lamp_cache, tuya_token, token_until, status_only
    with lamp_lock:
        now=time.monotonic()
        if now<lamp_next: return lamp_cache
        # Only what the last good reading and later alerts said, by light.
        before={i:x["on"] for i,x in zip(lamp_ids,lamp_cache)} if len(lamp_ids)==len(lamp_cache) else {}
        lamp_cache,lights=[],{}
        if not set_up("lights"):
            lamp_next=now+30
            return lamp_cache
        # Check less often only while alerts are really arriving, not just because the line is open.
        lamp_next=now+(600 if connected.is_set() and now-alert_heard<86400 else 150)
        try:
            cfg=lamp_config()
            lights=cfg["lights"]
            if not 1<=len(lights)<=MAX_LIGHTS or not all(re.fullmatch("[a-zA-Z0-9]{18,26}",i) for i in lights): return []
            lamp_cache=[dict(name=n,on=None) for n in lights.values()]
            lamp_ids[:]=lights
            if now>=token_until:
                auth=tuya_get(cfg,"/v1.0/token?grant_type=1")
                tuya_token=auth["access_token"]
                token_until=now+int(auth["expire_time"])-120
            ids=",".join(lights)
            if not status_only:
                try:
                    result=tuya_get(cfg,"/v1.0/devices?device_ids="+ids+"&page_no=1&page_size=20",tuya_token)
                    rows=result["devices"]
                    if not any(r.get("status") for r in rows): status_only=True
                except (KeyError,ValueError,TypeError): status_only=True
            if status_only:
                rows=tuya_get(cfg,"/v1.0/iot-03/devices/status?device_ids="+ids,tuya_token)
            states={r["id"]:lamp_state(r) for r in rows if r["id"] in lights}
            lamp_ids[:]=lights
            lamp_codes.clear()
            lamp_codes.update({r["id"]:lamp_code(r) for r in rows if r["id"] in lights})
            lamp_cache=[dict(name=n,on=states.get(i)) for i,n in lights.items()]
            lamp_good.update(at=now,misses=0)
            print("Light readings",sum(x["on"] is not None for x in lamp_cache),"of",len(lamp_cache),flush=True)
        except Exception as error:
            print("Light check",type(error).__name__,flush=True)
            token_until=0
            lamp_good["misses"]+=1
            lamp_next=now+{1:30,2:90}.get(lamp_good["misses"],310)
            # A few minutes is safe for a switch. After that it's better to say MHome doesn't know.
            if now-lamp_good["at"]<600: lamp_cache=[dict(x,on=before.get(i)) for x,i in zip(lamp_cache,lights)]
        return lamp_cache

# Read-only Rheem EcoNet status. These are the public identifiers of the EcoNet app, not secrets.
RHEEM_API = "https://rheem.rheemconnect.com/api/v/1"
RHEEM_APP = "e2e699cb0bb0bbb88fc8858cb5a401"
RHEEM_HEADERS = {"ClearBlade-SystemKey":RHEEM_APP,
                 "ClearBlade-SystemSecret":"E2E699CB0BE6C6FADDB1B0BC9A20"}
TANK_LEVELS = [("hundread_percent",100),("fourty_percent",66),("ten_percent",33),
               ("empty",0),("zero_percent",0)]
rheem_lock = threading.Lock()
rheem_cache = None
rheem_next = 0
rheem_token = ""
rheem_busy = False
rheem_ids = None

class RheemLogin(Exception): pass
class RheemEnded(Exception): pass
class RheemLimit(Exception): pass
# Seconds between readings. If Rheem says MHome asks too often, go back to 5 minutes until the service restarts.
rheem_pace = 120

def rheem_post(path, body, token=""):
    headers = dict(RHEEM_HEADERS)
    if token: headers["ClearBlade-UserToken"]=token
    response = requests.post(RHEEM_API+path,headers=headers,json=body,timeout=6,allow_redirects=False)
    if response.status_code in (400,401,403): raise RheemEnded() if token else RheemLogin()
    if response.status_code==429: raise RheemLimit()
    if response.status_code!=200: raise ValueError("Unavailable")
    return response.json()

def heater_state(row):
    def field(name):
        value = row.get(name)
        return value if isinstance(value,dict) else {}
    if row.get("@CONNECTED") is False: return {"state":"offline"}
    mode = field("@MODE")
    names = [str(n).strip() for n in mode.get("constraints",{}).get("enumText",[])]
    status, index = str(mode.get("status") or "").strip(), mode.get("value")
    if status not in names:
        status = names[index] if type(index) is int and 0<=index<len(names) else ""
    if field("@ENABLED").get("value")==0: status="Off"
    target = field("@SETPOINT").get("value")
    icon = str(row.get("@HOTWATER") or "")
    alerts = row.get("@ALERTCOUNT")
    health = [[name,str(field(key).get("status") or "").strip()[:80]] for name,key in (("Tank","@TANK"),("Compressor","@COMBUSTION"))]
    return {"state":"ok",
            "target":target if type(target) in (int,float) else None,
            "mode":status.title(),
            "heating":bool(str(row["@RUNNING"]).strip()) if "@RUNNING" in row else None,
            "hot":next((level for name,level in TANK_LEVELS if "ic_tank_"+name in icon),None),
            "alerts":alerts if type(alerts) is int else None,
            "health":[pair for pair in health if pair[1]]}

def rheem_data():
    # Refresh in the background so a slow Rheem reply never delays Sense or lights.
    global rheem_busy
    if not set_up("rheem"): return None
    worker = None
    with rheem_lock:
        if not rheem_busy and (rheem_cache is None or time.monotonic()>=rheem_next):
            worker = threading.Thread(target=read_rheem,daemon=True)
            worker.start()
            rheem_busy = True
    if worker and rheem_cache is None: worker.join(2)
    return rheem_cache or {"state":"loading"}

def rheem_login(email, password):
    auth=rheem_post("/user/auth",{"email":email,"password":password})
    if not auth.get("options",{}).get("success"): raise RheemLogin()
    try: vault.save("rheem",auth["user_token"],True)
    except Exception as error: print("Saving Rheem",type(error).__name__,flush=True)
    return auth["user_token"]

rheem_misses = 0
rheem_good = {"value":None,"at":0}
def read_rheem():
    global rheem_cache, rheem_next, rheem_token, rheem_busy, rheem_ids, rheem_misses, rheem_pace
    now = time.monotonic()
    token, wait = rheem_token, rheem_pace
    try:
        def ask(token): return rheem_post("/code/"+RHEEM_APP+"/getUserDataForApp",{"resource":"friedrich"},token)
        # After several failures try a new login, in case Rheem doesn't say plainly that the old one ended.
        if not token and (rheem_misses<3 or not in_render("rheem")): token=saved_login("rheem") or ""
        data=None
        if token:
            try: data=ask(token)
            except RheemEnded: token=""
        if data is None:
            if not in_render("rheem"): raise logins.NotConnected()
            token=rheem_login(os.environ["RHEEM_EMAIL"],os.environ["RHEEM_PASSWORD"])
            data=ask(token)
        if not data.get("success"): raise ValueError("Unavailable")
        # "equiptments" is Rheem's own spelling.
        heater=next((e for place in data["results"]["locations"]
                     for e in place.get("equiptments",[]) if e.get("device_type")=="WH"),None)
        result=heater_state(heater) if heater else {"state":"missing"}
        rheem_ids=(str(heater.get("device_name")),str(heater.get("serial_number"))) if heater else None
        rheem_misses=0
        rheem_good.update(value=result if result["state"]=="ok" else None,at=int(time.time()))
        print("Rheem reading",result["state"],flush=True)
    except Exception as error:
        # Wait an hour after a rejected login so retries cannot lock the account.
        rejected=isinstance(error,RheemLogin)
        print("Rheem check",type(error).__name__,flush=True)
        token=""
        rheem_misses+=1
        result={"state":"login" if rejected else "connect" if isinstance(error,logins.NotConnected) else "unavailable"}
        if rejected: wait=3600
        if result["state"]!="unavailable": rheem_good["value"]=None
        else:
            wait={1:60,2:120}.get(rheem_misses,300)
            if isinstance(error,RheemLimit): rheem_pace=wait=300
            if rheem_good["value"] and time.time()-rheem_good["at"]<KEEP: result=dict(rheem_good["value"],old=rheem_good["at"])
    with rheem_lock:
        before = rheem_cache
        rheem_token, rheem_cache, rheem_next, rheem_busy = token, result, now+wait, False
    if plain(before)!=plain(result): tell()

# Read-only UniFi status through UniFi's official cloud API. Only GET requests are made.
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
UNIFI_API = "https://api.ui.com"
UNIFI_RANGES = {"24h":("5m",300),"7d":("1h",3600),"30d":("1h",3600)}

class UnifiKey(Exception): pass

def plain(value):
    """A reading without its times, which change even when nothing else does."""
    if isinstance(value,dict): return {k:plain(v) for k,v in value.items() if k not in ("seen","at","old")}
    return [plain(v) for v in value] if isinstance(value,list) else value

class Background:
    """Refresh a reading on its own thread, and keep serving the last one meanwhile.

    When a service doesn't answer, the last good reading stays for a while, marked with its time.
    """
    def __init__(self, name, read, seconds, keep=KEEP, news=None, pace=None):
        self.name, self.read, self.seconds, self.keep = name, read, seconds, keep
        # news picks the part worth telling open pages about. pace can shorten the wait after a reading.
        self.news, self.pace = news, pace
        self.lock, self.idle = threading.Lock(), threading.Event()
        self.value, self.due, self.busy = None, 0, False
        self.good, self.at, self.misses, self.turn = None, 0, 0, 0
        # Services that limit requests are asked again more slowly.
        self.waits = (20,60,120) if seconds<180 else (60,120,180)
    def start(self):
        with self.lock:
            if self.busy or time.monotonic()<self.due: return
            self.busy=True
            self.idle.clear()
            threading.Thread(target=self.run,args=(self.turn,),daemon=True).start()
    def run(self, turn=0):
        wait, missed = self.seconds, False
        try:
            value=self.read()
            missed=self.keep>0 and value.get("state")=="unavailable"
        except Exception as error:
            print("Check",self.name,type(error).__name__,flush=True)
            missed=not isinstance(error,UnifiKey)
            value={"state":"unavailable" if missed else "key"}
            wait=120 if missed else 900
        if self.pace and not missed: wait=min(wait,self.pace())
        with self.lock:
            before=self.value
            if turn==self.turn:
                if missed:
                    self.misses+=1
                    wait=self.waits[min(self.misses,len(self.waits))-1]
                    if self.good and time.time()-self.at<self.keep: value=dict(self.good,old=self.at)
                else:
                    self.misses, self.at = 0, int(time.time())
                    self.good=value if value.get("state") in ("ok","online","down") else None
                self.value, self.due = value, time.monotonic()+wait
            self.busy=False
            now=self.value
        self.idle.set()
        if self.news and self.news(now or {})!=self.news(before or {}): tell()
    def now(self):
        """Read again now, after any reading already under way."""
        if self.busy: self.idle.wait(15)
        with self.lock: self.due=0
        self.start()
        self.idle.wait(15)
    def drop(self):
        """Forget everything read so far, as after connecting a different account."""
        with self.lock: self.value, self.good, self.due, self.misses, self.turn = None, None, 0, 0, self.turn+1
    def get(self, wait):
        self.start()
        if self.busy: self.idle.wait(wait)
        return self.value or {"state":"loading"}

# Rheem's own usage report, one home-time day per request. This action only reads.
HOME_ZONE = os.getenv("HOME_TIMEZONE","America/New_York")
water_days = {}

def rheem_day(kind, day, token, ids):
    start = datetime(day.year,day.month,day.day,0,0,0,999000,ZoneInfo(HOME_ZONE))
    end = start.replace(hour=23,minute=59,second=59)
    stamps = [t.isoformat(timespec="milliseconds") for t in (start,end)]
    if kind=="water": stamps = [t[:23] for t in stamps]
    data = rheem_post("/code/"+RHEEM_APP+"/dynamicAction",
                      {"ACTION":"waterheaterUsageReportView","device_name":ids[0],"serial_number":ids[1],
                       "start_date":stamps[0],"end_date":stamps[1],"usage_type":kind+"Usage"},token)
    # Rheem answers this way when the heater doesn't report this kind of usage.
    if not data.get("success"): return None
    report = data["results"][kind+"_usage"]
    hours = [0]*24
    for item in report["data"]:
        # Each entry is named for the hour it ends: 1 is midnight to 1 AM, and 0 or 24 is the last hour.
        hours[(int(item["name"])-1)%24] += number(item.get("value")) or 0
    return {"hours":[round(v,3) for v in hours],"btu":"btu" in str(report.get("message")).lower()}

def read_water():
    token, ids = rheem_token, rheem_ids
    if not token or not ids: raise ValueError("Not connected")
    now = datetime.now(ZoneInfo(HOME_ZONE))
    days = [now.date()-timedelta(days=n) for n in range(7)]
    for old in [k for k in water_days if k[1] not in days]: del water_days[old]
    found, trouble = {}, set()
    for n,day in enumerate(days):
        for kind in ("energy","water"):
            if (kind,day) in water_days: found[kind,day]=water_days[kind,day]; continue
            if kind in trouble: continue
            try: found[kind,day]=rheem_day(kind,day,token,ids)
            except Exception as error:
                print("Check Rheem",kind,type(error).__name__,flush=True)
                trouble.add(kind)
                continue
            # A finished day stops changing a few hours after midnight, so keep it.
            if n>1 or (n==1 and now.hour>=3): water_days[kind,day]=found[kind,day]
    if not found: raise ValueError("Unavailable")
    def state(kind):
        if any(v for k,v in found.items() if k[0]==kind): return "ok"
        return "unavailable" if kind in trouble else "none"
    hours = lambda kind,day: (found.get((kind,day)) or {}).get("hours")
    return {"state":"ok","hour":now.hour,"energy":state("energy"),"water":state("water"),
            "unit":"kBTU" if any(v and v["btu"] for k,v in found.items() if k[0]=="energy") else "kWh",
            "days":[{"date":day.isoformat(),"energy":hours("energy",day),"water":hours("water",day)} for day in reversed(days)]}

water_usage = Background("Rheem usage",read_water,900)

def water_page():
    live = rheem_data() or {"state":"off"}
    if live["state"] in ("ok","offline"): return {"live":live,"usage":water_usage.get(8)}
    return {"live":live,"usage":{"state":"loading" if live["state"]=="loading" else "unavailable"}}

def unifi_ready():
    return set_up("unifi")

def unifi_get(path, params=None, key=None):
    using=key or service_key("unifi")
    if not using: raise UnifiKey()
    response = requests.get(UNIFI_API+path,params=params,timeout=8,allow_redirects=False,
                            headers={"X-API-Key":using,"Accept":"application/json"})
    if response.status_code==401 or key and response.status_code==403: raise UnifiKey()
    if response.status_code!=200: raise ValueError("Unavailable")
    return response.json()

unifi_lock = threading.Lock()
unifi_home = {}
unifi_local = {}
local_retry = 0

def find_home():
    # The console with a gateway is the home connection. Look it up once an hour.
    with unifi_lock:
        if unifi_home and time.monotonic()<unifi_home["until"]: return dict(unifi_home)
        sites=[s for s in unifi_get("/v1/sites")["data"] if s.get("hostId")]
        if not sites: raise ValueError("No site")
        def gateways(site):
            counts=((site.get("statistics") or {}).get("counts") or {})
            return (counts.get("gatewayDevice") or 0, bool(site.get("isOwner")))
        site=max(sites,key=gateways)
        if not re.fullmatch(r"[A-Za-z0-9:_-]{1,200}",site["hostId"]): raise ValueError("Host")
        isp=((site.get("statistics") or {}).get("ispInfo") or {})
        unifi_home.update(host=site["hostId"],site=site.get("siteId"),
                          name=(site.get("meta") or {}).get("name"),
                          isp=isp.get("name") or isp.get("organization") or "",
                          until=time.monotonic()+3600)
        return dict(unifi_home)

def local_get(home, path, params=None):
    return unifi_get("/v1/connector/consoles/"+home["host"]+"/network/integration/v1/sites"+path,params)

def find_gateway(devices):
    # Some gateways don't carry UniFi's gateway label, so fall back on the product name.
    marked=[d for d in devices if "gateway" in (d.get("features") or [])]
    known=[d for d in devices if re.search(r"gateway|dream|\b(uxg|udm|udr|ucg|usg|udw|ux)",str(d.get("model") or ""),re.I)]
    return (marked or known or [None])[0]

unifi_told = set()
def tell_once(line):
    if line not in unifi_told:
        unifi_told.add(line)
        print(line,flush=True)

def find_local(home):
    # The console's own site and gateway IDs differ from the cloud ones.
    with unifi_lock:
        if unifi_local and time.monotonic()<unifi_local["until"]: return dict(unifi_local)
        sites=local_get(home,"")["data"]
        site=next((s for s in sites if s.get("internalReference")==home["name"]),sites[0])["id"]
        devices=local_get(home,"/"+site+"/devices",{"limit":200})["data"]
        found=find_gateway(devices)
        gateway=found["id"] if found else None
        if found: tell_once("UniFi gateway found by "+("label" if "gateway" in (found.get("features") or []) else "model"))
        else: tell_once("UniFi gateway not found among "+", ".join(sorted({str(d.get("model") or "?")[:40] for d in devices})))
        unifi_local.update(site=site,gateway=gateway,until=time.monotonic()+3600)
        return dict(unifi_local)

def number(value):
    return value if type(value) in (int,float) else None

def read_live():
    global local_retry
    home=find_home()
    host=unifi_get("/v1/hosts/"+home["host"])["data"]
    link=str((host.get("reportedState") or {}).get("state") or "").lower()
    result={"state":"unknown","isp":home["isp"],"down":None,"up":None}
    if link=="connected": result["state"]="online"
    elif link=="disconnected":
        # The console lost contact with UniFi: home internet or the console itself is down.
        return dict(result,state="down",since=str(host.get("lastConnectionStateChange") or "")[:40])
    if time.monotonic()<local_retry: return result
    try:
        local=find_local(home)
        if local["gateway"]:
            stats=local_get(home,"/"+local["site"]+"/devices/"+local["gateway"]+"/statistics/latest")
            uplink=stats.get("uplink") or {}
            result.update(down=number(uplink.get("rxRateBps")),up=number(uplink.get("txRateBps")))
            tell_once("UniFi speeds "+("shared" if result["down"] is not None else "missing; gateway shares "+", ".join(sorted(map(str,stats)))[:200]))
        # A reply from inside the house proves its internet is working.
        result["state"]="online"
    except Exception as error:
        # Older consoles lack this connection, so the charts must work without it.
        print("UniFi console",type(error).__name__,flush=True)
        with unifi_lock: unifi_local.clear()
        local_retry=time.monotonic()+(600 if link=="connected" else 60)
    return result

def read_history(span):
    interval, step = UNIFI_RANGES[span]
    home=find_home()
    points={}
    for row in unifi_get("/v1/isp-metrics/"+interval,{"duration":span})["data"]:
        if row.get("hostId")!=home["host"] or (home["site"] and row.get("siteId")!=home["site"]): continue
        for period in row.get("periods") or []:
            wan=(period.get("data") or {}).get("wan") or {}
            stamp=datetime.fromisoformat(period["metricTime"].replace("Z","+00:00")).timestamp()
            points[int(stamp)]=[int(stamp)]+[number(wan.get(k)) for k in
                               ("download_kbps","upload_kbps","avgLatency","packetLoss","uptime")]
    return {"state":"ok","step":step,"points":[points[t] for t in sorted(points)]}

def device_name(row):
    # UniFi uses the hardware address as the name of a device it can't identify.
    name=str(row.get("name") or "").strip()
    if re.fullmatch(r"([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}",name): return "Unnamed device ("+name[-5:]+")"
    return name[:80] or "Unnamed device"

def read_clients():
    home=find_home()
    local=find_local(home)
    rows,total=[],0
    while len(rows)<600:
        page=local_get(home,"/"+local["site"]+"/clients",{"limit":200,"offset":len(rows)})
        total=page.get("totalCount") or 0
        if not page["data"]: break
        rows+=page["data"]
        if len(rows)>=total: break
    gear=local_get(home,"/"+local["site"]+"/devices",{"limit":200})["data"]
    names={g["id"]:str(g.get("name") or g.get("model") or "")[:80] for g in gear}
    main=(find_gateway(gear) or {}).get("id")
    # Leave out IP addresses, hardware addresses and IDs.
    return {"state":"ok","total":max(total,len(rows)),
            "list":[{"name":device_name(r),"type":str(r.get("type") or ""),
                     "via":names.get(r.get("uplinkDeviceId"),""),
                     "guest":(r.get("access") or {}).get("type")=="GUEST",
                     "since":str(r.get("connectedAt") or "")[:40]} for r in rows],
            "gear":[{"name":names[g["id"]] or "UniFi device","model":str(g.get("model") or "")[:60],
                     "state":str(g.get("state") or "")[:40],
                     "kind":"gateway" if g["id"]==main else next((k for k in ("gateway","accessPoint","switching") if k in (g.get("features") or [])),"")}
                    for g in gear]}

WIFI = {"802.11n":"Wi-Fi 4","802.11ac":"Wi-Fi 5","802.11ax":"Wi-Fi 6","802.11be":"Wi-Fi 7"}

def gear_details(home, site, row, main, names):
    """One piece of equipment. Leaves out IDs, hardware addresses and IP addresses, and anything UniFi doesn't send."""
    features=row.get("features") or []
    one={"name":names[row["id"]] or "UniFi device","model":str(row.get("model") or "")[:60],"state":str(row.get("state") or "")[:40],
         "kind":"gateway" if row["id"]==main else next((k for k in ("gateway","accessPoint","switching") if k in features),"")}
    if type(row.get("firmwareUpdatable")) is bool: one["update"]=row["firmwareUpdatable"]
    if row.get("firmwareVersion"): one["firmware"]=str(row["firmwareVersion"])[:30]
    def ask(rest):
        try: return local_get(home,"/"+site+"/devices/"+row["id"]+rest)
        except UnifiKey: raise
        except Exception: return {}
    more=ask("")
    one["via"]=names.get((more.get("uplink") or {}).get("deviceId"),"")
    faces=more.get("interfaces") if isinstance(more.get("interfaces"),dict) else {}
    one["ports"]=[{"n":p.get("idx"),"on":p.get("state")=="UP","speed":number(p.get("speedMbps")),
                   "power":(p.get("poe") or {}).get("state")=="UP"} for p in (faces.get("ports") or [])[:64]]
    if row.get("state")!="ONLINE": return one
    now=ask("/statistics/latest")
    one.update(uptime=number(now.get("uptimeSec")),cpu=number(now.get("cpuUtilizationPct")),memory=number(now.get("memoryUtilizationPct")))
    if one["kind"]=="gateway":
        uplink=now.get("uplink") or {}
        one.update(down=number(uplink.get("rxRateBps")),up=number(uplink.get("txRateBps")))
    retries={r.get("frequencyGHz"):number(r.get("txRetriesPct")) for r in (now.get("interfaces") or {}).get("radios") or []}
    one["radios"]=[{"band":r.get("frequencyGHz"),"channel":number(r.get("channel")),"width":number(r.get("channelWidthMHz")),
                    "type":WIFI.get(r.get("wlanStandard"),""),"retries":retries.get(r.get("frequencyGHz"))}
                   for r in (faces.get("radios") or [])[:8] if number(r.get("frequencyGHz")) is not None]
    return one

def read_gear():
    from concurrent.futures import ThreadPoolExecutor
    home=find_home()
    site=find_local(home)["site"]
    rows=[r for r in local_get(home,"/"+site+"/devices",{"limit":200})["data"] if re.fullmatch(r"[A-Za-z0-9-]{1,64}",str(r.get("id")))][:60]
    names={r["id"]:str(r.get("name") or r.get("model") or "")[:80] for r in rows}
    main=(find_gateway(rows) or {}).get("id")
    # A few at a time, so a large network doesn't send UniFi everything at once.
    with ThreadPoolExecutor(4) as pool: found=list(pool.map(lambda r:gear_details(home,site,r,main,names),rows))
    order={"gateway":0,"switching":1,"accessPoint":2}
    found.sort(key=lambda g:(order.get(g["kind"],3),g["name"].lower()))
    tell_once("UniFi equipment shares "+", ".join(sorted({k for g in found for k,v in g.items() if v not in (None,"",[])})))
    return {"state":"ok","list":found}

# Whether the internet is up matters more by the minute, so an old answer is dropped sooner.
unifi_live = Background("live",read_live,28,600,news=lambda v:v.get("state"))
unifi_clients = Background("devices",read_clients,55)
unifi_gear = Background("equipment",read_gear,55)
unifi_history = {span:Background(span,(lambda s:lambda:read_history(s))(span),300 if span=="24h" else 900)
                 for span in UNIFI_RANGES}

# Read-only Mocreo temperature sensors, through Mocreo's official Smart System API.
MOCREO_API = "https://api.mocreo.com/v1/assets/"

class MocreoKey(UnifiKey): pass

def mocreo_ready():
    return set_up("mocreo")

def sensor_state(row):
    attributes, values = row.get("attributes") or {}, row.get("properties") or {}
    celsius, humidity, battery = (number(values.get(k)) for k in ("temperature","humidity","battery_percentage"))
    # LS1 sensors report hundredths of a degree here, although Mocreo's guide shows whole degrees.
    if row.get("model")=="LS1" and celsius is not None: celsius/=100
    # Mocreo always reports Celsius. Leave out impossible values instead of guessing their scale.
    if celsius is not None and not -100<=celsius<=150: celsius=None
    if humidity is not None and not 0<=humidity<=100: humidity=None
    seen=number(attributes.get("lastOnline"))
    if seen and seen>1e11: seen/=1000
    label=(attributes.get("labels") or {}).get("displayName")
    return {"name":str(label or row.get("name") or "Sensor").strip()[:40],
            "temp":None if celsius is None else round(celsius*9/5+32,1),
            "humidity":None if humidity is None else round(humidity),
            "seen":round(seen) if seen else None,
            "age":max(0,round((time.time()-seen)/60)) if seen else None,
            "battery":battery,"online":attributes.get("online") is not False}

def mocreo_get(saved, path, params=None):
    if not saved: raise MocreoKey()
    asset=saved["home"]
    if not re.fullmatch("[A-Za-z0-9_-]{6,64}",asset): raise MocreoKey("home")
    response=requests.get(MOCREO_API+asset+"/devices"+path,params=params,timeout=8,allow_redirects=False,
                          headers={"X-API-Key":saved["key"],"Accept":"application/json"})
    if response.status_code in (400,401,403,404): raise MocreoKey("token" if response.status_code in (401,403) else "home")
    if response.status_code!=200: raise ValueError("Unavailable")
    data=response.json()
    if not data.get("success"): raise ValueError("Unavailable")
    return data["result"]

mocreo_found = {}

def read_mocreo(new=None):
    saved=new or service_key("mocreo")
    result=mocreo_get(saved,"")
    # Leave out hubs and sensors that don't measure temperature, such as leak sensors.
    rows=[r for r in result if r.get("type")!="HUB" and "temperature" in (r.get("properties") or {})]
    print("Mocreo sensors",len(rows),flush=True)
    # Pages get a code made from the sensor's hardware ID, never the ID itself.
    found,states={},[]
    for r in rows:
        state=sensor_state(r)
        if r.get("id"):
            state["id"]=hashlib.sha256((saved["key"]+str(r["id"])).encode()).hexdigest()[:12]
            found[state["id"]]=r
        states.append(state)
    if not new:
        mocreo_found.update(found)
        for gone in set(mocreo_found)-set(found): mocreo_found.pop(gone,None)
    return {"state":"ok","list":sorted(states,key=lambda s:s["name"].lower())[:24]}

mocreo_live = Background("Mocreo",read_mocreo,120,news=plain)

# How far back each view goes, the size of each step for Mocreo and in seconds, and how often to read again.
MOCREO_RANGES = {"day":(86400,"15m",900,300),"week":(7*86400,"1h",3600,900),
                 "month":(30*86400,"6h",21600,1800),"year":(365*86400,"1d",86400,3600)}
mocreo_history, mocreo_signal = {}, {}

def mocreo_series(row, field, span):
    """Average, lowest and highest for each step, oldest first."""
    back,window,step,_=MOCREO_RANGES[span]
    now=int(time.time())
    data=mocreo_get(service_key("mocreo"),"/"+quote(str(row["id"]),safe="")+"/history",
                    {"from":(now-back)*1000,"to":now*1000,"tz":HOME_ZONE,"field":field,
                     "windowDuration":window,"aggregationsType":"mean,max,min"})
    steps={}
    for p in data.get("data") or []:
        value,at,kind=number(p.get("value")),number(p.get("time")),p.get("aggregation")
        if value is None or not at or kind not in ("mean","max","min"): continue
        # The highest and lowest carry the moment they happened, so group by the step's own start.
        try: start=round(datetime.fromisoformat(str(p.get("start")).replace("Z","+00:00")).timestamp())
        except ValueError: start=int(at/1000)//step*step
        steps.setdefault(start,{})[kind]=(value,round(at/1000))
    return dict(sorted(steps.items()))

def in_degrees(row, steps):
    """How much to divide by. LS1 sensors may report hundredths here too, as they do for the current reading."""
    if row.get("model")!="LS1": return 1
    values=[v for s in steps.values() for v,_ in s.values()]
    if any(abs(v)>150 for v in values): return 100
    current=number((row.get("properties") or {}).get("temperature"))
    last=next((s["mean"][0] for s in reversed(list(steps.values())) if "mean" in s),None)
    if current is None or last is None: return 1
    return 100 if abs(last/100-current/100)<abs(last-current/100) else 1

def read_mocreo_history(ident, span):
    row=mocreo_found.get(ident)
    if not row: raise ValueError("Unavailable")
    warm=mocreo_series(row,"temperature",span)
    damp=mocreo_series(row,"humidity",span) if "humidity" in (row.get("properties") or {}) else {}
    scale=in_degrees(row,warm)
    def heat(pair):
        if not pair or not -100<=pair[0]/scale<=150: return None
        return round(pair[0]/scale*9/5+32,1)
    def wet(pair): return round(pair[0]) if pair and 0<=pair[0]<=100 else None
    ends={}
    for kind,best in (("min",min),("max",max)):
        known=[(heat(s[kind]),s[kind][1]) for s in warm.values() if heat(s.get(kind)) is not None]
        ends[kind]=list(best(known,key=lambda k:k[0])) if known else None
    return {"state":"ok","step":MOCREO_RANGES[span][2],"low":ends["min"],"high":ends["max"],
            "points":[[t,*(heat(warm.get(t,{}).get(k)) for k in ("mean","min","max")),wet(damp.get(t,{}).get("mean"))]
                      for t in sorted({*warm,*damp})]}

def read_mocreo_signal(ident):
    row=mocreo_found.get(ident)
    if not row: raise ValueError("Unavailable")
    known=[(number(g.get("signal")),str((g.get("deviceInfo") or {}).get("name") or "")[:40])
           for g in mocreo_get(service_key("mocreo"),"/"+quote(str(row["id"]),safe="")+"/signal") or []]
    known=[k for k in known if k[0] is not None and 0<=k[0]<=100]
    best=max(known,default=(None,""),key=lambda k:k[0])
    return {"state":"ok","signal":best[0],"hub":best[1]}

def temps_page(query):
    asked=dict(p.split("=",1) for p in query.split("&") if "=" in p)
    span=asked.get("range") if asked.get("range") in MOCREO_RANGES else "day"
    if not mocreo_ready(): return {"range":span,"live":{"state":"off"}}
    live=mocreo_live.get(10)
    sensor=next((s for s in live.get("list") or [] if s.get("id") and s["id"]==asked.get("sensor")),None)
    row=mocreo_found.get(sensor["id"]) if sensor else None
    if not row: return {"range":span,"live":live}
    ident=sensor["id"]
    history=mocreo_history.setdefault((ident,span),Background("Mocreo history",lambda:read_mocreo_history(ident,span),MOCREO_RANGES[span][3]))
    signal=mocreo_signal.setdefault(ident,Background("Mocreo signal",lambda:read_mocreo_signal(ident),600))
    # One after the other: Mocreo allows three requests at once.
    past=history.get(12)
    version=((row.get("attributes") or {}).get("version") or {}).get("systemVersion")
    return {"range":span,"live":live,"sensor":ident,"history":past,"signal":signal.get(4),
            "about":{"model":str(row.get("model") or "")[:20],"version":str(version or "")[:20]}}

# ecobee asks apps not to read more often than every 3 minutes.
import ecobee
thermostats = ecobee.Ecobee(vault)
climate_live = Background("ecobee",thermostats.read,180,news=plain)

# LG limits requests but doesn't say where, so read every 3 minutes and only while someone is looking.
import thinq
lg = thinq.ThinQ(vault)
# LG's alerts bring changes within seconds. Until one has proved itself lately, look every minute while a machine runs.
lg_live = Background("LG",lg.read,180,news=plain,pace=lambda:58 if lg.running() and time.monotonic()-lg_alerts.heard>600 else 180)
import lglive
lg_alerts = lglive.Live(lg,lambda:lg_live.now())

# Tesla charges by the reading, so it keeps its own clock: every 15 minutes at most, and within the monthly credit.
import tesla
from urllib.parse import parse_qs
tesla_key = "mhome:tesla:v1"
def tesla_recall():
    row=db("HGET",tesla_key,"last")
    try: return json.loads(vault.box().decrypt(row.encode())) if row else {}
    except (logins.InvalidToken,ValueError): return {}
tesla_car = tesla.Tesla(vault,tesla_recall,lambda value:db("HSET",tesla_key,"last",vault.box().encrypt(json.dumps(value).encode()).decode()),
    os.getenv("DASHBOARD_DOMAIN","dashboard.themoraleshome.com"),
    "https://"+os.getenv("RENDER_EXTERNAL_HOSTNAME","mhome-dashboard-mrcarlosmorales.onrender.com")+"/tesla")
tesla_live = Background("Tesla",tesla_car.read,120,news=plain)

def tesla_facts(service):
    row=tesla_live.get(1) if set_up("tesla") else {}
    car=row.get("car") or {}
    return service(set_up("tesla"),dict(row,state="ok" if row.get("state")=="asleep" else row.get("state","unavailable")),level=car.get("level"),charger=bool(row.get("charger")),paused=bool(row.get("paused")))

def tesla_back(start, query):
    asked={k:v[0] for k,v in parse_qs(query).items()}
    try: result=tesla_car.finish(asked.get("state",""),asked.get("code",""))
    except Exception as error:
        print("Tesla back",type(error).__name__,flush=True)
        result="failed"
    if result=="ok": reread("tesla")
    head,text={"ok":("Tesla is connected","You can close this page and go back to MHome."),
        "late":("This took too long","Go back to MHome and connect Tesla again."),
        "declined":("Tesla wasn\u2019t connected","The request wasn\u2019t approved. You can try again from MHome."),
        "permission":("Tesla needs one more permission","Connect again from MHome, and leave Vehicle Information and Energy Product Information turned on."),
        "none":("No car was found","That Tesla account has no car. Connect again with the account you use in the Tesla app.")}.get(result,("Tesla wasn\u2019t connected","Something went wrong. Wait a minute, then try again from MHome."))
    start("200 OK",[("Content-Type","text/html; charset=utf-8"),("Cache-Control","no-store"),("Referrer-Policy","no-referrer"),("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'")])
    return [('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MHome</title>'
             '<body style="font:18px/1.5 -apple-system,Arial,sans-serif;background:#edf2f4;color:#162f40;margin:0;padding:18vh 24px;text-align:center"><h1 style="font-size:28px">'+head+'</h1><p>'+text+'</p></body></html>').encode()]

# Govee lights join the others. It decides for itself when a new reading is due.
import govee
roof_key, looks_key = "mhome:roof:v1", "mhome:looks:v1"
govee_lights = govee.Govee(vault,lambda:announce(),lambda:db("HGET",roof_key,"home"),lambda device:db("HSET",roof_key,"home",device),
                           lambda:json.loads(db("HGET",looks_key,"home") or "{}"),lambda kept:db("HSET",looks_key,"home",json.dumps(kept)))
# It keeps its own last reading too.
govee_live = Background("Govee",govee_lights.read,10,0,news=lambda v:plain([v,govee_lights.list()]))

# Leak detectors use the same key. They stay on the line with Govee, which sends an alert when one gets wet or dries.
import leaks
leaks_key = "mhome:leaks:v1"
leak_alerts = leaks.Leaks(lambda:vault.token("govee"),lambda:json.loads(db("HGET",leaks_key,"home") or "{}"),
                          lambda rows:db("HSET",leaks_key,"home",json.dumps(rows)),lambda:announce())

def leaks_now():
    """Each detector's last report, or None when there are no detectors to show."""
    if not set_up("govee"): return None
    leak_alerts.start()
    rows=leak_alerts.list()
    return {"live":leak_alerts.live,"list":rows} if rows else None

def govee_page(ask):
    """Read or change one Govee light for its own page."""
    if not set_up("govee"): return {"ok":False,"why":"connect"}
    name,step,why,more=ask["light"],ask.get("step"),None,None
    state=govee_live.get(8)
    if step=="options":
        more=govee_lights.options(name,ask.get("fresh") is True)
        if not more: why="changed"
    elif step=="power" and type(ask.get("on")) is bool: why=govee_lights.switch(name,ask["on"])
    elif step=="apply": why=govee_lights.apply(name,ask.get("look"))
    elif step=="shown": why=govee_lights.shown(name,ask.get("look"))
    elif step=="toggle": why=govee_lights.toggle(name,ask.get("toggle"),ask.get("on"))
    elif step=="flip": why=govee_lights.flip(name,ask.get("on"))
    elif step=="size":
        why=govee_lights.size(name,ask.get("bulbs"),ask.get("sections"))
        more=None if why else govee_lights.options(name)
    elif step!="look": why="failed"
    if step in ("power","apply","flip","size","shown") and why in (None,"partly"): announce()
    light=next((l for l in govee_lights.list() if l["name"]==name),None)
    return {"ok":not why,"why":why,"state":state.get("state"),"light":light,"options":more}

def all_lights():
    return lamp_cache+govee_lights.list()

# Logging in from Settings. The email and password are used once and never saved or written to the log.
LOGINS = ("sense","rheem","ecobee","lg","tesla","govee","unifi","mocreo","lights")
sense_waiting = {}

def login_facts(name):
    # Look again while a copy is in Render, because the owner may be about to delete that one.
    try: since=(vault.record(name,name in RENDER_KEYS and in_render(name)) or {}).get("since")
    except Exception: since=None
    return {"since":since or None,"render":in_render(name)}

def reread(name):
    """Take a new reading now instead of waiting for the next turn."""
    global client, next_read, rheem_token, rheem_cache, rheem_next, rheem_misses, local_retry
    if name=="sense":
        with lock:
            client,next_read=None,0
            sense_last.update(watts=None,live=None,misses=0)
        for part in (*sense_history.values(),sense_bill): part.drop()
    elif name=="rheem":
        for _ in range(100):
            if not rheem_busy: break
            time.sleep(.1)
        with rheem_lock:
            rheem_token,rheem_cache,rheem_next,rheem_misses="",None,0,0
            rheem_good["value"]=None
        water_days.clear()
        water_usage.drop()
    elif name=="lights": reread_lights()
    elif name=="unifi":
        readers=(unifi_live,unifi_clients,unifi_gear,*unifi_history.values())
        for part in readers:
            if part.busy: part.idle.wait(5)
        with unifi_lock:
            unifi_home.clear()
            unifi_local.clear()
        local_retry=0
        for part in readers: part.drop()
    elif name=="mocreo":
        if mocreo_live.busy: mocreo_live.idle.wait(5)
        mocreo_live.drop()
        for kept in (mocreo_found,mocreo_history,mocreo_signal): kept.clear()
    else:
        live={"lg":lg_live,"govee":govee_live,"tesla":tesla_live}.get(name,climate_live)
        if live.busy: live.idle.wait(5)
        # Ask about every appliance, not only the ones that are running.
        if name=="lg": lg.full=0
        live.drop()
        if name=="lg": lg_alerts.restart()

def reread_lights():
    global lamp_cache, lamp_next, tuya_token, token_until, status_only
    with lamp_lock:
        lamp_cache,lamp_next,tuya_token,token_until,status_only=[],0,"",0,False
        lamp_ids.clear()
        lamp_codes.clear()
        lamp_times.clear()
        lamp_good.update(at=float("-inf"),misses=0)
        lamps_chosen.update(value=None,tried=-999)
    # The alert channel belongs to the old key, so open it again with the new one.
    rekeyed.set()
    if channel["ws"]: channel["ws"].close()
    start_channel()
    light_data()
    announce()

def connect_key(name, ask):
    """Try a new key, and save it only if it works. Returns what the owner should see."""
    def typed(field, most=300):
        value=ask.get(field)
        value=value.strip() if isinstance(value,str) else ""
        return value if re.fullmatch("[!-~]{4,%d}"%most,value) else ""
    key=typed("token")
    if not key: return "token"
    if name=="unifi":
        try: sites=unifi_get("/v1/sites",key=key)["data"]
        except UnifiKey: return "token"
        if not any(s.get("hostId") for s in sites): return "none"
        vault.save(name,key,True)
    elif name=="mocreo":
        home=typed("home",64)
        if not home: return "home"
        try: found=read_mocreo({"key":key,"home":home})["list"]
        except MocreoKey as error: return str(error)
        if not found: return "none"
        vault.save(name,{"key":key,"home":home},True)
    else:
        client=typed("client",64)
        if not client: return "token"
        cfg={"client":client,"secret":key}
        try: token=tuya_get(cfg,"/v1.0/token?grant_type=1")["access_token"]
        except LightRefused: return "token"
        try: found=account_lights(cfg,token)
        except LightRefused: return "access"
        if not found: return "none"
        try:
            with lamp_lock: now=lamp_config()["lights"]
        except Exception: now={}
        # Keep the owner's lights and names. A different account starts with its first few lights.
        kept={i:n for i,n in now.items() if i in found}
        if not kept:
            for ident,light in sorted(found.items(),key=lambda x:x[1]["name"].lower())[:MAX_LIGHTS]:
                label,n=light["name"],2
                while label in kept.values(): label,n=light["name"][:26]+" "+str(n),n+1
                kept[ident]=label
        vault.save(name,dict(cfg,lights=kept),True)
        if kept!=now: db("HDEL",lamps_key,"home")
    return "ok"

def login_sense(email, password):
    try: sense_with_password(email,password)
    except SenseMFARequiredException: raise logins.Refused("method")
    except api.SenseAuthenticationException as error:
        raise logins.Refused("login") if any(c in str(error) for c in ("400","401","403")) else ValueError("Unavailable")
    return "ok"

def end_login(name):
    """Ask Sense or Rheem to log MHome out. Neither says clearly that it did, so the page doesn't promise it."""
    try:
        saved=vault.token(name)
        if not saved: return
        if name=="sense":
            made=sense_from(saved)
            code=made.s.get(api.API_URL+"logout",headers=made.headers,timeout=8,allow_redirects=False).status_code
        else:
            code=requests.post(RHEEM_API+"/user/logout",headers=dict(RHEEM_HEADERS,**{"ClearBlade-UserToken":saved}),json={},timeout=8,allow_redirects=False).status_code
        print("Logged out of",name,code,flush=True)
    except Exception as error: print("Logging out of",name,type(error).__name__,flush=True)

def login_step(ask):
    """One step of logging in. Returns what the owner should see next."""
    name,step=ask.get("service"),ask.get("step")
    if name not in LOGINS and (name,step)!=("lights","plan"): return "failed"
    try:
        if step=="plan": return (save_plan(ask.get("ends")) or "ok") if name=="lights" else "failed"
        if step=="roof" and name=="govee":
            return govee_lights.roof(ask.get("light")) or "ok"
        if step=="login" and name in ("lg","govee"):
            token=ask.get("token")
            if not isinstance(token,str) or not token.strip(): return "token"
            if not vault.allowed(name): return "wait"
            result=(lg if name=="lg" else govee_lights).connect(token)
            if name=="govee":
                leak_alerts.restart()
                leak_alerts.start()
        elif step=="login" and name=="tesla":
            client,secret=ask.get("client"),ask.get("token")
            if not all(isinstance(v,str) and v.strip() for v in (client,secret)): return "token"
            if not vault.allowed(name): return "wait"
            result=tesla_car.begin(client,secret)
        elif step=="login" and name in RENDER_KEYS:
            if not vault.allowed(name): return "wait"
            result=connect_key(name,ask)
        elif step=="login":
            email,password=ask.get("email"),ask.get("password")
            if not all(isinstance(v,str) and 0<len(v)<=200 for v in (email,password)) or "@" not in email: return "empty"
            if not vault.allowed(name): return "wait"
            email=email.strip()
            if name=="ecobee": result=thermostats.connect(email,password)
            elif name=="sense": result=login_sense(email,password)
            else:
                rheem_login(email,password)
                result="ok"
        elif step=="code" and name=="ecobee":
            code=re.sub(r"[\s-]","",str(ask.get("code") or ""))
            if not re.fullmatch("[0-9]{6}",code): return "code"
            result=thermostats.code(code)
        elif step=="disconnect":
            if in_render(name): return "render"
            ended=False
            if name=="ecobee": ended=thermostats.forget()
            elif name=="lg": lg.forget()
            elif name=="tesla": tesla_car.forget()
            elif name=="govee":
                govee_lights.forget()
                leak_alerts.forget()
            elif name in RENDER_KEYS:
                vault.forget(name)
                if name=="lights": db("HDEL",lamps_key,"home")
            else:
                end_login(name)
                vault.forget(name)
            # "ended" means the company confirmed it too.
            result="ended" if ended else "ok"
        else: return "failed"
        # Logging in only counts if the connection was really saved.
        if result=="ok" and step!="disconnect" and not vault.token(name,True): return "failed"
    except logins.Refused as error: return str(error)
    except RheemLogin: return "login"
    except Exception as error:
        print("Login",name,type(error).__name__,flush=True)
        return "failed"
    if result in ("ok","ended"): reread(name)
    return result

# Read-only Sense details for the Energy page. They reuse the login that current() keeps.
SENSE_SCALES = {"day":(23,25),"week":(7,7),"month":(28,31),"year":(12,12)}

def sense_live():
    watts=current()
    if watts is None:
        kept=sense_kept()
        return dict(sense_last["live"] or {"state":"ok","watts":kept["watts"],"always":None,"devices":[]},old=kept["at"]) if kept else {"state":"unavailable"}
    with lock: rows=list((client._realtime.get("devices") or []) if client else [])
    using={str(d.get("id")):(str(d.get("name") or "Unnamed")[:60],number(d.get("w"))) for d in rows}
    always=using.pop("always_on",(None,None))[1]
    using.pop("solar",None)
    found={"state":"ok","watts":watts,"always":None if always is None else round(always),
            "devices":sorted(({"name":n,"w":round(w)} for n,w in using.values() if w and w>=1),key=lambda d:-d["w"])[:40]}
    sense_last["live"]=found
    return found

def sense_history_get(path):
    # One request at a time, so two renewals can never use up the same login.
    with lock:
        if client is None: raise ValueError("Not connected")
        stamp=time.strftime("%Y-%m-%dT%H:%M:%S.000Z",time.gmtime())
        return client._api_call("app/history/"+path+"monitor_id="+str(client.sense_monitor_id)+"&start="+stamp)

def read_bill():
    # The billing period so far, with Sense's own projection. Costs are in cents.
    data=sense_history_get("cumulative?")
    used=data["consumption"]
    return {"state":"ok","start":str(data.get("cycle_start") or "")[:40],"end":str(data.get("cycle_end") or "")[:40],
            "day":number(data.get("steps")),"days":number(data.get("max_steps")),
            "kwh":number(used.get("total")),"cents":number(used.get("total_cost")),
            "trend_kwh":number(data.get("trend_consumption")),"trend_cents":number(data.get("trend_cost"))}

def read_sense(span):
    data=sense_history_get("trends?scale="+span.upper()+"&")
    used=data["consumption"]
    points=[number(v) for v in used.get("totals") or []]
    low,high=SENSE_SCALES[span]
    if not low<=len(points)<=high:
        # Show the total without a chart rather than guess what the values cover.
        print("Sense breakdown",span,len(points),flush=True)
        points=[]
    devices=[(str(d.get("name") or "Unnamed")[:60],number(d.get("total_kwh")),number(d.get("total_cost")))
             for d in used.get("devices") or [] if d.get("id")!="solar"]
    return {"state":"ok","start":str(data.get("start") or "")[:40],"total":number(used.get("total")),
            # Sense estimates costs in cents, from the electricity rate in its own settings.
            "cents":number(used.get("total_cost")),"points":points,
            "devices":sorted(({"name":n,"kwh":round(k,3),"cents":c} for n,k,c in devices if k and k>0),key=lambda d:-d["kwh"])[:40]}

sense_history = {span:Background("Sense "+span,(lambda s:lambda:read_sense(s))(span),300) for span in SENSE_SCALES}
sense_bill = Background("Sense bill",read_bill,300)

def energy_page(query):
    span=query[6:] if query.startswith("range=") else "day"
    if span not in SENSE_SCALES: span="day"
    live=sense_live()
    if live["state"]!="ok": return {"range":span,"live":live,"history":{"state":"unavailable"},"bill":{"state":"unavailable"}}
    sense_bill.start()
    return {"range":span,"live":live,"history":sense_history[span].get(12),"bill":sense_bill.get(6)}

def internet_page(query):
    span=query[6:] if query.startswith("range=") else "24h"
    if span not in UNIFI_RANGES: span="24h"
    if not unifi_ready(): return {"range":span,"live":None}
    parts={"live":unifi_live,"history":unifi_history[span]}
    for part in parts.values(): part.start()
    until=time.monotonic()+12
    return dict({name:part.get(max(0,until-time.monotonic())) for name,part in parts.items()},range=span)

def unifi_page():
    if not unifi_ready(): return {"devices":None,"gear":None}
    unifi_gear.start()
    return {"devices":unifi_clients.get(12),"gear":unifi_gear.get(8)}

def unifi_summary():
    """What the UniFi card on Home needs, without the names of anyone's devices."""
    if not unifi_ready(): return None
    found=unifi_clients.get(1)
    if found.get("state")!="ok": return {"state":found.get("state")}
    return {"state":"ok","total":found["total"],"gear":[{"name":g["name"],"state":g["state"]} for g in found["gear"]],
            **({"old":found["old"]} if found.get("old") else {})}

# Each alert says which device changed. One that can't be used leads to a signed GET instead.
from websocket import WebSocketApp
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from collections import deque
changed=threading.Condition()
generation=0
dirty=threading.Event()
started=threading.Event()
connected=threading.Event()
event_reads=deque()
alert_heard=float("-inf")
listeners=threading.BoundedSemaphore(12)

news, nudged = 0, 0
def tell():
    """Let open pages know something changed. They then ask for it themselves, with their own login."""
    global news
    with changed:
        news+=1
        changed.notify_all()

def nudge():
    """While a page is open, keep every reading on its own schedule instead of waiting for the page to ask."""
    global nudged
    now=time.monotonic()
    with changed:
        if now-nudged<10: return
        nudged=now
    for ready,live in ((unifi_ready,unifi_live),(mocreo_ready,mocreo_live),(lambda:set_up("ecobee"),climate_live),
                       (lambda:set_up("lg"),lg_live),(lambda:set_up("tesla"),tesla_live)):
        if ready(): live.start()
    if set_up("lg"): lg_alerts.start()
    if rheem_cache: rheem_data()

def announce():
    global generation
    with changed:
        generation+=1
        changed.notify_all()

def read_alert(secret, payload):
    """The device and its new values from one encrypted alert. No device means it isn't about one."""
    outer=json.loads(base64.b64decode(payload))
    key,data=secret[8:24].encode(),base64.b64decode(outer["data"])
    try: plain=AESGCM(key).decrypt(data[:12],data[12:],None)
    except (InvalidTag,ValueError):
        # The older of the two encryption settings in the Tuya project.
        reader=Cipher(algorithms.AES(key),modes.ECB()).decryptor()
        plain=reader.update(data)+reader.finalize()
        plain=plain[:-plain[-1]]
    note=json.loads(plain)
    body=note["bizData"] if isinstance(note.get("bizData"),dict) else note
    rows=body.get("status") or body.get("properties") or []
    values={x["code"]:(x.get("value"),int(x.get("t") or x.get("time") or outer.get("t") or 0)) for x in rows if x.get("code")}
    return body.get("devId"),values

def use_alert(ident, values):
    """Show a light's new state straight from its alert. Returns False if the lights must be read instead."""
    with lamp_lock:
        # Plugs and other devices in the same account send alerts too.
        if ident not in lamp_ids: return bool(lamp_ids)
        # An alert with no values can mean the light went offline or came back.
        if not values: return False
        code,place=lamp_codes.get(ident),lamp_ids.index(ident)
        if not code or len(lamp_cache)!=len(lamp_ids) or lamp_cache[place]["on"] is None: return False
        if code not in values: return True
        on,at=values[code]
        on={"true":True,"false":False}.get(on,on) if isinstance(on,str) else on
        # Old alerts can be delivered again after a restart.
        if type(on) is not bool or abs(time.time()*1000-at)>60000: return False
        if at<lamp_times.get(ident,0): return True
        lamp_times[ident]=at
        lamp_cache[place]=dict(lamp_cache[place],on=on)
    announce()
    print('Light alert used',flush=True)
    return True

channel, rekeyed = {"ws":None}, threading.Event()

def watch_lights():
    while True:
        try:
            cfg=service_key('lights')
            if cfg: listen(cfg)
        except Exception as e:
            print('Light channel retry',type(e).__name__,flush=True)
        channel['ws']=None
        connected.clear()
        # A new key is used right away.
        rekeyed.wait(30)
        rekeyed.clear()

def listen(cfg):
    client=cfg['client']
    def md5(s):
        return hashlib.md5(s.encode()).hexdigest()
    password=md5(client+md5(cfg['secret']))[8:24]
    url=('wss://mqe.tuyaus.com:8285/ws/v2/consumer/persistent/'+client+
         '/out/event/'+client+'-sub?ackTimeoutMillis=3000&subscriptionType=Failover')
    def opened(ws):
        # The key may have been replaced while this was connecting.
        if service_key('lights')!=cfg: return ws.close()
        connected.set()
        print('Light channel connected',flush=True)
    def message(ws,raw):
        packet=json.loads(raw)
        if 'messageId' in packet:
            ws.send(json.dumps(dict(messageId=packet['messageId'])))
            if packet.get('payload'):
                global alert_heard
                alert_heard=time.monotonic()
                try: used=use_alert(*read_alert(cfg['secret'],packet['payload']))
                except Exception as error:
                    print('Light alert',type(error).__name__,flush=True)
                    used=False
                if not used: dirty.set()
    def failed(ws,e):
        print('Light channel issue',type(e).__name__,getattr(e,'status_code',None),flush=True)
    ws=channel['ws']=WebSocketApp(url,header={'username':client,'password':password},
                                  on_open=opened,on_message=message,on_error=failed)
    ws.run_forever(ping_interval=30,ping_timeout=10,sslopt={'ca_certs':certifi.where()})

def refresh_events():
    global lamp_next
    while True:
        dirty.wait()
        now=time.monotonic()
        while event_reads and now-event_reads[0]>3600: event_reads.popleft()
        # At most 20 extra batch calls an hour. Coalesce simultaneous updates.
        if len(event_reads)>=20:
            time.sleep(max(1,3601-(now-event_reads[0])))
            continue
        time.sleep(0.45)
        dirty.clear()
        with lamp_lock:
            if not lamp_cache or not any(r["on"] is not None for r in lamp_cache): continue
            lamp_next=0
        event_reads.append(time.monotonic())
        light_data()
        announce()
        print('Light notification refreshed',flush=True)
        time.sleep(1)

def start_channel():
    with changed:
        if started.is_set() or not set_up("lights"): return
        started.set()
        for fn in (watch_lights,refresh_events):
            threading.Thread(target=fn,daemon=True).start()

def leak_event(now): return ('event: leaks\ndata: '+json.dumps(now)+'\n\n').encode()

def stream(start,token,key,ua,origin):
    if not listeners.acquire(False):
        start('503 Service Unavailable',[])
        return [b'']
    start('200 OK',[('Content-Type','text/event-stream'),('Cache-Control','no-cache, no-transform'),
                    ('X-Accel-Buffering','no'),('Access-Control-Allow-Origin',origin),('Vary','Origin')])
    def events():
        try:
            until=time.monotonic()+170
            ver,heard=generation,news
            yield b': ready\n\n'
            # Catch up on anything that changed while this display was reconnecting.
            if lamp_cache: yield ('data: '+json.dumps(all_lights())+'\n\n').encode()
            wet=leaks_now()
            if wet: yield leak_event(wet)
            while time.monotonic()<until:
                with changed:
                    changed.wait_for(lambda: generation!=ver or news!=heard,timeout=15)
                nudge()
                if news!=heard:
                    # Says only that something changed, never what.
                    heard=news
                    yield b'event: news\ndata: 1\n\n'
                    if ver==generation: continue
                if ver==generation:
                    yield b': ping\n\n'
                    continue
                ver=generation
                if not permitted(key,token,ua): break
                yield ('data: '+json.dumps(all_lights())+'\n\n').encode()
                if leaks_now()!=wet:
                    wet=leaks_now()
                    yield leak_event(wet)
        finally:
            listeners.release()
    return events()
