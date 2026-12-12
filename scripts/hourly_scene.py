import os, json, base64, io, math, uuid, urllib.request, urllib.error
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
def generate(old, now):
    hour=now.hour
    brightness=1 if 7<=hour<22 else .22 if hour==22 else .08
    s=dict(id=str(uuid.uuid4()),projection="xy",flip_y=True,white_channel=True,brightness=brightness,expires_at=(now.astimezone(timezone.utc)+timedelta(hours=3)).isoformat().replace("+00:00","Z"))
    themes=[("Ruby Rings",(160,0,30),(255,100,0)),("Emerald Orbits",(0,125,45),(0,220,255)),("Violet Comets",(110,0,160),(255,30,0)),("White Rotor",(185,185,185),(0,180,80)),("Turquoise Diamonds",(0,125,140),(255,0,100)),("Amber Snow",(180,85,0),(255,220,0))]
    bg=background(old)
    choices=[i for i,(name,b,c) in enumerate(themes) if name!=old.get("name") and sum((x-y)**2 for x,y in zip(bg,b))>6500]
    i=choices[(now.toordinal()*24+hour)%len(choices)] if choices else (hour+1)%len(themes)
    name,bg,fg=themes[i]
    s.update(name=name,pattern="media")
    try:
        w,h,n=24,40,250
        palette=[]
        for color in (bg,fg,(235,235,235),(255,0,65)):
            for k in range(8):
                palette.extend(round(v*(.3+.7*k/7)) for v in color)
        frames=[]
        for t in range(n):
            phase=t/n
            pixels=[]
            for y in range(h):
                for x in range(w):
                    X=(x+.5)/w; Y=(y+.5)/h
                    if i==0: z=(math.hypot(X-.5,Y-.5)*3-phase)%1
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
