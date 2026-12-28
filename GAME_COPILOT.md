# Game Copilot for FRCS

Windows 11 x64, Python 3.11+ x64 with py launcher, Windows PowerShell 5.1 and an installed speech voice. No pip dependencies. Use the extracted branch root next to FRCS.exe. The older nested FRCS.zip contains only the capture utility.

1. Open a windowed CS 1.6 offline or authorized private practice map. Keep one game open. Enable a speed HUD if your map provides one.
2. Run GameCopilot.cmd. Wait for moving video. Select the actual jump binding. With wheel down bound to duck, use wheel up for jump if you have bound it with `bind "mwheelup" "+jump"`. Game Copilot never changes bindings.
3. Try L first. Focus the game and tap F8. Practice for ten seconds. Tap F8 to pause before opening chat, menus or console. Losing focus pauses too. F9 in game exits Game Copilot. Close the FRCS preview separately. Choose unused hotkeys in game_copilot.py if F8/F9 have game binds.
4. Inspect the console. Expect about 5 or 6 frames per five seconds, attempt times in ms and nonzero turning counts. Try deliberately turning right while holding A during repeated jumps to check speech. A clean drill may be silent. Restart both tools after restarting CS, switching resolution or losing the feed.

## What leaves the PC

L stays local. It checks prolonged A+D overlap and mismatched turn direction during five-second windows with jump attempts. The counts include ground movement. Raw relative mouse counts assume standard non-inverted horizontal controls. Polling can miss short presses or merge wheel events.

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
