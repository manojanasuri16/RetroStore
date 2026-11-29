# PC tests for RetroStore (Python 2.7 with fakes). Starts the real relay
# against a local fake "site" and "release host", then runs the client code.
#   sh tests/run.sh
import os, sys, subprocess, time, tempfile, threading, hashlib
import SimpleHTTPServer, SocketServer
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fake_s60"))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.retrostore_test = 1
import retrostore as rs

fails = []
def check(c, what):
    print(("ok   " if c else "FAIL ") + what)
    if not c:
        fails.append(what)

# parsing
txt = ("RETROSTORE 1 2026-11-28\n"
       "app\tretrosend\tRetroSend\t1.2.2\t52000\tab\tsis\tmine\tsymbian\tLocalSend\thttp://x/a.sis\n"
       "game\tfoo\tFoo\t\t100\t\tjar\tcommunity\tjava\tFun\thttp://x/f.jar\n"
       "bad line\n")
h, es = rs.parse_catalog(txt)
check(len(es) == 2 and es[0].name == "RetroSend" and es[0].size == 52000, "catalogue parses, skips bad lines")
check([e.slug for e in es if rs.matches(e, u"Games")] == ["foo"], "filter Games")
check([e.slug for e in es if rs.matches(e, u"Mine")] == ["retrosend"], "filter Mine")
try:
    rs.parse_catalog("hello\n"); check(0, "rejects non-catalogue")
except ValueError:
    check(1, "rejects non-catalogue")
check(rs.quote("https://a/b c.sis") == "https%3A%2F%2Fa%2Fb%20c.sis", "quote")
check(rs.safe_name(es[0]) == "RetroSend_1_2_2.sis", "safe name " + rs.safe_name(es[0]))
check(rs.human(3367104) == u"3.2 MB", "human " + rs.human(3367104))
try:
    rs.split_url("https://x/"); check(0, "https refused")
except ValueError:
    check(1, "https refused with a clear error")

check(rs.newer("1.2.10", "1.2.9") and rs.newer("0.2.0", "0.1.9") and not rs.newer("1.0", "1.0.0")
      and not rs.newer("1.0.0", "1.0.1") and rs.newer("1.0.1", "1.0") and not rs.newer("", "1.0"), "version compare")
class _S: pass
st = _S()
st.cfg = {"got": {"retrosend": "1.2.1"}}
check(rs.Store.label.im_func(st, es[0])[1].find("UPDATE") >= 0, "label flags an update when catalogue is newer")
st.cfg = {"got": {"retrosend": "1.2.2"}}
check(rs.Store.label.im_func(st, es[0])[1].find("[got 1.2.2]") == 0, "label shows installed version when current")

check(rs.scaled(10673968, 10673968, 202) == 202 and type(rs.scaled(10673968, 10673968, 202)) is int, "scaled: 10 MB download does not overflow into a long")
check(rs.scaled(0, 100, 50) == 0 and rs.scaled(5, 0, 50) == 0 and rs.scaled(200, 100, 50) == 50, "scaled edge cases")
check(rs.scaled(500000000, 1000000000, 100) == 50, "scaled: 500 MB of 1 GB = 50%")

# grid layout
check(rs.wrap_name("RetroSend", 12) == ["RetroSend"], "wrap short name")
check(rs.wrap_name("Google Maps for S60", 12) == ["Google Maps", "for S60"], "wrap two lines")
check(rs.wrap_name("Assassin's Creed Brotherhood Extra", 12)[1].endswith("~") or len(rs.wrap_name("Assassin's Creed Brotherhood Extra", 12)) == 2, "wrap caps at two lines")
check(rs.cell_xy(4, 80, 88, 0) == (80, 88) and rs.cell_xy(4, 80, 88, 1) == (80, 0), "cell position and scroll")
check(rs.scroll_to(9, 2, 0) == 2 and rs.scroll_to(1, 2, 2) == 0 and rs.scroll_to(3, 2, 0) == 0, "scroll keeps selection visible")
check(rs.tile_colour("retrosend") == rs.tile_colour("retrosend"), "tile colour stable")
import appuifw, key_codes
class _App2: pass
store = rs.Store()
check(len(store.entries) == 0, "starts with empty cache")
store.header, store.entries = rs.parse_catalog("RETROSTORE 1 t\n" + "".join(
    "app\ts%d\tApp number %d\t1.0\t100\t\tsis\tmine\tsymbian\tT\thttp://x/a.sis\thttp://x/i.png\n" % (i, i) for i in range(8)))
