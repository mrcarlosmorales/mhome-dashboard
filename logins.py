"""Keeps each service's connection, encrypted, so MHome never has to store a password.

The database holds the locked copy and Render holds the key, so neither is enough alone.
"""
import base64, hmac, json, os, threading, time
from cryptography.fernet import Fernet, InvalidToken

STORE = "mhome:logins:v1"

class Refused(Exception):
    """A login the service didn't accept. The reason is shown to the owner."""

class NotConnected(Exception):
    """The saved connection has ended, so an owner has to log in again."""

class Vault:
    def __init__(self, db):
        self.db, self.lock, self.known, self.starts = db, threading.RLock(), {}, {}
    def box(self):
        return Fernet(base64.urlsafe_b64encode(hmac.digest(os.environ["DASHBOARD_KEY"].encode(),b"saved-logins","sha256")))
    def record(self, name, fresh=False):
        """What is saved, or None. A copy that can't be opened counts as an ended connection."""
        with self.lock:
            if fresh or name not in self.known:
                row = self.db("HGET",STORE,name)
                try: self.known[name] = json.loads(self.box().decrypt(row.encode())) if row else None
                except (InvalidToken,ValueError): self.known[name] = {"token":None,"since":0}
            return self.known[name]
    def token(self, name, fresh=False):
        return (self.record(name,fresh) or {}).get("token")
    def save(self, name, token, new=False):
        """Pass new after a login with a password. A renewal keeps the original date."""
        with self.lock:
            old = None if new else self.known.get(name)
            value = {"token":token,"since":(old or {}).get("since") or int(time.time())}
            self.known[name] = value
            self.db("HSET",STORE,name,self.box().encrypt(json.dumps(value).encode()).decode())
    def forget(self, name):
        with self.lock:
            self.db("HDEL",STORE,name)
            self.known[name] = None
    def allowed(self, name):
        """Slow down repeated logins, so a mistake can't lock the account or send a pile of texts."""
        with self.lock:
            now = time.monotonic()
            recent = self.starts[name] = [t for t in self.starts.get(name,[]) if now-t<3600]
            if recent and now-recent[-1]<20 or len(recent)>=5: return False
            recent.append(now)
            return True
