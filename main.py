
import os
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated

import bcrypt
import jwt
import psycopg2
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from psycopg2 import IntegrityError
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, EmailStr, Field
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
JWT_SECRET = os.getenv("JWT_SECRET")

if not DATABASE_URL or not JWT_SECRET or len(JWT_SECRET) < 32:
    raise RuntimeError("Configura DATABASE_URL y JWT_SECRET en .env")

app = FastAPI(
    title="Actividad 3 - Control de Estudiantes con JWT",
    version="1.0.0"
)
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/app/")
def pagina_web():
    return FileResponse("static/index.html")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


# CONEXION CON NEON

@contextmanager
def conexion():
    conn = psycopg2.connect(
        DATABASE_URL,
        cursor_factory=RealDictCursor
    )
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def consultar(sql, params=(), uno=False):
    with conexion() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            if cur.description:
                return cur.fetchone() if uno else cur.fetchall()
            return None


def escribir(sql, params=()):
    try:
        return consultar(sql, params, uno=True)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail="El registro ya existe o incumple una relación"
        ) from exc


# AUTENTICACION JWT

def generar_token(usuario):
    ahora = datetime.now(timezone.utc)

    return jwt.encode(
        {
            "sub": str(usuario["id"]),
            "rol": usuario["rol"],
            "iat": ahora,
            "exp": ahora + timedelta(minutes=60)
        },
        JWT_SECRET,
        algorithm="HS256"
    )


def usuario_actual(
    token: Annotated[str, Depends(oauth2_scheme)]
):
    error = HTTPException(
        status_code=401,
        detail="Token inválido o expirado",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:
        datos = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=["HS256"]
        )
        identificador = int(datos["sub"])
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        raise error

    usuario = consultar(
        """SELECT id, username, rol, estudiante_id
           FROM usuarios WHERE id = %s""",
        (identificador,),
        uno=True
    )

    if not usuario or usuario["rol"] not in (
        "administrador", "estudiante"
    ):
        raise error

    return usuario


def solo_admin(
    usuario: Annotated[dict, Depends(usuario_actual)]
):
    if usuario["rol"] != "administrador":
        raise HTTPException(
            status_code=403,
            detail="Acceso exclusivo para el administrador"
        )
    return usuario


def verificar_estudiante(estudiante_id, usuario):
    if (
        usuario["rol"] != "administrador"
        and usuario["estudiante_id"] != estudiante_id
    ):
        raise HTTPException(
            status_code=403,
            detail="No puedes consultar datos de otro estudiante"
        )


# MODELOS DE DATOS

class EstudianteEntrada(BaseModel):
    nombre: str = Field(min_length=2, max_length=150)
    email: EmailStr
    fecha_nac: str | None = None


class CursoEntrada(BaseModel):
    nombre: str = Field(min_length=2, max_length=150)
    creditos: int = Field(default=3, ge=1, le=30)


class InscripcionEntrada(BaseModel):
    estudiante_id: int = Field(gt=0)
    curso_id: int = Field(gt=0)


class CalificacionEntrada(BaseModel):
    inscripcion_id: int = Field(gt=0)
    parcial: int = Field(ge=1, le=10)
    calificacion: Decimal = Field(
        ge=0, le=10, max_digits=5, decimal_places=2
    )


class CuentaEstudiante(BaseModel):
    estudiante_id: int = Field(gt=0)
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=8)


# INICIO Y LOGIN

@app.get("/")
def inicio():
    return {
        "mensaje": "API de Control de Estudiantes",
        "documentacion": "/docs"
    }


@app.post("/login")
def login(
    datos: Annotated[OAuth2PasswordRequestForm, Depends()]
):
    usuario = consultar(
        """SELECT id, username, password_hash,
                  rol, estudiante_id
           FROM usuarios WHERE username = %s""",
        (datos.username,),
        uno=True
    )

    if (
        not usuario
        or not bcrypt.checkpw(
            datos.password.encode(),
            usuario["password_hash"].encode()
        )
    ):
        raise HTTPException(
            status_code=401,
            detail="Usuario o contraseña incorrectos"
        )

    return {
        "access_token": generar_token(usuario),
        "token_type": "bearer"
    }


@app.get("/me")
def mi_cuenta(
    usuario: Annotated[dict, Depends(usuario_actual)]
):
    return usuario


# ESTUDIANTES

@app.get("/estudiantes")
def listar_estudiantes(
    usuario: Annotated[dict, Depends(solo_admin)]
):
    return consultar(
        """SELECT id, nombre, email, fecha_nac
           FROM estudiantes ORDER BY id"""
    )


@app.post("/estudiantes", status_code=201)
def crear_estudiante(
    datos: EstudianteEntrada,
    usuario: Annotated[dict, Depends(solo_admin)]
):
    return escribir(
        """INSERT INTO estudiantes (nombre, email, fecha_nac)
           VALUES (%s, %s, %s)
           RETURNING id, nombre, email, fecha_nac""",
        (datos.nombre, datos.email, datos.fecha_nac)
    )


