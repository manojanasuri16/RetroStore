# RetroStore 0.4.2: an app store for the RetroArchive catalogue, for S60 3rd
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
import graphics
import key_codes

VERSION = u"0.4.2"
# The relay is a small HTTP server (relay/relay.py). Change it in the app with
# Options > Server address, or here for a new default.
DEFAULT_SERVER = "http://192.168.1.10:1750/"   # test relay on the owner's PC
CFG_DIR = "C:\\Data\\retrostore\\"
ICON_DIR = CFG_DIR + "icons\\"
ICON = 48
CELL_H = 88
TABS_H = 26
C_TAB = 0x2D4F7C
COLS = 3
# RetroArchive colours
C_BG = 0xE5D3AE
C_INK = 0x111111
C_SEL = 0x78A2D6
C_RED = 0xD65A5A
C_GREY = 0x555555
TILE_COL = [0xD65A5A, 0x78A2D6, 0x6B8E5A, 0xC9A04A, 0x8A6FB0, 0x4F8A8B]
TABS = [u"Apps", u"Games", u"Mine"]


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
            if k == "srv" and v:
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
        f.write("srv=" + cfg["server"] + "\n")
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
        self.page_entry = None
        self.pcanvas = None
        self.dl = None
        self.tabs_ok = 1
        self.header = ""
        self.cancel = 0
        self.busy = 0
        self.lock = e32.Ao_lock()
        self.content = None
        self.load_cached()
        self.show()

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
            # like RetroTele: left/right switch tabs, up/down step through the items;
            # the keypad keys 2/4/6/8 move around the grid in two dimensions
            c.bind(key_codes.EKeyUpArrow, lambda self=self: self.step(-1))
            c.bind(key_codes.EKeyDownArrow, lambda self=self: self.step(1))
            c.bind(key_codes.EKeyLeftArrow, lambda self=self: self.next_tab(-1))
            c.bind(key_codes.EKeyRightArrow, lambda self=self: self.next_tab(1))
            c.bind(key_codes.EKeySelect, self.opened)
            try:
                c.bind(key_codes.EKey5, self.opened)
                c.bind(key_codes.EKey2, lambda self=self: self.move(-COLS))  # keypad: 2D
                c.bind(key_codes.EKey8, lambda self=self: self.move(COLS))
                c.bind(key_codes.EKey4, lambda self=self: self.move(-1))
                c.bind(key_codes.EKey6, lambda self=self: self.move(1))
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

    def step(self, d):
        """Up/down: previous or next item, wrapping at the ends."""
        n = len(self.shown)
        if self.mode != "grid" or not n:
            return
        self.cur = (self.cur + d) % n
        self.fit_scroll()
        self.redraw()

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
        self.top_row = scroll_to(self.cur, max((h - TABS_H) / CELL_H, 1), self.top_row)

    # ---- drawing

    def get_icon(self, e):
        if self.icons.has_key(e.slug):
            return self.icons[e.slug]
        return None

    def draw_cell(self, c, i, x, y, cw):
        e = self.shown[i]
        if i == self.cur:
            c.rectangle((x + 2, y + 2, x + cw - 2, y + CELL_H - 2), outline=C_INK, fill=C_SEL, width=2)
        ix = x + (cw - ICON) / 2
        iy = y + 6
        img = self.get_icon(e)
        if img is not None:
            c.blit(img, target=(ix, iy))
        else:
            c.rectangle((ix, iy, ix + ICON, iy + ICON), outline=C_INK, fill=tile_colour(e.slug), width=2)
            c.text((ix + 15, iy + 33), to_u(e.name[:1].upper()), fill=0xFFFFFF, font="title")
        got = self.cfg["got"].get(e.slug)
        if got:
            if newer(e.version, got):
                c.rectangle((ix + ICON - 14, iy - 3, ix + ICON + 3, iy + 11), outline=C_INK, fill=C_RED, width=1)
                c.text((ix + ICON - 11, iy + 8), u"!", fill=0xFFFFFF, font="dense")
            else:
                c.rectangle((ix + ICON - 14, iy - 3, ix + ICON + 3, iy + 11), outline=C_INK, fill=0x3A8A3A, width=1)
                c.text((ix + ICON - 12, iy + 8), u"v", fill=0xFFFFFF, font="dense")
        lines = wrap_name(e.name, cw / 6 - 1)
        ty = iy + ICON + 14
        for ln in lines:
            c.text((x + (cw - len(ln) * 6) / 2, ty), to_u(ln), fill=C_INK, font="dense")
            ty = ty + 12

    def redraw(self, rect=None):
        c = self.canvas
        if c is None:
            return
        w, h = c.size
        c.clear(C_BG)
        self.draw_tabs(c, w)
        if not self.shown:
            if self.entries:
                msg = u"Nothing in this filter"
            else:
                msg = u"No catalogue yet"
            c.text((12, h / 2 - 6), msg, fill=C_INK, font="title")
            c.text((12, h / 2 + 18), u"Options > Refresh catalogue", fill=C_GREY, font="dense")
            return
        cw = w / COLS
        rows_vis = max((h - TABS_H) / CELL_H, 1)
        first = self.top_row * COLS
        last = first + (rows_vis + 1) * COLS
        i = first
        while i < len(self.shown) and i < last:
            x, y = cell_xy(i, cw, CELL_H, self.top_row)
            y = y + TABS_H
            if y < h:
                self.draw_cell(c, i, x, y, cw)
            i = i + 1
        total_rows = (len(self.shown) + COLS - 1) / COLS
        if total_rows > rows_vis:
            bh = (h - TABS_H) * rows_vis / total_rows
            by = TABS_H + (h - TABS_H) * self.top_row / total_rows
            c.rectangle((w - 4, by, w - 1, by + bh), outline=C_INK, fill=C_INK)

    def draw_tabs(self, c, w):
        """Blue tab bar like RetroTele's: the open tab is white with an underline."""
        c.rectangle((0, 0, w, TABS_H), outline=C_TAB, fill=C_TAB)
        tw = w / len(TABS)
        i = 0
        for t in TABS:
            x = i * tw
            if t == self.flt:
                colour = 0xFFFFFF
                c.rectangle((x + 6, TABS_H - 4, x + tw - 6, TABS_H - 1), outline=0xFFFFFF, fill=0xFFFFFF)
            else:
                colour = 0xB8C8E0
            c.text((x + (tw - len(t) * 7) / 2, 17), t, fill=colour, font="dense")
            i = i + 1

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
                    download_to(self.server() + "get?u=" + quote(e.icon), self.icon_path(e))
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
        c.clear(C_BG)
        img = self.get_icon(e)
        if img is not None:
            c.blit(img, target=(10, 10))
        else:
            c.rectangle((10, 10, 10 + ICON, 10 + ICON), outline=C_INK, fill=tile_colour(e.slug), width=2)
            c.text((25, 43), to_u(e.name[:1].upper()), fill=0xFFFFFF, font="title")
        y = 28
        for ln in wrap_name(e.name, (w - 76) / 9):
            c.text((68, y), to_u(ln), fill=C_INK, font="title")
            y = y + 17
        info = e.version
        if info:
            info = "v" + info + "   "
        info = info + e.ext.upper() + "   " + str(human(e.size))
        c.text((68, 64), to_u(info), fill=C_GREY, font="dense")
        c.rectangle((10, 74, w - 10, 76), outline=C_INK, fill=C_INK)
        y = 94
        for ln in wrap_text(e.summary, (w - 20) / 6, 8):
            c.text((10, y), to_u(ln), fill=C_INK, font="dense")
            y = y + 14
        if e.source != "mine":
            c.text((10, y + 4), u"3rd party: rights belong to its owners", fill=C_RED, font="dense")
        got = self.cfg["got"].get(e.slug)
        yb = h - 66
        if got:
            if newer(e.version, got):
                c.text((10, yb), u"Update available (you have " + to_u(got) + u")", fill=C_RED, font="dense")
            else:
                c.text((10, yb), u"Downloaded v" + to_u(got), fill=0x3A8A3A, font="dense")
        if self.dl is not None:
            done, total = self.dl
            c.rectangle((10, h - 52, w - 10, h - 34), outline=C_INK, fill=0xFFFFFF, width=2)
            if total > 0:
                fw = (w - 24) * done / total
                if fw > 0:
                    c.rectangle((12, h - 50, 12 + fw, h - 36), outline=C_SEL, fill=C_SEL)
                label = u"%d%%  %s of %s" % (done * 100 / total, human(done), human(total))
            else:
                label = human(done)
            c.text((14, h - 39), label, fill=C_INK, font="dense")
            c.text((10, h - 20), u"Exit key: cancel", fill=C_GREY, font="dense")
        else:
            if self.status:
                c.text((10, h - 36), self.status, fill=C_INK, font="dense")
            c.rectangle((10, h - 28, w - 10, h - 6), outline=C_INK, fill=C_SEL, width=2)
            if got and newer(e.version, got):
                btn = u"Select: Update"
            elif got:
                btn = u"Select: Download again"
            else:
                btn = u"Select: Download and install"
            c.text((18, h - 12), btn, fill=0xFFFFFF, font="dense")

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
        log("refresh from " + self.server())
        try:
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
                    self.open_page(e)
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
                pct = done * 100 / total
            if pct != last[0]:
                last[0] = pct
                self.dl = (done, total)
                self.redraw_page()
            e32.ao_yield()

        ok = 0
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
            ok = 1
            self.status = u"Saved to " + to_u(path)
        except Cancelled:
            self.status = u"Cancelled."
        except:
            log("download: " + str(sys.exc_info()[1]))
            self.status = u"Failed: " + to_u(str(sys.exc_info()[1]))[:30]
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
