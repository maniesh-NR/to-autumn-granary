"""Compare WebGL readbacks with lossless offline stills and decoded delivery video."""
import json
from pathlib import Path
import subprocess
import sys

import cv2 as cv
import numpy as np

refs,out=map(Path,sys.argv[1:])
def stats(live,ref):
    assert live.shape==ref.shape==(720,1280,3)
    delta=np.abs(live.astype(np.int16)-ref.astype(np.int16))
    mse=float(np.mean(delta.astype(np.float32)**2))
    return dict(mae=float(delta.mean()),p95=float(np.percentile(delta,95)),max=int(delta.max()),
                pixels_over_8=int(np.count_nonzero(delta.max(axis=2)>8)),
                psnr_db=float(10*np.log10(255**2/mse)) if mse else None)

records=[]
for frame in (0,127,253):
    tag=f"{frame:03}"
    live=cv.imread(str(out/f"live-{tag}.png"),cv.IMREAD_COLOR)
    ref=cv.imread(str(refs/f"frame-{tag}.png"),cv.IMREAD_COLOR)
    mp4=refs/"Granary-Layered-Prototype.mp4"
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(mp4),"-vf",f"select=eq(n\\,{frame})",
                                 "-frames:v","1","-f","rawvideo","-pix_fmt","bgr24","pipe:1"])
    delivered=np.frombuffer(raw,np.uint8).reshape(720,1280,3)
    lossless=stats(live,ref)
    encoded=stats(live,delivered)
    diff=np.abs(live.astype(np.int16)-ref.astype(np.int16))
    heat=np.minimum(diff*8,255).astype(np.uint8)
    panels=np.hstack([cv.resize(item,(640,360),interpolation=cv.INTER_AREA) for item in (ref,live,heat)])
    assert cv.imwrite(str(out/f"comparison-{tag}.png"),panels)
    records.append(dict(frame=frame,lossless=lossless,decoded_mp4=encoded,
                        pass_visual=lossless["mae"]<=1.5 and lossless["p95"]<=3))
(out/"visual-comparison.json").write_text(json.dumps(records,indent=2)+"\n")
print(json.dumps(records))
assert all(r["pass_visual"] for r in records),"Visual tolerance exceeded"
