import base64, io, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import director as d

LAYOUT={'source':'3d','coordinates':[{'x':(i%20)/19,'y':(i//20)/29,'z':(i%7)/6} for i in range(600)]}
INFO={'number_of_led':600,'led_profile':'RGBW'}

class FakeController:
    host='192.168.1.2'
    token=base64.b64encode(b'12345678').decode()
    http_timeout=25
    mode='movie'
    def ensure(self): pass
    def fingerprint(self): return [self.mode,'movie-id' if self.mode=='movie' else None,'enabled',36] if self.mode!='off' else ['off']
    def req(self,path,method='GET',payload=None):
        if path=='fw/version': return {'version':'2.4.14'}
        if path=='led/layout/full': return LAYOUT
        if path=='led/mode' and method=='POST': self.mode=payload['mode']; return {}
        raise AssertionError(path)

class Clock:
    t=0
    def monotonic(self): return self.t
    def wait(self,s): self.t+=s; return self.is_set()
    def is_set(self): return self.t>=self.limit
    def __init__(self,limit): self.limit=limit

class Socket:
    def __init__(self): self.sent=0; self.frames=set(); self.chunks=[]
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def settimeout(self,t): pass
    def sendto(self,p,addr):
        self.sent+=1; self.chunks.append(p[12:]);
        if len(self.chunks)==3:
            self.frames.add(b''.join(self.chunks)); self.chunks=[]

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene=d.local_recovery_scene(); cls.frames=d.checked_frames(cls.scene,LAYOUT,600)
    def test_ribbon(self):
        self.assertEqual(len(self.frames),8*d.FPS); self.assertTrue(all(len(f)==2400 for f in self.frames)); self.assertGreater(len(set(self.frames)),32)
    def test_packet(self):
        p=d.rt_packets(FakeController.token,self.frames[0]); self.assertEqual([len(x)-12 for x in p],[900,900,600]); self.assertEqual(b''.join(x[12:] for x in p),self.frames[0])
    def test_uniform_procedural_rejected(self):
        s=d.rt_scene(); s['pattern']='breathing'
        with self.assertRaisesRegex(ValueError,'uniform'): d.checked_frames(s,LAYOUT,600)
    def test_uniform_gif_rejected(self):
        b=io.BytesIO(); Image.new('RGB',(24,40),(120,60,30)).save(b,format='GIF'); s={**self.scene,'media_b64':base64.b64encode(b.getvalue()).decode()}
        with self.assertRaisesRegex(ValueError,'uniform'): d.checked_frames(s,LAYOUT,600)
    def test_night_quantization_rejected(self):
        self.assertFalse(d.spatially_varied([d.scale_frame(bytes([0,1,0,0,0,0,0,0]),.08/.35)]))
    def test_brightness(self):
        for h,cap in [(4,.08),(5,1.0),(6,1.0),(15,1.0),(16,1.0),(20,1.0),(21,1.0),(22,.08)]: self.assertEqual(d.brightness_cap(datetime(2026,12,7,h,0,tzinfo=timezone.utc)),cap)
    def test_full_brightness_validation_and_scaling(self):
        s={**self.scene,'brightness':1.0}
        self.assertEqual(d.validate(s,False),s)
        for invalid in (1.01,0.04,True):
            with self.assertRaisesRegex(ValueError,'Invalid brightness'):
                d.validate({**s,'brightness':invalid},False)
        frame=bytes([0,255,128,64])
        self.assertEqual(d.scale_frame(frame,1.0),frame)
        self.assertEqual(d.scale_frame(frame,.10),bytes([0,26,13,6]))
    def test_25fps_media_timing(self):
        self.assertEqual(d.FPS,25)
        self.assertEqual(d.TRANSITION_FRAMES,50)
        images=[Image.new('RGB',(24,40),(255,0,0)),Image.new('RGB',(24,40),(0,255,0)),Image.new('RGB',(24,40),(0,0,255))]
        for delay,expected in [(40,3),(120,9),(20,2)]:
            buf=io.BytesIO()
            images[0].save(buf,format='GIF',save_all=True,append_images=images[1:],duration=delay,loop=0)
            scene={**self.scene,'media_b64':base64.b64encode(buf.getvalue()).decode()}
            frames=d.raster_frames(scene,LAYOUT,600)
            self.assertEqual(len(frames),expected)
            if delay==40: self.assertEqual(len(set(frames)),3)
    def test_cache(self):
        with tempfile.TemporaryDirectory() as t, patch.object(d,'DATA',Path(t)):
            d.cache_scene(self.scene); s,f=d.cached_candidate(LAYOUT,600); self.assertEqual(s,self.scene); self.assertEqual(f,self.frames)
            s={**s,'expires_at':(datetime.now(timezone.utc)-timedelta(hours=1)).isoformat()}; d.cache_scene(s); self.assertIsNotNone(d.cached_candidate(LAYOUT,600))
            s['expires_at']=(datetime.now(timezone.utc)-timedelta(hours=25)).isoformat(); d.cache_scene(s); self.assertIsNone(d.cached_candidate(LAYOUT,600))
    def test_continuous_gif(self):
        c=Clock(135); sock=Socket(); x=FakeController()
        with patch.object(d,'STOP',c),patch.object(d.time,'monotonic',c.monotonic),patch.object(d.socket,'socket',return_value=sock),patch.object(d,'local_recovery_scene',return_value=self.scene):
            d.stream_rt(x,INFO,120,test=True,diagnostic='rt_gif')
        self.assertGreaterEqual(sock.sent,(135*d.FPS-1)*3); self.assertGreater(len(sock.frames),32)
    def test_index_still_bounded(self):
        c=Clock(135); sock=Socket(); x=FakeController()
        with patch.object(d,'STOP',c),patch.object(d.time,'monotonic',c.monotonic),patch.object(d.socket,'socket',return_value=sock): d.stream_rt(x,INFO,120,test=True,diagnostic='rt_index')
        self.assertLessEqual(abs(sock.sent-60*d.FPS*3),3)
    def test_manual_off(self):
        x=FakeController(); x.mode='off'
        with self.assertRaisesRegex(RuntimeError,'already lit'): d.stream_rt(x,INFO,120,test=True,diagnostic='rt_gif')
        self.assertEqual(x.mode,'off')
    def test_override_not_reentered(self):
        x=FakeController()
        with self.assertRaisesRegex(RuntimeError,'Manual override'): d.recover_rt(x,['rt',None,'enabled',36])
        self.assertEqual(x.mode,'movie')
    def test_recover_transient(self):
        with patch.object(d,'rt_check',side_effect=[d.RTUnavailable(),None]) as check,patch.object(d.STOP,'wait',return_value=False): d.recover_rt(FakeController(),['rt',None,'enabled',36]); self.assertEqual(check.call_count,2)
    def test_crossfade(self):
        a=bytes([0,10,20,30]); b=bytes([100,100,100,100]); self.assertEqual(d.blend_frame(a,b,d.TRANSITION_FRAMES),b); self.assertEqual(d.blend_frame(a,b,d.TRANSITION_FRAMES//2),bytes([50,55,60,65]))
    def test_auto_fallback_bad_feed(self):
        class FailedFuture:
            def done(self): return True
            def result(self): raise ValueError('uniform')
        class Pool:
            def __init__(self,*a,**kw): pass
            def __enter__(self): return self
            def __exit__(self,*a): pass
            def submit(self,*a): return FailedFuture()
        c=Clock(135); sock=Socket(); x=FakeController()
        with patch.object(d,'STOP',c),patch.object(d.time,'monotonic',c.monotonic),patch.object(d.socket,'socket',return_value=sock),patch.object(d,'local_recovery_scene',return_value=self.scene),patch.object(d,'cached_candidate',return_value=None),patch.object(d,'ThreadPoolExecutor',Pool): d.stream_rt(x,INFO,120)
        self.assertGreaterEqual(sock.sent,(135*d.FPS-1)*3); self.assertGreater(len(sock.frames),32)


class MovieTests(unittest.TestCase):
    def setUp(self):
        self.scene=d.rt_scene()
        self.scene['brightness']=1.0
        self.frames=[bytes([0,255,0,0,0,0,255,0]),bytes([255,0,0,0,0,0,0,255])]
        self.now=datetime(2026,12,11,12,tzinfo=timezone.utc)
        self.expected=['movie','previous','enabled',36]
        self.ledger={'host':'192.168.1.2','owned':{}}

    class MovieController:
        movie_path='movies/current'
        def __init__(self,free=200):
            self.state=['movie','previous','enabled',36]
            self.free=free
            self.entries=[]
            self.writes=[]
        def current_movie(self): return self.state[1]
        def fingerprint(self): return self.state[:]
        def guarded(self,expected):
            if self.state!=expected or self.state[0]=='off': raise RuntimeError('Manual override')
        def req(self,path,method='GET',data=None,headers=None):
            if method=='GET' and path=='movies':
                return {'movies':self.entries[:],'available_frames':self.free}
            self.writes.append((path,method,data))
            if path=='movies/new':
                self.pending=dict(data,id=1)
            elif path=='movies/full':
                self.entries.append(self.pending)
                return {'frames_number':len(data)//8}
            elif path=='movies/current':
                self.state=['movie',self.entries[0]['unique_id'],'enabled',36]
            else: raise AssertionError(path)
            return {}

    def test_append_movie_and_reuse(self):
        x=self.MovieController()
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)), patch.object(d,'movie_gain',return_value=1.0):
            baseline,gain=d.movie_apply(x,self.scene,self.frames,2,self.expected,self.ledger,self.now)
            self.assertEqual(gain,1)
            self.assertEqual(x.writes[1][2],b''.join(self.frames))
            self.assertEqual(x.entries[0]['frames_number'],2)
            self.assertEqual(x.entries[0]['fps'],25)
            self.assertEqual(x.entries[0]['descriptor_type'],'rgbw_raw')
            d.movie_apply(x,self.scene,self.frames,2,baseline,self.ledger,self.now)
            self.assertEqual([w[0] for w in x.writes],['movies/new','movies/full','movies/current','movies/current'])

    def test_capacity_no_writes(self):
        x=self.MovieController(free=1)
        with self.assertRaises(d.MovieUnavailable):
            d.movie_apply(x,self.scene,self.frames,2,self.expected,self.ledger,self.now)
        self.assertEqual(x.writes,[])

    def test_manual_off_no_writes(self):
        x=self.MovieController()
        x.state=['off']
        with self.assertRaises(RuntimeError):
            d.movie_apply(x,self.scene,self.frames,2,self.expected,self.ledger,self.now)
        self.assertEqual(x.writes,[])

    def test_night_baked_brightness(self):
        scaled,gain=d.movie_frames(self.scene,self.frames,datetime(2026,12,11,23,tzinfo=timezone.utc))
        self.assertEqual(gain,.08)
        self.assertEqual(max(max(f) for f in scaled),20)

    def test_boundary_no_writes(self):
        x=self.MovieController()
        with self.assertRaises(d.MovieUnavailable):
            d.movie_apply(x,self.scene,self.frames,2,self.expected,self.ledger,datetime(2026,12,11,21,59,30,tzinfo=timezone.utc))
        self.assertEqual(x.writes,[])

    def test_unowned_existing_movie_rejected(self):
        x=self.MovieController()
        raw=b''.join(self.frames)
        sid=str(d.uuid.uuid5(d.uuid.NAMESPACE_URL,'twinkly-ai-director/movie/'+self.scene['id']+'/'+d.hashlib.sha256(raw).hexdigest()))
        x.entries=[{'unique_id':sid,'id':2,'descriptor_type':'rgbw_raw','leds_per_frame':2,'frames_number':2,'fps':25}]
        with self.assertRaises(d.MovieUnavailable):
            d.movie_apply(x,self.scene,self.frames,2,self.expected,self.ledger,self.now)
        self.assertEqual(x.writes,[])


class CleanupTests(MovieTests):
    # Reuse the base regression fixtures but test the destructive path with
    # a controller that refuses DELETE in movie mode.
    class CleanupController(MovieTests.MovieController):
        def __init__(self):
            super().__init__(free=1)
            self.playlist=[]
            self.color={'red':10,'green':20,'blue':30,'code':1000}
            self.capacity=200
        def req(self,path,method='GET',data=None,headers=None):
            if path=='movies' and method=='GET':
                return {'movies':self.entries[:],'available_frames':self.free,'max_capacity':self.capacity}
            if path=='playlist' and method=='GET': return {'entries':self.playlist[:]}
            if path=='led/color' and method=='GET': return self.color.copy()
            if path=='led/mode' and method=='POST':
                self.writes.append((path,method,data))
                self.state=['color',{'red':10,'green':20,'blue':30},'enabled',36]
                return {}
            if path=='movies' and method=='DELETE':
                assert self.state[0] not in ('movie','playlist')
                self.writes.append((path,method,data))
                self.entries=[]; self.free=self.capacity
                return {}
            return super().req(path,method,data,headers)

    def owned_controller(self):
        x=self.CleanupController()
        raw=b''.join(self.frames)
        sid=str(d.uuid.uuid4())
        digest=d.hashlib.sha256(raw).hexdigest()
        d.archive_movie(sid,raw,digest)
        self.ledger['owned'][sid]=digest
        x.entries=[{'unique_id':sid,'id':0,'descriptor_type':'rgbw_raw','leds_per_frame':2,'frames_number':2,'fps':25}]
        x.state=['movie',sid,'enabled',36]
        return x

    def prepare(self,x,policy='ai_only'):
        return d.prepare_movie_capacity(x,self.scene,self.frames,2,x.state[:],self.ledger,self.now,policy)

    def test_cleanup_owned_and_reupload(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)), patch.object(d,'movie_gain',return_value=1.0):
            x=self.owned_controller()
            baseline=self.prepare(x)
            self.assertEqual(baseline[0],'color')
            self.assertEqual(x.entries,[])
            self.assertEqual([w[:2] for w in x.writes],[('led/mode','POST'),('movies','DELETE')])
            after,gain=d.movie_apply(x,self.scene,self.frames,2,baseline,self.ledger,self.now)
            self.assertEqual(after[0],'movie')
            self.assertEqual(len(x.entries),1)
            self.assertEqual(len(list((Path(tmp)/'movie-archive').glob('*.wrgb'))),2)

    def test_cleanup_foreign_blocked(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)):
            x=self.owned_controller()
            x.entries.append(dict(x.entries[0],unique_id=str(d.uuid.uuid4()),id=1))
            with self.assertRaises(d.MovieUnavailable): self.prepare(x)
            self.assertEqual(x.writes,[])

    def test_cleanup_playlist_blocked(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)):
            x=self.owned_controller(); x.playlist=[{'unique_id':x.state[1],'duration':12}]
            with self.assertRaises(d.MovieUnavailable): self.prepare(x)
            self.assertEqual(x.writes,[])

    def test_cleanup_missing_backup_blocked(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)):
            x=self.owned_controller()
            (Path(tmp)/'movie-archive'/(x.state[1]+'.wrgb')).unlink()
            with self.assertRaises(d.MovieUnavailable): self.prepare(x)
            self.assertEqual(x.writes,[])

    def test_cleanup_corrupt_backup_blocked(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)):
            x=self.owned_controller()
            (Path(tmp)/'movie-archive'/(x.state[1]+'.wrgb')).write_bytes(b'bad')
            with self.assertRaises(d.MovieUnavailable): self.prepare(x)
            self.assertEqual(x.writes,[])

    def test_cleanup_disabled(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)):
            x=self.owned_controller()
            self.assertEqual(self.prepare(x,'off'),x.state)
            self.assertEqual(x.writes,[])

    def test_cleanup_enough_space_no_writes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)):
            x=self.owned_controller(); x.free=10
            self.assertEqual(self.prepare(x),x.state)
            self.assertEqual(x.writes,[])

    def test_cleanup_inventory_race_blocked(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)):
            x=self.owned_controller()
            original=x.req
            def race(path,method='GET',data=None,headers=None):
                out=original(path,method,data,headers)
                if path=='led/mode' and method=='POST':
                    x.entries.append(dict(x.entries[0],unique_id=str(d.uuid.uuid4()),id=1))
                return out
            with patch.object(x,'req',side_effect=race):
                with self.assertRaises(d.MovieUnavailable): self.prepare(x)
            self.assertFalse(any(w[1]=='DELETE' for w in x.writes))


class MovieDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.scene=d.rt_scene()
        self.scene['brightness']=.08
        self.frames=[bytes([0,20,0,0,0,0,20,0]),bytes([20,0,0,0,0,0,0,20])]
        self.now=datetime.now(timezone.utc)
        self.expected=['movie','previous','enabled',36]
        self.ledger={'host':'192.168.1.2','owned':{}}

    def test_creation_400_only_when_unchanged(self):
        x=MovieTests.MovieController()
        original=x.req
        def reject(path,method='GET',data=None,headers=None):
            if path=='movies/new':
                x.writes.append((path,method,data))
                raise d.HTTPError('http://test.invalid',400,'Rejected',None,None)
            return original(path,method,data,headers)
        with patch.object(x,'req',side_effect=reject):
            with self.assertRaises(d.MovieTestRejected):
                d.movie_apply(x,self.scene,self.frames,2,self.expected,self.ledger,self.now,fps=10,diagnostic=True)
        self.assertEqual([w[0] for w in x.writes],['movies/new'])

    def test_changed_inventory_after_400_stops(self):
        x=MovieTests.MovieController()
        original=x.req
        def reject(path,method='GET',data=None,headers=None):
            if path=='movies/new':
                x.free-=1
                raise d.HTTPError('http://test.invalid',400,'Rejected',None,None)
            return original(path,method,data,headers)
        with patch.object(x,'req',side_effect=reject):
            with self.assertRaisesRegex(RuntimeError,'inventory changed'):
                d.movie_apply(x,self.scene,self.frames,2,self.expected,self.ledger,self.now,fps=10,diagnostic=True)

    def test_four_fps_constant_frames(self):
        x=MovieTests.MovieController()
        x.host='192.168.1.2'
        x.ensure=lambda: None
        original=x.req
        def req(path,method='GET',data=None,headers=None):
            if path=='fw/version': return {'version':'2.8.0'}
            if path=='led/layout/full': return {}
            return original(path,method,data,headers)
        source=self.frames*75
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)), patch.object(x,'req',side_effect=req), patch.object(d,'mapped_points'), patch.object(d,'checked_frames',return_value=source), patch.object(d,'movie_apply',return_value=(self.expected,.08)) as apply, patch.object(d.STOP,'wait',return_value=False):
            d.movie_test(x,{'number_of_led':2,'led_profile':'RGBW','fw_family':'AB'})
        self.assertEqual([c.kwargs['fps'] for c in apply.call_args_list],[10,15,20,25])
        self.assertTrue(all(len(c.args[2])==40 for c in apply.call_args_list))
        self.assertTrue(all(c.args[2]==apply.call_args_list[0].args[2] for c in apply.call_args_list))
        self.assertTrue(all(c.kwargs['diagnostic'] for c in apply.call_args_list))

    def test_diagnostic_capacity_does_not_delete(self):
        x=MovieTests.MovieController(free=1)
        x.host='192.168.1.2'; x.ensure=lambda: None
        original=x.req
        def req(path,method='GET',data=None,headers=None):
            if path=='fw/version': return {'version':'2.8.0'}
            if path=='led/layout/full': return {}
            return original(path,method,data,headers)
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)), patch.object(x,'req',side_effect=req), patch.object(d,'mapped_points'), patch.object(d,'checked_frames',return_value=self.frames*75):
            d.movie_test(x,{'number_of_led':2,'led_profile':'RGBW'})
        self.assertEqual(x.writes,[])

    def test_diagnostic_off_no_writes(self):
        x=MovieTests.MovieController()
        x.ensure=lambda: None; x.state=['off']
        with self.assertRaisesRegex(RuntimeError,'already lit'):
            d.movie_test(x,{'number_of_led':2,'led_profile':'RGBW'})
        self.assertEqual(x.writes,[])


