# Run

    pip install -r requirements.txt
    python app.py

Site: http://127.0.0.1:5000  Admin: /admin
The admin password prints once on first run (or set ADMIN_PASSWORD before it).

Live hosting: use a Python host with a persistent disk (VPS, PythonAnywhere), run with a WSGI server over HTTPS, not `python app.py`. GitHub Pages/Netlify static cannot run it.
Back up site.db and static/uploads.
