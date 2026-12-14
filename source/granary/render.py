"""Render the 0042 shot using source-derived layers and bounded edge fills."""
import hashlib,json,math,subprocess,sys
from pathlib import Path

import cv2 as cv
import numpy as np

HERE=Path(__file__).resolve().parent
SOURCE,REVIEW,WAV,OUT=map(Path,sys.argv[1:])
OUT.mkdir(parents=True,exist_ok=True)
layer_dir=OUT/"layers"
layer_dir.mkdir(exist_ok=True)
FPS,W,H=24,1280,720
START,END=720,974
COUNT=END-START
RATE=48000
cv.setNumThreads(2)
src=cv.imread(str(SOURCE),cv.IMREAD_COLOR)
assert src is not None and src.shape==(900,1288,3)
h,w=src.shape[:2]
config=json.loads((HERE/"layers.json").read_text())
def sha(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

expected=json.loads((HERE/"recovery.json").read_text())
for path in (SOURCE,REVIEW,WAV):
    assert sha(path)==expected[path.name]["sha256"], path

def png(name,data):
    assert cv.imwrite(str(layer_dir/name),data)

def ease(i):
    return (1-math.cos(math.pi*i/(COUNT-1)))/2

def matrix(dx,dy):
    return np.float32([[1,0,dx],[0,1,dy]])

def shift(data,offset,t,inter=cv.INTER_LINEAR):
    return cv.warpAffine(data,matrix(offset[0]*t,offset[1]*t),(w,h),flags=inter)

layers=[]
for d in config["layers_back_to_front"]:
    hard=np.zeros((h,w),np.uint8)
    polys=[np.asarray(p,np.int32)*2 for p in d["polygons"]]
    cv.fillPoly(hard,polys,255)
    soft=cv.GaussianBlur(hard,(0,0),1.45)
    layers.append((d["name"],d["max_offset"],hard,soft))
    revealed=np.zeros_like(hard)
    # Sample every delivered frame. Fill only original layer pixels that the
    # departing alpha edge can uncover, including the soft transition.
    for i in range(1,COUNT):
        displaced=shift(soft,d["max_offset"],ease(i))
        exposed=(hard>0)&(soft.astype(np.int16)-displaced.astype(np.int16)>4)
        revealed[exposed]=255
    if not np.any(revealed):
        raise ValueError(f"No swept reveal for {d['name']}")
    png(d["name"]+"-mask.png",soft)
    png(d["name"]+"-reveal.png",revealed)
    png(d["name"]+".png",np.dstack([src,soft]))

# The editable base changes only at swept reveal pixels. Build each fill from
# nearest genuine exterior texels, preserving the unmodified exterior texture.
base=src.copy()
union=np.zeros((h,w),np.uint8)
for name,offset,hard,soft in layers:
    area=cv.imread(str(layer_dir/(name+"-reveal.png")),cv.IMREAD_GRAYSCALE)>0
    _,labels=cv.distanceTransformWithLabels(hard,cv.DIST_L2,5,labelType=cv.DIST_LABEL_PIXEL)
    indices=np.zeros(int(labels.max())+1,np.int32)
    exterior=hard==0
    indices[labels[exterior]]=np.flatnonzero(exterior)
    lookup=indices[labels[area]]
    base[area]=src.reshape(-1,3)[lookup]
    union[area]=255
assert np.array_equal(base[union==0],src[union==0])
png("stationary-interior-base.png",base)
png("combined-swept-reveal.png",union)

# Same crop family and eased push-in as the review animatic. Extra depth is
# limited to translations of the opening, middle harvest and near sheaves.
def frame(i):
    t=ease(i)
    if i==0:
        composite=src
    else:
        composite=base.astype(np.float32)
        for name,offset,hard,soft in layers:
            alpha=soft.astype(np.float32)/255
            moved=shift(src.astype(np.float32)*alpha[...,None],offset,t)
            opacity=shift(alpha,offset,t)[...,None]
            composite=moved+composite*(1-opacity)
        # Ease in the edge treatment. No image-wide filtering is applied.
        composite=(src+(composite-src)*min(1,t*16)).clip(0,255).astype(np.uint8)
    zoom=1+.065*t
    cw,ch=1288*.84/zoom,(1288*9/16)*.84/zoom
    safe_w,safe_h=1288*.84,(1288*9/16)*.84
    cx=(1288-safe_w)/2+(safe_w-cw)*.5
    cy=(900-1288*9/16)/2+(1288*9/16-safe_h)+(safe_h-ch)*.55
    transform=np.float32([[W/cw,0,-cx*W/cw],[0,H/ch,-cy*H/ch]])
    return cv.warpAffine(composite,transform,(W,H),flags=cv.INTER_CUBIC)

def run(*args):
    subprocess.run(args,check=True)
def samples(path):
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(path),"-f","s16le","-"])
    return len(raw)//2,hashlib.sha256(raw).hexdigest()

