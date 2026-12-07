"""australiafy: post an emoji in the channel, get it back upside down."""

import io
import json
import logging
import os
import re
import subprocess
import tempfile
import urllib.request

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("australiafy")

CHANNEL = os.environ["SLACK_CHANNEL_ID"]
SUFFIX = "_australian"
EMOJI = re.compile(r":([a-z0-9_+'\-]+):")
EMOJI_DATA = "https://cdn.jsdelivr.net/npm/emoji-datasource@15.1.2/emoji.json"
EMOJI_IMG = "https://cdn.jsdelivr.net/npm/emoji-datasource-apple@15.1.2/img/apple/64/"

app = App(token=os.environ["SLACK_BOT_TOKEN"], request_verification_enabled=False)

# The bot can't add emoji, so uploads go through a user session (xoxc + d cookie).
uploader = WebClient(
    token=os.environ["SLACK_USER_XOXC"],
    base_url=f"https://{os.environ.get('SLACK_WORKSPACE', 'hackclub')}.slack.com/api/",
    headers={"Cookie": f"d={os.environ['SLACK_USER_XOXD']}"},
)

with urllib.request.urlopen(EMOJI_DATA) as r:
    STANDARD = {n: e["image"] for e in json.load(r) for n in e["short_names"]}

custom: dict[str, str] = {}


def refresh_custom():
    custom.clear()
    custom.update(app.client.emoji_list()["emoji"])


def image_url(name: str, depth: int = 0) -> str | None:
    if name not in custom and name not in STANDARD:
        refresh_custom()
    url = custom.get(name)
    if url and url.startswith("alias:") and depth < 3:
        return image_url(url[len("alias:"):], depth + 1)
    if url:
        return url
    if name in STANDARD:
        return EMOJI_IMG + STANDARD[name]
    return None


def flip(data: bytes) -> tuple[bytes, str]:
    """Rotate an emoji 180 degrees. Returns the image and its file extension.

    The format comes from the image itself, not the URL: Slack serves some
    emoji (e.g. animated WebP) under a .png URL. Animated images that aren't
    GIF or WebP come back as GIF: writing several frames to PNG/JPEG makes
    ImageMagick split them into out-0.png, out-1.png, ... instead of out.png.
    """
    with tempfile.TemporaryDirectory() as d:
        src = f"{d}/in"
        open(src, "wb").write(data)
        info = subprocess.run(
            ["magick", "identify", "-format", "%m\\n", src],
            check=True, capture_output=True, text=True,
        ).stdout.split()
        fmt = {"JPEG": "jpg", "PNG": "png", "GIF": "gif", "WEBP": "webp"}.get(info[0], "png")
        if len(info) > 1 and fmt != "webp":
            fmt = "gif"
        dst = f"{d}/out.{fmt}"
        cmd = ["magick", src, "-coalesce", "-rotate", "180", "+repage"]
        if fmt == "gif":
            cmd += ["-layers", "optimize"]
        subprocess.run([*cmd, dst], check=True)
        return open(dst, "rb").read(), fmt


def australiafy(name: str) -> str | None:
    new = name[: 100 - len(SUFFIX)] + SUFFIX
    if new in custom:
        return new
    url = image_url(name)
    if not url:
        return None  # not an emoji, e.g. "12:30:45"
    with urllib.request.urlopen(url) as r:
        flipped, ext = flip(r.read())
    image = io.BytesIO(flipped)
    image.name = f"{new}.{ext}"
    try:
        uploader.api_call("emoji.add", data={"name": new, "mode": "data"}, files={"image": image})
    except SlackApiError as e:
        if e.response.get("error") != "error_name_taken":
            raise
    custom[new] = url
    return new


@app.event("message")
def on_message(event, client):
    if event.get("channel") != CHANNEL or event.get("subtype") or event.get("bot_id"):
        return
    text = event.get("text", "")
    if EMOJI.sub("", text).strip():
        return  # only messages made up of nothing but emoji
    names = [n for n in dict.fromkeys(EMOJI.findall(text)) if not n.startswith("skin-tone-")]
    for name in names:
        try:
            new = australiafy(name)
            if new:
                client.reactions_add(channel=CHANNEL, timestamp=event["ts"], name=new)
        except Exception as e:
            log.exception("failed on %s", name)
            client.chat_postMessage(
                channel=CHANNEL, thread_ts=event["ts"], text=f"couldn't flip `:{name}:`: {e}"
            )


if __name__ == "__main__":
    app.client.conversations_join(channel=CHANNEL)
    refresh_custom()
    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()
