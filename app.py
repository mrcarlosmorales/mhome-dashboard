import hmac, json, os, ssl, threading, time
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

def current():
    global client, next_read, reading
    with lock:
        if time.monotonic() >= next_read:
            try:
                if client is None:
                    instance = api.Senseable()
                    instance.authenticate(os.environ["SENSE_EMAIL"], os.environ["SENSE_PASSWORD"])
                    client = instance
                client.update_realtime()
                reading = round(client._realtime["w"])
                next_read = time.monotonic() + 60
            except Exception:
                client = reading = None
                next_read = time.monotonic() + 300
        return reading

import requests


periods = {"Echo Show":0, "Mac":90, "iPhone":90, "Tesla":30, "Other":30}
registry = "mhome:devices:v1"

def db(*args):
    url = os.environ["UPSTASH_REDIS_REST_URL"].rstrip("/")
    if not url.startswith("https://") or not url.endswith(".upstash.io"):
        raise ValueError("Invalid database host")
    response = requests.post(url,headers={"Authorization":"Bearer "+os.environ["UPSTASH_REDIS_REST_TOKEN"]},
                             json=list(args),timeout=5,allow_redirects=False)
    response.raise_for_status()
    return response.json()["result"]

def identifier(key, token):
    return hmac.digest(key.encode(),b"device:"+token,"sha256").hex()[:32]

def device_type(ua):
    for keyword,kind in [("Tesla","Tesla"),("iPhone","iPhone"),("Silk/","Echo Show"),("Macintosh","Mac")]:
        if keyword in ua: return kind
    return "Other"

def register(key,token,kind,created):
    days = periods[kind]
    data = dict(kind=kind,created=created,expires=created+86400*days if days else 0)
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
    return not record.get("revoked") and (not record["expires"] or record["expires"]>time.time())

def application(env,start):
    try: return handle(env,start)
    except Exception:
        start("503 Service Unavailable",[("Cache-Control","no-store"),("Access-Control-Allow-Origin","https://mrcarlosmorales.github.io")])
        return [b'{}']

def handle(env,start):

    def reply(status, data=None):
        start(status, [("Content-Type","application/json"),("Cache-Control","no-store"),
                       ("Access-Control-Allow-Origin","https://mrcarlosmorales.github.io"),
                       ("Access-Control-Allow-Headers","Authorization"),
                       ("Access-Control-Allow-Methods","GET, POST, OPTIONS")])
        return [json.dumps(data).encode() if data is not None else b""]
    path = env["PATH_INFO"]
    if path not in ("/sense","/events","/code","/pair","/devices","/revoke"):
        return reply("404 Not Found")
    if env["REQUEST_METHOD"] == "OPTIONS":
        return reply("204 No Content")
    key = os.getenv("DASHBOARD_KEY","")
    if len(key)<20: return reply("503 Service Unavailable")
    header = env.get("HTTP_AUTHORIZATION","").encode()
    token = header[7:] if header.startswith(b"Bearer ") else b""
    admin = hmac.compare_digest(token,key.encode())
    if path not in ("/sense","/events"):
        if env["REQUEST_METHOD"]!="POST": return reply("405 Method Not Allowed")
        if path!="/pair" and not admin: return reply("401 Unauthorized")
        arg=env["wsgi.input"].read(min(128,int(env.get("CONTENT_LENGTH") or 0))).decode()
        if path=="/devices":
            rows=db("HGETALL",registry)
            devices=[dict(json.loads(row),id=ident) for ident,row in zip(rows[::2],rows[1::2])]
            return reply("200 OK",{"devices":devices})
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
                    nonce=secrets.token_hex(16)
                    reader=nonce+sign(key,b"reader:"+nonce.encode())[:32]
                    register(key,reader.encode(),kind,int(time.time()))
                    return reply("200 OK",{"token":reader})
            return reply("401 Unauthorized")
    if env["REQUEST_METHOD"]!="GET": return reply("405 Method Not Allowed")
    if not admin and not permitted(key,token,env.get("HTTP_USER_AGENT","")):
        return reply("401 Unauthorized")
    start_channel()
    if path=="/events":
        return stream(start,token,key,env.get("HTTP_USER_AGENT",""))
    watts = current()
    return reply("200 OK", {"watts":watts,"lights":light_data(),"rheem":rheem_data()})