camera=OUT/"Granary-Layered-Prototype.mp4"
comparison=OUT/"Granary-Side-by-Side.mp4"
audio=OUT/"Ryan-Granary-Window.wav"
atom=OUT/"layered-video-only.mp4"
ff=["ffmpeg","-hide_banner","-loglevel","error","-y"]
with subprocess.Popen([*ff,"-f","rawvideo","-pixel_format","bgr24","-video_size",f"{W}x{H}",
    "-framerate",str(FPS),"-i","-","-c:v","libx264","-threads","4","-preset","fast",
    "-crf","17","-pix_fmt","yuv420p",str(atom)],stdin=subprocess.PIPE) as p:
    for i in range(COUNT):
        bgr=frame(i)
        if i in (0,COUNT//2,COUNT-1):
            png(f"frame-{i:03}.png",bgr)
        p.stdin.write(bgr.tobytes())
    p.stdin.close()
    assert p.wait()==0
run(*ff,"-i",str(WAV),"-af",f"atrim=start_sample={START*RATE//FPS}:end_sample={END*RATE//FPS}",
    "-c:a","pcm_s16le",str(audio))
assert samples(audio)[0]==COUNT*RATE//FPS
run(*ff,"-i",str(atom),"-i",str(audio),"-map","0:v","-map","1:a","-c:v","copy",
    "-c:a","aac","-b:a","160k","-movflags","+faststart",str(camera))
run(*ff,"-i",str(REVIEW),"-i",str(atom),"-i",str(audio),
    "-filter_complex",f"[0:v]trim=start_frame={START}:end_frame={END},setpts=PTS-STARTPTS[left];[left][1:v]hstack=inputs=2[compare]",
    "-map","[compare]","-map","2:a","-c:v","libx264","-threads","4","-preset","fast","-crf","18",
    "-pix_fmt","yuv420p","-c:a","aac","-b:a","160k","-movflags","+faststart",str(comparison))
checks={}
for file,width in ((camera,W),(comparison,2*W)):
    r=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(file)]))
    v,a=r["streams"]
    assert v["nb_frames"]==str(COUNT) and v["avg_frame_rate"]=="24/1" and (v["width"],v["height"])==(width,H)
    assert abs(float(a["duration"])-COUNT/FPS)<.025
    run("ffmpeg","-v","error","-xerror","-i",str(file),"-f","null","-")
    checks[file.name]={"width":width,"height":H,"frames":COUNT,"sha256":sha(file)}
def audio_stream(p):
    return subprocess.check_output(["ffmpeg","-v","error","-i",str(p),"-map","0:a","-c","copy","-f","adts","-"])
assert audio_stream(camera)==audio_stream(comparison)
atom.unlink()
(OUT/"verification.json").write_text(json.dumps(dict(source_sha256=sha(SOURCE),
    reference_sha256=sha(REVIEW),narration_master_sha256=sha(WAV),
    start_frame=START,end_frame_exclusive=END,fps=FPS,frames=COUNT,exact_duration=COUNT/FPS,
    audio_samples=samples(audio)[0], identical_encoded_audio=True,
    base_changes_outside_reveal=0,reveal_pixels=int(np.count_nonzero(union)),files=checks),indent=2)+"\n")
