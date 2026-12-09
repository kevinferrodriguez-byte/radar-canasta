"""Inicia sesión en Firebase Auth con correo y contraseña e imprime el ID token (JWT).

    export TOKEN=$(python scripts/token_firebase.py --api-key CLAVE_WEB)
La contraseña se pide sin mostrarla y no se guarda.
"""
import argparse
import getpass
import sys

import requests

p = argparse.ArgumentParser()
p.add_argument("--api-key", required=True, help="Clave de API web de Firebase")
a = p.parse_args()
sys.stderr.write("Correo: "); sys.stderr.flush()   # el aviso va a stderr: stdout solo lleva el token
correo = sys.stdin.readline().strip()
clave = getpass.getpass("Contraseña: ")
r = requests.post(f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={a.api_key}",
                  json={"email": correo, "password": clave, "returnSecureToken": True}, timeout=30)
if not r.ok:
    sys.exit(f"No se pudo iniciar sesión: {r.json().get('error', {}).get('message', r.text)}")
print(r.json()["idToken"])
