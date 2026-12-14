"""Build and independently read back the review archives."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile,ZIP_STORED
root=Path.cwd()
work=root/'film-work'
deliver=root/'film-delivery'
deliver.mkdir(exist_ok=True)
mode=sys.argv[1]
def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def walk(p,prefix=''):
    return {(Path(prefix)/q.relative_to(p)).as_posix():q for q in sorted(p.rglob('*')) if q.is_file()}
def package(name,files):
    target=deliver/(name+'.zip')
    records={path:sha(file) for path,file in sorted(files.items())}
    with ZipFile(target,'x',ZIP_STORED) as archive:
        for path,file in sorted(files.items()):
            archive.write(file,path)
        archive.writestr('SHA256SUMS.txt',''.join(f'{h}  {path}\n' for path,h in records.items()))
    with ZipFile(target) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist())=={*records,'SHA256SUMS.txt'}
        for path,h in records.items():
            with archive.open(path) as data:
                assert hashlib.file_digest(data,'sha256').hexdigest()==h,path
    target.with_suffix('.sha256').write_text(f'{sha(target)}  {target.name}\n')
    print(target.name,len(records),target.stat().st_size,flush=True)
if mode=='films':
    output=work/'output'
    files=walk(output,'films')
    assert len(list(output.glob('*Motion-Painting.mp4')))==2
    files.update(walk(root/'motion-build/source','motion-build/source'))
    files.update(walk(root/'motion-build/narration','motion-build/narration'))
    files.update({
        'README.md':work/'Film-README.md',
        'render.py':work/'render.py',
        'shots.json':work/'shots.json',
        'art/Yeats-Artwork-Atlas.png':work/'yeats.png',
        'motion-delivery/v2/Motion-Paintings-Review-v2.zip':root/'motion-delivery/v2/Motion-Paintings-Review-v2.zip',
        'picture-delivery/Granary-Layered-Prototype.mp4':root/'picture-delivery/Granary-Layered-Prototype.mp4',
    })
    package('Keats-and-Yeats-Motion-Paintings',files)
else:
    material=work/'material-output'
    verification=json.loads((material/'verification.json').read_text())
    assert len(verification)==14
    files={name:path for name,path in walk(material).items() if not name.startswith('verified-selections/')}
    files.update({'README.md':work/'Materials-README.md','materials.py':work/'materials.py',
                  'validate_materials.py':work/'validate_materials.py'})
    package('To-Autumn-2K-Material-Candidates',files)
    package('To-Autumn-Verified-Selections',{
        **walk(material/'verified-selections'),'README.md':work/'Materials-README.md',
        'E014-WebGL-Evidence.zip':next((root/'autumn-evidence/e014').glob('*153009Z.zip'))
    })
