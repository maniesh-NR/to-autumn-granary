"""Directional painted water and advected foam for the existing Yeats flood."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess as sp

import cv2 as cv
import numpy as np

cv.setNumThreads(2)
FPS,W,H=24,1280,720
FF=['ffmpeg','-nostdin','-v','error','-y']
base=Path('motion-detail/The-Second-Coming-Living-Scenes.mp4')
out=Path('water-delivery')
start,end=217,425
count=end-start
y0=230
meta=json.loads(base.with_suffix('.json').read_text())
assert meta['cut_ranges'][2]==[start,end]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(base)==meta['output_sha256']
# Painted shoreline at the center of the shot, from source-frame inspection.
x=np.arange(W,dtype=np.float32)[None,:]
y=np.arange(y0,H,dtype=np.float32)[:,None]
crest=np.interp(x[0],[0,250,490,710,920,1100,1279],
               [412,390,382,340,312,267,255]).astype(np.float32)[None,:]
bank=np.interp(x[0],[0,280,500,620,820,1000,1279],
              [514,528,567,604,640,662,681]).astype(np.float32)[None,:]
def smooth(t):
    t=np.clip(t,0,1)
    return t*t*(3-2*t)
rng=np.random.default_rng(42731)
foam_tracks=[(float(rng.uniform(.02,.92)),float(rng.uniform(.18,.88)),
              float(rng.uniform(1.8,3.9)),float(rng.uniform(0,1)),int(rng.integers(7,20)))
             for _ in range(34)]

def apply(im,index):
    t=index/FPS
    phase=(1-math.cos(math.pi*index/(count-1)))/2
    shift=(phase-.5)*(16-.018*(x-650))
    upper=crest+shift
    lower=bank+shift
    zone=smooth((y-upper)/37)*smooth((lower-y)/40)
    depth=np.clip((y-upper)/np.maximum(40,lower-upper),0,1)
    # The flood advances diagonally from the crest toward the foreground bank.
    # Phase travels left/down at two scales, producing continuous motion
    # without wrapping the source painting at the shoreline.
    wave=np.sin(.021*x+.034*y+6.0*t)+.32*np.sin(.061*x+.045*y+8.3*t)
    displacement=zone*wave*(4+9*depth)
    mx=(x+.76*displacement).astype(np.float32)
    my=(y-y0-.49*displacement).astype(np.float32)
    crop=im[y0:]
    shifted=cv.remap(crop,mx,my,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT_101)
    gain=np.float32(.035)*zone*np.maximum(0,wave)**2
    cv.multiply(shifted,cv.cvtColor((1+gain).astype(np.float32),cv.COLOR_GRAY2BGR),
                dst=crop,dtype=cv.CV_8U)
    # Short brush-stroke ribbons trace the same flow direction. Each ribbon fades
    # at birth and before reaching the rocks; the strokes never wrap into the sky.
    for origin,near,life,offset,width in foam_tracks:
        cycle=(t/life+offset)%1
        xx=int((origin-.087*cycle)*W)
        if not 24<xx<W-24:continue
        yy=int(upper[0,xx]+(lower[0,xx]-upper[0,xx])*(near*.65+.12+.27*cycle))
        if not y0+8<yy<H-8:continue
        a=.49*math.sin(math.pi*cycle)**2
        tile=im[yy-8:yy+9,xx-23:xx+24]
        alpha=np.zeros(tile.shape[:2],np.uint8)
        cv.polylines(alpha,[np.array([(23+width,6),(24+width//3,7),(22-width//2,10),
                                      (23-width,11)],np.int32)],False,255,1,cv.LINE_AA)
        w=alpha.astype(np.float32)[...,None]*(a/255)
        tile[:]=np.uint8(np.rint(tile*(1-w)+np.float32([135,160,186])*w))
    return im

shot=out/'Flood-Flow-Detail.mp4'
dec=sp.Popen([*FF,'-threads','2','-i',str(base),'-an','-vf',f'trim=start_frame={start}:end_frame={end}',
              '-pix_fmt','bgr24','-threads','1','-f','rawvideo','-'],stdout=sp.PIPE)
enc=sp.Popen([*FF,'-f','rawvideo','-pix_fmt','bgr24','-s','1280x720','-r','24','-i','-','-c:v','libx264',
              '-threads','3','-preset','veryfast','-crf','17','-pix_fmt','yuv420p',str(shot)],stdin=sp.PIPE)
for i in range(count):
    sample=dec.stdout.read(W*H*3)
    assert len(sample)==W*H*3
    im=np.frombuffer(sample,np.uint8).reshape(H,W,3).copy()
    if i==count//2:before=im.copy()
    revised=apply(im,i)
    if i==count//2:
        delta=cv.absdiff(revised,before)
        assert np.count_nonzero(delta)>50000
        assert np.array_equal(before[:y0],revised[:y0])
        assert cv.imwrite(str(out/'Flood-Comparison.jpg'),
                          np.hstack([cv.resize(x,(640,360)) for x in (before,revised)]))
    enc.stdin.write(revised.tobytes())
enc.stdin.close()
assert dec.wait()==enc.wait()==0
dst=out/'The-Second-Coming-Flowing-Flood.mp4'
sp.run([*FF,'-threads','2','-i',str(base),'-i',str(shot),'-ss',str(end/FPS),'-threads','2','-i',str(base),'-filter_complex_threads','2',
        '-filter_complex',f'[0:v]trim=end_frame={start},setpts=PTS-STARTPTS[a];'
        '[2:v]setpts=PTS-STARTPTS[c];[1:v]setpts=PTS-STARTPTS[b];'
        '[a][b][c]concat=n=3:v=1:a=0[v]',
        '-map','[v]','-map','0:a:0','-r','24','-fps_mode','cfr','-c:v','libx264','-threads','4',
        '-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',str(dst)],check=True)
def probe(p):
    return json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(p)]))['streams']
def audio(p):
    return sp.check_output(['ffmpeg','-v','error','-i',str(p),'-map','0:a','-c','copy','-f','hash','-hash','sha256','-'],text=True).strip()
v,a=probe(dst)
assert (v['width'],v['height'],v['avg_frame_rate'],int(v['nb_frames']))==(W,H,'24/1',meta['frames'])
assert (a['start_time'],a['duration'])==tuple(probe(base)[1][k] for k in ('start_time','duration'))
assert audio(dst)==audio(base)==meta['audio_packet_hash']
sp.run([*FF,'-xerror','-i',str(dst),'-f','null','-'],check=True)
shutil.copyfile(base.with_suffix('.vtt'),dst.with_suffix('.vtt'))
assert dst.with_suffix('.vtt').read_bytes()==base.with_suffix('.vtt').read_bytes()
dst.with_suffix('.json').write_text(json.dumps(dict(input_sha256=sha(base),output_sha256=sha(dst),
    frames=meta['frames'],fps=FPS,cut_ranges=meta['cut_ranges'],effect_range_frames=[start,end],
    audio_packet_hash=audio(dst),captions_identical=True),indent=2)+'\n')
print('Verified 1683 frames and exact narration packets',dst)
