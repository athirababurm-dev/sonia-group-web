import os, json, sqlite3, secrets, uuid
from urllib.parse import quote
from flask import Flask, g, request, session, redirect, render_template, abort, flash
from werkzeug.security import generate_password_hash as hashpw, check_password_hash
D = os.path.dirname(os.path.abspath(__file__)); DB = os.path.join(D, 'site.db'); UP = os.path.join(D, 'static/uploads')
app = Flask(__name__)
kf = os.path.join(D, '.secret')
if not os.path.exists(kf): open(kf, 'w').write(secrets.token_hex(32))
app.config.update(SECRET_KEY=open(kf).read(), MAX_CONTENT_LENGTH=4*1024*1024, SESSION_COOKIE_SAMESITE='Lax')
FIELDS = {'categories': ['name','slug','label','description','image','position','visible'],
          'products': ['category_id','name','sub','description','image','position','visible']}
DEFAULTS = dict(whatsapp='971XXXXXXXXX', phone='+971 XX XXX XXXX', email='info@yourcompany.com', location='UAE',
  hero_title='Quality Products. Trusted Trading. Reliable Delivery.',
  hero_text='Wholesale and retail trading of beverages, tea and coffee, spices, food, flour, plastics, pulses, rice, personal care and more.',
  about='SONIA GENERAL TRADING LLC trades a wide range of products, wholesale and retail.\nWe operate our own delivery vehicles.',
  services='Wholesale Trading|Bulk supply for retailers and businesses.\nRetail Trading|Essential products for retail customers.\nProduct Distribution|Delivery with our own vehicles.',
  why='Wide Product Range|Many categories under one company.\nWholesale & Retail|Supply for different needs.\nOwn Delivery Service|Company-operated vehicles.\nCustomer Focus|Reliable service.')

def db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
    return g.db
@app.teardown_appcontext
def close(_):
    if 'db' in g: g.pop('db').close()
def q(sql, *a): return db().execute(sql, a).fetchall()
def run(sql, *a): db().execute(sql, a); db().commit()
def settings(): return {**DEFAULTS, **{r['k']: r['v'] for r in q('SELECT * FROM settings')}}

def init():
    new = not os.path.exists(DB); c = sqlite3.connect(DB)
    c.executescript('''CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY,name TEXT,slug TEXT UNIQUE,label TEXT,description TEXT,image TEXT,position INT,visible INT);
    CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,category_id INT,name TEXT,sub TEXT,description TEXT,image TEXT,position INT,visible INT);
    CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT);
    CREATE TABLE IF NOT EXISTS enquiries(id INTEGER PRIMARY KEY,at TEXT DEFAULT CURRENT_TIMESTAMP,name TEXT,email TEXT,phone TEXT,product TEXT,message TEXT);''')
    if new:
        for i, k in enumerate(json.load(open(os.path.join(D, 'seed.json')))):
            cid = c.execute('INSERT INTO categories VALUES(NULL,?,?,?,?,?,?,1)', (k['name'],k['slug'],k['label'],k['description'],k['image'],i)).lastrowid
            c.executemany('INSERT INTO products VALUES(NULL,?,?,?,?,?,?,1)', [(cid,p['name'],p['sub'],p['description'],p['image'],n) for n,p in enumerate(k['products'])])
        pw = os.environ.get('ADMIN_PASSWORD') or secrets.token_urlsafe(9)
        c.execute('INSERT INTO settings VALUES("password",?)', (hashpw(pw),))
        print('ADMIN PASSWORD:', pw)
    c.commit(); c.close()
init()

@app.before_request
def guard():
    session.setdefault('csrf', secrets.token_hex(16))
    if request.method == 'POST' and request.form.get('csrf') != session['csrf']: abort(400)
    if request.path.startswith('/admin') and request.path != '/admin/login' and not session.get('admin'):
        return redirect('/admin/login')
@app.context_processor
def common(): return dict(csrf=session.get("csrf"), s=settings(), year=__import__("datetime").date.today().year)

@app.get('/')
def home(): return render_template('home.html', cats=q('SELECT * FROM categories WHERE visible=1 ORDER BY position'))
@app.get('/c/<slug>')
def category(slug):
    c = q('SELECT * FROM categories WHERE slug=? AND visible=1', slug) or abort(404)
    return render_template('category.html', c=c[0], products=q('SELECT * FROM products WHERE category_id=? AND visible=1 ORDER BY position,id', c[0]['id']))
