"""Govee lights through Govee's official developer service. It reads them, turns them on or
off, and sets how they look: colors, brightness, sections, scenes and music modes. Nothing else.

The owner asks for a key in the Govee Home app and pastes it into Settings.
"""
import re, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
import requests
from logins import Refused

API = "https://openapi.api.govee.com/router/api/v1/"
POWER = ("devices.capabilities.on_off","powerSwitch")
# What else can be set: a color as one number, a white tone in kelvin, and brightness in percent.
EXTRAS = {"color":("devices.capabilities.color_setting","colorRgb"),"kelvin":("devices.capabilities.color_setting","colorTemperatureK"),
          "bright":("devices.capabilities.range","brightness")}
PARTS = (("devices.capabilities.segment_color_setting","segmentedColorRgb"),("devices.capabilities.segment_color_setting","segmentedBrightness"))
MUSIC = ("devices.capabilities.music_setting","musicMode")
# Lists of ready-made looks, by the name Govee uses for each.
SCENES = {"scenes":"lightScene","diy":"diyScene","snapshots":"snapshot","night":"nightlightScene","preset":"presetScene","input":"hdmiSource"}
TOGGLES = {"gradientToggle":"Blend between sections","dreamViewToggle":"DreamView","nightlightToggle":"Night light","mainLightToggle":"Main light",
           "backgroundLightToggle":"Background light","leftLightToggle":"Left light","rightLightToggle":"Right light","backLightToggle":"Back light",
           "pillarLightToggle":"Pillar light","baseLightToggle":"Base light"}
WIDEST = {"color":(0,0xffffff),"kelvin":(1000,12000),"bright":(0,100)}
MOST = 10
# Lights whose every spot can be colored over the home Wi-Fi, which only the iPhone and iPad app can do.
SPOTS = {"H6176":60}
MOVES = ("slide","back","bounce","fill","wipe")

class Problem(Exception):
    def __init__(self, code): self.code = code

def text(value, size=30):
    return " ".join(str(value or "").split())[:size]

def ask(key, path, payload=None):
    head = {"Govee-API-Key":key,"Content-Type":"application/json"}
    if payload is None: answer = requests.get(API+path,headers=head,timeout=10,allow_redirects=False)
    else: answer = requests.post(API+path,headers=head,timeout=10,allow_redirects=False,json={"requestId":str(uuid.uuid4()),"payload":payload})
    try: data = answer.json()
    except ValueError: data = {}
    code = data.get("code",answer.status_code) if isinstance(data,dict) else answer.status_code
    if answer.status_code!=200 or code!=200: raise Problem(answer.status_code if answer.status_code!=200 else code)
    return data

def limits(capabilities):
    """What this light lets you set, with the lowest and highest value Govee allows."""
    found = {}
    for c in capabilities:
        for name,kind in EXTRAS.items():
            if (c.get("type"),c.get("instance"))!=kind: continue
            span, (low,high) = (c.get("parameters") or {}).get("range") or {}, WIDEST[name]
            least, most = span.get("min"), span.get("max")
            if type(least) is int and type(most) is int and low<=least<most<=high: found[name] = [least,most]
    return found

def choices(capabilities, instance, kind=None):
    """The looks in one of Govee's lists, as (name, how to ask for it, Govee's value). kind is how the light itself says to ask."""
    rows = []
    for c in capabilities:
        if c.get("instance")!=instance: continue
        for o in (c.get("parameters") or {}).get("options") or []:
            if isinstance(o,dict) and o.get("value") is not None and text(o.get("name"),40): rows.append((text(o["name"],40),(kind or c.get("type"),instance),o["value"]))
    return rows[:300]

