// Pide el historial de precios de un producto y dibuja un gráfico de líneas
// (una serie por comercio) usando Chart.js.
document.addEventListener("DOMContentLoaded", () => {
  const canvas = document.getElementById("grafico-precios");
  if (!canvas) return;

  fetch(canvas.dataset.url)
    .then((respuesta) => respuesta.json())
    .then((datos) => dibujarGrafico(canvas, datos))
    .catch((error) => console.error("No se pudo cargar el historial de precios:", error));
});

const PALETA = ["#0076FC", "#FB1E25", "#07A751", "#FEBD0B", "#003078", "#8CC1FD", "#8FD7B0", "#8B6706", "#0A0A27"];
const COLOR_OFERTA = "#17A34A"; // verde, para marcar puntos en oferta sin importar el color de la serie

function dibujarGrafico(canvas, datos) {
  const datasets = Object.entries(datos.series).map(([comercio, puntos], i) => ({
    label: comercio,
    // enOferta viaja colgado de cada punto para poder marcarlo en el tooltip y
    // pintar el punto de otro color en el gráfico.
    data: puntos.map((p) => ({ x: p.fecha, y: p.precio, enOferta: p.en_oferta })),
    tension: 0.2,
    borderColor: PALETA[i % PALETA.length],
    backgroundColor: PALETA[i % PALETA.length],
    pointBackgroundColor: puntos.map((p) => (p.en_oferta ? COLOR_OFERTA : PALETA[i % PALETA.length])),
    pointBorderColor: puntos.map((p) => (p.en_oferta ? COLOR_OFERTA : PALETA[i % PALETA.length])),
  }));

  new Chart(canvas, {
    type: "line",
    data: { datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false, // si no, Chart.js fuerza ancho:alto 2:1 y el gráfico queda bajo/chico — con esto usa el alto fijo de .grafico-producto-wrap (ver styles.css)
      scales: {
        x: { type: "time", time: { unit: "day" }, title: { display: true, text: "Fecha" } },
        // "grace" agrega aire arriba/abajo del rango real de precios — sin esto, Chart.js
        // ajusta el eje Y justo al mínimo/máximo de los datos y cualquier variación chica
        // de precio se ve como un pico exagerado (más todavía con el gráfico alto).
        y: { title: { display: true, text: "Precio" }, grace: "20%" },
      },
      plugins: {
        title: { display: true, text: `Evolución de precio: ${datos.producto}`, font: { size: 20 } },
        tooltip: {
          titleFont: { size: 15 },
          bodyFont: { size: 15 },
          callbacks: {
            // Agrega "(Oferta)" al tooltip del punto cuando ese precio puntual fue
            // relevado como oferta.
            label: (contexto) => {
              const base = `${contexto.dataset.label}: ${contexto.formattedValue}`;
              return contexto.raw && contexto.raw.enOferta ? `${base} (Oferta)` : base;
            },
          },
        },
      },
    },
  });
}
