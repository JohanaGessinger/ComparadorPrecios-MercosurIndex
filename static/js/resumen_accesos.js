// Gestión > Accesos: 3 gráficos de resumen (datos ya calculados del server, embebidos
// con json_script — no hay API que consultar acá) + el botón para mostrar/ocultar la
// tabla cruda de abajo. Mismo patrón que resumen_busquedas.js.
document.addEventListener("DOMContentLoaded", () => {
  const PALETA = ["#0076FC", "#FB1E25", "#07A751", "#FEBD0B", "#003078", "#8CC1FD", "#8FD7B0", "#8B6706", "#0A0A27", "#AF1519"];

  function leerDatos(id) {
    const elemento = document.getElementById(id);
    return elemento ? JSON.parse(elemento.textContent) : [];
  }

  function graficoBarras(idCanvas, etiquetas, valores, tituloEje, sinDatosTexto) {
    const canvas = document.getElementById(idCanvas);
    if (!canvas) return;
    if (!etiquetas.length) {
      const vacio = document.createElement("p");
      vacio.className = "estado";
      vacio.textContent = sinDatosTexto;
      canvas.replaceWith(vacio);
      return;
    }
    new Chart(canvas, {
      type: "bar",
      data: {
        labels: etiquetas,
        datasets: [{
          data: valores,
          backgroundColor: etiquetas.map((_, i) => PALETA[i % PALETA.length]),
        }],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        aspectRatio: 1.3, // más cuadrado que el default (2): con la pantalla ancha quedaba muy achatado
        plugins: {
          legend: { display: false },
          title: { display: true, text: tituloEje, font: { size: 17 } },
        },
        scales: {
          x: { ticks: { precision: 0, font: { size: 14 } } },
          y: { ticks: { font: { size: 14 } } },
        },
      },
    });
  }

  const usuariosPorRol = leerDatos("datos-usuarios-rol");
  graficoBarras(
    "grafico-usuarios-rol",
    usuariosPorRol.map((f) => f.rol),
    usuariosPorRol.map((f) => f.cantidad),
    "Usuarios distintos logueados",
    "Todavía no hay ingresos registrados.",
  );

  const duracionPorRol = leerDatos("datos-duracion-rol");
  graficoBarras(
    "grafico-duracion-rol",
    duracionPorRol.map((f) => f.rol),
    duracionPorRol.map((f) => f.minutos),
    "Minutos promedio por sesión",
    "Todavía no hay sesiones cerradas para calcular una duración.",
  );

  const cierreSesion = leerDatos("datos-cierre-sesion");
  graficoBarras(
    "grafico-cierre-sesion",
    cierreSesion.map((f) => f.nombre),
    cierreSesion.map((f) => f.cantidad),
    "Cantidad de accesos",
    "Todavía no hay ingresos registrados.",
  );

  const botonVerRegistros = document.getElementById("boton-ver-accesos");
  const bloqueRegistros = document.getElementById("bloque-accesos");
  if (botonVerRegistros && bloqueRegistros) {
    botonVerRegistros.addEventListener("click", () => {
      const mostrando = !bloqueRegistros.hidden;
      bloqueRegistros.hidden = mostrando;
      botonVerRegistros.textContent = mostrando ? "Ver todos los registros" : "Ocultar registros";
    });
  }
});
