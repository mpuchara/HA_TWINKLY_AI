import os, json, base64, io, math, uuid, urllib.request, urllib.error, re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from collections import Counter
from PIL import Image, ImageSequence

URL = "https://api.github.com/repos/mpuchara/HA_TWINKLY_AI/contents/scenes/current.json"
def api(method="GET", body=None):
    req=urllib.request.Request(URL+("?ref=main" if method=="GET" else ""), data=None if body is None else json.dumps(body).encode(), method=method, headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"],"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"})
    with urllib.request.urlopen(req,timeout=60) as res: return json.load(res)
def read():
    f=api()
    return f["sha"],json.loads(base64.b64decode(f["content"]))
def background(old):
    if old.get("pattern")=="media":
        im=Image.open(io.BytesIO(base64.b64decode(old["media_b64"])))
        counts=Counter()
        for i in range(0,im.n_frames,max(1,im.n_frames//5)):
            im.seek(i)
            counts.update(im.convert("RGB").getdata())
        return counts.most_common(1)[0][0]
    return tuple(old.get("palette",[[0,0,0,0]])[0][:3])
def ai_directive(old, now):
    """Ask the model for original scene direction; never send media or location."""
    key=os.environ.get("OPENAI_API_KEY")
    if not key:
        print("AI_SKIPPED: OPENAI_API_KEY is not configured; deterministic fallback.")
        return None
    local={"hour":now.hour,"month":now.month,"day":now.day,"last_name":str(old.get("name",""))[:24],"last_pattern":old.get("pattern"),"last_background":background(old)}
    prompt=(
        "You are the art director of a Christmas tree with 600 RGBW mapped LEDs. "
        "Create a NEW, original, beautiful, slow-looping light effect unlike the last one. "
        "No flicker, no strobe, no fine noise. Background must contrast with the previous one. "
        "Use large moving objects, saturated colors, smooth gradients, independent highlights and some neutral white for W. "
        "Return only a JSON object with keys name, motif, background, foreground, accent, motion, speed. "
        "name: ASCII 1-24 characters; motif: one of rings, ribbons, comets, diamonds, curtains, snow, rotor, stars, flames, snake; "
        "background/foreground/accent: arrays of three integer RGB channels 0-255; "
        "motion: one of rotate, translate, expand, descend, drift; speed: float 0.3 to 1.0. "
        "Do not repeat previous colors or motif. Context: "+json.dumps(local)
    )
    body={"model":os.environ.get("OPENAI_SCENE_MODEL","gpt-4.1-mini"),
          "input":prompt,"max_output_tokens":400}
    req=urllib.request.Request("https://api.openai.com/v1/responses",data=json.dumps(body).encode(),
        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=45) as res: data=json.load(res)
        output="".join(p.get("text","") for item in data.get("output",[]) for p in item.get("content",[]) if p.get("type")=="output_text")
        match=re.search(r"\\{[\\s\\S]*\\}",output)
        if not match: raise ValueError("No JSON returned")
        v=json.loads(match.group(0))
        assert re.fullmatch(r"[A-Za-z0-9 _-]{1,24}",v["name"])
        assert v["motif"] in ("rings","ribbons","comets","diamonds","curtains","snow","rotor","stars","flames","snake")
        assert v["motion"] in ("rotate","translate","expand","descend","drift")
        for field in ("background","foreground","accent"):
            assert len(v[field])==3 and all(type(n)==int and 0<=n<=255 for n in v[field])
        assert .3<=float(v["speed"])<=1.0
        print("AI_SCENE_DESIGNED:",v["name"],v["motif"])
        return v
    except Exception as e:
        print("AI_ERROR:",repr(e),"; deterministic fallback")
        return None

def generate(old, now):
    hour=now.hour
    brightness=1 if 7<=hour<22 else .22 if hour==22 else .08
    s=dict(id=str(uuid.uuid4()),projection="xy",flip_y=True,white_channel=True,brightness=brightness,expires_at=(now.astimezone(timezone.utc)+timedelta(hours=3)).isoformat().replace("+00:00","Z"))
    themes=[("Ruby Rings",(160,0,30),(255,100,0)),("Emerald Orbits",(0,125,45),(0,220,255)),("Violet Comets",(110,0,160),(255,30,0)),("White Rotor",(185,185,185),(0,180,80)),("Turquoise Diamonds",(0,125,140),(255,0,100)),("Amber Snow",(180,85,0),(255,220,0))]
    bg=background(old)
    directive=ai_directive(old,now)
    choices=[i for i,(name,b,c) in enumerate(themes) if name!=old.get("name") and sum((x-y)**2 for x,y in zip(bg,b))>6500]
    i=choices[(now.toordinal()*24+hour)%len(choices)] if choices else (hour+1)%len(themes)
    name,bg,fg=themes[i]
    if directive:
        name=directive["name"]; bg=tuple(directive["background"]);fg=tuple(directive["foreground"])
    s.update(name=name,pattern="media")
    try:
        w,h,n=24,40,250
        palette=[]
        for color in (bg,fg,(235,235,235),tuple(directive["accent"]) if directive else (255,0,65)):
            for k in range(8):
                palette.extend(round(v*(.3+.7*k/7)) for v in color)
        frames=[]
        for t in range(n):
            phase=t/n
            pixels=[]
            for y in range(h):
                for x in range(w):
                    X=(x+.5)/w; Y=(y+.5)/h
                    if directive:
                        tau=2*math.pi*phase*float(directive["speed"])
                        motif=directive["motif"]; motion=directive["motion"]
                        dx=.23*math.cos(tau) if motion=="rotate" else (.27*(phase-.5) if motion in ("translate","drift") else 0)
                        dy=.25*math.sin(tau) if motion=="rotate" else (.42*(phase-.5) if motion=="descend" else 0)
                        xx=X-.5-dx; yy=Y-.5-dy
                        if motif=="rings": z=(math.hypot(xx,yy)*2.5-phase)%1
                        elif motif=="diamonds": z=(abs(xx)+abs(yy))*1.8
                        elif motif=="curtains": z=(abs(xx-.25*math.cos(3*Y+tau))*.95+Y*.23)%1
                        elif motif=="snow": z=min(math.hypot(X-(j+.5)/5,((Y+phase*(.4+j*.08)+j*.17+.5)%1)-.5) for j in range(5))*3
                        elif motif=="comets": z=min(math.hypot(xx-(j-.5)*.8,((Y+phase*.6+j*.4+.5)%1)-.5) for j in range(2))*2.2
                        elif motif=="flames": z=(math.hypot(xx*1.4,yy*.6)*2+Y*.6-phase)%1
                        elif motif=="stars": z=min(math.hypot(X-(j%3+.5)/3,Y-(j//3+.5)/3)*3 for j in range(9))
                        elif motif=="rotor": z=(math.atan2(yy,xx)/math.pi*2+phase)%1
                        elif motif=="snake": z=(abs(xx-.3*math.sin(Y*5+tau))*2+abs(yy)*.4)%1
                        else: z=(abs(xx-.25*math.sin(Y*4+tau))*2)%1
                    elif i==0: z=(math.hypot(X-.5,Y-.5)*3-phase)%1
                    elif i==1: z=min(math.hypot(X-.5-.27*math.cos(2*math.pi*(phase+j/2)),Y-.5-.32*math.sin(2*math.pi*(phase+j/2))) for j in range(2))*3
                    elif i==2: z=min(math.hypot((X-.25-j*.5)*2,((Y-phase-j*.5+.5)%1)-.5) for j in range(2))*3
                    elif i==3: z=(X*2+phase)%1
                    elif i==4: z=((abs(X-.5)+abs(Y-.5))*3-phase)%1
                    else: z=min(math.hypot(X-(j+.5)/4,((Y+phase+j*.27+.5)%1)-.5) for j in range(4))*5
                    k=max(0,min(7,round(7*(1-abs(z-.25)/.25))))
                    p=8+k if z<.5 else 4+round(3*min(1,z))
                    if z<.055: p=16+round(7*(1-z/.055))
                    pixels.append(p)
            im=Image.new("P",(w,h)); im.putpalette(palette+[0]*(768-len(palette))); im.putdata(pixels); frames.append(im)
        buf=io.BytesIO()
        frames[0].save(buf,format="GIF",save_all=True,append_images=frames[1:],duration=40,loop=0,optimize=False,disposal=1)
        raw=buf.getvalue()
        decoded=Image.open(io.BytesIO(raw))
        assert len(raw)<=192*1024 and decoded.size==(w,h) and decoded.n_frames==n
        unique=set()
        for a,b in zip(frames,ImageSequence.Iterator(decoded)):
            assert b.info["duration"]==40
            data=b.convert("RGB").tobytes()
            assert data==a.convert("RGB").tobytes()
            unique.add(data)
        assert len(unique)>=200
        s["media_b64"]=base64.b64encode(raw).decode()
        print("GIF",len(raw),"bytes",len(unique),"unique frames")
    except Exception as e:
        print("GIF fallback:",repr(e))
        fallback=["spiral","wave","snow","breathing"]
        s.update(pattern=next(p for p in fallback if p!=old.get("pattern")),palette=[[*bg,0],[*fg,0],[0,0,0,230]],cycles=1)
    return s
def main():
    now=datetime.now(ZoneInfo("Europe/Warsaw"))
    if not (now.month==12 or now.month==1 and now.day<=6): return
    sha,old=read()
    scene=generate(old,now)
    for attempt in range(3):
        try:
            result=api("PUT",dict(message="Publish "+scene["name"],branch="main",sha=sha,content=base64.b64encode(json.dumps(scene).encode()).decode()))
            print("Commit:",result["commit"]["html_url"])
        except Exception as e: print("Write error:",repr(e))
        sha,current=read()
        if current==scene:
            print("Verified:",scene["name"],scene["id"],scene["brightness"])
            return
        if current!=old:
            old=current
            scene=generate(old,now)
        elif scene["pattern"]=="media":
            scene.pop("media_b64")
            scene.update(pattern="wave" if old.get("pattern")!="wave" else "spiral",palette=[[130,0,180,0],[0,190,220,0],[0,0,0,230]],cycles=1)
    raise RuntimeError("Publication not verified")
if __name__=="__main__": main()
