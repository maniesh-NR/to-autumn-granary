# Keats & Yeats · Motion Paintings

Extract this folder and double-click **Start-Player.cmd** on Windows with Python 3 installed. Or run `python serve.py` in this folder and open the displayed local URL in Chrome or Edge. Keep the terminal open while watching. Playback works offline.

Pick a poem and press **Play**. **Settings** opens volume controls for master, narration, wind and room tone, leaves and movement, birds and wingbeats, water, and creaks and impacts. Only groups present in the selected film appear. Controls open at the approved mix and remember your changes. Use **Reset levels** to return to 100%. If independent audio cannot start, the embedded approved stereo mix plays with master volume only.

| Shortcut | Action |
|---|---|
| Space or K | Play or pause |
| Left or Right | Seek 5 seconds |
| J or L | Seek 10 seconds |
| Up or Down | Master volume by 5% |
| M | Mute or unmute |
| C | Captions |
| F or Esc | Toggle or exit fullscreen |
| Home or End | Start or end |

Focused sliders and other inputs keep their usual keyboard controls. The fullscreen button remains inside the fullscreen player, alongside Settings.

The playback files include lossless narration and Foley groups reconstructed from the approved mix. The video, embedded fallback audio and captions are copied from the approved exports. The export script verified that the reconstructed Foley groups sum back to the previous isolated Foley with at most two 16-bit sample steps of difference before stem quantization.

## Frame rate and graphics

Open **Settings → Frame rate**. **Auto** estimates the current browser refresh rate from foreground animation callbacks and defaults to that rate, capped at 240. The browser may expose a lower rate than the monitor's advertised maximum because of operating-system settings, power mode, the selected monitor or browser scheduling. The selector also offers manual ceilings and the native 24 fps mode.

The films remain 24 fps. Higher rates are a live two-frame blend, which can soften motion but can also produce double edges on fast movement. The player avoids blending across shot cuts and decoder gaps. When paused or seeking, the original video is shown and comma and period step through source frames. Interpolation is delayed by one source frame; the independent Web Audio mix applies a matching delay. On browsers without WebGL 2 or video-frame callbacks, the original video remains playable.

The player uploads only new decoded frames and draws the blend in one WebGL pass. Rendering stops when the page is hidden or paused. On browsers with hardware WebGL, the blend can run on the GPU. ANGLE can run WebGL through Vulkan, Direct3D or other backends selected by the browser. The page reports the renderer when exposed. It does not switch the browser's graphics backend. On the ThinkPad, Chrome’s `chrome://gpu` or Edge’s `edge://gpu` shows the actual WebGL, Vulkan and video decode status. Use the usual browser hardware acceleration setting to allow hardware rendering. Performance depends on the hardware, display configuration and browser.
