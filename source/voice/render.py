"""Render the two approved Microsoft voices. Requires edge-tts and FFmpeg."""
import asyncio
from importlib.metadata import version
import json
from pathlib import Path
import re
import subprocess
import ssl
import wave

import edge_tts
from edge_tts.communicate import SSL_CTX

ROOT=Path(__file__).resolve().parent
RATE=48000
SCORE=json.loads((ROOT/"score.json").read_text(encoding="utf-8"))
OUT=ROOT/"rendered"
OUT.mkdir(exist_ok=True)
system_ca=Path("/etc/ssl/certs/ca-certificates.crt")
if system_ca.is_file():
    SSL_CTX.load_verify_locations(system_ca)

ALIASES={"thatch-eves":"thatch-eaves", "moss'd":"mossed", "half-reap'd":"half-reaped",
         "Drows'd":"Drowsed", "o'er-brimm'd":"o'er-brimmed", "cyder-press":"cider-press"}

def run(*args):
    return subprocess.run(args,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)

def timecode(ms):
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}"

def silence(ms):
    return bytes(2*round(ms*RATE/1000))

async def synthesize(group, voice, stem, stage):
    stanza,first,last,pace,pitch,gap,display=group
    spoken=display.replace("\n"," ")
    for old,new in ALIASES.items():
        spoken=spoken.replace(old,new)
    audio=bytearray()
    boundaries=[]
    for attempt in range(3):
        try:
            audio.clear()
            boundaries.clear()
            async with asyncio.timeout(45):
                stream=edge_tts.Communicate(spoken,voice,rate=f"{pace:+d}%",pitch=f"{pitch:+d}Hz",boundary="WordBoundary")
                async for event in stream.stream():
                    if event["type"]=="audio":
                        audio.extend(event["data"])
                    elif event["type"]=="WordBoundary":
                        boundaries.append({key:event[key] for key in ("offset","duration","text")})
            if not audio or not boundaries:
                raise RuntimeError("Synthesis returned no audio or word timing")
            break
        except (ssl.SSLError, TimeoutError, OSError):
            if attempt==2: raise
            await asyncio.sleep(2**attempt)
    fn=stage/f"{stem}-{first:02}-{last:02}.mp3"
    fn.write_bytes(audio)
    decoded=run("ffmpeg","-hide_banner","-nostats","-i",str(fn),"-af",
                "aresample=48000,silencedetect=noise=-48dB:d=0.035","-ac","1",
                "-f","s16le","pipe:1")
    pcm=decoded.stdout
    events=decoded.stderr.decode(errors="replace")
    end_ms=len(pcm)*1000/(2*RATE)
    trailing=re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+)",events,re.S)
    # Trim only confirmed boundary silence. Leave each phoneme and 35 ms of room.
    start=0
    stop=len(pcm)//2
    if trailing:
        a,b=map(float,trailing[0])
        if a<=.005 and 0.035<b<.50:
            start=max(0,round((b-.035)*RATE))
        a,b=map(float,trailing[-1])
        if (end_ms/1000-b)<.025 and a>0:
            stop=min(stop,round((a+.035)*RATE))
    assert stop>start
    meta=dict(stanza=stanza,first_line=first,last_line=last,rate_percent=pace,
              pitch_hz=pitch,pause_after_ms=gap,display_text=display,spoken_text=spoken,
              word_boundaries=boundaries,trim_start_ms=round(start*1000/RATE),
              trimmed_duration_ms=round((stop-start)*1000/RATE))
    # Boundary tokens confirm coverage, while punctuation/spoken aliases stay explicit.
    words=lambda s: re.findall(r"[^\W_]+",s.casefold())
    assert words(" ".join(w["text"] for w in boundaries))==words(spoken), (voice,first,last,boundaries)
    return pcm[start*2:stop*2],meta

async def poem(title, info):
    stage=ROOT/"staging"
    stage.mkdir(exist_ok=True)
    stem,voice=info["stem"],info["voice"]
    timeline=[]
    master=bytearray(silence(280))
    captions=["WEBVTT",""]
    for group in info["groups"]:
        pcm,meta=await synthesize(group,voice,stem,stage)
        meta["start_ms"]=round(len(master)*1000/(2*RATE))
        master.extend(pcm)
        meta["end_ms"]=round(len(master)*1000/(2*RATE))
        master.extend(silence(meta["pause_after_ms"]))
        captions.extend([f'{timecode(meta["start_ms"])} --> {timecode(meta["end_ms"])}',meta["display_text"],""])
        timeline.append(meta)
        print(voice, meta["first_line"],meta["last_line"],meta["trimmed_duration_ms"],flush=True)
    wav=OUT/f"{stem}.wav"
    with wave.open(str(wav),"wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(master)
    # Peak normalize uniformly, retaining every cue sample position.
    stats=run("ffmpeg","-hide_banner","-i",str(wav),"-af","volumedetect","-f","null","-").stderr.decode()
    peak=float(re.search(r"max_volume: (-?[\d.]+) dB",stats)[1])
    tmp=wav.with_suffix(".normalized.wav")
    run("ffmpeg","-hide_banner","-y","-i",str(wav),"-af",f"volume={-2-peak:.2f}dB","-c:a","pcm_s16le",str(tmp))
    tmp.replace(wav)
    mp3=OUT/f"{stem}.mp3"
    run("ffmpeg","-hide_banner","-y","-i",str(wav),"-c:a","libmp3lame","-b:a","128k",
        "-metadata","title="+title,"-metadata","artist="+info["author"],str(mp3))
    (OUT/f"{stem}.vtt").write_text("\n".join(captions),encoding="utf-8")
    (OUT/f"{stem}-timing.json").write_text(json.dumps(dict(title=title,voice=voice,
          edge_tts_version=version("edge-tts"),sample_rate=RATE,duration_ms=round(len(master)*1000/(2*RATE)),
          phrases=timeline),indent=2,ensure_ascii=False)+"\n",encoding="utf-8")

async def main():
    await asyncio.gather(*(poem(title,info) for title,info in SCORE.items()))

if __name__=="__main__":
    asyncio.run(main())
