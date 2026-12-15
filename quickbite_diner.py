"""
QuickBite Diner - Standard Canteen Website - Home + Menu + Ordering
Flask + SQLite backend + clean standard frontend
Run: pip install flask -> python quickbite_diner.py -> http://127.0.0.1:5000
"""
from flask import Flask, jsonify, request, render_template_string, session
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3, os, time, secrets
from datetime import datetime, timedelta

APP_DB = os.environ.get("DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "quickbite_diner.db"))
os.makedirs(os.path.dirname(os.path.abspath(APP_DB)), exist_ok=True)
app = Flask(__name__)

# ---------------- Staff security ----------------
# Staff password is stored only as a salted hash. To change it run:
#   python -c "from werkzeug.security import generate_password_hash as g; print(g('NEW-PASSWORD'))"
# and paste the result below, or set the STAFF_PASSWORD environment variable.
STAFF_PASSWORD_HASH = generate_password_hash(os.environ["STAFF_PASSWORD"]) if os.environ.get("STAFF_PASSWORD") else None

# Session signing key: kept in a local file so staff stay logged in across restarts.
_KEY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".secret_key")
if not os.path.exists(_KEY_FILE):
    with open(_KEY_FILE, "w") as _f: _f.write(secrets.token_hex(32))
    try: os.chmod(_KEY_FILE, 0o600)
    except OSError: pass
app.secret_key = os.environ.get("SECRET_KEY") or open(_KEY_FILE).read().strip()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=8))

_FAILS = {}  # ip -> (count, locked_until)  — brute-force protection
MAX_TRIES, LOCK_SECS = 5, 300

def staff_required(f):
    @wraps(f)
    def w(*a, **k):
        if not session.get("staff"):
            return jsonify({"error": "Staff login required"}), 401
        return f(*a, **k)
    return w

