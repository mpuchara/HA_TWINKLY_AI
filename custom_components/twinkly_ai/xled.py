"""Limited local XLED client; never deletes movies or changes networking."""
import base64
import os
from aiohttp import ClientTimeout
from .renderer import render, FRAMES, FPS

class Xled:
    def __init__(self, session, host):
        self.session = session
        self.base = "http://" + host + "/xled/v1/"
        self.token = None

    async def request(self, path, method="GET", **kwargs):
        headers = kwargs.pop("headers", {})
        if self.token:
            headers["X-Auth-Token"] = self.token
        async with self.session.request(method, self.base+path, headers=headers,
                timeout=ClientTimeout(total=25), allow_redirects=False, **kwargs) as resp:
            resp.raise_for_status()
            body = await resp.json(content_type=None)
        if not isinstance(body, dict) or body.get("code") != 1000:
            raise RuntimeError("XLED rejected " + path)
        return body

    async def info(self):
        return await self.request("gestalt")

    async def login(self):
        self.token = None
        result = await self.request("login", "POST", json={"challenge":base64.b64encode(os.urandom(32)).decode()})
        self.token = result["authentication_token"]
        await self.request("verify", "POST", json={"challenge-response":result["challenge-response"]})

    async def fingerprint(self):
        mode = (await self.request("led/mode"))["mode"]
        if mode == "off":
            return ("off",)
        brightness = await self.request("led/out/brightness")
        current = None
        if mode == "movie":
            current = (await self.request("led/movies/current")).get("unique_id")
        elif mode == "effect":
            current = (await self.request("led/effects/current")).get("effect_id")
        return (mode, current, brightness.get("value"), brightness.get("mode"))

    async def upload(self, hass, scene, expected, is_on):
        info = await self.info()
        n = int(info["number_of_led"])
        if info.get("led_profile") != "RGBW" or not 1 <= n <= 1200:
            raise RuntimeError("Unsupported controller")
        movies = await self.request("movies")
        entries = movies["movies"]
        match = next((m for m in entries if m.get("unique_id") == scene["id"]), None)
        if match is None:
            if len(entries) >= 16 or int(movies["available_frames"]) < FRAMES:
                raise RuntimeError("Movie storage full; no existing movies were deleted")
            try:
                layout = await self.request("led/layout/full")
            except Exception:
                layout = {}
            raw = await hass.async_add_executor_job(render, scene, layout, n)
            if not is_on() or await self.fingerprint() != expected:
                raise RuntimeError("Manual override or lights off")
            await self.request("movies/new","POST",json={"name":scene["name"],"unique_id":scene["id"],"descriptor_type":"rgbw_raw","leds_per_frame":n,"frames_number":FRAMES,"fps":FPS})
            await self.request("movies/full","POST",data=raw,headers={"Content-Type":"application/octet-stream"})
            match = next((m for m in (await self.request("movies"))["movies"] if m.get("unique_id")==scene["id"]), None)
        if match is None:
            raise RuntimeError("New movie not found")
        if not is_on() or await self.fingerprint() != expected:
            raise RuntimeError("Manual override or lights off")
        await self.request("led/movies/current","POST",json={"id":match["id"]})
        if expected[0] != "movie":
            await self.request("led/mode","POST",json={"mode":"movie"})
        state = await self.fingerprint()
        if state[:2] != ("movie",scene["id"]):
            raise RuntimeError("Controller did not confirm selected movie")
        return state
