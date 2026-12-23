// Carrusel del Dashboard: las 4 secciones quedan apiladas (ver styles.css,
// .dashboard-carousel) y acá se decide cuál está "activa" — con flechas, el contador,
// los botones del menú de arriba (data-slide), el teclado y el swipe vertical (touch).
(function () {
  const carousel = document.getElementById("dashboard-carousel");
  if (!carousel) return;

  const diapositivas = Array.from(carousel.querySelectorAll("section[id]"));
  // Tarjetas grandes (vista de inicio) + botones del menú chiquito del banner (vista con
  // una sección abierta) — los dos llevan data-slide.
  const menuBotones = Array.from(document.querySelectorAll(".dashboard-menu-item[data-slide], .dashboard-mini-item[data-slide]"));
  const titulo = document.getElementById("dashboard-titulo");
  const menuMini = document.getElementById("dashboard-menu-mini");
  const franjaTarjetas = document.getElementById("dashboard-franja-menu");
  const botonVolver = document.getElementById("dashboard-volver");
  const botonPrev = document.getElementById("carousel-prev");
  const botonNext = document.getElementById("carousel-next");
  const contador = document.getElementById("carousel-contador");

  // Mismos colores que ya usa cada sección en styles.css (#id .dashboard-tarjeta) — en
  // el mismo orden que las diapositivas. Se setean en :root (no en cada elemento por
  // separado) así la ola de entrada, la franja del menú y la ola de salida quedan
  // sincronizadas entre sí solo con --color-slide-actual (ver styles.css).
  const COLORES = ["#C2D2E7", "#D0E0D8", "#EFC7C1", "#C2D2E7"]; // comercio, % descuento, día, evolución
  const COLOR_INICIO = "#D8E3F1";
  const raiz = document.documentElement;

  let indiceActual = 0;
  // El Dashboard arranca mostrando solo las tarjetas del menú: el carrusel (con los
  // gráficos) recién se abre cuando el usuario toca una tarjeta.
  let abierto = false;

  function mostrarSlide(indice) {
    const total = diapositivas.length;
    indiceActual = ((indice % total) + total) % total; // loop en los dos sentidos

    diapositivas.forEach((seccion, i) => {
      seccion.classList.toggle("activo", i === indiceActual);
    });

    // Mientras el carrusel está cerrado (solo tarjetas) ninguna tarjeta queda marcada.
    menuBotones.forEach((boton) => {
      boton.classList.toggle("activo", abierto && Number(boton.dataset.slide) === indiceActual);
    });

    if (contador) {
      contador.textContent = `${indiceActual + 1} / ${diapositivas.length}`;
    }

    // En la vista de inicio (solo tarjetas) el fondo va más clarito que el de cualquier
    // sección, así las tarjetas resaltan; al abrir una sección toma el color de esa.
    raiz.style.setProperty("--color-slide-actual", abierto ? COLORES[indiceActual] : COLOR_INICIO);

    // La diapositiva activa arranca siempre desde arriba (si quedó scrolleada de una
    // visita anterior) y, si tiene gráficos Chart.js, se les pide recalcular tamaño:
    // estaban con visibility:hidden (no display:none, ver comentario en styles.css) así
    // que ya tenían ancho/alto reales, pero un resize() de más no hace daño y cubre el
    // caso límite de que el navegador haya redondeado distinto con el cambio de opacidad.
    const seccionActiva = diapositivas[indiceActual];
    seccionActiva.scrollTop = 0;
    if (window.Chart && typeof Chart.getChart === "function") {
      requestAnimationFrame(() => {
        seccionActiva.querySelectorAll("canvas").forEach((canvas) => {
          const chart = Chart.getChart(canvas);
          if (chart) chart.resize();
        });
      });
    }
  }

  function irASiguiente() {
    mostrarSlide(indiceActual + 1);
  }

  function irAAnterior() {
    mostrarSlide(indiceActual - 1);
  }

  if (botonNext) botonNext.addEventListener("click", irASiguiente);
  if (botonPrev) botonPrev.addEventListener("click", irAAnterior);

  // Dos vistas: inicio (título "Dashboard" + tarjetas grandes, sin gráficos) y sección
  // abierta (menú chiquito en el banner en lugar del título, y el carrusel abajo).
  function cambiarVista(abrir) {
    abierto = abrir;
    carousel.hidden = !abrir;
    if (franjaTarjetas) franjaTarjetas.hidden = abrir;
    if (titulo) titulo.hidden = abrir;
    if (menuMini) menuMini.hidden = !abrir;
    window.scrollTo({ top: 0 });
    if (abrir) {
      fijarAltoCarousel();
      // Los gráficos se armaron con el carrusel oculto (sin tamaño): un "resize"
      // hace que cada sección recalcule altos y Chart.js se redibuje bien.
      window.dispatchEvent(new Event("resize"));
    }
  }

  menuBotones.forEach((boton) => {
    boton.addEventListener("click", () => {
      if (!abierto) cambiarVista(true);
      mostrarSlide(Number(boton.dataset.slide));
    });
  });

  if (botonVolver) {
    botonVolver.addEventListener("click", () => {
      cambiarVista(false);
      mostrarSlide(indiceActual); // saca la marca de "activo" de los botones
    });
  }

  // Flechas del teclado — pero no si el foco está en un campo de formulario (select,
  // input, textarea), para no pelearse con la navegación normal de los filtros.
  document.addEventListener("keydown", (evento) => {
    const activo = document.activeElement;
    const enCampo = activo && ["INPUT", "SELECT", "TEXTAREA"].includes(activo.tagName);
    if (enCampo || !abierto) return;

    if (evento.key === "ArrowDown" || evento.key === "ArrowRight") {
      evento.preventDefault();
      irASiguiente();
    } else if (evento.key === "ArrowUp" || evento.key === "ArrowLeft") {
      evento.preventDefault();
      irAAnterior();
    }
  });

  // Swipe vertical (touch) sobre el carrusel — umbral de 50px para no confundir un
  // scroll corto adentro de la diapositiva (ej. la lista de filtros) con un cambio de
  // sección.
  let touchInicioY = null;
  carousel.addEventListener(
    "touchstart",
    (evento) => {
      touchInicioY = evento.touches[0].clientY;
    },
    { passive: true },
  );
  carousel.addEventListener(
    "touchend",
    (evento) => {
      if (touchInicioY === null) return;
      const delta = touchInicioY - evento.changedTouches[0].clientY;
      if (Math.abs(delta) > 50) {
        if (delta > 0) irASiguiente();
        else irAAnterior();
      }
      touchInicioY = null;
    },
    { passive: true },
  );

  // Alto del carrusel = lo que queda de pantalla debajo de banner+menú (hasta el final
  // de la ventana), con un piso de 420px para que no quede aplastado en una ventana muy
  // baja (ej. notebook con la barra de herramientas del navegador ocupando espacio).
  // Con una sección abierta las tarjetas grandes se ocultan, así que el carrusel queda
  // justo debajo del banner: ocupa lo que sobra de pantalla desde ahí.
  function fijarAltoCarousel() {
    if (!abierto) return;
    const top = carousel.getBoundingClientRect().top + window.scrollY;
    const disponible = window.innerHeight - top - 16;
    carousel.style.setProperty("--alto-carousel", `${Math.max(disponible, 420)}px`);
  }

  let temporizadorResize = null;
  window.addEventListener("resize", () => {
    clearTimeout(temporizadorResize);
    temporizadorResize = setTimeout(fijarAltoCarousel, 150);
  });

  fijarAltoCarousel();
  mostrarSlide(0);
})();
