# RetroStore 0.2.0: an app store for the RetroArchive catalogue, for S60 3rd
# Edition phones (FP1 and FP2) with Python for S60 1.4.5 (Python 2.2).
# Fetches catalog.txt from a RetroStore relay over plain HTTP (old Symbian TLS
# cannot talk to today's HTTPS servers), downloads the chosen .sis/.sisx/.jar
# to the memory card and hands it to the phone's installer.
# Python 2.2: no sets, no sorted(), no enumerate(), no step slices, ASCII only.
import sys
import os
import socket
import e32
import appuifw

VERSION = u"0.2.0"
# The relay is a small HTTP server (relay/relay.py). Change it in the app with
# Options > Server address, or here for a new default.
DEFAULT_SERVER = "http://retrostore.invalid:8080/"
CFG_DIR = "C:\\Data\\retrostore\\"
FILTERS = [u"All", u"Apps", u"Games", u"Mine", u"Community"]


def to_u(s):
    if type(s) is type(u""):
        return s
    try:
        return unicode(s, "utf-8")
    except:
        return unicode(s, "latin-1")


def log(msg):
    for d in ["E:\\", "C:\\Data\\", "C:\\"]:
        try:
            f = open(d + "retrostore_log.txt", "a")
            f.write(str(msg) + "\n")
            f.close()
            return
        except:
            pass


def quote(s):
    out = []
    for ch in s:
        if ch.isalnum() or ch in "-_.~":
            out.append(ch)
        else:
            out.append("%%%02X" % ord(ch))
    return "".join(out)


def vparts(v):
    """'1.2.10' -> [1, 2, 10]; anything unreadable gives []."""
    out = []
    for p in v.strip().split("."):
        d = ""
        for ch in p:
            if ch.isdigit():
                d = d + ch
            else:
                break
        if not d:
            break
        out.append(int(d))
    return out


def newer(a, b):
    """1 if version a is newer than b (missing parts count as 0)."""
    x, y = vparts(a), vparts(b)
    if not x:
        return 0
    while len(y) < len(x):
        y.append(0)
    while len(x) < len(y):
        x.append(0)
    return x > y


def human(n):
    try:
        n = int(n)
    except:
        return u"?"
    if n >= 1048576:
        return u"%d.%d MB" % (n / 1048576, (n % 1048576) * 10 / 1048576)
    if n >= 1024:
        return u"%d KB" % (n / 1024)
    return u"%d B" % n


# ---- catalogue ------------------------------------------------------------

class Entry:
    def __init__(self, f):
        self.kind = f[0]
        self.slug = f[1]
        self.name = f[2]
        self.version = f[3]
        try:
            self.size = int(f[4])
        except:
            self.size = 0
        self.sha256 = f[5]
        self.ext = f[6]
        self.source = f[7]
        self.platform = f[8]
        self.tagline = f[9]
        self.url = f[10]


def parse_catalog(text):
    """Returns (header, [Entry]). Raises ValueError on a bad file."""
    lines = text.replace("\r", "").split("\n")
    if not lines or lines[0].find("RETROSTORE 1") != 0:
        raise ValueError("not a RetroStore catalogue")
    out = []
    for ln in lines[1:]:
        if not ln:
            continue
        f = ln.split("\t")
        if len(f) < 11:
            continue
        out.append(Entry(f))
    return lines[0], out


def matches(e, flt):
    if flt == u"Apps":
        return e.kind == "app"
    if flt == u"Games":
        return e.kind == "game"
    if flt == u"Mine":
        return e.source == "mine"
    if flt == u"Community":
        return e.source != "mine"
    return 1


# ---- tiny HTTP/1.0 client over plain sockets ---------------------------------

def split_url(url):
    if url.find("http://") != 0:
        raise ValueError("only http:// addresses work: " + url)
    rest = url[7:]
    i = rest.find("/")
    if i < 0:
        hostport, path = rest, "/"
    else:
        hostport, path = rest[:i], rest[i:]
    j = hostport.find(":")
    if j >= 0:
        host, port = hostport[:j], int(hostport[j + 1:])
    else:
        host, port = hostport, 80
    return host, port, path


