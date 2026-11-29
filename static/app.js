
let token = "";
let usuario = null;

const $ = (id) => document.getElementById(id);

function escapar(valor) {
  return String(valor ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  })[c]);
}

async function peticion(ruta, opciones = {}) {
  const respuesta = await fetch(ruta, {
    ...opciones,
    headers: {
      ...(opciones.body ? { "Content-Type": "application/json" } : {}),
      Authorization: `Bearer ${token}`,
      ...opciones.headers
    }
  });

  const datos = await respuesta.json();

  if (!respuesta.ok) {
    throw new Error(
      typeof datos.detail === "string"
        ? datos.detail
        : JSON.stringify(datos.detail)
    );
  }

  return datos;
}

$("loginForm").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  $("loginError").textContent = "";

  const formulario = new URLSearchParams();
  formulario.append("username", $("username").value);
  formulario.append("password", $("password").value);

  try {
    const respuesta = await fetch("/login", {
      method: "POST",
      body: formulario
    });

    const datos = await respuesta.json();

    if (!respuesta.ok) {
      throw new Error(datos.detail || "No se pudo iniciar sesión");
    }

    token = datos.access_token;
    usuario = await peticion("/me");

    $("login").classList.add("oculto");
    $("panel").classList.remove("oculto");
    $("bienvenida").textContent =
      `${usuario.username} | Rol: ${usuario.rol}`;

    construirMenu();
    await mostrar("inicio");

  } catch (error) {
    token = "";
    $("loginError").textContent = error.message;
  }
});

$("salir").addEventListener("click", () => {
  token = "";
  usuario = null;
  $("password").value = "";
  $("panel").classList.add("oculto");
  $("login").classList.remove("oculto");
  $("contenido").replaceChildren();
});

const opcionesAdmin = [
  ["inicio", "Inicio"],
  ["estudiantes", "Estudiantes"],
  ["cursos", "Cursos"],
  ["promedios", "Promedios"],
  ["boletas", "Boletas"],
  ["reprobados", "Reprobados"],
  ["registro", "Registrar datos"]
];

const opcionesEstudiante = [
  ["inicio", "Inicio"],
  ["perfil", "Mis datos"],
  ["mis-cursos", "Mis cursos"],
  ["mi-promedio", "Mi promedio"],
  ["mi-boleta", "Mi boleta"]
];

function construirMenu() {
  const opciones = usuario.rol === "administrador"
    ? opcionesAdmin
    : opcionesEstudiante;

  $("menu").replaceChildren();

  for (const [clave, nombre] of opciones) {
    const boton = document.createElement("button");
    boton.textContent = nombre;
    boton.addEventListener("click", () => mostrar(clave));
    $("menu").appendChild(boton);
  }
}

function tabla(datos) {
  if (!Array.isArray(datos)) {
    datos = datos ? [datos] : [];
  }

  if (!datos.length) {
    return "<p>No hay registros para mostrar.</p>";
  }

  const columnas = Object.keys(datos[0]);

  return `
    <div class="tabla">
      <table>
        <thead>
          <tr>${columnas.map(
            c => `<th>${escapar(c)}</th>`
          ).join("")}</tr>
        </thead>
        <tbody>
          ${datos.map(fila => `
            <tr>${columnas.map(c =>
              `<td>${escapar(fila[c])}</td>`
            ).join("")}</tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
}

async function mostrar(seccion) {
  $("contenido").innerHTML = "<p>Cargando...</p>";

  if (seccion === "inicio") {
    $("titulo").textContent = "Bienvenido";
    $("contenido").textContent =
      "Selecciona una opción del menú para continuar.";
    return;
  }

  if (seccion === "registro") {
    $("titulo").textContent = "Registrar información";
    mostrarFormularios();
    return;
  }

  const rutas = {
    estudiantes: ["/estudiantes", "Estudiantes"],
    cursos: ["/cursos", "Cursos"],
    promedios: ["/promedios", "Promedios"],
    boletas: ["/boletas", "Boletas"],
    reprobados: ["/reprobados", "Reprobados"],
    perfil: [
      `/estudiantes/${usuario.estudiante_id}`,
      "Mis datos"
    ],
    "mis-cursos": ["/mis-cursos", "Mis cursos"],
    "mi-promedio": [
      `/promedios/${usuario.estudiante_id}`,
      "Mi promedio"
    ],
    "mi-boleta": [
      `/boletas/${usuario.estudiante_id}`,
      "Mi boleta"
    ]
  };

  const [ruta, titulo] = rutas[seccion];
  $("titulo").textContent = titulo;

  try {
    const datos = await peticion(ruta);
    $("contenido").innerHTML = tabla(datos);
  } catch (error) {
    $("contenido").textContent = `Error: ${error.message}`;
  }
}

function mostrarFormularios() {
  $("contenido").innerHTML = `
    <div class="formulario">
      <label for="tipoRegistro">¿Qué deseas registrar?</label>
      <select id="tipoRegistro">
        <option value="estudiantes">Estudiante</option>
        <option value="cursos">Curso</option>
        <option value="inscripciones">Inscripción</option>
        <option value="calificaciones">Calificación</option>
      </select>

      <form id="registroForm">
        <div id="campos"></div>
        <button type="submit">Guardar registro</button>
      </form>

      <p id="resultado"></p>
    </div>
  `;

  const campos = {
    estudiantes: `
      <label>Nombre</label>
      <input name="nombre" required>
      <label>Correo electrónico</label>
      <input name="email" type="email" required>
      <label>Fecha de nacimiento</label>
      <input name="fecha_nac" type="date">
    `,
    cursos: `
      <label>Nombre del curso</label>
      <input name="nombre" required>
      <label>Créditos</label>
      <input name="creditos" type="number" min="1" max="30"
             value="3" required>
    `,
    inscripciones: `
      <label>ID del estudiante</label>
      <input name="estudiante_id" type="number" min="1" required>
      <label>ID del curso</label>
      <input name="curso_id" type="number" min="1" required>
    `,
    calificaciones: `
      <label>ID de inscripción</label>
      <input name="inscripcion_id" type="number" min="1" required>
      <label>Parcial</label>
      <input name="parcial" type="number" min="1" max="10" required>
      <label>Calificación (0 a 10)</label>
      <input name="calificacion" type="number" min="0" max="10"
             step="0.01" required>
    `
  };

  function actualizarCampos() {
    $("campos").innerHTML = campos[$("tipoRegistro").value];
    $("resultado").textContent = "";
  }

  $("tipoRegistro").addEventListener("change", actualizarCampos);
  actualizarCampos();

  $("registroForm").addEventListener("submit", async (evento) => {
    evento.preventDefault();

    const tipo = $("tipoRegistro").value;
    const formulario = new FormData($("registroForm"));
    const datos = Object.fromEntries(formulario.entries());

    for (const campo of [
      "creditos", "estudiante_id", "curso_id",
      "inscripcion_id", "parcial", "calificacion"
    ]) {
      if (datos[campo] !== undefined) {
        datos[campo] = Number(datos[campo]);
      }
    }

    if (datos.fecha_nac === "") {
      datos.fecha_nac = null;
    }

    try {
      const creado = await peticion(`/${tipo}`, {
        method: "POST",
        body: JSON.stringify(datos)
      });

      $("resultado").className = "exito";
      $("resultado").textContent =
        `Registro creado correctamente. ID: ${creado.id}`;

      $("registroForm").reset();

    } catch (error) {
      $("resultado").className = "error";
      $("resultado").textContent = error.message;
    }
  });
}