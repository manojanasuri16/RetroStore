# RetroStore 0.7.0: an app store for the RetroArchive catalogue, for S60 3rd
# Edition phones (FP1 and FP2) with Python for S60 1.4.5 (Python 2.2).
# Fetches catalog.txt and the chosen .sis/.sisx/.jar straight from GitHub over
# HTTPS with the bundled native module retrotls.pyd (BearSSL, TLS 1.2), or,
# when that is missing or Options > Connection says Relay, through a RetroStore
# relay over plain HTTP. Downloads go to the memory card and are handed to the
# phone's installer.
# Python 2.2: no sets, no sorted(), no enumerate(), no step slices, ASCII only.
import sys
import os
import socket
import e32
import appuifw
import graphics
import key_codes

VERSION = u"0.7.0"
# The relay is a small HTTP server (relay/relay.py). Change it in the app with
# Options > Server address, or here for a new default.
DEFAULT_SERVER = "http://192.168.1.10:1750/"   # test relay on the owner's PC
CATALOG_URL = "https://manojanasuri16.github.io/RetroArchive/catalog.txt"
CFG_DIR = "C:\\Data\\retrostore\\"
ICON_DIR = CFG_DIR + "icons\\"
ICON = 44
CELL_H = 80
TABS_H = 28
INFO_H = 22
COLS = 3
# RetroArchive colours
C_BG = 0xE5D3AE
C_CARD = 0xFBF3E2
C_INK = 0x111111
C_SEL = 0x78A2D6
C_RED = 0xD65A5A
C_GREEN = 0x3A8A3A
C_GREY = 0x6B6150
C_TAB = 0x2D4F7C
C_TABOFF = 0xB8C8E0
TILE_COL = [0xD65A5A, 0x78A2D6, 0x6B8E5A, 0xC9A04A, 0x8A6FB0, 0x4F8A8B]
try:
    _AA = graphics.FONT_ANTIALIAS
    _BOLD = graphics.FONT_BOLD
except:
    _AA = 0
    _BOLD = 0
# scalable fonts need S60 3rd FP1+; older/odd firmware falls back to the named ones
FONTS = {
    "title": (None, 18, _BOLD | _AA),
    "name": (None, 15, _BOLD | _AA),
    "text": (None, 14, _AA),
    "small": (None, 12, _AA),
    "smallb": (None, 12, _BOLD | _AA),
    "tab": (None, 13, _BOLD | _AA),
}
FALLBACK = {"title": "title", "name": "title", "text": "normal", "small": "dense",
            "smallb": "dense", "tab": "dense"}
_font_ok = [None]
TABS = [u"Apps", u"Games", u"Mine"]


# Native HTTPS module (retrotls.pyd in \\sys\\bin). None = relay only.
retrotls = None
try:
    import retrotls
except:
    try:
        import imp
        retrotls = imp.load_dynamic("retrotls", "retrotls.pyd")
    except:
        retrotls = None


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


def scaled(done, total, span):
    """span * done / total without overflowing: Python 2.2 turns a product over
    2^31 into a long, which the drawing calls reject (10 MB * 202 did)."""
    if total <= 0:
        return 0
    d = done
    t = total
    if t > 1000000:
        d = d / 1024
        t = t / 1024
    if d > t:
        d = t
    return span * d / t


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
        self.icon = ""
        self.summary = ""
        if len(f) > 11:
            self.icon = f[11]
        if len(f) > 12:
            self.summary = f[12]
        if not self.summary:
            self.summary = self.tagline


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
    return 1


def fnt(name):
    if _font_ok[0] == 0:
        return FALLBACK[name]
    return FONTS[name]


def check_fonts(c):
    if _font_ok[0] is not None:
        return
    try:
        c.text((0, 10), u"x", fill=0, font=FONTS["text"])
        c.measure_text(u"x", font=FONTS["text"])
        _font_ok[0] = 1
    except:
        _font_ok[0] = 0


def tw(c, text, f):
    """Width of text in pixels (measured when the phone can, else estimated)."""
    try:
        return c.measure_text(text, font=fnt(f))[1]
    except:
        return len(text) * 7