class Cancelled(Exception):
    pass


def http_get(url, sink, progress=None, cancelled=None):
    """GET url. sink(data) gets the body in pieces. Returns (status, length).
    progress(done, total) is called now and then; cancelled() ends it early."""
    host, port, path = split_url(url)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect((host, port))
    s.send("GET " + path + " HTTP/1.0\r\nHost: " + host +
           "\r\nUser-Agent: RetroStore/0.1\r\nConnection: close\r\n\r\n")
    buf = ""
    while buf.find("\r\n\r\n") < 0:
        d = s.recv(2048)
        if not d:
            break
        buf = buf + d
        if len(buf) > 16384:
            raise IOError("bad response header")
    k = buf.find("\r\n\r\n")
    if k < 0:
        raise IOError("no response")
    head, body = buf[:k], buf[k + 4:]
    first = head.split("\r\n")[0].split(" ")
    status = int(first[1])
    total = -1
    for h in head.split("\r\n")[1:]:
        if h.lower().find("content-length:") == 0:
            total = int(h[15:].strip())
    done = 0
    if body:
        sink(body)
        done = len(body)
    while 1:
        if cancelled and cancelled():
            raise Cancelled()
        d = s.recv(4096)
        if not d:
            break
        sink(d)
        done = done + len(d)
        if progress:
            progress(done, total)
    # sockets are never close()d on S60 (it would drop the Wi-Fi link)
    try:
        s.shutdown(2)
    except:
        pass
    if total >= 0 and done != total:
        raise IOError("download cut short: %d of %d bytes" % (done, total))
    return status, done


def fetch_text(url):
    parts = []
    status, n = http_get(url, parts.append)
    if status != 200:
        raise IOError("server answered %d" % status)
    return "".join(parts)


def download_to(url, path, progress=None, cancelled=None):
    f = open(path, "wb")
    status = 0
    try:
        status, n = http_get(url, f.write, progress, cancelled)
    finally:
        f.close()
    if status != 200:
        try:
            os.remove(path)
        except:
            pass
        raise IOError("server answered %d" % status)
    return n


def safe_name(e):
    n = ""
    for ch in e.name + " " + e.version:
        if ch.isalnum():
            n = n + ch
        elif n and n[-1] != "_":
            n = n + "_"
    n = n.strip("_")
    return n + "." + e.ext


def install_dir():
    for d in ["E:\\Install\\", "E:\\"]:
        try:
            if not os.path.exists(d):
                if d == "E:\\Install\\" and os.path.exists("E:\\"):
                    os.mkdir(d)
            if os.path.exists(d):
                return d
        except:
            pass
    d = "C:\\Data\\Installs\\"
    try:
        if not os.path.exists(d):
            os.makedirs(d)
    except:
        pass
    return d


# ---- settings -----------------------------------------------------------

def load_cfg():
    cfg = {"server": DEFAULT_SERVER, "apid": None, "got": {}}
    try:
        f = open(CFG_DIR + "retrostore.cfg", "r")
        for ln in f.read().split("\n"):
            i = ln.find("=")
            if i < 0:
                continue
            k, v = ln[:i], ln[i + 1:].strip()
            if k == "server" and v:
                cfg["server"] = v
            elif k == "apid":
                try:
                    cfg["apid"] = int(v)
                except:
                    pass
            elif k == "got":
                j = v.find(" ")
                if j > 0:
                    cfg["got"][v[:j]] = v[j + 1:]
        f.close()
    except:
        pass
    return cfg


