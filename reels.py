"""Deterministic suitcase loops. The preview and VP9 encoder share the painter."""
from math import pi, sin, cos
from pathlib import Path
from random import Random
import shutil
import subprocess
from tempfile import TemporaryDirectory

from urllib.request import Request, urlopen
from urllib.parse import urlsplit

from PySide6.QtCore import Qt, QPointF, QRectF, QLineF
from PySide6.QtGui import QImage, QPainter, QColor, QPen, QRadialGradient, QPainterPath
import uttu

SCENES = {
    "0xiangzinei": ("箱中 · 窗边浮尘", "dust"),
    "0xiangzineiyintian": ("箱中 · 窗外细雨", "rain"),
    "0xiangzineihuanghun": ("箱中 · 暮色微光", "dust"),
    "0xiangzineiwanshang": ("箱中 · 雪夜", "snow"),
}
SECONDS, FPS = 12, 24
SIZE_LIMIT = 256 * 1024 * 1024


def source(key, assets, folder):
    # Reuse original full-size art already installed by the scrapbook.
    if key not in SCENES:
        raise ValueError("未知场景")
    file = assets / "backgrounds" / "1_0" / (key + ".webp")
    if not file.is_file():
        file = uttu.download(uttu.ART + "/storybg/story_bg/bg/" + key + ".webp",
                             folder / "art" / (key + ".webp"))
    return Scene(key, file)


