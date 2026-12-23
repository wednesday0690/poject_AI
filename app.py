"""Deteksi Banyak Warna Pakaian + Chatbot Ollama.
DB default SQLite. Ganti ke PostgreSQL lewat env:
  DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/warna
"""
import os
import re
from datetime import datetime
import cv2, numpy as np, requests
from flask import Flask, request, jsonify, render_template
from sqlalchemy import (create_engine, MetaData, Table, Column, Integer, String,
                        Float, Text, DateTime, ForeignKey, select, insert, desc)

try:
    import dlib
    FACE = dlib.get_frontal_face_detector()
except ImportError:
    FACE = None

app = Flask(__name__, static_folder="js", static_url_path="/js", template_folder=".")
DB_URL = os.getenv("DATABASE_URL", "sqlite:///warna.db")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")

engine = create_engine(DB_URL)
meta = MetaData()
detections = Table("detections", meta,
    Column("id", Integer, primary_key=True),
    Column("created_at", DateTime, default=datetime.utcnow),
    Column("filename", String(255)),
    Column("total_pixels", Integer))
weights = Table("color_weights", meta,
    Column("id", Integer, primary_key=True),
    Column("detection_id", Integer, ForeignKey("detections.id")),
    Column("color_name", String(40)),
    Column("weight", Float),          # persen, total = 100
    Column("hex", String(7)))
chat_logs = Table("chat_logs", meta,
    Column("id", Integer, primary_key=True),
    Column("created_at", DateTime, default=datetime.utcnow),
    Column("question", Text), Column("answer", Text))
meta.create_all(engine)

# Palet halus: 14 keluarga warna pelangi x 3 nada (muda / normal / tua) + netral.
import colorsys
HUE_BINS = [(0, 6, "Merah"), (6, 21, "Oranye"), (21, 35, "Kuning"), (35, 47, "Hijau Lime"),
            (47, 76, "Hijau"), (76, 86, "Hijau Tosca"), (85, 97, "Tosca"), (97, 108, "Biru Langit"),
            (108, 125, "Biru"), (125, 135, "Nila"), (135, 150, "Ungu"), (150, 162, "Magenta"),
            (162, 172, "Pink"), (172, 180, "Merah")]
TONES = {"": (225, 235), " Muda": (80, 245), " Tua": (230, 105)}     # (saturasi, kecerahan)
RENAME = {"Oranye Tua": "Coklat", "Oranye Muda": "Peach", "Merah Muda": "Pink Muda",
          "Merah Tua": "Marun", "Kuning Tua": "Zaitun"}

def _hex(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h / 180, s / 255, v / 255)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))

COLORS = {}
for lo, hi, base in HUE_BINS:
    for t, (sat, val) in TONES.items():
        COLORS.setdefault(RENAME.get(base + t, base + t), _hex((lo + hi) / 2, sat, val))
COLORS.update({"Hitam": "#1a1a1a", "Abu Tua": "#555555", "Abu-abu": "#8d8d8d",
               "Abu Muda": "#c4c4c4", "Putih": "#f5f5f5"})

def classify(hsv):
    """Klasifikasi tiap piksel (HSV OpenCV: H 0-179) ke nama warna, vektorisasi."""
    h, s, v = hsv[..., 0].astype(int), hsv[..., 1].astype(int), hsv[..., 2].astype(int)
    out = np.empty(h.shape, dtype=object)
    tone = np.full(h.shape, "", dtype=object)
    tone[(s < 110) & (v >= 170)] = " Muda"
    tone[v < 120] = " Tua"
    for lo, hi, base in HUE_BINS:
        m = (h >= lo) & (h < hi)
        for t in TONES:
            out[m & (tone == t)] = RENAME.get(base + t, base + t)
    n = s < 30
    out[n & (v < 110)] = "Abu Tua"
    out[n & (v >= 110) & (v < 170)] = "Abu-abu"
    out[n & (v >= 170) & (v < 215)] = "Abu Muda"
    out[n & (v >= 215)] = "Putih"
    out[v < 50] = "Hitam"
    return out