def extras(capabilities):
    """What this light can do besides one color, white and brightness."""
    more = {"sections":None,"music":None,"toggles":[],"groups":{},"kinds":{}}
    def field(c, name): return next((f for f in (c.get("parameters") or {}).get("fields") or [] if f.get("fieldName")==name),{})
    def span(f, low, high):
        r = f.get("range") or {}
        return [max(low,r["min"]),min(high,r["max"])] if type(r.get("min")) is int and type(r.get("max")) is int and r["min"]<r["max"] else None
    for c in capabilities:
        kind = (c.get("type"),c.get("instance"))
        if kind==PARTS[0]:
            part = field(c,"segment")
            last, listed = (part.get("elementRange") or {}).get("max"), part.get("options") or []
            count = last+1 if type(last) is int else len(listed)
            most = (part.get("size") or {}).get("max")
            if 2<=count<=100: more["sections"] = {"count":count,"most":min(count,most) if type(most) is int and most>0 else count,"levels":None}
        elif kind==MUSIC:
            modes = [(text(o.get("name"),40),o["value"]) for o in field(c,"musicMode").get("options") or [] if o.get("value") is not None and text(o.get("name"))]
            if modes: more["music"] = {"modes":modes,"range":span(field(c,"sensitivity"),0,100) or [0,100],"auto":bool(field(c,"autoColor"))}
        elif kind[0]=="devices.capabilities.toggle" and kind[1] in TOGGLES: more["toggles"].append(kind[1])
        else:
            group = next((g for g,i in SCENES.items() if i==kind[1]),None)
            if group: more["kinds"][group], more["groups"][group] = kind[0], choices([c],kind[1])
    if more["sections"]: more["sections"]["levels"] = next((span(field(c,"brightness"),0,100) for c in capabilities if (c.get("type"),c.get("instance"))==PARTS[1]),None)
    return more

def find(key):
    """Lights that can be turned on and off. Leaves out groups, which Govee lists as if they were devices."""
    lights, names = [], set()
    for d in ask(key,"user/devices").get("data") or []:
        can = [(c.get("type"),c.get("instance")) for c in d.get("capabilities") or []]
        if d.get("type")!="devices.types.light" or POWER not in can or not d.get("sku") or not d.get("device"): continue
        base = name = text(d.get("deviceName")) or "Govee light"
        n = 2
        # Each name has to be different, because the page says which light to switch by its name.
        while name in names: name, n = base[:26]+" "+str(n), n+1
        names.add(name)
        lights.append({"name":name,"at":{"sku":d["sku"],"device":d["device"]},"can":limits(d["capabilities"]),"more":extras(d["capabilities"])})
    return lights[:MOST]

def look(key, at):
    """Whether it's on, and how it looks. On is None when the light is offline or Govee doesn't know."""
    found = {(c.get("type"),c.get("instance")):(c.get("state") or {}).get("value")
             for c in (ask(key,"device/state",at).get("payload") or {}).get("capabilities") or []}
    if found.get(("devices.capabilities.online","online")) is False: return None, {}, {}
    value = found.get(POWER)
    shows = {}
    for name,kind in EXTRAS.items():
        number, (low,high) = found.get(kind), WIDEST[name]
        # Govee sends 0 for the color of a light showing white, and 0 kelvin for one showing a color.
        if type(number) is int and max(low,1)<=number<=high: shows[name] = number
    if "kelvin" in shows: shows.pop("color",None)
    return (bool(value) if value in (0,1) and value!="" else None), shows, {t:bool(v) for (_,t),v in found.items() if t in TOGGLES and type(v) in (int,bool)}

