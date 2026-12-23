// Landing: dibuja el gráfico de ejemplo con datos reales (ya calculados por el servidor,
// ver dashboard/views.py -> landing). No pide nada más por API, todo viene en el HTML.
document.addEventListener("DOMContentLoaded", () => {
  // Colores sacados directamente del logo (montaña + barritas del carrito), no de la paleta del resto del sitio.
  const PALETA = ["#0076FC", "#FB1E25", "#07A751", "#FEBD0B", "#003078"];

  const canvas = document.getElementById("grafico-demo-producto");
  const nodo = document.getElementById("datos-series-demo");
  if (!canvas || !nodo) return;
  const series = JSON.parse(nodo.textContent);

  const datasets = Object.entries(series).map(([etiqueta, puntos], i) => ({
    label: etiqueta,
    data: puntos,
    tension: 0.3,
    fill: true,
    borderColor: PALETA[i % PALETA.length],
    backgroundColor: `${PALETA[i % PALETA.length]}33`, // tinte translúcido, estilo "área" del logo
  }));

  new Chart(canvas, {
    type: "line",
    data: { datasets },
    options: {
      responsive: true,
      scales: {
        x: { type: "time", time: { unit: "week" }, title: { display: true, text: "Fecha" } },
        y: { title: { display: true, text: "Precio (ARS)" } },
      },
    },
  });
});

// "Cómo funciona": carrusel de los 3 pasos, uno a la vez. Avanza solo cada 4s, y
// cualquier interacción manual (flecha o puntito) reinicia ese reloj para que no
// salte justo después de que alguien lo tocó.
document.addEventListener("DOMContentLoaded", () => {
  const carrusel = document.querySelector("[data-carrusel]");
  if (!carrusel) return;

  const pista = carrusel.querySelector(".landing-carrusel-pista");
  const items = carrusel.querySelectorAll(".landing-carrusel-item");
  const puntos = carrusel.querySelectorAll(".landing-carrusel-punto");
  const botonPrev = carrusel.querySelector(".landing-carrusel-flecha-prev");
  const botonNext = carrusel.querySelector(".landing-carrusel-flecha-next");
  const TOTAL = items.length;
  const AUTOPLAY_MS = 4000;
  let actual = 0;
  let temporizador = null;

  // El círculo con el número es fijo (ver landing.css) — acá solo le cambiamos el texto
  // y el color, nunca su posición. Mismos 3 colores que usaba antes cada paso.
  const numeroCirculo = carrusel.querySelector("[data-paso-numero]");
  const COLORES_NUMERO = ["#FB1E25", "#07A751", "#0076FC"]; // naranja, teal, azul-oscuro

  // La ola de abajo (.landing-ola-carrusel) tiene que mostrar siempre el mismo degradado
  // que el paso activo del carrusel, si no se nota el salto de color en la unión. Tiene su
  // propia pista de 3 paneles (uno por paso, con el color ya fijo) y se desliza con el
  // MISMO transform que la pista de la tarjeta, en el mismo tick — así no es una
  // animación aparte que haya que sincronizar, es literalmente el mismo movimiento.
  const pistaOla = document.querySelector(".landing-ola-carrusel-pista");
  // Ola espejada de ARRIBA del carrusel — misma pista de 3 paneles, mismo movimiento.
  const pistaOlaArriba = document.querySelector(".landing-ola-carrusel-arriba-pista");

  function irA(indice) {
    actual = (indice + TOTAL) % TOTAL; // wraparound: del último pasa al primero y viceversa
    pista.style.transform = `translateX(-${actual * 100}%)`;
    puntos.forEach((punto, i) => punto.classList.toggle("activo", i === actual));
    if (numeroCirculo) {
      numeroCirculo.textContent = actual + 1;
      numeroCirculo.style.color = COLORES_NUMERO[actual];
    }
    // cada panel de la pista de la ola mide 100vw (pantalla completa), igual que cada
    // paso de la tarjeta de arriba — por eso el desplazamiento es en vw directos y no en
    // porcentaje: así recorre la MISMA distancia en píxeles en el mismo tiempo.
    if (pistaOla) pistaOla.style.transform = `translateX(-${actual * 100}vw)`;
    if (pistaOlaArriba) pistaOlaArriba.style.transform = `translateX(-${actual * 100}vw)`;
  }

  function reiniciarAutoplay() {
    clearInterval(temporizador);
    temporizador = setInterval(() => irA(actual + 1), AUTOPLAY_MS);
  }

  botonPrev.addEventListener("click", () => { irA(actual - 1); reiniciarAutoplay(); });
  botonNext.addEventListener("click", () => { irA(actual + 1); reiniciarAutoplay(); });
  puntos.forEach((punto, i) => {
    punto.addEventListener("click", () => { irA(i); reiniciarAutoplay(); });
  });

  irA(0);
  reiniciarAutoplay();
});

