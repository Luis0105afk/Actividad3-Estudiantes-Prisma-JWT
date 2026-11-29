import secrets
import hashlib
import hmac
import bcrypt

from typing import Annotated
from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from main import (
    app,
    conexion,
    consultar,
    escribir,
    usuario_actual,
    solo_admin,
    CalificacionEntrada,
    JWT_SECRET
)


# ==========================================
# NUEVA INTERFAZ
# ==========================================

@app.get("/gestion/")
def pagina_actualizada():
    return FileResponse("static/gestion.html")


# ==========================================
# CONSULTAR INSCRIPCIONES
# ==========================================

@app.get("/inscripciones")
def listar_inscripciones(
    usuario: Annotated[dict, Depends(solo_admin)]
):
    return consultar("""
        SELECT
            i.id,
            i.estudiante_id,
            i.curso_id,
            e.nombre AS estudiante,
            c.nombre AS curso
        FROM inscripciones i
        JOIN estudiantes e
            ON e.id = i.estudiante_id
        JOIN cursos c
            ON c.id = i.curso_id
        ORDER BY e.nombre, c.nombre
    """)


# ==========================================
# REGISTRAR O ACTUALIZAR CALIFICACION
# ==========================================

@app.put("/calificaciones")
def actualizar_calificacion(
    datos: CalificacionEntrada,
    usuario: Annotated[dict, Depends(solo_admin)]
):
    return escribir(
        """
        INSERT INTO calificaciones (
            inscripcion_id,
            parcial,
            calificacion
        )
        VALUES (%s, %s, %s)

        ON CONFLICT (inscripcion_id, parcial)
        DO UPDATE SET
            calificacion = EXCLUDED.calificacion

        RETURNING
            id,
            inscripcion_id,
            parcial,
            calificacion
        """,
        (
            datos.inscripcion_id,
            datos.parcial,
            datos.calificacion
        )
    )


# ==========================================
# RECUPERACION DE CONTRASEÑA
# ==========================================

class RecuperarPassword(BaseModel):
    username: str = Field(
        min_length=1,
        max_length=100
    )

    codigo: str = Field(
        pattern=r"^[0-9]{6}$"
    )

    nueva_password: str = Field(
        min_length=8,
        max_length=72
    )


def proteger_codigo(usuario_id, codigo):
    mensaje = f"{usuario_id}:{codigo}".encode()

    return hmac.new(
        JWT_SECRET.encode(),
        mensaje,
        hashlib.sha256
    ).hexdigest()


@app.post("/recuperacion/generar")
def generar_codigo(
    usuario: Annotated[dict, Depends(usuario_actual)]
):
    codigo = f"{secrets.randbelow(1000000):06d}"

    codigo_hash = proteger_codigo(
        usuario["id"],
        codigo
    )

    consultar(
        """
        INSERT INTO recuperacion_password (
            usuario_id,
            codigo_hash,
            intentos
        )
        VALUES (%s, %s, 0)

        ON CONFLICT (usuario_id)
        DO UPDATE SET
            codigo_hash = EXCLUDED.codigo_hash,
            intentos = 0
        """,
        (
            usuario["id"],
            codigo_hash
        )
    )

    return {
        "codigo": codigo,
        "mensaje": (
            "Guarda este código en un lugar seguro. "
            "Solo puede utilizarse una vez."
        )
    }


@app.post("/recuperacion/restablecer")
def restablecer_password(
    datos: RecuperarPassword
):
    password_bytes = datos.nueva_password.encode()

    if len(password_bytes) > 72:
        raise HTTPException(
            400,
            "La contraseña supera el límite permitido."
        )

    correcto = False

    with conexion() as conn:
        with conn.cursor() as cur:

            cur.execute(
                """
                SELECT
                    u.id,
                    r.codigo_hash,
                    r.intentos
                FROM usuarios u
                JOIN recuperacion_password r
                    ON r.usuario_id = u.id
                WHERE u.username = %s
                FOR UPDATE OF r
                """,
                (datos.username,)
            )

            registro = cur.fetchone()

            if registro and registro["intentos"] < 5:

                codigo_hash = proteger_codigo(
                    registro["id"],
                    datos.codigo
                )

                correcto = hmac.compare_digest(
                    codigo_hash,
                    registro["codigo_hash"]
                )

                if correcto:

                    nuevo_hash = bcrypt.hashpw(
                        password_bytes,
                        bcrypt.gensalt()
                    ).decode()

                    cur.execute(
                        """
                        UPDATE usuarios
                        SET password_hash = %s
                        WHERE id = %s
                        """,
                        (
                            nuevo_hash,
                            registro["id"]
                        )
                    )

                    cur.execute(
                        """
                        DELETE FROM recuperacion_password
                        WHERE usuario_id = %s
                        """,
                        (registro["id"],)
                    )

                else:

                    cur.execute(
                        """
                        UPDATE recuperacion_password
                        SET intentos = intentos + 1
                        WHERE usuario_id = %s
                        """,
                        (registro["id"],)
                    )

    if not correcto:
        raise HTTPException(
            400,
            "Código incorrecto, inexistente o bloqueado."
        )

    return {
        "mensaje": "Contraseña actualizada correctamente."
    }