def clothing_roi(img):
    """Area baju: di bawah wajah (dlib) atau tengah-bawah gambar jika tanpa dlib/wajah."""
    H, W = img.shape[:2]
    if FACE is not None:
        faces = FACE(cv2.cvtColor(img[..., :3], cv2.COLOR_BGR2RGB), 1)
        if faces:
            f = max(faces, key=lambda r: r.width() * r.height())
            fw, fh = f.width(), f.height()
            x1 = max(0, f.left() - fw // 2); x2 = min(W, f.right() + fw // 2)
            y1 = min(H - 1, f.bottom() + fh // 4); y2 = min(H, f.bottom() + int(fh * 2.5))
            if x2 > x1 and y2 > y1:
                return img[y1:y2, x1:x2], "dlib-face"
    return img[int(H * .3):int(H * .95), int(W * .15):int(W * .85)], "fallback-center"

FAMILY_OVERRIDE = {"Kuning Muda": "Krem", "Hijau Lime Tua": "Zaitun", "Pink Muda": "Pink",
                   "Abu Tua": "Abu-abu", "Abu Muda": "Abu-abu", "Peach": "Krem"}

def family(name):
    """Gabungkan nada muda/tua ke satu keluarga warna (mis. 'Hijau Muda' + 'Hijau Tua' -> 'Hijau')."""
    if name in FAMILY_OVERRIDE:
        return FAMILY_OVERRIDE[name]
    for suf in (" Muda", " Tua"):
        if name.endswith(suf):
            return name[: -len(suf)]
    return name

MIN_PERSEN = 2.0   # warna di bawah ini dianggap noise dan tidak ditampilkan

def detect(img):
    roi, method = clothing_roi(img)
    scale = 300 / max(roi.shape[:2])
    if scale < 1:
        roi = cv2.resize(roi, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    mask = roi[..., 3] > 128 if roi.shape[2] == 4 else np.ones(roi.shape[:2], bool)
    bgr = cv2.medianBlur(np.ascontiguousarray(roi[..., :3]), 5)          # haluskan noise kamera
    names = classify(cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV))
    flat_names, flat_bgr = names[mask], bgr[mask]
    if flat_names.size == 0:
        raise ValueError("Tidak ada piksel baju yang terbaca (gambar kosong/transparan).")
    u, inv = np.unique(flat_names, return_inverse=True)
    fam = np.array([family(n) for n in u], dtype=object)[inv]
    total = int(fam.size)
    res = []
    for f in np.unique(fam):
        sel = fam == f
        pct = float(sel.sum()) / total * 100
        b, g, r = flat_bgr[sel].mean(axis=0)                              # warna asli rata-rata
        res.append({"color": str(f), "weight": pct, "hex": "#%02x%02x%02x" % (int(r), int(g), int(b))})
    res.sort(key=lambda x: -x["weight"])
    keep = [x for x in res if x["weight"] >= MIN_PERSEN] or res[:1]
    tot = sum(x["weight"] for x in keep)
    for x in keep:                                                        # normalisasi -> total 100
        x["weight"] = round(x["weight"] / tot * 100, 2)
    return keep, total, method

@app.get("/")
def index():
    return render_template("index.html")

@app.post("/api/detect")
def api_detect():
    f = request.files.get("image")
    if not f:
        return jsonify(error="Pilih gambar dulu."), 400
    img = cv2.imdecode(np.frombuffer(f.read(), np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None:
        return jsonify(error="File bukan gambar yang valid."), 400
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    try:
        res, total, method = detect(img)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    valid = abs(sum(r["weight"] for r in res) - 100) < 0.5       # validasi bobot
    with engine.begin() as c:
        did = c.execute(insert(detections).values(filename=f.filename, total_pixels=total)).inserted_primary_key[0]
        c.execute(insert(weights), [dict(detection_id=did, color_name=r["color"], weight=r["weight"], hex=r["hex"]) for r in res])
    return jsonify(id=did, method=method, valid=valid, colors=res)

def history(limit=5):
    with engine.connect() as c:
        rows = c.execute(select(detections).order_by(desc(detections.c.id)).limit(limit)).all()
        out = []
        for d in rows:
            ws = c.execute(select(weights).where(weights.c.detection_id == d.id).order_by(desc(weights.c.weight))).all()
            out.append({"id": d.id, "filename": d.filename, "time": d.created_at.strftime("%d/%m/%Y %H:%M"),
                        "colors": [{"color": w.color_name, "weight": w.weight, "hex": w.hex} for w in ws]})
        return out

@app.get("/api/history")
def api_history():
    return jsonify(history(10))

def pilih_deteksi(q):
    """Deteksi yang ditanyakan: nomor '#13' / 'deteksi 13' jika disebut, selain itu yang terakhir."""
    m = re.search(r"(?:#|deteksi\s*(?:ke-?\s*)?)(\d+)", q.lower())
    with engine.connect() as c:
        query = select(detections).order_by(desc(detections.c.id)).limit(1)
        if m:
            query = query.where(detections.c.id == int(m.group(1)))
        d = c.execute(query).first()
        if d is None:
            return None, []
        ws = c.execute(select(weights).where(weights.c.detection_id == d.id)
                       .order_by(desc(weights.c.weight))).all()
    return d.id, [(w.color_name, f"{w.weight:.2f}".replace(".", ",") + "%") for w in ws]

def jawaban_pasti(q, did, colors):
    """Pertanyaan data yang umum dijawab langsung dari database agar tepat dan cepat."""
    t = " ".join(re.sub(r"[^a-z\s-]", " ", q.lower()).split())
    if "dominan" in t and not re.search(r"cocok|padu|kenapa|mengapa|kedua|tidak|selain", t):
        nama, persen = colors[0]
        return f"Warna paling dominan pada deteksi #{did} adalah {nama}, {persen}."
    daftar = ", ".join(f"{n} {p}" for n, p in colors)
    if re.search(r"warna apa (saja|aja)|(berapa|jumlah) (banyak )?warna", t):
        return f"Pada deteksi #{did} ada {len(colors)} warna: {daftar}."
    return None

@app.post("/api/chat")
def api_chat():
    q = (request.get_json(silent=True) or {}).get("message", "").strip()
    if not q:
        return jsonify(error="Pesan kosong."), 400
    did, colors = pilih_deteksi(q)
    ans = jawaban_pasti(q, did, colors) if colors else None
    if ans is None:
        data = (f"Deteksi #{did}: " + ", ".join(f"{n} {p}" for n, p in colors)) if colors else "(belum ada data)"
        system = ("Kamu asisten fashion. Jawab dalam Bahasa Indonesia, maksimal 2 kalimat, langsung ke inti. "
                  "Untuk warna dan persentase, pakai HANYA data di bawah dan tulis angkanya persis. "
                  "Jika informasinya tidak ada di data, katakan tidak tahu.\n" + data)
        try:
            r = requests.post(f"{OLLAMA_URL}/api/chat", timeout=120, json={
                "model": OLLAMA_MODEL, "stream": False, "keep_alive": "30m",
                "options": {"temperature": 0.2, "num_predict": 150},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": q}]})
            r.raise_for_status()
            ans = r.json()["message"]["content"]
        except Exception as e:
            return jsonify(error=f"Ollama tidak bisa dihubungi ({e}). Pastikan 'ollama serve' jalan dan model sudah di-pull."), 502
    with engine.begin() as c:
        c.execute(insert(chat_logs).values(question=q, answer=ans))
    return jsonify(answer=ans)

if __name__ == "__main__":
    app.run(debug=True)