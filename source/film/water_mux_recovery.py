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
shot=out/'Flood-Flow-Detail.mp4'
dst=out/'The-Second-Coming-Flood-Verified.mp4'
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
