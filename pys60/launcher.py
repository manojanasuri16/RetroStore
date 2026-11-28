# RetroStore starter: imports the app and shows any load error on screen
# and in the log. Python 2.2 compatible.
import sys
import os

UID = "e7a3d5ce"


def _log(msg):
    for d in ["E:\\", "C:\\Data\\", "C:\\"]:
        try:
            f = open(d + "retrostore_log.txt", "a")
            f.write(msg + "\n")
            f.close()
            return
        except:
            pass


for _drive in ["C", "E"]:
    _p = _drive + ":\\private\\" + UID + "\\"
    if os.path.exists(_p + "rstore_app.py"):
        if _p not in sys.path:
            sys.path.insert(0, _p)

import appuifw

try:
    import rstore_app  # runs the app
except:
    _t = str(sys.exc_info()[1])
    try:
        import traceback
        _t = "".join(apply(traceback.format_exception, sys.exc_info()))
    except:
        pass
    _log("LAUNCH ERROR:\n" + _t)
    try:
        appuifw.note(unicode("RetroStore could not start: " + str(sys.exc_info()[1]), "latin-1"), "error")
    except:
        pass
