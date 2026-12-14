"""Cross-check the cut lists, untouched WAVs, and delivered timings."""
import json,subprocess,wave,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from io import BytesIO

root=Path.cwd()
out=root/'film-work/output'
pairs=[('To-Autumn-Motion-Painting','To-Autumn-Ryan',2258,5),
       ('The-Second-Coming-Motion-Painting','The-Second-Coming-Emily',1683,9)]
for title,stem,frames,shots in pairs:
    file=out/(title+'.mp4')
    result=json.loads((out/(title+'.json')).read_text())
    assert result['frames']==frames and len(result['shots'])==shots
    timing=json.loads((root/'motion-build/narration'/(stem+'-timing.json')).read_text())
    plan=result['shots']
    for index,row in enumerate(plan):
        actual=row.get('start_frame',row.get('frame_start'))
        stop=row.get('end_frame_exclusive',row.get('frame_end_exclusive'))
        first=row.get('trigger_line',row.get('first_line'))
        if index:
            cue=next(q['start_ms'] for q in timing['phrases'] if q['first_line']==first)
            assert abs(actual*1000/24-cue)<=1000/48
        else:
            assert actual==0
        if index+1<len(plan):
            following=plan[index+1]
            assert stop==following.get('start_frame',following.get('frame_start'))
        else:
            assert stop==frames
    with wave.open(str(root/'motion-build/narration'/(stem+'.wav')),'rb') as wav:
        assert wav.getframerate()==48000 and wav.getnchannels()==1
        reference=np.frombuffer(wav.readframes(wav.getnframes()),'<i2')
    decoded=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(file),
        '-map','0:a:0','-ac','1','-ar','48000','-f','s16le','-']),'<i2')
    assert abs(len(decoded)-len(reference))<=1024
    n=min(len(reference),len(decoded))
    correlations=[]
    for pos in range(3*48000,n-48000,9*48000):
        qa=reference[pos:pos+24000]
        qb=decoded[pos:pos+24000]
        if qa.std()>100:correlations.append(float(np.corrcoef(qa,qb)[0,1]))
    assert correlations and min(correlations)>.94
    with zipfile.ZipFile(root/'autumn-voices/rendered/Keats-and-Yeats-Narration.zip') as archive:
        assert (out/(title+'.vtt')).read_bytes()==archive.read(stem+'.vtt')
    verification={'frame_count':frames,'shots':shots,'narration_samples':len(reference),
                  'minimum_audio_correlation':min(correlations),'caption_bytes_unchanged':True,
                  'frame_alignment_tolerance_ms':1000/48}
    (out/(title+'-verification.json')).write_text(json.dumps(verification,indent=2)+'\n')
    print(title,verification)
