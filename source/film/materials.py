"""Generate original 2K candidate maps for the outstanding material families."""
import argparse
import json
import math
import shutil
from pathlib import Path
import cv2 as cv
import numpy as np

p=argparse.ArgumentParser()
p.add_argument('output',type=Path)
p.add_argument('verified_work',type=Path)
p.add_argument('--regenerate',nargs='*')
a=p.parse_args()
a.output.mkdir(parents=True,exist_ok=True)
cv.setNumThreads(2)
N=2048
Y,X=np.mgrid[:N,:N].astype(np.float32)/N
TAU=2*math.pi
families={
 'A02':('furrow_plowed_soil','#684737','#B68B63',2,2,.10,.88),
 'A03':('stubble_field_ground','#77553E','#C5A670',2,2,.028,.91),
 'B04':('golden_wheat_canopy','#8B713B','#EFD082',1,1,.028,.84),
 'B05':('wildflower_cluster_atlas',None,None,1,1,.002,.79),
 'B07':('grape_vine_foliage','#445A35','#85924C',1,1,.010,.77),
 'B08':('mossy_apple_bark','#554039','#A88361',.5,1,.012,.90),
 'C09':('thatched_roof_straw','#82633C','#DAB969',2,2,.034,.91),
 'C11':('cottage_plaster_wattle','#AC9175','#E7DBC0',2,2,.004,.92),
 'C12':('granary_floorboards','#694731','#B38C60',2,2,.006,.82),
 'C13':('woven_wicker_basketry','#79532E','#CDA770',.35,.35,.004,.84),
 'C14':('burlap_grain_sack','#8D7757','#BDA484',.25,.25,.0015,.92),
 'D15':('morning_mist_gradient',None,None,1,1,0,0),
 'D16':('barred_twilight_clouds',None,None,1,1,0,0),
 'D17':('light_shaft_godray',None,None,1,1,0,0),
}
def png(path,array):
    assert cv.imwrite(str(path),array,[cv.IMWRITE_PNG_COMPRESSION,3]),path
def srgb(hexstring):
    return np.asarray([int(hexstring[i:i+2],16) for i in (5,3,1)],np.float32)
def grain(rng,cols,rows):
    # Periodic interpolated noise. Border neighbors are ordinary samples in
    # the same lattice, so wrap derivatives need no forced equality.
    grid=rng.random((rows,cols),dtype=np.float32)
    u=(X*cols).astype(np.float32);v=(Y*rows).astype(np.float32)
    col=u.astype(np.int32);row=v.astype(np.int32)
    fx=u-col;fy=v-row
    fx=fx*fx*(3-2*fx);fy=fy*fy*(3-2*fy)
    left=grid[row,col]*(1-fy)+grid[(row+1)%rows,col]*fy
    right=grid[row,(col+1)%cols]*(1-fy)+grid[(row+1)%rows,(col+1)%cols]*fy
    return (left*(1-fx)+right*fx).astype(np.float32)
def dist(x):return np.abs((x+.5)%1-.5)
def measure_seam(image):
    v=image.astype(np.float32)
    return [
        float(np.mean(np.abs(np.take(v,0,axis=axis)-np.take(v,-1,axis=axis)))/
              max(1,float(np.mean(np.abs(np.diff(v,axis=axis))))))
        for axis in (1,0)]