// "De dónde salen estos precios": los números (+productos, comercios, países) cuentan desde 0
// hasta su valor real la primera vez que la sección entra en pantalla (una sola vez).
document.addEventListener("DOMContentLoaded", () => {
  const numeros = document.querySelectorAll(".landing-stat-numero");
  const contenedor = document.querySelector(".landing-stats");
  if (!numeros.length || !contenedor) return;

  function animarNumero(el) {
    const hasta = parseInt(el.dataset.hasta, 10) || 0;
    const duracionMs = 1400;
    const inicio = performance.now();

    function paso(ahora) {
      const avance = Math.min((ahora - inicio) / duracionMs, 1);
      const suavizado = 1 - Math.pow(1 - avance, 3); // ease-out cúbico: arranca rápido, frena al final
      el.textContent = Math.round(hasta * suavizado);
      if (avance < 1) requestAnimationFrame(paso);
    }
    requestAnimationFrame(paso);
  }

  if (!("IntersectionObserver" in window)) {
    numeros.forEach((el) => { el.textContent = el.dataset.hasta; });
    return;
  }

  const observer = new IntersectionObserver(
    (entradas, obs) => {
      entradas.forEach((entrada) => {
        if (!entrada.isIntersecting) return;
        numeros.forEach(animarNumero);
        obs.disconnect(); // una sola vez, no repetir al volver a scrollear
      });
    },
    { threshold: 0.4 },
  );

  observer.observe(contenedor);
});

// "Filtrá como quieras": las 4 barras suben una por una (con el escalonado que ya trae
// el CSS vía transition-delay) la primera vez que la sección entra en pantalla, y se
// quedan arriba — no bajan ni se repiten en loop.
document.addEventListener("DOMContentLoaded", () => {
  const barras = document.querySelectorAll(".landing-filtro-barra");
  const contenedorBarras = document.querySelector(".landing-filtros");
  if (!barras.length || !contenedorBarras) return;

  if (!("IntersectionObserver" in window)) {
    barras.forEach((barra) => barra.classList.add("landing-barra-subida"));
    return;
  }

  const observerBarras = new IntersectionObserver(
    (entradas, obs) => {
      entradas.forEach((entrada) => {
        if (!entrada.isIntersecting) return;
        barras.forEach((barra) => barra.classList.add("landing-barra-subida"));
        obs.disconnect();
      });
    },
    { threshold: 0.4 },
  );

  observerBarras.observe(contenedorBarras);
});

// Cinta de marcas: arranca "enrollada" (ver landing.css, clip-path en 0 desde el centro)
// y se desenrolla hacia los dos lados a la vez, una sola vez, la primera vez que entra en
// pantalla. El carrito (GIF) no tiene "src" todavía en el HTML a propósito — recién se lo
// ponemos (y ahí arranca su animación interna desde cero) cuando la cinta termina de
// desenrollarse, nunca antes ni en simultáneo.
document.addEventListener("DOMContentLoaded", () => {
  const cintaRevela = document.querySelector(".landing-logos-revela");
  const seccionConfianza = document.querySelector(".landing-confianza");
  const carrito = document.querySelector(".landing-carrito-deslizante");
  if (!cintaRevela || !seccionConfianza) return;

  function arrancarCarrito() {
    if (!carrito || !carrito.dataset.src) return;
    carrito.src = carrito.dataset.src;
    carrito.classList.add("landing-carrito-visible");
  }

  if (!("IntersectionObserver" in window)) {
    cintaRevela.classList.add("landing-logos-desenrollada");
    arrancarCarrito();
    return;
  }

  // Ojo: el observer va en la SECCIÓN (sin recortar), no en .landing-logos-revela — ese
  // elemento arranca con clip-path en 0 (ver landing.css) y un elemento visualmente
  // recortado a 0 de ancho no siempre dispara su propio IntersectionObserver de forma
  // confiable. Mismo patrón que ya usan las barras de "Filtrá como quieras" (observan el
  // contenedor de la sección, no cada barra).
  const observerCinta = new IntersectionObserver(
    (entradas, obs) => {
      entradas.forEach((entrada) => {
        if (!entrada.isIntersecting) return;
        cintaRevela.classList.add("landing-logos-desenrollada");
        cintaRevela.addEventListener("transitionend", arrancarCarrito, { once: true });
        obs.disconnect();
      });
    },
    { threshold: 0.3 },
  );

  observerCinta.observe(seccionConfianza);
});