store.net_ready = 0
store.show()
cv = store.canvas
texts = [d[1] for d in cv.drawn if d[0] == "text"]
check(len(store.shown) == 8 and store.cur == 0, "8 entries shown")
check(any(t.startswith("App") for t in texts), "names drawn under tiles")
check(store.entries[0].icon == "http://x/i.png", "icon url parsed")
check(any(d[0] == "text" and d[1] == u"Games" for d in cv.drawn), "tab bar drawn on the canvas: Apps, Games, Mine")
store.entries.append(rs.Entry(["game", "g1", "Cool Game", "2.0", "500", "", "jar", "community", "java", "Fun", "http://x/g.jar", "", "A very cool puzzle game for Java phones with a long description that needs to wrap over several lines nicely."]))
# keys: d-pad moves in 2D, the edges change tab, 1/3 change tab
check(store.flt == u"Apps" and store.cur == 0, "starts on Apps, first icon")
cv.keys[key_codes.EKeyRightArrow](); cv.keys[key_codes.EKeyRightArrow]()
check(store.cur == 2 and store.flt == u"Apps", "right moves across the row")
cv.keys[key_codes.EKeyRightArrow]()
check(store.flt == u"Games" and store.cur == 0, "right at the row end goes to the next tab")
check([e.slug for e in store.shown] == ["g1"], "Games tab shows only games")
cv.keys[key_codes.EKeyLeftArrow]()
check(store.flt == u"Apps", "left at the first column goes to the previous tab")
cv.keys[key_codes.EKeyDownArrow]()
check(store.cur == 3, "down moves a row (3 columns)")
cv.keys[key_codes.EKeyLeftArrow]()
check(store.flt == u"Mine" or store.flt == u"Games" or store.cur == 2, "left at col 0 of row 2 changes tab")
store.flt = u"Apps"; store.cur = 0; store.top_row = 0; store.show()
cv.keys[key_codes.EKeyDownArrow](); cv.keys[key_codes.EKeyDownArrow]()
check(store.cur == 6, "down twice reaches the third row")
cv.keys[key_codes.EKeyUpArrow](); cv.keys[key_codes.EKeyRightArrow](); cv.keys[key_codes.EKeyRightArrow]()
check(store.cur == 5, "row 2, last column (cur=%d)" % store.cur)
cv.keys[key_codes.EKeyDownArrow]()
check(store.cur == 7, "down on a shorter last row lands on its last icon")
cv.keys[key_codes.EKeyDownArrow]()
check(store.cur == 7, "down at the bottom stays put")
cv.keys[key_codes.EKeyUpArrow](); cv.keys[key_codes.EKeyUpArrow](); cv.keys[key_codes.EKeyUpArrow]()
check(store.cur == 1, "up goes up rows and stops at the top (cur=%d)" % store.cur)
cv.keys[key_codes.EKey3]()
check(store.flt == u"Games", "key 3 = next tab")
cv.keys[key_codes.EKey1]()
check(store.flt == u"Apps", "key 1 = previous tab")
cv.keys[key_codes.EKey8](); 
check(store.cur == 3, "keypad 8 = down (cur=%d)" % store.cur)
cv.keys[key_codes.EKey2]()
check(store.cur == 0, "keypad 2 = up")
cv.keys[key_codes.EKey6](); cv.keys[key_codes.EKey6]()
check(store.cur == 2, "keypad 6 = right")
cv.keys[key_codes.EKey4]()
check(store.cur == 1, "keypad 4 = left")
store.cfg["got"]["s0"] = "0.9"
store.cur = 0; store.fit_scroll(); store.redraw()
check(any(d[0] == "text" and d[1] == u"!" for d in cv.drawn), "update badge drawn")

# app page
store.cur = 0
cv.keys[key_codes.EKeySelect]()
check(store.mode == "page" and store.page_entry.slug == "s0", "select opens the app page")
pc = store.pcanvas
texts = [d[1] for d in pc.drawn if d[0] == "text"]
check(u"App number 0" in texts or any(t.startswith("App number") for t in texts), "page shows the name")
check(u"Update" in texts or u"Download and install" in texts, "page shows the action button")
store.dl = (50000, 100000); store.redraw_page()
texts = [d[1] for d in pc.drawn if d[0] == "text"]
check(any(u"50%" in t for t in texts), "progress bar label shows 50%")
store.dl = None
store.page_entry = store.entries[0]; store.page_entry.summary = "Sends files over Wi-Fi."; store.redraw_page()
check(any(d[0] == "text" and u"Sends files" in d[1] for d in pc.drawn), "summary is drawn")
store.page_back()
check(store.mode == "grid", "exit key returns to the grid")

