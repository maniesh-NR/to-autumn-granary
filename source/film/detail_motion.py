"""Add localized painted motion to the verified wind-and-atmosphere cuts."""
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
# Hand-placed regions on a 640 x 360 shot reference. Subjects use overlapping
# weighted fields so nearby paint moves continuously across the region boundary.
# Entry: center x/y, radius x/y, travel in reference pixels, frequency, phase, action.
AUTUMN=[
 [(290,77,324,85,4,.072,.2,'cloud'),(475,133,92,55,2,.34,1,'sway')],
 [(368,57,295,58,4,.063,1,'cloud'),(88,118,74,72,2,.32,.2,'sway')],
 [(262,93,92,28,1.3,.074,.4,'cloud'),(433,179,29,36,2,.53,.8,'work'),
  (448,164,19,28,1.5,.47,1.6,'work'),(150,136,22,29,2.2,.31,.5,'sway')],
 [(320,60,325,65,4,.061,2,'cloud'),(536,175,95,60,2.5,.26,1,'sway')],
 [(315,44,317,54,3.6,.058,2.5,'cloud'),(156,216,109,53,1.8,.28,1.8,'sway')],
]
YEATS=[
 [(314,77,306,99,4.7,.055,1,'cloud'),(106,213,91,91,5.8,.56,.5,'cloth'),
  (190,159,53,30,2.7,.41,.2,'work')],
 [(300,84,325,109,5.2,.062,1,'cloud')],
 [(332,79,331,90,5.3,.073,.5,'cloud'),(469,192,175,69,4.9,.33,1,'wave')],
 [(322,77,330,100,4.2,.066,1.2,'cloud'),(85,205,93,38,2.1,.47,1,'step'),
  (574,211,61,32,1.8,.43,2,'step')],
 [(331,130,317,109,4.4,.058,1,'cloud')],
 [(305,103,326,94,3.7,.052,1,'cloud'),(591,195,61,28,1.4,.28,1,'wave')],
 [(333,42,326,50,3.2,.059,1,'cloud'),(327,272,230,29,2.4,.18,1,'wave')],
 [(310,208,158,96,.052,.39,.2,'rock')],
 [(400,72,252,76,4,.056,1,'cloud'),(139,147,82,53,3,.48,1,'creature'),
  (91,193,44,32,3.8,.58,0,'step'),(196,204,49,33,4.1,.58,2.8,'step')],
]

def smoothstep(t):
    return t*t*(3-2*t)

