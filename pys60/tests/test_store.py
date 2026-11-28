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
sys.exit(1 if fails else 0)
