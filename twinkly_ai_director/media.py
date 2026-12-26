"""Bounded local raster decoder and RGB/RGBW mapper; never executes remote code."""
import base64
import io
import math
import logging
from PIL import Image, ImageSequence
from renderer import FPS

MAX_MEDIA = 192 * 1024
MAX_DIM = 256
MAX_SOURCE_FRAMES = 480
MAX_PLAYBACK_SECONDS = 30
MAX_FRAMES = FPS * MAX_PLAYBACK_SECONDS


def mapped_points(layout, n):
    raw = layout.get('coordinates')
    if not isinstance(raw, list) or len(raw) != n:
        raise ValueError('Incomplete LED map')
    if layout.get('source') == 'linear':
        raise ValueError('Spatial mapping required, linear map refused')
    try:
        if not all(isinstance(p, dict) and all(k in p for k in ('x','y')) and all(math.isfinite(float(p.get(k, 0))) for k in ('x','y','z')) for p in raw):
            raise ValueError('Invalid LED map coordinates')
        if layout.get('source') == '3d' and any('z' not in p for p in raw):
            raise ValueError('Incomplete 3D map')
        points = [tuple(float(p.get(k, 0)) for k in ('x','y','z')) for p in raw]
        lo = [min(p[j] for p in points) for j in range(3)]
        hi = [max(p[j] for p in points) for j in range(3)]
        horizontal = max(hi[0]-lo[0], hi[2]-lo[2]) or 1
        vertical = hi[1]-lo[1] or 1
        points = [(.5+(x-(lo[0]+hi[0])/2)/horizontal, (y-lo[1])/vertical, .5+(z-(lo[2]+hi[2])/2)/horizontal) for x,y,z in points]
        if len(set((x,y) for x,y,z in points)) < 2 or max(y for x,y,z in points) == min(y for x,y,z in points):
            raise ValueError('Degenerate spatial map')
        return points
    except (TypeError, OverflowError, AttributeError) as e:
        raise ValueError('Invalid LED map') from e


def raster_frames(scene, layout, n, channels=4):
    """Project 2D imagery onto a mapped 2D or 3D tree (XY or cylinder).
    GIF timing is sampled at the 25 FPS RT clock; transparency = black.
    Extract white only for WRGB controllers; RGB retains the original color.
    
    """
    if channels not in (3,4): raise ValueError('Unsupported pixel width')
    points = mapped_points(layout, n)
    cylinder = scene['projection'] == 'cylinder'
    if cylinder:
        if max(z for x,y,z in points) == min(z for x,y,z in points):
            raise ValueError('Cylindrical projection requires depth coordinates')
        points = [((math.atan2(z-.5,x-.5)/(2*math.pi)+.5)%1,y,z) for x,y,z in points]
    data = base64.b64decode(scene['media_b64'], validate=True)
    if not 1 <= len(data) <= MAX_MEDIA:
        raise ValueError('Media size limit')
    with Image.open(io.BytesIO(data), formats=['GIF','PNG','WEBP']) as im:
        if not (1 <= im.width <= MAX_DIM and 1 <= im.height <= MAX_DIM):
            raise ValueError('Image dimensions exceed 256 pixels')
        if getattr(im,'n_frames',1) > MAX_SOURCE_FRAMES:
            raise ValueError('Too many source frames')
        w,h=im.size
        coords=[]
        for x,y,z in points:
            if scene['flip_y']: y=1-y
            px = x*w if cylinder else x*(w-1)
            py = y*(h-1)
            ix, iy = math.floor(px), math.floor(py)
            coords.append((ix % w, iy, (ix+1)%w if cylinder else min(ix+1,w-1), min(iy+1,h-1), px-ix, py-iy))
        frames=[]; cumulative=0.0; emitted=0
        source_counts=[]; mapped_counts=[]; output_counts=[]
        for f in ImageSequence.Iterator(im):
            rgba=f.convert('RGBA')
            canvas=Image.new('RGBA',im.size,(0,0,0,255))
            canvas.alpha_composite(rgba)
            rgb=canvas.convert('RGB')
            source_counts.append(len(rgb.getcolors(MAX_DIM*MAX_DIM)))
            pixels=rgb.load()
            output=bytearray(); mapped=set()
            for x0,y0,x1,y1,fx,fy in coords:
                a,b,c,d = (pixels[x0,y0],pixels[x1,y0],pixels[x0,y1],pixels[x1,y1])
                r,g,b = [((u*(1-fx)+v*fx)*(1-fy)+(q*(1-fx)+t*fx)*fy) for u,v,q,t in zip(a,b,c,d)]
                mapped.add((round(r),round(g),round(b)))
                if channels==3:
                    output.extend(round(v*scene['brightness']) for v in (r,g,b))
                else:
                    white=min(r,g,b) if scene['white_channel'] else 0
                    output.extend(round(v*scene['brightness']) for v in (white,r-white,g-white,b-white))
            mapped_counts.append(len(mapped))
            output_counts.append(len(set(bytes(output[i:i+channels]) for i in range(0,len(output),channels))))
            ms=f.info.get('duration',1000/FPS) or 1000/FPS
            cumulative+=max(1,int(ms))/1000*FPS
            if cumulative>MAX_FRAMES+1e-6: raise ValueError('Media exceeds 30 seconds at 25 FPS')
            count=max(0,round(cumulative)-emitted)
            frames.extend([bytes(output)]*count); emitted+=count
        if not frames and output_counts: frames=[bytes(output)]
        if not frames: raise ValueError('Empty animation')
        logging.getLogger('director').info('Raster colors source/mapped/scaled min-max: %s/%s/%s', *[(min(c),max(c)) for c in (source_counts,mapped_counts,output_counts)])
        return frames

