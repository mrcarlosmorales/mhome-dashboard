"""Invite-only accounts with passkeys. No one can register without an invitation."""
import base64, hashlib, hmac, json, re, secrets, threading, time
from collections import deque
from webauthn import (generate_authentication_options, generate_registration_options, options_to_json,
                      verify_authentication_response, verify_registration_response)
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                      ResidentKeyRequirement, UserVerificationRequirement)

# Each address has its own passkeys. The first is used when a request names neither.
ORIGINS = ["https://mrcarlosmorales.github.io","https://dashboard.themoraleshome.com"]
def domain(origin): return origin.split("://")[1].split(":")[0]
USERS = "mhome:users:v1"
PASSKEYS = "mhome:passkeys:v1"
LOG = "mhome:log:v1"
INVITE_HOURS = 48
ADMIN_SECONDS = 900
PUBLIC = ("/auth/invite","/auth/register","/auth/options","/auth/login","/auth/logout")
ADMIN = ("/admin/list","/admin/invite","/admin/approve","/admin/remove","/admin/forget")
PATHS = PUBLIC+ADMIN

class Refuse(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message

lock = threading.Lock()
attempts = deque()
used = {}

def encode(raw): return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
def decode(text): return base64.urlsafe_b64decode(text+"="*(-len(text)%4))
def mac(key, label, value): return hmac.digest(key.encode(),b"accounts:"+label+b":"+value,"sha256")

def limit():
    # Cap public attempts so strangers cannot use up the free database allowance.
    now=time.monotonic()
    while attempts and now-attempts[0]>60: attempts.popleft()
    if len(attempts)>=40: raise Refuse("429 Too Many Requests","Too many attempts. Wait a minute.")
    attempts.append(now)

def new_challenge(key, purpose):
    raw=secrets.token_bytes(16)+int(time.time()+300).to_bytes(4,"big")
    return raw+mac(key,b"challenge",purpose+raw)[:16]

def spend_challenge(key, purpose, credential):
    """Return the challenge if this server issued it for this purpose, recently, and only once."""
    try: raw=decode(json.loads(decode(credential["response"]["clientDataJSON"]))["challenge"])
    except Exception: raise Refuse("400 Bad Request","That didn’t work. Try again.")
    now=time.time()
    for old in [c for c,until in used.items() if until<now]: del used[old]
    if (len(raw)!=36 or not hmac.compare_digest(raw[20:],mac(key,b"challenge",purpose+raw[:20])[:16])
            or int.from_bytes(raw[16:20],"big")<now or raw in used):
        raise Refuse("400 Bad Request","That took too long. Try again.")
    used[raw]=now+300
    return raw

def new_invite(key):
    nonce=secrets.token_hex(16)
    return nonce+mac(key,b"invite",nonce.encode()).hex()[:32]

def admin_token(key, user):
    body=f"adm.{int(time.time()+ADMIN_SECONDS):08x}.{user}"
    return body+"."+mac(key,b"admin",body.encode()).hex()

class Accounts:
    def __init__(self, db, open_session, close_sessions, close_session, device_type):
        self.db, self.open_session, self.close_sessions = db, open_session, close_sessions
        self.close_session, self.device_type = close_session, device_type

    def row(self, table, ident):
        value=self.db("HGET",table,ident)
        return json.loads(value) if value else None
    def rows(self, table):
        flat=self.db("HGETALL",table)
        return {k:json.loads(v) for k,v in zip(flat[::2],flat[1::2])}
    def save(self, table, ident, value): self.db("HSET",table,ident,json.dumps(value))
    def log(self, what, who=""):
        self.db("LPUSH",LOG,json.dumps({"t":int(time.time()),"what":what,"who":who}))
        self.db("LTRIM",LOG,0,49)

    def owner(self, key, token):
        """The owner's ID if this is a fresh admin token for someone who is still an owner."""
        text=token.decode("ascii","ignore")
        if not re.fullmatch(r"adm\.[0-9a-f]{8}\.[0-9a-f]{16}\.[0-9a-f]{64}",text): return None
        body,sig=text.rsplit(".",1)
        if not hmac.compare_digest(sig,mac(key,b"admin",body.encode()).hex()): return None
        _,until,ident=body.split(".")
        if int(until,16)<time.time(): return None
        user=self.row(USERS,ident)
        return ident if user and user["role"]=="owner" else None

    def invited(self, key, token):
        if (not isinstance(token,str) or not re.fullmatch("[0-9a-f]{64}",token)
                or not hmac.compare_digest(token[32:],mac(key,b"invite",token[:32].encode()).hex()[:32])):
            raise Refuse("403 Forbidden","This invitation isn’t valid. Ask for a new one.")
        digest=hashlib.sha256(token.encode()).hexdigest()
        for ident,user in self.rows(USERS).items():
            if user.get("invite")==digest and user["invite_until"]>time.time(): return ident,user
        raise Refuse("403 Forbidden","This invitation was already used or has expired. Ask for a new one.")

    def public(self, path, key, token, data, ua, origin):
        kind=self.device_type(ua)
        if path=="/auth/options":
            options=generate_authentication_options(rp_id=domain(origin),challenge=new_challenge(key,b"login"),timeout=300000,
                                                    user_verification=UserVerificationRequirement.REQUIRED)
            return {"options":json.loads(options_to_json(options))}
        limit()
        if path=="/auth/logout":
            self.close_session(key,token)
            return {"ok":True}
        with lock:
            if path=="/auth/login": return self.login(key,data,kind,origin)
            ident,user=self.invited(key,data.get("invite"))
            purpose=b"register:"+user["invite"].encode()
            if path=="/auth/invite":
                mine=[PublicKeyCredentialDescriptor(id=decode(c)) for c,p in self.rows(PASSKEYS).items() if p["user"]==ident]
                options=generate_registration_options(
                    rp_id=domain(origin),rp_name="MHome",user_name=user["name"],user_display_name=user["name"],
                    user_id=ident.encode(),challenge=new_challenge(key,purpose),timeout=300000,exclude_credentials=mine,
                    authenticator_selection=AuthenticatorSelectionCriteria(
                        resident_key=ResidentKeyRequirement.REQUIRED,user_verification=UserVerificationRequirement.REQUIRED))
                return {"name":user["name"],"options":json.loads(options_to_json(options))}
            credential=data.get("credential")
            challenge=spend_challenge(key,purpose,credential)
            try:
                made=verify_registration_response(credential=credential,expected_challenge=challenge,expected_rp_id=domain(origin),
                                                  expected_origin=origin,require_user_verification=True)
            except Exception: raise Refuse("400 Bad Request","The passkey couldn’t be verified. Try again.")
            name=encode(made.credential_id)
            if self.row(PASSKEYS,name): raise Refuse("400 Bad Request","That passkey is already registered.")
            # Only an invitation created with the dashboard key skips the owner's approval.
            approved=bool(user.pop("auto",False))
            for field in ("invite","invite_until"): user.pop(field,None)
            self.save(USERS,ident,user)
            self.save(PASSKEYS,name,{"user":ident,"key":encode(made.credential_public_key),"count":made.sign_count,
                                     "device":kind,"created":int(time.time()),"last":0,"approved":approved})
            self.log("Registered on "+kind+("" if approved else ", waiting for approval"),user["name"])
            return {"status":"ready" if approved else "waiting","name":user["name"]}

    def login(self, key, data, kind, origin):
        credential=data.get("credential")
        challenge=spend_challenge(key,b"login",credential)
        name=credential.get("id") if isinstance(credential.get("id"),str) else ""
        passkey=self.row(PASSKEYS,name) if re.fullmatch("[A-Za-z0-9_-]{8,1400}",name) else None
        user=self.row(USERS,passkey["user"]) if passkey else None
        if not user:
            self.log("Refused: unknown or removed passkey on "+kind)
            raise Refuse("403 Forbidden","This passkey doesn’t have access.")
        try:
            result=verify_authentication_response(
                credential=credential,expected_challenge=challenge,expected_rp_id=domain(origin),expected_origin=origin,
                credential_public_key=decode(passkey["key"]),credential_current_sign_count=passkey["count"],
                require_user_verification=True)
        except Exception:
            self.log("Refused: passkey check failed on "+kind,user["name"])
            raise Refuse("403 Forbidden","The passkey couldn’t be verified.")
        if not passkey["approved"]:
            raise Refuse("403 Forbidden","You’re registered, but still waiting for approval.")
        self.save(PASSKEYS,name,dict(passkey,count=result.new_sign_count,last=int(time.time())))
        if data.get("admin"):
            if user["role"]!="owner": raise Refuse("403 Forbidden","Only the owner can manage access.")
            self.log("Opened Manage access on "+kind,user["name"])
            return {"admin":admin_token(key,passkey["user"]),"name":user["name"],"seconds":ADMIN_SECONDS}
        self.log("Logged in on "+kind,user["name"])
        return {"token":self.open_session(key,passkey["user"],kind),"name":user["name"],"role":user["role"]}

    def manage(self, path, key, master, me, data):
        """Owner actions. `master` means the dashboard key itself was used."""
        ident=data.get("id")
        with lock:
            users=self.rows(USERS)
            if path=="/admin/list":
                keys=self.rows(PASSKEYS)
                return {"me":me,"users":[dict(id=i,name=u["name"],role=u["role"],last4=u.get("last4",""),
                                              invited=u.get("invite_until",0)) for i,u in users.items()],
                        "passkeys":[dict(id=c,**{k:p[k] for k in ("user","device","created","last","approved")}) for c,p in keys.items()],
                        "log":[json.loads(x) for x in self.db("LRANGE",LOG,0,49)]}
            if path=="/admin/invite":
                if ident is not None:
                    user=users.get(ident)
                    if not user: raise Refuse("404 Not Found","That person no longer has access.")
                else:
                    name=" ".join(str(data.get("name") or "").split())
                    if not 1<=len(name)<=40: raise Refuse("400 Bad Request","Enter a name of up to 40 characters.")
                    if len(users)>=30: raise Refuse("400 Bad Request","Remove someone before adding more people.")
                    owner=data.get("role")=="owner"
                    if owner and not master: raise Refuse("403 Forbidden","Use the dashboard key to add an owner.")
                    ident=secrets.token_hex(8)
                    # Keep only the last four digits, enough to recognize who was invited.
                    user={"name":name,"role":"owner" if owner else "member","created":int(time.time()),
                          "last4":re.sub(r"\D","",str(data.get("phone") or ""))[-4:]}
                token=new_invite(key)
                user.update(invite=hashlib.sha256(token.encode()).hexdigest(),invite_until=int(time.time())+INVITE_HOURS*3600,
                            auto=bool(master and user["role"]=="owner"))
                self.save(USERS,ident,user)
                self.log("Invitation created",user["name"])
                return {"id":ident,"name":user["name"],"invite":token,"hours":INVITE_HOURS}
            if path in ("/admin/approve","/admin/forget"):
                passkey=self.row(PASSKEYS,str(ident))
                if not passkey: raise Refuse("404 Not Found","That passkey no longer exists.")
                user=users.get(passkey["user"]) or {"name":"","role":"member"}
                if path=="/admin/approve":
                    self.save(PASSKEYS,ident,dict(passkey,approved=True))
                    self.log("Approved on "+passkey["device"],user["name"])
                    return {"ok":True}
                rest=[c for c,p in self.rows(PASSKEYS).items() if p["user"]==passkey["user"] and p["approved"] and c!=ident]
                if user["role"]=="owner" and passkey["approved"] and not rest and not master:
                    raise Refuse("400 Bad Request","This is the owner’s only passkey.")
                self.db("HDEL",PASSKEYS,ident)
                # Sessions aren't tied to one passkey, so end all of them. Remaining passkeys can log in again.
                if passkey["approved"]: self.close_sessions(passkey["user"])
                self.log("Passkey removed",user["name"])
                return {"ok":True}
            user=users.get(ident) if isinstance(ident,str) else None
            if not user: raise Refuse("404 Not Found","That person no longer has access.")
            if user["role"]=="owner" and not master: raise Refuse("403 Forbidden","Use the dashboard key to remove an owner.")
            for name,passkey in self.rows(PASSKEYS).items():
                if passkey["user"]==ident: self.db("HDEL",PASSKEYS,name)
            self.db("HDEL",USERS,ident)
            self.close_sessions(ident)
            self.log("Access removed",user["name"])
            return {"ok":True}

    def handle(self, path, key, token, master, me, body, ua, origin):
        """Return (status, data) for one request."""
        try:
            try: data=json.loads(body or "{}")
            except ValueError: data=None
            if not isinstance(data,dict): raise Refuse("400 Bad Request","Bad request.")
            if path in PUBLIC: return "200 OK",self.public(path,key,token,data,ua,origin)
            if not master and not me: raise Refuse("401 Unauthorized","Confirm it’s you again.")
            return "200 OK",self.manage(path,key,master,me,data)
        except Refuse as refusal:
            return refusal.status,{"error":refusal.message}