def wrap_px(c, text, f, maxw, maxlines):
    """Greedy word wrap by pixel width, at most maxlines lines, ending in '...'."""
    lines = []
    cur = u""
    for w in text.split(u" "):
        if not w:
            continue
        t = w
        if cur:
            t = cur + u" " + w
        if cur and tw(c, t, f) > maxw:
            lines.append(cur)
            cur = w
        else:
            cur = t
        while len(cur) > 1 and tw(c, cur, f) > maxw:
            n = len(cur)
            while n > 1 and tw(c, cur[:n], f) > maxw:
                n = n - 1
            lines.append(cur[:n])
            cur = cur[n:]
    if cur:
        lines.append(cur)
    if len(lines) > maxlines:
        lines = lines[:maxlines]
        last = lines[-1]
        while len(last) > 1 and tw(c, last + u"...", f) > maxw:
            last = last[:-1]
        lines[-1] = last + u"..."
    return lines


def fit_px(c, text, f, maxw):
    """text cut with '...' so it is at most maxw pixels wide."""
    if tw(c, text, f) <= maxw:
        return text
    while len(text) > 1 and tw(c, text + u"...", f) > maxw:
        text = text[:-1]
    return text + u"..."


def tile(c, x0, y0, x1, y1, fill, off=3):
    """A box with a hard ink shadow, like the site's cards."""
    c.rectangle((x0 + off, y0 + off, x1 + off, y1 + off), outline=C_INK, fill=C_INK)
    c.rectangle((x0, y0, x1, y1), outline=C_INK, fill=fill, width=2)


# ---- grid layout (pure functions, tested on the PC) ----------------------------

def wrap_name(name, maxc):
    """Splits a name over at most two lines of maxc characters."""
    words = name.split(" ")
    lines = [""]
    for w in words:
        cur = lines[-1]
        if not cur:
            lines[-1] = w
        elif len(cur) + 1 + len(w) <= maxc:
            lines[-1] = cur + " " + w
        elif len(lines) < 2:
            lines.append(w)
        else:
            lines[-1] = cur + " " + w
    out = []
    for ln in lines[:2]:
        if len(ln) > maxc:
            ln = ln[:maxc - 1] + "~"
        out.append(ln)
    return out


def wrap_text(text, maxc, maxlines):
    """Greedy word wrap into at most maxlines lines of maxc characters."""
    lines = []
    cur = ""
    for w in text.split(" "):
        if not w:
            continue
        if cur and len(cur) + 1 + len(w) > maxc:
            lines.append(cur)
            cur = ""
        while len(w) > maxc:
            lines.append(w[:maxc])
            w = w[maxc:]
        if cur:
            cur = cur + " " + w
        else:
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > maxlines:
        lines = lines[:maxlines]
        lines[-1] = lines[-1][:maxc - 3] + "..."
    return lines


def cell_xy(i, cw, ch, top_row):
    """Top-left corner of grid cell i, given the first visible row."""
    return ((i % COLS) * cw, (i / COLS - top_row) * ch)


def scroll_to(cur, rows_vis, top_row):
    row = cur / COLS
    if row < top_row:
        return row
    if row >= top_row + rows_vis:
        return row - rows_vis + 1
    return top_row


def tile_colour(slug):
    n = 0
    for ch in slug:
        n = (n * 31 + ord(ch)) % 9973
    return TILE_COL[n % len(TILE_COL)]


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
    log("GET " + url)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.settimeout(20)
    except:
        log("settimeout not available")
    log("connecting to " + host + ":" + str(port))
    s.connect((host, port))
    log("connected")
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
    log("status " + str(status))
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


def tls_download(url, path, progress=None, cancelled=None, iap=None, rt=None):
    """Downloads https url to path with retrotls, polling its status. Returns the
    size. Raises Cancelled, or IOError with RetroTLS's message on any error."""
    if rt is None:
        rt = retrotls
    log("GET (tls) " + url)
    if iap:
        h = rt.start(url, path, iap)
    else:
        h = rt.start(url, path)
    try:
        while 1:
            st = rt.status(h)
            if st[0] >= rt.DONE:
                break
            if cancelled and cancelled():
                rt.cancel(h)
            if progress and st[0] == rt.BODY:
                progress(st[1], st[2])
            e32.ao_sleep(0.2)
        info = rt.info(h)
    finally:
        rt.close(h)
    err = info[0]
    log("tls: " + str(info[4]) + " (err %d, detail %d, http %d)" % (err, info[1], info[2]))
    if err == rt.E_CANCEL or st[0] == rt.CANCELLED:
        raise Cancelled()
    if err != 0:
        raise IOError(str(info[4]))
    n = st[1]
    try:
        n = os.path.getsize(path)
    except:
        pass
    if progress:
        progress(n, n)
    return n


