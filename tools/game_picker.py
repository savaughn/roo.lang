"""Native local game picker, run in its own process for GUI main-thread safety."""
import subprocess
import sys


def choose_path(kind):
    if kind not in ('file', 'folder'):
        raise ValueError('Choose a file or folder')
    if sys.platform == 'darwin':
        # Static AppleScript: paths never become executable script text.
        command = 'choose folder' if kind == 'folder' else 'choose file'
        script = ('try\nactivate\nreturn POSIX path of (' + command +
                  ' with prompt "Select a Saturn game ' + kind + '")\n'
                  'on error number -128\nreturn ""\nend try')
        return subprocess.run(['osascript', '-e', script], check=True,
                              capture_output=True, text=True).stdout.rstrip('\n')
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    try:
        if kind == 'folder':
            return filedialog.askdirectory(parent=root, title='Select a Saturn game folder')
        return filedialog.askopenfilename(
            parent=root, title='Select a Saturn game file',
            filetypes=[('Game images and archives', '*.cue *.bin *.iso *.zip'),
                       ('All files', '*')])
    finally:
        root.destroy()


if __name__ == '__main__':
    try:
        print(choose_path(sys.argv[1]), end='')
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
