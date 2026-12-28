"""Separate updater and optional Desktop shortcut for the HUD."""
import subprocess as sp
import sys
from launch import ROOT, refresh

BRANCH='practice/game-overlay'

def install():
    sp.run(['powershell.exe','-NoProfile','-Command',r"""
    $ErrorActionPreference='Stop'
    $path=Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'CS Overlay.lnk'
    if (Test-Path -LiteralPath $path) { throw 'CS Overlay shortcut already exists' }
    $link=(New-Object -ComObject WScript.Shell).CreateShortcut($path)
    $link.TargetPath=(Get-Command py.exe).Source
    $link.WorkingDirectory=(Get-Location).Path
    $link.Arguments='-3 "overlay_launch.py"'
    $link.Save()
    """],cwd=ROOT,check=True)

if __name__=='__main__':
    try:
        refresh(ROOT,branch=BRANCH)
        if '--install' in sys.argv:
            install()
        sp.run([sys.executable,'-B',str(ROOT/'overlay.py')],cwd=ROOT,check=True)
    except Exception as exc:
        print(exc)
        input('Press Enter to close.')
        sys.exit(1)
