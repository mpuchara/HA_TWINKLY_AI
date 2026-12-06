"""Bounded declarative scene renderer. RGBW input, WRGB wire output."""
import math
import uuid
from datetime import datetime, timezone

PATTERNS = ("wave", "snow", "spiral", "sparkle", "breathing")
FPS = 8
FRAMES = 48

def validate(data, check_expiry=True):
    if not isinstance(data, dict):
        raise ValueError("scene must be an object")
    if set(data) != {"id", "name", "pattern", "palette", "brightness", "cycles", "expires_at"}:
        raise ValueError("invalid scene keys")
    uuid.UUID(data["id"])
    if not isinstance(data["name"], str) or not 1 <= len(data["name"]) <= 24 or not data["name"].isascii() or not all(c.isalnum() or c in " _-" for c in data["name"]):
        raise ValueError("invalid name")
    if data["pattern"] not in PATTERNS:
        raise ValueError("unknown pattern")
    palette = data["palette"]
    if not isinstance(palette, list) or not 2 <= len(palette) <= 5:
        raise ValueError("palette must have 2-5 colors")
    for color in palette:
        if not isinstance(color, list) or len(color) != 4 or any(type(c) is not int or not 0 <= c <= 255 for c in color):
            raise ValueError("RGBW channels must be integers 0..255")
    b = data["brightness"]
    if type(b) not in (int, float) or not 0.05 <= b <= 0.35:
        raise ValueError("brightness must be 0.05..0.35")
    if type(data["cycles"]) is not int or not 1 <= data["cycles"] <= 2:
        raise ValueError("cycles must be 1 or 2")
    expires = datetime.fromisoformat(data["expires_at"].replace("Z", "+00:00"))
    if expires.tzinfo is None:
        raise ValueError("expiry requires timezone")
    if check_expiry:
        remaining = (expires - datetime.now(timezone.utc)).total_seconds()
        if not 0 < remaining <= 21600:
            raise ValueError("scene expired or expires more than six hours ahead")
    return data

def positions(layout, n):
    raw = layout.get("coordinates", []) if isinstance(layout, dict) else []
    if len(raw) != n:
        return [(0.5, i / max(n-1, 1), 0.5) for i in range(n)]
    try:
        coords = [tuple(float(p.get(k, 0.5)) for k in ("x", "y", "z")) for p in raw]
        if not all(math.isfinite(v) for p in coords for v in p):
            raise ValueError()
        lo = [min(p[j] for p in coords) for j in range(3)]
        hi = [max(p[j] for p in coords) for j in range(3)]
        return [tuple((p[j]-lo[j])/(hi[j]-lo[j]) if hi[j]>lo[j] else 0.5 for j in range(3)) for p in coords]
    except (ValueError, TypeError, AttributeError):
        return [(0.5, i / max(n-1, 1), 0.5) for i in range(n)]

def render(scene, layout, n):
    validate(scene, False)
    if type(n) is not int or not 1 <= n <= 1200:
        raise ValueError("invalid LED count")
    colors = scene["palette"]
    mode = scene["pattern"]
    out = bytearray()
    points = positions(layout, n)
    for f in range(FRAMES):
        t = f / FRAMES
        for i, (x, y, z) in enumerate(points):
            phase = scene["cycles"] * t
            if mode == "wave":
                phase += y
            elif mode == "snow":
                phase += y + 0.22 * math.sin(i * 2.4)
            elif mode == "spiral":
                phase += y + math.atan2(z-0.5, x-0.5)/(2*math.pi)
            elif mode == "sparkle":
                phase += (i * 0.61803398875) % 1
            q = (0.5 + 0.5 * math.sin(2*math.pi*phase))
            p = q * (len(colors)-1)
            k = min(int(p), len(colors)-2)
            v = p-k
            gain = scene["brightness"] * (0.30+0.70*q if mode in ("snow","sparkle","breathing") else 1)
            channels = [round((a+(b-a)*v)*gain) for a,b in zip(colors[k],colors[k+1])]
            r,g,b,w = channels
            out.extend((w,r,g,b))
    return bytes(out)
