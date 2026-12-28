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
    if path not in ("/sense","/code","/pair","/devices","/revoke"):
        return reply("404 Not Found")
    if env["REQUEST_METHOD"] == "OPTIONS":
        return reply("204 No Content")
    key = os.getenv("DASHBOARD_KEY","")
    if len(key)<20: return reply("503 Service Unavailable")
    header = env.get("HTTP_AUTHORIZATION","").encode()
    token = header[7:] if header.startswith(b"Bearer ") else b""
    admin = hmac.compare_digest(token,key.encode())
    if path != "/sense":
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
    watts = current()
    if watts is None:
        return reply("503 Service Unavailable")
    return reply("200 OK", {"watts":watts})
