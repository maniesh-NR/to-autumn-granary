# Granary real-time review player

This single-shot player uses the verified frame 0042, filled base, depth layers and Ryan WAV excerpt. Keep the `assets` directory next to `index.html`. The page uploads the image textures at startup and renders the fixed 1,280 × 720 canvas at 24 image frames per second. The frame index follows the media element’s audio clock, with one GPU frame in flight so a slow renderer can skip past stale frames. The shot contains 254 frames and 508,000 audio samples at 48 kHz.

## Run on Windows with Python 3

Extract the delivery ZIP. Open PowerShell in its `player` directory and run:

```powershell
py -3 serve.py
```

Open the printed loopback URL in Chrome or Edge. Keep the tab visible and select **Run performance test**. Use **Download test report** to retain the renderer name and timing counters. The browser page and audio use only local files served from that origin.

At 24 fps the budget is 41.7 ms. The report distinguishes JavaScript submission time, GPU timer-query duration where supported, and nonblocking completion fences. A fence is observed on a later browser callback and includes polling delay. Skipped frames are timeline frames never drawn by the player. Clock alignment is the media clock minus the selected frame’s presentation timestamp, so normal frame quantization contributes up to one frame of difference. The report does not measure monitor presentation time, external speaker latency, or physical lip sync.

## Test evidence

The Codespaces automation captures lossless WebGL output at frames 0, 127 and 253 and compares it with both the offline lossless stills and the decoded MP4. Comparison strips are offline, live and amplified error from left to right. The headless renderer’s performance applies to that environment. Run the hardware mode locally for ThinkPad results.
