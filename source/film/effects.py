"""Reproducible screen-space effects pass for the two verified poem cuts."""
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
source,out=map(Path,sys.argv[1:3])
out.mkdir(parents=True,exist_ok=True)
FF=['ffmpeg','-nostdin','-v','error','-y']
# Region entries are normalized center, horizontal and vertical radii, tip travel.
AUTUMN=[
 ('leaves',[(.78,.40,.15,.19,11),(.16,.72,.21,.17,8)],(.72,.78,.40,.13),1),
 ('leaves',[(.22,.43,.20,.22,9),(.84,.42,.15,.16,12)],(.50,.78,.42,.13),1),
 ('dust',[(.11,.47,.09,.16,7),(.92,.49,.08,.14,9)],(.29,.76,.44,.15),1),
 ('chaff',[(.79,.52,.21,.23,12),(.15,.52,.10,.20,10)],(.72,.81,.40,.12),1),
 ('chaff',[(.15,.66,.17,.23,9),(.86,.67,.18,.22,10)],(.65,.75,.48,.15),-1),
]
YEATS=[
 ('moor',[(.22,.54,.17,.30,13)],(.37,.78,.46,.12),1),
 ('moor',[(.44,.31,.40,.24,8)],(.61,.73,.43,.15),1),
 ('spray',[(.68,.53,.31,.25,14),(.23,.61,.20,.17,8)],(.57,.76,.44,.11),-1),
 ('moor',[(.14,.59,.16,.20,6),(.89,.61,.10,.16,7)],(.25,.79,.49,.12),1),
 ('dust',[(.65,.43,.43,.17,5)],(.66,.78,.52,.13),-1),
 ('sand',[(.63,.65,.33,.15,10)],(.64,.76,.52,.15),1),
 ('sand',[(.46,.73,.39,.14,7)],(.40,.75,.46,.13),1),
 ('dust',[(.50,.59,.17,.15,4)],(.37,.79,.36,.13),1),
 ('moor',[(.31,.51,.19,.18,7)],(.31,.79,.39,.12),-1),
]
# BGR palette and emission properties. Range is vertical screen position.
LOOK={
 'leaves':(28,[(46,118,171),(40,84,150),(72,157,182)],(.14,.88),12,83,.72),
 'dust':(47,[(170,211,233),(102,156,194)],(.15,.78),4,44,.65),
 'chaff':(36,[(105,172,224),(88,135,188),(144,191,222)],(.32,.96),9,86,.75),
 'moor':(28,[(109,116,133),(89,94,113),(132,137,146)],(.24,.87),6,97,.60),
 'spray':(45,[(139,157,191),(118,132,179)],(.36,.87),6,112,.67),
 'sand':(50,[(89,161,215),(110,190,221)],(.42,.93),6,107,.68)
}
gx,gy=np.meshgrid(np.linspace(0,1,256,dtype=np.float32),np.linspace(0,1,144,dtype=np.float32))

class Effect:
    def __init__(self,style,regions,shadow,direction,seed):
        self.style,self.shadow,self.direction=style,shadow,direction
        self.regions=[]
        for cx,cy,rx,ry,amount in regions:
            x0,y0=max(0,int((cx-rx)*W)),max(0,int((cy-ry)*H))
            x1,y1=min(W,int((cx+rx)*W)),min(H,int((cy+ry)*H))
            xx,yy=np.meshgrid(np.arange(x1-x0,dtype=np.float32),np.arange(y1-y0,dtype=np.float32))
            u=(xx+x0-cx*W)/(rx*W)
            v=(yy+y0-cy*H)/(ry*H)
            weight=np.maximum(0,1-u*u-v*v)**1.35
            tip=np.clip((.92-v)/1.7,0,1)
            self.regions.append((slice(y0,y1),slice(x0,x1),xx,yy,weight*tip,amount))
        count,colors,yr,maxsize,speed,opacity=LOOK[style]
        rng=np.random.default_rng(seed)
        self.particles=[(rng.uniform(-.15,1.15)*W,rng.uniform(*yr)*H,
                         rng.uniform(.55,1.65)*speed,rng.uniform(-.18,.25)*speed,
                         rng.uniform(.23,1)*maxsize,float(rng.uniform(0,6.28)),
                         colors[int(rng.integers(len(colors)))],float(rng.uniform(.27,opacity)))
                        for _ in range(count)]

    def wind(self,frame,t):
        for index,(ys,xs,xx,yy,weight,amount) in enumerate(self.regions):
            phase=index*1.37
            local=np.sin(t*2.25+phase-yy*.016)+.37*np.sin(t*3.78+xx*.010+phase)
            dx=weight*amount*local
            dy=weight*amount*.24*np.sin(t*2.25+phase-yy*.016+.5)
            frame[ys,xs]=cv.remap(frame[ys,xs],xx-dx,yy-dy,cv.INTER_LINEAR,
                                  borderMode=cv.BORDER_REFLECT_101)

    def shadows(self,frame,t,eased):
        cx,cy,rx,ry=self.shadow
        # Translate the projected penumbra with the existing shot's camera curve,
        # then add a slower change in its shape from the wind.
        x=gx-cx+self.direction*(.18*eased+.055*math.sin(t*.65))
        y=gy-cy+.04*eased-.14*x
        body=np.exp(-2.4*((x/rx)**2+(y/ry)**2))
        fingers=.62+.38*np.cos(29*x-18*y+.8*t)**2
        depth=.14 if self.style=='dust' else .18
        shade=255-np.uint8(np.clip(body*fingers*depth*255,0,255))
        gain=cv.resize(shade,(W,H),interpolation=cv.INTER_LINEAR)
        return cv.multiply(frame,cv.cvtColor(gain,cv.COLOR_GRAY2BGR),scale=1/255)

    def particles_over(self,frame,t):
        for x,y,vx,vy,size,phase,color,alpha in self.particles:
            px=int((x+self.direction*vx*t+24*math.sin(t*1.36+phase)+135)%(W+270)-135)
            py=int((y+vy*t+17*math.sin(t*1.71+phase)+65)%(H+130)-65)
            if not (1<px<W-1 and 1<py<H-1):continue
            if self.style=='dust':
                length=max(1,size*.78)
                breadth=length
            else:
                length=max(2,size*(.53+.47*abs(math.sin(phase+t*2.2))))
                breadth=max(.65,size*.30)
            angle=phase+t*(1.5 if self.style=='leaves' else .67)
            radius=math.ceil(max(length,breadth)+2)
            left,top=max(0,px-radius),max(0,py-radius)
            right,bottom=min(W,px+radius+1),min(H,py+radius+1)
            stamp=np.zeros((bottom-top,right-left),np.uint8)
            cv.ellipse(stamp,(px-left,py-top),(round(length),max(1,round(breadth))),
                       angle*180/math.pi,0,360,255,-1,cv.LINE_AA)
            weight=stamp.astype(np.float32)[...,None]*(alpha/255)
            region=frame[top:bottom,left:right]
            region[:]=np.uint8(np.rint(region*(1-weight)+np.asarray(color,dtype=np.float32)*weight))
        return frame

    def apply(self,frame,i,length):
        t=i/FPS
        eased=(1-math.cos(math.pi*i/max(1,length-1)))/2
        self.wind(frame,t)
        return self.particles_over(self.shadows(frame,t,eased),t)

