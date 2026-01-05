from flask import Flask, request, send_from_directory, jsonify, session, redirect, url_for, make_response
from flask_cors import CORS
import pandas as pd
import numpy as np
import nltk
import string
import csv
import sqlite3
import json
import hashlib
import os
from datetime import datetime
from functools import wraps
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from nltk.stem import WordNetLemmatizer
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__, static_folder='.')
CORS(app, supports_credentials=True)

# Configuration SECRÈTE POUR LES SESSIONS
app.secret_key = os.environ.get('FLASK_SECRET_KEY')
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = False  # Mettre à True en production avec HTTPS
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = 3600  # 1 heure

# ===== DÉCORATEUR POUR ADMIN =====
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin_logged_in' not in session:
            return jsonify({"success": False, "error": "Accès non autorisé"}), 401
        return f(*args, **kwargs)
    return decorated_function

# ===== INITIALISATION BASE DE DONNÉES =====
def init_db():
    conn = sqlite3.connect('autolocation.db')
    c = conn.cursor()

    # Table admin
    c.execute('''CREATE TABLE IF NOT EXISTS admin_users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    full_name TEXT,
                    email TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )''')

    # Table utilisateurs
    c.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nom TEXT NOT NULL,
                    email TEXT NOT NULL,
                    phone TEXT,
                    modele TEXT,
                    date TEXT,
                    duree INTEGER,
                    message TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )''')

    # Table réservations
    c.execute('''CREATE TABLE IF NOT EXISTS reservations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nom TEXT NOT NULL,
                    email TEXT NOT NULL,
                    phone TEXT,
                    selectedCar TEXT,
                    dateDebut DATE,
                    dateFin DATE,
                    duree INTEGER,
                    lieuPrise TEXT,
                    lieuRetour TEXT,
                    assurance TEXT,
                    options TEXT,
                    prix_total REAL,
                    statut TEXT DEFAULT 'en_attente',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )''')

    # Table véhicules
    c.execute('''CREATE TABLE IF NOT EXISTS vehicules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    marque TEXT NOT NULL,
                    modele TEXT NOT NULL,
                    annee INTEGER,
                    prix_jour REAL,
                    disponible BOOLEAN DEFAULT 1,
                    image_url TEXT,
                    description TEXT
                )''')

    # Vérifier si admin existe
    c.execute("SELECT COUNT(*) FROM admin_users WHERE username = 'admin'")
    if c.fetchone()[0] == 0:
        admin_password = os.environ.get('ADMIN_PASSWORD')
        if not admin_password:
            raise ValueError("ADMIN_PASSWORD environment variable not set")
        password_hash = generate_password_hash(admin_password)
        c.execute('''INSERT INTO admin_users (username, password_hash, full_name, email)
                     VALUES (?, ?, ?, ?)''',
                 ('admin', password_hash, 'Administrateur', 'admin@autolocation.ma'))

    # Vérifier si véhicules existent
    c.execute("SELECT COUNT(*) FROM vehicules")
    if c.fetchone()[0] == 0:
        vehicules = [
            ('Dacia', 'Stepway', 2025, 300.0, 1,
             'https://cdn.motor1.com/images/mgl/mMxRMr/s1/dacia-sandero-stepway-2023.jpg',
             'SUV économique 2025'),
            ('Dacia', 'Logan', 2025, 350.0, 1,
             'https://tse4.mm.bing.net/th/id/OIP.4w7QhNw3t4kdZNtCFkORtgHaEK?rs=1&pid=ImgDetMain&o=7&rm=3',
             'Berline familiale 2025'),
            ('Renault', 'Clio 5', 2025, 250.0, 1,
             'https://img-4.linternaute.com/rp4-HkgdRmV9N9YeB0iEW3xg3nE=/1240x/smart/3ade6a5e0e414104854d3c521ec0e2bc/ccmcms-linternaute/12866343.jpg',
             'Citadine moderne 2025')
        ]
        c.executemany('''INSERT INTO vehicules (marque, modele, annee, prix_jour, disponible, image_url, description)
                         VALUES (?, ?, ?, ?, ?, ?, ?)''', vehicules)

    conn.commit()
    conn.close()

init_db()

# ===== CHATBOT =====
lemmatizer = WordNetLemmatizer()
vectorizer = TfidfVectorizer()
stopwords_fr = None
df_chatbot = None
tfidf_matrix = None

def setup_chatbot():
    global stopwords_fr, df_chatbot, tfidf_matrix
    try:
        nltk.download('punkt', quiet=True)
        nltk.download('stopwords', quiet=True)
        nltk.download('wordnet', quiet=True)
        stopwords_fr = nltk.corpus.stopwords.words('french')
    except Exception as e:
        print(f"Error downloading nltk data: {e}")
        stopwords_fr = []

    try:
        data = []
        with open('voitures.csv', 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            next(reader, None)
            for row in reader:
                if len(row) >= 2:
                    data.append([row[0], row[1]])
        df_chatbot = pd.DataFrame(data, columns=['question', 'reponse'])
    except Exception:
        df_chatbot = pd.DataFrame({
            'question': ['bonjour', 'prix', 'location'],
            'reponse': ['Bonjour !', 'Prix entre 250-350 DH/jour', 'Location disponible']
        })

    df_chatbot['clean'] = df_chatbot['question'].apply(preprocess)
    tfidf_matrix = vectorizer.fit_transform(df_chatbot['clean'])

def preprocess(text):
    text = text.lower()
    text = ''.join([c for c in text if c not in string.punctuation])
    tokens = nltk.word_tokenize(text)
    tokens = [lemmatizer.lemmatize(w) for w in tokens if w not in stopwords_fr]
    return ' '.join(tokens)

def chatbot_answer(user_input):
    cleaned_input = preprocess(user_input)
    input_vector = vectorizer.transform([cleaned_input])

    similarities = cosine_similarity(input_vector, tfidf_matrix)
    best_match_idx = similarities.argmax()

    if similarities[0][best_match_idx] > 0.3:
        return df_chatbot.iloc[best_match_idx]['reponse']
    return "Je ne comprends pas. Contactez-nous au 06 00 00 00 00"

# ===== ROUTES PAGES WEB =====
@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/<path:path>')
def serve_static(path):
    return send_from_directory('.', path)

# ===== ROUTES ADMIN =====
@app.route('/admin/login', methods=['POST'])
def admin_login():
    try:
        data = request.json
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()

        print(f"Tentative de connexion: {username}")  # Debug

        if not username or not password:
            return jsonify({"success": False, "error": "Nom d'utilisateur et mot de passe requis"})

        conn = sqlite3.connect('autolocation.db')
        c = conn.cursor()

        c.execute("SELECT id, username, password_hash FROM admin_users WHERE username = ?", (username,))
        admin = c.fetchone()

        if not admin:
            conn.close()
            return jsonify({"success": False, "error": "Utilisateur non trouvé"})

        if check_password_hash(admin[2], password):
            session['admin_logged_in'] = True
            session['admin_id'] = admin[0]
            session['admin_username'] = admin[1]

            conn.close()

            response = jsonify({
                "success": True,
                "message": "Connexion réussie",
                "admin": {
                    "id": admin[0],
                    "username": admin[1]
                }
            })

            return response
        else:
            conn.close()
            return jsonify({"success": False, "error": "Mot de passe incorrect"})

    except Exception as e:
        print(f"Erreur connexion: {str(e)}")  # Debug
        return jsonify({"success": False, "error": str(e)})

@app.route('/admin/logout')
def admin_logout():
    session.clear()
    return jsonify({"success": True, "message": "Déconnexion réussie"})

@app.route('/admin/check')
def check_admin():
    if 'admin_logged_in' in session:
        return jsonify({
            "success": True,
            "admin": {
                "id": session.get('admin_id'),
                "username": session.get('admin_username')
            }
        })
    return jsonify({"success": False, "error": "Non connecté"})

@app.route('/admin/dashboard/stats')
@admin_required
def admin_dashboard_stats():
    try:
        conn = sqlite3.connect('autolocation.db')
        c = conn.cursor()

        c.execute("SELECT COUNT(*) FROM users")
        total_users = c.fetchone()[0]

        c.execute("SELECT COUNT(*) FROM reservations")
        total_reservations = c.fetchone()[0]

        c.execute("SELECT COUNT(*) FROM vehicules")
        total_vehicles = c.fetchone()[0]

        c.execute("SELECT SUM(prix_total) FROM reservations")
        total_revenue = c.fetchone()[0] or 0

        # Réservations récentes
        c.execute('''SELECT id, nom, selectedCar, dateDebut, dateFin, prix_total, statut, created_at
                     FROM reservations ORDER BY created_at DESC LIMIT 10''')

        recent_reservations = []
        for row in c.fetchall():
            recent_reservations.append({
                "id": row[0],
                "nom": row[1],
                "vehicule": row[2],
                "date_debut": row[3],
                "date_fin": row[4],
                "prix_total": row[5] or 0,
                "statut": row[6],
                "created_at": row[7]
            })

        conn.close()

        return jsonify({
            "success": True,
            "stats": {
                "total_users": total_users,
                "total_reservations": total_reservations,
                "total_vehicles": total_vehicles,
                "total_revenue": float(total_revenue)
            },
            "recent_reservations": recent_reservations
        })

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/admin/users')
@admin_required
def get_all_users():
    try:
        conn = sqlite3.connect('autolocation.db')
        c = conn.cursor()

        c.execute('''SELECT id, nom, email, phone, modele, date, duree, created_at
                     FROM users ORDER BY created_at DESC''')

        users = []
        for row in c.fetchall():
            users.append({
                "id": row[0],
                "nom": row[1],
                "email": row[2],
                "phone": row[3],
                "modele": row[4],
                "date": row[5],
                "duree": row[6],
                "created_at": row[7]
            })

        conn.close()
        return jsonify({"success": True, "users": users})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/admin/reservations')
@admin_required
def get_all_reservations():
    try:
        conn = sqlite3.connect('autolocation.db')
        c = conn.cursor()

        c.execute('''SELECT id, nom, email, phone, selectedCar, dateDebut, dateFin,
                     duree, prix_total, statut, created_at
                     FROM reservations ORDER BY created_at DESC''')

        reservations = []
        for row in c.fetchall():
            reservations.append({
                "id": row[0],
                "nom": row[1],
                "email": row[2],
                "phone": row[3],
                "vehicule": row[4],
                "date_debut": row[5],
                "date_fin": row[6],
                "duree": row[7],
                "prix_total": float(row[8]) if row[8] else 0,
                "statut": row[9],
                "created_at": row[10]
            })

        conn.close()
        return jsonify({"success": True, "reservations": reservations})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/admin/reservations/<int:reservation_id>', methods=['PUT'])
@admin_required
def update_reservation(reservation_id):
    try:
        data = request.json
        new_status = data.get('statut')

        if not new_status:
            return jsonify({"success": False, "error": "Statut manquant"})

        conn = sqlite3.connect('autolocation.db')
        c = conn.cursor()

        c.execute("UPDATE reservations SET statut = ? WHERE id = ?",
                 (new_status, reservation_id))

        conn.commit()
        conn.close()

        return jsonify({"success": True, "message": "Statut mis à jour"})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/admin/vehicules')
@admin_required
def get_all_vehicules():
    try:
        conn = sqlite3.connect('autolocation.db')
        c = conn.cursor()

        c.execute('''SELECT id, marque, modele, annee, prix_jour, disponible,
                     image_url, description FROM vehicules''')

        vehicules = []
        for row in c.fetchall():
            vehicules.append({
                "id": row[0],
                "marque": row[1],
                "modele": row[2],
                "annee": row[3],
                "prix_jour": float(row[4]),
                "disponible": bool(row[5]),
                "image_url": row[6],
                "description": row[7]
            })

        conn.close()
        return jsonify({"success": True, "vehicules": vehicules})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

# ===== ROUTES PUBLIQUES =====
@app.route('/api/contact', methods=['POST'])
def submit_contact():
    try:
        data = request.form

        conn = sqlite3.connect('autolocation.db')
        c = conn.cursor()

        c.execute('''INSERT INTO users (nom, email, phone, modele, date, duree, message)
                     VALUES (?, ?, ?, ?, ?, ?, ?)''',
                 (data.get('nom'), data.get('email'), data.get('phone'),
                  data.get('modele'), data.get('date'), data.get('duree'),
                  data.get('message')))

        conn.commit()
        conn.close()

        return jsonify({"success": True, "message": "Message envoyé avec succès"})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/api/reserve', methods=['POST'])
def submit_reservation():
    try:
        data = request.form

        # Calcul du prix
        conn = sqlite3.connect('autolocation.db')
        c = conn.cursor()
        c.execute("SELECT prix_jour FROM vehicules WHERE modele = ?", (data.get('selectedCar'),))
        result = c.fetchone()
        if not result:
            return jsonify({"success": False, "error": "Véhicule non trouvé"})
        prix_jour = result[0]
        conn.close()

        date_debut = datetime.strptime(data.get('dateDebut'), '%Y-%m-%d')
        date_fin = datetime.strptime(data.get('dateFin'), '%Y-%m-%d')
        jours = (date_fin - date_debut).days + 1

        prix_total = prix_jour * jours

        # Assurance
        assurance = data.get('assurance', 'basique')
        if assurance == 'complete':
            prix_total += 80 * jours
        elif assurance == 'tous_risques':
            prix_total += 120 * jours

        # Options
        options = request.form.getlist('options[]')
        for option in options:
            if option == 'gps':
                prix_total += 40 * jours
            elif option == 'siege_bebe':
                prix_total += 30 * jours
            elif option == 'wifi':
                prix_total += 50 * jours

        conn = sqlite3.connect('autolocation.db')
        c = conn.cursor()

        c.execute('''INSERT INTO reservations
                     (nom, email, phone, selectedCar, dateDebut, dateFin, duree,
                      lieuPrise, lieuRetour, assurance, options, prix_total)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                 (data.get('nom'), data.get('email'), data.get('phone'),
                  data.get('selectedCar'), data.get('dateDebut'), data.get('dateFin'),
                  jours, data.get('lieuPrise'), data.get('lieuRetour'),
                  assurance, json.dumps(options), prix_total))

        reservation_id = c.lastrowid

        conn.commit()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Réservation effectuée avec succès",
            "reservation_id": reservation_id,
            "prix_total": prix_total
        })

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/api/chat', methods=['POST'])
def chatbot():
    try:
        user_message = request.form.get('message', '').strip()

        if not user_message:
            return jsonify({"success": False, "error": "Message vide"})

        response = chatbot_answer(user_message)

        return jsonify({"success": True, "response": response})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/api/vehicules')
