import hmac, json, os, ssl, threading, time
import certifi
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
                       ("Access-Control-Allow-Methods","GET, OPTIONS")])
        return [json.dumps(data).encode() if data is not None else b""]
    if env["PATH_INFO"] != "/sense":
        return reply("404 Not Found")
    if env["REQUEST_METHOD"] == "OPTIONS":
        return reply("204 No Content")
    if env["REQUEST_METHOD"] != "GET":
        return reply("405 Method Not Allowed")
    key = os.getenv("DASHBOARD_KEY","")
    if len(key)<20 or not hmac.compare_digest(env.get("HTTP_AUTHORIZATION","").encode(), ("Bearer "+key).encode()):
        return reply("401 Unauthorized")
    watts = current()
    if watts is None:
        return reply("503 Service Unavailable")
    return reply("200 OK", {"watts":watts})