# ---------------- MENU (17 categories from your junior's Gemini chat) ----------------
MENU = [
 {"cat":"Dal & Kaju Dishes","items":[
  ("Plain Dal",100),("Dal Fry",110),("Dal Butter Fry",120),("Dal Kolhapuri",130),
  ("Dal Tadaka",120),("Dal Special",130),("Dal Palak",130),("Dal Methi",130),
  ("Dal Kichadi",130),("Kaju Masala",220),("Kaju Kurma (Sweet)",220),("Kaju Mutter",220),
  ("Kaju Kadai",220),("Kaju Paneer Masala",250),("Kaju Kolhapuri",230),
  ("Kaju Mushroom Kadai",250),("Kaju Fry",250),("Kaju Handi",240)]},
 {"cat":"Mushroom Dishes","items":[
  ("Mushroom Masala",200),("Mushroom Kadai",200),("Mushroom Handi",200),
  ("Mushroom Kolhapuri",200),("Mushroom Mutter",200),("Mushroom Palak",200),("Mushroom Hyderabadi",200)]},
 {"cat":"Babycorn & Others","items":[
  ("Baby Corn Handi",210),("Baby Corn Masala",210),("Baby Corn Kolhapuri",210),
  ("Baby Corn Palak",210),("Baby Corn Kadai",210),("Mushroom Baby Corn Masala",250),
  ("Mutter Masala",180),("Mutter Fry",180),("Stuffed Baby Corn Masala",170),
  ("Stuffed Capsicum",170),("Stuffed Tomato",170)]},
 {"cat":"Hot Drinks","items":[
  ("Tea",10),("Coffee",25),("K T",25),("Bournvita",25),("Milk",20),("Badam Milk",25)]},
 {"cat":"Desserts","items":[
  ("Gulab Jamun Plate",60),("Gajar Halwa",80),("Basundi",90),
  ("Kava Holige",50),("Shenga Holige",40),("Hurana Holige",30)]},
 {"cat":"South Indian Meals","items":[
  ("Rotti Thali",90),("Chapati Thali",90),("Holige Thali",140),
  ("Puri Thali",120),("Muttagi Thali",120),("Rice Sambar",50),("Veg Thali Tandoori",150)]},
 {"cat":"Special Punjabi Thali","items":[("Special Punjabi Thali - Soup, Tandoori Roti, Mix Veg, Palak Paneer, Dal Fry, Dry Papad, Curd, Jeera Rice, Jamoon",250)]},
 {"cat":"Starters","items":[
  ("Paneer Sezwan",200),("Onion Pakoda",110),("Palak Pakoda",110),("Finger Chips",110),
  ("Onion Ring Pakoda",120),("Veg Crispy",180),("Veg Lollypop",180),("Garlic Fry",110),
  ("Chilli Fry",50),("Paneer Satey",200)]},
 {"cat":"Papad","items":[("Dry Papad",30),("Masala Papad",60),("Oil Papad",30)]},
 {"cat":"Salad & Curd","items":[("Green Salad",80),("Tomato Salad",80),("Kakadi Salad",80),("Curd",30)]},
 {"cat":"Chinese Noodles","items":[
  ("Veg Hakka Noodles",150),("Sezwan Noodles",160),("Fried Noodles",160),("Paneer Noodles",170),
  ("American Chopsey Noodles",180),("Mushroom Noodles",180),("Mix Veg Noodles",150),("Baby Corn Noodles",180)]},
 {"cat":"South Indian Tiffin","items":[
  ("Shira",35),("Upma",30),("Idli Plate",35),("Idli Single",25),("Idli Vada Plate",65),
  ("Idli Vada Single",45),("Vada Sambar Plate",65),("Vada Sambar Single",35),("Bonda Sambar Plate",65),
  ("Puri Bhaji Plate",70),("Puri Bhaji Single",40),("Dahi Vada Plate",60),("Dahi Vada Single",35),
  ("Masala Dosa",65),("Plain Dosa",70),("Sada Dosa Plate",60),("Sada Dosa Single",35),
  ("Set Dosa",70),("Paper Masala Dosa",80),("Ghee Roast Dosa",100),("Benne Dosa",80),
  ("Paneer Masala Dosa",120),("Cheese Masala Dosa",120),("Onion Uttappa",70),("Tomato Omelette (Veg)",70),
  ("Avalakki",35),("Avalakki Mosaru",40),("Palav",40)]},
 {"cat":"North Indian - Part 1","items":[
  ("Aloo Methi",160),("Aloo Palak",160),("Aloo Masala",150),("Aloo Gobi Masala",160),
  ("Aloo Mutter",160),("Aloo Jeera Dry",160),("Dum Aloo Kashmiri",180),("Dum Aloo",160),
  ("Gobi Masala",170),("Gobi Mutter",170),("Veg Tawa",170),("Veg Kadai",190),("Veg Sangam",200),
  ("Mix Veg",160),("Mix Veg Khari",180),("Veg Kurma",180),("Veg Kolhapuri",200),
  ("Veg Bhona Masala",190),("Veg Makhanwala (Sweet)",200),("Veg Maharaja",200),("Veg Maharani",200),
  ("Veg Navratna",200),("Veg Jaipur",200),("Veg Handi",200),("Veg Patiyala (Papad Gravy)",200),
  ("Veg Hyderabadi",200),("Veg Gucchi Masala",200),("Veg Tiranga",250),("Veg Kofta",200),
  ("Veg Do Pyaza",200),("Veg Maratha",190),("Veg Dilruba",190)]},
 {"cat":"North Indian - Part 2","items":[
  ("Malai Kofta (Sweet)",200),("Green Peas",170),("Green Peas Masala",170),("Gobi Fry",170),
  ("Methi Fry",170),("Methi Malai Mutter (Sweet)",180),("Methi Mutter Masala",180),("Plain Palak",160),
  ("Bhendi Masala",170),("Bhendi Fry",170),("Baingan Masala",170),("Tomato Fry",170),
  ("Baingan Fry",170),("Shenga Bhaji",160),("Shev Bhaji",170),("Deewani Handi",180)]},
 {"cat":"Paneer Dishes","items":[
  ("Paneer Tikka Masala",230),("Paneer Butter",230),("Paneer Shahi Kurma",230),("Paneer Kadai",200),
  ("Paneer Kolhapuri",200),("Paneer Masala",200),("Paneer Pasand",200),("Paneer Makhanwala",230),
  ("Paneer Gucchi Masala",230),("Paneer Burji",220),("Paneer Kofta",230),("Paneer Patiyala",250),
  ("Paneer Mirchi Masala",230),("Paneer Mushroom",250),("Paneer Angar",230),("Paneer Lajija",230),
  ("Mutter Paneer",220),("Butter Paneer Masala",230),("Paneer Special",200)]},
 {"cat":"Roti & Breads","items":[
  ("Tandoori Roti",20),("Butter Tandoori Roti",25),("Naan",50),("Butter Naan",60),
  ("Kulcha",40),("Butter Kulcha",50),("Aloo Parota",100),("Butter Aloo Parota",120),
  ("Tawa Parota",60),("Methi Parota",80),("Ghee Parota",100),("Hyderabadi Parota",100),
  ("Garlic Naan",70),("Cheese Naan",100),("Kashmiri Naan",100),("Chapati",15),("Jowar/Javari Roti",20)]},
 {"cat":"Rice & Biryani","items":[
  ("Jeera Rice",140),("Curd Rice",130),("Kaju Masala Rice",180),("Veg Pulav",160),
  ("Kantilal Rice",160),("Kashmiri Rice",190),("Masala Rice",150),("Palak Rice",160),
  ("Paneer Rice",200),("Paneer Fried Rice",200),("Mushroom Rice",200),("Veg Fried Rice",160),
  ("Paneer Pulav",200),("Mushroom Paneer Fried Rice",230),("Onion Chilly Fried Rice",170),
  ("Noodles Fried Rice",180),("Shezwan Fried Rice",180),("Triple Fried Rice",220),
  ("Veg Biryani",180),("Veg Dum Biryani",200),("Veg Hyderabadi Rice",200),("Veg Palav",170),
  ("Lemon Rice",150),("Hong Kong Rice",200),("Singapore Rice",200),("Green Peas Pulav",180),
  ("Ghee Rice",160),("Chinese Spl Rice",180),("Plain Rice Full",60),("Plain Rice Half",40),
  ("Basmati Rice",100),("Jeera Rice Half",70),("Masala Rice Half",80)]},
]