class Govee:
    def __init__(self, vault, changed=lambda:None, load=lambda:None, save=lambda value:None, kept=lambda:{}, keep=lambda value:None):
        # load and save keep which light is on the roof of the house drawing. None means it isn't known yet.
        self.vault, self.changed, self.load, self.save, self.lock, self.top = vault, changed, load, save, threading.RLock(), None
        # kept and keep do the same for what each light was last set to show, by device.
        self.recall, self.keep, self.kept, self.sending = kept, keep, None, threading.Lock()
        self.clear()

    def clear(self):
        with self.lock:
            self.lights, self.listed, self.states, self.looks, self.held, self.next, self.state = None, 0, {}, {}, {}, 0, "loading"
            self.flags, self.scenes = {}, {}
            self.switched, self.turn = [], getattr(self,"turn",0)+1

    def connect(self, key):
        key = key.strip()
        if not re.fullmatch(r"[A-Za-z0-9-]{20,100}",key): raise Refused("token")
        try: found = find(key)
        except Problem as problem:
            print("Govee login refused",problem.code,flush=True)
            if problem.code in (400,401,403): raise Refused("token")
            if problem.code==429: raise Refused("limit")
            raise ValueError("Unavailable")
        if not found: raise Refused("none")
        self.vault.save("govee",key,True)
        self.clear()
        return "ok"

    def forget(self):
        self.vault.forget("govee")
        self.clear()

    def list(self):
        with self.lock:
            return [{"name":l["name"],"on":self.states.get(l["name"]),"via":"govee","can":l["can"],"look":dict(self.looks.get(l["name"]) or {}),
                     "roof":bool(self.top) and l["at"]["device"]==self.top,"effect":self.mind(l).get("effect"),"flip":bool(self.mind(l).get("flip")),"bulbs":SPOTS.get(l["at"]["sku"]) or self.mind(l).get("bulbs")}
                    for l in self.lights or []]

    def mind(self, light): return (self.kept or {}).get(light["at"]["device"]) or {}

    def roof(self, name):
        """Choose which light is drawn along the roof, or none with an empty name. Returns why it couldn't, or None."""
        with self.lock: light = next((l for l in self.lights or [] if l["name"]==name),None)
        if name!="" and not light: return "changed"
        top = light["at"]["device"] if light else ""
        self.save(top)
        with self.lock: self.top = top
        self.changed()
        return None

    def read(self):
        """Take a reading if one is due. Govee allows 10,000 requests a day, so more lights means fewer readings."""
        with self.lock:
            now, turn = time.monotonic(), self.turn
            if now<self.next: return {"state":self.state}
            lights, listed = self.lights, self.listed
        key = self.vault.token("govee")
        if not key: return {"state":"connect"}
        wait = 120
        if self.top is None:
            try:
                top = self.load() or ""
                with self.lock:
                    if self.top is None: self.top = top
            except Exception as error: print("Roof choice",type(error).__name__,flush=True)
        if self.kept is None:
            try: saved = self.recall()
            except Exception as error: saved = print("Govee memory",type(error).__name__,flush=True)
            # If it can't be read, start empty in memory. Nothing is written until someone sets a new look.
            with self.lock: self.kept = saved if isinstance(saved,dict) else {}
        try:
            if lights is None or now>=listed: lights, listed = find(key), now+3600
            def one(light):
                try: return look(key,light["at"])
                except Problem as problem:
                    if problem.code in (401,403,429): raise
                    return None, {}, {}
            with ThreadPoolExecutor(4) as pool: values = list(pool.map(one,lights))
            state, wait = ("ok" if any(on is not None for on,_,_ in values) else "offline") if lights else "missing", max(60,11*len(lights))
        except Problem as problem:
            print("Govee",problem.code,flush=True)
            state, values = "connect" if problem.code in (401,403) else "unavailable", None
            wait = 1800 if problem.code==429 else 600 if state=="connect" else 120
        except requests.RequestException as error:
            print("Govee",type(error).__name__,flush=True)
            # Try again soon after a first miss, while the last reading is still showing.
            state, values, wait = "unavailable", None, 30 if self.state=="ok" else 120
        with self.lock:
            # Someone may have connected again or disconnected while this was being read.
            if turn!=self.turn: return {"state":self.state}
            now, before = time.monotonic(), self.list()
            # One failed reading is often a blip, so keep showing the last one until a second fails.
            if values is None and (self.state!="ok" or state=="connect"): self.states = {}
            self.state, self.next = state, now+wait
            if values is None: pass
            else:
                self.lights, self.listed = lights, listed
                self.states = {l["name"]:v[0] for l,v in zip(lights,values)}
                self.looks = {l["name"]:v[1] for l,v in zip(lights,values)}
                self.flags = {l["name"]:v[2] for l,v in zip(lights,values)}
                for l,(on,shows,_) in zip(lights,values): self.settle(l,on,shows)
                # Govee can keep reporting the old state for a few seconds after a change.
                self.held = {k:h for k,h in self.held.items() if h[1]>now}
                for (name,what),(value,_) in self.held.items():
                    if self.states.get(name) is not None: self.show(name,what,value)
            print("Govee lights",len([v for v in self.states.values() if v is not None]),"of",len(self.lights or []),flush=True)
            new = self.list()!=before
        if new: self.changed()
        return {"state":state}

    def settle(self, light, on, shows):
        """Forget a remembered look once Govee reports a different color than it did just after the look was set."""
        mind = self.mind(light)
        if on is None or not mind.get("effect") or time.time()-mind.get("at",0)<10: return
        color = [shows.get("color"),shows.get("kelvin")]
        if "base" not in mind: mind["base"] = color
        elif mind["base"]!=color:
            for k in ("effect","at","base"): mind.pop(k,None)
        else: return
        self.write()

    def show(self, name, what, value):
        if what=="on": self.states[name] = value
        else:
            shown = self.looks.setdefault(name,{})
            shown[what] = value
            # A light shows either a color or a white tone, never both.
            if what!="bright": shown.pop("kelvin" if what=="color" else "color",None)

    def pick(self, name):
        with self.lock: return next((l for l in self.lights or [] if l["name"]==name),None)

    def send(self, light, commands):
        """Send commands to one light in order. Returns why it couldn't, or None."""
        name = light["name"]
        with self.lock:
            now = time.monotonic()
            self.switched = [t for t in self.switched if now-t<60]
            if len(self.switched)+len(commands)>60: return "busy"
            if self.states.get(name) is None: return "offline"
            self.switched += [now]*len(commands)
        if not self.sending.acquire(timeout=20): return "busy"
        try:
            key = self.vault.token("govee")
            for i,(kind,value) in enumerate(commands):
                # Govee takes six changes at once for a light, then two a second.
                if i>3: time.sleep(.5)
                ask(key,"device/control",dict(light["at"],capability={"type":kind[0],"instance":kind[1],"value":value}))
        except Exception as error:
            print("Govee change",getattr(error,"code",type(error).__name__),flush=True)
            with self.lock: self.next = min(self.next,time.monotonic()+5)
            return "busy" if getattr(error,"code",0)==429 else "failed" if i==0 else "partly"
        finally: self.sending.release()
        return None

    def hold(self, name, what, value):
        now = time.monotonic()
        if what in ("color","kelvin"): self.held.pop((name,"kelvin" if what=="color" else "color"),None)
        self.held[name,what], self.next = (value,now+10), min(self.next,now+11)
        self.show(name,what,value)

    def switch(self, name, on):
        """Turn one light on or off. Returns why it couldn't, or None."""
        light, turn = self.pick(name), self.turn
        if not light: return "changed"
        why = self.send(light,[(POWER,int(on))])
        with self.lock:
            if not why and turn==self.turn: self.hold(name,"on",on)
        return why

    def options(self, name, fresh=False):
        """Everything this light lets you choose. Govee's own numbers for them stay here."""
        light = self.pick(name)
        if not light: return None
        groups, missing = self.groups(light,fresh)
        more = light["more"]
        part = more["sections"]
        return {"can":light["can"],"spots":SPOTS.get(light["at"]["sku"]),"sections":part and {"count":self.usable(light),"all":self.parts(light) or part["count"],"reach":part["count"],"told":self.parts(light) is not None,"levels":part["levels"]},
                "music":more["music"] and {"names":[n for n,_ in more["music"]["modes"]],"range":more["music"]["range"],"auto":more["music"]["auto"]},
                "toggles":[{"name":t,"says":TOGGLES[t],"on":self.flags.get(name,{}).get(t)} for t in more["toggles"]],
                "groups":[{"id":g,"names":[n for n,_,_ in rows]} for g,rows in groups.items() if rows],"missing":missing}

    def groups(self, light, fresh=False):
        """Scenes come from separate lists, so they are kept for six hours. Returns them and whether a list couldn't be read."""
        name, now = light["at"]["device"], time.monotonic()
        kept = self.scenes.get(name)
        if kept and now-kept[0]<(30 if fresh or kept[2] else 21600): return kept[1], kept[2]
        found, missing, key = {g:list(rows) for g,rows in light["more"]["groups"].items()}, False, self.vault.token("govee")
        for group,path in (("scenes","device/scenes"),("diy","device/diy-scenes")):
            if group not in found: continue
            try: rows = choices((ask(key,path,light["at"]).get("payload") or {}).get("capabilities") or [],SCENES[group],light["more"]["kinds"].get(group))
            except Exception as error:
                print("Govee scenes",getattr(error,"code",type(error).__name__),flush=True)
                missing = True
                if kept: found[group] = kept[1].get(group,[])
                continue
            if rows: found[group] = rows
        with self.lock: self.scenes[name] = (now,found,missing)
        return found, missing

    def usable(self, light):
        """How many sections can be set one by one. Govee's service reports 15 for roof lights of any length, so the real number comes from the page."""
        most = light["more"]["sections"]["count"]
        return min(most,self.parts(light) or most)

    def parts(self, light):
        """How many sections someone said the light has. Not used for lights whose real count is known."""
        return None if light["at"]["sku"] in SPOTS else self.mind(light).get("parts")

    def shown(self, name, want):
        """Remember a look that the app sent to the light itself. Nothing is sent from here. Returns why it couldn't, or None."""
        light, whole = self.pick(name), lambda v,low,high: type(v) is int and low<=v<=high
        spots = light and SPOTS.get(light["at"]["sku"])
        colors, kind = (want.get("colors"),want.get("kind")) if spots and isinstance(want,dict) else (None,None)
        if not isinstance(colors,list) or not all(whole(c,0,0xffffff) for c in colors): return "changed"
        if "bright" in want and not whole(want["bright"],1,100): return "changed"
        if kind=="spots" and len(colors)==spots: effect = {"kind":kind,"colors":colors}
        elif kind=="moving" and 1<=len(colors)<=11 and want.get("move") in MOVES and whole(want.get("speed"),1,10):
            effect = {"kind":kind,"colors":colors,"move":want["move"],"speed":want["speed"]}
        else: return "changed"
        with self.lock:
            self.hold(name,"on",True)
            if "bright" in want: self.hold(name,"bright",want["bright"])
            self.remember(light,effect)
        return None

    def size(self, name, bulbs, parts):
        """Keep how many bulbs and sections the light really has."""
        light = self.pick(name)
        if not light or not light["more"]["sections"]: return "changed"
        if type(bulbs) is not int or type(parts) is not int or not 2<=parts<=100 or not parts<=bulbs<=1000: return "size"
        with self.lock:
            mind = self.kept.setdefault(light["at"]["device"],{})
            if mind.get("parts")!=parts and (mind.get("effect") or {}).get("kind")=="sections":
                for k in ("effect","at","base"): mind.pop(k,None)
            mind.update(bulbs=bulbs,parts=parts)
            self.write()
        return None

    def plan(self, light, want):
        """Turn what the page asked for into commands and what to remember. None if it doesn't fit this light."""
        can, more, kind = light["can"], light["more"], want.get("kind")
        whole = lambda value,span: type(value) is int and bool(span) and span[0]<=value<=span[1]
        commands, effect, shows = [], None, {}
        if kind in ("color","kelvin"):
            if not whole(want.get(kind),can.get(kind)): return None
            commands.append((EXTRAS[kind],want[kind]))
            shows[kind] = want[kind]
        elif kind=="sections":
            part, colors, levels = more["sections"], want.get("colors"), want.get("levels")
            if not part or not isinstance(colors,list) or len(colors)!=self.usable(light) or not all(whole(c,(0,0xffffff)) for c in colors): return None
            if levels is not None and (not part["levels"] or not isinstance(levels,list) or len(levels)!=len(colors) or not all(whole(v,part["levels"]) for v in levels)): return None
            for instance,field,values in ((PARTS[0],"rgb",colors),(PARTS[1],"brightness",levels or [])):
                for value in dict.fromkeys(values):
                    where = [i for i,v in enumerate(values) if v==value]
                    for i in range(0,len(where),part["most"]): commands.append((instance,{"segment":where[i:i+part["most"]],field:value}))
            # Sections past the ones Govee's service can reach get the first color, by coloring the whole light first.
            rest = max(0,(self.parts(light) or 0)-len(colors))
            if rest and can.get("color"): commands.insert(0,(EXTRAS["color"],colors[0]))
            effect = {"kind":kind,"colors":colors+[colors[0]]*rest}
            if levels: effect["levels"] = levels+[part["levels"][1]]*rest
        elif kind=="effect":
            rows, i = self.groups(light)[0].get(want.get("group")) if isinstance(want.get("group"),str) else None, want.get("index")
            if not rows or type(i) is not int or not 0<=i<len(rows) or rows[i][0]!=want.get("name"): return None
            commands.append((rows[i][1],rows[i][2]))
            effect = {"kind":kind,"group":want["group"],"name":rows[i][0]}
        elif kind=="music":
            music, i = more["music"], want.get("index")
            if not music or type(i) is not int or not 0<=i<len(music["modes"]) or music["modes"][i][0]!=want.get("name"): return None
            if not whole(want.get("sensitivity"),music["range"]) or type(want.get("auto")) is not bool or not whole(want.get("color"),(0,0xffffff)): return None
            value = {"musicMode":music["modes"][i][1],"sensitivity":want["sensitivity"]}
            if music["auto"]: value["autoColor"] = int(want["auto"])
            if not music["auto"] or not want["auto"]: value["rgb"] = want["color"]
            commands.append((MUSIC,value))
            effect = {"kind":kind,"name":music["modes"][i][0],"sensitivity":want["sensitivity"],"auto":want["auto"],"color":want["color"]}
        elif kind is not None: return None
        if "bright" in want:
            if not whole(want["bright"],can.get("bright")): return None
            commands.append((EXTRAS["bright"],want["bright"]))
            shows["bright"] = want["bright"]
        return (commands,effect,shows,kind) if 0<len(commands)<=30 else None

    def apply(self, name, want):
        """Send the look chosen on the light's page. Returns why it couldn't, or None."""
        light, turn = self.pick(name), self.turn
        plan = light and isinstance(want,dict) and self.plan(light,want)
        if not plan: return "changed"
        commands, effect, shows, kind = plan
        off = self.states.get(name) is False
        why = self.send(light,([(POWER,1)] if off else [])+commands)
        if why and why!="partly": return why
        with self.lock:
            if turn!=self.turn: return why
            if off: self.hold(name,"on",True)
            if not why:
                for what,value in shows.items(): self.hold(name,what,value)
            if kind: self.remember(light,None if why else effect)
        return why

    def remember(self, light, effect):
        """Govee can't say which sections or scene are showing, so keep what was last set here."""
        device = light["at"]["device"]
        old = self.kept.get(device) or {}
        new = {k:old[k] for k in ("flip","bulbs","parts") if k in old}
        if effect: new.update(effect=effect,at=time.time())
        self.kept[device] = new
        self.next = min(self.next,time.monotonic()+11)
        self.write()

    def write(self):
        try: self.keep(self.kept)
        except Exception as error: print("Govee memory",type(error).__name__,flush=True)

    def flip(self, name, on):
        """Whether the first section is at the right end of the house drawing."""
        light = self.pick(name)
        if not light or type(on) is not bool: return "changed"
        with self.lock:
            self.kept.setdefault(light["at"]["device"],{})["flip"] = on
            self.write()
        return None

    def toggle(self, name, what, on):
        light = self.pick(name)
        if not light or what not in light["more"]["toggles"] or type(on) is not bool: return "changed"
        why = self.send(light,[(("devices.capabilities.toggle",what),int(on))])
        if not why:
            with self.lock: self.flags.setdefault(name,{})[what] = on
        return why
