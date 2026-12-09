"""Render a bilingual (English + Tamil) kids learning video.
Usage: python3 make_video.py <lesson> <out_dir>
Needs: ffmpeg, espeak-ng (with Tamil voice), Pillow with raqm, Noto fonts."""
import sys, os, math, subprocess, wave, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from lessons import LESSONS

W, H, FPS, SR = 1920, 1080, 30, 22050
FD = "/usr/share/fonts/truetype/noto/"
EN = lambda s: ImageFont.truetype(FD + "NotoSans-Bold.ttf", s)
TA = lambda s: ImageFont.truetype(FD + "NotoSansTamil-Bold.ttf", s)
EMO = ImageFont.truetype(FD + "NotoColorEmoji.ttf", 109)
CHANNEL = "Kids Learning World"
VOICE_EN = "mb-us1"   # MBROLA US English female (apt: mbrola-us1)
VOICE_TA = "ta+f2"    # espeak-ng Tamil, female variant
SUB = "Tamil & English"

def tts(text, voice, tmp, speed=120):
    p = os.path.join(tmp, f"t{abs(hash((text, voice)))}.wav")
    raw = p + ".raw.wav"
    # Woman's voice: MBROLA US female for English (more natural), espeak-ng female variant for Tamil
    v, pitch, spd = (VOICE_EN, "62", speed) if voice.startswith("en") else (VOICE_TA, "62", speed)
    subprocess.run(["espeak-ng", "-v", v, "-s", str(spd), "-p", pitch, "-w", raw, text], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-af",
        f"aresample={SR},highpass=f=90,equalizer=f=250:t=q:w=1:g=2,equalizer=f=4000:t=q:w=1:g=-2,"
        "aecho=0.8:0.5:30:0.12,loudnorm=I=-18:TP=-2", "-ar", str(SR), "-ac", "1", p], check=True)
    with wave.open(p) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        sr = w.getframerate()
    if sr != SR:
        a = np.interp(np.arange(0, len(a), sr / SR), np.arange(len(a)), a)
    return a

def music(n):
    """Soft, simple procedurally generated music bed (no copyright issues)."""
    t = np.arange(n) / SR
    notes = [261.6, 329.6, 392.0, 523.3, 392.0, 329.6, 293.7, 349.2, 440.0, 349.2, 293.7, 246.9]
    step = 0.3
    out = np.zeros(n, np.float32)
    for i in range(int(n / SR / step) + 1):
        s = int(i * step * SR); e = min(n, s + int(0.9 * SR))
        if s >= n: break
        tt = t[s:e] - t[s]
        f = notes[i % len(notes)]
        out[s:e] += (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt)) * np.exp(-4 * tt)
    return out * 0.05

def emoji_img(ch, size):
    im = Image.new("RGBA", (160, 160)); ImageDraw.Draw(im).text((10, 10), ch, font=EMO, embedded_color=True)
    im = im.crop(im.getbbox())
    r = size / max(im.size)
    return im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)

def numeral_img(n, size):
    f = EN(int(size * 0.9)); txt = str(n)
    im = Image.new("RGBA", (size * 2, size * 2)); d = ImageDraw.Draw(im)
    d.text((size, size), txt, font=f, anchor="mm", fill=(255, 120, 60), stroke_width=14, stroke_fill="white")
    return im.crop(im.getbbox())

def ease_back(x):
    x = min(max(x, 0), 1); c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2

def bg_layer(color, seed=1):
    im = Image.new("RGB", (W, H), color); d = ImageDraw.Draw(im)
    rng = np.random.default_rng(seed)
    for _ in range(26):
        x, y, r = rng.integers(0, W), rng.integers(0, H), rng.integers(20, 90)
        c = tuple(int(min(255, v + 18)) for v in color)
        d.ellipse((x - r, y - r, x + r, y + r), fill=c)
    d.rounded_rectangle((20, 20, 700, 110), 40, fill="white")
    d.text((360, 65), f"{CHANNEL} • {SUB}", font=EN(34), anchor="mm", fill=(90, 60, 160))
    return im

def ctext(d, xy, s, font, fill, stroke=8):
    d.text(xy, s, font=font, anchor="mm", fill=fill, stroke_width=stroke, stroke_fill="white")

