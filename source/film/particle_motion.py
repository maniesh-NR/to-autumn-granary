"""Shot-timed painted particles over the verified motion-painting cuts."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess as sp
import sys

import cv2 as cv
import numpy as np

cv.setNumThreads(1)
W,H,FPS=1280,720,24
FF=['ffmpeg','-nostdin','-v','error','-y']
OUT=Path('particle-delivery')
OUT.mkdir(exist_ok=True)
FILMS={
    'autumn':('To-Autumn',Path('motion-detail/To-Autumn-Living-Scenes.mp4'),
              ('leaves','leaves','dust','chaff','chaff')),
    'yeats':('The-Second-Coming',Path('water-delivery/The-Second-Coming-Flowing-Flood.mp4'),
             ('grit','grit','spray','grit','grit','sand','sand','dust','grit')),
}
# Count, lifetime limits, stroke lengths, opacity, BGR colors.
LOOK={
    'leaves':(22,(4,8),(4,12),.87,[(33,74,150),(35,110,177),(57,146,208),(44,129,180)]),
    'chaff':(43,(2.4,5.4),(2,7),.67,[(108,163,199),(76,128,177),(139,181,213)]),
    'dust':(71,(3.5,9),(1,4),.59,[(169,202,215),(122,173,195),(152,181,210)]),
    'grit':(38,(3,6),(1,5),.53,[(97,108,120),(67,74,82),(106,119,130)]),
    'sand':(54,(3,6),(2,8),.54,[(69,126,173),(102,164,210),(130,177,218)]),
    'spray':(63,(.70,1.65),(1,5),.62,[(123,155,186),(95,121,164),(154,183,208)]),
}

def particle_set(kind,seed):
    rng=np.random.default_rng(seed)
    n,life,scale,opacity,palette=LOOK[kind]
    particles=[]
    for j in range(n):
        depth=(j+1)/n
        length=rng.uniform(*scale)*(.66+.49*depth)
        particles.append((rng.random(),rng.random(),rng.uniform(*life),rng.random(),
            rng.uniform(0,math.tau),length,opacity*rng.uniform(.46,1),
            palette[int(rng.integers(len(palette)))],depth))
    return particles

def paint(frame,x,y,length,width,angle,color,alpha,leaf=False):
    if alpha<.014 or not 0<=x<W or not 0<=y<H:return
    x,y=int(x),int(y)
    r=int(max(length,width))+3
    l,t=max(0,x-r),max(0,y-r)
    rr,b=min(W,x+r+1),min(H,y+r+1)
    mask=np.zeros((b-t,rr-l),np.uint8)
    if leaf:
        # Folded pointed silhouette with distinct narrow and broad phases.
        u=np.array([math.cos(angle),math.sin(angle)])
        v=np.array([-u[1],u[0]])
        origin=np.array([x-l,y-t])
        pts=np.int32(np.rint([origin-length*u,origin-.25*length*u+width*v,
                            origin+.45*length*u+.65*width*v,origin+length*u,
                            origin+.25*length*u-.60*width*v,origin-.45*length*u-.78*width*v]))
        cv.fillConvexPoly(mask,pts,255,cv.LINE_AA)
    else:
        cv.ellipse(mask,(x-l,y-t),(max(1,round(length)),max(1,round(width))),
                   angle*180/math.pi,0,360,255,-1,cv.LINE_AA)
    roi=frame[t:b,l:rr]
    a=mask[...,None].astype(np.float32)*(alpha/255)
    roi[:]=np.rint(roi*(1-a)+np.asarray(color,np.float32)*a).astype(np.uint8)

def composite(frame,t,kind,particles,shot,autumn):
    for x0,y0,life,offset,phase,size,opacity,color,depth in particles:
        u=(t/life+offset)%1
        age=u*life
        envelope=math.sin(math.pi*u)**.72
        if kind=='leaves':
            x=((x0*W+age*(45+64*depth)+22*math.sin(2.4*age+phase)+100)%(W+200))-100
            y=y0*.66*H+22+age*(20+30*depth)+20*math.sin(1.2*age+phase)
            angle=phase+age*(2.1+depth*2.5)
            fold=abs(math.cos(phase+age*(5.4+depth*2.1)))
            paint(frame,x,y,size,size*(.12+.39*fold),angle,color,opacity*envelope*(.65+.35*fold),True)
        elif kind=='chaff':
            gust=.62+.38*math.sin(t*1.5+phase)
            x=(x0*W+age*(61+92*depth))%(W+130)-60
            y=(.50+.45*y0)*H-age*(9+15*depth)-38*math.sin(math.pi*u)+8*math.sin(age*2+phase)
            paint(frame,x,y,size,.75,.15+.54*math.sin(age*3.8+phase),color,opacity*envelope*gust)
        elif kind=='dust':
            x=(.13+.67*x0)*W+age*(4+8*depth)+12*math.sin(age*.7+phase)
            y=(.18+.63*y0)*H+9*math.sin(age*.65+phase)-3*age
            beam=math.exp(-((y-(.19*H+.48*(x-.16*W)))/(.16*H))**2) if autumn else .72
            paint(frame,x,y,size*.66,size*.66,0,color,opacity*envelope*beam)
        elif kind=='spray':
            x=(.27+.71*x0)*W-age*(45+72*depth)
            y=(.55+.23*y0-.16*x0)*H-(90+110*depth)*age+(110+82*depth)*age**2
            depth_fade=1 if y<.86*H else max(0,(.96*H-y)/(.1*H))
            paint(frame,x,y,size,.86,-.56+.79*u,color,opacity*envelope*depth_fade)
        else:
            direction=-1 if kind=='sand' or shot%2==0 else 1
            drift=96+95*depth if kind=='sand' else 53+76*depth
            x=(x0*(W+220)+direction*drift*age)%(W+220)-110
            floor=.55+.36*y0 if kind=='sand' else .26+.58*y0
            y=floor*H-age*(4+6*depth)-22*math.sin(math.pi*u)+6*math.sin(age*2+phase)
            paint(frame,x,y,size*(1.22 if kind=='sand' else 1),.72,
                  -.10*direction+.18*math.sin(phase+age*3),color,opacity*envelope)
    return frame

def audio_hash(path):
    return sp.check_output(['ffmpeg','-v','error','-i',str(path),'-map','0:a:0',
                            '-c','copy','-f','hash','-hash','sha256','-'],text=True).strip()
def probe(path):
    return json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)]))['streams']
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def render(key):
    name,original,styles=FILMS[key]
    meta=json.loads(original.with_suffix('.json').read_text())
    assert sha(original)==meta['output_sha256'] and len(styles)==len(meta['cut_ranges'])
    result=OUT/(name+'-Animated-Particles.mp4')
    pending=result.with_suffix('.partial.mp4')
    dec=sp.Popen([*FF,'-threads','2','-i',str(original),'-map','0:v:0','-pix_fmt','bgr24',
                  '-threads','1','-f','rawvideo','-'],stdout=sp.PIPE)
    enc=sp.Popen([*FF,'-f','rawvideo','-pix_fmt','bgr24','-s','1280x720','-r','24','-i','-',
                  '-i',str(original),'-map','0:v','-map','1:a:0','-c:v','libx264','-preset','veryfast',
                  '-crf','18','-threads','3','-pix_fmt','yuv420p','-c:a','copy',
                  '-movflags','+faststart',str(pending)],stdin=sp.PIPE)
    samples=[]
    try:
        for shot,((start,end),kind) in enumerate(zip(meta['cut_ranges'],styles)):
            particles=particle_set(kind,81571+shot)
            snapshots=[]
            for frame in range(start,end):
                raw=dec.stdout.read(W*H*3)
                assert len(raw)==W*H*3
                im=np.frombuffer(raw,np.uint8).reshape(H,W,3).copy()
                sample=(frame-start) in ((end-start)//3,2*(end-start)//3)
                if sample:before=im.copy()
                composite(im,(frame-start)/FPS,kind,particles,shot,key=='autumn')
                if sample:
                    changed=int(np.count_nonzero(cv.absdiff(before,im).max(axis=2)))
                    assert changed>40,(key,shot,changed)
                    snapshots.append({'frame':frame,'updated_pixels':changed})
                    if len(snapshots)==1:
                        pair=np.hstack([cv.resize(p,(320,180),interpolation=cv.INTER_AREA) for p in (before,im)])
                        assert cv.imwrite(str(OUT/f'{name}-shot-{shot+1:02}.jpg'),pair)
                enc.stdin.write(im.tobytes())
            samples.append({'shot':shot+1,'kind':kind,'samples':snapshots})
            print(name,shot+1,kind,flush=True)
        assert not dec.stdout.read(1)
        enc.stdin.close()
        assert (dec.wait(),enc.wait())==(0,0)
    finally:
        for p in (dec,enc):
            if p.poll() is None:p.terminate();p.wait()
    v,a=probe(pending)
    old=probe(original)[1]
    assert (v['width'],v['height'],v['avg_frame_rate'],int(v['nb_frames']))==(1280,720,'24/1',meta['frames'])
    assert (a['start_time'],a['duration'])==(old['start_time'],old['duration'])
    assert audio_hash(original)==audio_hash(pending)==meta['audio_packet_hash']
    sp.run([*FF,'-xerror','-i',str(pending),'-f','null','-'],check=True)
    pending.replace(result)
    shutil.copyfile(original.with_suffix('.vtt'),result.with_suffix('.vtt'))
    assert original.with_suffix('.vtt').read_bytes()==result.with_suffix('.vtt').read_bytes()
    result.with_suffix('.json').write_text(json.dumps(dict(source_sha256=sha(original),output_sha256=sha(result),
       frames=meta['frames'],fps=FPS,cut_ranges=meta['cut_ranges'],audio_packet_hash=meta['audio_packet_hash'],
       captions_identical=True,shots=samples),indent=2)+'\n')
    print('VERIFIED',result,flush=True)

if __name__=='__main__':
    render(sys.argv[1])