def get_vehicules():
    try:
        conn = sqlite3.connect('autolocation.db')
        c = conn.cursor()

        c.execute('''SELECT marque, modele, annee, prix_jour, image_url, description
                     FROM vehicules WHERE disponible = 1''')

        vehicules = []
        for row in c.fetchall():
            vehicules.append({
                "marque": row[0],
                "modele": row[1],
                "annee": row[2],
                "prix_jour": float(row[3]),
                "image_url": row[4],
                "description": row[5]
            })

        conn.close()
        return jsonify({"success": True, "vehicules": vehicules})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

# ===== ROUTE SPÉCIALE POUR PROTÉGER ADMIN_DASHBOARD =====
@app.route('/admin_dashboard.html')
def serve_admin_dashboard():
    if 'admin_logged_in' not in session:
        return redirect('/admin_login.html')
    return send_from_directory('.', 'admin_dashboard.html')

# ===== ROUTE DE TEST =====
@app.route('/test')
def test():
    return jsonify({"status": "OK", "message": "Serveur fonctionnel"})

# ===== ROUTE DE DEBUG =====
@app.route('/debug/routes')
def debug_routes():
    routes = []
    for rule in app.url_map.iter_rules():
        routes.append({
            'endpoint': rule.endpoint,
            'methods': list(rule.methods),
            'path': str(rule)
        })
    return jsonify(routes)

# ===== DÉMARRAGE =====
if __name__ == '__main__':
    setup_chatbot()
    print("=" * 60)
    print("🚗 AutoLocation - Système de Location de Voitures")
    print("=" * 60)
    print("URL d'accès: http://localhost:5001")
    print("Test serveur: http://localhost:5001/test")
    print("Connexion Admin: http://localhost:5001/admin_login.html")
    print("Routes disponibles: http://localhost:5001/debug/routes")
    print("Identifiants admin:")
    print("  - Utilisateur: admin")
    print("  - Mot de passe: admin123")
    print("=" * 60)

    app.run(debug=False, port=5001, host='0.0.0.0')