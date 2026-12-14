"""Read back material channels and author coverage-aware cutout mask mips."""
import hashlib
import json
from pathlib import Path
import sys

import cv2 as cv
import numpy as np

root=Path(sys.argv[1])
cv.setNumThreads(2)
catalog=json.loads((root/'material-catalog.json').read_text())
report={}
for code,meta in catalog.items():
    asset=root/(code+'-'+meta['material'])
    data={}
    for path in sorted(asset.glob('*.png')):
        img=cv.imread(str(path),cv.IMREAD_UNCHANGED)
        assert img is not None and img.shape[:2]==(2048,2048),path
        if path.stem in {'H','HP'}: assert img.dtype==np.uint16,path
        else: assert img.dtype==np.uint8,path
        data[path.stem]=img
    if meta['kind']=='repeat_xy':
        assert {'BC','N_GL','H','HP','R'}<=set(data)
        assert data['BC'].shape==data['N_GL'].shape==(2048,2048,3)
        normal=data['N_GL'].astype(np.float32)/127.5-1
        assert np.max(np.abs(np.linalg.norm(normal,axis=-1)-1))<.012
    if meta['kind']=='density':
        assert {'DENSITY','TINT'}==set(data)
        assert data['DENSITY'][0].max()==data['DENSITY'][-1].max()==0
    mip_info=[]
    if 'atlas' in meta:
        alpha=data['A']
        assert np.array_equal(alpha,data['SPRITES'][...,3])
        mips=asset/'alpha-mips'
        mips.mkdir(exist_ok=True)
        for cell_width in (256,128,64,32,16):
            atlas=np.zeros((4*cell_width,4*cell_width),np.uint8)
            errors=[]
            for y in range(4):
                for x in range(4):
                    source=alpha[y*512:(y+1)*512,x*512:(x+1)*512]
                    assert not np.any(source[:16]) and not np.any(source[-16:])
                    wanted=np.count_nonzero(source>=128)/source.size
                    resized=cv.resize(source.astype(np.float32),(cell_width,cell_width),interpolation=cv.INTER_AREA)
                    lo,hi=0.0,16.0
                    for _ in range(15):
                        mid=(lo+hi)/2
                        if np.count_nonzero(resized*mid>=127.5)/resized.size<wanted:lo=mid
                        else:hi=mid
                    candidates=(1.,lo,hi)
                    score=lambda s:abs(np.count_nonzero(resized*s>=127.5)/resized.size-wanted)
                    scale=min(candidates,key=score)
                    corrected=np.uint8(np.clip(np.rint(resized*scale),0,255))
                    atlas[y*cell_width:(y+1)*cell_width,x*cell_width:(x+1)*cell_width]=corrected
                    errors.append(score(scale))
            assert cv.imwrite(str(mips/f'A-{4*cell_width}.png'),atlas)
            mip_info.append({'atlas_width':4*cell_width,'worst_absolute_coverage_error':float(max(errors))})
    report[code]={'readback_maps':sorted(data),'seam_screen_above_1_5':
        [name for name in ('seam_gradient_ratio','height_seam_gradient_ratio')
         if max(meta.get(name,[0]))>1.50],
         'alpha_mip_coverage':mip_info}
verified=Path(sys.argv[2])
for label in ('ground_A','ground_B','foliage_AI_E009','timber_D','timber_E'):
    source=verified/'alternatives'/label/'prototypes'
    for path in source.rglob('*'):
        if path.is_file():
            copy=root/'verified-selections'/label/path.relative_to(source)
            assert hashlib.sha256(path.read_bytes()).digest()==hashlib.sha256(copy.read_bytes()).digest()
for label,relative in [('foliage-mips','mips/e009_foliage_AI'),('timber-bc5','compression/e005')]:
    source=verified/relative
    for path in source.rglob('*'):
        if path.is_file():
            copy=root/'verified-selections'/label/path.relative_to(source)
            assert hashlib.sha256(path.read_bytes()).digest()==hashlib.sha256(copy.read_bytes()).digest()
(root/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
print('Verified map readback and cutout alpha mips for',len(report),'new candidates')
