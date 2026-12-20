@echo off
cd /d "%~dp0"
set w=%windir%\System32\WinMetadata
%windir%\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /unsafe /r:System.Runtime.dll /platform:x64 /target:winexe /r:System.Runtime.WindowsRuntime.dll /r:%w%\Windows.Graphics.winmd /r:%w%\Windows.Foundation.winmd /r:%w%\Windows.Media.winmd FRCS.cs
