"""Split the approved Foley mix into synchronized, editable playback stems."""
import hashlib,json,math
from pathlib import Path
import shutil
import subprocess as sp

import numpy as np
from foley_mix import SR, FF, FILMS, N, P, ambience, event, stereo, add_limited, wav_read, rms, gain, wav_write

OUT=Path('poem-player/assets')
keys=('ambience','movement','wildlife','water','impacts')
groups=dict(birds='wildlife',desertbird='wildlife',wings='wildlife',wave='water',
            wood='impacts',rock='impacts',step='impacts',stone='impacts')

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def make(key):
    title,voice,plan=FILMS[key]
    meta=json.loads((P/(title+'-Animated-Particles.json')).read_text())
    approved=Path('foley-delivery')/(title+'-Foley-Mix.mp4')
    qc=json.loads(approved.with_suffix('.json').read_text())
    voice_path=N/(voice+'.wav')
    assert sha(approved)==qc['video_sha256'] and sha(voice_path)==qc['narration_sha256']
    speech=wav_read(voice_path)
    cat={name:np.zeros((len(speech),2),np.float32) for name in keys}
    rng=np.random.default_rng(77415 if key=='autumn' else 15940)
    for (start,stop),(_,style,events) in zip(meta['cut_ranges'],plan):
        s,e=start*2000,min(stop*2000,len(speech))
        lead=min(10000,s)
        tail=min(10000,len(speech)-e)
        s0,e0=s-lead,e+tail
        room=ambience(style,e0-s0,rng)
        fadein=min(lead*2 if lead else 12000,len(room)//2)
        fadeout=min(tail*2 if tail else 30000,len(room)//2)
        room[:fadein]*=np.linspace(0,1,fadein,dtype=np.float32)[:,None]
        room[-fadeout:]*=np.linspace(1,0,fadeout,dtype=np.float32)[:,None]
        cat['water' if style=='surf' else 'ambience'][s0:e0]+=room
        for when,kind,pan in events:
            sample=stereo(event(kind,rng),pan)
            frame=s+round(when*SR)
            sample=sample[:e-frame].copy()
            last=min(600,len(sample))
            sample[-last:]*=np.linspace(1,0,last,dtype=np.float32)[:,None]
            target=cat[groups.get(kind,'movement')]
            add_limited(target,sample,frame)
            if style in ('barn','room'):
                add_limited(target,sample[:,::-1]*.13,frame+round(SR*.064))
                add_limited(target,sample*.07,frame+round(SR*.128))
    block=480
    frames=math.ceil(len(speech)/block)
    p=np.pad(speech,(0,frames*block-len(speech))).reshape(frames,block)
    level=np.sqrt(np.mean(p*p,axis=1))
    want=1-.52*np.clip((level-.008)/.048,0,1)
    dec=np.empty_like(want)
    current=1.
    for i,target in enumerate(want):
        current+=(target-current)*(.48 if target<current else .045)
        dec[i]=current
    duck=np.interp(np.arange(len(speech)),np.arange(frames)*block+block/2,dec).astype(np.float32)
    active=np.repeat(level>.020,block)[:len(speech)]
    foley=sum(cat.values())*duck[:,None]
    normal=rms(speech[active])*gain(-19)/rms(foley[active])
    foley*=normal
    limited=.13*np.tanh(foley/.13)
    limiter=np.divide(limited,foley,out=np.ones_like(foley),where=np.abs(foley)>1e-12)
    master=min(1.,gain(-2.0)/float(np.max(np.abs(speech[:,None]+limited))))
    reference=np.rint((limited*master).clip(-1,.9999695)*32768).astype('<i2')
    old_stem=approved.with_name(title+'-Foley-Stem.flac')
    samples=np.frombuffer(sp.check_output([*FF,'-i',str(old_stem),'-f','s16le','-']),'<i2').reshape(-1,2)
    assert samples.shape==reference.shape
    assert np.max(np.abs(samples.astype(np.int32)-reference))<=2
    target=OUT/key
    target.mkdir(parents=True,exist_ok=True)
    # Keep the approved muxed audio as a native fallback when Web Audio fails.
    shutil.copyfile(approved,target/'film.mp4')
    shutil.copyfile(approved.with_suffix('.vtt'),target/'captions.vtt')
    layers={}
    for name,stream in [('narration',np.repeat((speech*master)[:,None],2,1)),*
                        ((name,stream*(duck*normal*master)[:,None]*limiter) for name,stream in cat.items())]:
        if not np.any(stream):continue
        scratch=target/'scratch.wav'
        wav_write(scratch,stream)
        path=target/(name+'.flac')
        sp.run([*FF,'-i',str(scratch),'-c:a','flac',str(path)],check=True)
        scratch.unlink()
        layers[name]=str(path.relative_to(OUT.parent))
    return {'video':f'assets/{key}/film.mp4','captions':f'assets/{key}/captions.vtt','stems':layers,
            'samples':len(speech),'sampleRate':SR,'original_assigned_mix_verified':True}

if __name__=='__main__':
    result={key:make(key) for key in FILMS}
    (OUT/'manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    print({key:list(value['stems']) for key,value in result.items()})