class MotionField:
    def __init__(self,recipe):
        self.cx,self.cy,self.rx,self.ry,self.distance,self.rate,self.phase,self.kind=recipe
        self.cx*=2;self.cy*=2;self.rx*=2;self.ry*=2
        self.distance*=2 if self.kind!='rock' else 1

    def apply(self,im,t,pan,progress):
        cx=self.cx+pan[0]
        cy=self.cy+pan[1]
        x0=max(0,int(cx-self.rx));x1=min(W,int(cx+self.rx+1))
        y0=max(0,int(cy-self.ry));y1=min(H,int(cy+self.ry+1))
        if x0>=x1 or y0>=y1:return
        # Build a low-resolution smooth flow; remap the full-resolution source
        # only once within this region, retaining the painted brush edges.
        cols=max(2,(x1-x0)//7);rows=max(2,(y1-y0)//7)
        u=((np.arange(cols,dtype=np.float32)+.5)*(x1-x0)/cols+x0-cx)/self.rx
        v=((np.arange(rows,dtype=np.float32)+.5)*(y1-y0)/rows+y0-cy)/self.ry
        u,v=np.meshgrid(u,v)
        falloff=np.maximum(0,1-u*u-v*v)
        weight=falloff*falloff
        phase=2*math.pi*self.rate*t+self.phase
        s=math.sin(phase)-math.sin(self.phase)
        d=self.distance
        if self.kind=='cloud':
            dx=d*(.65*progress+.32*(np.sin(phase+v)-np.sin(self.phase+v)))
            dy=d*.13*(np.cos(phase+u)-np.cos(self.phase+u))
        elif self.kind=='rock':
            angle=d*s*.55
            dx=-angle*(v*self.ry-22)
            dy=angle*u*self.rx
        elif self.kind in ('cloth','sway'):
            dx=d*(np.sin(phase+2*v)-np.sin(self.phase+2*v))*.53
            dy=d*.23*(np.sin(phase+u)-np.sin(self.phase+u))
            weight*=np.clip((.95-v)*.63,0,1)
        elif self.kind=='wave':
            dx=d*(np.sin(phase+2.3*u)-np.sin(self.phase+2.3*u))*.48
            dy=d*.27*(np.sin(phase+2.8*u+.9)-np.sin(self.phase+2.8*u+.9))
        elif self.kind=='step':
            dx=d*.72*s
            dy=-d*.68*(np.maximum(0,np.sin(phase+u*.9))-
                         np.maximum(0,np.sin(self.phase+u*.9)))
        else:
            dx=d*s*.56
            dy=d*.46*(math.cos(phase)-math.cos(self.phase))
        mx=cv.resize((weight*dx).astype(np.float32),(x1-x0,y1-y0))
        my=cv.resize((weight*dy).astype(np.float32),(x1-x0,y1-y0))
        mx+=np.arange(x1-x0,dtype=np.float32)
        my+=np.arange(y1-y0,dtype=np.float32)[:,None]
        im[y0:y1,x0:x1]=cv.remap(im[y0:y1,x0:x1],mx,my,cv.INTER_LINEAR,
                                   borderMode=cv.BORDER_REFLECT_101)

def bird_overlay(im,t,progress):
    """Small circling desert birds with a glide-and-flap cycle."""
    for j,(x,y,span) in enumerate(((565,106,10),(604,90,8),(525,125,6))):
        phase=.72*t+j*.77
        xx=round(2*x+74*math.sin(phase)+10*progress)
        yy=round(2*y+16*math.cos(phase)+5*math.sin(t*1.2+j))
        wing=math.sin(t*(7.2-j*.48)+1.9*j)
        tip=round(-3-span*.46*wing)
        points=np.array([(xx-span,yy+tip),(xx-span//2,yy-3),(xx,yy),
              (xx+span//2,yy-3),(xx+span,yy+tip),(xx+span//2,yy+1),
              (xx,yy+3),(xx-span//2,yy+1)],np.int32)
        cv.fillPoly(im,[points],(51,64,75),lineType=cv.LINE_AA)

def falcon(im,t,phase,progress):
    # The existing falcon is readable as a silhouette. Extract just its
    # dark shape inside a small surrounding sky patch and move that paint.
    cx=1070+int((progress-.5)*67)
    cy=94-int((progress-.5)*31)
    radius_x,radius_y=50,35
    x0,y0=cx-radius_x,cy-radius_y
    patch=im[y0:cy+radius_y,x0:cx+radius_x].copy()
    if patch.shape[:2]!=(70,100):return
    gray=cv.cvtColor(patch,cv.COLOR_BGR2GRAY)
    mask=np.uint8(gray<78)*255
    oval=np.zeros_like(mask)
    cv.ellipse(oval,(radius_x,radius_y),(44,29),0,0,360,255,-1)
    mask=cv.bitwise_and(oval,mask)
    n,label,stats,centers=cv.connectedComponentsWithStats(mask)
    if n<=1:return
    choice=min(range(1,n),key=lambda i:float(np.linalg.norm(centers[i]-[radius_x,radius_y]))
                                          - min(float(stats[i,cv.CC_STAT_AREA]),250)*.09)
    area=int(stats[choice,cv.CC_STAT_AREA])
    if not 28<=area<=1450:return
    subject=np.uint8(label==choice)*255
    soft=cv.GaussianBlur(subject,(5,5),.6)
    full=cv.dilate(subject,np.ones((5,5),np.uint8))
    im[y0:cy+radius_y,x0:cx+radius_x]=cv.inpaint(patch,full,3,cv.INPAINT_TELEA)
    rgba=np.dstack([patch,soft])
    motion_x=round(68*math.sin(.53*t))
    motion_y=round(-15*(1-math.cos(.75*t)))
    matrix=cv.getRotationMatrix2D((radius_x,radius_y),7*math.sin(phase),1)
    matrix[1,:2]*=1+.08*math.sin(6.9*t)
    matrix[1,2]+=radius_y*(1-(1+.08*math.sin(6.9*t)))
    moved=cv.warpAffine(rgba,matrix,(100,70),flags=cv.INTER_LINEAR)
    roi=im[y0+motion_y:y0+motion_y+70,x0+motion_x:x0+motion_x+100]
    if roi.shape[:2]!=(70,100):
        im[y0:cy+radius_y,x0:cx+radius_x]=patch
        return
    a=moved[...,3,None].astype(np.float32)/255
    roi[:]=np.uint8(np.rint(roi*(1-a)+moved[...,:3]*a))

def metrics(path):
    return json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)]))['streams']

def hash_audio(path):
    return sp.check_output(['ffmpeg','-v','error','-i',str(path),'-map','0:a:0','-c','copy',
                            '-f','hash','-hash','sha256','-'],text=True).strip()

def render(stem):
    old=source/(stem+'-Wind-and-Atmosphere.mp4')
    meta=json.loads(old.with_suffix('.json').read_text())
    assert hashlib.sha256(old.read_bytes()).hexdigest()==meta['output_sha256']
    is_autumn=stem=='To-Autumn'
    configs=AUTUMN if is_autumn else YEATS
    assert len(configs)==len(meta['cut_ranges'])
    dst=out/(stem+'-Living-Scenes.mp4')
    temp=dst.with_suffix('.partial.mp4')
    dec=sp.Popen([*FF,'-threads','2','-i',str(old),'-map','0:v:0','-pix_fmt','bgr24','-threads','1',
                  '-f','rawvideo','-'],stdout=sp.PIPE)
    enc=sp.Popen([*FF,'-f','rawvideo','-pix_fmt','bgr24','-s','1280x720','-r','24','-i','-',
                  '-i',str(old),'-map','0:v','-map','1:a:0','-c:v','libx264','-preset','ultrafast','-crf','17',
                  '-threads','3','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',str(temp)],stdin=sp.PIPE)
    notes=[]
    try:
        for shot,((first,last),recipes) in enumerate(zip(meta['cut_ranges'],configs)):
            layers=[MotionField(r) for r in recipes]
            middle=first+(last-first)//2
            for idx in range(first,last):
                buf=dec.stdout.read(W*H*3)
                assert len(buf)==W*H*3,(stem,idx)
                im=np.frombuffer(buf,np.uint8).reshape(H,W,3).copy()
                if idx==middle:baseline=im.copy()
                t=(idx-first)/FPS
                progress=(1-math.cos(math.pi*(idx-first)/max(1,last-first-1)))/2
                # Follow the existing pan and lens push from the shot midpoint.
                for field in layers:
                    zoom=(progress-.5)*.045
                    pan=((field.cx-W*.5)*zoom,(field.cy-H*.55)*zoom)
                    if not is_autumn:
                        pan=(pan[0]-(progress-.5)*12,pan[1])
                    field.apply(im,t,pan,progress)
                if not is_autumn and shot==0:
                    falcon(im,t,t*1.6,progress)
                if not is_autumn and shot==6:
                    bird_overlay(im,t,progress)
                if idx==middle:
                    delta=cv.absdiff(baseline,im)
                    changed=int(np.count_nonzero(delta.max(axis=2)))
                    assert changed>1000,(stem,shot,changed)
                    pair=np.hstack([cv.resize(p,(320,180),interpolation=cv.INTER_AREA) for p in (baseline,im)])
                    assert cv.imwrite(str(out/f'{stem}-detail-{shot+1:02}.jpg'),pair)
                    notes.append({'shot':shot+1,'frame':idx,'changed_pixels':changed,
                                  'mean_difference':float(delta.mean()),'effects':sorted({r[-1] for r in recipes})})
                enc.stdin.write(im.tobytes())
            print(stem,'shot',shot+1,last,flush=True)
        assert not dec.stdout.read(1)
        enc.stdin.close()
        assert (dec.wait(),enc.wait())==(0,0)
    finally:
        for p in (dec,enc):
            if p.poll() is None:p.terminate();p.wait()
    a,b=metrics(old),metrics(temp)
    assert (b[0]['width'],b[0]['height'],b[0]['avg_frame_rate'],int(b[0]['nb_frames']))==(1280,720,'24/1',meta['frames'])
    assert (b[1]['start_time'],b[1]['duration'])==(a[1]['start_time'],a[1]['duration'])
    assert hash_audio(old)==hash_audio(temp)==meta['audio_packet_hash']
    sp.run([*FF,'-xerror','-i',str(temp),'-f','null','-'],check=True)
    temp.replace(dst)
    shutil.copyfile(old.with_suffix('.vtt'),dst.with_suffix('.vtt'))
    assert dst.with_suffix('.vtt').read_bytes()==old.with_suffix('.vtt').read_bytes()
    dst.with_suffix('.json').write_text(json.dumps({'frames':meta['frames'],'fps':24,'cut_ranges':meta['cut_ranges'],
        'audio_packet_hash':meta['audio_packet_hash'],'captions_identical':True,'eyelid_motion':'No readable eyelids',
        'source_sha256':meta['output_sha256'],'output_sha256':hashlib.sha256(dst.read_bytes()).hexdigest(),
        'samples':notes},indent=2)+'\n')
    print('VERIFIED',dst.name,meta['frames'],flush=True)

render(sys.argv[3])