class Scene:
    def __init__(self, key, file):
        self.mode = SCENES[key][1]
        self.base = QImage(str(file))
        if self.base.isNull():
            raise ValueError("箱中原图读取失败")
        self.base = self.base.scaled(2304, 960, Qt.AspectRatioMode.IgnoreAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation).convertToFormat(
                                        QImage.Format.Format_RGB32)
        # Coordinates in the 2592 x 1080 original. Leave bookcases, desk,
        # mullions and hanging frames in front of the weather.
        self.panes = QPainterPath()
        for left, right, top, bottom in [(245,465,168,244),(834,1040,177,500),
                (1090,1535,191,539),(1582,1780,200,510),(2160,2560,145,320)]:
            self.panes.addRect(QRectF(left,top,right-left,bottom-top))
        # Clip cutouts to the window rectangles even where exclusions overlap.
        holes = QPainterPath()
        holes.setFillRule(Qt.FillRule.WindingFill)
        for x in (342,374,410,985,1135,1264,1319,1371,1495,1621,1745,2178,2269,2312,2355,2476,2560):
            holes.addRect(QRectF(x-7,140,14,410))
        for y in (253,399):
            holes.addRect(QRectF(760,y-11,1050,22))
        for box in ((835,310,100,166),(1638,320,98,165),(2210,270,125,62),(2390,278,185,55)):
            holes.addRect(QRectF(*box))
        self.panes = self.panes.subtracted(holes)
        rng = Random(1999)
        self.particles = [(rng.uniform(208,2580),rng.random(),rng.random(),rng.random()*2*pi)
                          for _ in range({"dust":155,"rain":1400,"snow":430}[self.mode])]

    def paint(self, painter, rect, phase):
        painter.save()
        painter.translate(rect.topLeft())
        painter.scale(rect.width()/2592, rect.height()/1080)
        painter.drawImage(QRectF(0,0,2592,1080), self.base)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = 2*pi*phase
        if self.mode != "dust":
            painter.setClipPath(self.panes)
            if self.mode == "rain":
                for i, (x,v,d,a) in enumerate(self.particles):
                    y = ((v + phase*(12+int(d*12))) % 1)*620
                    u = x - y*0.105 + 5*sin(t+a)
                    painter.setPen(QPen(QColor(202,229,251,round(35+70*d)),0.65+d))
                    painter.drawLine(QLineF(u,y,u-1.7*d,y+8+17*d))
                    if i % 11 == 0:
                        h = (v+phase) % 1
                        y = h**1.6*610
                        painter.setPen(QPen(QColor(214,239,255,90),2))
                        painter.drawLine(QLineF(x,y,x+sin(a),y+4+d*7))
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                for x,v,d,a in self.particles:
                    y = (v + phase*(1+int(3*d))) % 1*620
                    painter.setBrush(QColor(236,245,255,int(55+120*d)))
                    painter.drawEllipse(QPointF(x+26*sin(t+a)+8*cos(2*t+a),y),1+2*d,1+2*d)
            painter.setClipping(False)
        else:
            for x, y, r in [(1180,325,465),(1540,322,383),(1100,790,188)]:
                glow = QRadialGradient(x+60*sin(t), y, r)
                glow.setColorAt(0,QColor(255,234,168,int(17+13*sin(t+x/150))))
                glow.setColorAt(1,QColor(255,234,168,0))
                painter.fillRect(QRectF(0,0,2592,1080),glow)
        painter.setPen(Qt.PenStyle.NoPen)
        for x,v,d,a in self.particles[:155 if self.mode == "dust" else 35]:
            center = QPointF(x+40*sin(t+a)+9*sin(2*t+a), 180+v*640+66*cos(t+a)+7*sin(3*t+a))
            radius = 0.8+1.85*d
            alpha = int((0.55+0.45*sin(2*t+a))*(55+135*d))
            painter.setBrush(QColor(255,222,146,alpha//6))
            painter.drawEllipse(center,radius*2.6,radius*2.6)
            painter.setBrush(QColor(255,241,197,alpha))
            painter.drawEllipse(center,radius,radius)
        painter.restore()


def encode(scene, path, cancel, progress, video=None):
    encoder = shutil.which("ffmpeg")
    if not encoder:
        raise RuntimeError("请安装 FFmpeg 后生成视频，或选择已有 WebM。")
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        dest = Path(tmp) / "loop.webm"
        cmd = [encoder, "-loglevel","error","-nostdin"]
        if scene:
            cmd += ["-f","rawvideo","-pix_fmt","bgra","-s","2304x960","-r",str(FPS),"-i","pipe:0"]
        else:
            cmd += ["-protocol_whitelist","file","-f","mov","-i",str(video),
                    "-vf","scale='min(2304,iw)':-2,fps=24"]
        cmd += ["-an","-c:v","libvpx-vp9","-pix_fmt","yuv420p","-threads","4","-row-mt","1",
                "-deadline","realtime","-cpu-used","5","-crf","23","-b:v","0",str(dest)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW) as process:
            try:
                if scene:
                    for n in range(SECONDS*FPS):
                        if cancel.is_set():
                            raise InterruptedError("已取消")
                        frame = QImage(scene.base.size(), scene.base.format())
                        with QPainter(frame) as painter:
                            scene.paint(painter,QRectF(frame.rect()),n/(SECONDS*FPS))
                        process.stdin.write(frame.constBits())
                        progress[0] = int(99*(n+1)/(SECONDS*FPS))
                process.stdin.close()
                while process.poll() is None:
                    if cancel.wait(0.15):
                        raise InterruptedError("已取消")
                if process.returncode or not dest.stat().st_size:
                    raise RuntimeError("视频编码失败，请检查 FFmpeg 的 VP9 支持。")
                dest.replace(path)
            finally:
                if process.poll() is None:
                    process.kill()
    return path


def download(url, path, cancel, progress):
    if urlsplit(url).scheme != "https":
        raise ValueError("仅支持 HTTPS 视频直链")
    path.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        file = Path(tmp)/"video"
        with urlopen(Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=20) as response, file.open("wb") as out:
            if urlsplit(response.url).scheme != "https":
                raise ValueError("非 HTTPS 跳转")
            length = int(response.headers.get("Content-Length",0))
            while chunk := response.read(128*1024):
                if cancel.is_set():
                    raise InterruptedError("已取消")
                if max(length, out.tell()+len(chunk)) > SIZE_LIMIT:
                    raise ValueError("视频超过 256 MB")
                if not out.tell():
                    if chunk.startswith(b"\x1aE\xdf\xa3"):
                        path = path.with_suffix(".webm")
                    elif chunk[4:8] == b"ftyp":
                        path = path.with_suffix(".mp4")
                    else:
                        raise ValueError("未收到 MP4 或 WebM，请使用视频文件直链。")
                out.write(chunk)
                if length:
                    progress[0] = int(out.tell()*100/length)
            if not out.tell() or length and out.tell()!=length:
                raise ValueError("下载不完整")
        if path.suffix == ".mp4" and shutil.which("ffmpeg"):
            progress[0] = None
            return encode(None,path.with_suffix(".webm"),cancel,progress,video=file)
        file.replace(path)
    return path