class ColorMovieDiagnosticTests(unittest.TestCase):
    class Controller:
        host='192.168.1.2'
        movie_path='movies/current'
        original='6da7e760-5c53-47a8-af8c-801a2374f22b'
        def __init__(self,free=771,reject=False,ambiguous=False):
            self.free=free; self.reject=reject; self.ambiguous=ambiguous
            self.mode='movie'; self.selected=self.original
            self.rows=[dict(unique_id=self.original,id=0,descriptor_type='rgbw_raw',leds_per_frame=2,frames_number=75,fps=15)]
            self.writes=[]
        def ensure(self): pass
        def fingerprint(self):
            if self.mode=='off': return ['off']
            return [self.mode,self.selected if self.mode=='movie' else {'red':10,'green':20,'blue':30},'enabled',36]
        def guarded(self,expected):
            if self.fingerprint()!=expected or self.mode=='off': raise RuntimeError('Manual override')
        def current_movie(self): return self.selected
        def req(self,path,method='GET',data=None,headers=None):
            if method=='GET':
                if path=='fw/version': return {'version':'2.11.0'}
                if path=='led/layout/full': return {}
                if path=='led/color': return {'red':10,'green':20,'blue':30,'code':1000}
                if path=='movies': return {'movies':[r.copy() for r in self.rows],'available_frames':self.free,'max_capacity':1691}
                raise AssertionError(path)
            self.writes.append((path,method,data))
            if path=='led/mode':
                self.mode=data['mode']; return {}
            if path=='movies/new':
                if self.mode!='color': raise AssertionError('creation must be outside MOVIE')
                if self.reject:
                    if self.ambiguous: self.free-=1
                    raise d.HTTPError('http://test.invalid',400,'Rejected',None,None)
                self.pending=dict(data,id=1); return {}
            if path=='movies/full':
                self.rows.append(self.pending); self.free-=self.pending['frames_number']; return {'frames_number':len(data)//8}
            if path=='movies/current':
                self.selected=next(r['unique_id'] for r in self.rows if r['id']==data['id']); return {}
            raise AssertionError(path)

    def perform(self,x):
        # 150 nonidentical frames; downsample to 75.
        source=[bytes([0,5+i%13,0,0,0,0,20,0]) for i in range(150)]
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)), patch.object(d,'mapped_points'), patch.object(d,'checked_frames',return_value=source):
            d.movie_test_color(x,{'number_of_led':2,'led_profile':'RGBW','fw_family':'AB'})

    def test_color_test_upload_and_select(self):
        x=self.Controller()
        self.perform(x)
        self.assertEqual([(w[0],w[1]) for w in x.writes],[('led/mode','POST'),('movies/new','POST'),('movies/full','POST'),('movies/current','POST'),('led/mode','POST')])
        self.assertEqual(x.writes[0][2],{'mode':'color'})
        self.assertEqual(x.writes[1][2]['frames_number'],75)
        self.assertEqual(x.writes[1][2]['fps'],15)
        self.assertEqual(len(x.writes[2][2]),75*8)
        self.assertEqual(x.mode,'movie')
        self.assertNotEqual(x.selected,x.original)

    def test_color_test_rejected_restores_original(self):
        x=self.Controller(reject=True)
        self.perform(x)
        self.assertEqual([w[0] for w in x.writes],['led/mode','movies/new','led/mode'])
        self.assertEqual(x.mode,'movie')
        self.assertEqual(x.selected,x.original)

    def test_color_test_ambiguous_stops(self):
        x=self.Controller(reject=True,ambiguous=True)
        with self.assertRaisesRegex(RuntimeError,'inventory changed'): self.perform(x)
        self.assertEqual([w[0] for w in x.writes],['led/mode','movies/new'])
        self.assertEqual(x.mode,'color')

    def test_color_test_capacity_no_writes(self):
        x=self.Controller(free=74)
        self.perform(x)
        self.assertEqual(x.writes,[])

    def test_color_test_off_no_writes(self):
        x=self.Controller(); x.mode='off'
        with self.assertRaisesRegex(RuntimeError,'already lit'): self.perform(x)
        self.assertEqual(x.writes,[])

    def test_native_optional_hints(self):
        scene=d.rt_scene()
        hinted={**scene,'projection':'xy','flip_y':True,'white_channel':True}
        self.assertEqual(d.validate(hinted),hinted)
        self.assertEqual(d.render(scene,LAYOUT,600),d.render(hinted,LAYOUT,600))
        for bad in ({'projection':'unknown'},{'flip_y':1},{'white_channel':'true'},{'unexpected':True}):
            with self.assertRaises(ValueError): d.validate({**scene,**bad})
        invalid={**hinted}; del invalid['palette']
        with self.assertRaises(ValueError): d.validate(invalid)


