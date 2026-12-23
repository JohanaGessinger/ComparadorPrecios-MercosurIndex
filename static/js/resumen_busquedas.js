// Gestión > Búsquedas: 3 gráficos de resumen (los datos ya vienen calculados del
// server, embebidos en <script type="application/json"> vía json_script — no hay API
// que consultar acá) + el botón para mostrar/ocultar la tabla cruda de abajo.
document.addEventListener("DOMContentLoaded", () => {
  const PALETA = ["#0076FC", "#FB1E25", "#07A751", "#FEBD0B", "#003078", "#8CC1FD", "#8FD7B0", "#8B6706", "#0A0A27", "#AF1519"];

  function leerDatos(id) {
    const elemento = document.getElementById(id);
    return elemento ? JSON.parse(elemento.textContent) : [];
  }

  function graficoBarras(idCanvas, etiquetas, valores, etiquetaDataset, sinDatosTexto) {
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
        indexAxis: "y", // horizontal: los nombres de comercio/marca no se pisan entre sí
        responsive: true,
        aspectRatio: 1.3, // más cuadrado que el default (2): con la pantalla ancha quedaba muy achatado
        plugins: {
          legend: { display: false },
          title: { display: true, text: etiquetaDataset, font: { size: 17 } },
        },
        scales: {
          x: { ticks: { precision: 0, font: { size: 14 } } },
          y: { ticks: { font: { size: 14 } } },
        },
      },
    });
  }

  const topComercios = leerDatos("datos-top-comercios");
  graficoBarras(
    "grafico-top-comercios",
    topComercios.map((c) => c.comercio__nombre),
    topComercios.map((c) => c.cantidad),
    "Veces consultado",
    "Todavía no hay búsquedas con comercio elegido.",
  );

  const topMarcas = leerDatos("datos-top-marcas");
  graficoBarras(
    "grafico-top-marcas",
    topMarcas.map((m) => m.marca__nombre),
    topMarcas.map((m) => m.cantidad),
    "Veces consultada",
    "Todavía no hay búsquedas con marca elegida.",
  );

  const usoFiltros = leerDatos("datos-uso-filtros");
  const canvasUso = document.getElementById("grafico-uso-filtros");
  if (canvasUso && usoFiltros.length) {
    new Chart(canvasUso, {
      type: "bar",
      data: {
        labels: usoFiltros.map((f) => f.nombre),
        datasets: [{
          data: usoFiltros.map((f) => f.porcentaje),
          backgroundColor: PALETA,
        }],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        aspectRatio: 1.3,
        plugins: {
          legend: { display: false },
          title: { display: true, text: "% de búsquedas que lo usan", font: { size: 17 } },
        },
        scales: {
          x: { max: 100, ticks: { callback: (valor) => `${valor}%`, font: { size: 14 } } },
          y: { ticks: { font: { size: 14 } } },
        },
      },
    });
  }

  const botonVerRegistros = document.getElementById("boton-ver-busquedas");
  const bloqueRegistros = document.getElementById("bloque-busquedas");
  if (botonVerRegistros && bloqueRegistros) {
    botonVerRegistros.addEventListener("click", () => {
      const mostrando = !bloqueRegistros.hidden;
      bloqueRegistros.hidden = mostrando;
      botonVerRegistros.textContent = mostrando ? "Ver todos los registros" : "Ocultar registros";
    });
  }
});
