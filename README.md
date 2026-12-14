# To Autumn · Granary motion painting

[Launch the WebGL 2 player](https://maniesh-nr.github.io/to-autumn-granary/)

This single-shot review plays the granary scene at 1280 × 720 with the original Ryan narration excerpt. Select **Play shot** to watch or **Run performance test** to measure frame timing and audio-clock alignment on your machine. The verified MP4 is also available on the page for browsers where WebGL 2 is unavailable.

- [Player source and local launch instructions](docs/README.md)
- [Frame comparisons](evidence/visual-comparison.json) and [Codespaces playback measurements](evidence/playback.json)
- [Complete WebGL player archive](archives/Granary-Realtime-WebGL.zip) and [SHA-256](archives/Granary-Realtime-WebGL.sha256)
- [Picture-review archive with the layered render, side-by-side comparison, and working masks](archives/Picture-Review-Gate.zip) and [SHA-256](archives/Picture-Review-Gate.sha256)

The Codespaces test passed the visual comparisons. Chromium used SwiftShader and did not sustain 24 frames per second. Real-time performance depends on the browser and GPU.

GitHub Pages serves the static site from `main:/docs`. The WebGL assets match the verified player delivery, and the fallback video matches the verified picture-review export.

## Both poems

[Open the Keats and Yeats player](https://maniesh-nr.github.io/to-autumn-granary/poems/) for the two finished motion paintings, Foley controls, captions, fullscreen, frame stepping and high-refresh playback.

- [Player instructions](docs/poems/README.md)
- [Narration review](evidence/Narration-Review.md)
- [Source scripts and timing data](source/)
- [Delivery archives and checksums](archives/)

Large delivery archives are stored as numbered parts to fit GitHub's file size limit. Concatenate the parts in filename order and verify the reconstructed ZIP using its adjacent SHA-256 file.