class UUIDMovieDiagnosticTests(unittest.TestCase):
    class Controller(ColorMovieDiagnosticTests.Controller):
        def __init__(self,accept=None,ambiguous=False,free=771):
            super().__init__(free=free)
            self.accept=accept; self.ambiguous=ambiguous
        def req(self,path,method='GET',data=None,headers=None):
            if path=='movies/new' and method=='POST':
                wire=data['unique_id']
                assert d.uuid.UUID(wire).version==4
                case='upper' if wire==wire.upper() else 'lower'
                self.reject=case!=self.accept
            result=super().req(path,method,data,headers)
            if path=='movies/current' and method=='POST':
                self.selected=d.uid(self.selected)
            return result
    def perform(self,x):
        source=[bytes([0,5+i%13,0,0,0,0,20,0]) for i in range(150)]
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)), patch.object(d,'mapped_points'), patch.object(d,'checked_frames',return_value=source):
            d.movie_test_color(x,{'number_of_led':2,'led_profile':'RGBW','fw_family':'AB'},uuid_test=True)
            return d.movie_ledger(x.host)
    def test_lower_success_stops(self):
        x=self.Controller(accept='lower')
        ledger=self.perform(x)
        creates=[w[2] for w in x.writes if w[0]=='movies/new']
        self.assertEqual(len(creates),1)
        self.assertEqual(creates[0]['unique_id'],creates[0]['unique_id'].lower())
        self.assertIn(x.selected,ledger['owned'])
        self.assertEqual(x.mode,'movie')
    def test_upper_after_clean_lower_rejection(self):
        x=self.Controller(accept='upper')
        ledger=self.perform(x)
        creates=[w[2] for w in x.writes if w[0]=='movies/new']
        self.assertEqual(len(creates),2)
        self.assertEqual(creates[1]['unique_id'],creates[1]['unique_id'].upper())
        self.assertNotEqual(d.uid(creates[0]['unique_id']),d.uid(creates[1]['unique_id']))
        self.assertEqual({k:v for k,v in creates[0].items() if k!='unique_id'},{k:v for k,v in creates[1].items() if k!='unique_id'})
        self.assertEqual(sum(w[0]=='movies/full' for w in x.writes),1)
        self.assertIn(x.selected,ledger['owned'])
    def test_both_rejected_restores_original(self):
        x=self.Controller()
        self.perform(x)
        self.assertEqual([w[0] for w in x.writes],['led/mode','movies/new','movies/new','led/mode'])
        self.assertEqual(x.selected,x.original)
        self.assertEqual(x.mode,'movie')
    def test_ambiguous_first_attempt_stops(self):
        x=self.Controller(ambiguous=True)
        with self.assertRaisesRegex(RuntimeError,'inventory changed'): self.perform(x)
        self.assertEqual([w[0] for w in x.writes],['led/mode','movies/new'])
    def test_capacity_no_writes(self):
        x=self.Controller(free=74)
        self.perform(x)
        self.assertEqual(x.writes,[])
    def test_non_v4_override_rejected(self):
        x=MovieTests.MovieController()
        scene=d.rt_scene()
        frames=[bytes([0,20,0,0,0,0,20,0]),bytes([20,0,0,0,0,0,0,20])]
        with self.assertRaises(ValueError):
            d.movie_apply(x,scene,frames,2,x.state[:],{'owned':{}},datetime.now(timezone.utc),diagnostic=True,wire_uuid=str(d.uuid.uuid5(d.uuid.NAMESPACE_URL,'test')))
        self.assertEqual(x.writes,[])


