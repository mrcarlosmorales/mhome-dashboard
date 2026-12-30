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
        # Renewed connections the database hasn't accepted yet.
        self.unsaved, self.saving = set(), False
    def box(self):
        return Fernet(base64.urlsafe_b64encode(hmac.digest(os.environ["DASHBOARD_KEY"].encode(),b"saved-logins","sha256")))
    def record(self, name, fresh=False):
        """What is saved, or None. A copy that can't be opened counts as an ended connection."""
        with self.lock:
            # An unsaved renewal is newer than the database's copy, so never read over it.
            if name not in self.unsaved and (fresh or name not in self.known):
                row = self.db("HGET",STORE,name)
                try: self.known[name] = json.loads(self.box().decrypt(row.encode())) if row else None
                except (InvalidToken,ValueError): self.known[name] = {"token":None,"since":0}
            return self.known[name]
    def token(self, name, fresh=False):
        return (self.record(name,fresh) or {}).get("token")
    def save(self, name, token, new=False):
        """Pass new after a login with a password. A renewal keeps the original date.

        The old connection stops working once it is renewed, so a renewal is kept and retried until it is saved.
        """
        with self.lock:
            old = None if new else self.known.get(name)
            self.known[name] = {"token":token,"since":(old or {}).get("since") or int(time.time())}
            try: self.write(name)
            except Exception as error:
                if new:
                    self.known.pop(name)
                    self.unsaved.discard(name)
                    raise
                print("Saving",name,"again soon",type(error).__name__,flush=True)
                self.unsaved.add(name)
                if not self.saving:
                    self.saving = True
                    threading.Thread(target=self.retry,daemon=True).start()
    def write(self, name):
        self.db("HSET",STORE,name,self.box().encrypt(json.dumps(self.known[name]).encode()).decode())
        self.unsaved.discard(name)
    def retry(self, waits=(2,5,10,20,30)):
        turn = 0
        while True:
            time.sleep(waits[min(turn,len(waits)-1)])
            turn += 1
            with self.lock:
                for name in list(self.unsaved):
                    try:
                        self.write(name)
                        print("Saved",name,"after a delay",flush=True)
                    except Exception: pass
                if not self.unsaved:
                    self.saving = False
                    return
    def forget(self, name):
        with self.lock:
            self.db("HDEL",STORE,name)
            self.unsaved.discard(name)
            self.known[name] = None
    def allowed(self, name):
        """Slow down repeated logins, so a mistake can't lock the account or send a pile of texts."""
        with self.lock:
            now = time.monotonic()
            recent = self.starts[name] = [t for t in self.starts.get(name,[]) if now-t<3600]
            if recent and now-recent[-1]<20 or len(recent)>=5: return False
            recent.append(now)
            return True