def packet_hash(path):
    return sp.check_output(['ffmpeg','-v','error','-i',str(path),'-map','0:a:0','-c','copy',
                            '-f','hash','-hash','sha256','-'],text=True).strip()
def stream_info(path):
    return json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)]))['streams']

def render(stem,config):
    original=source/(stem+'-Motion-Painting.mp4')
    plan=json.loads((source/(stem+'-Motion-Painting.json')).read_text())
    count=plan['frames']
    assert len(plan['shots'])==len(config)
    final=out/(stem+'-Wind-and-Atmosphere.mp4')
    temp=out/(stem+'.rendering.mp4')
    rows=[]
    for i,(item,recipe) in enumerate(zip(plan['shots'],config)):
        start=item.get('start_frame',item.get('frame_start'))
        end=item.get('end_frame_exclusive',item.get('frame_end_exclusive'))
        rows.append((start,end,Effect(*recipe,seed=65247+i)))
    decoder=sp.Popen([*FF,'-threads','2','-i',str(original),'-map','0:v:0','-pix_fmt','bgr24',
                      '-threads','1','-f','rawvideo','-'],stdout=sp.PIPE)
    encoder=sp.Popen([*FF,'-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r','24','-i','-',
                      '-i',str(original),'-map','0:v','-map','1:a:0','-c:v','libx264',
                      '-preset','veryfast','-crf','18','-threads','3','-pix_fmt','yuv420p',
                      '-c:a','copy','-movflags','+faststart',str(temp)],stdin=sp.PIPE)
    samples=[]
    try:
        for i,(start,end,effect) in enumerate(rows):
            for frame in range(start,end):
                data=decoder.stdout.read(W*H*3)
                assert len(data)==W*H*3,(stem,frame,len(data))
                image=np.frombuffer(data,np.uint8).reshape(H,W,3).copy()
                sample=frame==start+(end-start)//2
                if sample:original_frame=image.copy()
                result=effect.apply(image,frame-start,end-start)
                if sample:
                    delta=cv.absdiff(original_frame,result)
                    samples.append({'shot':i+1,'frame':frame,'mean_8bit_difference':float(delta.mean()),
                                    'pixels_changed':int(np.count_nonzero(delta.max(axis=2)))})
                    panel=np.hstack([cv.resize(f,(320,180),interpolation=cv.INTER_AREA) for f in (original_frame,result)])
                    assert cv.imwrite(str(out/f'{stem}-shot-{i+1:02}.jpg'),panel)
                encoder.stdin.write(result.tobytes())
            print(stem,'shot',i+1, 'frames',start,end,flush=True)
        assert not decoder.stdout.read(1)
        encoder.stdin.close()
        assert decoder.wait()==encoder.wait()==0
    finally:
        for child in (decoder,encoder):
            if child.poll() is None:
                child.terminate()
                child.wait()
    old=stream_info(original)
    new=stream_info(temp)
    assert new[0]['avg_frame_rate']=='24/1'
    assert (new[0]['width'],new[0]['height'],int(new[0]['nb_frames']))==(W,H,count)
    assert (new[1]['start_time'],new[1]['duration'])==(old[1]['start_time'],old[1]['duration'])
    audio=packet_hash(original)
    assert packet_hash(temp)==audio
    sp.run([*FF,'-xerror','-i',str(temp),'-f','null','-'],check=True)
    assert all(s['pixels_changed']>8000 for s in samples)
    temp.replace(final)
    shutil.copyfile(source/(stem+'-Motion-Painting.vtt'),final.with_suffix('.vtt'))
    report=dict(frames=count,fps=FPS,dimensions=[W,H],audio_packet_hash=audio,
                audio_packets_identical=True,source_sha256=plan['output_sha256'],
                output_sha256=hashlib.sha256(final.read_bytes()).hexdigest(),
                cut_ranges=[[a,b] for a,b,_ in rows],sample_changes=samples)
    final.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n')
    print('VERIFIED',final.name,count,flush=True)

name=sys.argv[3]
render(name,AUTUMN if name=='To-Autumn' else YEATS)
