import asyncio
import glob
import io
import json
import os
import re
import ssl
import struct
import sys
import urllib.request
import zlib

import decky

# Third-party libs (bleak, Pillow) are vendored into py_modules, see scripts/vendor_deps.sh
PY_MODULES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "py_modules")
sys.path.insert(0, PY_MODULES)

# Decky Loader's bundled Python has no xml.etree, which dbus_fast (used by bleak) imports
import xml

xml.__path__.append(os.path.join(PY_MODULES, "stdlib_xml"))

# iDotMatrix BLE protocol (reverse-engineered, see https://github.com/8none1/idotmatrix
# and https://github.com/derkalle4/python3-idotmatrix-library)
NAME_PREFIX = "IDM-"
UUID_WRITE = "0000fa02-0000-1000-8000-00805f9b34fb"

DEFAULT_SETTINGS = {
    "address": "",
    "name": "",
    "auto_connect": True,
    "brightness": 50,
    # idle ("default") look: clock | color | text | off | none
    "default": {
        "mode": "clock",
        "clock_style": 0,
        "clock_date": True,
        "clock_24h": True,
        "color": [255, 255, 255],
        "text": "Steam Deck",
        "text_mode": 1,
        "speed": 95,
    },
    # look when a game starts
    "game": {
        "enabled": True,
        "mode": "name",  # name | logo | icon | none
        "text_mode": 1,  # 0 replace, 1 marquee, 5 blink, 6 fade ...
        "speed": 95,
        "color": [0, 255, 255],
        "revert_on_exit": True,
        "duration": 0,  # seconds before going back to default, 0 = forever
    },
    "panel_size": 32,
}

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
]


