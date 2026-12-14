import hashlib,json
from pathlib import Path
from zipfile import ZipFile,ZIP_STORED
out=Path('motion-detail')
inputs={'README.md':Path('film-work/Detail-Motion-README.md'),
        'detail_motion.py':Path('film-work/detail_motion.py')}
for stem,count in [('To-Autumn',5),('The-Second-Coming',9)]:
 original=Path('effects-delivery')/(stem+'-Wind-and-Atmosphere.mp4')
 newer=out/(stem+'-Living-Scenes.mp4')
 report=json.loads(newer.with_suffix('.json').read_text())
 previous=json.loads(original.with_suffix('.json').read_text())
 assert report['frames']==previous['frames'] and report['cut_ranges']==previous['cut_ranges']
 assert report['audio_packet_hash']==previous['audio_packet_hash']
 assert newer.with_suffix('.vtt').read_bytes()==original.with_suffix('.vtt').read_bytes()
 assert hashlib.sha256(newer.read_bytes()).hexdigest()==report['output_sha256']
 assert hashlib.sha256(original.read_bytes()).hexdigest()==report['source_sha256']
 for ext in ['.mp4','.vtt','.json']:
  file=newer.with_suffix(ext)
  inputs[file.name]=file
 comparisons=sorted(out.glob(stem+'-detail-*.jpg'))
 assert len(comparisons)==count
 for f in comparisons:inputs['comparisons/'+f.name]=f
dest=out/'Keats-and-Yeats-Living-Scenes.zip'
d={n:hashlib.sha256(f.read_bytes()).hexdigest() for n,f in inputs.items()}
with ZipFile(dest,'x',ZIP_STORED) as z:
 for n,f in sorted(inputs.items()):z.write(f,n)
 z.writestr('SHA256SUMS.txt',''.join(f'{h}  {n}\n' for n,h in sorted(d.items())))
with ZipFile(dest) as z:
 assert z.testzip() is None
 assert set(z.namelist())==set(d)|{'SHA256SUMS.txt'}
 for n,h in d.items():assert hashlib.sha256(z.read(n)).hexdigest()==h
dest.with_suffix('.sha256').write_text(hashlib.sha256(dest.read_bytes()).hexdigest()+'  '+dest.name+'\n')
print(len(inputs),'verified',dest)