@app.post('/enquiry')
def enquiry():
    v = [request.form.get(k, '').strip()[:2000] for k in ('name','email','phone','product','message')]
    run('INSERT INTO enquiries(name,email,phone,product,message) VALUES(?,?,?,?,?)', *v)
    text = 'Enquiry\nName: {}\nEmail: {}\nPhone: {}\nCategory: {}\n\n{}'.format(*v)
    return redirect(f"https://wa.me/{settings()['whatsapp']}?text={quote(text)}")

fails = {}
@app.route('/admin/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        ip = request.remote_addr
        if fails.get(ip, 0) >= 8: abort(429)
        if check_password_hash(settings()['password'], request.form['password']):
            session.clear(); session['admin'] = True; return redirect('/admin')
        fails[ip] = fails.get(ip, 0) + 1; flash('Wrong password')
    return render_template('admin.html', view='login')
@app.post('/admin/logout')
def logout(): session.clear(); return redirect('/')

@app.get('/admin')
def admin(): return redirect('/admin/products')
@app.get('/admin/<any(categories,products):t>')
def listing(t):
    term, cat = request.args.get('q', ''), request.args.get('cat', '')
    if t == 'products':
        rows = q("SELECT p.*,c.name AS category FROM products p LEFT JOIN categories c ON c.id=p.category_id WHERE p.name LIKE ? AND (?='' OR c.id=?) ORDER BY c.position,p.position,p.id", f'%{term}%', cat, cat)
    else: rows = q('SELECT * FROM categories ORDER BY position')
    return render_template('admin.html', view='list', t=t, rows=rows, cats=q('SELECT * FROM categories ORDER BY position'), term=term, cat=cat)

def upload():
    f = request.files.get('file')
    if not f or not f.filename: return None
    head = f.read(12); f.seek(0)
    ext = 'jpg' if head[:3] == b'\xff\xd8\xff' else 'png' if head[:4] == b'\x89PNG' else 'webp' if head[8:] == b'WEBP' else None
    if not ext: abort(400, 'Only JPG, PNG or WEBP images')
    name = f'{uuid.uuid4().hex}.{ext}'; os.makedirs(UP, exist_ok=True); f.save(os.path.join(UP, name))
    return '/static/uploads/' + name

@app.route('/admin/<any(categories,products):t>/<int:i>', methods=['GET','POST'])
def edit(t, i):
    row = (q(f'SELECT * FROM {t} WHERE id=?', i) or abort(404))[0] if i else {}
    if request.method == 'POST':
        v = {k: request.form.get(k, '').strip() for k in FIELDS[t]}
        v['visible'] = int('visible' in request.form); v['position'] = request.form.get('position', 0, int)
        v['image'] = upload() or v['image']
        if t == 'categories':
            v['slug'] = '-'.join(''.join(ch if ch.isalnum() else ' ' for ch in (v['slug'] or v['name']).lower()).split())
        cols = FIELDS[t]
        try:
            if i: run(f"UPDATE {t} SET {','.join(k+'=?' for k in cols)} WHERE id=?", *[v[k] for k in cols], i)
            else: run(f"INSERT INTO {t}({','.join(cols)}) VALUES({','.join('?'*len(cols))})", *[v[k] for k in cols])
        except sqlite3.IntegrityError: abort(400, 'That category address is already used')
        flash('Saved'); return redirect(f'/admin/{t}')
    return render_template('admin.html', view='edit', t=t, i=i, row=row, fields=FIELDS[t], cats=q('SELECT * FROM categories ORDER BY position'))
@app.post('/admin/<any(categories,products,enquiries):t>/<int:i>/delete')
def delete(t, i):
    if t == 'categories' and q('SELECT 1 FROM products WHERE category_id=? LIMIT 1', i): flash('Move or delete its products first')
    else: run(f'DELETE FROM {t} WHERE id=?', i); flash('Deleted')
    return redirect(f'/admin/{t}')
@app.get('/admin/enquiries')
def inbox(): return render_template('admin.html', view='inbox', rows=q('SELECT * FROM enquiries ORDER BY id DESC'))
@app.route('/admin/settings', methods=['GET','POST'])
def edit_settings():
    if request.method == 'POST':
        for k in DEFAULTS: run('REPLACE INTO settings VALUES(?,?)', k, request.form[k].replace('\r', ''))
        pw = request.form.get('new_password', '')
        if pw and len(pw) < 8: flash('Password not changed: use 8+ characters')
        elif pw: run('REPLACE INTO settings VALUES("password",?)', hashpw(pw))
        flash('Settings saved'); return redirect('/admin/settings')
    return render_template('admin.html', view='settings', keys=DEFAULTS)
if __name__ == '__main__': app.run(port=5000)
