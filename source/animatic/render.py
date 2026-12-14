import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
OUT=Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True,exist_ok=True)
FPS=24
W,H=1280,720
AUTUMN=[
    (1,"0018","Sunrise over the field",.47),
    (3,"0031","Cottage and laden vines",.52),
    (12,"0042","Granary and shafts of sun",.50),
    (16,"0043","Harvest path and sheaves",.53),
    (23,"0071","Dusk over the furrows",1.0),
]
YEATS=[
    (1,"A widening spiral and a falcon receding into the sky"),
    (3,"A fracture opens across the composition"),
    (4,"A dark tide spreads across the foreground"),
    (7,"Stillness faces a rising crowd of angular forms"),
    (9,"The horizon clears before the vision"),
    (11,"The desert appears through a pale veil"),
    (14,"A distant sphinx-like silhouette and circling birds"),
    (18,"A return to darkness and a rocking cradle shadow"),
    (21,"An unresolved approach toward a far-off settlement"),
]

def run(*args):
    subprocess.run(args,check=True)

def read(stem):
    return json.loads((ROOT/"narration"/(stem+"-timing.json")).read_text())

def encode(stem,title,timing):
    frames=math.ceil(timing["duration_ms"]*FPS/1000)
    common=["ffmpeg","-hide_banner","-loglevel","error","-y"]
    paths=[]
    if stem.startswith("To-Autumn"):
        cue={p["first_line"]:p["start_ms"] for p in timing["phrases"]}
        starts=[0]+[round(cue[line]*FPS/1000) for line,*_ in AUTUMN[1:]]+[frames]
        timeline=[]
        for j,(line,key,desc,anchor) in enumerate(AUTUMN):
            start,stop=starts[j:j+2]
            count=stop-start
            src=ROOT/"source"/(key+".png")
            seg=OUT/f"shot-{j+1:02}.mp4"
            zoom=f"1.0+0.065*(1-cos(PI*on/{count-1}))/2"
            # Crop a 16:9 review composition. Bottom alignment in the dusk shot
            # excludes the old caption above the furrows.
            crop_factor={"0071":0.80,"0042":0.84}.get(key,1.0)
            safe_crop=f"crop=iw*{crop_factor}:ih*{crop_factor}:(iw-ow)/2:ih-oh," if crop_factor<1 else ""
            f=("crop='min(iw,ih*16/9)':'min(ih,iw*9/16)':'(iw-ow)/2':"
               f"'(ih-oh)*{anchor}',{safe_crop}scale=2560:1440,"
               f"zoompan=z='{zoom}':x='(iw-iw/zoom)*0.5':y='(ih-ih/zoom)*0.55':"
               f"d={count}:s={W}x{H}:fps={FPS},setsar=1")
            run(*common,"-i",str(src),"-vf",f,"-frames:v",str(count),"-an",
                "-c:v","libx264","-threads","4","-preset","fast","-crf","19","-pix_fmt","yuv420p",str(seg))
            paths.append(seg)
            timeline.append(dict(start_frame=start,end_frame_exclusive=stop,
                start_ms=round(start*1000/FPS),trigger_line=line,description=desc,
                source=key+".png",sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                crop_vertical_anchor=anchor,additional_safe_crop=crop_factor))
        concat=OUT/"shots.ffconcat"
        concat.write_text("ffconcat version 1.0\n"+"".join(f"file {p.name}\n" for p in paths))
        video=["-f","concat","-safe","1","-i",str(concat)]
        filters=["-map","0:v","-map","1:a","-c:v","copy"]
    else:
        timeline=[dict(line=line,at_ms=next(p["start_ms"] for p in timing["phrases"] if p["first_line"]==line),
                       note=desc,status="picture pending") for line,desc in YEATS]
        video=["-f","lavfi","-i",f"color=c=0x181b22:s={W}x{H}:r={FPS}:d={frames/FPS:.6f}"]
        ass=OUT/"Yeats-review.ass"
        def ass_time(ms):
            cs=round(ms/10)
            return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"
        header=("[Script Info]\nScriptType: v4.00+\nPlayResX: 1280\nPlayResY: 720\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Poem,DejaVu Serif,38,&H00F4EDE3,&H00F4EDE3,&H00181B22,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,90,90,0,1\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
        entries=[]
        for phrase in timing["phrases"]:
            text=phrase["display_text"].replace("\n",r"\N")
            entries.append(f'Dialogue: 0,{ass_time(phrase["start_ms"])},{ass_time(phrase["end_ms"])},Poem,,0,0,0,,{text}\n')
        ass.write_text(header+"".join(entries),encoding="utf-8")
        filters=["-vf",f"ass={ass.as_posix()}",
                 "-map","0:v","-map","1:a","-c:v","libx264","-threads","4","-preset","fast","-crf","19","-pix_fmt","yuv420p"]
    dest=OUT/(title+".mp4")
    run(*common,*video,"-i",str(ROOT/"narration"/(stem+".wav")),*filters,"-c:a","aac","-b:a","128k",
        "-movflags","+faststart",str(dest))
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(dest)]))
    v,a=probe["streams"]
    assert v["codec_type"]=="video" and int(v["nb_frames"])==frames and v["avg_frame_rate"]=="24/1"
    assert (v["width"],v["height"])==(W,H)
    assert a["codec_type"]=="audio" and abs(float(a["duration"])-timing["duration_ms"]/1000)<.03
    run("ffmpeg","-v","error","-xerror","-i",str(dest),"-f","null","-")
    print(dest.name,frames,a["duration"],flush=True)
    (OUT/(title+"-timeline.json")).write_text(json.dumps(dict(fps=FPS,frames=frames,
        voice=timing["voice"],narration_ms=timing["duration_ms"],timeline=timeline),indent=2)+"\n")
    for p in paths:
        p.unlink()
    if paths:
        concat.unlink()

for stem,title in (("To-Autumn-Ryan","To-Autumn-Reference-Animatic"),
                   ("The-Second-Coming-Emily","The-Second-Coming-Caption-Preview")):
    encode(stem,title,read(stem))
    (OUT/(stem+".vtt")).write_bytes((ROOT/"narration"/(stem+".vtt")).read_bytes())
