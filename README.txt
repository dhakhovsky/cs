FRCS | Windows x64 | Offline or authorized private practice only

Launch Steam Counter-Strike 1.6 in windowed mode, then double-click FRCS.exe.
Keep the game visible and focused. Move the preview beside it if space permits.
Close the preview to stop. Restart after changing game resolution or restarting hl.exe.
The tool selects one hl.exe window whose title begins with Counter-Strike.
Windows Graphics Capture supplies video. WASAPI process loopback includes hl.exe
and its descendants, including any audio rendered by the game. No microphone,
desktop fallback, network, input automation or media files. Other local processes
with permission to open the mapping can read the feed while FRCS runs.

Check movement in the preview and increasing change counts. Play a loud sound
with the game focused. The green bar and one-second peak should rise well above
1. Packet counts alone do not establish audible sound. A frozen preview can mean
minimization or exclusive fullscreen. Gaps and clock errors are cumulative WASAPI
flags. The displayed difference compares the latest audio end to the latest
video capture, including buffering. It does not measure perceived lip sync.

PowerShell consumer example from the extracted folder
$p = .\ReadPair.ps1
$p | Select-Object Frame,Packet,OffsetMs
$p.JPEG and $p.PCM contain one image and the audio packet containing its timestamp.
OffsetMs measures time from packet start to frame. Both clocks use QPC in 100 ns units.

Local\FRCS.v2 shared memory, little endian, offsets in bytes
0 int32 latest packet number, 4 int32 latest frame number
8 int64 video timestamp, 16 int32 JPEG length, 64 JPEG bytes, width 640
128 audio slots starting at 1048576. Slot for packet i begins at
1048576 + ((i-1) % 128) * 65568. Relative offsets
0 int32 packet number, 8 int64 start timestamp, 16 int32 byte count,
20 int32 WASAPI flags, 32 signed PCM16 stereo interleaved 48000 Hz.
Read sequence before and after copying. Retry on zero or change. Skip flag 4.
Use packet numbers to detect overwrites. Only the latest video frame is retained.

Build with build.cmd on Windows 11 x64 with .NET Framework 4.8.
FRCS.exe test runs for eight seconds and appends diagnostics to test.log in
the current directory. No voice coaching or autonomous play is included.