def tls_fetch_text(url, path, iap=None, rt=None):
    tls_download(url, path, None, None, iap, rt)
    f = open(path, "r")
    t = f.read()
    f.close()
    try:
        os.remove(path)
    except:
        pass
    return t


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
    cfg = {"server": DEFAULT_SERVER, "apid": None, "got": {}, "conn": "direct"}
    try:
        f = open(CFG_DIR + "retrostore.cfg", "r")
        for ln in f.read().split("\n"):
            i = ln.find("=")
            if i < 0:
                continue
            k, v = ln[:i], ln[i + 1:].strip()
            if k == "srv" and v:
                cfg["server"] = v
            elif k == "conn" and v in ["direct", "relay"]:
                cfg["conn"] = v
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
        f.write("srv=" + cfg["server"] + "\n")
        f.write("conn=" + cfg.get("conn", "direct") + "\n")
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
        self.canvas = None
        self.cur = 0
        self.top_row = 0
        self.icons = {}
        self.icon_fail = {}
        self.icon_timer = None
        self.net_ready = 0
        self.flt = TABS[0]
        self.mode = "grid"
        self.status = u""
        self.toast = u""
        self.toast_timer = None
        self.loading = 0
        self.boot_timer = None
        self.page_entry = None
        self.pcanvas = None
        self.dl = None
        self.tabs_ok = 1
        self.header = ""
        self.cancel = 0
        self.busy = 0
        self.lock = e32.Ao_lock()
        self.content = None
        try:
            appuifw.app.screen = "large"
        except:
            pass
        self.load_cached()
        self.show()
        if not self.entries:
            # first run: fetch the catalogue by itself instead of showing an empty screen
            self.boot_timer = e32.Ao_timer()
            self.boot_timer.after(0.6, self.refresh)

    def load_cached(self):
        try:
            f = open(CFG_DIR + "catalog.txt", "r")
            t = f.read()
            f.close()
            self.header, self.entries = parse_catalog(t)
        except:
            self.entries = []

    def server(self):
        s = self.cfg["server"]
        if s[-1:] != "/":
            s = s + "/"
        return s

    def direct(self):
        """1 when downloads go straight to GitHub over HTTPS (retrotls)."""
        return retrotls is not None and self.cfg.get("conn", "direct") == "direct"

    def get_file(self, url, path, progress=None, cancelled=None):
        if self.direct():
            return tls_download(url, path, progress, cancelled, self.cfg["apid"])
        return download_to(self.server() + "get?u=" + quote(url), path, progress, cancelled)

    def set_conn(self):
        if retrotls is None:
            appuifw.note(u"retrotls.pyd is not installed, so only the relay works.", "info")
            self.cfg["conn"] = "relay"
            save_cfg(self.cfg)
            return
        i = appuifw.popup_menu([u"Direct HTTPS (default)", u"Relay"], u"Connection")
        if i is None:
            return
        self.cfg["conn"] = ["direct", "relay"][i]
        save_cfg(self.cfg)
        if i == 1 and self.cfg["server"].find(".invalid") >= 0:
            self.set_server()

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
            log("access point " + str(self.cfg["apid"]))
            self.net_ready = 1
            try:
                apo.start()
                log("ap started, ip " + str(apo.ip()))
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
        for e in self.entries:
            if matches(e, self.flt):
                self.shown.append(e)
        if self.cur >= len(self.shown):
            self.cur = 0
        if self.canvas is None:
            self.canvas = appuifw.Canvas(redraw_callback=self.redraw)
            c = self.canvas
            # d-pad and keypad 2/4/6/8 move around the grid in two dimensions; going
            # past the left or right edge moves to the neighbouring tab, and the
            # keys 1 and 3 switch tabs from anywhere
            c.bind(key_codes.EKeyUpArrow, lambda self=self: self.nav("up"))
            c.bind(key_codes.EKeyDownArrow, lambda self=self: self.nav("down"))
            c.bind(key_codes.EKeyLeftArrow, lambda self=self: self.nav("left"))
            c.bind(key_codes.EKeyRightArrow, lambda self=self: self.nav("right"))
            c.bind(key_codes.EKeySelect, self.opened)
            for code, name in [(key_codes.EKey2, "up"), (key_codes.EKey8, "down"),
                               (key_codes.EKey4, "left"), (key_codes.EKey6, "right"),
                               (key_codes.EKey5, "select"), (key_codes.EKey1, "prevtab"),
                               (key_codes.EKey3, "nexttab")]:
                try:
                    c.bind(code, lambda self=self, name=name: self.nav(name))
                except:
                    pass
        self.set_grid_ui()
        self.fit_scroll()
        self.redraw()
        self.start_icons()

    def set_grid_ui(self):
        """Grid screen: tabs (Apps / Games / Mine), grid menu, exit key quits."""
        self.mode = "grid"
        a = appuifw.app
        a.body = self.canvas
        a.title = u"RetroStore"
        a.exit_key_handler = self.quit
        menu = [(u"Refresh catalogue", self.refresh),
                (u"Connection", self.set_conn),
                (u"Server address", self.set_server),
                (u"Wi-Fi / access point", self.change_ap),
                (u"About", self.about),
                (u"Exit", self.quit)]
        a.menu = menu

    def next_tab(self, d):
        i = (TABS.index(self.flt) + d) % len(TABS)
        self.tab_changed(i)

    def tab_changed(self, i):
        if self.mode != "grid" or i < 0 or i >= len(TABS) or TABS[i] == self.flt:
            return
        self.flt = TABS[i]
        self.cur = 0
        self.top_row = 0
        self.show()

    def nav(self, k):
        """One key press on the grid."""
        if self.mode != "grid":
            return
        n = len(self.shown)
        if k == "prevtab":
            self.next_tab(-1)
        elif k == "nexttab":
            self.next_tab(1)
        elif k == "select":
            self.opened()
        elif k == "left":
            if n and self.cur % COLS > 0:
                self.move(-1)
            else:
                self.next_tab(-1)
        elif k == "right":
            if n and self.cur % COLS < COLS - 1 and self.cur + 1 < n:
                self.move(1)
            else:
                self.next_tab(1)
        elif k == "up":
            self.move(-COLS)
        elif k == "down":
            if n and self.cur + COLS >= n and self.cur / COLS < (n - 1) / COLS:
                self.cur = n - 1     # a shorter last row: land on its last icon
                self.fit_scroll()
                self.redraw()
            else:
                self.move(COLS)

    def move(self, d):
        if self.mode != "grid":
            return
        n = len(self.shown)
        if not n:
            return
        i = self.cur + d
        if i < 0 or i >= n:
            return
        self.cur = i
        self.fit_scroll()
        self.redraw()

    def fit_scroll(self):
        w, h = self.canvas.size
        rows = max((h - TABS_H - INFO_H) / CELL_H, 1)
        self.top_row = scroll_to(self.cur, rows, self.top_row)

    # ---- drawing

    def get_icon(self, e):
        if self.icons.has_key(e.slug):
            return self.icons[e.slug]
        return None

    def draw_icon(self, c, e, x, y, size):
        img = self.get_icon(e)
        if img is not None:
            c.rectangle((x + 3, y + 3, x + size + 3, y + size + 3), outline=C_INK, fill=C_INK)
            c.blit(img, target=(x, y))
            c.rectangle((x, y, x + size, y + size), outline=C_INK, width=2)
        else:
            tile(c, x, y, x + size, y + size, tile_colour(e.slug))
            t = to_u(e.name[:1].upper())
            c.text((x + (size - tw(c, t, "title")) / 2, y + size / 2 + 7), t, fill=0xFFFFFF, font=fnt("title"))

    def draw_cell(self, c, i, x, y, cw):
        e = self.shown[i]
        if i == self.cur:
            tile(c, x + 3, y + 1, x + cw - 6, y + CELL_H - 4, C_SEL, 3)
        ix = x + (cw - ICON) / 2 - 1
        iy = y + 6
        self.draw_icon(c, e, ix, iy, ICON)
        got = self.cfg["got"].get(e.slug)
        if got:
            if newer(e.version, got):
                c.rectangle((ix + ICON - 12, iy - 6, ix + ICON + 6, iy + 10), outline=C_INK, fill=C_RED, width=2)
                c.text((ix + ICON - 7, iy + 6), u"!", fill=0xFFFFFF, font=fnt("smallb"))
            else:
                c.rectangle((ix + ICON - 12, iy - 6, ix + ICON + 6, iy + 10), outline=C_INK, fill=C_GREEN, width=2)
                c.text((ix + ICON - 8, iy + 6), u"v", fill=0xFFFFFF, font=fnt("smallb"))
        ty = iy + ICON + 13
        for ln in wrap_px(c, to_u(e.name), "small", cw - 12, 2):
            c.text((x + (cw - tw(c, ln, "small")) / 2, ty), ln, fill=C_INK, font=fnt("small"))
            ty = ty + 12

    def redraw(self, rect=None):
        c = self.canvas
        if c is None:
            return
        w, h = c.size
        check_fonts(c)
        c.clear(C_BG)
        gh = h - TABS_H - INFO_H
        if not self.shown:
            if self.entries:
                msg = u"Nothing in this tab"
                sub = u""
            elif self.loading:
                msg = u"Loading the catalogue..."
                sub = u"One moment"
            else:
                msg = u"No catalogue yet"
                sub = u"Options > Refresh catalogue"
            c.text((14, TABS_H + gh / 2 - 4), msg, fill=C_INK, font=fnt("title"))
            c.text((14, TABS_H + gh / 2 + 18), sub, fill=C_GREY, font=fnt("small"))
        else:
            cw = w / COLS
            rows_vis = max(gh / CELL_H, 1)
            first = self.top_row * COLS
            last = first + (rows_vis + 1) * COLS
            i = first
            while i < len(self.shown) and i < last:
                x, y = cell_xy(i, cw, CELL_H, self.top_row)
                y = y + TABS_H
                if y < h - INFO_H:
                    self.draw_cell(c, i, x, y, cw)
                i = i + 1
            total_rows = (len(self.shown) + COLS - 1) / COLS
            if total_rows > rows_vis:
                bh = gh * rows_vis / total_rows
                by = TABS_H + gh * self.top_row / total_rows
                c.rectangle((w - 4, by, w - 1, by + bh), outline=C_INK, fill=C_INK)
        self.draw_tabs(c, w)
        self.draw_info(c, w, h)

    def draw_info(self, c, w, h):
        """Bottom strip: a short message, else the highlighted app's one-liner."""
        y = h - INFO_H
        if self.toast:
            c.rectangle((0, y, w, h), outline=C_SEL, fill=C_SEL)
            c.text((8, h - 8), fit_px(c, self.toast, "smallb", w - 16), fill=C_INK, font=fnt("smallb"))
            return
        c.rectangle((0, y, w, h), outline=C_INK, fill=C_INK)
        if self.shown and self.cur < len(self.shown):
            e = self.shown[self.cur]
            n = to_u(e.name)
            nw = tw(c, n, "smallb")
            c.text((8, h - 8), n, fill=0xFFFFFF, font=fnt("smallb"))
            c.text((8 + nw + 8, h - 8), fit_px(c, to_u(e.tagline), "small", w - 24 - nw), fill=C_TABOFF, font=fnt("small"))
        else:
            c.text((8, h - 8), u"Arrows: move   1 / 3: change tab", fill=C_TABOFF, font=fnt("small"))

    def draw_tabs(self, c, w):
        """Blue tab bar like RetroTele's: the open tab is white with an underline."""
        c.rectangle((0, 0, w, TABS_H), outline=C_TAB, fill=C_TAB)
        tabw = w / len(TABS)
        i = 0
        for t in TABS:
            x = i * tabw
            if t == self.flt:
                colour = 0xFFFFFF
                c.rectangle((x + 8, TABS_H - 5, x + tabw - 8, TABS_H - 2), outline=0xFFFFFF, fill=0xFFFFFF)
            else:
                colour = C_TABOFF
            c.text((x + (tabw - tw(c, t, "tab")) / 2, 18), t, fill=colour, font=fnt("tab"))
            i = i + 1

    def show_toast(self, text, secs=2.5):
        self.toast = text
        if self.toast_timer is None:
            self.toast_timer = e32.Ao_timer()
        self.toast_timer.cancel()
        self.toast_timer.after(secs, self.clear_toast)
        if self.mode == "grid":
            self.redraw()

    def clear_toast(self):
        self.toast = u""
        if self.mode == "grid":
            self.redraw()

    # ---- icons: cached on the phone, fetched one at a time when idle

    def icon_path(self, e):
        return ICON_DIR + e.slug + ".png"

    def load_icon(self, e):
        try:
            img = graphics.Image.open(self.icon_path(e))
            self.icons[e.slug] = img.resize((ICON, ICON), keepaspect=1)
            return 1
        except:
            log("icon load " + e.slug + ": " + str(sys.exc_info()[1]))
            return 0

    def start_icons(self):
        if self.icon_timer is None:
            self.icon_timer = e32.Ao_timer()
        self.icon_timer.cancel()
        self.icon_timer.after(0.3, self.next_icon)

    def next_icon(self):
        """Loads (or downloads) one icon per tick, visible rows first."""
        if self.busy or not self.shown or self.mode != "grid":
            return
        w, h = self.canvas.size
        first = self.top_row * COLS
        order = []
        i = first
        while i < len(self.shown) and i < first + ((h - TABS_H) / CELL_H + 1) * COLS:
            order.append(self.shown[i])
            i = i + 1
        for e in self.shown:
            order.append(e)
        for e in order:
            if self.icons.has_key(e.slug) or self.icon_fail.has_key(e.slug):
                continue
            if os.path.exists(self.icon_path(e)):
                if not self.load_icon(e):
                    self.icon_fail[e.slug] = 1
            elif e.icon and self.net_ready:
                try:
                    if not os.path.exists(ICON_DIR):
                        os.makedirs(ICON_DIR)
                    self.get_file(e.icon, self.icon_path(e))
                    self.load_icon(e)
                except:
                    log("icon fetch " + e.slug + ": " + str(sys.exc_info()[1]))
                    self.icon_fail[e.slug] = 1
            else:
                continue
            self.redraw()
            self.icon_timer.after(0.2, self.next_icon)
            return

    # ---- app page: icon, name, summary, download, progress

    def opened(self):
        if self.cur >= len(self.shown):
            return
        self.open_page(self.shown[self.cur])

    def open_page(self, e):
        self.mode = "page"
        self.page_entry = e
        self.dl = None
        self.status = u""
        if self.pcanvas is None:
            self.pcanvas = appuifw.Canvas(redraw_callback=self.redraw_page)
            self.pcanvas.bind(key_codes.EKeySelect, self.page_download)
            try:
                self.pcanvas.bind(key_codes.EKey5, self.page_download)
            except:
                pass
        a = appuifw.app
        try:
            a.set_tabs([], None)
        except:
            pass
        a.body = self.pcanvas
        a.title = to_u(e.name)
        a.exit_key_handler = self.page_back
        a.menu = [(u"Download and install", self.page_download),
                  (u"Back to list", self.close_page),
                  (u"Exit", self.quit)]
        self.redraw_page()

    def page_back(self):
        if self.busy:
            self.cancel = 1
        else:
            self.close_page()

    def close_page(self):
        if self.busy:
            return
        self.mode = "grid"
        self.page_entry = None
        self.show()

    def page_download(self):
        if self.mode == "page" and self.page_entry is not None:
            self.fetch(self.page_entry)

    def redraw_page(self, rect=None):
        c = self.pcanvas
        e = self.page_entry
        if c is None or e is None:
            return
        w, h = c.size
        check_fonts(c)
        c.clear(C_BG)
        # header band: kind on the left, who made it on the right
        c.rectangle((0, 0, w, TABS_H), outline=C_TAB, fill=C_TAB)
        if e.kind == "game":
            kind = u"GAME"
        else:
            kind = u"APP"
        c.text((10, 18), kind, fill=0xFFFFFF, font=fnt("tab"))
        if e.source == "mine":
            who = u"MINE"
        else:
            who = u"3RD PARTY"
        c.text((w - 10 - tw(c, who, "tab"), 18), who, fill=C_TABOFF, font=fnt("tab"))
        # hero: icon, name, version / type / size
        self.draw_icon(c, e, 12, 40, ICON + 8)
        y = 58
        for ln in wrap_px(c, to_u(e.name), "title", w - 100, 2):
            c.text((82, y), ln, fill=C_INK, font=fnt("title"))
            y = y + 21
        meta = u""
        if e.version:
            meta = u"v" + to_u(e.version) + u"   "
        meta = meta + to_u(e.ext).upper() + u"   " + human(e.size)
        c.text((82, 40 + ICON + 8 - 2), fit_px(c, meta, "small", w - 92), fill=C_GREY, font=fnt("small"))
        # summary card
        top = 110
        bot = h - 66
        tile(c, 10, top, w - 14, bot, C_CARD, 3)
        lines = max((bot - top - 14) / 17, 1)
        y = top + 20
        for ln in wrap_px(c, to_u(e.summary), "text", w - 46, lines):
            c.text((18, y), ln, fill=C_INK, font=fnt("text"))
            y = y + 17
        # status line
        got = self.cfg["got"].get(e.slug)
        msg = u""
        col = C_GREY
        if self.dl is not None:
            msg = u"Exit key: cancel"
        elif self.status:
            msg = self.status
            col = C_INK
        elif got and newer(e.version, got):
            msg = u"Update available (you have " + to_u(got) + u")"
            col = C_RED
        elif got:
            msg = u"Downloaded v" + to_u(got)
            col = C_GREEN
        elif e.source != "mine":
            msg = u"3rd party: rights belong to owners"
        c.text((12, h - 50), fit_px(c, msg, "smallb", w - 24), fill=col, font=fnt("smallb"))
        # button, or the progress bar while downloading
        y0 = h - 42
        y1 = h - 10
        if self.dl is not None:
            done, total = self.dl
            tile(c, 12, y0, w - 16, y1, 0xFFFFFF, 3)
            if total > 0:
                fw = scaled(done, total, w - 32 - 6)
                if fw > 0:
                    c.rectangle((15, y0 + 3, 15 + fw, y1 - 3), outline=C_SEL, fill=C_SEL)
                label = u"%d%%   %s of %s" % (scaled(done, total, 100), human(done), human(total))
            else:
                label = human(done)
            c.text(((w - 4 - tw(c, label, "smallb")) / 2, y0 + 20), label, fill=C_INK, font=fnt("smallb"))
        else:
            tile(c, 12, y0, w - 16, y1, C_SEL, 3)
            if got and newer(e.version, got):
                btn = u"Update"
            elif got:
                btn = u"Download again"
            else:
                btn = u"Download and install"
            c.text(((w - 4 - tw(c, btn, "name")) / 2, y0 + 21), btn, fill=C_INK, font=fnt("name"))

    # ---- network actions

    def refresh(self):
        if self.busy:
            return
        if not self.direct() and self.cfg["server"].find(".invalid") >= 0:
            self.set_server()
            if self.cfg["server"].find(".invalid") >= 0:
                return
        if not self.setup_ap():
            return
        self.busy = 1
        self.loading = 1
        if self.mode == "grid":
            self.redraw()
        try:
            if self.direct():
                log("refresh from " + CATALOG_URL)
                if not os.path.exists(CFG_DIR):
                    os.makedirs(CFG_DIR)
                text = tls_fetch_text(CATALOG_URL, CFG_DIR + "catalog.new", self.cfg["apid"])
            else:
                log("refresh from " + self.server())
                text = fetch_text(self.server() + "catalog.txt")
            self.header, self.entries = parse_catalog(text)
            self.net_ready = 1
            try:
                if not os.path.exists(CFG_DIR):
                    os.makedirs(CFG_DIR)
                f = open(CFG_DIR + "catalog.txt", "w")
                f.write(text)
                f.close()
            except:
                log("cache catalogue: " + str(sys.exc_info()[1]))
            self.loading = 0
            self.show()
            self.busy = 0
            self.check_self_update()
            return
        except:
            log("refresh: " + str(sys.exc_info()[1]))
            self.loading = 0
            self.show()
            hint = u". Check Options > Server address."
            if self.direct():
                hint = u""
            appuifw.note(u"Cannot load the catalogue: " + to_u(str(sys.exc_info()[1])) +
                         hint, "error")
        self.busy = 0

    def check_self_update(self):
        """Offers a newer RetroStore when the catalogue lists one."""
        for e in self.entries:
            if e.slug == "retrostore" and newer(e.version, str(VERSION)):
                if appuifw.query(u"RetroStore " + to_u(e.version) + u" is available (you have " +
                                 VERSION + u"). Download it?", "query"):
                    self.open_page(e)
                    self.fetch(e)
                return
        n = 0
        for e in self.entries:
            got = self.cfg["got"].get(e.slug)
            if got and newer(e.version, got):
                n = n + 1
        msg = u"%d apps and games" % len(self.entries)
        if n:
            msg = msg + u", %d to update" % n
        self.show_toast(msg)

    def stop(self):
        self.cancel = 1

    def fetch(self, e):
        if self.busy:
            return
        if not self.setup_ap():
            return
        self.busy = 1
        self.cancel = 0
        self.status = u""
        d = install_dir()
        path = d + safe_name(e)
        old = appuifw.app.exit_key_handler
        appuifw.app.exit_key_handler = self.stop
        last = [-2]
        self.dl = (0, e.size)
        self.redraw_page()

        def progress(done, total):
            if total <= 0:
                total = e.size
            pct = -1
            if total > 0:
                pct = scaled(done, total, 100)
            if pct != last[0]:
                last[0] = pct
                self.dl = (done, total)
                self.redraw_page()
            e32.ao_yield()

        ok = 0
        try:
            n = self.get_file(e.url, path, progress, lambda: self.cancel)
            if e.size and n != e.size:
                try:
                    os.remove(path)
                except:
                    pass
                raise IOError("wrong size: got %d, expected %d" % (n, e.size))
            self.cfg["got"][e.slug] = e.version or u"?"
            save_cfg(self.cfg)
            ok = 1
            self.status = u"Saved to " + to_u(path)
        except Cancelled:
            self.status = u"Cancelled."
        except:
            log("download: " + str(sys.exc_info()[1]))
            msg = to_u(str(sys.exc_info()[1]))
            self.status = u"Failed: " + msg[:30]
            if self.direct():
                appuifw.note(u"Download failed: " + msg, "error")
        self.dl = None
        self.busy = 0
        appuifw.app.exit_key_handler = old
        if self.mode == "page":
            self.redraw_page()
        if ok and appuifw.query(u"Downloaded. Install " + to_u(e.name) + u" now?", "query"):
            self.install(path)

    def install(self, path):
        """Hands the file to the phone's installer. Tries the content handler
        (open_standalone / open), then starts the installer process directly.
        Every step is logged, so a failure shows what this firmware lacks."""
        up = to_u(path)
        errs = []
        try:
            if self.content is None:
                self.content = appuifw.Content_handler(lambda: None)
            log("content handler methods: " + str(dir(self.content)))
            for name in ["open_standalone", "open"]:
                if hasattr(self.content, name):
                    try:
                        getattr(self.content, name)(up)
                        log("install: started with Content_handler." + name)
                        return
                    except:
                        t = str(sys.exc_info()[0]) + " " + str(sys.exc_info()[1])
                        log("install: " + name + " failed: " + t)
                        errs.append(name + ": " + t)
                else:
                    log("install: no " + name)
        except:
            log("install: content handler: " + str(sys.exc_info()[0]) + " " + str(sys.exc_info()[1]))
        for exe in [u"z:\\sys\\bin\\appinstui.exe", u"z:\\sys\\bin\\installer.exe"]:
            try:
                e32.start_exe(exe, u'"' + up + u'"')
                log("install: started " + str(exe))
                return
            except:
                log("install: start_exe " + str(exe) + ": " + str(sys.exc_info()[1]))
        appuifw.note(u"Cannot start the installer. It is saved as " + up +
                     u". Open it from File manager.", "error")

    # ---- other

    def set_server(self):
        t = appuifw.query(u"Server address (http://host:port/)", "text", to_u(self.cfg["server"]))
        if t:
            self.cfg["server"] = t.encode("latin-1", "replace")
            save_cfg(self.cfg)

    def about(self):
        if self.direct():
            how = u"Direct HTTPS (RetroTLS, BearSSL)"
        else:
            how = u"Relay: " + to_u(self.server())
        appuifw.note(u"RetroStore " + VERSION + u"\nCatalogue from RetroArchive.\n" + how, "info")

    def quit(self):
        self.cancel = 1
        try:
            if retrotls is not None:
                retrotls.shutdown()
        except:
            log("retrotls shutdown: " + str(sys.exc_info()[1]))
        self.lock.signal()

    def run(self):
        self.lock.wait()


def main():
    app = Store()
    app.run()


if not getattr(sys, "retrostore_test", 0):
    main()
