"""Cache published lobby recordings and the official website theme."""
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from http.client import HTTPException
import re

SITE = "https://gamethemesongs.com"
HOME = "https://re.bluepoch.com/home/"
CATALOG = {
    "箱中 · Lobby 02": SITE + "/Reverse_-_1999_-_Home_-_Lobby_2.html",
    "箱中 · Lobby 03": SITE + "/Reverse_-_1999_-_Home_-_Lobby_3.html",
    "重返未来 1999 · 国服官网": HOME,
}
LIMIT = 32 * 1024 * 1024


def fetch(url, referrer):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": referrer})
    response = urlopen(request, timeout=18)
    if urlsplit(response.url).scheme != "https":
        response.close()
        raise ValueError("非 HTTPS 音频")
    return response


def is_mp3(path):
    if not path.is_file() or path.stat().st_size < 32768:
        return False
    with path.open("rb") as stream:
        header = stream.read(10)
        if header.startswith(b"ID3"):
            size = 0
            for byte in header[6:10]:
                size = size * 128 + (byte & 127)
            stream.seek(10 + size)
        else:
            stream.seek(0)
        return bool(re.search(rb"\xff[\xfb\xfa\xf3\xf2\xe3\xe2][\x10-\xef]", stream.read(4096)))


def cache_track(page, path):
    if is_mp3(path):
        return
    if page == HOME:
        url = HOME + "mp3/bg/bgm.mp3"
    else:
        with fetch(page, SITE + "/game/Reverse") as response:
            html = response.read(2_000_000).decode("utf8", "replace")
        number = Path(page).stem.rsplit("_", 1)[-1]
        match = re.search(r'<source\s+src=["\'](/uploads/audio/Reverse%20-%201999%20-%20Home%20-%20Lobby%20%23'
                          + re.escape(number) + r'\.mp3)["\']', html, re.I)
        if not match:
            raise ValueError("主页曲目来源已变更")
        url = SITE + match[1]
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with fetch(url, page) as response, NamedTemporaryFile(dir=path.parent, delete=False) as out:
            temp = Path(out.name)
            length = response.headers.get("Content-Length")
            while data := response.read(128 * 1024):
                if out.tell() + len(data) > LIMIT:
                    raise ValueError("音频超出大小限制")
                out.write(data)
            if length and int(length) != out.tell():
                raise ValueError("下载不完整")
        if not is_mp3(temp):
            raise ValueError("无效的 MP3 文件")
        temp.replace(path)
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def sync(directory):
    paths, errors = [], []
    for title, page in CATALOG.items():
        path = directory / (title + ".mp3")
        try:
            cache_track(page, path)
            paths.append(str(path))
        except (OSError, HTTPException, ValueError) as exc:
            errors.append(f"{title} · {exc}")
    return paths, errors
