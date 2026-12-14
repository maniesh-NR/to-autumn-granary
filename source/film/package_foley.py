import hashlib,json
from pathlib import Path
from zipfile import ZipFile,ZIP_STORED
p=Path('foley-delivery')
files={'README.md':Path('film-work/Foley-README.md'),'foley_mix.py':Path('film-work/foley_mix.py')}
for name in ('To-Autumn','The-Second-Coming'):
 f=p/(name+'-Foley-Mix.mp4')
 m=json.loads(f.with_suffix('.json').read_text())
 assert m['picture_stream_identical'] and m['captions_identical']
 assert m['true_peak_dbtp']<=-1
 assert hashlib.sha256(f.read_bytes()).hexdigest()==m['video_sha256']
 stem=p/(name+'-Foley-Stem.flac')
 assert hashlib.sha256(stem.read_bytes()).hexdigest()==m['foley_stem_sha256']
 for path in (f,f.with_suffix('.json'),f.with_suffix('.vtt'),stem):
  files[path.name]=path
dest=p/'Keats-and-Yeats-Foley-Mixes.zip'
hashes={n:hashlib.sha256(f.read_bytes()).hexdigest() for n,f in files.items()}
with ZipFile(dest,'x',ZIP_STORED) as z:
 for n,f in sorted(files.items()):z.write(f,n)
 z.writestr('SHA256SUMS.txt',''.join(f'{h}  {n}\n' for n,h in sorted(hashes.items())))
with ZipFile(dest) as z:
 assert z.testzip() is None and set(z.namelist())==set(files)|{'SHA256SUMS.txt'}
 for n,h in hashes.items():assert hashlib.sha256(z.read(n)).hexdigest()==h,n
print('Verified',dest,len(files),'files')
