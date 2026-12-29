"""Can this service use the kind of connection (UDP) a private link home needs?

Sends one standard STUN "hello" to well-known public servers and waits for the reply.
It never contacts the home, and it reports only which servers answered.
"""
import secrets, socket, threading, time

SERVERS = (("Google","stun.l.google.com",19302),("Cloudflare","stun.cloudflare.com",3478),("Twilio","global.stun.twilio.com",3478))
COOKIE = bytes.fromhex("2112a442")
once = threading.Lock()

def hello(host, port, tries=3, wait=1.5):
    """"ok" if the server answered, "silent" if it didn't, "refused" if nothing could be sent, "name" if it wasn't found."""
    try: found = socket.getaddrinfo(host,port,socket.AF_INET,socket.SOCK_DGRAM)[0][4]
    except OSError: return "name"
    ident = secrets.token_bytes(12)
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            s.connect(found)
            for _ in range(tries):
                s.send(b"\x00\x01\x00\x00"+COOKIE+ident)
                end = time.monotonic()+wait
                while (left := end-time.monotonic())>0:
                    s.settimeout(left)
                    try: back = s.recv(1024)
                    except TimeoutError: break
                    if back[:2]==b"\x01\x01" and back[4:20]==COOKIE+ident: return "ok"
    except OSError: return "refused"
    return "silent"

def run():
    """None if a test is already running."""
    if not once.acquire(blocking=False): return None
    try:
        rows = [None]*len(SERVERS)
        def one(i): rows[i] = {"name":SERVERS[i][0],"result":hello(*SERVERS[i][1:])}
        threads = [threading.Thread(target=one,args=(i,),daemon=True) for i in range(len(SERVERS))]
        for t in threads: t.start()
        end = time.monotonic()+12
        for t in threads: t.join(max(0,end-time.monotonic()))
        rows = [r or {"name":SERVERS[i][0],"result":"silent"} for i,r in enumerate(rows)]
    finally: once.release()
    got = {r["result"] for r in rows}
    return {"works":True if "ok" in got else None if got=={"name"} else False,"servers":rows}
