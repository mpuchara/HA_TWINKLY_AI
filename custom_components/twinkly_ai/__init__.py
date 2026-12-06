"""Twinkly AI Director: opt-in, outbound-only scene polling."""
import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from aiohttp import ClientTimeout
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.service import async_register_admin_service
from .renderer import validate
from .xled import Xled

DOMAIN = "twinkly_ai"
FEED = "https://raw.githubusercontent.com/mpuchara/HA_TWINKLY_AI/main/scenes/current.json"
_LOG = logging.getLogger(__name__)

async def async_setup_entry(hass: HomeAssistant, entry):
    client = Xled(async_get_clientsession(hass), entry.data["host"])
    lock = asyncio.Lock()
    enabled = False
    baseline = None
    attempted = set()
    active = True

    def is_on():
        return active and hass.states.is_state(entry.data["light_entity"], "on")

    async def notify(message):
        await hass.services.async_call("persistent_notification", "create",
            {"title":"Twinkly AI Director","message":message,"notification_id":"twinkly_ai_status"}, blocking=True)

    async def test(call):
        nonlocal enabled, baseline
        async with lock:
            enabled = False
            baseline = None
            if not is_on():
                raise HomeAssistantError("Turn the tree on manually first")
            scene = {"id":str(uuid.uuid4()),"name":"AI Golden Snow","pattern":"snow",
                "palette":[[5,15,65,20],[180,115,15,40],[0,0,0,220]],
                "brightness":0.30,"cycles":1,
                "expires_at":(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()}
            try:
                await client.login()
                before = await client.fingerprint()
                if before[0] == "off":
                    raise RuntimeError("Tree is off")
                baseline = await client.upload(hass, validate(scene), before, is_on)
                await notify("Test movie selected and confirmed. AI polling remains disabled.")
            except Exception as exc:
                raise HomeAssistantError("Test failed: "+str(exc)) from exc

    async def enable(call):
        nonlocal enabled
        async with lock:
            if not is_on() or baseline is None:
                raise HomeAssistantError("Run a successful test first with the tree on")
            await client.login()
            if await client.fingerprint() != baseline:
                raise HomeAssistantError("Manual change detected; run a new test first")
            enabled = True
            await notify("AI enabled for this HA session. Public scene feed is read-only and bounded. Turning off or changing the movie can pause AI.")

    async def disable(call):
        nonlocal enabled
        enabled = False
        async with lock:
            enabled = False
        await notify("AI disabled. Current movie is unchanged.")

    async def poll(_now=None):
        nonlocal enabled, baseline
        if not enabled or not active or lock.locked():
            return
        async with lock:
            if not enabled or not is_on():
                enabled = False
                return
            try:
                session = async_get_clientsession(hass)
                async with session.get(FEED, params={"t":int(datetime.now(timezone.utc).timestamp())//60},
                    timeout=ClientTimeout(total=12), allow_redirects=False) as response:
                    response.raise_for_status()
                    raw = bytearray()
                    async for chunk in response.content.iter_chunked(2048):
                        raw.extend(chunk)
                        if len(raw)>8192:
                            raise ValueError("Scene too large")
                data = json.loads(raw)
                if data == {}:
                    return
                scene = validate(data)
                if scene["id"] in attempted:
                    return
                if len(attempted) >= 128:
                    enabled = False
                    await notify("AI paused after 128 attempts; enable again after restart.")
                    return
                attempted.add(scene["id"])
                await client.login()
                if not enabled or not is_on() or await client.fingerprint() != baseline:
                    enabled = False
                    await notify("AI paused: manual override detected.")
                    return
                baseline = await client.upload(hass, scene, baseline, lambda: enabled and is_on())
                await notify("AI movie confirmed: "+scene["name"])
            except (ValueError, json.JSONDecodeError):
                return
            except Exception as exc:
                enabled = False
                _LOG.warning("Twinkly AI paused: %s", exc)
                await notify("AI paused: "+str(exc))

    async def poll_now(call):
        await poll()

    handlers = {"test_animation":test,"enable_ai":enable,"disable_ai":disable,"poll_now":poll_now}
    for name, handler in handlers.items():
        async_register_admin_service(hass, DOMAIN, name, handler, schema=vol.Schema({}))
    cancel = async_track_time_interval(hass, poll, timedelta(minutes=2))

    async def stop():
        nonlocal active, enabled
        active = False
        enabled = False
        cancel()
        async with lock:
            pass
        for name in handlers:
            hass.services.async_remove(DOMAIN,name)

    entry.runtime_data = stop
    return True

async def async_unload_entry(hass, entry):
    await entry.runtime_data()
    return True
