# Records RetroStore's screens (Python 2.7); preview.sh renders them to PNGs.
import sys, os, json, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "fake_s60"))
sys.path.insert(0, os.path.join(HERE, "rec"))      # recording graphics wins
sys.path.insert(0, os.path.join(HERE, "..", ".."))
os.chdir(tempfile.mkdtemp())
sys.retrostore_test = 1
import appuifw, graphics, key_codes
OUT = os.environ["RT_OUT"]
SIZE = (240, 292)    # screen mode "large": no status pane, softkeys stay


class RecCanvas(graphics.Image):
    def __init__(self, redraw_callback=None, event_callback=None):
        graphics.Image.__init__(self, SIZE)
        self.keys = {}

    def bind(self, code, cb):
        self.keys[code] = cb

    def clear(self, colour=0xffffff):
        self.ops = [("clear", colour)]


appuifw.Canvas = RecCanvas
import retrostore as rs
rs.CFG_DIR = os.path.join(os.getcwd(), "cfg") + os.sep
rs.ICON_DIR = os.path.join(os.getcwd(), "icons") + os.sep
os.makedirs(rs.ICON_DIR)
cat = open(os.environ["RT_CATALOG"]).read()
media = os.environ["RT_MEDIA"]
for slug in os.listdir(media):
    p = os.path.join(media, slug, "icon.png")
    if os.path.exists(p):
        shutil.copy(p, os.path.join(rs.ICON_DIR, slug + ".png"))
open(os.path.join(os.getcwd(), "x"), "w").write("")
os.makedirs(rs.CFG_DIR)
open(rs.CFG_DIR + "catalog.txt", "w").write(cat)
screens = []


def snap(store, name):
    c = store.canvas if store.mode == "grid" else store.pcanvas
    screens.append({"name": name, "size": list(SIZE), "ops": list(c.ops)})


st = rs.Store()
rs.log = lambda m: None
st.net_ready = 0
for e in st.entries:
    if os.path.exists(st.icon_path(e)):
        st.load_icon(e)
st.cfg["got"]["retrosend"] = "1.2.1"
st.cfg["got"]["retrotorch"] = "1.4.0"
st.show()
snap(st, "1-apps")
st.next_tab(1)
st.cur = 2
st.show_toast(u"16 apps and games, 1 to update")
snap(st, "2-games")
st.clear_toast()
st.next_tab(1)
st.cur = 1
st.redraw()
snap(st, "3-mine")
st.flt = u"Apps"; st.cur = 0; st.top_row = 0; st.show()
for slug in ("retrosend", "retrostore", "google-maps-s60"):
    i = [e.slug for e in st.shown].index(slug)
    st.cur = i
    st.open_page([e for e in st.shown if e.slug == slug][0])
    snap(st, "p-" + slug)
    st.page_back()
st.flt = u"Games"; st.show()
st.open_page(st.shown[0])
st.dl = (130000, 385065)
st.redraw_page()
snap(st, "p-downloading")
json.dump(screens, open(OUT + "/screens.json", "w"))
