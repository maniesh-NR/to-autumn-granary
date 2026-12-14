import argparse,hashlib,json,math,subprocess,wave
from pathlib import Path
import cv2 as cv
import numpy as np

p=argparse.ArgumentParser()
p.add_argument('--root',type=Path,default=Path.cwd())
p.add_argument('--art',type=Path,required=True)
p.add_argument("--film",choices=("both","autumn","yeats"),default="both")
p.add_argument('--out',type=Path,required=True)
a=p.parse_args()
root=a.root.resolve()
out=a.out.resolve()
out.mkdir(parents=True,exist_ok=True)
shots=json.loads(Path(__file__).with_name('shots.json').read_text())
cv.setNumThreads(2)
fps,w,h=24,1280,720
ff=['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y']
def run(*args): subprocess.run(args,check=True)
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def png(path,image):
    assert cv.imwrite(str(path),image),path
def encode(dest,count,source):
    cmd=[*ff,'-f','rawvideo','-pix_fmt','bgr24','-s','1280x720','-r','24','-i','-',
         '-an','-c:v','libx264','-threads','4','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',str(dest)]
    process=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for i in range(count):
            process.stdin.write(source(i).tobytes())
    finally:
        process.stdin.close()
        assert process.wait()==0
def layer_shot(src_path,tag,count):
    im=cv.imread(str(src_path)); sh,sw=im.shape[:2]
    spec=shots[tag]
    bw,bh=spec['basis']
    plate=im.copy()
    layers=[]
    dst=out/'assets'/'autumn'/tag
    dst.mkdir(parents=True,exist_ok=True)
    union=np.zeros((sh,sw),np.uint8)
    for j,(dx,dy,points) in enumerate(spec['layers']):
        polygon=np.float32(points)*[sw/bw,sh/bh]
        mask=np.zeros((sh,sw),np.uint8)
        cv.fillPoly(mask,[np.int32(np.rint(polygon))],255)
        alpha=cv.GaussianBlur(mask,(0,0),1.65)
        matrix=lambda t:np.float32([[1,0,dx*t],[0,1,dy*t]])
        def move(data,t,matrix=matrix):
            return cv.warpAffine(data,matrix(t),(sw,sh))
        revealed=np.zeros_like(mask,dtype=bool)
        for t in np.linspace(0,1,33):
            revealed|=(mask>0)&(alpha.astype(np.int16)-move(alpha,t).astype(np.int16)>4)
        _,labels=cv.distanceTransformWithLabels(mask,cv.DIST_L2,5,labelType=cv.DIST_LABEL_PIXEL)
        indexes=np.zeros(int(labels.max())+1,np.int32)
        exterior=mask==0
        indexes[labels[exterior]]=np.flatnonzero(exterior)
        plate[revealed]=im.reshape(-1,3)[indexes[labels[revealed]]]
        union[revealed]=255
        png(dst/f'layer-{j+1}.png',np.dstack([im,alpha]))
        png(dst/f'layer-{j+1}-mask.png',alpha)
        opacity=alpha.astype(np.float32)/255
        layers.append((move,im.astype(np.float32)*opacity[...,None],opacity))
    assert np.array_equal(plate[union==0],im[union==0])
    png(dst/'base.png',plate);png(dst/'swept-reveal.png',union)
    pixels=im.astype(np.float32)
    base=plate.astype(np.float32)
    anchor,factor=spec['crop']
    cw=min(sw,sh*16/9);ch=cw*9/16
    px=(sw-cw)/2+cw*(1-factor)/2
    py=(sh-ch)*anchor+ch*(1-factor)
    def draw(i):
        t=(1-math.cos(math.pi*i/max(1,count-1)))/2
        comp=base
        for move,rgb,alpha in layers:
            comp=move(rgb,t)+comp*(1-move(alpha,t)[...,None])
        comp=(pixels+(comp-pixels)*min(1,t*16)).clip(0,255).astype(np.uint8)
        zoom=1+.065*t
        width,height=cw*factor/zoom,ch*factor/zoom
        x,y=px+(cw*factor-width)*.5,py+(ch*factor-height)*.55
        matrix=np.float32([[w/width,0,-x*w/width],[0,h/height,-y*h/height]])
        return cv.warpAffine(comp,matrix,(w,h),flags=cv.INTER_CUBIC)
    return draw

