// Effects and video belong to the background page, never the transparent overlay.
const movie = document.createElement('video');
movie.muted = movie.loop = movie.playsInline = true;
movie.hidden = true;
movie.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;object-fit:cover';
wallpaperMotion.append(movie);
const light = document.createElement('div');
const weatherLayer = document.createElement('canvas');
for (const node of [light, weatherLayer]) {
    node.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none';
    if (!isOverlayPage) stageVignette.before(node);
}
let ambience = {}, voiceVolume = 1, drawWeather = null, lastWeather = 0;
function updateLight() {
    const h = new Date().getHours();
    const period = ambience.lighting === '跟随系统'
        ? (h < 5 || h >= 20 ? '夜晚' : h < 8 ? '晨曦' : h < 17 ? '白昼' : '黄昏')
        : ambience.lighting;
    light.style.background = ({
        晨曦: 'linear-gradient(125deg,#ffca8855,transparent 70%)',
        白昼: 'radial-gradient(ellipse at 25% 0%,#fff1cf26,transparent 73%)',
        黄昏: 'linear-gradient(115deg,#ff953c55,#632c4c33)',
        夜晚: 'linear-gradient(#0c183879,#12112988)'
    })[period] || 'transparent';
}
if (!isOverlayPage) setInterval(updateLight, 60000);
function setWeather(kind) {
    drawWeather = null;
    weatherLayer.hidden = !kind || kind === '原景';
    if (weatherLayer.hidden) return;
    const rain = kind === '细雨', dust = kind === '浮尘';
    const ctx = weatherLayer.getContext('2d');
    const particles = Array.from({length: rain ? 135 : 58}, () =>
        [Math.random(), Math.random(), Math.random() + 0.4]);
    let time = 0;
    drawWeather = now => {
        if (now - lastWeather < 65) return;
        time += Math.min(100, now - lastWeather) / 1000;
        lastWeather = now;
        const w = Math.min(innerWidth, 1152), h = Math.round(w * innerHeight / Math.max(innerWidth,1));
        if (weatherLayer.width !== w || weatherLayer.height !== h) {
            weatherLayer.width = w; weatherLayer.height = h;
        }
        ctx.clearRect(0,0,w,h);
        ctx.strokeStyle = 'rgba(221,234,245,.32)';
        ctx.fillStyle = dust ? '#ffe4a1' : '#fff';
        ctx.beginPath();
        for (const [u,v,s] of particles) {
            const y = ((v + time * s * (rain ? 0.92 : dust ? 0.022 : 0.064)) % 1) * (h+36)-18;
            const x = rain ? (u*w - y*0.14 + w)%w : u*w + 17*Math.sin(time*0.44+v*30);
            if (rain) {
                ctx.moveTo(x,y); ctx.lineTo(x-2*s,y+14*s);
            } else {
                ctx.globalAlpha = 0.24 + 0.19 * Math.sin(time+u*51);
                ctx.beginPath(); ctx.arc(x,dust ? h-y : y,s*1.9,0,2*Math.PI); ctx.fill();
            }
        }
        if (rain) ctx.stroke();
    };
}
function movieError() {
    movie.hidden = true;
    if (ambience.video) {
        logRuntimeEvent('背景视频无法播放，使用原壁纸');
        showActionNotice('视频无法播放，请尝试 WebM（VP9）。');
    }
}
movie.onerror = movieError;
movie.onplaying = () => { movie.hidden = false; };
function syncMovie() {
    if (!ambience.video || powerPaused) movie.pause();
    else if (!movie.error && movie.paused)
        movie.play().catch(e => { if (e.name !== 'AbortError') movieError(); });
}
function applyAtmosphere(cfg, hidden) {
    voiceVolume = cfg.voice ?? 1;
    if (isOverlayPage) return;
    const next = hidden ? {} : cfg;
    const previous = ambience;
    ambience = next;
    if (previous.weather !== next.weather) setWeather(next.weather);
    updateLight();
    if (previous.video !== next.video) {
        movie.hidden = true;
        if (next.video) movie.src = next.video;
        else { movie.removeAttribute('src'); movie.load(); }
    }
    syncMovie();
}

let targetFPS = 30;
window.setDeskFPS = fps => {
    targetFPS = fps;
    for (const ticker of [renderer?.ticker, window.PIXI?.Ticker?.shared]) {
        if (!ticker) continue;
        ticker.minFPS = 10;
        ticker.maxFPS = fps;
    }
};

// SpinePlayer queues its next frame even while paused. Take over scheduling
// only after the skeleton has loaded, leaving resize and cleanup intact.
function limitSpine(player) {
    if (!player.drawFrame) return;
    const draw = player.drawFrame.bind(player);
    let last = 0, stopped = false;
    player.resumeFrames = () => {
        if (stopped && !player.disposed) {
            stopped = false;
            requestAnimationFrame(() => player.drawFrame());
        }
    };
    player.drawFrame = (repeat = true) => {
        if (player.disposed) return;
        const now = performance.now();
        if (!repeat) return draw(false);
        if (powerPaused) { stopped = true; return; }
        if (now - last >= 1000 / targetFPS - 1) {
            last = now;
            draw(false);
        }
        if (!player.disposed && !player.stopRequestAnimationFrame)
            requestAnimationFrame(() => player.drawFrame());
    };
}
