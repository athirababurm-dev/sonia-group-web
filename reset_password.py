import secrets, app
pw = secrets.token_urlsafe(9)
with app.app.app_context():
    app.run('REPLACE INTO settings VALUES("password",?)', app.hashpw(pw))
print('NEW ADMIN PASSWORD:', pw)