def main(key, out):
    L = LESSONS[key]; tmp = tempfile.mkdtemp()
    is_num = key == "numbers"
    gap = np.zeros(int(0.5 * SR), np.float32)
    segs = []  # (kind, data, start_sec, dur_sec, tamil_start)
    audio = []
    cur = 0.0
    def add(a):
        nonlocal cur; audio.append(a); cur += len(a) / SR
    # intro
    a = np.concatenate([gap, tts(L["intro"], "en-us", tmp), gap, tts(L["title_ta"], "ta", tmp, 110), gap, gap])
    segs.append(("intro", None, cur, len(a) / SR, 0)); add(a)
    for i, it in enumerate(L["items"]):
        en = tts(it[1], "en-us", tmp, 110); ta = tts(it[2], "ta", tmp, 100)
        a = np.concatenate([gap, en, gap, ta, gap, ta, gap])
        tstart = (len(gap) * 2 + len(en)) / SR
        segs.append(("item", (i, it), cur, len(a) / SR, tstart)); add(a)
    a = np.concatenate([gap, tts("Great job!", "en-us", tmp), gap, tts("நன்று!", "ta", tmp, 110), gap,
        tts("Please like and subscribe for more fun lessons!", "en-us", tmp), gap, gap])
    segs.append(("outro", None, cur, len(a) / SR, 0)); add(a)
    voice = np.concatenate(audio); total = len(voice) / SR
    mix = np.clip(voice * 0.95 + music(len(voice)), -1, 1)
    wav = os.path.join(tmp, "a.wav")
    with wave.open(wav, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())

    bg = bg_layer(L["bg"])
    pics = [numeral_img(it[0], 420) if is_num else emoji_img(it[0], 430) for it in L["items"]]
    small = emoji_img("⭐", 60)
    os.makedirs(out, exist_ok=True)
    mp4 = os.path.join(out, f"{key}_tamil_english.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", mp4], stdin=subprocess.PIPE)
    nfr = int(total * FPS); si = 0; thumb = None
    for f in range(nfr):
        t = f / FPS
        while si + 1 < len(segs) and t >= segs[si + 1][2]: si += 1
        kind, data, st, du, tst = segs[si]; lt = t - st
        im = bg.copy(); d = ImageDraw.Draw(im)
        if kind == "intro":
            s = ease_back(lt / 0.8)
            ctext(d, (W // 2, 330), L["title_en"], EN(max(1, int(170 * s))), (230, 70, 90), 12)
            ctext(d, (W // 2, 560), L["title_ta"], TA(max(1, int(150 * s))), (40, 110, 200), 12)
            ctext(d, (W // 2 - 130, 800), "English  +", EN(70), (90, 60, 160))
            ctext(d, (W // 2 + 170, 800), "தமிழ்", TA(70), (90, 60, 160))
            row = [pics[j] for j in range(len(pics))]
            for j, p in enumerate(row):
                q = p.resize((110, int(110 * p.height / p.width)))
                x = 130 + j * 180; y = 930 + int(15 * math.sin(t * 3 + j))
                im.paste(q, (x - q.width // 2, y - q.height // 2), q)
        elif kind == "item":
            i, (e, en, ta, tr) = data; p = pics[i]
            s = ease_back(lt / 0.6); bob = int(18 * math.sin(lt * 2.5))
            d.rounded_rectangle((110, 190, 870, 950), 60, fill="white", outline=(255, 190, 80), width=12)
            if is_num:  # show N stars under numeral
                q = p.resize((max(1, int(p.width * s * 0.75)), max(1, int(p.height * s * 0.75))))
                im.paste(q, (490 - q.width // 2, 470 - q.height // 2 + bob), q)
                n = int(e)
                for k in range(n):
                    if lt > 0.5 + k * 0.12:
                        rowc = min(5, n - (k // 5) * 5); x = 490 + int((k % 5 - (rowc - 1) / 2) * 120); y = 770 + (k // 5) * 90
                        im.paste(small, (x - 30, y - 30), small)
            else:
                q = p.resize((max(1, int(p.width * s)), max(1, int(p.height * s))))
                im.paste(q, (490 - q.width // 2, 570 - q.height // 2 + bob), q)
            ctext(d, (1390, 330), en, EN(150), (230, 70, 90), 10)
            if lt >= tst - 0.1:
                s2 = ease_back((lt - tst + 0.1) / 0.5)
                ctext(d, (1390, 590), ta, TA(max(1, int((150 if len(ta) < 9 else 115) * s2))), (40, 110, 200), 10)
                ctext(d, (1390, 790), f"( {tr} )", EN(70), (90, 90, 90), 6)
            for k in range(len(pics)):  # progress dots
                c = (255, 140, 60) if k <= i else (255, 255, 255)
                d.ellipse((1390 - 225 + k * 50 - 14, 990, 1390 - 225 + k * 50 + 14, 1018), fill=c, outline=(200, 200, 200))
            if i == 0 and lt > tst + 0.5 and thumb is None: thumb = im.copy()
        else:
            s = ease_back(lt / 0.8)
            ctext(d, (W // 2, 380), "Great Job!", EN(max(1, int(180 * s))), (230, 70, 90), 12)
            ctext(d, (W // 2, 580), "நன்று!", TA(max(1, int(140 * s))), (40, 110, 200), 12)
            d.rounded_rectangle((W // 2 - 380, 740, W // 2 + 380, 870), 65, fill=(230, 40, 40))
            d.text((W // 2, 805), "SUBSCRIBE", font=EN(90), anchor="mm", fill="white")
        ff.stdin.write(im.tobytes())
    ff.stdin.close(); ff.wait()
    # thumbnail 1280x720
    tb = bg_layer(L["bg"], 7).resize((1280, 720)); d = ImageDraw.Draw(tb)
    ctext(d, (640, 170), L["title_en"], EN(130), (230, 70, 90), 12)
    ctext(d, (640, 330), L["title_ta"], TA(120), (40, 110, 200), 12)
    for j, p in enumerate(pics[:5]):
        q = p.resize((190, int(190 * p.height / p.width)))
        tb.paste(q, (140 + j * 250 - q.width // 2, 550 - q.height // 2), q)
    d.rounded_rectangle((20, 640, 520, 710), 30, fill=(90, 60, 160))
    d.text((270, 675), "English + Tamil for Kids", font=EN(36), anchor="mm", fill="white")
    tb.save(os.path.join(out, "..", "thumbnails", f"{key}_thumbnail.png"))
    print(mp4, f"{total:.1f}s")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