def surface(code,rng):
    coarse=grain(rng,13,11); fine=grain(rng,75,61)
    fibres=grain(rng,145,24); sweep=grain(rng,24,105)
    if code=='A02':
        topology=.5+.5*np.cos(TAU*(6*X+.16*np.sin(TAU*(Y+.35*coarse))))
        structure=.77*topology+.18*coarse+.05*fine
        pigment=.48*coarse+.31*fine+.21*topology
    elif code=='A03':
        structure=.64*coarse+.25*fine+.11*sweep
        chips=np.clip((fibres-.77)*4,0,1)
        pigment=.47*coarse+.25*fine+.28*chips
    elif code=='B04':
        heads=np.clip((grain(rng,36,16)-.41)*1.8,0,1)
        structure=.69*heads+.23*coarse+.08*fibres
        pigment=.62*heads+.17*coarse+.21*fine
    elif code=='B07':
        leaves=grain(rng,30,26)
        fruit=np.clip((grain(rng,11,14)-.71)*3.1,0,1)
        structure=.66*leaves+.24*fruit+.10*fine
        pigment=.71*leaves+.19*coarse+.10*fine
        return structure,pigment,fibres,fruit,'#755382'
    elif code=='B08':
        fissure=np.clip(dist(33*X+.50*grain(rng,9,4))*4.2,0,1)
        moss=np.clip((coarse-.56)*3,0,1)
        structure=.66*fissure+.26*fibres+.08*fine
        pigment=.57*fissure+.29*fibres+.14*coarse
        return structure,pigment,fibres,moss,'#81934D'
    elif code=='C09':
        phase=5*Y+.13*np.sin(TAU*6*X)+.10*coarse
        course=(.5+.5*np.cos(TAU*phase))**1.15
        structure=.65*course+.29*fibres+.06*fine
        pigment=.32*course+.58*fibres+.10*coarse
    elif code=='C11':
        marks=grain(rng,12,35)
        structure=.58*marks+.31*coarse+.11*fine
        pigment=.62*coarse+.24*marks+.14*fine
    elif code=='C12':
        plank=(8*X+.37)%1
        joins=np.clip(dist(plank)*35,0,1)
        grooves=grain(rng,132,5)
        board=grain(rng,8,3)
        structure=.52*joins+.36*grooves+.12*fine
        pigment=.24*joins+.53*grooves+.23*board
    else:
        weave=16 if code=='C13' else 48
        warp=np.cos(TAU*(X*weave+.06*coarse))**4
        weft=np.cos(TAU*(Y*weave+.06*coarse))**4
        over=.5+.5*np.cos(TAU*X*weave)*np.cos(TAU*Y*weave)
        structure=.81*np.maximum(warp*(.53+.47*over),weft*(1-.47*over))+.19*fine
        pigment=.60*structure+.29*coarse+.11*fine
    return structure,pigment,fibres,None,None
def make_surface(dst,code,data,rng):
    name,lo,hi,mx,my,amp,rough=data
    z,color,brush,accent,accent_color=surface(code,rng)
    height_m=amp*z+.00024*(brush-.5)
    color=np.clip(color*.94+.05*(brush-.5)+.03,0,1)[...,None]
    bc=srgb(lo)*(1-color)+srgb(hi)*color
    if accent is not None:
        weight=accent[...,None]*.83
        bc=bc*(1-weight)+srgb(accent_color)*weight
        png(dst/'ACCENT.png',np.uint8(np.rint(accent*255)))
    bc=np.uint8(np.rint(np.clip(bc,0,255)))
    dx=(np.roll(height_m,-1,1)-np.roll(height_m,1,1))/(2*mx/N)
    dy=(np.roll(height_m,-1,0)-np.roll(height_m,1,0))/(2*my/N)
    normal=np.stack([-dx,dy,np.ones_like(dx)],axis=-1)
    normal/=np.linalg.norm(normal,axis=2,keepdims=True)
    packed=np.uint8(np.rint((normal[...,::-1]*.5+.5)*255))
    R=np.uint8(np.rint(np.clip(rough+.09*(grain(rng,18,21)-.5),0,1)*255))
    height=np.uint16(np.rint(np.clip(height_m/amp,0,1)*65535))
    hp=np.uint16(np.rint(brush*65535))
    for file,arr in (('BC',bc),('N_GL',packed),('R',R),('H',height),('HP',hp)):
        png(dst/(file+'.png'),arr)
    assert np.max(np.abs(np.linalg.norm(packed.astype(np.float32)/127.5-1,axis=2)-1))<.012
    return dict(kind='repeat_xy',tile_m=[mx,my],height_m=amp,paint_height_m=.00024,
                seam_gradient_ratio=measure_seam(bc),height_seam_gradient_ratio=measure_seam(height),
                roughness_range=[float(R.min()/255),float(R.max()/255)])