class OffMovieDiagnosticTests(unittest.TestCase):
    class Controller(ColorMovieDiagnosticTests.Controller):
        token='test-token'
        base='http://192.168.1.2/xled/v1/'
        def __init__(self,accept=None,ambiguous=False,free=771):
            super().__init__(free=free)
            self.accept=accept; self.ambiguous=ambiguous; self.attempts=0
        def req(self,path,method='GET',data=None,headers=None):
            if method=='GET':
                if path=='led/mode': return {'mode':self.mode}
                if path=='led/out/brightness': return {'mode':'enabled','value':36}
                if path=='playlist': return {'entries':[{'unique_id':self.original,'duration':5}]}
                if path=='led/config': return {'strings':[{'len':2}]}
            if path=='movies/new' and method=='POST':
                assert self.mode=='off'
                self.writes.append((path,method,data))
                self.attempts+=1
                if self.accept!=self.attempts:
                    if self.ambiguous: self.free-=1
                    raise d.HTTPError('http://test.invalid',400,'Rejected',None,None)
                self.pending=dict(data,id=1); return {'code':1000,'id':1}
            result=super().req(path,method,data,headers)
            if method=='POST': return {'code':1000,**result}
            return result
    def perform(self,x,**extra):
        source=[bytes([0,5+i%13,0,0,0,0,20,0]) for i in range(150)]
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'DATA',Path(tmp)), patch.object(d,'mapped_points'), patch.object(d,'checked_frames',return_value=source):
            d.movie_test_off(x,{'number_of_led':2,'led_profile':'RGBW','fw_family':'AB',**extra})
            return d.movie_ledger(x.host)
    def test_off_success(self):
        x=self.Controller(accept=1)
        ledger=self.perform(x)
        self.assertEqual([w[0] for w in x.writes],['led/mode','movies/new','movies/full','movies/current','led/mode'])
        self.assertEqual(x.writes[0][2],{'mode':'off'})
        self.assertEqual(x.writes[1][2]['name'],'AI Color Test 15')
        self.assertIn(x.selected,ledger['owned'])
        self.assertEqual(x.mode,'movie')
        self.assertEqual(len(x.rows),2)
    def test_short_name_success(self):
        x=self.Controller(accept=2)
        self.perform(x)
        self.assertEqual([w[2]['name'] for w in x.writes if w[0]=='movies/new'],['AI Color Test 15','AI'])
        self.assertEqual(x.mode,'movie')
    def test_two_rejections_restore(self):
        x=self.Controller()
        self.perform(x)
        self.assertEqual([w[0] for w in x.writes],['led/mode','movies/new','movies/new','led/mode'])
        self.assertEqual(x.selected,x.original)
        self.assertEqual(x.mode,'movie')
        self.assertEqual(len(x.rows),1)
    def test_ambiguous_stops_without_power_on(self):
        x=self.Controller(ambiguous=True)
        with self.assertRaisesRegex(RuntimeError,'inventory changed'): self.perform(x)
        self.assertEqual([w[0] for w in x.writes],['led/mode','movies/new'])
        self.assertEqual(x.mode,'off')
    def test_capacity_and_slots_checked_before_off(self):
        for x,extra in ((self.Controller(free=75),{}),(self.Controller(),{'max_movies':1})):
            self.perform(x,**extra)
            self.assertEqual(x.writes,[])
    def test_initial_off_no_writes(self):
        x=self.Controller(); x.mode='off'
        with self.assertRaisesRegex(RuntimeError,'already lit'): self.perform(x)
        self.assertEqual(x.writes,[])