def art_shots(atlas):
    image=cv.imread(str(atlas)); assert image is not None
    height,width=image.shape[:2]
    dst=out/'assets'/'yeats';dst.mkdir(parents=True,exist_ok=True)
    for idx in range(9):
        row,col=divmod(idx,3)
        y0,y1=round(row*height/3),round((row+1)*height/3)
        x0,x1=round(col*width/3),round((col+1)*width/3)
        crop=image[y0+2:y1-2,x0+2:x1-2]
        png(dst/f'yeats-{idx+1:02}.png',crop)
        yield crop

def art_motion(image,count,index):
    sh,sw=image.shape[:2]
    width=min(sw,sh*16/9);height=width*9/16
    signs=[-1,1,-1,1,0,1,-1,0,1]
    outlines=[
        [(0,1000),(0,890),(100,820),(125,690),(96,616),(112,552),(216,445),(225,387),(259,374),(280,426),(352,425),(379,447),(372,492),(317,530),(292,680),(286,844),(343,887),(501,1000)],
        [(0,1000),(0,688),(168,775),(347,725),(450,689),(542,753),(674,752),(819,832),(1000,759),(1000,1000)],
        [(0,1000),(0,809),(128,738),(234,791),(394,739),(488,818),(631,814),(747,899),(1000,860),(1000,1000)],
        [(0,1000),(0,667),(42,593),(108,580),(152,560),(197,596),(237,553),(283,496),(302,506),(313,683),(417,728),(549,753),(824,764),(1000,801),(1000,1000)],
        [(0,1000),(0,768),(172,766),(325,752),(445,765),(541,738),(696,760),(815,732),(1000,757),(1000,1000)],
        [(0,1000),(0,902),(171,856),(338,790),(468,776),(620,724),(780,772),(1000,744),(1000,1000)],
        [(0,1000),(0,914),(125,860),(219,769),(306,762),(414,802),(557,773),(706,828),(827,856),(1000,892),(1000,1000)],
        [(0,1000),(0,884),(156,851),(284,844),(338,827),(421,843),(516,846),(669,833),(843,827),(1000,790),(1000,1000)],
        [(0,1000),(0,584),(108,563),(167,469),(211,339),(277,313),(349,308),(416,362),(430,425),(418,486),(371,576),(378,632),(508,701),(626,732),(763,813),(1000,897),(1000,1000)]
    ]
    mask=np.zeros((sh,sw),np.uint8)
    cv.fillPoly(mask,[np.int32(np.asarray(outlines[index])*[sw/1000,sh/1000])],255)
    soft=cv.GaussianBlur(mask,(0,0),1.8)
    opacity=soft.astype(np.float32)/255
    source=image.astype(np.float32)
    premult=source*opacity[...,None]
    move_x=-signs[index]*3.0
    move_y=-1.5 if index in (4,7) else .8
    def shift(p,t):
        return cv.warpAffine(p,np.float32([[1,0,move_x*t],[0,1,move_y*t]]),(sw,sh))
    reveal=np.zeros_like(mask,dtype=bool)
    for t in np.linspace(0,1,25):
        reveal|=(mask>0)&(soft.astype(np.int16)-shift(soft,t).astype(np.int16)>4)
    _,labels=cv.distanceTransformWithLabels(mask,cv.DIST_L2,5,labelType=cv.DIST_LABEL_PIXEL)
    positions=np.zeros(int(labels.max())+1,np.int32)
    positions[labels[mask==0]]=np.flatnonzero(mask==0)
    base=image.copy()
    base[reveal]=image.reshape(-1,3)[positions[labels[reveal]]]
    dst=out/'assets'/'yeats'
    png(dst/f'yeats-{index+1:02}-foreground.png',np.dstack([image,soft]))
    png(dst/f'yeats-{index+1:02}-base.png',base)
    png(dst/f'yeats-{index+1:02}-reveal.png',np.uint8(reveal)*255)
    base=base.astype(np.float32)
    def draw(i):
        t=(1-math.cos(math.pi*i/max(1,count-1)))/2
        comp=shift(premult,t)+base*(1-shift(opacity,t)[...,None])
        comp=(source+(comp-source)*min(1,t*16)).clip(0,255).astype(np.uint8)
        zoom=1.035+(.07 if index in (0,5,6,8) else .045)*t
        cw,ch=width/zoom,height/zoom
        x=(sw-cw)/2+signs[index]*(width-cw)*.19*(2*t-1)
        y=(sh-ch)/2
        m=np.float32([[w/cw,0,-x*w/cw],[0,h/ch,-y*h/ch]])
        return cv.warpAffine(comp,m,(w,h),flags=cv.INTER_CUBIC)
    return draw

