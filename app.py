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

def application(env, start):
    def reply(status, data=None):
        start(status, [("Content-Type","application/json"),("Cache-Control","no-store"),
                       ("Access-Control-Allow-Origin","https://mrcarlosmorales.github.io"),
                       ("Access-Control-Allow-Headers","Authorization"),
                       ("Access-Control-Allow-Methods","GET, POST, OPTIONS")])
        return [json.dumps(data).encode() if data is not None else b""]
    path = env["PATH_INFO"]
    if path not in ("/sense","/code","/pair"):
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
        with pair_lock:
            if path=="/code":
                if not admin: return reply("401 Unauthorized")
                code = f"{secrets.randbelow(1000000):06}"
                pending.update(code=code.encode(),until=time.monotonic()+300,tries=5)
                return reply("200 OK",{"code":code})
            if pending.get("tries",0)>0 and time.monotonic()<pending["until"]:
                pending["tries"]-=1
                if hmac.compare_digest(token,pending["code"]):
                    pending.clear()
                    nonce=f"{int(time.time())+30*86400:08x}"+secrets.token_hex(12)
                    return reply("200 OK",{"token":nonce+"."+sign(key,nonce.encode())})
            return reply("401 Unauthorized")
    if env["REQUEST_METHOD"]!="GET": return reply("405 Method Not Allowed")
    if not admin and not valid_reader(key,token):
        return reply("401 Unauthorized")
    watts = current()
    if watts is None:
        return reply("503 Service Unavailable")
    return reply("200 OK", {"watts":watts})
