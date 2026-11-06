from getpass import getpass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password


def main() -> int:
    print("===== CADASTRO DO PRIMEIRO ADMINISTRADOR =====")

    with SessionLocal() as db:
        existing_user = db.scalar(select(User.id).limit(1))

        if existing_user is not None:
            print("Já existe um usuário cadastrado.")
            print("Cadastro inicial bloqueado.")
            return 1

        name = input("Nome do administrador: ").strip()
        email = input("E-mail: ").strip().lower()

        if not name or len(name) > 120:
            print("Nome inválido.")
            return 1

        if (
            not email
            or len(email) > 254
            or "@" not in email
            or email.startswith("@")
            or email.endswith("@")
        ):
            print("E-mail inválido.")
            return 1

        password = getpass("Senha (mínimo 12 caracteres): ")
        confirmation = getpass("Confirme a senha: ")

        if len(password) < 12:
            print("A senha deve possuir pelo menos 12 caracteres.")
            return 1

        if len(password) > 128:
            print("A senha deve possuir no máximo 128 caracteres.")
            return 1

        if password != confirmation:
            print("As senhas não coincidem.")
            return 1

        user = User(
            name=name,
            email=email,
            password_hash=hash_password(password),
            is_active=True,
            is_superuser=True,
        )

        db.add(user)

        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            print("Não foi possível cadastrar o administrador.")
            print("Verifique se o e-mail já está cadastrado.")
            return 1

        db.refresh(user)

        print("\nAdministrador cadastrado com sucesso!")
        print("ID:", user.id)
        print("E-mail:", user.email)
        print("Permissão: administrador principal")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
