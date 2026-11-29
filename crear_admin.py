
import os
import getpass

import bcrypt
import psycopg2
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL no está configurada en .env")


def crear_administrador():
    print("\n=== CREAR ADMINISTRADOR ===")

    username = input("Nombre de usuario: ").strip()
    password = getpass.getpass("Contraseña: ")

    if len(username) < 3:
        print("El usuario debe tener al menos 3 caracteres.")
        return

    if len(password) < 8:
        print("La contraseña debe tener al menos 8 caracteres.")
        return

    password_hash = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")

    conn = None

    try:
        conn = psycopg2.connect(DATABASE_URL)

        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO usuarios
                    (username, password_hash, rol, estudiante_id)
                VALUES (%s, %s, 'administrador', NULL)
                RETURNING id, username, rol;
                """,
                (username, password_hash)
            )

            usuario = cursor.fetchone()

        conn.commit()

        print("\nAdministrador creado correctamente.")
        print("ID:", usuario[0])
        print("Usuario:", usuario[1])
        print("Rol:", usuario[2])

    except psycopg2.errors.UniqueViolation:
        if conn:
            conn.rollback()
        print("Error: ese nombre de usuario ya existe.")

    except Exception as error:
        if conn:
            conn.rollback()
        print("Error al crear el administrador:", error)

    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    crear_administrador()