class ProductionMovieTests(unittest.TestCase):
    class Controller(OffMovieDiagnosticTests.Controller):
        def __init__(self,accept=1,free=771,ambiguous=False):
            super().__init__(accept=accept,free=free,ambiguous=ambiguous)
            self.playlist=[]
        def fingerprint(self):
            if self.mode=='rt': return ['rt',None,'enabled',36]
            return super().fingerprint()
        def req(self,path,method='GET',data=None,headers=None):
            if path=='playlist' and method=='GET': return {'entries':self.playlist[:]}
            if path=='movies' and method=='DELETE':
                assert self.mode=='off'
                self.writes.append((path,method,data))
                self.rows=[]; self.free=1691
                return {'code':1000}
            if path=='movies' and method=='GET':
                result=super().req(path,method,data,headers)
                result['max_capacity']=1691
                return result
            return super().req(path,method,data,headers)

    def setUp(self):
        self.info={'number_of_led':2,'led_profile':'RGBW','fw_family':'AB','max_movies':55}
        self.scene=d.rt_scene()
        self.frames=[bytes([0,5+i%13,0,0,0,0,20,0]) for i in range(150)]
        self.now=datetime.now(timezone.utc)
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher=patch.object(d,'DATA',Path(self.tmp.name))
        patcher.start(); self.addCleanup(patcher.stop)
        self.ledger=d.movie_ledger('192.168.1.2')

    def apply(self,x,cleanup='off'):
        return d.production_movie(x,self.info,self.scene,self.frames,x.fingerprint(),self.ledger,self.now,cleanup)

    def test_automatic_upload_from_movie(self):
        x=self.Controller()
        target,gain=self.apply(x)
        self.assertEqual([w[0] for w in x.writes],['led/mode','movies/new','movies/full','movies/current','led/mode'])
        payload=x.writes[1][2]
        self.assertEqual(payload['name'],'AI')
        self.assertEqual(payload['frames_number'],90)
        self.assertEqual(payload['fps'],15)
        self.assertEqual(d.uuid.UUID(payload['unique_id']).version,4)
        self.assertEqual(target[0],'movie')
        self.assertEqual(len(x.rows),2)
        self.assertEqual(len(x.writes[2][2]),90*8)
        self.assertEqual(self.ledger,d.movie_ledger(x.host))
        self.assertIn(x.selected,self.ledger['owned'])
        self.assertTrue((Path(self.tmp.name)/'movie-archive'/(x.selected+'.wrgb')).exists())
        self.apply(x)
        self.assertEqual(len(x.writes),5)

    def test_automatic_rt_start(self):
        x=self.Controller(); x.mode='rt'
        self.apply(x)
        self.assertEqual(x.mode,'movie')
        self.assertEqual(x.writes[0][2],{'mode':'off'})

    def test_clean_rejection_restores_movie(self):
        x=self.Controller(accept=None)
        with self.assertRaisesRegex(d.MovieUnavailable,'restored'): self.apply(x)
        self.assertEqual([w[0] for w in x.writes],['led/mode','movies/new','led/mode'])
        self.assertEqual(x.selected,x.original)
        self.assertEqual(x.mode,'movie')

    def test_ambiguous_rejection_leaves_off(self):
        x=self.Controller(accept=None,ambiguous=True)
        with self.assertRaisesRegex(RuntimeError,'inventory changed'): self.apply(x)
        self.assertEqual([w[0] for w in x.writes],['led/mode','movies/new'])
        self.assertEqual(x.mode,'off')

    def test_initial_off_no_writes(self):
        x=self.Controller(); x.mode='off'
        with self.assertRaises(d.MovieUnavailable): self.apply(x)
        self.assertEqual(x.writes,[])

    def test_capacity_foreign_preserved(self):
        for cleanup in ('off','ai_only'):
            x=self.Controller(free=90)
            with self.assertRaises(d.MovieUnavailable): self.apply(x,cleanup)
            self.assertEqual(x.writes,[])

    def test_all_owned_cleanup_only_with_archive(self):
        x=self.Controller(free=90)
        raw=bytes(75*8)
        digest=d.hashlib.sha256(raw).hexdigest()
        d.archive_movie(x.original,raw,digest)
        d.record_movie(self.ledger,x.original,digest)
        target,_=self.apply(x,'ai_only')
        self.assertEqual([w[1] for w in x.writes].count('DELETE'),1)
        self.assertEqual(len(x.rows),1)
        self.assertEqual(target[0],'movie')

    def test_playlist_protects_all_owned(self):
        x=self.Controller(free=90)
        raw=bytes(75*8); digest=d.hashlib.sha256(raw).hexdigest()
        d.archive_movie(x.original,raw,digest); d.record_movie(self.ledger,x.original,digest)
        x.playlist=[{'unique_id':x.original,'duration':5}]
        with self.assertRaises(d.MovieUnavailable): self.apply(x,'ai_only')
        self.assertEqual(x.writes,[])

    def test_exact_brightness_caps(self):
        scene={**self.scene,'brightness':1.0}
        # December Warsaw: UTC+1.
        for hour,minute,cap in ((20,56,1.0),(20,57,1.0),(21,57,1.0),(21,59,1.0),(22,0,.08),(4,59,.08),(5,0,1.0)):
            self.assertEqual(d.production_gain(scene,datetime(2026,12,11,hour,minute,tzinfo=timezone.utc)),cap)