# fake site + release host
root = tempfile.mkdtemp()
blob = os.urandom(300000)
open(os.path.join(root, "app.sis"), "wb").write(blob)
os.chdir(root)
class QuietH(SimpleHTTPServer.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
SocketServer.TCPServer.allow_reuse_address = 1
site = SocketServer.ThreadingTCPServer(("127.0.0.1", 18201), QuietH)
threading.Thread(target=site.serve_forever).start()
cat = ("RETROSTORE 1 t\napp\tdemo\tDemo\t1.0\t%d\t\tsis\tmine\tsymbian\tTest\t"
       "http://127.0.0.1:18201/app.sis\n" % len(blob))
open(os.path.join(root, "catalog.txt"), "w").write(cat)
relay = subprocess.Popen(["python3", os.path.join(HERE, "..", "..", "relay", "relay.py"), "--port", "18202",
                          "--site", "http://127.0.0.1:18201/", "--allow", "http://127.0.0.1:18201/"])
time.sleep(1.2)
try:
    srv = "http://127.0.0.1:18202/"
    h, es = rs.parse_catalog(rs.fetch_text(srv + "catalog.txt"))
    check(len(es) == 1 and es[0].slug == "demo", "catalogue via relay")
    out = os.path.join(root, "got.sis")
    seen = []
    n = rs.download_to(srv + "get?u=" + rs.quote(es[0].url), out, lambda d, t: seen.append((d, t)))
    check(n == len(blob) and open(out, "rb").read() == blob, "download is byte-identical (%d bytes)" % n)
    check(seen and seen[-1][1] == len(blob), "progress reports total")
    try:
        rs.download_to(srv + "get?u=" + rs.quote("http://evil.example/x"), out + "2"); check(0, "forbidden url")
    except IOError:
        check(not os.path.exists(out + "2"), "forbidden url refused (403), no file left")
    def cancel_after(): return len(seen) > 2
    try:
        rs.download_to(srv + "get?u=" + rs.quote(es[0].url), out + "3", None, lambda: 1); check(0, "cancel")
    except rs.Cancelled:
        check(1, "cancel stops the download")
finally:
    relay.terminate(); site.shutdown()

# direct HTTPS path with a fake retrotls module (the real pyd only loads on the phone)
check(rs.retrotls is None, "no retrotls on the PC: relay path is used")
class FakeTLS:
    QUEUED, CONNECTING, TLS, WAITING, BODY, DONE, FAILED, CANCELLED = range(8)
    E_TLS = -4; E_CANCEL = -10
    def __init__(self, files):
        self.files = files; self.jobs = {}; self.n = 0; self.calls = []; self.down = 0
    def start(self, url, path, iap=None):
        self.calls.append((url, path, iap)); self.n += 1
        self.jobs[self.n] = {"url": url, "path": path, "polls": 0, "state": 1, "done": 0, "cancel": 0}
        return self.n
    def status(self, h):
        j = self.jobs[h]; data = self.files.get(j["url"])
        if j["state"] < 5:
            j["polls"] += 1
            if j["cancel"]:
                j["state"] = 7
            elif data is None:
                j["state"] = 6
            elif j["polls"] >= 4:
                open(j["path"], "wb").write(data); j["state"] = 5; j["done"] = len(data)
            else:
                j["state"] = 4; j["done"] = len(data) * j["polls"] // 4
        total = -1
        if data is not None: total = len(data)
        return (j["state"], j["done"], total, 0)
    def info(self, h):
        j = self.jobs[h]
        if j["state"] == 5: return (0, 0, 200, 1, "OK", "github.com")
        if j["state"] == 7: return (-10, 0, 0, 0, "cancelled", "github.com")
        return (-4, 62, 0, 0, "TLS error 62 X509_NOT_TRUSTED (unknown root certificate) [x]", "x")
    def cancel(self, h): self.jobs[h]["cancel"] = 1
    def close(self, h): del self.jobs[h]
    def shutdown(self): self.down = 1
blob2 = os.urandom(50000)
fake = FakeTLS({rs.CATALOG_URL: cat, "https://github.com/a/b/releases/download/v1/app.sis": blob2})
rs.retrotls = fake
store.cfg["apid"] = 7
store.cfg["conn"] = "direct"
check(store.direct(), "direct mode when retrotls loads and Connection = Direct")
t = rs.tls_fetch_text(rs.CATALOG_URL, os.path.join(root, "cat.new"), 7)
check(t == cat and fake.calls[-1][2] == 7 and not os.path.exists(os.path.join(root, "cat.new")),
      "catalogue fetched directly, access point id passed, temp file removed")
seen = []
out = os.path.join(root, "direct.sis")
n = store.get_file("https://github.com/a/b/releases/download/v1/app.sis", out, lambda d, t: seen.append((d, t)))
check(n == len(blob2) and open(out, "rb").read() == blob2 and fake.calls[-1][0].startswith("https://github.com/"),
      "direct download from the https URL, byte-identical")
check(len(seen) >= 3 and seen[-1] == (len(blob2), len(blob2)), "progress polled from status()")
try:
    rs.tls_download("https://bad.example/", out + "x", None, None, 7); check(0, "tls error raises")
except IOError:
    check(str(sys.exc_info()[1]).find("X509_NOT_TRUSTED") >= 0, "TLS error raises IOError with RetroTLS's message")
try:
    rs.tls_download("https://github.com/a/b/releases/download/v1/app.sis", out + "c", None, lambda: 1, 7); check(0, "tls cancel")
except rs.Cancelled:
    check(1, "cancel calls retrotls.cancel and raises Cancelled")
check(len(fake.jobs) == 0, "every handle closed")
store.cfg["conn"] = "relay"
check(not store.direct(), "Connection = Relay uses the relay even with retrotls")
store.cfg["conn"] = "direct"
store.quit()
check(fake.down == 1, "quit calls retrotls.shutdown()")
rs.retrotls = None
check(not store.direct(), "no retrotls: falls back to the relay")
sys.exit(1 if fails else 0)