# Your custom payment QR (paste your own UPI ID or image URL here)
CUSTOM_UPI_ID = os.environ.get("CUSTOM_UPI_ID", "a.huchch@ptyes")   # Amith Maraddi Huchch (Paytm UPI)
CUSTOM_QR_IMAGE_URL = os.environ.get("CUSTOM_QR_IMAGE_URL", "")  # shown in the payment modal (file lives in ./static)

def db():
    c = sqlite3.connect(APP_DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    c = db()
    c.execute("""CREATE TABLE IF NOT EXISTS orders(
      token TEXT PRIMARY KEY, name TEXT, items TEXT, total INTEGER,
      status TEXT DEFAULT 'preparing', ref TEXT, created TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)""")
    r = c.execute("SELECT v FROM meta WHERE k='next'").fetchone()
    if not r:
        c.execute("INSERT INTO meta(k,v) VALUES('next','101')")
    c.commit(); c.close()

def next_token():
    c = db()
    n = int(c.execute("SELECT v FROM meta WHERE k='next'").fetchone()["v"])
    tok = f"#{n}"
    c.execute("UPDATE meta SET v=? WHERE k='next'", (str(n+1),))
    c.commit(); c.close()
    return tok

init_db()

HTML = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>QuickBite Canteen — Order Online</title>
<script src="https://cdn.tailwindcss.com"></script>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>
<style>
body{font-family:Inter,system-ui,sans-serif;background:#fafaf9;color:#1c1917}
.sticky-nav{position:sticky;top:0;z-index:40;background:#fff;border-bottom:1px solid #e7e5e4}
.hero{background:linear-gradient(120deg,#7f1d1d 0%,#b91c1c 55%,#431407 100%);color:#fff}
.card{background:#fff;border:1px solid #e7e5e4;border-radius:14px}
.dish-card:hover{box-shadow:0 8px 24px rgba(0,0,0,.08)}
.vegdot{width:14px;height:14px;border:2px solid #15803d;border-radius:4px;display:inline-flex;align-items:center;justify-content:center}
.vegdot:after{content:'';width:6px;height:6px;background:#15803d;border-radius:50%}
.catbtn.on{background:#1c1917!important;color:#fff!important}
.view{display:none}.view.on{display:block}
#cats::-webkit-scrollbar{height:8px}#cats::-webkit-scrollbar-thumb{background:#d6d3d1;border-radius:8px}
img.dish{width:72px;height:72px;object-fit:cover;border-radius:12px;background:#f5f5f4;flex-shrink:0}
</style></head>
<body>
<nav class="sticky-nav">
 <div class="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between gap-3">
  <div class="flex items-center gap-3">
   <div class="w-10 h-10 rounded-xl bg-red-800 text-white flex items-center justify-center font-extrabold text-xl">Q</div>
   <div><div class="font-extrabold text-lg leading-none">QuickBite Canteen</div><div class="text-xs text-stone-500">College Canteen • Token System</div></div>
  </div>
  <div class="hidden md:flex items-center gap-1 text-sm font-semibold">
   <button data-v="home" class="tabbtn px-4 py-2 rounded-lg bg-stone-900 text-white">Home</button>
   <button data-v="menu" class="tabbtn px-4 py-2 rounded-lg hover:bg-stone-100">Menu & Order</button>
   <button data-v="board" class="tabbtn px-4 py-2 rounded-lg hover:bg-stone-100">Live Status</button>
   <button data-v="kitchen" class="tabbtn px-4 py-2 rounded-lg hover:bg-stone-100">Staff / Kitchen</button>
  </div>
  <button onclick="go('menu')" class="bg-red-800 text-white text-sm font-bold px-4 py-2 rounded-lg">Order Now • <span id="navCount">0</span></button>
 </div>
 <div class="md:hidden flex gap-1 px-4 pb-2 text-sm font-semibold overflow-x-auto">
   <button data-v="home" class="tabbtn px-3 py-1.5 rounded-lg bg-stone-900 text-white whitespace-nowrap">Home</button>
   <button data-v="menu" class="tabbtn px-3 py-1.5 rounded-lg bg-stone-100 whitespace-nowrap">Menu & Order</button>
   <button data-v="board" class="tabbtn px-3 py-1.5 rounded-lg bg-stone-100 whitespace-nowrap">Live Status</button>
   <button data-v="kitchen" class="tabbtn px-3 py-1.5 rounded-lg bg-stone-100 whitespace-nowrap">Staff</button>
 </div>
</nav>

<!-- HOME -->
<section id="v-home" class="view on">
 <div class="hero">
  <div class="max-w-7xl mx-auto px-4 py-14 grid md:grid-cols-2 gap-8 items-center">
   <div>
    <div class="text-xs font-bold tracking-widest uppercase opacity-80">Open Today • 8:00 AM – 8:00 PM</div>
    <h1 class="text-4xl md:text-5xl font-extrabold mt-2 leading-tight">Skip the queue.<br/>Order, pay & pick up with your token.</h1>
    <p class="mt-3 text-red-100">190+ dishes across 17 categories — South Indian tiffin, North Indian, Chinese, rotis, rice, hot drinks & desserts. Pay by UPI QR, get a token number, track it live.</p>
    <div class="flex flex-wrap gap-3 mt-6">
     <button onclick="go('menu')" class="bg-white text-red-900 font-bold px-6 py-3 rounded-xl">Browse Menu & Order</button>
     <button onclick="go('board')" class="border border-white/50 px-6 py-3 rounded-xl font-semibold">Check Live Status</button>
    </div>
    <div class="grid grid-cols-3 gap-3 mt-8 text-center">
     <div class="bg-white/10 rounded-xl p-3"><div class="text-2xl font-extrabold">190+</div><div class="text-xs">Dishes</div></div>
     <div class="bg-white/10 rounded-xl p-3"><div class="text-2xl font-extrabold">17</div><div class="text-xs">Categories</div></div>
     <div class="bg-white/10 rounded-xl p-3"><div class="text-2xl font-extrabold">~5 min</div><div class="text-xs">Avg. pickup</div></div>
    </div>
   </div>
   <div class="card p-5 text-stone-900">
    <h3 class="font-bold text-lg">How it works</h3>
    <ol class="mt-3 space-y-3 text-sm">
     <li class="flex gap-3"><span class="w-7 h-7 rounded-full bg-red-800 text-white flex items-center justify-center font-bold shrink-0">1</span><span><b>Choose dishes</b> from the menu and add to your tray.</span></li>
     <li class="flex gap-3"><span class="w-7 h-7 rounded-full bg-red-800 text-white flex items-center justify-center font-bold shrink-0">2</span><span><b>Scan UPI QR & pay</b> for the exact bill amount.</span></li>
     <li class="flex gap-3"><span class="w-7 h-7 rounded-full bg-red-800 text-white flex items-center justify-center font-bold shrink-0">3</span><span><b>Get your token number</b> (e.g. #105) with verification QR.</span></li>
     <li class="flex gap-3"><span class="w-7 h-7 rounded-full bg-red-800 text-white flex items-center justify-center font-bold shrink-0">4</span><span><b>Pick up</b> when your token shows under “Ready”.</span></li>
    </ol>
    <button onclick="go('menu')" class="mt-4 w-full bg-stone-900 text-white font-bold py-3 rounded-xl">Start Your Order →</button>
   </div>
  </div>
 </div>
 <div class="max-w-7xl mx-auto px-4 py-10 grid md:grid-cols-3 gap-4">
  <div class="card p-5"><div class="font-bold">📋 Full menu with prices</div><p class="text-sm text-stone-600 mt-1">Search across all 17 categories — dosa from ₹25, thalis, biryani, paneer specials and more.</p><button onclick="go('menu')" class="text-red-800 font-bold text-sm mt-2">View menu →</button></div>
  <div class="card p-5"><div class="font-bold">📺 Live token display</div><p class="text-sm text-stone-600 mt-1">No shouting. Watch Ready / Preparing boards update every 3 seconds.</p><button onclick="go('board')" class="text-red-800 font-bold text-sm mt-2">Open live status →</button></div>
  <div class="card p-5"><div class="font-bold">👨‍🍳 Staff dashboard</div><p class="text-sm text-stone-600 mt-1">Counter staff move tokens Preparing → Ready → Handed Over in one click.</p><button onclick="go('kitchen')" class="text-red-800 font-bold text-sm mt-2">Open staff view →</button></div>
 </div>
</section>

<!-- MENU + ORDER -->
<section id="v-menu" class="view max-w-7xl mx-auto px-4 py-6">
 <h2 class="text-2xl font-extrabold">Menu & Order</h2>
 <p class="text-sm text-stone-500">Select dishes, then pay from your tray. Prices include all taxes.</p>
 <div class="mt-3 flex gap-2">
  <input id="search" placeholder="Search dishes… e.g. dosa, paneer, biryani, tea" class="flex-1 border border-stone-300 rounded-xl px-4 py-2.5 outline-none focus:border-red-800"/>
 </div>
 <div id="cats" class="flex gap-2 overflow-x-auto py-3"></div>
 <div class="grid lg:grid-cols-3 gap-4 items-start">
  <div id="menu" class="lg:col-span-2 grid sm:grid-cols-2 gap-3"></div>
  <div class="card p-4 lg:sticky lg:top-20">
   <h3 class="font-bold text-lg">Your Order</h3>
   <input id="cust" placeholder="Name / Roll No. (optional)" class="w-full mt-2 border border-stone-300 rounded-xl px-3 py-2 text-sm"/>
   <div id="tray" class="mt-2 space-y-2 max-h-[38vh] overflow-auto"></div>
   <div class="border-t mt-3 pt-3 flex justify-between font-extrabold text-lg"><span>Total</span><span>₹<span id="total">0</span></span></div>
   <button id="payBtn" class="mt-2 w-full bg-red-800 text-white font-bold rounded-xl px-4 py-3">Proceed to Pay →</button>
   <div id="activeTok" class="hidden mt-3 bg-green-50 border border-green-200 rounded-xl p-3 text-sm"></div>
   <p class="text-xs text-stone-500 mt-2">UPI QR payment • Token + verification QR after payment.</p>
  </div>
 </div>
</section>

<!-- LIVE BOARD -->
<section id="v-board" class="view max-w-7xl mx-auto px-4 py-6">
 <div class="card p-5">
  <div class="flex items-center justify-between flex-wrap gap-2">
   <div><h2 class="text-2xl font-extrabold">Live Order Status</h2><p class="text-sm text-stone-500">Auto-refresh every 3 seconds.</p></div>
   <button id="chime" class="border px-4 py-2 rounded-lg text-sm font-semibold">🔔 Test sound</button>
  </div>
  <div class="grid md:grid-cols-2 gap-4 mt-4">
   <div class="rounded-xl border border-green-200 bg-green-50 p-4"><h3 class="font-bold text-green-800">Ready for pickup</h3><div id="ready" class="flex flex-wrap gap-2 mt-2"></div></div>
   <div class="rounded-xl border border-amber-200 bg-amber-50 p-4"><h3 class="font-bold text-amber-800">Being prepared</h3><div id="prep" class="flex flex-wrap gap-2 mt-2"></div></div>
  </div>
 </div>
</section>

<!-- KITCHEN -->
<section id="v-kitchen" class="view max-w-7xl mx-auto px-4 py-6">
 <div id="staffLogin" class="card p-6 max-w-sm mx-auto hidden">
  <h2 class="text-2xl font-extrabold">🔒 Staff Login</h2>
  <p class="text-sm text-stone-500 mt-1">Enter the staff password to open the kitchen dashboard.</p>
  <form id="loginForm" class="mt-4 space-y-3" autocomplete="off">
   <input id="staffPw" type="password" placeholder="Staff password" required class="w-full border rounded-xl px-3 py-2.5" autocomplete="current-password"/>
   <div id="loginErr" class="text-sm text-red-700 font-semibold hidden"></div>
   <button class="w-full bg-red-800 text-white font-bold py-2.5 rounded-xl">Login</button>
  </form>
 </div>
 <div id="staffPanel" class="card p-5 hidden">
  <div class="flex items-start justify-between gap-3">
   <div><h2 class="text-2xl font-extrabold">Staff / Kitchen Dashboard</h2>
   <p class="text-sm text-stone-500">For counter staff only. Move orders through the flow.</p></div>
   <button id="logoutBtn" class="border font-semibold text-sm px-3 py-1.5 rounded-lg">Logout</button>
  </div>
  <div class="grid grid-cols-3 gap-2 mt-3 text-center font-bold text-sm">
   <div class="rounded-xl bg-amber-50 border p-3">In queue<br/><span id="cQ" class="text-xl">0</span></div>
   <div class="rounded-xl bg-green-50 border p-3">Ready<br/><span id="cR" class="text-xl">0</span></div>
   <div class="rounded-xl bg-stone-50 border p-3">Completed<br/><span id="cD" class="text-xl">0</span></div>
  </div>
  <div id="klist" class="mt-4 space-y-2"></div>
 </div>
</section>

<footer class="border-t mt-8"><div class="max-w-7xl mx-auto px-4 py-6 text-xs text-stone-500 flex flex-wrap justify-between gap-2"><span>QuickBite Canteen • College token system • Flask + SQLite</span><span>Open 8 AM – 8 PM • Pay via UPI QR</span></div></footer>

<!-- PAY MODAL -->
<div id="payModal" class="hidden fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
 <div class="bg-white max-w-md w-full p-6 rounded-2xl text-center">
  <h3 class="font-extrabold text-xl">UPI Payment</h3>
  <p class="text-sm text-stone-600">Amount: <b>₹<span id="payAmt">0</span></b> • Ref: <b><span id="payRef"></span></b></p>
  <div id="qrBox" class="flex justify-center my-4"></div>
  <img id="customQR" class="hidden mx-auto rounded-xl border w-64 max-h-[26rem] object-contain bg-white" alt="Pay via UPI — scan this QR"/>
  <p class="text-[11px] break-all text-stone-500 hidden" id="upiStr"></p>
  <p class="text-xs mt-2">Scan with any UPI app and pay <b>₹<span id="payAmt2"></span></b> exactly, then click confirm.</p>
  <div class="grid grid-cols-2 gap-2 mt-4">
   <button id="cancelPay" class="border font-semibold px-3 py-2.5 rounded-xl">Cancel</button>
   <button id="confirmPay" class="bg-green-700 text-white font-bold px-3 py-2.5 rounded-xl">I Have Paid — Confirm</button>
  </div>
 </div>
</div>
<!-- TOKEN MODAL -->
<div id="tokModal" class="hidden fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
 <div class="bg-white max-w-md w-full p-6 rounded-2xl text-center">
  <h3 class="font-extrabold text-xl">Your Token</h3>
  <div id="tokBody" class="mt-2"></div>
  <div id="tokQR" class="flex justify-center my-3"></div>
  <p class="text-xs text-stone-500">Show this at the counter to collect your food.</p>
  <button id="closeTok" class="bg-stone-900 text-white font-bold px-6 py-2.5 rounded-xl mt-3">Done</button>
 </div>
</div>

<script>
const MENU = __MENU__;
const UPI_ID = "__UPI__";
const CUSTOM_QR = "__CUSTOMQR__";
let cart = {}, activeCat = "All";
function imgFor(name){return "https://loremflickr.com/144/144/"+encodeURIComponent(name+" indian food")+"?lock="+[...name].reduce((a,c)=>a+c.charCodeAt(0),0);}
let isStaff=false;
async function checkStaff(){try{isStaff=(await fetch('/api/staff/me').then(r=>r.json())).staff;}catch(e){isStaff=false;}showStaff();}
function showStaff(){document.getElementById('staffLogin').classList.toggle('hidden',isStaff);document.getElementById('staffPanel').classList.toggle('hidden',!isStaff);if(isStaff)fetchState();}
function go(v){document.querySelectorAll('.tabbtn').forEach(x=>{const on=x.dataset.v===v;x.classList.toggle('bg-stone-900',on&&x.classList.contains('tabbtn'));});document.querySelectorAll('.tabbtn').forEach(x=>{if(x.dataset.v===v){x.classList.add('bg-stone-900','text-white');}else{x.classList.remove('bg-stone-900','text-white');}});document.querySelectorAll('.view').forEach(s=>s.classList.remove('on'));document.getElementById('v-'+v).classList.add('on');if(v==='kitchen')checkStaff();window.scrollTo({top:0,behavior:'smooth'});}
document.querySelectorAll('.tabbtn').forEach(b=>b.onclick=()=>go(b.dataset.v));
function cats(){
  const c=["All",...MENU.map(m=>m.cat)];
  document.getElementById('cats').innerHTML=c.map(x=>`<button data-c="${x}" class="catbtn px-3.5 py-1.5 text-sm font-semibold rounded-full border whitespace-nowrap ${x===activeCat?'on bg-stone-900 text-white':'bg-white'}">${x}</button>`).join('');
  document.querySelectorAll('.catbtn').forEach(b=>b.onclick=()=>{activeCat=b.dataset.c;renderMenu();cats();});
}
function renderMenu(){
  const s=(document.getElementById('search').value||"").toLowerCase();let html="";
  MENU.filter(m=>activeCat==="All"||m.cat===activeCat).forEach(m=>{
    m.items.filter(it=>it[0].toLowerCase().includes(s)).forEach(it=>{
      const key=m.cat+"||"+it[0];
      html+=`<div class="card dish-card p-3 flex gap-3 items-center">
      <img class="dish" loading="lazy" src="${imgFor(it[0])}" onerror="this.style.display='none'" alt=""/>
      <div class="flex-1 min-w-0"><div class="flex items-center gap-1.5"><span class="vegdot"></span><span class="text-[11px] text-green-700 font-semibold">VEG</span></div>
      <div class="font-semibold text-[15px] leading-tight truncate">${it[0]}</div><div class="text-xs text-stone-500">${m.cat}</div>
      <div class="font-extrabold mt-0.5">₹${it[1]}</div></div>
      <button onclick="addItem('${key.replace(/'/g,"\\'")}',1)" class="border border-red-800 text-red-800 font-bold px-4 py-1.5 rounded-lg text-sm hover:bg-red-800 hover:text-white">ADD +</button></div>`;
    });
  });
  document.getElementById('menu').innerHTML=html||"<p class='text-sm'>No dishes found.</p>";
}
window.addItem=(k,d)=>{cart[k]=(cart[k]||0)+d;if(cart[k]<=0)delete cart[k];renderTray();};
function renderTray(){
  const keys=Object.keys(cart);let t=0,n=0,h="";
  keys.forEach(k=>{const[cat,nm]=k.split("||");const price=MENU.find(m=>m.cat===cat).items.find(i=>i[0]===nm)[1];const q=cart[k];t+=price*q;n+=q;
   h+=`<div class="flex justify-between items-center text-sm border rounded-xl px-2.5 py-2"><span class="font-medium">${nm} <span class="text-stone-500">× ${q}</span><br/><b>₹${price*q}</b></span><span class="flex gap-1"><button onclick="addItem('${k.replace(/'/g,"\\'")}',1)" class="border w-7 h-7 rounded-lg font-bold">+</button><button onclick="addItem('${k.replace(/'/g,"\\'")}',-1)" class="border w-7 h-7 rounded-lg font-bold">−</button></span></div>`;});
  document.getElementById('tray').innerHTML=h||"<p class='text-sm text-stone-500'>Your tray is empty. Add dishes from the menu.</p>";
  document.getElementById('total').innerText=t;document.getElementById('navCount').innerText=n;
}
document.getElementById('search').oninput=renderMenu;
document.getElementById('chime').onclick=()=>{try{const c=new (window.AudioContext||window.webkitAudioContext)();const o=c.createOscillator();o.connect(c.destination);o.start();o.stop(c.currentTime+0.4);}catch(e){}};
let payRef="";
document.getElementById('payBtn').onclick=()=>{
  if(!Object.keys(cart).length){alert("Add at least 1 dish first!");go('menu');return;}
  const total=document.getElementById('total').innerText;
  payRef="QB"+Date.now().toString().slice(-6);
  document.getElementById('payAmt').innerText=total;document.getElementById('payAmt2').innerText=total;document.getElementById('payRef').innerText=payRef;
  const upi=`upi://pay?pa=${UPI_ID}&pn=QuickBiteCanteen&am=${total}&cu=INR&tn=${payRef}`;
  document.getElementById('upiStr').innerText=upi;document.getElementById('upiStr').classList.toggle('hidden',!!CUSTOM_QR);document.getElementById('qrBox').innerHTML="";
  if(CUSTOM_QR){document.getElementById('customQR').src=CUSTOM_QR;document.getElementById('customQR').classList.remove('hidden');}
  else{document.getElementById('customQR').classList.add('hidden');new QRCode(document.getElementById('qrBox'),{text:upi,width:190,height:190});}
  document.getElementById('payModal').classList.remove('hidden');
};
document.getElementById('cancelPay').onclick=()=>document.getElementById('payModal').classList.add('hidden');
document.getElementById('confirmPay').onclick=async()=>{
  const items=Object.entries(cart).map(([k,q])=>{const[cat,nm]=k.split("||");return{cat,name:nm,qty:q};});
  const total=+document.getElementById('total').innerText;
  const name=document.getElementById('cust').value||"Guest";
  const r=await fetch('/api/order',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,items,total,ref:payRef})}).then(r=>r.json());
  document.getElementById('payModal').classList.add('hidden');cart={};renderTray();showToken(r);fetchState();
};
function showToken(o){
  document.getElementById('tokBody').innerHTML=`<div class="border rounded-xl p-4 bg-stone-50"><div class="text-4xl font-extrabold tracking-tight">${o.token}</div><div class="text-sm mt-1"><b>${o.name}</b> • ₹${o.total}</div><div class="text-xs text-stone-600 mt-1">${o.items.map(i=>i.name+" ×"+i.qty).join(", ")}</div><div class="text-xs text-stone-500">Ref ${o.ref} • ${o.created} • <b class="text-green-700">${o.status}</b></div></div>`;
  document.getElementById('tokQR').innerHTML="";new QRCode(document.getElementById('tokQR'),{text:"QUICKBITE:"+o.token+":"+o.ref,width:140,height:140});
  document.getElementById('tokModal').classList.remove('hidden');
  const a=document.getElementById('activeTok');a.classList.remove('hidden');
  a.innerHTML=`<b>Active token ${o.token}</b> • ${o.status} <button onclick='reopenTok(${JSON.stringify(o).replace(/'/g,"&#39;")})' class="underline font-semibold">View pass</button>`;
}
window.reopenTok=(o)=>showToken(o);
document.getElementById('closeTok').onclick=()=>{document.getElementById('tokModal').classList.add('hidden');go('board');};
async function fetchState(){
  try{
   const s=await fetch('/api/state').then(r=>r.json());
   document.getElementById('ready').innerHTML=s.orders.filter(o=>o.status==='ready').map(o=>`<span class="bg-green-700 text-white font-bold px-5 py-2.5 rounded-xl text-xl">${o.token}</span>`).join('')||"<span class='text-sm text-stone-500'>No orders ready.</span>";
   document.getElementById('prep').innerHTML=s.orders.filter(o=>o.status==='preparing').map(o=>`<span class="bg-white border font-bold px-5 py-2.5 rounded-xl text-xl">${o.token}</span>`).join('')||"<span class='text-sm text-stone-500'>No orders in queue.</span>";
   document.getElementById('cQ').innerText=s.orders.filter(o=>o.status==='preparing').length;
   document.getElementById('cR').innerText=s.orders.filter(o=>o.status==='ready').length;
   document.getElementById('cD').innerText=s.done_today;
   if(isStaff){const f=await fetch('/api/staff/state');if(f.status===401){isStaff=false;showStaff();}else{const ks=await f.json();document.getElementById('klist').innerHTML=ks.orders.map(o=>`<div class="flex flex-wrap gap-2 items-center border rounded-xl p-3 bg-white"><b class="text-xl w-16">${o.token}</b><span class="text-sm flex-1"><b>${o.name}</b> • ₹${o.total}<br/><span class="text-stone-600">${o.items.map(i=>i.name+" ×"+i.qty).join(", ")}</span></span><span class="text-xs font-bold px-2 py-1 rounded ${o.status==='ready'?'bg-green-100 text-green-800':'bg-amber-100 text-amber-800'}">${o.status}</span>
   ${o.status==='preparing'?`<button onclick="act('${o.token}','ready')" class="bg-green-700 text-white text-sm px-3 py-1.5 rounded-lg font-semibold">Mark Ready</button>`:""}
   ${o.status==='ready'?`<button onclick="act('${o.token}','complete')" class="bg-stone-900 text-white text-sm px-3 py-1.5 rounded-lg font-semibold">Handed Over</button>`:""}</div>`).join('')||"<p class='text-sm text-stone-500'>No live orders.</p>";}}
   const cur=s.orders.filter(o=>o.status==='ready').map(o=>o.token).join(',');
   if(window._prev!==undefined&&cur.length>window._prev.length){document.getElementById('chime').click();}
   window._prev=cur;
  }catch(e){}
}
window.act=async(t,a)=>{const r=await fetch(`/api/order/${encodeURIComponent(t)}/${a}`,{method:'POST'});if(r.status===401){isStaff=false;showStaff();return;}fetchState();};
document.getElementById('loginForm').onsubmit=async(e)=>{e.preventDefault();const er=document.getElementById('loginErr');er.classList.add('hidden');
  const r=await fetch('/api/staff/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password:document.getElementById('staffPw').value})});
  const d=await r.json();document.getElementById('staffPw').value='';
  if(r.ok){isStaff=true;showStaff();}else{er.innerText=d.error||'Login failed';er.classList.remove('hidden');}};
document.getElementById('logoutBtn').onclick=async()=>{await fetch('/api/staff/logout',{method:'POST'});isStaff=false;document.getElementById('klist').innerHTML='';showStaff();};
cats();renderMenu();renderTray();fetchState();setInterval(fetchState,3000);
</script></body></html>
"""

@app.route("/")
def home():
    import json
    h = HTML.replace("__MENU__", json.dumps(MENU)).replace("__UPI__", CUSTOM_UPI_ID).replace("__CUSTOMQR__", CUSTOM_QR_IMAGE_URL)
    return render_template_string(h)

@app.route("/api/menu")
def menu(): return jsonify(MENU)

def _state(full):
    c = db()
    rows = c.execute("SELECT * FROM orders WHERE status IN ('preparing','ready') ORDER BY created").fetchall()
    done = c.execute("SELECT COUNT(*) v FROM orders WHERE status='done'").fetchone()["v"]
    c.close()
    import json as j
    def row(r):
        o = {"token":r["token"],"status":r["status"]}
        if full: o.update({"name":r["name"],"items":j.loads(r["items"]),"total":r["total"],"ref":r["ref"],"created":r["created"]})
        return o
    return {"orders":[row(r) for r in rows],"done_today":done}

@app.route("/api/state")
def state():
    # Public live board: token numbers and status only (no customer names / items)
    return jsonify(_state(False))

@app.route("/api/staff/state")
@staff_required
def staff_state():
    return jsonify(_state(True))

@app.route("/api/staff/me")
def staff_me():
    return jsonify({"staff": bool(session.get("staff"))})

@app.route("/api/staff/login", methods=["POST"])
def staff_login():
    ip = request.remote_addr or "?"
    n, until = _FAILS.get(ip, (0, 0))
    if until > time.time():
        return jsonify({"error": f"Too many attempts. Try again in {int(until-time.time())//60+1} min."}), 429
    pw = (request.get_json(silent=True) or {}).get("password", "")
    if STAFF_PASSWORD_HASH and isinstance(pw, str) and check_password_hash(STAFF_PASSWORD_HASH, pw):
        _FAILS.pop(ip, None)
        session.clear(); session["staff"] = True; session.permanent = True
        return jsonify({"ok": True})
    n += 1
    _FAILS[ip] = (0, time.time()+LOCK_SECS) if n >= MAX_TRIES else (n, 0)
    time.sleep(0.5)
    return jsonify({"error": "Incorrect password"}), 401

@app.route("/api/staff/logout", methods=["POST"])
def staff_logout():
    session.clear()
    return jsonify({"ok": True})

@app.route("/api/order", methods=["POST"])
def order():
    d = request.get_json(silent=True) or {}
    raw_items = d.get("items")
    if not isinstance(raw_items, list) or not raw_items or len(raw_items) > 60:
        return jsonify({"error": "Please add valid menu items."}), 400

    # Build a trusted price lookup from the server-side menu.
    prices = {(category["cat"], name): price
              for category in MENU for name, price in category["items"]}
    clean_items, total = [], 0
    for item in raw_items:
        if not isinstance(item, dict):
            return jsonify({"error": "Invalid order item."}), 400
        cat, name, qty = item.get("cat"), item.get("name"), item.get("qty")
        if (cat, name) not in prices or not isinstance(qty, int) or isinstance(qty, bool) or not 1 <= qty <= 30:
            return jsonify({"error": "Invalid menu item or quantity."}), 400
        clean_items.append({"cat": cat, "name": name, "qty": qty})
        total += prices[(cat, name)] * qty

    customer_name = str(d.get("name") or "Guest").strip()[:80] or "Guest"
    ref = str(d.get("ref") or "")[:40]
    tok = next_token()
    import json as j
    created = datetime.now().strftime("%d %b %H:%M")
    c = db()
    c.execute("INSERT INTO orders(token,name,items,total,status,ref,created) VALUES(?,?,?,?,?,?,?)",
      (tok, customer_name, j.dumps(clean_items), total, "preparing", ref, created))
    c.commit(); c.close()
    return jsonify({"token":tok,"name":customer_name,"items":clean_items,"total":total,"status":"preparing","ref":ref,"created":created})

@app.route("/api/order/<tok>/<act>", methods=["POST"])
@staff_required
def move(tok, act):
    if act not in ("ready", "complete"):
        return jsonify({"error": "bad action"}), 400
    st = "ready" if act=="ready" else "done"
    c = db(); c.execute("UPDATE orders SET status=? WHERE token=?",(st,tok)); c.commit(); c.close()
    return jsonify({"ok":True,"token":tok,"status":st})

if __name__=="__main__":
    print("QuickBite Diner running at http://127.0.0.1:5000")
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_DEBUG") == "1")
