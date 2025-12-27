from flask import Flask, request, jsonify
import sqlite3
import datetime
import os
import pytz

app = Flask(__name__)
DB_FILE = 'database.db'

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    # Create table if not exists
    c.execute('''CREATE TABLE IF NOT EXISTS licenses
                 (key TEXT PRIMARY KEY, 
                  hwid TEXT, 
                  expiry_date TEXT, 
                  is_active INTEGER,
                  last_check TEXT)''')
    conn.commit()
    conn.close()

# Initialize API Key protection (Simple hardcoded admin key for management)
ADMIN_SECRET = "ADMIN_SECRET_KEY_CHANGE_THIS"

@app.route('/')
def home():
    return "License Server is Running."

@app.route('/verify', methods=['POST'])
def verify_license():
    data = request.json
    if not data:
        return jsonify({"status": "error", "message": "No data provided"}), 400
    
    license_key = data.get('license_key')
    hwid = data.get('hwid')
    
    if not license_key or not hwid:
        return jsonify({"status": "invalid", "message": "Missing key or HWID"}), 400
    
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    c.execute("SELECT hwid, expiry_date, is_active FROM licenses WHERE key=?", (license_key,))
    row = c.fetchone()
    
    if not row:
        conn.close()
        return jsonify({"status": "invalid", "message": "License key not found"}), 404
    
    stored_hwid, expiry_str, is_active = row
    
    if not is_active:
        conn.close()
        return jsonify({"status": "inactive", "message": "License has been disabled"}), 403
        
    # Check Expiry
    expiry_date = datetime.datetime.strptime(expiry_str, "%Y-%m-%d").date()
    today = datetime.datetime.now().date()
    
    if today > expiry_date:
        conn.close()
        return jsonify({"status": "expired", "message": f"License expired on {expiry_str}"}), 403
    
    # Check HWID / Lock HWID
    if stored_hwid is None or stored_hwid == "":
        # First time use: LOCK IT
        c.execute("UPDATE licenses SET hwid=?, last_check=? WHERE key=?", 
                  (hwid, datetime.datetime.now().isoformat(), license_key))
        conn.commit()
        conn.close()
        return jsonify({"status": "valid", "message": "License activated on this device"})
    elif stored_hwid != hwid:
        conn.close()
        return jsonify({"status": "mismatch", "message": "HWID Mismatch. License locked to another device."}), 403
    
    # Update last check
    c.execute("UPDATE licenses SET last_check=? WHERE key=?", 
              (datetime.datetime.now().isoformat(), license_key))
    conn.commit()
    conn.close()
    
    return jsonify({"status": "valid", "message": "License valid", "expiry": expiry_str})

@app.route('/admin/create', methods=['POST'])
def create_license():
    """
    Endpoint untuk Admin membuat license baru.
    Body: {"admin_secret": "...", "key": "...", "days": 30}
    """
    data = request.json
    if data.get('admin_secret') != ADMIN_SECRET:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
    key = data.get('key')
    days = data.get('days', 30)
    
    if not key:
        return jsonify({"status": "error", "message": "Key required"}), 400
        
    expiry_date = (datetime.datetime.now() + datetime.timedelta(days=days)).strftime("%Y-%m-%d")
    
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("INSERT INTO licenses (key, hwid, expiry_date, is_active, last_check) VALUES (?, ?, ?, ?, ?)",
                  (key, "", expiry_date, 1, ""))
        conn.commit()
        conn.close()
        return jsonify({"status": "success", "key": key, "expiry": expiry_date})
    except sqlite3.IntegrityError:
        return jsonify({"status": "error", "message": "Key already exists"}), 400

if __name__ == '__main__':
    if not os.path.exists(DB_FILE):
        init_db()
    
    # For local testing
    app.run(debug=True, port=5000)
else:
    # For production (Gunicorn)
    if not os.path.exists(DB_FILE):
        init_db()
