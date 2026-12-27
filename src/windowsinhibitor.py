import os
import sys
import ctypes
import subprocess


class WindowsInhibitor:
    '''
    Prevent OS sleep/hibernate on Windows and macOS; Windows code from:
    https://github.com/h3llrais3r/Deluge-PreventSuspendPlus/blob/master/preventsuspendplus/core.py
    '''
    ES_CONTINUOUS        = 0x80000000
    ES_SYSTEM_REQUIRED   = 0x00000001
    ES_AWAYMODE_REQUIRED = 0x00000040

    def __init__(self):
        self._caffeinate_proc = None

    def inhibit(self):
        if os.name == 'nt':  # Prevent Windows from going to sleep
            try:
                ctypes.windll.kernel32.SetThreadExecutionState(
                    WindowsInhibitor.ES_CONTINUOUS |
                    WindowsInhibitor.ES_SYSTEM_REQUIRED)
            except Exception:
                return False
            return True
        elif sys.platform == 'darwin':  # Prevent macOS from going to sleep
            try:
                if self._caffeinate_proc is None or self._caffeinate_proc.poll() is not None:
                    self._caffeinate_proc = subprocess.Popen(
                        ['caffeinate', '-i', '-w', str(os.getpid())]
                    )
            except Exception:
                self._caffeinate_proc = None
                return False
            return True
        else:
            return False

    def uninhibit(self):
        if os.name == 'nt':  # Allow Windows to go to sleep
            try:
                ctypes.windll.kernel32.SetThreadExecutionState(
                    WindowsInhibitor.ES_CONTINUOUS)
            except Exception:
                return False
            return True
        elif sys.platform == 'darwin':  # Allow macOS to go to sleep
            if self._caffeinate_proc is not None:
                try:
                    self._caffeinate_proc.terminate()
                    self._caffeinate_proc.wait(timeout=2)
                except Exception:
                    try:
                        self._caffeinate_proc.kill()
                    except Exception:
                        pass
                finally:
                    self._caffeinate_proc = None
            return True
        else:
            return False


if __name__ == "__main__":
    # Running this will prevent the computer from going to sleep
    # until you press a key to end the program
    osSleep = WindowsInhibitor()
    print("no sleep = ", osSleep.inhibit())
    try:
        raw_input("Press Enter to continue...")
    except NameError:
        input("Press Enter to continue...")

    if osSleep:
        print("stop no sleep = ", osSleep.uninhibit())
