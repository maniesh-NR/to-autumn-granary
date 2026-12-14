"""Verify the original review, then select the unchanged runtime inputs."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile

source_dir, archive, checksum, site, expected = map(Path,sys.argv[1:])
def digest(data):
    return hashlib.sha256(data).hexdigest()

def hash_file(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

assert hash_file(archive)==checksum.read_text().split()[0]
assets=site/"assets"
refs=site.parent.parent/"references"
for path in (assets,refs):
    path.mkdir(parents=True,exist_ok=True)
with ZipFile(archive) as z:
    assert z.testzip() is None
    manifest=json.loads(z.read("E012_EVIDENCE_MANIFEST.json"))
    assert set(z.namelist())=={*manifest,"E012_EVIDENCE_MANIFEST.json"}
    for name,h in manifest.items(): assert digest(z.read(name))==h,name
    assert z.read("exit_code.txt").strip()==b"0"
    verification=json.loads(z.read("verification.json"))
    assert [verification["start_frame"],verification["end_frame_exclusive"],
            verification["fps"],verification["audio_samples"]]==[720,974,24,508000]
    (site.parent/"upstream-verification.json").write_text(json.dumps(verification,indent=2)+"\n")
    for name in ("layers.json","Ryan-Granary-Window.wav"):
        (assets/name).write_bytes(z.read(name))
    for name in ("stationary-interior-base","distant-opening","midground-harvest","foreground-sheaves"):
        (assets/(name+".png")).write_bytes(z.read("layers/"+name+".png"))
    for frame in (0,127,253):
        name=f"frame-{frame:03}.png"
        (refs/name).write_bytes(z.read("layers/"+name))
    (refs/"Granary-Layered-Prototype.mp4").write_bytes(z.read("Granary-Layered-Prototype.mp4"))
    (site.parent/"upstream-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
assert hash_file(source_dir/"0042.png")==verification["source_sha256"]
shutil.copyfile(source_dir/"0042.png",assets/"0042.png")
for name in ("index.html","serve.py","README.md"):
    shutil.copyfile(expected/name,site/name)
(site/"ASSETS.sha256").write_text("".join(
    f"{hash_file(p)}  {p.relative_to(site).as_posix()}\n" for p in sorted(assets.iterdir())))
print(f"Verified original archive and {len(manifest)} entries")