def save_cfg(cfg):
    try:
        if not os.path.exists(CFG_DIR):
            os.makedirs(CFG_DIR)
        f = open(CFG_DIR + "retrostore.cfg", "w")
        f.write("server=" + cfg["server"] + "\n")
        if cfg["apid"] is not None:
            f.write("apid=" + str(cfg["apid"]) + "\n")
        for k in cfg["got"].keys():
            f.write("got=" + k + " " + cfg["got"][k] + "\n")
        f.close()
    except:
        log("save cfg failed: " + str(sys.exc_info()[1]))


# ---- the app ----------------------------------------------------------------

class Store:
    def __init__(self):
        self.cfg = load_cfg()
        self.entries = []
        self.shown = []
        self.flt = u"All"
        self.header = ""
        self.cancel = 0
        self.busy = 0
        self.lock = e32.Ao_lock()
        self.content = None
        appuifw.app.title = u"RetroStore"
        appuifw.app.exit_key_handler = self.quit
        appuifw.app.menu = [
            (u"Refresh catalogue", self.refresh),
            (u"Filter", self.pick_filter),
            (u"Server address", self.set_server),
            (u"Wi-Fi / access point", self.change_ap),
            (u"About", self.about),
            (u"Exit", self.quit),
        ]
        self.show()

    def server(self):
        s = self.cfg["server"]
        if s[-1:] != "/":
            s = s + "/"
        return s

    def setup_ap(self, force=0):
        if force or self.cfg["apid"] is None:
            try:
                apid = socket.select_access_point()
            except:
                apid = None
            if apid is None:
                return 0
            self.cfg["apid"] = int(apid)
            save_cfg(self.cfg)
        try:
            apo = socket.access_point(self.cfg["apid"])
            socket.set_default_access_point(apo)
            try:
                apo.start()
            except:
                log("ap start: " + str(sys.exc_info()[1]))
            return 1
        except:
            log("ap: " + str(sys.exc_info()[1]))
            self.cfg["apid"] = None
            return 0

    def change_ap(self):
        if self.setup_ap(1):
            appuifw.note(u"Wi-Fi network saved.", "conf")

    # ---- list screen

    def label(self, e):
        v = e.version
        if v:
            v = u" " + to_u(v)
        else:
            v = u""
        t = to_u(e.name) + v
        got = self.cfg["got"].get(e.slug)
        sub = to_u(e.tagline)
        if got:
            if newer(e.version, got):
                sub = u"[UPDATE: got " + to_u(got) + u"] " + sub
            else:
                sub = u"[got " + to_u(got) + u"] " + sub
        if e.source != "mine":
            sub = sub + u" (3rd party)"
        return (t, sub)

    def show(self):
        self.shown = []
        items = []
        for e in self.entries:
            if matches(e, self.flt):
                self.shown.append(e)
                items.append(self.label(e))
        if not items:
            if self.entries:
                items = [(u"Nothing in this filter", u"")]
            else:
                items = [(u"No catalogue yet", u"Options > Refresh catalogue")]
        self.box = appuifw.Listbox(items, self.opened)
        appuifw.app.body = self.box
        appuifw.app.title = u"RetroStore: " + self.flt

    def pick_filter(self):
        i = appuifw.popup_menu(FILTERS, u"Show")
        if i is not None:
            self.flt = FILTERS[i]
            self.show()

    def opened(self):
        i = self.box.current()
        if i >= len(self.shown):
            return
        e = self.shown[i]
        lines = [u"Details", u"Download and install"]
        k = appuifw.popup_menu(lines, to_u(e.name))
        if k == 0:
            self.details(e)
        elif k == 1:
            self.fetch(e)

    def details(self, e):
        t = to_u(e.name) + u" " + to_u(e.version) + u"\n" + to_u(e.tagline)
        t = t + u"\n" + to_u(e.ext).upper() + u", " + human(e.size)
        if e.source != "mine":
            t = t + u"\nThird-party software. Rights belong to its owners."
        if e.platform == "java":
            t = t + u"\nJava ME app."
        appuifw.note(t, "info")

    # ---- network actions

    def refresh(self):
        if self.busy:
            return
        if self.cfg["server"].find(".invalid") >= 0:
            self.set_server()
            if self.cfg["server"].find(".invalid") >= 0:
                return
        if not self.setup_ap():
            return
        self.busy = 1
        appuifw.app.title = u"Loading..."
        try:
            text = fetch_text(self.server() + "catalog.txt")
            self.header, self.entries = parse_catalog(text)
            self.show()
            self.busy = 0
            self.check_self_update()
            return
        except:
            log("refresh: " + str(sys.exc_info()[1]))
            appuifw.note(u"Cannot load the catalogue: " + to_u(str(sys.exc_info()[1])) +
                         u". Check Options > Server address.", "error")
            appuifw.app.title = u"RetroStore"
        self.busy = 0

    def check_self_update(self):
        """Offers a newer RetroStore when the catalogue lists one."""
        for e in self.entries:
            if e.slug == "retrostore" and newer(e.version, str(VERSION)):
                if appuifw.query(u"RetroStore " + to_u(e.version) + u" is available (you have " +
                                 VERSION + u"). Download it?", "query"):
                    self.fetch(e)
                return
        appuifw.note(u"%d entries. RetroStore is up to date." % len(self.entries), "conf")

    def stop(self):
        self.cancel = 1

    def fetch(self, e):
        if self.busy:
            return
        if not self.setup_ap():
            return
        self.busy = 1
        self.cancel = 0
        d = install_dir()
        path = d + safe_name(e)
        old = appuifw.app.exit_key_handler
        appuifw.app.exit_key_handler = self.stop
        last = [0]

        def progress(done, total):
            pct = -1
            if total > 0:
                pct = done * 100 / total
            if pct != last[0]:
                last[0] = pct
                if pct >= 0:
                    appuifw.app.title = u"%d%% " % pct + to_u(e.name)
                else:
                    appuifw.app.title = human(done) + u" " + to_u(e.name)
            e32.ao_yield()

        try:
            url = self.server() + "get?u=" + quote(e.url)
            n = download_to(url, path, progress, lambda: self.cancel)
            if e.size and n != e.size:
                try:
                    os.remove(path)
                except:
                    pass
                raise IOError("wrong size: got %d, expected %d" % (n, e.size))
            self.cfg["got"][e.slug] = e.version or u"?"
            save_cfg(self.cfg)
            appuifw.app.exit_key_handler = old
            appuifw.app.title = u"RetroStore: " + self.flt
            self.busy = 0
            self.show()
            if appuifw.query(u"Saved to " + to_u(path) + u". Install now?", "query"):
                self.install(path)
            return
        except Cancelled:
            appuifw.note(u"Cancelled.", "info")
        except:
            log("download: " + str(sys.exc_info()[1]))
            appuifw.note(u"Download failed: " + to_u(str(sys.exc_info()[1])), "error")
        appuifw.app.exit_key_handler = old
        appuifw.app.title = u"RetroStore: " + self.flt
        self.busy = 0

    def install(self, path):
        try:
            if self.content is None:
                self.content = appuifw.Content_handler()
            try:
                self.content.open_standalone(to_u(path))
            except AttributeError:
                self.content.open(to_u(path))
        except:
            log("install: " + str(sys.exc_info()[1]))
            appuifw.note(u"Cannot start the installer. Open " + to_u(path) +
                         u" from the File manager.", "error")

    # ---- other

    def set_server(self):
        t = appuifw.query(u"Server address (http://host:port/)", "text", to_u(self.cfg["server"]))
        if t:
            self.cfg["server"] = t.encode("latin-1", "replace")
            save_cfg(self.cfg)

    def about(self):
        appuifw.note(u"RetroStore " + VERSION + u"\nCatalogue from RetroArchive.\n"
                     u"Server: " + to_u(self.server()), "info")

    def quit(self):
        self.lock.signal()

    def run(self):
        self.lock.wait()


def main():
    app = Store()
    app.run()


if not getattr(sys, "retrostore_test", 0):
    main()