class Plugin:
    client = None
    game_timer = None
    lock: asyncio.Lock
    settings: dict

    # ---------- lifecycle ----------
    async def _main(self):
        self.lock = asyncio.Lock()
        self.client = None
        self.settings = self._load_settings()
        decky.logger.info("iDotMatrix plugin started")
        if self.settings["auto_connect"] and self.settings["address"]:
            asyncio.get_event_loop().create_task(self._safe_connect())

    async def _unload(self):
        self._cancel_game_timer()
        await self.disconnect()

    async def _uninstall(self):
        pass

    # ---------- settings ----------
    def _settings_path(self):
        return os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")

    def _load_settings(self):
        s = json.loads(json.dumps(DEFAULT_SETTINGS))
        try:
            with open(self._settings_path(), "r") as f:
                saved = json.load(f)
            for k, v in saved.items():
                if isinstance(v, dict) and isinstance(s.get(k), dict):
                    s[k].update(v)
                else:
                    s[k] = v
        except FileNotFoundError:
            pass
        except Exception as e:
            decky.logger.error(f"settings load failed: {e}")
        return s

    async def get_settings(self) -> dict:
        return self.settings

    async def save_settings(self, settings: dict) -> dict:
        self.settings = settings
        os.makedirs(decky.DECKY_PLUGIN_SETTINGS_DIR, exist_ok=True)
        with open(self._settings_path(), "w") as f:
            json.dump(settings, f, indent=2)
        return settings

    # ---------- connection ----------
    async def scan(self, timeout: float = 8.0) -> list:
        from bleak import BleakScanner

        found = await BleakScanner.discover(timeout=timeout, return_adv=True)
        out = []
        for addr, (dev, adv) in found.items():
            name = adv.local_name or dev.name or ""
            if name.startswith(NAME_PREFIX):
                out.append({"address": addr, "name": name, "rssi": adv.rssi})
        return out

    async def _safe_connect(self):
        try:
            await self.connect()
        except Exception as e:
            decky.logger.error(f"auto connect failed: {e}")

    async def connect(self, address: str = "", name: str = "") -> bool:
        from bleak import BleakClient

        if address:
            self.settings["address"] = address
            self.settings["name"] = name
            await self.save_settings(self.settings)
        address = self.settings["address"]
        if not address:
            return False
        async with self.lock:
            if self.client and self.client.is_connected:
                return True
            client = BleakClient(address)
            await client.connect()
            self.client = client
        await self.apply_default()
        return True

    async def disconnect(self) -> bool:
        if self.client:
            try:
                await self.client.disconnect()
            except Exception:
                pass
        self.client = None
        return True

    async def status(self) -> dict:
        return {
            "connected": bool(self.client and self.client.is_connected),
            "address": self.settings["address"],
            "name": self.settings["name"],
        }

    async def _send(self, data: bytes, response: bool = False):
        if not (self.client and self.client.is_connected):
            await self.connect()
        if not (self.client and self.client.is_connected):
            raise RuntimeError("not connected")
        async with self.lock:
            char = self.client.services.get_characteristic(UUID_WRITE)
            size = max(20, getattr(char, "max_write_without_response_size", 20))
            for i in range(0, len(data), size):
                await self.client.write_gatt_char(UUID_WRITE, data[i : i + size], response=response)
            await asyncio.sleep(0.01)

    # ---------- basic commands ----------
    async def screen(self, on: bool) -> bool:
        await self._send(bytes([5, 0, 7, 1, 1 if on else 0]), response=True)
        return True

    async def set_brightness(self, percent: int) -> bool:
        percent = max(5, min(100, int(percent)))
        self.settings["brightness"] = percent
        await self.save_settings(self.settings)
        await self._send(bytes([5, 0, 4, 128, percent]), response=True)
        return True

    async def set_clock(self, style: int, date: bool, h24: bool, color) -> bool:
        r, g, b = [int(c) % 256 for c in color]
        mode = (int(style) & 0x0F) | (128 if date else 0) | (64 if h24 else 0)
        # unacknowledged, the display can fall back to the Christmas clock after showing text
        await self._send(bytes([8, 0, 6, 1, mode, r, g, b]), response=True)
        return True

    async def set_color(self, color) -> bool:
        r, g, b = [int(c) % 256 for c in color]
        await self._send(bytes([7, 0, 2, 2, r, g, b]), response=True)
        return True

    # ---------- text ----------
    def _font(self, size):
        from PIL import ImageFont

        for p in FONT_CANDIDATES:
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()

    def _build_text_packet(self, text, text_mode, speed, color):
        from PIL import Image, ImageDraw

        text = text[:60]
        font = self._font(20)
        bitmaps = bytearray()
        for ch in text:
            img = Image.new("1", (16, 32), 0)
            d = ImageDraw.Draw(img)
            bbox = d.textbbox((0, 0), ch, font=font)
            w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
            d.text(((16 - w) // 2 - bbox[0], (32 - h) // 2 - bbox[1]), ch, fill=1, font=font)
            bits = bytearray()
            for y in range(32):
                for half in range(2):
                    byte = 0
                    for x in range(8):
                        if img.getpixel((half * 8 + x, y)):
                            byte |= 1 << x
                    bits.append(byte)
            bitmaps += b"\x05\xff\xff\xff" + bits
        r, g, b = [int(c) % 256 for c in color]
        meta = bytearray(
            [len(text) & 0xFF, len(text) >> 8, 0, 1, int(text_mode), int(speed), 1, r, g, b, 0, 0, 0, 0]
        )
        packet = bytes(meta) + bytes(bitmaps)
        header = bytearray(16)
        header[0:2] = (len(packet) + 16).to_bytes(2, "little")
        header[2] = 3
        header[5:9] = len(packet).to_bytes(4, "little")
        header[9:13] = zlib.crc32(packet).to_bytes(4, "little")
        header[15] = 12
        return bytes(header) + packet

    async def show_text(self, text: str, text_mode: int = 1, speed: int = 95, color=(255, 255, 255)) -> bool:
        await self._send(self._build_text_packet(text, text_mode, speed, color), response=True)
        return True

    # ---------- images ----------
    def _png_payloads(self, png: bytes) -> bytes:
        chunks = [png[i : i + 4096] for i in range(0, len(png), 4096)]
        idk = struct.pack("<h", len(png) + len(chunks))
        plen = struct.pack("<i", len(png))
        out = bytearray()
        for i, c in enumerate(chunks):
            out += idk + bytes([0, 0, 2 if i > 0 else 0]) + plen + c
        return bytes(out)

    async def show_png(self, png: bytes) -> bool:
        await self._send(bytes([5, 0, 4, 1, 1]))  # enter DIY mode
        await self._send(self._payloads_wrap(png))
        return True

    def _payloads_wrap(self, png):
        return self._png_payloads(png)

    def _fit_png(self, raw: bytes) -> bytes:
        from PIL import Image

        size = int(self.settings.get("panel_size", 32))
        img = Image.open(io.BytesIO(raw)).convert("RGBA")
        img.thumbnail((size, size), Image.LANCZOS)
        canvas = Image.new("RGB", (size, size), (0, 0, 0))
        canvas.paste(img, ((size - img.width) // 2, (size - img.height) // 2), img)
        out = io.BytesIO()
        canvas.save(out, format="PNG")
        return out.getvalue()

    def _fetch_logo(self, appid: int):
        # Steam store art; only exists for real Steam apps.
        if appid <= 0 or appid > 0x7FFFFFFF:
            return None
        # Decky's bundled OpenSSL looks in /usr/lib/ssl, which SteamOS doesn't have
        context = ssl.create_default_context(cafile="/etc/ssl/cert.pem")
        for url in (
            f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/capsule_sm_120.jpg",
            f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/header.jpg",
        ):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "decky-idotmatrix"})
                with urllib.request.urlopen(req, timeout=8, context=context) as r:
                    return r.read()
            except Exception as e:
                decky.logger.info(f"logo fetch failed {url}: {e}")
        return None

    # ---------- icons ----------
    def _find_icon(self, appid: int):
        """Path of the icon Steam has on disk for a Steam or non-Steam game, or None."""
        steam = os.path.join(decky.DECKY_USER_HOME, ".local/share/Steam")

        # Steam games: the 32x32 icon is the hash-named jpg in the library cache
        for path in glob.glob(os.path.join(steam, "appcache/librarycache", str(appid), "*.jpg")):
            if re.fullmatch(r"[0-9a-f]{40}\.jpg", os.path.basename(path)):
                return path

        # Non-Steam games: custom artwork, then the icon set on the shortcut
        for ext in ("png", "jpg", "ico"):
            for path in glob.glob(os.path.join(steam, "userdata/*/config/grid", f"{appid}_icon.{ext}")):
                return path
        for vdf in glob.glob(os.path.join(steam, "userdata/*/config/shortcuts.vdf")):
            path = self._shortcut_icon(vdf, appid)
            if path and os.path.isfile(path):
                return path
        return None

    def _shortcut_icon(self, vdf: str, appid: int):
        # shortcuts.vdf is binary: each entry has an int32 "appid" followed by its string fields
        with open(vdf, "rb") as f:
            data = f.read()
        entries = re.split(rb"\x02appid\x00", data, flags=re.IGNORECASE)[1:]
        for entry in entries:
            if int.from_bytes(entry[:4], "little") == appid:
                m = re.search(rb"\x01icon\x00([^\x00]*)\x00", entry, flags=re.IGNORECASE)
                return m.group(1).decode("utf-8", "replace").strip('"') if m else None
        return None

    def _icon_png(self, appid: int):
        try:
            path = self._find_icon(appid)
            if not path:
                return None
            with open(path, "rb") as f:
                return self._fit_png(f.read())
        except Exception as e:
            decky.logger.error(f"icon load failed for {appid}: {e}")
            return None

    # ---------- high level ----------
    async def apply_default(self) -> bool:
        d = self.settings["default"]
        mode = d["mode"]
        await self._send(bytes([5, 0, 4, 128, int(self.settings["brightness"])]), response=True)
        if mode == "off":
            await self.screen(False)
            return True
        await self.screen(True)
        if mode == "clock":
            await self.set_clock(d["clock_style"], d["clock_date"], d["clock_24h"], d["color"])
        elif mode == "color":
            await self.set_color(d["color"])
        elif mode == "text":
            await self.show_text(d["text"], d["text_mode"], d["speed"], d["color"])
        return True

    def _cancel_game_timer(self):
        if self.game_timer:
            self.game_timer.cancel()
        self.game_timer = None

    async def _revert_after(self, seconds: int):
        await asyncio.sleep(seconds)
        try:
            await self.apply_default()
        except Exception as e:
            decky.logger.error(f"game display timer failed: {e}")

    async def game_started(self, appid: int, name: str) -> bool:
        g = self.settings["game"]
        if not g["enabled"] or g["mode"] == "none":
            return False
        self._cancel_game_timer()
        await self._show_game(appid, name)
        seconds = int(g["duration"])
        if seconds > 0:
            self.game_timer = asyncio.get_event_loop().create_task(self._revert_after(seconds))
        return True

    async def _show_game(self, appid: int, name: str):
        g = self.settings["game"]
        await self.screen(True)
        if g["mode"] == "logo":
            loop = asyncio.get_event_loop()
            raw = await loop.run_in_executor(None, self._fetch_logo, int(appid))
            if raw:
                png = await loop.run_in_executor(None, self._fit_png, raw)
                await self.show_png(png)
                return
            decky.logger.info("no logo available, falling back to name")
        elif g["mode"] == "icon":
            loop = asyncio.get_event_loop()
            png = await loop.run_in_executor(None, self._icon_png, int(appid))
            if png:
                await self.show_png(png)
                return
            decky.logger.info("no icon available, falling back to name")
        await self.show_text(name, g["text_mode"], g["speed"], g["color"])

    async def game_stopped(self) -> bool:
        self._cancel_game_timer()
        if self.settings["game"]["enabled"] and self.settings["game"]["revert_on_exit"]:
            await self.apply_default()
        return True
