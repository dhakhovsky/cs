# Game Copilot for FRCS

The Game Copilot shortcut includes the overlay by default. Close any standalone overlay first. Focus windowed or borderless CS to see it. F6 toggles the panel and its sampling, F10 cycles between center (default) and four corners and F9 exits both. Page Up increases HUD opacity and Page Down reduces it in 10-point steps (20–100%). The background stays transparent. Set CS_HUD_ALPHA to a decimal like 0.7 for a startup override (default 0.6). Home enlarges and End shrinks the height-scaled HUD (60–200% zoom, subject to window size). CS_HUD_SCALE sets the starting zoom multiplier. Hotkeys also reach CS. Voice is optional. Set CS_OVERLAY=0 before launch to disable the module. The HUD requires Python with tkinter. For speed data start a fresh gc_ demo after launch.

Windows 11 x64, Python 3.11+ x64 with py launcher, Windows PowerShell 5.1 and an installed speech voice. No pip dependencies. Use the extracted branch root next to FRCS.exe. The older nested FRCS.zip contains only the capture utility.

1. Open a windowed CS 1.6 offline or authorized private practice map. Keep one game open. Enable a speed HUD if your map provides one.
2. Run GameCopilot.cmd. Wait for moving video. Select the actual jump binding. With wheel down bound to duck, use wheel up for jump if you have bound it with `bind "mwheelup" "+jump"`. Game Copilot never changes bindings.
3. Try L first. Focus the game and tap F8. Practice for ten seconds. Tap F8 to pause before opening chat, menus or console. Losing focus pauses too. F9 in game exits Game Copilot. Close the FRCS preview separately. Choose unused hotkeys in game_copilot.py if F8/F9 have game binds.
4. Inspect the console. Expect about 5 or 6 frames per five seconds, attempt times in ms and nonzero turning counts. Try deliberately turning right while holding A during repeated jumps to check speech. A clean drill may be silent. Restart both tools after restarting CS, switching resolution or losing the feed.

## What leaves the PC

L stays local. Air A/D · 2s measures eligible airborne samples in the trailing two seconds of demo time across hops. Adjacent airborne frames must show a yaw change and one lateral button with matching sidemove. Ground frames never contribute. Progress such as 7/12 counts samples, not jumps. At 12 samples the HUD shows the percentage matching left/right turn direction. Last air A/D retains the most recent landing result. A value marked last is historical. LAST DEMO means no new data for two seconds, including when a recording ends. Starting a fresh demo resets the run readings but keeps session bests. Buffered recordings can delay it. Voice totals include eligible airborne commands across the review period. Raw input logs still include running. Raw relative mouse counts assume standard non-inverted horizontal controls. Polling can miss short presses or merge wheel events.

C sends selected JPEGs (including HUD and any visible chat), sampled movement keys, relative mouse deltas, wheel, timing and nearby game audio peak values to the OpenAI Responses API. No raw audio, microphone, unrelated keys or desktop capture is sent. Requests use store=false. A separate API key and billing are required. Enter the key at the hidden prompt or use OPENAI_API_KEY. Never paste it into chat. Type SEND only if you agree. Up to twelve requests per minute during active practice. Pause stops new batches. A submitted request or spoken sentence may finish. HTTP errors stop Game Copilot. Check billing or key for 429 or 401.

Each cloud request independently assesses the last five seconds. The voice uses Windows speech. AI feedback can be wrong. Game Copilot analyzes samples in a separate API request. Frame times use FRCS QPC timestamps. Input times are polling times. Audio peaks are sparse level samples, not a landing detector. Accurate ground contact, acceleration and per-hop velocity require game telemetry. No input injection or game memory access.

Run `py -3 -m unittest -v test_game_copilot` for synthetic checks. Then verify focus pause, both wheel directions, speech and cloud mode manually on Windows.

## Automatic updates and startup

Install once from PowerShell with Git for Windows and access to this private project.

```powershell
$d = Join-Path $env:LOCALAPPDATA CSGameCopilot
git clone --branch practice/bhop-coach --single-branch https://github.com/dhakhovsky/cs.git $d
if ($LASTEXITCODE -eq 0) { py -3 "$d\launch.py" --install }
```

