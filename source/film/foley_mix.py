"""Original, deterministic sound design for the two 720p motion paintings."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess as sp
import sys
import wave

import numpy as np
from scipy import signal

SR=48000
OUT=Path('foley-delivery')
OUT.mkdir(exist_ok=True)
FF=['ffmpeg','-nostdin','-v','error','-y']
P=Path('particle-delivery')
N=Path('motion-build/narration')
FILMS={
    'autumn':('To-Autumn','To-Autumn-Ryan',[
        ('Orchard breeze and distant birds','light',[(.62,'birds',-.55),(3.9,'leaves',.28)]),
        ('Garden breeze and leaf rustle','garden',[(1.8,'leaves',-.50),(5.2,'birds',.58),(9.1,'leaves',.34),(13.8,'birds',-.29),(18.1,'leaves',.34),(22.7,'leaves',-.32)]),
        ('Granary room tone, straw handling and timber','barn',[(.8,'wood',-.45),(2.2,'straw',.55),(3.0,'straw',.48),(5.4,'wood',-.4),(6.9,'straw',.47),(8.6,'straw',.35)]),
        ('Harvest field wind and chaff','field',[(1.3,'straw',.42),(4.6,'leaves',-.34),(7.3,'straw',-.52),(10.5,'birds',-.42),(13.2,'straw',.58),(17.1,'straw',-.25)]),
        ('Evening field with insects, distant birds and stubble','evening',[(2.2,'straw',.36),(6.1,'birds',-.48),(11.4,'leaves',.52),(16.7,'birds',.4),(20.1,'straw',-.55),(23.3,'birds',.45),(27.8,'straw',.29),(30.9,'birds',-.31)]),
    ]),
    'yeats':('The-Second-Coming','The-Second-Coming-Emily',[
        ('Moor wind, cloak and falcon wingbeats','moor',[(.57,'cloth',-.55),(1.05,'wings',.61),(2.72,'cloth',-.45),(3.8,'wings',.7)]),
        ('Wind, stone fracture and scattered grit','rift',[(.52,'stone',-.22),(1.28,'grit',.37),(2.4,'grit',-.28)]),
        ('Advancing flood, breaking crests and foam','surf',[(.22,'wave',.42),(2.58,'wave',.04),(5,'wave',-.31),(7.21,'wave',.33)]),
        ('Moor wind and distant movement','moor',[(.7,'cloth',-.45),(2.1,'grit',.46),(3.7,'cloth',.35),(5.55,'grit',-.55)]),
        ('Open horizon with a low wind','still',[(3.06,'grit',-.48)]),
        ('Desert wind and sand passing the foreground','sand',[(.94,'grit',.65),(3.27,'grit',.12),(5.52,'grit',-.51),(8.01,'grit',-.65)]),
        ('Sand, desert bird calls and wingbeats','sand',[(.9,'desertbird',-.57),(2.4,'wings',-.31),(4.31,'grit',.38),(6.27,'desertbird',.53),(9.61,'wings',.45),(11.49,'grit',-.54)]),
        ('Stone-room tone and rocking cradle creaks','room',[(.74,'rock',-.11),(1.65,'rock',.1),(2.64,'rock',-.09),(3.84,'rock',.1),(5.08,'rock',-.07),(6.45,'rock',.06)]),
        ('Night wind, heavy footfalls and disturbed grit','night',[(.71,'step',-.55),(1.87,'step',-.4),(3.08,'step',-.24),(4.57,'step',-.03),(6.02,'step',.18),(7.18,'grit',.31)]),
    ]),
}
# Sound units use RMS amplitude internally, then receive a film-wide loudness budget.
BEDS={
 'light':[(90,580,.009),(530,3300,.006)],
 'garden':[(110,710,.009),(700,4100,.007)],
 'barn':[(55,290,.006),(310,1040,.003),(1700,4500,.0018)],
 'field':[(90,880,.010),(850,4900,.007)],
 'evening':[(85,505,.008),(580,2100,.005),(2100,6000,.0032)],
 'moor':[(50,420,.013),(460,2100,.007),(1600,3900,.0035)],
 'rift':[(44,240,.013),(260,920,.006)],
 'surf':[(45,265,.021),(300,1450,.011),(1350,5100,.010)],
 'still':[(78,470,.006),(700,1780,.0026)],
 'sand':[(75,600,.009),(770,3800,.009),(1100,5900,.004)],
 'room':[(48,245,.005),(270,940,.0038)],
 'night':[(43,260,.011),(350,1250,.005)],
}

def gain(x):return 10**(x/20)
def rms(x):return math.sqrt(float(np.mean(np.square(x,dtype=np.float64))))
def db(x):return round(20*math.log10(max(1e-10,float(x))),2)
def tt(n):return np.arange(n,dtype=np.float32)/SR
def noise(rng,n,low,high):
    white=rng.standard_normal(n,dtype=np.float32)
    sos=signal.butter(2,(low,high),btype='bandpass',fs=SR,output='sos').astype(np.float32)
    y=signal.sosfilt(sos,white)
    return y/max(rms(y),1e-8)
def envelope(t,attack,release):
    return np.minimum(1,t/attack)**1.25*np.exp(-t/release)
def add_limited(out,sample,start):
    a=max(0,start)
    b=min(len(out),start+len(sample))
    if b>a:out[a:b]+=sample[a-start:b-start]
def stereo(x,pan):
    angle=(pan+1)*math.pi/4
    return x[:,None]*np.asarray([math.cos(angle),math.sin(angle)],np.float32)
def ambience(style,n,rng):
    t=tt(n)
    bed=np.zeros((n,2),np.float32)
    for i,(lo,hi,amp) in enumerate(BEDS[style]):
        mono=noise(rng,n,lo,hi)
        side=noise(rng,n,lo,hi)
        phase=rng.uniform(0,math.tau)
        swells=.78+.26*np.sin(t*(.57+i*.31)+phase)+.13*np.sin(t*(1.71+i*.2)+phase)
        if style=='surf':
            swells*=.62+.55*np.sin(t*1.24+phase)**2
        bed[:,0]+=(mono+.35*side)*swells*amp
        bed[:,1]+=(mono-.35*side)*swells*amp
    if style=='evening':
        for j in range(4):
            f=3500+390*j
            burst=np.maximum(0,np.sin(t*(7.2+.31*j)+1.1*j))**8
            spatial=stereo(np.sin(2*np.pi*f*t)*burst*.0018,(j-1.5)*.39)
            bed+=spatial
    return bed

def event(kind,rng):
    secs={'birds':1.23,'desertbird':.84,'leaves':1.38,'straw':.88,'wood':.76,'rock':.68,
          'cloth':1.06,'wings':.72,'stone':1.47,'grit':1.05,'wave':2.75,'step':.66}[kind]
    t=tt(round(secs*SR))
    if kind in ('birds','desertbird'):
        y=np.zeros(len(t),np.float32)
        starts=[0,.18,.37,.58] if kind=='birds' else [0,.31]
        for j,s in enumerate(starts):
            u=t-s
            mask=(u>0)&(u<.15 if kind=='birds' else u<.26)
            a=u[mask]
            f0=rng.uniform(2100,3220) if kind=='birds' else rng.uniform(680,1090)
            glide=rng.uniform(-4300,3600)
            ph=2*np.pi*(f0*a+.5*glide*a*a+19*np.sin(38*a))
            if kind=='birds':
                ph=2*np.pi*(f0*a+.5*glide*a*a+.18*np.sin(47*a))
            tone=np.sin(ph)+.15*np.sin(2*ph)
            y[mask]=tone*envelope(a,.015,.047 if kind=='birds' else .092)*(.018 if kind=='birds' else .014)
    elif kind in ('wood','rock'):
        f=rng.uniform(215,290)
        phi=2*np.pi*(f*t+80*t*t+.09*np.sin(68*t))
        tone=(np.sin(phi)+.29*np.sin(2.12*phi)+.15*np.sin(3.05*phi))
        rough=noise(rng,len(t),500,3100)
        y=(tone*.013+rough*.011)*envelope(t,.046,.15)*(.61+.39*np.cos(39*t)**2)
    elif kind in ('step','stone'):
        thump=noise(rng,len(t),48,157)*envelope(t,.012,.127)
        top=noise(rng,len(t),330,3100)*envelope(t,.008,.054)
        low_sine=np.sin(2*np.pi*(81*t-35*t*t))*np.exp(-t*24)
        y=.038*thump+.018*top+.014*low_sine*np.minimum(1,t/.008)
        if kind=='stone':
            y+=.014*noise(rng,len(t),620,4100)*envelope(t,.17,.27)*(np.sin(71*t)**10)
    elif kind=='wave':
        rumble=noise(rng,len(t),48,410)
        spray=noise(rng,len(t),720,6500)
        y=.044*rumble*envelope(t,.53,.91)+.033*spray*envelope(t,.32,.72)
    else:
        bands={'leaves':(520,6100,.019,.07,.29),'straw':(820,7100,.023,.032,.14),
               'cloth':(130,1320,.021,.084,.28),'wings':(230,2050,.025,.025,.18),
               'grit':(680,5300,.018,.06,.25)}
        lo,hi,amp,att,rel=bands[kind]
        y=noise(rng,len(t),lo,hi)*amp*envelope(t,att,rel)
        y*=.36+.64*np.sin(t*(18 if kind=='cloth' else 45)+.36)**4
    fade=np.minimum(1,(secs-t)/.04).clip(0,1)
    return (y*fade).astype(np.float32)

def wav_read(path):
    with wave.open(str(path),'rb') as f:
        assert f.getframerate()==SR and f.getsampwidth()==2 and f.getnchannels()==1
        return np.frombuffer(f.readframes(f.getnframes()),'<i2').astype(np.float32)/32768
def wav_write(path,arr):
    with wave.open(str(path),'wb') as f:
        f.setparams((2,2,SR,0,'NONE','not compressed'))
        f.writeframes(np.rint(arr.clip(-1,.9999695)*32768).astype('<i2').tobytes())
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def info(path):
    return json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)]))['streams']
def picture_hash(path):
    return sp.check_output(['ffmpeg','-v','error','-i',str(path),'-map','0:v:0','-c','copy','-f','hash',
                            '-hash','sha256','-'],text=True).strip()

def build(key):
    name,voice,cues=FILMS[key]
    source=P/(name+'-Animated-Particles.mp4')
    source_report=json.loads(source.with_suffix('.json').read_text())
    assert digest(source)==source_report['output_sha256']
    master=N/(voice+'.wav')
    spoken=wav_read(master)
    assert len(cues)==len(source_report['cut_ranges'])
    decoded=np.frombuffer(sp.check_output([*FF,'-i',str(source),'-map','0:a:0','-f','s16le','-']),'<i2')
    assert abs(len(decoded)-len(spoken))<1100
    a=spoken[SR:SR*3]
    b=decoded[SR:SR*3]
    assert np.corrcoef(a,b)[0,1]>.98, 'Narration master is misaligned'
    bed=np.zeros((len(spoken),2),np.float32)
    spot=np.zeros_like(bed)
    rng=np.random.default_rng(77415 if key=='autumn' else 15940)
    notes=[]
    for shot,((start,stop),(label,style,events)) in enumerate(zip(source_report['cut_ranges'],cues)):
        s,e=start*2000,min(stop*2000,len(spoken))
        lead=0 if shot==0 else min(10000,s)
        tail=0 if shot==len(cues)-1 else min(10000,len(spoken)-e)
        s0,e0=s-lead,e+tail
        room=ambience(style,e0-s0,rng)
        fadein=min(lead*2 if lead else 12000,len(room)//2)
        fadeout=min(tail*2 if tail else 30000,len(room)//2)
        room[:fadein]*=np.linspace(0,1,fadein,dtype=np.float32)[:,None]
        room[-fadeout:]*=np.linspace(1,0,fadeout,dtype=np.float32)[:,None]
        bed[s0:e0]+=room
        record=[]
        for when,kind,pan in events:
            sample=stereo(event(kind,rng),pan)
            frame=s+round(when*SR)
            assert s<=frame<e
            sample=sample[:e-frame].copy()
            last=min(600,len(sample))
            sample[-last:]*=np.linspace(1,0,last,dtype=np.float32)[:,None]
            add_limited(spot,sample,frame)
            if style in ('barn','room'):
                add_limited(spot,sample[:,::-1]*.13,frame+round(SR*.064))
                add_limited(spot,sample*.07,frame+round(SR*.128))
            record.append(dict(at_seconds=round(frame/SR,3),sound=kind,pan=pan))
        notes.append(dict(shot=shot+1,start_seconds=round(s/SR,3),end_seconds=round(e/SR,3),bed=label,cues=record))
    foley=bed+spot
    # Duck ambience only. A slow release leaves the speech envelope smooth.
    block=480
    frames=math.ceil(len(spoken)/block)
    padded=np.pad(spoken,(0,frames*block-len(spoken))).reshape(frames,block)
    level=np.sqrt(np.mean(padded*padded,axis=1))
    want=1-.52*np.clip((level-.008)/.048,0,1)
    d=np.empty_like(want)
    current=1.
    for i,target in enumerate(want):
        current+=(target-current)*(.48 if target<current else .045)
        d[i]=current
    duck=np.interp(np.arange(len(spoken)),np.arange(frames)*block+block/2,d).astype(np.float32)
    foley*=duck[:,None]
    speaking=np.repeat(level>.020,block)[:len(spoken)]
    assert any(speaking)
    # Aim for about 19 dB below active narration, including all foreground events.
    foley*=rms(spoken[speaking])*gain(-19)/rms(foley[speaking])
    foley=.13*np.tanh(foley/.13)
    mix=spoken[:,None]+foley
    assert np.max(np.abs(mix))>0
    scale=min(1.,gain(-2.0)/float(np.max(np.abs(mix))))
    mix*=scale
    foley*=scale
    stem=OUT/(name+'-Foley-Stem.flac')
    mix_wav=OUT/(name+'-stereo-mix.wav')
    temp_stem=OUT/(name+'-foley-temp.wav')
    wav_write(mix_wav,mix)
    wav_write(temp_stem,foley)
    sp.run([*FF,'-i',str(temp_stem),'-c:a','flac',str(stem)],check=True)
    temp_stem.unlink()
    result=OUT/(name+'-Foley-Mix.mp4')
    sp.run([*FF,'-i',str(source),'-i',str(mix_wav),'-map','0:v:0','-map','1:a:0',
            '-c:v','copy','-c:a','aac','-b:a','224k','-movflags','+faststart',str(result)],check=True)
    mix_wav.unlink()
    v,a=info(result)
    assert (v['width'],v['height'],v['avg_frame_rate'],int(v['nb_frames']))==(1280,720,'24/1',source_report['frames'])
    assert a['channels']==2 and a['sample_rate']=='48000' and a['start_time']=='0.000000'
    assert abs(float(a['duration'])-len(spoken)/SR)<=.002
    assert picture_hash(source)==picture_hash(result)
    sp.run([*FF,'-xerror','-i',str(result),'-f','null','-'],check=True)
    # Read back the final AAC with EBU R128 true-peak measurement.
    proc=sp.run(['ffmpeg','-nostdin','-hide_banner','-i',str(result),'-vn','-af',
                 'loudnorm=I=-18:TP=-1.0:LRA=11:print_format=json','-f','null','-'],
                 capture_output=True,text=True,check=True)
    loud=json.loads(proc.stderr[proc.stderr.rfind('{'):proc.stderr.rfind('}')+1])
    assert float(loud['input_tp'])<=-1.0,loud
    shutil.copyfile(source.with_suffix('.vtt'),result.with_suffix('.vtt'))
    assert source.with_suffix('.vtt').read_bytes()==result.with_suffix('.vtt').read_bytes()
    qc={'video_sha256':digest(result),'picture_stream_identical':True,'captions_identical':True,
        'narration_source':master.name,'narration_sha256':digest(master),'mix_sample_count':len(mix),
        'narration_gain_db':db(scale),'foley_relative_to_narration_active_db':db(rms(foley[speaking])/rms(spoken[speaking]*scale)),
        'integrated_lufs':float(loud['input_i']),'true_peak_dbtp':float(loud['input_tp']),
        'foley_stem_sha256':digest(stem),'cues':notes}
    result.with_suffix('.json').write_text(json.dumps(qc,indent=2)+'\n')
    print(name,qc['integrated_lufs'],qc['true_peak_dbtp'],qc['foley_relative_to_narration_active_db'],flush=True)

if __name__=='__main__':
    build(sys.argv[1])