# Only read the five switches configured in the server environment.
import hashlib
import re
lamp_lock = threading.Lock()
lamp_cache = []
lamp_next = token_until = 0
tuya_token = ""
status_only = False

def tuya_get(cfg, path, token=""):
    stamp = str(int(time.time()*1000))
    signed = cfg["client"] + token + stamp + "GET\n" + hashlib.sha256(b"").hexdigest() + "\n\n" + path
    headers = {"client_id":cfg["client"],"t":stamp,"sign_method":"HMAC-SHA256",
               "sign":hmac.digest(cfg["secret"].encode(),signed.encode(),"sha256").hex().upper()}
    if token: headers["access_token"]=token
    response = requests.get("https://openapi.tuyaus.com"+path,headers=headers,timeout=5,allow_redirects=False)
    data = response.json()
    if not data.get("success"):
        print("Lighting API", "status" if token else "auth",str(data.get("code"))[:8],flush=True)
        raise ValueError("Unavailable")
    return data["result"]

def lamp_state(row):
    if row.get("online") is False: return None
    values = {x["code"]:x.get("value") for x in row.get("status",[])}
    for code in ("switch_led","switch_1","switch","switch_led_1"):
        if isinstance(values.get(code),bool): return values[code]
    return None

def light_data():
    global lamp_next, lamp_cache, tuya_token, token_until, status_only
    with lamp_lock:
        now=time.monotonic()
        if now<lamp_next: return lamp_cache
        lamp_cache=[]
        lamp_next=now+(600 if connected.is_set() else 150)
        try:
            cfg=json.loads(os.environ["TUYA_LIGHTS"])
            lights=cfg["lights"]
            if len(lights)!=5 or not all(re.fullmatch("[a-zA-Z0-9]{18,26}",i) for i in lights): return []
            lamp_cache=[dict(name=n,on=None) for n in lights.values()]
            if now>=token_until:
                auth=tuya_get(cfg,"/v1.0/token?grant_type=1")
                tuya_token=auth["access_token"]
                token_until=now+int(auth["expire_time"])-120
            ids=",".join(lights)
            if not status_only:
                try:
                    result=tuya_get(cfg,"/v1.0/devices?device_ids="+ids+"&page_no=1&page_size=5",tuya_token)
                    rows=result["devices"]
                    if not any(r.get("status") for r in rows): status_only=True
                except (KeyError,ValueError,TypeError): status_only=True
            if status_only:
                rows=tuya_get(cfg,"/v1.0/iot-03/devices/status?device_ids="+ids,tuya_token)
            states={r["id"]:lamp_state(r) for r in rows if r["id"] in lights}
            lamp_cache=[dict(name=n,on=states.get(i)) for i,n in lights.items()]
            print("Light readings",sum(x["on"] is not None for x in lamp_cache),"of 5",flush=True)
        except Exception as error:
            print("Light check",type(error).__name__,flush=True)
            token_until=0
            lamp_next=now+310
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

class RheemLogin(Exception): pass

def rheem_post(path, body, token=""):
    headers = dict(RHEEM_HEADERS)
    if token: headers["ClearBlade-UserToken"]=token
    response = requests.post(RHEEM_API+path,headers=headers,json=body,timeout=6,allow_redirects=False)
    if not token and response.status_code in (400,401,403): raise RheemLogin()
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
    return {"state":"ok",
            "target":target if type(target) in (int,float) else None,
            "mode":status.title(),
            "heating":bool(str(row["@RUNNING"]).strip()) if "@RUNNING" in row else None,
            "hot":next((level for name,level in TANK_LEVELS if "ic_tank_"+name in icon),None)}

def rheem_data():
    # Refresh in the background so a slow Rheem reply never delays Sense or lights.
    global rheem_busy
    email, password = os.getenv("RHEEM_EMAIL"), os.getenv("RHEEM_PASSWORD")
    if not email or not password: return None
    worker = None
    with rheem_lock:
        if not rheem_busy and (rheem_cache is None or time.monotonic()>=rheem_next):
            worker = threading.Thread(target=read_rheem,args=(email,password),daemon=True)
            worker.start()
            rheem_busy = True
    if worker and rheem_cache is None: worker.join(2)
    return rheem_cache or {"state":"loading"}