Use the Game Copilot desktop shortcut thereafter. It fetches and runs the latest fast-forward version of practice/bhop-coach, opens CS through Steam when needed and waits for FRCS. Only use this shortcut while you trust that branch. An update failure stops the launch. Close earlier sessions before updating. F9 exits while focused and closes the FRCS instance started by this launcher.

Startup uses local mode and assumes wheel up for jump. Set the user environment variable CS_JUMP to space or down for other bindings. GameCopilot.cmd still offers manual mode selection.

## Two-way voice with F7

Start from the desktop shortcut. In CS press F7 to switch from local cues to voice setup. Use headphones. The browser opens an ephemeral page on 127.0.0.1. Use your own OpenAI API key in the password field, or leave it empty if OPENAI_API_KEY is set. Select **Connect voice**, allow the microphone and wait for **Connected**. Keep the tab open. This is a separate paid Realtime API session. A ChatGPT subscription does not supply the key.

Return to CS and press F8. Ask “What was I doing with A and D on my last turn?” or “Watch my next five jumps, then give me one correction.” Start the drill on the short beep. You can interrupt speech or ask to cancel the drill. The default binding is jump on wheel up. Set CS_JUMP to space or down before launching if needed. Do not count wheel down as jump when it is bound to duck.

- F8 or losing game focus mutes the outgoing mic track, clears the local recent window and cancels the drill. Browser and network buffering can delay pauses. The connection and earlier conversation remain open. Click Disconnect to release the mic. F9 in CS closes the companion and ends the feed. Restart for local cues.
- While active, microphone audio streams through WebRTC to OpenAI. The local page receives one sample per second and retains up to 30 samples. On a spoken turn or drill review the page sends movement summaries, recent control bins, game audio peak levels and up to three recent JPEGs including any visible chat. Oversized frames may be skipped. No raw game audio is included. The app doesn't write the key, mic recording or screenshots to disk.
- The last five completed drill summaries are retained in the tab for comparison during this call. Without demo data each drill groups jump inputs separated by less than 240 ms into bursts and stops after the target or 45 samples. This estimates attempts. It cannot measure exact landings or actual air time. A continuous wheel roll may count once.
- If connection fails, check browser microphone permission, your default audio devices, API model access and billing. Voice needs a WebRTC-capable browser and network. Keep the console and tab open. F7 replaces the old feed when a new tab connects.

Developer checks: python -m unittest test_game_copilot test_launch test_voice_bridge and node --test test_voice.js. Node is only needed to run the JavaScript tests.

## GoldSrc physics mode

After launching Game Copilot, join an offline CS 1.6 practice map. Use the CS console to start a first-person demo with a **new** name beginning with gc_, for example `record gc_run01`. Avoid reusing filenames. Close the console and press F8. For two-way voice connect F7 first and then press F8. The reader follows the newest matching file updated since launch in the running hl.exe's cstrike directory. It does not enter commands or change game settings.

Look for Demo and units/s in the voice tab or physics in console output. Once the latest voice sample has physics data, ask to watch five jumps. That drill counts sampled takeoffs followed by landings. Otherwise the drill uses input bursts. A jump must have a sampled ground-to-air change with upward velocity and a jump command in either adjacent sample. Missing commands or large gaps can undercount. Buffered writes can delay results or include earlier jumps. Disable game recording separately with `stop`. F8 and F9 only control Game Copilot.

CS writes the full demo to disk. It can include chat and other game data. The reader skips command strings and packet bodies. Cloud and voice requests may include derived speed, timing, hop and angle summaries. Local mode keeps them on your PC. A recording can be locked, incomplete, or buffered until stopped. For local review after stopping, run this in PowerShell with your demo path.

```powershell
py -3 "$env:LOCALAPPDATA\CSGameCopilot\goldsrc.py" "C:\Program Files (x86)\Steam\steamapps\common\Half-Life\cstrike\gc_run01.dem"
```

### Reading results