def finish(stem,title,segments,total,rows):
    wavefile=root/'motion-build/narration'/(stem+'.wav')
    manifest=out/(title+'.ffconcat')
    manifest.write_text('ffconcat version 1.0\n'+''.join(f"file {s.name}\n" for s in segments))
    dest=out/(title+'.mp4')
    run(*ff,'-f','concat','-safe','1','-i',str(manifest),'-i',str(wavefile),
        '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','160k','-movflags','+faststart',str(dest))
    streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(dest)]))['streams']
    v,a=streams
    with wave.open(str(wavefile),'rb') as wav:duration=wav.getnframes()/wav.getframerate()
    assert (v['width'],v['height'],int(v['nb_frames']))==(1280,720,total),v
    assert v['avg_frame_rate']=='24/1',v
    assert abs(float(a['duration'])-duration)<.025,a
    run(*ff,'-xerror','-i',str(dest),'-f','null','-')
    (out/(title+'.json')).write_text(json.dumps({'frames':total,'fps':24,'audio_seconds':duration,
        'wav_sha256':digest(wavefile),'output_sha256':digest(dest),'shots':rows},indent=2)+'\n')
    (out/(title+'.vtt')).write_bytes((wavefile.with_suffix('.vtt')).read_bytes())
    print(title,total,duration,flush=True)
    manifest.unlink()
    for segment in segments:segment.unlink()

def autumn():
    import zipfile
    with zipfile.ZipFile(root/'motion-delivery/v2/Motion-Paintings-Review-v2.zip') as z:
        plan=json.loads(z.read('To-Autumn-Reference-Animatic-timeline.json'))
    segments=[]
    for row in plan['timeline']:
        tag=Path(row['source']).stem
        count=row['end_frame_exclusive']-row['start_frame']
        segment=out/(f'autumn-{tag}.mp4')
        original=root/'motion-build/source'/row['source']
        assert digest(original)==row['sha256']
        if tag=='0042':
            run(*ff,'-i',str(root/'picture-delivery/Granary-Layered-Prototype.mp4'),'-map','0:v','-an',
                '-c:v','copy',str(segment))
        else:
            encode(segment,count,layer_shot(original,tag,count))
        segments.append(segment)
        print('Autumn shot',tag,count,flush=True)
    finish('To-Autumn-Ryan','To-Autumn-Motion-Painting',segments,plan['frames'],plan['timeline'])

def yeats():
    timing=json.loads((root/'motion-build/narration/The-Second-Coming-Emily-timing.json').read_text())
    total=math.ceil(timing['duration_ms']*24/1000)
    starts=[0]+[round(s['start_ms']*24/1000) for s in timing['phrases'][1:]]+[total]
    segments=[];rows=[]
    for i,img in enumerate(art_shots(a.art)):
        start,stop=starts[i:i+2]
        p=out/f'yeats-{i+1:02}.mp4'
        encode(p,stop-start,art_motion(img,stop-start,i))
        segments.append(p)
        rows.append(dict(frame_start=start,frame_end_exclusive=stop,first_line=timing['phrases'][i]['first_line'],
                         art=f'assets/yeats/yeats-{i+1:02}.png'))
        print('Yeats shot',i+1,stop-start,flush=True)
    finish('The-Second-Coming-Emily','The-Second-Coming-Motion-Painting',segments,total,rows)
if a.film in ("both","autumn"): autumn()
if a.film in ("both","yeats"): yeats()
