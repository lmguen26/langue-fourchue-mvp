"""Single workstation launcher (no dependencies). Does not install a service."""
import sys,subprocess,webbrowser,time
from pathlib import Path
from urllib.request import urlopen
import json

def main():
    root=Path(__file__).resolve().parent.parent
    cmd=[sys.executable,str(root/"backend"/"server.py")]
    try:
        with urlopen("http://127.0.0.1:8765/api/health",timeout=1) as response:
            if json.load(response).get("mode")=="sqlite":
                print("Existing LF server; use its access code.")
                webbrowser.open("http://127.0.0.1:8765")
                return
    except OSError: pass
    proc=subprocess.Popen(cmd,cwd=root)
    try:
        for _ in range(40):
            if proc.poll() is not None: raise SystemExit("Server exited; check terminal")
            try:
                with urlopen("http://127.0.0.1:8765/api/health",timeout=1) as response:
                    if json.load(response).get("mode")=="sqlite":
                        webbrowser.open("http://127.0.0.1:8765")
                        break
            except OSError: time.sleep(.25)
        else: raise SystemExit("Server not reachable")
        proc.wait()
    except KeyboardInterrupt: pass
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait()
if __name__=="__main__": main()