class RGBTests(unittest.TestCase):
    def test_profile(self):
        for profile,width in [('RGB',3),('RGBW',4)]:
            self.assertEqual(d.controller_channels({'led_profile':profile,'bytes_per_led':width}),width)
            self.assertEqual(d.controller_channels({'led_profile':profile}),width)
        for info in ({'led_profile':'W'}, {'led_profile':'RGB','bytes_per_led':4}, {'led_profile':'RGBW','bytes_per_led':3}):
            with self.assertRaises(RuntimeError): d.controller_channels(info)

    def test_rgb_packets(self):
        for n in (1,105,300,301,600,1200):
            frame=bytes([10,20,30])*n
            packets=d.rt_packets(FakeController.token,frame,3)
            self.assertEqual(b''.join(p[12:] for p in packets),frame)
            self.assertEqual([p[11] for p in packets],list(range(len(packets))))
            self.assertTrue(all(len(p[12:])<=900 and len(p[12:])%3==0 for p in packets))
        with self.assertRaises(ValueError): d.rt_packets(FakeController.token,b'1234',3)

    def test_white_conversion(self):
        self.assertEqual(d.pixel_bytes(0,0,0,255,channels=3),b'\xff\xff\xff')
        self.assertEqual(d.pixel_bytes(255,0,0,255,.5,3),bytes([128,64,64]))
        self.assertEqual(d.pixel_bytes(1,2,3,4,channels=4),bytes([4,1,2,3]))
        scene=d.rt_scene(); scene.update(palette=[[0,0,0,255]]*2,brightness=.5,pattern='wave')
        self.assertEqual(d.rt_frames(scene,LAYOUT,600,channels=3)[0],bytes([128,128,128])*600)

    def test_rgb_media_white_flag_and_variation(self):
        b=io.BytesIO()
        img=Image.new('RGB',(2,2)); img.putdata([(255,255,255),(255,0,0),(0,255,0),(0,0,255)])
        img.save(b,format='PNG')
        scene={**d.local_recovery_scene(),'media_b64':base64.b64encode(b.getvalue()).decode()}
        a=d.checked_frames(scene,LAYOUT,600,channels=3)
        b=d.checked_frames({**scene,'white_channel':False},LAYOUT,600,channels=3)
        self.assertEqual(a,b)
        self.assertEqual(len(a[0]),1800)
        self.assertTrue(d.spatially_varied(a,3))
        self.assertFalse(d.spatially_varied([b'\x11\x22\x33'*600],3))
        for mode in ('rt_channels','rt_index','rt_spatial'):
            frames=d.diagnostic_frames(mode,LAYOUT,600,3)
            self.assertTrue(all(len(f)==1800 for f in frames))
        self.assertEqual(d.diagnostic_frames('rt_channels',{},1,3)[-1],bytes([20,20,20]))

    def test_rgb_stream_wire(self):
        class RGBSocket(Socket):
            def sendto(self,p,addr):
                self.sent+=1; self.chunks.append(p[12:])
                if len(self.chunks)==2:
                    self.frames.add(b''.join(self.chunks)); self.chunks=[]
        c=Clock(1); sock=RGBSocket(); x=FakeController()
        with patch.object(d,'STOP',c),patch.object(d.time,'monotonic',c.monotonic),patch.object(d.socket,'socket',return_value=sock):
            d.stream_rt(x,{'number_of_led':600,'led_profile':'RGB','bytes_per_led':3},120,test=True,diagnostic='rt_channels')
        self.assertEqual(sock.frames,{bytes([20,0,0])*600})

    def test_rgb_legacy_movie_refused_before_login(self):
        with tempfile.TemporaryDirectory() as t, patch.object(d,'DATA',Path(t)), patch.object(d,'Xled') as factory:
            (Path(t)/'options.json').write_text('{"twinkly_ip":"192.168.1.2","mode":"hybrid_auto","poll_seconds":120}')
            x=factory.return_value; x.info.return_value={'number_of_led':600,'led_profile':'RGB','bytes_per_led':3}
            with self.assertRaisesRegex(RuntimeError,'RT modes only'): d.run()
            x.ensure.assert_not_called(); x.req.assert_not_called()

    def test_rgb_feed_and_cache(self):
        scene=d.local_recovery_scene()
        with tempfile.TemporaryDirectory() as t, patch.object(d,'DATA',Path(t)), patch.object(d,'fetch_scene',return_value=scene):
            s,frames=d.prepare_candidate(None,LAYOUT,600,3)
            d.cache_scene(s)
            self.assertEqual(d.cached_candidate(LAYOUT,600,3),(s,frames))
            self.assertTrue(all(len(f)==1800 for f in frames))

if __name__=='__main__': unittest.main()