def sprite_atlas(dst,code,rng):
    atlas=np.zeros((N,N,4),np.uint8)
    cell=512
    sprites=[]
    def clr(h):return tuple(map(int,srgb(h)))+(255,)
    foliage=clr('#697F44')
    for i in range(16):
        sprite=np.zeros((cell,cell,4),np.uint8)
        bend=int(rng.integers(-49,50))
        tx=256+bend
        if code in ('B04','B05'):
            cv.line(sprite,(256,448),(tx,154),foliage,6,cv.LINE_AA)
            for side,height in ((1,348),(-1,294),(1,238)):
                cv.ellipse(sprite,(253+side*32,height),(36,9),-30*side,0,360,foliage,-1,cv.LINE_AA)
        if code=='B04':
            for t in range(9):
                x=tx+int((t-5)*bend*.02); y=155-8*t
                for sign in [-1,1]:
                    cv.ellipse(sprite,(x+sign*9,y),(14,7),-42*sign,0,360,clr('#D8AB53'),-1,cv.LINE_AA)
                    cv.line(sprite,(x,y),(x+16*sign,y-30),clr('#CDA45A'),1,cv.LINE_AA)
        elif code=='B05':
            colors=['#CC4938','#6B83C7','#F0BE4D','#EEE2BF']
            for j in range(7+i%4):
                angle=TAU*j/(7+i%4)
                pt=(tx+int(35*math.cos(angle)),148+int(30*math.sin(angle)))
                cv.ellipse(sprite,pt,(26,15),angle*180/math.pi,0,360,clr(colors[i//4]),-1,cv.LINE_AA)
            cv.circle(sprite,(tx,148),14,clr('#AA793C'),-1,cv.LINE_AA)
        elif code=='B07':
            if i<12:
                cv.line(sprite,(155,70),(tx,380),foliage,7,cv.LINE_AA)
                for j in range(6):
                    side=(-1)**j
                    x=tx+side*int(rng.integers(44,86)); y=115+j*43
                    cv.ellipse(sprite,(x,y),(57,29),29*side,0,360,foliage,-1,cv.LINE_AA)
            if i>=8:
                for row in range(5):
                    for j in range(5-row):
                        x=tx+(2*j-(4-row))*17+int(rng.integers(-5,6))
                        y=194+row*28+int(rng.integers(-4,5))
                        cv.circle(sprite,(x,y),20,clr('#78527D' if j%2 else '#906A8F'),-1,cv.LINE_AA)
        else:
            for j in range(55):
                x=int(rng.integers(60,453))
                y=int(rng.integers(145,205))
                cv.line(sprite,(x,y),(x+int(rng.integers(-15,16)),y+int(rng.integers(55,154))),
                        clr('#B18944' if j%3 else '#DEC07A'),int(rng.integers(2,9)),cv.LINE_AA)
        alpha=sprite[...,3]
        assert np.any(alpha) and not np.any(alpha[:16]) and not np.any(alpha[-16:]) and not np.any(alpha[:,:16]) and not np.any(alpha[:,-16:])
        _,labels=cv.distanceTransformWithLabels(255-np.uint8(alpha>0)*255,cv.DIST_L2,5,labelType=cv.DIST_LABEL_PIXEL)
        solid=alpha>0
        positions=np.zeros(int(labels.max())+1,np.int32)
        positions[labels[solid]]=np.flatnonzero(solid)
        colors=sprite[...,:3].copy().reshape(-1,3)
        sprite[~solid,:3]=colors[positions[labels[~solid]]]
        row,col=divmod(i,4)
        atlas[row*cell:(row+1)*cell,col*cell:(col+1)*cell]=sprite
        sprites.append(dict(cell=i,uv_rect_px=[col*cell,row*cell,cell,cell],pivot=[.5,.875]))
    png(dst/'SPRITES.png',atlas)
    png(dst/'A.png',atlas[...,3])
    return dict(layout=[4,4],alpha='straight',minimum_clear_gutter_pixels=16,sprites=sprites)
def atmosphere(dst,code,rng):
    noise=grain(rng,10,21)
    if code=='D15':
        density=np.exp(-((Y-.55)/.225)**2)*(.48+.45*noise)
        tint=[202,202,173]
    elif code=='D16':
        band=(.5+.5*np.sin(TAU*(5*Y+.45*grain(rng,9,8))))**2
        density=band*(.35+.55*noise)
        tint=[157,153,230]
    else:
        density=np.exp(-((X-.66+.36*Y)/(.045+.1*Y))**2)*(.49+.30*noise)
        tint=[172,222,255]
    fade=np.sin(np.pi*Y)**2
    if code=='D17':
        fade*=np.sin(np.pi*X)**2
    mask=np.uint8(np.rint(np.clip(density*fade,0,1)*255))
    color=np.zeros((N,N,3),np.uint8)
    color[:]=tint
    png(dst/'DENSITY.png',mask)
    png(dst/'TINT.png',color)
    return dict(kind='density',wrap='x only' if code=='D16' else 'clamp')
report={}
tiles=[]
for i,(code,data) in enumerate(families.items()):
    dst=a.output/(code+'-'+data[0])
    dst.mkdir(exist_ok=True)
    seed=41042+i
    rng=np.random.default_rng(seed)
    meta=dict(id=code,material=data[0],seed=seed,resolution=[N,N],
              status='2K runtime candidate',generator='deterministic procedural source')
    if a.regenerate is not None and code not in a.regenerate:
        meta=json.loads((dst/'metadata.json').read_text())
    else:
        if code.startswith('D'):
            meta.update(atmosphere(dst,code,rng))
        elif code=='B05':
            meta.update(dict(kind='cutout',atlas=sprite_atlas(dst,code,rng)))
        else:
            meta.update(make_surface(dst,code,data,rng))
            if code in ('B04','B07','C09'):
                meta['atlas']=sprite_atlas(dst,code,rng)
        (dst/'metadata.json').write_text(json.dumps(meta,indent=2)+'\n')
    show=next(p for p in (dst/'BC.png',dst/'SPRITES.png',dst/'DENSITY.png') if p.is_file())
    image=cv.imread(str(show))
    thumb=cv.resize(image,(236,236),interpolation=cv.INTER_AREA)
    tile=np.full((265,236,3),35,np.uint8)
    tile[:236]=thumb
    cv.putText(tile,code+' '+data[0][:23],(5,254),cv.FONT_HERSHEY_SIMPLEX,.40,(240,240,240),1,cv.LINE_AA)
    tiles.append(tile)
    report[code]=meta
    print(code,data[0],flush=True)

if a.regenerate is None:
    for label in ('ground_A','ground_B','foliage_AI_E009','timber_D','timber_E'):
        original=a.verified_work/'alternatives'/label/'prototypes'
        assert original.is_dir()
        shutil.copytree(original,a.output/'verified-selections'/label)
    for label,relative in [('foliage-mips','mips/e009_foliage_AI'),('timber-bc5','compression/e005')]:
        original=a.verified_work/relative
        assert original.is_dir()
        shutil.copytree(original,a.output/'verified-selections'/label)
    linen=a.verified_work/'foundation/linen_H_4K.png'
    shutil.copyfile(linen,a.output/'verified-selections'/linen.name)
while len(tiles)%4:
    tiles.append(np.full_like(tiles[-1],35))
png(a.output/'Candidate-Contact-Sheet.png',np.vstack([np.hstack(tiles[i:i+4]) for i in range(0,len(tiles),4)]))
(a.output/'material-catalog.json').write_text(json.dumps(report,indent=2)+'\n')
