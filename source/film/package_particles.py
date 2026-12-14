import hashlib,json
from pathlib import Path
from zipfile import ZipFile,ZIP_STORED
p=Path('particle-delivery')
files={'README.md':Path('film-work/Particle-README.md'),
       'particle_motion.py':Path('film-work/particle_motion.py')}
for key,counts in [('To-Autumn',(2258,5)),('The-Second-Coming',(1683,9))]:
 name=key+'-Animated-Particles'
 info=json.loads((p/(name+'.json')).read_text())
 assert (info['frames'],len(info['shots']))==counts and info['captions_identical']
 for ext in ('.mp4','.json','.vtt'):
  f=p/(name+ext)
  files[f.name]=f
 for f in p.glob(key+'-shot-*.jpg'):
  files['comparisons/'+f.name]=f
hashes={n:hashlib.sha256(f.read_bytes()).hexdigest() for n,f in files.items()}
dest=p/'Keats-and-Yeats-Animated-Particles.zip'
with ZipFile(dest,'x',ZIP_STORED) as z:
 for n,f in sorted(files.items()):z.write(f,n)
 z.writestr('SHA256SUMS.txt',''.join(f'{h}  {n}\n' for n,h in sorted(hashes.items())))
with ZipFile(dest) as z:
 assert z.testzip() is None and set(z.namelist())==set(files)|{'SHA256SUMS.txt'}
 for n,h in hashes.items():assert hashlib.sha256(z.read(n)).hexdigest()==h,n
print('Verified',dest,len(files),'files')
