"""Update a dedicated Windows checkout and run the current Game Copilot."""
import os
from pathlib import Path
import subprocess as sp
import sys
import time

URL = 'https://github.com/dhakhovsky/cs.git'
BRANCH = 'practice/bhop-coach'
ROOT = Path(__file__).resolve().parent

def refresh(root, url=URL, branch=BRANCH):
    def git(*args):
        return sp.check_output(['git','-C',str(root),*args],text=True).strip()
    if git('remote','get-url','origin') != url or git('branch','--show-current') != branch:
        raise RuntimeError('Unexpected checkout or branch. Update cancelled.')
    if git('status','--porcelain','--untracked-files=no'):
        raise RuntimeError('Tracked files have local edits. Update cancelled.')
    git('fetch','--no-tags','origin','refs/heads/'+branch)
    target = git('rev-parse','FETCH_HEAD')
    git('merge','--ff-only',target)
    if git('rev-parse','HEAD') != target:
        raise RuntimeError('Local checkout differs from remote. Launch cancelled.')
    print('Game Copilot version',target[:12],flush=True)

def shortcut():
    sp.run(['powershell.exe','-NoProfile','-Command',r"""
    $ErrorActionPreference='Stop'
    $path=Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Game Copilot.lnk'
    if (Test-Path -LiteralPath $path) { throw 'Desktop shortcut already exists' }
    $link=(New-Object -ComObject WScript.Shell).CreateShortcut($path)
    $link.TargetPath=(Get-Command py.exe).Source
    $link.WorkingDirectory=(Get-Location).Path
    $link.Arguments='-3 "launch.py"'
    $link.Save()
    """],cwd=ROOT,check=True)

def running(name):
    listing=sp.check_output(['tasklist','/FI','IMAGENAME eq '+name,'/FO','CSV','/NH'])
    return b'"'+name.lower().encode()+b'"' in listing.lower()

def start():
    if not running('hl.exe'):
        os.startfile('steam://rungameid/10')
    for _ in range(120):
        if running('hl.exe'):
            break
        time.sleep(1)
    else:
        raise RuntimeError('Steam did not start CS 1.6 within two minutes.')
    import ctypes as c
    user=c.WinDLL('user32')
    title=c.create_unicode_buffer(256)
    @c.WINFUNCTYPE(c.c_int,c.c_void_p,c.c_ssize_t)
    def inspect_window(hwnd,unused):
        if user.IsWindowVisible(c.c_void_p(hwnd)):
            user.GetWindowTextW(c.c_void_p(hwnd),title,256)
            if title.value.startswith('Counter-Strike'):
                found.append(hwnd)
                return 0
        return 1
    for _ in range(90):
        found=[]
        user.EnumWindows(inspect_window,0)
        if found:
            break
        time.sleep(1)
    else:
        raise RuntimeError('Focus the CS window and try again.')
    capture=None
    try:
        if not running('FRCS.exe'):
            capture=sp.Popen([str(ROOT/'FRCS.exe')],cwd=ROOT)
        k=c.WinDLL('kernel32')
        k.OpenFileMappingW.restype=c.c_void_p
        for _ in range(150):
            h=k.OpenFileMappingW(4,0,r'Local\FRCS.v2')
            if h:
                k.CloseHandle(c.c_void_p(h))
                break
            if capture and capture.poll() is not None:
                raise RuntimeError('FRCS exited during startup.')
            time.sleep(.2)
        else:
            raise RuntimeError('FRCS did not open the feed.')
        jump=os.getenv('CS_JUMP','up')
        print('Local mode. Jump:',jump,'| F8 start/pause | F9 quit',flush=True)
        sp.run([sys.executable,'-B','game_copilot.py','--jump',jump],cwd=ROOT,check=True)
    finally:
        if capture and capture.poll() is None:
            capture.terminate()
            capture.wait()

if __name__=='__main__':
    try:
        if sys.argv[1:]==['--start']:
            start()
        else:
            refresh(ROOT)
            if '--install' in sys.argv:
                shortcut()
            sys.exit(sp.call([sys.executable,'-B',str(ROOT/'launch.py'),'--start'],cwd=ROOT))
    except Exception as error:
        print(error)
        input('Press Enter to close.')
        sys.exit(1)
