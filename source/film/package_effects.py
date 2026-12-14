import hashlib,json
from pathlib import Path
from zipfile import ZipFile,ZIP_STORED
p=Path('effects-delivery')
base=Path('film-work/output')
editions=['To-Autumn','The-Second-Coming']
files={'README.md':Path('film-work/Effects-README.md'),'effects.py':Path('film-work/effects.py')}
for edition in editions:
 original=base/(edition+'-Motion-Painting.mp4')
 revised=p/(edition+'-Wind-and-Atmosphere.mp4')
 qa=json.loads(revised.with_suffix('.json').read_text())
 assert hashlib.sha256(original.read_bytes()).hexdigest()==qa['source_sha256']
 assert hashlib.sha256(revised.read_bytes()).hexdigest()==qa['output_sha256']
 assert revised.with_suffix('.vtt').read_bytes()==(base/(edition+'-Motion-Painting.vtt')).read_bytes()
 assert qa['audio_packets_identical']
 for suffix in ('mp4','vtt','json'):
  f=revised.with_suffix('.'+suffix)
  files[f.name]=f
 for still in sorted(p.glob(edition+'-shot-*.jpg')):
  files['comparisons/'+still.name]=still
bundle=p/'Keats-and-Yeats-Wind-and-Atmosphere.zip'
manifest={n:hashlib.sha256(f.read_bytes()).hexdigest() for n,f in files.items()}
with ZipFile(bundle,'x',ZIP_STORED) as z:
 for n,f in sorted(files.items()):z.write(f,n)
 z.writestr('SHA256SUMS.txt',''.join(f'{h}  {n}\n' for n,h in sorted(manifest.items())))
with ZipFile(bundle) as z:
 assert z.testzip() is None
 assert set(z.namelist())=={*manifest,'SHA256SUMS.txt'}
 for n,h in manifest.items():assert hashlib.sha256(z.read(n)).hexdigest()==h
bundle.with_suffix('.sha256').write_text(hashlib.sha256(bundle.read_bytes()).hexdigest()+'  '+bundle.name+'\n')
print('Verified',bundle.name,len(manifest),'files',bundle.stat().st_size)
