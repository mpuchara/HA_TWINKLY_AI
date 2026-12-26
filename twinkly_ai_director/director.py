"""Standalone Supervisor add-on. No HA admin token, ports, or remote code execution."""
import base64
import ipaddress
import hashlib
import json
import logging
import os
import signal
import socket
from concurrent.futures import ThreadPoolExecutor
import threading
import time
import uuid
from datetime import datetime,timedelta,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError
from renderer import validate,render,pixel_bytes,FPS,FRAMES
from media import mapped_points, raster_frames

FEED='https://raw.githubusercontent.com/mpuchara/HA_TWINKLY_AI/main/scenes/current.json'
DATA=Path('/data')
STOP=threading.Event()
LOG=logging.getLogger('director')
TRANSITION_FRAMES = 2 * FPS
MAX_HOLD = timedelta(hours=24)
RT_HTTP_TIMEOUT = 0.8
RT_CHECK_INTERVAL = 3.0
RT_RETRY_DELAYS = (0.15, 0.5)

class RTUnavailable(RuntimeError):
    """Transient controller communication failure, not a manual override."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

OPENER=build_opener(ProxyHandler({}),NoRedirect())

def request_json(url,method='GET',payload=None,headers=None,limit=262144,timeout=25):
    headers=dict(headers or {})
    headers.setdefault('Accept','application/json')
    headers.setdefault('User-Agent','Twinkly-AI-Director/1.3.0')
    if isinstance(payload,dict):
        payload=json.dumps(payload,separators=(',',':')).encode()
        headers['Content-Type']='application/json'
    req=Request(url,data=payload,headers=headers,method=method)
    with OPENER.open(req,timeout=timeout) as response:
        body=response.read(limit+1)
    if len(body)>limit:
        raise ValueError('Response too large')
    return json.loads(body)

def checked_ip(value):
    ip=ipaddress.IPv4Address(value)
    if not any(ip in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
        raise ValueError('Use a private LAN IPv4 address')
    return str(ip)

def uid(value):
    return str(uuid.UUID(value))

class Xled:
    def __init__(self,host):
        self.host=checked_ip(host)
        self.base='http://'+self.host+'/xled/v1/'
        self.token=None
        self.expiry=0
        self.http_timeout=25
    def req(self,path,method='GET',data=None,headers=None):
        h=dict(headers or {})
        if self.token: h['X-Auth-Token']=self.token
        LOG.log(logging.DEBUG if self.http_timeout==RT_HTTP_TIMEOUT else logging.INFO,'XLED -> %s /xled/v1/%s',method,path)
        try:
            result=request_json(self.base+path,method,data,h,timeout=self.http_timeout)
        except HTTPError as exc:
            LOG.error('XLED <- HTTP %s %s /xled/v1/%s',exc.code,method,path)
            if path == 'movies/new' and exc.code == 400:
                # Record only numeric application code, never auth headers or arbitrary bodies.
                try:
                    body=json.loads(exc.read(4096))
                    if isinstance(body,dict) and type(body.get('code')) is int:
                        LOG.error('Movie creation application code: %s',body['code'])
                        LOG.info('MOVIE rejection response fields: %s',sorted(str(k)[:64] for k in body)[:16])
                except (ValueError,TypeError,AttributeError,OSError):
                    pass
            raise
        if not isinstance(result,dict) or result.get('code')!=1000:
            raise RuntimeError(f'XLED {path}: code {result.get("code") if isinstance(result,dict) else "invalid"}')
        LOG.log(logging.DEBUG if self.http_timeout==RT_HTTP_TIMEOUT else logging.INFO,'XLED <- OK %s /xled/v1/%s',method,path)
        return result
    def login(self):
        self.token=None
        self.expiry=0
        result=self.req('login','POST',{'challenge':base64.b64encode(os.urandom(32)).decode()})
        self.token=result['authentication_token']
        try:
            self.req('verify','POST',{'challenge-response':result['challenge-response']})
        except Exception:
            self.token=None
            raise
        self.expiry=time.monotonic()+max(30,int(result.get('authentication_token_expires_in',3600))-30)
    def ensure(self):
        if not self.token or time.monotonic()>=self.expiry: self.login()
    def info(self):
        return self.req('gestalt')
    def current_movie(self):
        # The ttls client used by HA uses movies/current. Older docs list led/movies/current.
        paths = ('movies/current','led/movies/current')
        cached = getattr(self,'movie_path',None)
        if cached: paths = (cached,) + tuple(p for p in paths if p != cached)
        for path in paths:
            try:
                result = self.req(path)
            except HTTPError as exc:
                if exc.code != 404: raise
                continue
            sid = uid(result['unique_id'])
            if cached != path: LOG.info('Movie endpoint selected: /xled/v1/%s',path)
            self.movie_path = path
            return sid
        raise RuntimeError('Neither current movie endpoint is available; no movie writes allowed')
    def fingerprint(self):
        mode=self.req('led/mode')['mode']
        if mode=='off': return ['off']
        brightness=self.req('led/out/brightness')
        detail=None
        if mode=='movie': detail=self.current_movie()
        elif mode=='effect':
            effect=self.req('led/effects/current')
            detail=effect.get('effect_id',effect.get('unique_id'))
            if detail is None: raise RuntimeError('Current effect not identifiable; paused')
        elif mode=='color':
            color=self.req('led/color')
            detail={k:color[k] for k in sorted(color) if k!='code'}
        if brightness.get('mode')=='enabled' and brightness.get('value')==0:
            return ['off']
        return [mode,detail,brightness.get('mode'),brightness.get('value')]
    def guarded(self,expected):
        if STOP.is_set() or self.fingerprint()!=expected or expected[0]=='off':
            raise RuntimeError('Manual override, shutdown or lights off; paused')
    def apply_static(self,scene,expected):
        # The documented color endpoint takes RGB, not independent RGBW.
        # Approximate W by mixing it into all three channels and normalize.
        r,g,b,w=scene['palette'][0]
        mixed=[r+w,g+w,b+w]
        divisor=max(255,max(mixed))
        target=dict(zip(('red','green','blue'),[round(v*255/divisor*scene['brightness']) for v in mixed]))
        self.guarded(expected)
        self.req('led/color','POST',target)
        current=self.fingerprint()
        if expected[0]!='color' and current[0]!='color':
            self.guarded(expected)
            self.req('led/mode','POST',{'mode':'color'})
        confirmed=self.fingerprint()
        if (confirmed[0]!='color' or confirmed[2:]!=expected[2:] or
            not isinstance(confirmed[1],dict) or any(type(confirmed[1].get(k)) is not int or abs(confirmed[1][k]-v)>3 for k,v in target.items())):
            raise RuntimeError('Static color not confirmed, or brightness changed; paused')
        LOG.info('Static color confirmed via led/color; RGB approximation=%s, global brightness unchanged',target)
        return confirmed
    def apply(self,scene,expected,known):
        validate(scene)
        info=self.info(); n=int(info['number_of_led'])
        if info.get('led_profile')!='RGBW' or not 1<=n<=1200:
            raise RuntimeError('Unsupported RGBW controller')
        if scene['pattern'] in ('wave','spiral') and all(c==scene['palette'][0] for c in scene['palette']):
            return self.apply_static(scene,expected)
        self.current_movie()  # Confirm readable selection endpoint before allocating a slot.
        movies=self.req('movies'); entries=movies['movies']; sid=uid(scene['id'])
        def find(rows):
            for m in rows:
                try:
                    if uid(m['unique_id'])==sid: return m
                except (KeyError,ValueError,TypeError): pass
            return None
        match=find(entries)
        if match is not None and sid not in known:
            raise RuntimeError('Movie ID already exists but was not confirmed locally; refusing uncertain upload')
        if match is None:
            if len(entries)>=16 or int(movies['available_frames'])<FRAMES:
                raise RuntimeError('Movie memory full; no existing movies deleted')
            try:
                layout=self.req('led/layout/full')
                LOG.info('Layout: %s coordinates for %s LEDs',len(layout.get('coordinates',[])),n)
            except Exception:
                layout={}; LOG.warning('No readable layout; using LED index')
            raw=render(scene,layout,n)
            self.guarded(expected)
            payload={'name':scene['name'],'unique_id':sid,'descriptor_type':'rgbw_raw','leds_per_frame':n,'frames_number':FRAMES,'fps':FPS}
            LOG.info('Movie creation parameters: %s; existing movie formats: %s; free frames: %s',payload,
                [{k:m.get(k) for k in ('descriptor_type','leds_per_frame','frames_number','fps')} for m in entries],movies['available_frames'])
            self.req('movies/new','POST',payload)
            self.req('movies/full','POST',raw,{'Content-Type':'application/octet-stream'})
            match=find(self.req('movies')['movies'])
        if match is None: raise RuntimeError('New movie not listed by controller')
        self.guarded(expected)
        self.req(self.movie_path,'POST',{'id':int(match['id'])})
        if expected[0]!='movie':
            after=self.fingerprint()
            if after[:2]!=['movie',sid]:
                self.guarded(expected)
                self.req('led/mode','POST',{'mode':'movie'})
        confirmed=self.fingerprint()
        if confirmed[:2]!=['movie',sid]: raise RuntimeError('Movie selection not confirmed')
        return confirmed

def load_state(host):
    path=DATA/'director-state.json'
    if not path.exists(): return {'host':host,'known':[],'baseline':None,'last_id':None}
    s=json.loads(path.read_text())
    if s.get('host')!=host: return {'host':host,'known':[],'baseline':None,'last_id':None}
    return s

def save_state(s):
    tmp=DATA/'director-state.tmp'; tmp.write_text(json.dumps(s)); os.replace(tmp,DATA/'director-state.json')

def remember(s,scene,baseline):
    sid=uid(scene['id'])
    s['known']=list(dict.fromkeys(s['known']+[sid]))[-128:]
    s['last_id']=sid; s['baseline']=baseline
    save_state(s)
    LOG.info('CONFIRMED %s: %s (%s)', 'color' if baseline[0]=='color' else 'movie',scene['name'],sid)

def test_scene():
    return {'id':str(uuid.uuid5(uuid.NAMESPACE_URL,'twinkly-ai-director/test/0.2.0')),'name':'AI Golden Snow','pattern':'snow','palette':[[5,15,65,20],[180,115,15,40],[0,0,0,220]],'brightness':0.30,'cycles':1,'expires_at':(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()}

def fetch_scene():
    s=request_json(FEED+'?t='+str(int(time.time())//60),headers={'Accept':'application/json','Cache-Control':'no-cache','User-Agent':'Twinkly-AI-Director/1.3.0'},limit=270336)
    if s=={}: return None
    try: return validate(s)
    except (TypeError,ValueError,AttributeError) as exc:
        LOG.info('Ignored invalid or expired scene: %s', str(exc) if isinstance(exc,ValueError) else type(exc).__name__); return None

def probe(x):
    """Authenticated capability probe: no lighting, movie, or network writes."""
    try:
        v=x.req('fw/version')
        LOG.info('Firmware version: %s',v.get('version','unknown'))
    except Exception as exc:
        LOG.warning('Firmware version unavailable: %s',type(exc).__name__)
    x.ensure()
    LOG.info('Authenticated probe: login/verify completed; no lighting writes')
    for path in ('led/mode','led/out/brightness','led/color','led/effects/current','movies/current','led/movies/current','movies','led/layout/full'):
        try:
            data=x.req(path)
            if path=='led/mode': LOG.info('Current mode: %s',data.get('mode'))
            elif path=='led/out/brightness': LOG.info('Brightness: mode=%s value=%s',data.get('mode'),data.get('value'))
            elif path in ('movies/current','led/movies/current'): LOG.info('Movie selection endpoint available: %s; id=%s',path,data.get('id'))
            elif path=='movies': LOG.info('Movie count=%s available_frames=%s',len(data.get('movies',[])),data.get('available_frames'))
            elif path=='led/layout/full': LOG.info('Layout coordinates=%s',len(data.get('coordinates',[])))
        except HTTPError as exc:
            if exc.code in (401,403): raise
            LOG.warning('Probe endpoint %s unavailable (HTTP %s)',path,exc.code)
        except Exception as exc:
            LOG.warning('Probe endpoint %s failed: %s',path,type(exc).__name__)
    LOG.info('Probe complete; no lighting writes sent. Review endpoint status before using test/auto.')

def arm_auto(state, baseline):
    """Explicit mode=auto allows first adoption, not automatic re-arming."""
    if baseline[0] not in ('movie','color','effect'):
        raise RuntimeError('Auto requires an already lit tree in movie, color or effect mode')
    if state['baseline'] is None:
        if state['known'] or state['last_id'] is not None:
            raise RuntimeError('Incomplete prior state; refusing to re-arm automatically')
        state['baseline'] = baseline
        save_state(state)
        LOG.info('Auto armed on first explicit auto start; existing lighting adopted as baseline. No test movie required.')
    elif baseline != state['baseline']:
        raise RuntimeError('Auto paused: manual override or changed brightness since previous baseline; no automatic re-arming')

def controller_channels(info):
    """Use the declared profile; refuse inconsistent or unknown wire formats."""
    channels={'RGB':3,'RGBW':4}.get(info.get('led_profile'))
    if channels is None:
        raise RuntimeError('Unsupported LED profile; expected RGB or RGBW')
    reported=info.get('bytes_per_led')
    if reported is not None and (type(reported) is not int or reported!=channels):
        raise RuntimeError('Controller LED profile and bytes_per_led disagree')
    return channels


def rt_packets(token, frame, channels=4):
    """XLED generation II v3: 900-byte fragments, RGB or WRGB pixels."""
    key=base64.b64decode(token,validate=True)
    if channels not in (3,4) or len(key)!=8 or not frame or len(frame)%channels or len(frame)>1200*channels:
        raise ValueError('Invalid RT token or frame length')
    return [b'\x03'+key+b'\x00\x00'+bytes([i//900])+frame[i:i+900] for i in range(0,len(frame),900)]


def rt_scene():
    return {'id':str(uuid.uuid4()),'name':'Ruby Emerald Gold','pattern':'wave',
            'palette':[[255,0,0,0],[0,150,20,0],[200,100,0,30]],
            'brightness':0.30,'cycles':1,
            'expires_at':(datetime.now(timezone.utc)+timedelta(minutes=2)).isoformat()}


def rt_check(x, expected):
    """Retry transient read failures; never write a mode to recover a manual override."""
    for attempt in range(len(RT_RETRY_DELAYS)+1):
        if STOP.is_set(): raise RuntimeError('Shutdown requested')
        try:
            try:
                x.ensure(); actual=x.fingerprint()
            except HTTPError as exc:
                if exc.code!=401: raise
                LOG.warning('RT authentication lost; renewing session (another client may be logged in)')
                x.login(); actual=x.fingerprint()
        except (URLError, TimeoutError, OSError) as exc:
            if isinstance(exc,HTTPError) and exc.code not in (401,408,429,500,502,503,504):
                raise
            if attempt==len(RT_RETRY_DELAYS):
                raise RTUnavailable('RT controller unavailable after bounded retries') from exc
            LOG.warning('RT state read failed (%s); retry %s/%s; no mode writes',type(exc).__name__,attempt+1,len(RT_RETRY_DELAYS))
            if STOP.wait(RT_RETRY_DELAYS[attempt]): raise RuntimeError('Shutdown requested')
            continue
        if actual!=expected or actual[0]=='off':
            LOG.warning('RT state changed: expected mode=%s brightness=%s; actual mode=%s brightness=%s',
                expected[0],expected[2:],actual[0],actual[2:])
            raise RuntimeError('Manual override, RT fallback or lights off; RT stopped')
        if attempt:
            LOG.info('RT control read recovered; continuing with current session')
        return

def rt_frames(scene, layout, n, check_expiry=True, channels=4):
    validate(scene,check_expiry)
    mapped_points(layout,n)
    if scene['pattern']=='media':
        frames=raster_frames(scene,layout,n,channels)
        LOG.info('Raster media mapped: %s frames, %s LEDs, projection=%s',len(frames),n,scene['projection'])
        return frames
    raw=render(scene,layout,n,channels)
    size=n*channels
    if len(raw)!=FRAMES*size: raise RuntimeError('Invalid rendered frame length')
    return [raw[i:i+size] for i in range(0,len(raw),size)]


def frame_stats(frames,n,label,channels=4):
    if channels not in (3,4) or not frames or any(len(f)!=channels*n for f in frames):
        raise ValueError('Invalid frame length')
    counts=[len(set(f[i:i+channels] for i in range(0,len(f),channels))) for f in frames]
    LOG.info('Frame diagnostics %s: %s bytes=%s frames=%s unique colors min/max=%s/%s samples=%s',label,'RGB' if channels==3 else 'WRGB',channels*n,len(frames),min(counts),max(counts),[list(frames[0][channels*i:channels*(i+1)]) for i in range(0,n,max(1,n//6))])
    LOG.info('RT fragments payload sizes=%s', [min(900,channels*n-i) for i in range(0,channels*n,900)])
    return frames


def diagnostic_frames(mode,layout,n,channels=4):
    palette=[(0,20,0,0),(0,0,20,0),(0,0,0,20),(20,0,0,0),(0,20,12,0),(0,0,12,20)]
    palette=[pixel_bytes(r,g,b,w,channels=channels) for w,r,g,b in palette]
    if mode=='rt_channels':
        # The fourth phase is simulated RGB white on three-channel devices.
        return [c*n for c in palette[:4] for _ in range(8*FPS)]
    if mode=='rt_index':
        return [b''.join(palette[min(5,i*6//n)] for i in range(n))]
    points=mapped_points(layout,n)
    if mode=='rt_spatial':
        return [b''.join(palette[0] if y>=2/3 else palette[4] if y>=1/3 else palette[1] for x,y,z in points)]
    if mode=='rt_gif':
        return raster_frames(local_recovery_scene(),layout,n,channels)
    raise ValueError('Unknown RT diagnostic')


def expiry(scene):
    return datetime.fromisoformat(scene['expires_at'].replace('Z','+00:00'))


def playback_allowed(scene, now, test=False):
    # Expiry governs admission; a running scene may continue over a feed gap.
    return now < expiry(scene) + (timedelta(0) if test else MAX_HOLD)


def blend_frame(previous, target, step, count=TRANSITION_FRAMES):
    if len(previous)!=len(target) or count<1 or not 1<=step<=count:
        raise ValueError('Invalid crossfade')
    if step==count: return target
    t=step/count
    t=t*t*(3-2*t)
    return bytes(round(a+(b-a)*t) for a,b in zip(previous,target))


def brightness_cap(now):
    hour=now.astimezone(ZoneInfo('Europe/Warsaw')).hour
    return 1.0 if 6<=hour<23 else .08


def scale_frame(frame, gain):
    if gain>=1: return frame
    return frame.translate(bytes(round(i*gain) for i in range(256)))


def spatially_varied(frames,channels=4):
    # Reject uniform output even at the overnight brightness limit.
    return sum(len(set(f[i:i+channels] for i in range(0,len(f),channels)))>=2 for f in frames)*2>=len(frames)


def checked_frames(scene, layout, n, check_expiry=True, channels=4):
    frames=frame_stats(rt_frames(scene,layout,n,check_expiry,channels),n,scene['name'],channels)
    night_gain=min(1,.08/scene['brightness'])
    night=[scale_frame(f,night_gain) for f in frames]
    if not spatially_varied(frames,channels) or not spatially_varied(night,channels):
        raise ValueError('Scene rejected: uniform spatial output at requested or night brightness')
    return frames


def prepare_candidate(current_id, layout, n, channels=4):
    # Download AND decode on a background worker; do not interrupt live UDP.
    candidate=fetch_scene()
    if not candidate or candidate['id']==current_id:
        return None
    frames=checked_frames(candidate,layout,n,channels=channels)
    validate(candidate)
    return candidate,frames


def cache_scene(scene):
    # Cache only the declarative public scene, not coordinates or credentials.
    try:
        path=DATA/'rt_last_scene.json'; tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(scene,separators=(',',':')))
        os.replace(tmp,path)
    except OSError as exc:
        LOG.warning('RT cache write failed: %s',type(exc).__name__)


def cached_candidate(layout,n,channels=4):
    try:
        path=DATA/'rt_last_scene.json'
        if path.stat().st_size>270336: raise ValueError('Cache too large')
        scene=validate(json.loads(path.read_text()),False)
        now=datetime.now(timezone.utc)
        if not playback_allowed(scene,now) or expiry(scene)>now+timedelta(hours=6):
            raise ValueError('Cache outside permitted age')
        return scene,checked_frames(scene,layout,n,False,channels)
    except FileNotFoundError:
        return None
    except Exception as exc:
        LOG.warning('RT cache rejected: %s',type(exc).__name__)
        return None


def local_recovery_scene():
    # Same moving blue band as the hardware-tested 1.1.2 rt_gif.
    import io
    from PIL import Image
    images=[]
    for k in range(8*FPS):
        im=Image.new('RGB',(24,40)); im.putdata([(0,0,round(10+220*max(0,1-abs(((y/39-k/(8*FPS)+.5)%1)-.5)*5))) for y in range(40) for x in range(24)]); images.append(im)
    buf=io.BytesIO(); images[0].save(buf,format='GIF',save_all=True,append_images=images[1:],duration=1000//FPS,loop=0)
    return {'id':str(uuid.uuid4()),'name':'Blue Ribbon Recovery','pattern':'media',
            'media_b64':base64.b64encode(buf.getvalue()).decode(),'projection':'xy','flip_y':True,
            'white_channel':True,'brightness':1.0,
            'expires_at':(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()}


def recover_rt(x,expected):
    # Never re-enter RT from movie/off: indistinguishable from user override.
    for attempt in range(3):
        try:
            rt_check(x,expected)
            if attempt: LOG.info('RT control connection recovered')
            return
        except RTUnavailable:
            if attempt==2 or STOP.wait(.25): raise
            LOG.warning('RT connection interrupted; retrying read only')


def stream_rt(x, info, poll, test=False, diagnostic=None, initial=None, expected_start=None):
    """Explicit RT opt-in; local looping, bounded grace period, soft transitions."""
    n=int(info['number_of_led'])
    channels=controller_channels(info)
    if not 1<=n<=1200:
        raise RuntimeError('RT requires 1–1200 LEDs')
    x.ensure()
    version=x.req('fw/version').get('version','0.0.0')
    if tuple(int(a) for a in version.split('.')[:3])<(2,4,14):
        raise RuntimeError('RT v3 requires firmware 2.4.14 or newer')
    before=x.fingerprint()
    if expected_start is not None and before!=expected_start:
        raise RuntimeError('Controller changed before RT handoff; paused')
    LOG.info('RT startup controller mode=%s brightness=%s',before[0],before[2:])
    if before[0] not in ('movie','color','effect','rt'):
        raise RuntimeError('RT requires an already lit tree; off or unsupported mode left unchanged')
    if before[0]=='rt':
        LOG.info('Resuming existing RT mode without mode write; only one RT controller may run')
    layout={} if diagnostic in ('rt_channels','rt_index') else x.req('led/layout/full')
    points = [] if not layout else mapped_points(layout,n)
    LOG.info('Spatial map: unique XY=%s/%s; depth=%s; synthesized=%s', len(set((x,y) for x,y,z in points)), n, len(set(z for x,y,z in points))>1, bool(layout.get('synthesized')))
    LOG.info('Mapped LEDs: %s; source=%s; RT feed=%s',n,layout.get('source','unknown'),FEED)
    continuous_gif=diagnostic=='rt_gif'
    local=False
    fallback=None
    if not test or continuous_gif:
        fallback_scene=local_recovery_scene()
        fallback=(fallback_scene,checked_frames(fallback_scene,layout,n,channels=channels))
    if continuous_gif:
        scene,frames=fallback; local=True
    elif test:
        scene=rt_scene(); frames=diagnostic_frames(diagnostic,layout,n,channels) if diagnostic else rt_frames(scene,layout,n,channels=channels)
        frame_stats(frames,n,diagnostic or 'rt_test',channels)
    else:
        # Start immediately from last good cache or tested local animation.
        # Feed polling begins on the background worker after entering RT.
        prepared=initial if initial is not None and playback_allowed(initial[0],datetime.now(timezone.utc)) else cached_candidate(layout,n,channels)
        if prepared:
            scene,frames=prepared
            LOG.info('Starting from last accepted cached scene')
        else:
            scene,frames=fallback; local=True
            LOG.info('Starting from local moving blue ribbon while waiting for feed')
    if STOP.is_set(): return
    rt_check(x,before)
    validate(scene,check_expiry=not (not test and not local))
    if before[0]!='rt':
        x.req('led/mode','POST',{'mode':'rt'})
    expected=['rt',None,*before[2:]]
    x.http_timeout=RT_HTTP_TIMEOUT
    start=time.monotonic(); next_frame=start; next_check=start+RT_CHECK_INTERVAL; next_poll=start
    frame_idx=0; future=None; end=start+60 if test and not continuous_gif else float('inf')
    last_frame=None; transition_from=None; transition_step=0; hold_logged=False; next_status=start+60
    LOG.info('RT start: %s | %s independent %s LEDs | %s FPS',scene['name'],n,info['led_profile'],FPS)
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock, ThreadPoolExecutor(max_workers=1) as pool:
        sock.settimeout(1)
        while not STOP.is_set() and time.monotonic()<end:
            now=time.monotonic(); wall=datetime.now(timezone.utc)
            if not local and not playback_allowed(scene,wall,test):
                if test: break
                scene,frames=fallback; local=True; frame_idx=0
                transition_from=last_frame; transition_step=0
                LOG.info('Cached scene grace elapsed; switching to local ribbon')
            if not test and not local and wall>=expiry(scene) and not hold_logged:
                LOG.info('Scene expired for new admission; keeping current loop while awaiting fresh scene (max 24h grace)')
                hold_logged=True
            if now>=next_check:
                recover_rt(x,expected)
                next_check=time.monotonic()+RT_CHECK_INTERVAL
            if not test and now>=next_poll and future is None:
                future=pool.submit(prepare_candidate,scene['id'],layout,n,channels); next_poll=now+poll
            if future is not None and future.done():
                try: prepared=future.result()
                except Exception as exc:
                    LOG.warning('Rejected new scene or feed unavailable: %s: %s',type(exc).__name__,str(exc) if isinstance(exc,ValueError) else 'read failed'); prepared=None
                future=None
                if prepared:
                    candidate,new_frames=prepared
                    try: validate(candidate)
                    except (ValueError,TypeError):
                        LOG.warning('Candidate expired before switch')
                    else:
                        recover_rt(x,expected)
                        transition_from=last_frame; transition_step=0
                        frames,scene,frame_idx=new_frames,candidate,0
                        hold_logged=False; local=False
                        cache_scene(scene)
                        LOG.info('RT scene changed: %s | 2s crossfade | UDP delivery not acknowledged',scene['name'])
            if STOP.is_set(): break
            target=frames[frame_idx]
            if not test or continuous_gif:
                target=scale_frame(target,min(1,brightness_cap(wall)/scene['brightness']))
            if transition_from is not None:
                transition_step+=1
                target=blend_frame(transition_from,target,transition_step)
                if transition_step==TRANSITION_FRAMES: transition_from=None
            for packet in rt_packets(x.token,target,channels):
                if STOP.is_set(): break
                try:
                    sock.sendto(packet,(x.host,7777))
                except OSError:
                    LOG.warning('RT UDP send failed; checking controller before retry')
                    recover_rt(x,expected)
                    break
            last_frame=target
            frame_idx=(frame_idx+1)%len(frames)
            if now>=next_status:
                LOG.info('RT active: %s | requested=%.2f effective=%.2f daypart cap=%.2f | controller brightness=%s | no pixel acknowledgement',scene['name'],scene['brightness'],min(scene['brightness'],brightness_cap(wall)) if not test or continuous_gif else scene['brightness'],brightness_cap(wall),expected[2:])
                next_status=now+60
            next_frame=max(next_frame+1/FPS,time.monotonic())
            STOP.wait(max(0,next_frame-time.monotonic()))
    LOG.info('RT stopped; no forced restoration. Device may revert to previous movie.')



class MovieUnavailable(RuntimeError):
    """Movie unavailable; only an unchanged controller permits RT fallback."""


def movie_gain(scene, now):
    return min(scene['brightness'],brightness_cap(now))


def movie_safe_until(now):
    local=now.astimezone(ZoneInfo('Europe/Warsaw'))
    boundary=local.replace(hour=23,minute=0,second=0,microsecond=0)
    if local.hour>=23: boundary+=timedelta(days=1)
    return boundary-timedelta(minutes=3)


def movie_ledger(host):
    path=DATA/'movie-owned-v1.json'
    try:
        if path.stat().st_size>65536: raise ValueError('Movie ledger too large')
        data=json.loads(path.read_text())
        if data.get('host')==host and isinstance(data.get('owned'),dict): return data
    except FileNotFoundError:
        pass
    except (OSError,ValueError,TypeError):
        LOG.warning('Movie ledger unreadable; existing movies will not be reused')
    return {'host':host,'owned':{}}


def record_movie(ledger,sid,digest,key=None):
    ledger['owned'][sid]=digest
    if key is not None:
        keys=ledger.get('scene_keys',{})
        if not isinstance(keys,dict): keys={}
        keys[key]=sid
        ledger['scene_keys']=dict(list(keys.items())[-256:])
    path=DATA/'movie-owned-v1.json'; tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(ledger,separators=(',',':')))
    os.replace(tmp,path)


def movie_frames(scene,frames,now):
    gain=movie_gain(scene,now)
    scaled=[scale_frame(f,gain/scene['brightness']) for f in frames]
    if not spatially_varied(scaled): raise MovieUnavailable('Movie would be spatially uniform')
    return scaled,gain



def archive_movie(sid,raw,digest):
    """Persist exact WRGB bytes; cleanup is denied without a verified backup."""
    folder=DATA/'movie-archive'; folder.mkdir(exist_ok=True)
    path=folder/(uid(sid)+'.wrgb'); tmp=path.with_suffix('.tmp')
    if hashlib.sha256(raw).hexdigest()!=digest: raise ValueError('Movie digest mismatch')
    tmp.write_bytes(raw); os.replace(tmp,path)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
        raise MovieUnavailable('Local movie backup verification failed')


def cleanup_snapshot(x,ledger,n):
    """Require all entries to be ours, all bytes backed up, and no playlist."""
    listing=x.req('movies')
    entries=listing.get('movies')
    if not isinstance(entries,list) or not entries or len(entries)>55:
        raise MovieUnavailable('Cleanup refused: invalid or empty inventory')
    if x.req('playlist').get('entries')!=[]:
        raise MovieUnavailable('Cleanup refused: playlist present or unreadable')
    seen=set()
    for row in entries:
        try:
            sid=uid(row['unique_id'])
            digest=ledger['owned'].get(sid)
            count=row['frames_number']
            if (sid in seen or not isinstance(digest,str) or len(digest)!=64
                or row.get('descriptor_type')!='rgbw_raw' or row.get('leds_per_frame')!=n
                or type(count) is not int or not 1<=count<=750 or row.get('fps') not in MOVIE_TEST_FPS):
                raise ValueError('Unknown movie')
            path=DATA/'movie-archive'/(sid+'.wrgb')
            if path.stat().st_size!=count*n*4 or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
                raise ValueError('Missing or inconsistent backup')
            seen.add(sid)
        except (KeyError,ValueError,TypeError,OSError) as exc:
            raise MovieUnavailable('Cleanup refused: foreign or unbacked movie') from exc
    return listing,seen


def prepare_movie_capacity(x,scene,frames,n,expected,ledger,now,cleanup):
    """Called before upload. Never retry DELETE after an uncertain result."""
    if cleanup!='ai_only': return expected
    # Read-only checks first; do not clean to reuse an already verified movie.
    x.guarded(expected)
    scaled,gain=movie_frames(scene,frames,now)
    digest=hashlib.sha256(b''.join(scaled)).hexdigest()
    sid=str(uuid.uuid5(uuid.NAMESPACE_URL,'twinkly-ai-director/movie/'+uid(scene['id'])+'/'+digest))
    listing=x.req('movies')
    if any(row.get('unique_id')==sid for row in listing['movies']): return expected
    if len(listing['movies'])<16 and int(listing['available_frames'])>=len(scaled): return expected
    if int(listing.get('max_capacity',0))<len(scaled):
        raise MovieUnavailable('Cleanup cannot make enough room')
    if now>=movie_safe_until(now) and gain>.08:
        raise MovieUnavailable('Cleanup deferred near brightness boundary')
    before,owned=cleanup_snapshot(x,ledger,n)
    if expected[0]=='movie' and expected[1] not in owned:
        raise MovieUnavailable('Cleanup refused: active movie not ours')
    if expected[0] not in ('movie','color','effect'):
        raise MovieUnavailable('Cleanup refused: unsupported active mode')
    x.guarded(expected)
    x.current_movie()  # verify selection endpoint before leaving the old movie
    if expected[0]=='movie':
        # DELETE movies is prohibited in movie/playlist mode. Use color mode
        # without writing its stored color or global brightness.
        color=x.req('led/color')
        detail={k:color[k] for k in sorted(color) if k!='code'}
        x.guarded(expected)
        x.req('led/mode','POST',{'mode':'color'})
        expected=['color',detail,*expected[2:]]
        x.guarded(expected)
    # Re-read entire inventory and playlist immediately before deletion.
    again,ids=cleanup_snapshot(x,ledger,n)
    if before!=again or owned!=ids:
        raise RuntimeError('Movie inventory changed during cleanup; paused')
    x.guarded(expected)
    LOG.info('MOVIE cleanup: clearing %s locally backed-up AI movies; empty playlist verified',len(owned))
    x.req('movies','DELETE')
    x.guarded(expected)
    after=x.req('movies')
    if after.get('movies')!=[] or x.req('playlist').get('entries')!=[]:
        raise RuntimeError('Movie cleanup not confirmed; paused')
    LOG.info('MOVIE cleanup confirmed; free frames=%s',after.get('available_frames'))
    return expected


class MovieTestRejected(MovieUnavailable):
    """Explicit HTTP 400 at creation, with unchanged mode and inventory."""


MOVIE_TEST_FPS=(10,15,20,25)
MOVIE_TEST_FRAMES=40


def movie_apply(x,scene,frames,n,expected,ledger,now,fps=FPS,diagnostic=False,wire_uuid=None):
    """Append only; optional cleanup is guarded separately."""
    if fps not in MOVIE_TEST_FPS or (not diagnostic and fps!=FPS):
        raise ValueError('Unsupported movie FPS')
    if expected[0] not in ('movie','color','effect'):
        raise MovieUnavailable('Movie requires a lit non-RT mode')
    validate(scene)
    if now>=movie_safe_until(now) and movie_gain(scene,now)>.08:
        raise MovieUnavailable('Close to brightness boundary')
    scaled,gain=movie_frames(scene,frames,now)
    if not scaled or any(len(f)!=4*n for f in scaled): raise ValueError('Invalid movie frames')
    raw=b''.join(scaled)
    digest=hashlib.sha256(raw).hexdigest()
    sid=str(uuid.uuid5(uuid.NAMESPACE_URL,'twinkly-ai-director/movie/'+uid(scene['id'])+'/'+digest))
    if wire_uuid is not None:
        parsed=uuid.UUID(wire_uuid)
        if not diagnostic or parsed.version!=4 or wire_uuid not in (str(parsed),str(parsed).upper()):
            raise ValueError('UUID override requires canonical diagnostic UUID v4')
        sid=str(parsed)
    x.guarded(expected)
    # COLOR diagnostic already proved the endpoint while MOVIE was active.
    if not (diagnostic and expected[0]=='color' and getattr(x,'movie_path',None)):
        x.current_movie()
    listing=x.req('movies'); entries=listing['movies']
    def find(rows):
        for row in rows:
            try:
                if uid(row['unique_id'])==sid: return row
            except (KeyError,ValueError,TypeError): continue
        return None
    def matches(row):
        return row is not None and row.get('descriptor_type')=='rgbw_raw' and int(row.get('leds_per_frame',-1))==n and int(row.get('frames_number',-1))==len(scaled) and int(row.get('fps',-1))==fps
    match=find(entries)
    if match is not None:
        if wire_uuid is not None:
            raise MovieUnavailable('Fresh diagnostic UUID already exists; no writes')
        if ledger['owned'].get(sid)!=digest or not matches(match):
            raise MovieUnavailable('Existing movie not locally verified')
    else:
        if len(entries)>=16 or int(listing['available_frames'])<len(scaled):
            raise MovieUnavailable('Insufficient movie capacity; existing films preserved')
        x.guarded(expected)
        payload={'name':scene['name'],'unique_id':wire_uuid if wire_uuid is not None else sid,'descriptor_type':'rgbw_raw','leds_per_frame':n,'frames_number':len(scaled),'fps':fps}
        LOG.info('MOVIE create: descriptor=%s LEDs=%s frames=%s fps=%s bytes=%s free_frames=%s stored=%s',payload['descriptor_type'],n,len(scaled),fps,len(raw),listing['available_frames'],len(entries))
        if diagnostic:
            LOG.info('MOVIE request JSON: %s',json.dumps(payload,separators=(',',':')))
        try:
            created=x.req('movies/new','POST',payload)
            if diagnostic:
                LOG.info('MOVIE creation response: code=%s id=%s',created.get('code'),created.get('id'))
        except HTTPError as exc:
            if not diagnostic or exc.code!=400: raise
            # Continue to a different FPS only after explicit rejection and a
            # fresh identical inventory, including capacity and controller state.
            x.guarded(expected)
            if x.req('movies')!=listing:
                raise RuntimeError('Movie inventory changed after rejected creation; paused') from exc
            raise MovieTestRejected('HTTP 400 at movies/new; inventory unchanged') from exc
        x.guarded(expected)
        result=x.req('movies/full','POST',raw,{'Content-Type':'application/octet-stream'})
        if 'frames_number' in result and int(result['frames_number'])!=len(scaled):
            raise MovieUnavailable('Upload frame count mismatch')
        match=find(x.req('movies')['movies'])
        if not matches(match): raise MovieUnavailable('Uploaded movie metadata not confirmed')
        archive_movie(sid,raw,digest)
        record_movie(ledger,sid,digest)
    x.guarded(expected)
    # Recheck wall clock before selecting a potentially brighter film.
    current=datetime.now(timezone.utc)
    if movie_gain(scene,current)<gain:
        raise MovieUnavailable('Brightness ceiling changed during upload')
    x.req(x.movie_path,'POST',{'id':int(match['id'])})
    after=x.fingerprint()
    if after==expected and expected[0]!='movie':
        x.guarded(expected)
        x.req('led/mode','POST',{'mode':'movie'})
        after=x.fingerprint()
    if after!=['movie',sid,*expected[2:]]:
        raise RuntimeError('Movie selection or brightness not confirmed; paused')
    LOG.info('MOVIE confirmed: %s | id=%s | frames=%s | fps=%s | baked brightness=%.2f | physical pixels not acknowledged',scene['name'],sid,len(scaled),fps,gain)
    return after,gain



def movie_test(x,info):
    """One bounded, append-only diagnostic sweep; no cleanup or global writes."""
    n=int(info['number_of_led'])
    if info.get('led_profile')!='RGBW' or not 1<=n<=1200:
        raise RuntimeError('Movie test requires RGBW')
    x.ensure()
    expected=x.fingerprint()
    if expected[0]!='movie':
        raise RuntimeError('Movie test requires an already lit tree in MOVIE; select an app movie first')
    version=x.req('fw/version').get('version','unknown')
    layout=x.req('led/layout/full')
    mapped_points(layout,n)
    listing=x.req('movies')
    formats=[{k:row.get(k) for k in ('descriptor_type','leds_per_frame','frames_number','fps')} for row in listing['movies']]
    LOG.info('MOVIE TEST firmware=%s family=%s LEDs=%s reported frame_rate=%s free_frames=%s max_capacity=%s existing_formats=%s',version,info.get('fw_family'),n,info.get('frame_rate'),listing.get('available_frames'),listing.get('max_capacity'),formats)
    base=rt_scene()
    base['brightness']=.08
    source=checked_frames(base,layout,n)
    # Identical 40 frames and byte count for every FPS, so only FPS varies.
    frames=[source[i*len(source)//MOVIE_TEST_FRAMES] for i in range(MOVIE_TEST_FRAMES)]
    if not spatially_varied(frames) or len(set(frames))<2:
        raise RuntimeError('Movie test frames not spatially or temporally varied')
    ledger=movie_ledger(x.host)
    results={}
    for fps in MOVIE_TEST_FPS:
        if STOP.is_set(): return
        x.ensure(); x.guarded(expected)
        inventory=x.req('movies')
        scene={**base,'id':str(uuid.uuid5(uuid.NAMESPACE_URL,'twinkly-ai-director/movie-test-v1/'+str(fps))),
               'name':'AI Movie Test '+str(fps),
               'expires_at':(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()}
        digest=hashlib.sha256(b''.join(frames)).hexdigest()
        sid=str(uuid.uuid5(uuid.NAMESPACE_URL,'twinkly-ai-director/movie/'+uid(scene['id'])+'/'+digest))
        existing=any(row.get('unique_id','').lower()==sid for row in inventory['movies'])
        if not existing and (len(inventory['movies'])>=16 or int(inventory['available_frames'])<len(frames)):
            results[fps]='SKIPPED capacity'
            LOG.warning('MOVIE TEST fps=%s SKIPPED: insufficient memory or slots; no deletion',fps)
            continue
        LOG.info('MOVIE TEST fps=%s START frames=%s duration=%.2fs bytes=%s free_frames=%s',fps,len(frames),len(frames)/fps,len(frames)*n*4,inventory['available_frames'])
        try:
            expected,_=movie_apply(x,scene,frames,n,expected,ledger,datetime.now(timezone.utc),fps=fps,diagnostic=True)
        except MovieTestRejected:
            results[fps]='REJECTED HTTP 400'
            LOG.warning('MOVIE TEST fps=%s REJECTED HTTP 400 at creation; no upload; inventory unchanged',fps)
            continue
        except Exception as exc:
            LOG.error('MOVIE TEST fps=%s STOPPED: %s; no further writes',fps,type(exc).__name__)
            raise
        results[fps]='CONFIRMED'
        LOG.info('MOVIE TEST fps=%s CONFIRMED via API; observe physical LEDs; holding 5 seconds',fps)
        for _ in range(5):
            if STOP.wait(1): return
            x.ensure(); x.guarded(expected)
    LOG.info('MOVIE TEST SUMMARY: %s',results)
    LOG.info('MOVIE TEST complete; last confirmed test film (if any) remains selected; no further writes. Change mode to resume automation.')



def movie_test_color(x,info,uuid_test=False):
    """Guarded COLOR test; optional fresh UUID v4 lowercase/uppercase trials."""
    n=int(info['number_of_led'])
    if info.get('led_profile')!='RGBW' or not 1<=n<=1200:
        raise RuntimeError('Movie color test requires RGBW')
    x.ensure()
    original=x.fingerprint()
    if original[0]!='movie':
        raise RuntimeError('Movie color test requires an already lit tree in MOVIE; select an app movie first')
    version=x.req('fw/version').get('version','unknown')
    layout=x.req('led/layout/full')
    mapped_points(layout,n)
    x.current_movie()
    listing=x.req('movies')
    formats=[{k:row.get(k) for k in ('descriptor_type','leds_per_frame','frames_number','fps')} for row in listing['movies']]
    LOG.info('MOVIE COLOR TEST firmware=%s family=%s LEDs=%s free_frames=%s max_capacity=%s existing_formats=%s',version,info.get('fw_family'),n,listing.get('available_frames'),listing.get('max_capacity'),formats)
    base=rt_scene()
    base['brightness']=.08
    source=checked_frames(base,layout,n)
    count=75; fps=15
    frames=[source[i*len(source)//count] for i in range(count)]
    if not spatially_varied(frames) or len(set(frames))<2:
        raise RuntimeError('Movie color test frames not spatially or temporally varied')
    scene={**base,'id':str(uuid.uuid5(uuid.NAMESPACE_URL,'twinkly-ai-director/movie-color-test-v1/75-15')),
           'name':'AI Color Test 15','expires_at':(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()}
    ledger=movie_ledger(x.host)
    raw=b''.join(frames)
    digest=hashlib.sha256(raw).hexdigest()
    sid=str(uuid.uuid5(uuid.NAMESPACE_URL,'twinkly-ai-director/movie/'+uid(scene['id'])+'/'+digest))
    existing=[] if uuid_test else [row for row in listing['movies'] if uid(row['unique_id'])==sid]
    if existing:
        row=existing[0]
        if (len(existing)!=1 or ledger['owned'].get(sid)!=digest or row.get('descriptor_type')!='rgbw_raw'
            or row.get('leds_per_frame')!=n or row.get('frames_number')!=count or row.get('fps')!=fps):
            LOG.warning('MOVIE COLOR TEST SUMMARY: SKIPPED unverified existing test film; no writes')
            return
    elif len(listing['movies'])>=16 or int(listing['available_frames'])<count:
        LOG.warning('MOVIE COLOR TEST SUMMARY: SKIPPED capacity; no writes')
        return
    # Prepare the exact COLOR fingerprint without writing the stored color.
    color=x.req('led/color')
    detail={k:color[k] for k in sorted(color) if k!='code'}
    if not all(type(detail.get(k)) is int and 0<=detail[k]<=255 for k in ('red','green','blue')):
        raise RuntimeError('Cannot verify stored COLOR; no mode change')
    x.guarded(original)
    if x.req('movies')!=listing:
        raise RuntimeError('Movie inventory changed before test; paused')
    x.guarded(original)
    expected=['color',detail,*original[2:]]
    LOG.info('MOVIE COLOR TEST START: switching MOVIE -> COLOR; frames=%s fps=%s bytes=%s',count,fps,len(raw))
    x.req('led/mode','POST',{'mode':'color'})
    x.guarded(expected)
    try:
        # Keep the original inventory unchanged until the first creation attempt.
        if x.req('movies')!=listing:
            raise RuntimeError('Movie inventory changed after mode change; paused')
        if uuid_test:
            # XLED Plus sends UUID v4 in lowercase. Try uppercase only after
            # an explicit HTTP 400 with unchanged inventory and selection.
            results={}
            confirmed=None
            for case in ('lower','upper'):
                x.ensure(); x.guarded(expected)
                if x.req('movies')!=listing or x.current_movie()!=original[1]:
                    raise RuntimeError('Movie inventory or original selection changed; paused')
                wire=str(uuid.uuid4())
                if case=='upper': wire=wire.upper()
                LOG.info('MOVIE UUID TEST START case=%s uuid=%s frames=%s fps=%s',case,wire,count,fps)
                try:
                    confirmed,_=movie_apply(x,scene,frames,n,expected,ledger,datetime.now(timezone.utc),fps=fps,diagnostic=True,wire_uuid=wire)
                except MovieTestRejected:
                    results[case]='REJECTED HTTP 400'
                    LOG.warning('MOVIE UUID TEST case=%s REJECTED HTTP 400; inventory unchanged',case)
                    continue
                results[case]='CONFIRMED'
                LOG.info('MOVIE UUID TEST SUMMARY: %s',results)
                break
            if confirmed is None:
                LOG.info('MOVIE UUID TEST SUMMARY: %s',results)
                raise MovieTestRejected('All UUID v4 variants rejected')
        else:
            confirmed,_=movie_apply(x,scene,frames,n,expected,ledger,datetime.now(timezone.utc),fps=fps,diagnostic=True)
    except MovieTestRejected:
        LOG.warning('MOVIE COLOR TEST SUMMARY: REJECTED HTTP 400 at creation; no upload; inventory unchanged')
        # Restore only if the previous selection remains verifiable, all movies
        # are unchanged and COLOR still matches the state we established.
        x.guarded(expected)
        if x.req('movies')!=listing or x.current_movie()!=original[1]:
            raise RuntimeError('Original movie selection changed or unreadable; no restoration')
        x.guarded(expected)
        x.req('led/mode','POST',{'mode':'movie'})
        x.guarded(original)
        LOG.info('MOVIE COLOR TEST: original movie restored and verified')
        return
    except Exception as exc:
        LOG.error('MOVIE COLOR TEST SUMMARY: STOPPED %s; no further writes',type(exc).__name__)
        raise
    LOG.info('MOVIE COLOR TEST SUMMARY: CONFIRMED 75 frames at 15 FPS via API; check physical LEDs')
    x.guarded(confirmed)
    LOG.info('MOVIE COLOR TEST complete; test movie stays selected. Change mode to resume automation.')



def movie_test_off(x,info):
    """Explicit one-shot OFF diagnostic. Never delete or overwrite movies."""
    n=int(info['number_of_led'])
    if info.get('led_profile')!='RGBW' or not 1<=n<=1200:
        raise RuntimeError('OFF test requires RGBW')
    x.ensure()
    original=x.fingerprint()
    if original[0]!='movie':
        raise RuntimeError('OFF test requires an already lit tree in MOVIE; select an app movie first')
    version=x.req('fw/version').get('version','unknown')
    layout=x.req('led/layout/full'); mapped_points(layout,n)
    listing=x.req('movies')
    playlist=x.req('playlist')
    rows=listing['movies']
    max_movies=info.get('max_movies')
    limit=min(16,max_movies) if type(max_movies) is int and max_movies>0 else 15
    LOG.info('MOVIE OFF TEST firmware=%s family=%s LEDs=%s bytes_per_led=%s max_movies_reported=%s conservative_limit=%s stored=%s free_frames=%s max_capacity=%s playlist_entries=%s',version,info.get('fw_family'),n,info.get('bytes_per_led'),max_movies,limit,len(rows),listing.get('available_frames'),listing.get('max_capacity'),len(playlist['entries']))
    try:
        config=x.req('led/config')
        strings=config.get('strings',[])
        LOG.info('MOVIE OFF TEST LED config: string_count=%s string_led_counts=%s',len(strings),[row.get('len',row.get('number_of_led')) for row in strings])
    except (HTTPError,ValueError,TypeError,KeyError,AttributeError):
        LOG.info('MOVIE OFF TEST LED config unavailable')
    count=75; fps=15
    if len(rows)>=limit or int(listing['available_frames'])<=count:
        LOG.warning('MOVIE OFF TEST SUMMARY: SKIPPED capacity or movie slot limit; no writes')
        return
    base=rt_scene(); base['brightness']=.08
    source=checked_frames(base,layout,n)
    frames=[source[i*len(source)//count] for i in range(count)]
    if not spatially_varied(frames) or len(set(frames))<2 or any(len(f)!=4*n for f in frames):
        raise RuntimeError('Invalid OFF diagnostic frames')
    raw=b''.join(frames); digest=hashlib.sha256(raw).hexdigest()
    ledger=movie_ledger(x.host)
    def guard_off(selection=True):
        if STOP.is_set() or x.req('led/mode')['mode']!='off':
            raise RuntimeError('OFF diagnostic interrupted or mode changed; paused')
        brightness=x.req('led/out/brightness')
        if [brightness.get('mode'),brightness.get('value')]!=original[2:]:
            raise RuntimeError('Brightness changed during OFF diagnostic; paused')
        if selection and x.current_movie()!=original[1]:
            raise RuntimeError('Movie selection changed during OFF diagnostic; paused')
        if x.req('playlist')!=playlist:
            raise RuntimeError('Playlist changed during OFF diagnostic; paused')
    def unchanged():
        guard_off()
        if x.req('movies')!=listing:
            raise RuntimeError('Movie inventory changed during OFF diagnostic; paused')
    x.guarded(original)
    if x.req('movies')!=listing or x.req('playlist')!=playlist:
        raise RuntimeError('Inventory or playlist changed before OFF; paused')
    x.guarded(original)
    LOG.info('MOVIE OFF TEST: intentionally switching lit tree to OFF for one diagnostic run')
    x.req('led/mode','POST',{'mode':'off'})
    unchanged()
    results={}
    for label,name in (('native_off','AI Color Test 15'),('native_short','AI')):
        unchanged()
        sid=str(uuid.uuid4())
        if any(uid(row['unique_id'])==sid for row in rows):
            raise RuntimeError('Fresh movie UUID collision')
        payload={'name':name,'unique_id':sid,'descriptor_type':'rgbw_raw','leds_per_frame':n,'frames_number':count,'fps':fps}
        LOG.info('MOVIE OFF TEST %s request JSON: %s',label,json.dumps(payload,separators=(',',':')))
        try:
            try:
                created=x.req('movies/new','POST',payload)
            except HTTPError as exc:
                if exc.code!=400: raise
                unchanged()
                results[label]='REJECTED HTTP 400'
                LOG.warning('MOVIE OFF TEST %s rejected; inventory unchanged',label)
                continue
            LOG.info('MOVIE OFF TEST creation response code=%s id=%s',created.get('code'),created.get('id'))
            if created.get('code')!=1000:
                raise RuntimeError('Movie creation not confirmed')
            guard_off()
            uploaded=x.req('movies/full','POST',raw,{'Content-Type':'application/octet-stream'})
            if uploaded.get('code')!=1000 or ('frames_number' in uploaded and int(uploaded['frames_number'])!=count):
                raise RuntimeError('Movie upload not confirmed')
            guard_off(selection=False)
            after=x.req('movies')
            new=[row for row in after['movies'] if uid(row['unique_id'])==sid]
            old=[row for row in after['movies'] if uid(row['unique_id'])!=sid]
            if old!=rows or len(new)!=1:
                raise RuntimeError('Movie inventory not confirmed; no further writes')
            row=new[0]
            if any(row.get(k)!=payload[k] for k in ('descriptor_type','leds_per_frame','frames_number','fps')):
                raise RuntimeError('New movie metadata mismatch')
            archive_movie(sid,raw,digest); record_movie(ledger,sid,digest)
            guard_off(selection=False)
            if x.req('movies')!=after:
                raise RuntimeError('Inventory changed before selection')
            x.req(x.movie_path,'POST',{'id':int(row['id'])})
            # Selection may itself enter MOVIE; do not override another mode.
            state=x.fingerprint()
            target=['movie',sid,*original[2:]]
            if state==['off']:
                guard_off(selection=False)
                if x.current_movie()!=sid: raise RuntimeError('New movie selection unverified')
                x.req('led/mode','POST',{'mode':'movie'})
            x.guarded(target)
            results[label]='CONFIRMED'
            LOG.info('MOVIE OFF TEST SUMMARY: %s; physical pixels not acknowledged',results)
            return
        except Exception:
            LOG.error('MOVIE OFF TEST stopped; no further writes')
            raise
    unchanged()
    x.req('led/mode','POST',{'mode':'movie'})
    x.guarded(original)
    LOG.info('MOVIE OFF TEST SUMMARY: %s; original movie restored and verified',results)



PRODUCTION_MOVIE_FPS=15
PRODUCTION_MOVIE_NAME='AI'

def production_gain(scene,now):
    # Daypart changes occur at 06:00 and 23:00, not three minutes early.
    return min(scene['brightness'],brightness_cap(now))


def production_movie(x,info,scene,frames,expected,ledger,now,cleanup='off'):
    """Hardware-proven OFF/short-name protocol; no unsafe retry after a write."""
    n=int(info['number_of_led'])
    validate(scene,False)
    if not playback_allowed(scene,now): raise MovieUnavailable('Scene grace elapsed')
    if expected[0] not in ('movie','color','effect','rt'):
        raise MovieUnavailable('Requires a lit controller')
    if STOP.is_set(): raise RuntimeError('Shutdown requested')
    gain=production_gain(scene,now)
    count=max(2,round(len(frames)*PRODUCTION_MOVIE_FPS/FPS))
    if not frames or count>750: raise MovieUnavailable('Unsupported movie length')
    scaled=[scale_frame(frames[i*len(frames)//count],gain/scene['brightness']) for i in range(count)]
    if not spatially_varied(scaled) or len(set(scaled))<2 or any(len(f)!=4*n for f in scaled):
        raise MovieUnavailable('Movie frames invalid or uniform')
    raw=b''.join(scaled); digest=hashlib.sha256(raw).hexdigest()
    key=uid(scene['id'])+':'+digest+':15'
    x.guarded(expected)
    # Selection endpoint must already be readable, including when starting in RT.
    original_selection=x.current_movie()
    listing=x.req('movies'); playlist=x.req('playlist')
    rows=listing['movies']
    if not isinstance(rows,list) or not isinstance(playlist.get('entries'),list):
        raise MovieUnavailable('Inventory or playlist unreadable')
    reported=info.get('max_movies')
    limit=min(55,reported) if type(reported) is int and reported>0 else 15
    keys=ledger.get('scene_keys',{})
    known=keys.get(key) if isinstance(keys,dict) else None
    def locate(entries,sid):
        return [r for r in entries if uid(r['unique_id'])==sid]
    def metadata(row):
        return (row.get('descriptor_type')=='rgbw_raw' and row.get('leds_per_frame')==n
                and row.get('frames_number')==count and row.get('fps')==PRODUCTION_MOVIE_FPS)
    matches=locate(rows,known) if known else []
    if matches:
        if len(matches)!=1 or ledger['owned'].get(known)!=digest or not metadata(matches[0]):
            raise MovieUnavailable('Unverified existing movie')
        sid=known
    else:
        sid=str(uuid.uuid4())
        if locate(rows,sid): raise MovieUnavailable('UUID collision')
    need_upload=not matches
    needs_cleanup=need_upload and (len(rows)>=limit or int(listing['available_frames'])<=count)
    if needs_cleanup:
        if cleanup!='ai_only': raise MovieUnavailable('Movie memory/slots full; all existing movies preserved')
        if int(listing.get('max_capacity',0))<=count: raise MovieUnavailable('Insufficient total capacity')
        snap,owned=cleanup_snapshot(x,ledger,n)
        if snap!=listing or playlist['entries'] or original_selection not in owned:
            raise MovieUnavailable('Cleanup refused: original selection or playlist not verified AI-only')
    if production_gain(scene,datetime.now(timezone.utc))<gain:
        raise MovieUnavailable('Brightness cap changed before upload')
    if need_upload and production_gain(scene,now+timedelta(minutes=3))<gain:
        raise MovieUnavailable('Bright upload deferred near 23:00 boundary; RT can keep full brightness until 23:00')
    def guard_off(selection=True):
        if STOP.is_set() or x.req('led/mode')['mode']!='off':
            raise RuntimeError('OFF upload interrupted or mode changed; paused')
        brightness=x.req('led/out/brightness')
        if [brightness.get('mode'),brightness.get('value')]!=expected[2:]:
            raise RuntimeError('Brightness changed during upload; paused')
        if selection and x.current_movie()!=original_selection:
            raise RuntimeError('Original movie selection changed; paused')
        if x.req('playlist')!=playlist:
            raise RuntimeError('Playlist changed during upload; paused')
    def check_inventory(before,selection=True):
        guard_off(selection)
        if x.req('movies')!=before:
            raise RuntimeError('Movie inventory changed; paused')
    # A cached movie already selected can be confirmed without any interruption.
    if matches and expected==['movie',sid,*expected[2:]]:
        return expected,gain
    x.guarded(expected)
    if x.req('movies')!=listing or x.req('playlist')!=playlist or x.current_movie()!=original_selection:
        raise MovieUnavailable('Inventory changed before OFF; no writes')
    x.guarded(expected)
    LOG.info('MOVIE upload: %s | technical name=%s | %s frames @ %s FPS | gain=%.2f | short OFF transaction',scene['name'],PRODUCTION_MOVIE_NAME,count,PRODUCTION_MOVIE_FPS,gain)
    x.req('led/mode','POST',{'mode':'off'})
    check_inventory(listing)
    if needs_cleanup:
        again,ids=cleanup_snapshot(x,ledger,n)
        if again!=listing or ids!=owned: raise RuntimeError('Cleanup inventory changed; paused')
        check_inventory(listing)
        LOG.info('MOVIE cleanup: clearing %s verified locally archived AI movies only',len(owned))
        x.req('movies','DELETE')
        guard_off(selection=False)
        listing=x.req('movies')
        if listing.get('movies')!=[] or int(listing['available_frames'])<=count:
            raise RuntimeError('Cleanup not confirmed; paused')
        rows=[]
        LOG.info('MOVIE cleanup confirmed; free frames=%s',listing['available_frames'])
    if need_upload:
        check_inventory(listing,selection=not needs_cleanup)
        payload={'name':PRODUCTION_MOVIE_NAME,'unique_id':sid,'descriptor_type':'rgbw_raw','leds_per_frame':n,'frames_number':count,'fps':PRODUCTION_MOVIE_FPS}
        try:
            created=x.req('movies/new','POST',payload)
        except HTTPError as exc:
            if exc.code!=400 or needs_cleanup: raise
            check_inventory(listing)
            # Clean rejection only: restore the verified original mode.
            x.req('led/mode','POST',{'mode':expected[0]})
            x.guarded(expected)
            raise MovieUnavailable('Short-name creation rejected; original mode restored') from exc
        if created.get('code')!=1000 or type(created.get('id')) is not int:
            raise RuntimeError('Movie creation not confirmed; paused')
        guard_off(selection=not needs_cleanup)
        result=x.req('movies/full','POST',raw,{'Content-Type':'application/octet-stream'})
        if result.get('code')!=1000 or ('frames_number' in result and int(result['frames_number'])!=count):
            raise RuntimeError('Movie upload not confirmed; paused')
        guard_off(selection=False)
        after=x.req('movies')
        matches=locate(after['movies'],sid)
        if (len(matches)!=1 or [r for r in after['movies'] if uid(r['unique_id'])!=sid]!=rows
                or not metadata(matches[0]) or matches[0]['id']!=created['id']):
            raise RuntimeError('Uploaded movie inventory or metadata not confirmed; paused')
        archive_movie(sid,raw,digest)
        record_movie(ledger,sid,digest,key)
    else:
        after=listing
    check_inventory(after,selection=False)
    if production_gain(scene,datetime.now(timezone.utc))<gain:
        raise RuntimeError('Brightness cap dropped during upload; left OFF, no further writes')
    x.req(x.movie_path,'POST',{'id':int(matches[0]['id'])})
    target=['movie',sid,*expected[2:]]
    if x.fingerprint()==['off']:
        guard_off(selection=False)
        if x.current_movie()!=sid: raise RuntimeError('New selection not verified; paused')
        x.req('led/mode','POST',{'mode':'movie'})
    x.guarded(target)
    LOG.info('MOVIE confirmed: %s | technical name=AI | frames=%s | fps=%s | baked brightness=%.2f | physical pixels not acknowledged',scene['name'],count,PRODUCTION_MOVIE_FPS,gain)
    return target,gain


def stream_movie(x,info,poll,hybrid=False,cleanup='off'):
    """Prefer verified controller playback, falling back only from known safe state."""
    n=int(info['number_of_led'])
    if info.get('led_profile')!='RGBW' or not 1<=n<=1200: raise RuntimeError('Unsupported RGBW controller')
    x.ensure(); expected=x.fingerprint()
    if expected[0] not in ('movie','color','effect','rt'): raise RuntimeError('Movie requires already lit tree; no power-on')
    layout=x.req('led/layout/full'); mapped_points(layout,n)
    ledger=movie_ledger(x.host)
    active=None; last_attempt=None; next_poll=0
    LOG.info('MOVIE automatic: %s; cleanup=%s; short name AI; 15 FPS; OFF upload transaction','hybrid_auto' if hybrid else 'movie_auto',cleanup)
    while not STOP.is_set():
        recover_rt(x,expected)
        now=datetime.now(timezone.utc)
        candidate=None
        if active and not playback_allowed(active[0],now):
            LOG.info('MOVIE scene grace elapsed; switching to local RT recovery')
            return stream_rt(x,info,poll,expected_start=expected)
        if active and production_gain(active[0],now)!=active[2]:
            candidate=(active[0],active[1])
            LOG.info('MOVIE brightness transition: %.2f -> %.2f',active[2],production_gain(active[0],now))
        if time.monotonic()>=next_poll:
            next_poll=time.monotonic()+poll
            try:
                fresh=prepare_candidate(last_attempt,layout,n)
                if fresh: candidate=fresh
            except Exception as exc:
                LOG.warning('MOVIE feed rejected: %s',type(exc).__name__)
        if candidate:
            scene,frames=candidate; last_attempt=scene['id']
            try:
                expected,gain=production_movie(x,info,scene,frames,expected,ledger,datetime.now(timezone.utc),cleanup)
            except MovieUnavailable as exc:
                LOG.warning('MOVIE unavailable: %s',exc)
                recover_rt(x,expected)
                # Fallback is deliberately session-sticky, not an hourly write retry.
                if hybrid or (active and production_gain(active[0],datetime.now(timezone.utc))<active[2]) or expected[0]=='rt':
                    LOG.info('MOVIE -> RT fallback for this session; no further movie writes')
                    cache_scene(scene)
                    return stream_rt(x,info,poll,initial=candidate,expected_start=expected)
                LOG.warning('movie_auto keeps previous safe movie; next fresh scene may be attempted')
            else:
                active=(scene,frames,gain); cache_scene(scene)
        elif active is None and (hybrid or expected[0]=='rt'):
            LOG.info('No initial valid movie scene; using continuous RT cache/fallback')
            return stream_rt(x,info,poll,expected_start=expected)
        STOP.wait(min(3,max(.1,next_poll-time.monotonic())))


def run():
    cfg=json.loads((DATA/'options.json').read_text()); host=checked_ip(cfg['twinkly_ip']); mode=cfg['mode']; poll=int(cfg['poll_seconds'])
    if mode not in ('diagnostic','probe','test','auto','rt_test','rt_auto','rt_channels','rt_index','rt_spatial','rt_gif','movie_auto','hybrid_auto','movie_test','movie_test_color','movie_test_uuid','movie_test_off') or not 60<=poll<=600: raise ValueError('Invalid options')
    cleanup=cfg.get('movie_cleanup','off')
    if cleanup not in ('off','ai_only'): raise ValueError('Invalid movie_cleanup option')
    x=Xled(host); LOG.info('Twinkly AI Director 1.3.0 | mode=%s',mode)
    info=x.info(); LOG.info('Controller: LEDs=%s profile=%s family=%s movie_capacity=%s',info.get('number_of_led'),info.get('led_profile'),info.get('fw_family'),info.get('movie_capacity'))
    if mode=='diagnostic':
        channels=controller_channels(info)
        LOG.info('Detected %s: %s bytes per LED',info['led_profile'],channels)
        LOG.info('Diagnostic only; no login or lighting commands sent. Change mode to rt_channels or rt_spatial and restart to try an animation.')
        return
    channels=controller_channels(info)
    if channels==3 and mode not in ('probe','rt_test','rt_auto','rt_channels','rt_index','rt_spatial','rt_gif'):
        raise RuntimeError('RGB controllers support RT modes only; select rt_auto (movie uploads not yet verified)')
    if mode=='probe':
        probe(x)
        return
    if mode=='movie_test_off':
        movie_test_off(x,info)
        return
    if mode=='movie_test_uuid':
        movie_test_color(x,info,uuid_test=True)
        return
    if mode=='movie_test_color':
        movie_test_color(x,info)
        return
    if mode=='movie_test':
        movie_test(x,info)
        return
    if mode in ('movie_auto','hybrid_auto'):
        stream_movie(x,info,poll,hybrid=mode=='hybrid_auto',cleanup=cleanup)
        return
    if mode in ('rt_test','rt_auto','rt_channels','rt_index','rt_spatial','rt_gif'):
        stream_rt(x,info,poll,test=mode!='rt_auto',diagnostic=mode if mode in ('rt_channels','rt_index','rt_spatial','rt_gif') else None)
        return
    state=load_state(host)
    x.ensure(); baseline=x.fingerprint()
    if baseline[0]=='off': raise RuntimeError('Tree is off. Turn on manually, then restart add-on.')
    if mode=='test':
        if baseline[0] not in ('movie','color','effect'): raise RuntimeError('Choose a normal color, effect or movie first')
        scene=test_scene(); result=x.apply(scene,baseline,state['known']); remember(state,scene,result)
        LOG.info('Test complete. Check physical tree and standard HA controls. Set mode=auto and restart only if satisfied.')
        return
    arm_auto(state, baseline)
    LOG.info('Auto armed; polling %s every %s seconds',FEED,poll)
    while not STOP.is_set():
        # Read feed first. Do not retry mutating operations automatically.
        try: scene=fetch_scene()
        except Exception as exc:
            LOG.warning('GitHub scene feed unavailable: %s',exc); scene=None
        if not STOP.is_set() and scene and uid(scene['id'])!=state['last_id']:
            x.ensure()
            try: x.guarded(state['baseline'])
            except HTTPError as exc:
                if exc.code not in (401,403): raise
                x.login(); x.guarded(state['baseline'])
            if scene['pattern']=='media':
                LOG.info('Media scene needs rt_auto; no lighting writes')
            else:
                result=x.apply(scene,state['baseline'],state['known']); remember(state,scene,result)
        STOP.wait(poll)

def main():
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    for sig in (signal.SIGTERM,signal.SIGINT): signal.signal(sig,lambda *_:STOP.set())
    try: run()
    except Exception as exc:
        LOG.error('PAUSED: %s: %s',type(exc).__name__,exc)
        LOG.error('No further commands will be sent. Check configuration and restart manually.')
    while not STOP.wait(60): pass

if __name__=='__main__': main()