@app.get("/estudiantes/{estudiante_id}")
def detalle_estudiante(
    estudiante_id: int,
    usuario: Annotated[dict, Depends(usuario_actual)]
):
    verificar_estudiante(estudiante_id, usuario)

    dato = consultar(
        """SELECT id, nombre, email, fecha_nac
           FROM estudiantes WHERE id = %s""",
        (estudiante_id,),
        uno=True
    )

    if not dato:
        raise HTTPException(404, "Estudiante no encontrado")

    return dato


# CURSOS

@app.get("/cursos")
def listar_cursos(
    usuario: Annotated[dict, Depends(usuario_actual)]
):
    return consultar(
        "SELECT id, nombre, creditos FROM cursos ORDER BY id"
    )


@app.post("/cursos", status_code=201)
def crear_curso(
    datos: CursoEntrada,
    usuario: Annotated[dict, Depends(solo_admin)]
):
    return escribir(
        """INSERT INTO cursos (nombre, creditos)
           VALUES (%s, %s)
           RETURNING id, nombre, creditos""",
        (datos.nombre, datos.creditos)
    )


# INSCRIPCIONES

@app.post("/inscripciones", status_code=201)
def inscribir(
    datos: InscripcionEntrada,
    usuario: Annotated[dict, Depends(solo_admin)]
):
    return escribir(
        """INSERT INTO inscripciones (estudiante_id, curso_id)
           VALUES (%s, %s)
           RETURNING id, estudiante_id, curso_id, fecha""",
        (datos.estudiante_id, datos.curso_id)
    )


@app.get("/mis-cursos")
def mis_cursos(
    usuario: Annotated[dict, Depends(usuario_actual)]
):
    if (
        usuario["rol"] != "estudiante"
        or usuario["estudiante_id"] is None
    ):
        raise HTTPException(
            403,
            "Se requiere una cuenta vinculada a un estudiante"
        )

    return consultar(
        """SELECT c.id, c.nombre, c.creditos, i.fecha
           FROM inscripciones i
           JOIN cursos c ON c.id = i.curso_id
           WHERE i.estudiante_id = %s
           ORDER BY c.nombre""",
        (usuario["estudiante_id"],)
    )


# CALIFICACIONES

@app.post("/calificaciones", status_code=201)
def registrar_calificacion(
    datos: CalificacionEntrada,
    usuario: Annotated[dict, Depends(solo_admin)]
):
    return escribir(
        """INSERT INTO calificaciones
           (inscripcion_id, parcial, calificacion)
           VALUES (%s, %s, %s)
           RETURNING id, inscripcion_id, parcial, calificacion""",
        (
            datos.inscripcion_id,
            datos.parcial,
            datos.calificacion
        )
    )


# VISTAS SQL

@app.get("/promedios")
def promedios(
    usuario: Annotated[dict, Depends(solo_admin)]
):
    return consultar(
        "SELECT * FROM vista_promedio_estudiante ORDER BY nombre"
    )


@app.get("/promedios/{estudiante_id}")
def promedio_estudiante(
    estudiante_id: int,
    usuario: Annotated[dict, Depends(usuario_actual)]
):
    verificar_estudiante(estudiante_id, usuario)

    return consultar(
        """SELECT * FROM vista_promedio_estudiante
           WHERE estudiante_id = %s""",
        (estudiante_id,),
        uno=True
    )


@app.get("/cursos-inscritos")
def cursos_inscritos(
    usuario: Annotated[dict, Depends(solo_admin)]
):
    return consultar(
        "SELECT * FROM vista_cursos_inscritos ORDER BY curso"
    )


@app.get("/boletas")
def boletas(
    usuario: Annotated[dict, Depends(solo_admin)]
):
    return consultar(
        """SELECT * FROM vista_boleta_estudiante
           ORDER BY estudiante, curso, parcial"""
    )


@app.get("/boletas/{estudiante_id}")
def boleta_estudiante(
    estudiante_id: int,
    usuario: Annotated[dict, Depends(usuario_actual)]
):
    verificar_estudiante(estudiante_id, usuario)

    return consultar(
        """SELECT * FROM vista_boleta_estudiante
           WHERE estudiante_id = %s
           ORDER BY curso, parcial""",
        (estudiante_id,)
    )


@app.get("/reprobados")
def reprobados(
    usuario: Annotated[dict, Depends(solo_admin)]
):
    return consultar(
        """SELECT * FROM vista_reprobados
           ORDER BY estudiante, curso"""
    )


# CREAR CUENTAS DE ESTUDIANTES

@app.post("/usuarios/estudiante", status_code=201)
def crear_cuenta_estudiante(
    datos: CuentaEstudiante,
    usuario: Annotated[dict, Depends(solo_admin)]
):
    existe = consultar(
        "SELECT id FROM estudiantes WHERE id = %s",
        (datos.estudiante_id,),
        uno=True
    )

    if not existe:
        raise HTTPException(
            status_code=404,
            detail="Estudiante no encontrado"
        )

    clave = bcrypt.hashpw(
        datos.password.encode(),
        bcrypt.gensalt()
    ).decode()

    return escribir(
        """INSERT INTO usuarios
           (username, password_hash, rol, estudiante_id)
           VALUES (%s, %s, 'estudiante', %s)
           RETURNING id, username, rol, estudiante_id""",
        (
            datos.username,
            clave,
            datos.estudiante_id
        )
    )