def read_rheem(email, password):
    global rheem_cache, rheem_next, rheem_token, rheem_busy
    now = time.monotonic()
    token, wait = rheem_token, 300
    try:
        if not token:
            auth=rheem_post("/user/auth",{"email":email,"password":password})
            if not auth.get("options",{}).get("success"): raise RheemLogin()
            token=auth["user_token"]
        data=rheem_post("/code/"+RHEEM_APP+"/getUserDataForApp",{"resource":"friedrich"},token)
        if not data.get("success"): raise ValueError("Unavailable")
        # "equiptments" is Rheem's own spelling.
        heater=next((e for place in data["results"]["locations"]
                     for e in place.get("equiptments",[]) if e.get("device_type")=="WH"),None)
        result=heater_state(heater) if heater else {"state":"missing"}
        print("Rheem reading",result["state"],flush=True)
    except Exception as error:
        # Wait an hour after a rejected login so retries cannot lock the account.
        rejected=isinstance(error,RheemLogin)
        print("Rheem check",type(error).__name__,flush=True)
        token=""
        result={"state":"login" if rejected else "unavailable"}
        if rejected: wait=3600
    with rheem_lock:
        rheem_token, rheem_cache, rheem_next, rheem_busy = token, result, now+wait, False

# Encrypted events are invalidation signals only. Read state through signed GETs.
from websocket import WebSocketApp
from collections import deque
changed=threading.Condition()
generation=0
dirty=threading.Event()
started=threading.Event()
connected=threading.Event()
event_reads=deque()
listeners=threading.BoundedSemaphore(12)

def announce():
    global generation
    with changed:
        generation+=1
        changed.notify_all()

def watch_lights():
    cfg=json.loads(os.environ['TUYA_LIGHTS'])
    client=cfg['client']
    def md5(s):
        return hashlib.md5(s.encode()).hexdigest()
    password=md5(client+md5(cfg['secret']))[8:24]
    url=('wss://mqe.tuyaus.com:8285/ws/v2/consumer/persistent/'+client+
         '/out/event/'+client+'-sub?ackTimeoutMillis=3000&subscriptionType=Failover')
    def opened(ws):
        connected.set()
        print('Light channel connected',flush=True)
    def message(ws,raw):
        packet=json.loads(raw)
        if 'messageId' in packet:
            if packet.get('payload'): dirty.set()
            ws.send(json.dumps(dict(messageId=packet['messageId'])))
    def failed(ws,e):
        print('Light channel issue',type(e).__name__,getattr(e,'status_code',None),flush=True)
    while True:
        try:
            ws=WebSocketApp(url,header={'username':client,'password':password},
                            on_open=opened,on_message=message,on_error=failed)
            ws.run_forever(ping_interval=30,ping_timeout=10,sslopt={'ca_certs':certifi.where()})
        except Exception as e:
            print('Light channel retry',type(e).__name__,flush=True)
        connected.clear()
        time.sleep(30)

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
        if started.is_set() or not os.getenv("TUYA_LIGHTS"): return
        started.set()
        for fn in (watch_lights,refresh_events):
            threading.Thread(target=fn,daemon=True).start()

def stream(start,token,key,ua):
    if not listeners.acquire(False):
        start('503 Service Unavailable',[])
        return [b'']
    start('200 OK',[('Content-Type','text/event-stream'),('Cache-Control','no-cache, no-transform'),
                    ('X-Accel-Buffering','no'),('Access-Control-Allow-Origin','https://mrcarlosmorales.github.io')])
    def events():
        try:
            until=time.monotonic()+170
            ver=generation
            yield b': ready\n\n'
            while time.monotonic()<until:
                with changed:
                    changed.wait_for(lambda: generation!=ver,timeout=15)
                if ver==generation:
                    yield b': ping\n\n'
                    continue
                ver=generation
                if not permitted(key,token,ua): break
                yield ('data: '+json.dumps(lamp_cache)+'\n\n').encode()
        finally:
            listeners.release()
    return events()