- Horizontal speeds are client demo samples in game units per second (UPS). Delta measures landing minus takeoff. Ground delta measures takeoff minus previous landing within 500 ms. Ground and air times have sample resolution. A speed drop can reflect a collision or game speed limit.
- The angle is between travel and the requested movement vector derived from yaw and forward/side commands. It is not the angle to turn the mouse. Positive error is wider than the one-command speed optimum. Negative error is narrower.
- The horizontal air model assumes unit entity friction, no collisions or external forces and demo movevars as the speed cap and air acceleration. Weapon limits, modified servers and prediction can disagree. It compares adjacent airborne samples within 1.5 ms of command duration and accepts horizontal prediction error up to 0.15 UPS. A model report needs five matches and at least 80 percent coverage of tested commands. These and the spoken cue cutoffs are engineering choices, not expert benchmarks. Zero acceleration can match multiple settings. A match does not prove causation. The offline report summarizes the recording and lists its last eight detected hops.

References: [Half-Life movement equations](https://www.jwchong.com/hl/movement), [strafe optimization](https://www.jwchong.com/hl/strafing), [Valve ref_params](https://github.com/ValveSoftware/halflife/blob/master/common/ref_params.h), [GoldSrc demo layout](https://github.com/cgdangelo/talent/blob/main/libraries/parser-goldsrc/docs/demo-structure.md). Run `python -m unittest test_goldsrc` for synthetic physics and parser tests.

## Session recording and reviewing a demo

Each Game Copilot run saves one local session once you connect voice or press F5. F5 enables local logging even if voice billing or setup fails. For automatic local logging set CS_LOG=1 before launch. F8 controls monitoring, F9 finalizes the files. Disconnect releases the mic. Local input logging remains armed until exit. Copilot starts the local overlay automatically and stops it on exit. The first live demo update or active session log starts overlay.jsonl in the same local session folder. CS_HUD_LOG=0 disables this separate file. It records queued HUD updates including movement keys, mouse indicators, metrics, cue, demo filename and demo time when available. The ms field shares the session timeline clock. Demo time can lag. Hidden updates have no readings. During F8 sharing, questions and drill reviews include sampled HUD readings without filenames. This does not connect an external ChatGPT conversation. Share overlay.jsonl manually for review there.

1. Launch the desktop shortcut. In CS press F7, select your actual jump binding and click **Connect voice & save**. Microphone transcription uses a paid API model. The launcher's usual default is wheel up. Avoid selecting wheel down if you use that for duck.
2. Start a new first-person demo in the CS console with a unique name like `record gc_drill01`. Use one map per demo. Close the console and press F8. The companion never types console commands or changes binds.
3. Press F4 while a stat is visible, allow a second for the sample and ask what it means. The next question or drill response includes the pinned FRCS frame. A pin can include game chat. A blurry HUD may still require a screenshot or the exact text. No screenshot is written to the session logs.
4. Let the final answer finish. In CS enter `stop` to finish the demo **before** pressing F9. F9 attempts to link fresh gc_ demos. If necessary run the following command with the original demo path and session folder.
   
```powershell
py -3 "$env:LOCALAPPDATA\CSGameCopilot\session_log.py" "C:\path\gc_drill01.dem" --folder "$env:LOCALAPPDATA\GameCopilot\Sessions\YOUR_SESSION"
```

Use Win+R and open `%LOCALAPPDATA%\GameCopilot\Sessions`. Each timestamped folder contains:

- transcript.txt — both sides as text, system notes and elapsed times. Delayed text can appear out of order. Transcription can be wrong. Interrupted replies may include generated words you did not hear. Failed calls have no conversation to recover.
- timeline.jsonl — movement-only keys, relative mouse counts and wheel samples, pause markers, transcript events, physics reports and available demo XYZ, horizontal/vertical velocity, yaw, ground state and command buttons. Position ms is delivery time. demo_ms is recording time. Buffered data may arrive late.
- gc_NAME.linked.jsonl — review copy with approximate demo time and the nearest player state within 100 ms of that estimate. Check the alignment method in the first line. Speech uses the observed start event if available. Game buffering, network delay, file creation time and clock drift can shift alignment. Coordinates are game-world units. No clock offset is guaranteed frame accurate. The original demo stays in cstrike.

Review files before sharing. Session files are plain text and remain on this PC until deleted. They do not automatically reach ChatGPT. The companion doesn't save raw microphone audio, credentials or images. CS independently records its own demo, which may contain chat. F8 does not pause the CS demo. Test with `python -m unittest test_session_log test_voice_bridge` and `node --test test_voice.js`.

### Possible jump speed penalties

Game Copilot checks the last ground sample and first upward airborne sample with a jump command. With the assumed player maximum of 250 UPS, it looks for speed above 300 followed by roughly 240 UPS. A high airborne peak alone does not trigger the check. It uses a 55 ms sample gap limit, 5 UPS target tolerance, a nearly horizontal ground sample and similar travel directions. This is a conservative pattern match. Demo horizontal velocity cannot confirm the engine's exact 3D check. Different weapons, plugins, collisions and missing samples can change the result. Set CS_PLAYER_MAXSPEED to the applicable movement maximum before launching, or 0 to disable. The default is a practice assumption.

The voice session remembers the last possible cap and count. Ask “Why did my speed drop?” Local cues and session notes report the sampled speeds. After stop and F9, each successfully linked demo also has a .review.txt with possible penalties and conversation in approximate demo time order. The linked JSONL includes possible_jump_cap events and game coordinates. Offline analysis covers the whole demo, including periods outside active monitoring. No files are sent to this chat automatically.

### Hop effects

The overlay synthesizes a continuous tone during a chain. Each detected landing updates the tone without resetting oscillator phase. Horizontal speed gains raise and brighten it, losses bend it downward into a growl, and a flat jump still has an audible pulse. After a pause the tone fades away. F2 cycles sound level (default 75 percent), F3 cycles visuals (default 100 percent). Both include off. Persistent settings are CS_FX_VOLUME and CS_FX_VISUAL from 0 to 1. These keys still reach the game.

Chord intensity and animation reach respond to speed changes up to 60 UPS in either direction. A qualifying gain can trigger a translucent burst across the crosshair. Relative speed changes are not technique grades.

Effects use the fresh demo stream, including estimated rebounds when the recorded frames skip ground contact or a jump button. At a rebound, speed is sampled from the last descending frame. This is more permissive than confirmed hop stats. Missed frames, falls, ramps and server movement plugins can affect detection. Buffered landings play in order with at least 130 ms between changes. Visuals show the latest result. F6 or leaving CS mutes the stream and clears pending changes. Audio uses Windows waveOut and does not need voice or an API key.

### Speed cut alert

A descending double buzz briefly lowers the evolving hop sound. The HUD shows Possible speed cap and measured before/after UPS for 1.2 seconds. F2 controls both sounds. Requires fresh demo telemetry. The alert is independent of normal hop scoring.

At default settings the detector requires speed over 300 UPS followed by 235–245 UPS at a launch, within 55 ms and with nearly unchanged direction. On sparse demos a strong upward impulse can substitute for a missing jump bit. A change from fast descent to strong upward velocity may substitute for an omitted ground frame. These are estimates. Crossing 300 in the air alone never triggers it. Different weapon limits, server settings and collisions may cause misses or false positives.

### Live mouse and strafe display

The arrow above the crosshair follows raw mouse motion. A and D sit to either side. LEFT 15° ↑ means moving left and 15 degrees above horizontal. Horizontal is 0 degrees in either direction. This measures physical mouse direction over roughly 40 ms, not CS yaw, the angle of travel or the ideal acceleration angle.

Green MATCH means A with left or D with right. Red OPPOSITE means the key and horizontal motion disagree. Amber distinguishes both keys down, a turn with no strafe key, or a key without a clear turn. The display uses at least two counts of horizontal movement. Live input includes the ground and works without recording a demo.

The KEY and MOUSE strips show the last second, newest on the right. Upper marks mean left and lower marks mean right. A red segment shows a disagreement. On paired reversals within 250 ms, KEY FIRST means the key switched before the mouse. MOUSE FIRST means the reverse. Timings are estimates from input polling and smoothing. The last comparison stays visible for 1.25 seconds. The Air A/D percentage still uses only eligible airborne demo samples.

### Musical movement feedback

With CS focused, each jump input plays a stereo lead note even before recording. Wheel ticks within 300 ms count as one trigger. A and D play softer chord notes on key-down, even without mouse motion. The arrow and jump glow work immediately.

In INPUT ONLY mode a jump produces a decorative burst at most once every ten seconds. Three jump inputs less than 950 ms apart start the falling symbols. These effects reflect input rhythm only. Record a fresh gc_ demo for measured speed, confirmed takeoffs, landing bass and impact, gain-based effects and loss warnings. F2 controls the mix and F3 the visuals.

### After a set

With a fresh gc_ demo, land at least two jumps with at most 450 ms between landing and the next launch. After 650 ms without another detected launch, the bottom statistics and tip update as plain text and stay visible until the next completed set. Demo buffering can delay it. It follows the game even when F10 moves the other readings.

The strip counts flights that gained speed, shows the sampled peak and computes net speed from first launch to final landing including transitions. A/D measures direction agreement over the whole set when at least 12 usable turn samples exist. One practice suggestion prioritizes a possible speed cut, then direction agreement below 85%, then the larger accumulated loss between hops or in flight. These are practice heuristics. Sparse samples can miss ground contact and cannot establish why a loss happened.

### Stereo jump cues

A detected takeoff triggers a dry bass pulse and short stereo air burst with a single sustained lead note. Landing gives a short cushioned bass hit. Each consecutive net speed gain adds punch and a wider burst of air up to five gains. A flat or losing hop resets the effect. Headphones make the detuning and room reflections easier to hear. The speed warning stays centered. Cues follow sampled demo frames, so buffered recordings can delay them. A fast rebound plays both cues in order with at least 60 ms between attacks. F2 controls the entire mix.
Each jump phrase blooms into a quieter stereo trance chord containing the lead pitch. The old chord fades smoothly into the next over 950 ms. After the final jump the chord and its reverb drift into silence.

The HUD now uses heavier 22 px readings and a 25 px speed value at base scale, with 60% default opacity. Page Up and Page Down adjust transparency. Home and End change size.

### Hearing net speed loss

Listen for a warm stereo slide from the fifth down to the root of the jump chord. Larger or consecutive net losses add a deeper octave and lengthen the release. A flat or positive hop clears the streak. The double buzz still signals a possible speed clamp.

The first hop uses takeoff to landing. Subsequent hops in the same set compare consecutive landing speeds, including the intervening ground time. A sampled rebound uses the last descent speed. Losing 30 UPS between hops and gaining 10 UPS in flight sounds like a 20 UPS loss. The rising and falling notes follow air gain while the strings and reed follow net speed. The Air change number still measures the flight alone.

### Clear crosshair

The centered HUD reserves an unmarked circle around the crosshair. At 1080p and default zoom it is about 456 pixels across. Speed and the direction dial sit above it, stats flank it and the mouse timing trace sits below it. The recap leaves these positions fixed. F10 still cycles through the compact corner layouts.

On a positive net hop, one large silver firework launches near a screen edge (80% left or right, 20% top or bottom). Sparks can travel across the crosshair. The burst dissolves over up to nine seconds. Bigger gains increase trail length and particle count up to +60 UPS. Tiny silver stars twinkle independently at the moving trail tips and fade with the burst. The GPU blends individual particles at up to 6.5% opacity. The fallback uses a separate 6.5% opacity layer. Bursts are spaced at least ten seconds apart and never overlap. F3 scales or disables them. A flat or losing landing lets the active burst finish.

A faint pair of outer bands falls continuously. Three consecutive net gains brighten these streams. The first streams hug the outer 3% on each side. Each further gain fills another 6% inward through nine gains, leaving the central 22% clear. Existing columns keep falling in place. A flat or losing hop resets the streak immediately. Existing symbols continue falling and fade over nine seconds. A new streak restores only the bands earned again. F3 controls the density.

### Clean gains

Fireworks, gain chords and the rain streak require a positive net hop with at least 180 UPS at landing and at least 70% of the current set's sampled peak. When demo coordinates are available, straight-line horizontal displacement divided by elapsed time must also reach 90 UPS from each of the last three takeoffs in this set (or fewer for a short set). This can flag deliberate U-turns. These are practice defaults for traveling bhops, independent of engine penalties.

A low-speed or tight-circle landing resets the streak, clears fireworks, keeps the timing sound and preserves loss warnings. The HUD keeps the actual air change and A/D agreement visible in amber where they would otherwise look positive. The recap counts qualifying net gains.

The dial pulses silver for 320 ms on the configured jump input (wheel up, wheel down or a fresh Space press). It works without a demo. It confirms input detection only. A successful takeoff needs separate demo evidence.

### Hardware rendering

The default Windows GPU renderer uses a Direct3D 11 hardware device and compiles hud.hlsl locally. Before displaying the HUD it verifies a transparent background, blended pixels and a text glyph. The console prints “HUD Direct3D 11 hardware ready” after the check. If the graphics process exits, the sampler launches the previous Tk renderer. The compatibility renderer (TK) is the fallback. F11 swaps TK and DX11 during play without resetting the audio or the set. CS_RENDERER=tk explicitly selects the fallback. A three-second presentation stall while focused restores TK.

The renderer animates between telemetry samples. CS_GPU_FPS sets a target from 30 to 144, default 120. The console reports measured overlay FPS every ten seconds of continuous visibility. This measures overlay submissions only. Windows presentation includes a copy back to a layered window. If game performance suffers, try CS_GPU_FPS=60. Use borderless or windowed CS. Exclusive fullscreen remains unsupported.

The GPU draws one burst with 1,536 particles, smooth jump illumination, a translucent steering disc and two depths of code rain. The renderer is external to CS. No graphics SDK or additional Python package is required.

### Reading the renderer

The source line ends in DX11 for the hardware path or TK for the fallback. Both use slanted vector numerals with a slashed zero, smaller units and spaced captions. DX11 additionally filters glyph coverage at 16 points per pixel and blends a soft shadow. A missing rain reading now defaults to zero.

A plays a lower note on the left and D a higher one on the right. Holding either key does not repeat the note. Matched mouse turns also pan the main voice briefly.

Jump inputs advance the melody in input mode. With live demo data, confirmed takeoffs take over. Strafe notes use the same harmony without advancing the jump tune.

With live demo data, consecutive net speed gains change the music at the next takeoff. Three gains shift the phrase from D minor to D major. Five bring in double-tracked synthesized electric guitar an octave below the lead. Seven add a syncopated drum-and-bass pattern with sub bass. Each jump schedules just six sixteenth notes at the recent hop cadence. A flat or losing hop resets the arrangement on the next jump. Input-only mode keeps the base arrangement.

Music uses four original themes in shuffled order. A pause over 1.6 seconds between jump events after a landing starts a new attempt. The next two attempts enter the same theme at different notes and chords. The fourth switches theme. All four play before the shuffle repeats. The loss and speed-cut warnings stay consistent.

The music passes through a stereo hall with softened high-frequency reflections and up to 3.6 seconds of decay. A separate alternating echo starts at approximately 203 ms on the left and 304 ms on the right. The stereo slide and double buzz bypass these effects. Muting or losing focus clears the hall and echo.

A pale luminous pointer with translucent wisps rotates above a soft dark-red haze. Its bright tip marks the direction and speed. A and D light the left and right edges, W the far edge and S the near edge. Each press flashes, settles while held and fades independently over 250 ms on release. The angle readout reports the original mouse angle. The pointer grows by one dial radius per 100 UPS, with no speed cap. At zero speed it becomes a dot. Without live speed, its length responds to mouse movement over 40 ms. This does not measure game speed. An idle mouse still shows the center dot.

The lead blends a centered voice with two slightly detuned voices on opposite sides. Its soft attack leaves room for the electronic launch.

### Wall rain

Look for DX11 WALL in the source line when wall projection is active. With F3 effects enabled, wall rain runs even before the first jump. Streaks brighten the texture. The projected pass replaces flat edge streams entirely while active. DX11 uses fresh POV demo camera frames and the local GoldSrc v30 BSP world model to project falling code onto static vertical and sloped walls. World coordinates keep the columns attached during turns. Static surfaces write depth, including floors and ceilings. The pass has no game depth buffer for moving doors, players, weapons or HUD elements. Demo buffering can cause alignment lag. The projection uses the latest demo client-data field of view when present, with a 90 degree fallback. CS_WALL_FOV overrides it.

The renderer looks for the map under cstrike, cstrike_downloads and valve. While loading, in Tk mode or without a supported map, the regular edge streams remain available. Set CS_WALL_RAIN=0 to use screen-space rain only. No map or game files are modified.

### HUD timing and workers

The input loop sends work to separate demo, audio and display processes. A background thread handles logging. The demo worker accepts one pending read at a time. Audio drops commands older than 350 ms and invalidates earlier commands on mute. Under overload, bounded queues can skip HUD snapshots, audio cues or HUD log rows. Focus changes discard pending demo results.

Every ten seconds the DX11 console shows overlay FPS, 95th percentile input age when rendering starts, and 95th percentile render and submission time. These exclude physical display latency. DX11 WALL indicates active map projection. NO VIEW means the live camera is unavailable. NO MAP indicates missing or unsupported map geometry. F11 switches between DX11 and TK. On ultrawide displays the overlay uses the recorded viewport to avoid the black side bars when the game reports a narrower view.

### Presentation and latency

After the hidden hardware check, look for “HUD DX11 DirectComposition” and the surface dimensions in the console. The flip chain keeps frames on the GPU. The layered popup gets a transparent base once per resize. If composition setup or presentation fails, the renderer switches to layered DX11. Set CS_PRESENT=layered before launch to compare the previous path on the same map. Use F11 for the Tk fallback if the overlay is invisible.

The display reads a single shared-memory snapshot. New updates replace unread ones while the renderer is busy. Audio uses four 10 ms buffers with completion events and no forced inter-cue delay. Each configured jump input burst plays immediately, including attempted jumps. The first 300 ms count as one burst. Demo takeoffs within 400 ms are suppressed for audio only. Landing feedback still depends on demo timing. These buffer durations exclude device latency.

### Checking projection alignment

With DX11 WALL active, teal outlines trace shared corners and ledges of the local map even at rest. Check a wall-to-floor junction while standing still, then turn slowly. A persistent offset can indicate a camera or FOV mismatch. Drift only during turns can come from demo delay. The lines mark shared non-flat edges, excluding triangle diagonals, texture seams and unmatched edges. Opaque fixed func_wall and func_illusionary brushes join the depth pass. Moving objects remain unsupported. Set CS_WALL_EDGES=0 before launch to hide the outlines.

### Camera timing and map selection

The console prints the selected BSP path. The first matching map wins. To specify the installation, set CS_MAP_ROOT to the directory containing maps. Original game textures stay visible under the projected lighting. The overlay cannot independently verify which copy the game loaded.

A new demo camera sample triggers a HUD refresh. The renderer estimates motion for up to 16 ms using consecutive demo frames and skips prediction across discontinuities. Set CS_CAMERA_PREDICT=0 to display only sampled poses. Wall effects stay steady for 200 ms between camera samples and fade over the next 150 ms before STALE VIEW. Prediction still stops after 16 ms. Widescreen projection treats recorded FOV as a 4:3 reference and expands the horizontal view. CS_WALL_FOV sets an absolute horizontal angle instead. The console's p95 camera read to submit measures time from parsing to renderer submission. It excludes demo write delay and desktop composition. A low value alone cannot prove alignment.

### Live turn compensation

After several turns, the sampler compares horizontal raw input with recorded yaw at delays from 0 to 120 ms. When they agree, mouse movement since the estimated camera sample drives yaw and pitch between updates. This assumes normal mouse direction and equal horizontal and vertical sensitivity. Focus, map and zoom changes reset calibration. Set CS_CAMERA_PREDICT=0 to compare uncorrected demo poses.

The playback thread requests Windows multimedia scheduling. “HUD audio: all playback buffers drained” indicates that the device finished all four blocks before the next block was ready. The additional buffer provides 10 ms of headroom and can add up to 10 ms of output delay.

### Calibrating the projected map

Start a fresh POV demo with DX11 wall effects enabled. Stand still during CALIBRATION 1/2. At least three distinct samples must agree within half a map unit for 200 ms on both the demo and local clocks. Short gaps between file writes do not count as new samples. The projected map appears once position is stable. During CALIBRATION 2/2, turn left and right a few times to fit mouse sensitivity and delay. WALL LOCKED means the calibration completed. It cannot confirm pixel alignment with the game. A map change, loss of focus or large teleport can require another stop.

Between samples the overlay replays up to 80 ms of recent directional input against the local BSP world collision hulls. The predictor uses recorded velocity, gravity, acceleration and friction. New camera samples always replace the estimate. This does not simulate server plugins, moving platforms, exact step climbing, jumps before takeoff confirmation or other players. CS_CAMERA_PREDICT=0 disables motion prediction. Audio and the underlying recorded practice metrics are independent of this display estimate.
