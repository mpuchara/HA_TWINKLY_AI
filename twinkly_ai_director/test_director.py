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
        for h,cap in [(5,.10),(6,1.0),(15,1.0),(16,1.0),(20,1.0),(21,.23),(22,.10)]: self.assertEqual(d.brightness_cap(datetime(2026,12,7,h,0,tzinfo=timezone.utc)),cap)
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

if __name__=='__main__': unittest.main()
