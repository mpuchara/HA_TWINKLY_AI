"""Bounded RGBW scenes rendered into XLED RGB or WRGB frames."""
import math
import re
import uuid
from datetime import datetime, timezone

PATTERNS = ('wave','snow','spiral','sparkle','breathing')
FPS = 25
FRAMES = FPS * 6

def validate(s, check_expiry=True):
    if not isinstance(s, dict):
        raise ValueError('Invalid scene fields')
    media = s.get('pattern') == 'media'
    required = {'id','name','pattern','brightness','expires_at'} | ({'media_b64','projection','flip_y','white_channel'} if media else {'palette','cycles'})
    # Some publishers include raster projection hints on native scenes.
    # They do not alter procedural geometry or explicit RGBW palette values.
    optional = set() if media else {'projection','flip_y','white_channel'}
    if not required <= set(s) or set(s) - required - optional:
        raise ValueError('Invalid scene fields')
    if not media:
        if 'projection' in s and s['projection'] not in ('xy','cylinder'):
            raise ValueError('Invalid optional projection')
        if any(k in s and type(s[k]) is not bool for k in ('flip_y','white_channel')):
            raise ValueError('Invalid optional projection flags')
    if not isinstance(s['id'], str):
        raise ValueError('Invalid scene ID')
    uuid.UUID(s['id'])
    if not isinstance(s['name'], str) or not re.fullmatch(r'[A-Za-z0-9 _-]{1,24}', s['name']):
        raise ValueError('Invalid scene name')
    if media:
        if not isinstance(s['media_b64'],str) or not 1<=len(s['media_b64'])<=262144:
            raise ValueError('Invalid media data size')
        if s['projection'] not in ('xy','cylinder') or type(s['flip_y']) is not bool or type(s['white_channel']) is not bool:
            raise ValueError('Invalid media projection')
    else:
        if s['pattern'] not in PATTERNS:
            raise ValueError('Invalid pattern')
        p = s['palette']
        if not isinstance(p,list) or not 2 <= len(p) <= 5 or any(not isinstance(c,list) or len(c)!=4 or any(type(v) is not int or not 0<=v<=255 for v in c) for c in p):
            raise ValueError('Invalid RGBW palette')
    if type(s['brightness']) not in (int,float) or not 0.05<=s['brightness']<=1.0:
        raise ValueError('Invalid brightness')
    if not media and (type(s['cycles']) is not int or s['cycles'] not in (1,2)):
        raise ValueError('Invalid cycles')
    if not isinstance(s['expires_at'],str):
        raise ValueError('Invalid expiry')
    exp=datetime.fromisoformat(s['expires_at'].replace('Z','+00:00'))
    if exp.tzinfo is None or (check_expiry and not 0<(exp-datetime.now(timezone.utc)).total_seconds()<=21600):
        raise ValueError('Expired or out-of-range scene')
    return s

def positions(layout,n):
    fallback=[(0.5,i/max(n-1,1),0.5) for i in range(n)]
    try:
        raw=layout.get('coordinates',[])
        if len(raw)!=n:
            return fallback
        p=[tuple(float(c.get(k,0.5)) for k in ('x','y','z')) for c in raw]
        if not all(math.isfinite(v) for c in p for v in c):
            return fallback
        lo=[min(c[j] for c in p) for j in range(3)]
        hi=[max(c[j] for c in p) for j in range(3)]
        return [tuple((c[j]-lo[j])/(hi[j]-lo[j]) if hi[j]>lo[j] else 0.5 for j in range(3)) for c in p]
    except (AttributeError,TypeError,ValueError):
        return fallback

def pixel_bytes(r,g,b,w,gain=1.0,channels=4):
    """Convert scene RGBW to the controller's wire order without losing white."""
    if channels==4:
        return bytes(round(v*gain) for v in (w,r,g,b))
    if channels==3:
        mixed=(r+w,g+w,b+w)
        divisor=max(255,max(mixed))
        return bytes(round(v*255/divisor*gain) for v in mixed)
    raise ValueError('Unsupported pixel width')


def render(scene,layout,n,channels=4):
    validate(scene,False)
    if type(n) is not int or not 1<=n<=1200:
        raise ValueError('Invalid LED count')
    points=positions(layout,n)
    colors=scene['palette']; mode=scene['pattern']; out=bytearray()
    for f in range(FRAMES):
        t=f/FRAMES
        for i,(x,y,z) in enumerate(points):
            phase=scene['cycles']*t
            if mode=='wave': phase+=y
            elif mode=='snow': phase+=y+0.22*math.sin(i*2.4)
            elif mode=='spiral': phase+=y+math.atan2(z-0.5,x-0.5)/(2*math.pi)
            elif mode=='sparkle': phase+=(i*0.61803398875)%1
            q=0.5+0.5*math.sin(2*math.pi*phase)
            p=q*(len(colors)-1); k=min(int(p),len(colors)-2); v=p-k
            gain=scene['brightness']*(0.30+0.70*q if mode in ('snow','sparkle','breathing') else 1)
            r,g,b,w=[a+(b-a)*v for a,b in zip(colors[k],colors[k+1])]
            out.extend(pixel_bytes(r,g,b,w,gain,channels))
    return bytes(out)

