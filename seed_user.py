"""
Cria o usuário inicial do sistema.

Uso:
    python seed_user.py
    python seed_user.py --username admin --password senha123
"""

import argparse
import sys

from werkzeug.security import generate_password_hash

from app import app, db, User


def seed_user(username: str, password: str) -> None:
    with app.app_context():
        db.create_all()

        existing = User.query.filter_by(username=username).first()
        if existing:
            print(f"Usuário '{username}' já existe. Nada a fazer.")
            sys.exit(0)

        user = User(
            username=username,
            password_hash=generate_password_hash(password),
        )
        db.session.add(user)
        db.session.commit()
        print(f"Usuário '{username}' criado com sucesso.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cria usuário inicial do QC Vision.")
    parser.add_argument("--username", default="admin", help="Nome de usuário (padrão: admin)")
    parser.add_argument("--password", default="admin123", help="Senha (padrão: admin123)")
    args = parser.parse_args()

    seed_user(args.username, args.password)
