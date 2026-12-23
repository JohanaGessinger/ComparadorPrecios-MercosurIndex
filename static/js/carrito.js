// Dashboard: armar un carrito como cantidades de componentes (ej: "2 kg de Arroz",
// opcionalmente de una marca puntual) y comparar cuánto sale pagarlo entero en cada comercio.
// Solo entran los comercios que tienen TODOS los componentes elegidos (si a un comercio le
// falta uno, no es el mismo carrito, así que no se lo compara).
document.addEventListener("DOMContentLoaded", () => {
  const section = document.getElementById("carrito");
  if (!section) return;

  const MONEDA = "ARS";
  const PALETA = ["#0076FC", "#FB1E25", "#07A751", "#FEBD0B", "#003078", "#8CC1FD", "#8FD7B0", "#8B6706", "#0A0A27"];

  const selectorComponente = document.getElementById("carrito-componente");
  const selectorPresentacion = document.getElementById("carrito-presentacion");
  const marcaTexto = document.getElementById("carrito-marca-texto");
  const marcaId = document.getElementById("carrito-marca-id");
  const sugerenciasMarca = document.getElementById("carrito-marca-sugerencias");
  const botonAgregar = document.getElementById("carrito-agregar");
  const estado = document.getElementById("carrito-estado");
  const bloqueSeleccion = document.getElementById("carrito-seleccion");
  const seleccionLista = document.getElementById("carrito-seleccion-lista");
  const botonLimpiarSeleccion = document.getElementById("carrito-limpiar-seleccion");
  const canvas = document.getElementById("carrito-grafico");
  const graficoVacio = document.getElementById("carrito-grafico-vacio");
  const panelFiltros = section.querySelector(".carrito-panel:not(.carrito-panel-grafico)");
  const panelGrafico = section.querySelector(".carrito-panel-grafico");
  const resumenTexto = document.querySelector("#carrito-resumen .resumen-sencillo-texto");
  const TEXTO_RESUMEN_INICIAL = resumenTexto ? resumenTexto.textContent : "";
  const tituloGrafico = document.getElementById("carrito-titulo-grafico");
  const TITULO_GRAFICO_INICIAL = tituloGrafico ? tituloGrafico.textContent : "";
  // Estética compartida con los gráficos de ofertas (logos, número sobre la barra, líder en
  // verde) — la expone ofertas.js, que se carga antes.
  const estetica = window.GraficosOfertas;

  // Frase de arriba: la invitación inicial, o el resultado cuando hay carrito armado.
  function mostrarResumen(lider, moneda, decimales) {
    if (!resumenTexto) return;
    if (!lider) {
      resumenTexto.textContent = TEXTO_RESUMEN_INICIAL;
      return;
    }
    const comercio = document.createElement("strong");
    comercio.textContent = lider.comercio;
    const total = document.createElement("strong");
    total.textContent = `${formatear(lider.total, decimales)} ${moneda}`;
    resumenTexto.replaceChildren(comercio, " es el más barato para tu carrito: ", total, ".");
  }

  // Mismo truco que en evolucion.js: la igualdad de alto entre las dos tarjetas la
  // pone JS a mano (copiando el alto ya resuelto de la de filtros), no CSS
  // align-items:stretch — con Chart.js adentro eso arma un loop de resize.
  function igualarAltoGrafico() {
    if (!panelFiltros || !panelGrafico) return;
    // Piso de 460px (igual que "Ofertas por comercio"): con los logos abajo y el número
    // arriba de cada barra, copiando solo el alto del panel de filtros quedaba aplastado.
    panelGrafico.style.height = `${Math.max(panelFiltros.offsetHeight, 460)}px`;
    if (grafico) grafico.resize();
  }

  const carrito = new Map(); // "componenteId::marcaId" -> {componenteId, cantidad, marcaId, etiqueta}
  let grafico = null;
  let temporizadorMarca = null;
  let numeroPedidoTotal = 0;

  const formatear = (numero, decimales) =>
    numero.toLocaleString("es-AR", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });

  function limpiarPresentaciones(mensaje) {
    selectorPresentacion.replaceChildren(new Option(mensaje, ""));
    selectorPresentacion.disabled = true;
  }

  function cargarPresentaciones(componenteId) {
    limpiarPresentaciones("Buscando presentaciones…");
    fetch(`${section.dataset.urlPresentaciones}?componente=${componenteId}`)
      .then((r) => r.json())
      .then(({ presentaciones }) => {
        if (presentaciones.length === 0) {
          limpiarPresentaciones("Sin presentaciones cargadas");
          return;
        }
        selectorPresentacion.replaceChildren(new Option("Presentación", ""));
        for (const presentacion of presentaciones) {
          selectorPresentacion.append(new Option(presentacion.etiqueta, presentacion.cantidad_base));
        }
        selectorPresentacion.disabled = false;
        igualarAltoGrafico();
      })
      .catch(() => limpiarPresentaciones("No se pudo cargar"));
  }

  function limpiarGrafico() {
    if (grafico) {
      if (estetica) estetica.quitar(grafico);
      grafico.destroy();
      grafico = null;
    }
    mostrarResumen(null);
    if (tituloGrafico) tituloGrafico.textContent = TITULO_GRAFICO_INICIAL;
    canvas.hidden = true;
    graficoVacio.hidden = false;
    igualarAltoGrafico();
  }

  function actualizarSeleccionUI() {
    bloqueSeleccion.hidden = carrito.size === 0;

    seleccionLista.replaceChildren();
    for (const [clave, item] of carrito) {
      const li = document.createElement("li");
      li.className = "chip-seleccion";
      li.append(document.createTextNode(item.etiqueta));
      const quitar = document.createElement("button");
      quitar.type = "button";
      quitar.setAttribute("aria-label", `Quitar ${item.etiqueta}`);
      quitar.textContent = "×";
      quitar.addEventListener("click", () => {
        carrito.delete(clave);
        actualizarSeleccionUI();
        actualizarTotales();
      });
      li.append(quitar);
      seleccionLista.append(li);
    }
  }

  function actualizarTotales() {
    if (carrito.size === 0) {
      limpiarGrafico();
      return;
    }
    const pedido = ++numeroPedidoTotal;
    const consulta = new URLSearchParams({
      moneda: MONEDA,
      items: [...carrito.values()].map((i) => `${i.componenteId}:${i.cantidad}:${i.marcaId || ""}`).join(","),
    });
    fetch(`${section.dataset.urlTotal}?${consulta}`)
      .then((r) => r.json())
      .then((datos) => {
        if (pedido !== numeroPedidoTotal) return; // ignora respuestas viejas
        if (grafico) {
          if (estetica) estetica.quitar(grafico);
          grafico.destroy();
          grafico = null;
        }
        if (datos.comercios.length === 0) {
          canvas.hidden = true;
          graficoVacio.hidden = false;
          mostrarResumen(null);
          igualarAltoGrafico();
          estado.textContent = "Ningún comercio tiene cargados todos los componentes elegidos. Probá con menos ítems.";
          return;
        }
        estado.textContent = "";
        canvas.hidden = false;
        graficoVacio.hidden = true;
        const decimales = datos.moneda === "USD" ? 3 : 2;
        // La API ordena de menor a mayor total: el primero es el más barato (el "líder").
        mostrarResumen(datos.comercios[0], datos.moneda, decimales);
        if (tituloGrafico) {
          tituloGrafico.textContent = `Total del carrito (${datos.cantidad_items} componentes) — comparando ` +
            `${datos.comercios.length} comercio${datos.comercios.length === 1 ? "" : "s"} que los tienen todos`;
        }
        grafico = new Chart(canvas, {
          type: "bar",
          data: {
            labels: datos.comercios.map((c) => `${c.comercio} (${c.pais})`),
            datasets: [{
              label: `Total del carrito (${datos.moneda})`,
              data: datos.comercios.map((c) => c.total),
              backgroundColor: estetica
                ? datos.comercios.map((_, i) => (i === 0 ? estetica.COLOR_LIDER : estetica.COLOR_RESTO))
                : datos.comercios.map((_, i) => PALETA[i % PALETA.length]),
              barPercentage: 0.55,
              categoryPercentage: 0.9,
              borderRadius: 8,
            }],
          },
          // Logo de cada súper debajo de su barra y el total escrito arriba, igual que
          // en los gráficos de ofertas.
          plugins: estetica
            ? [
              estetica.pluginLogosEjeX(datos.comercios, section.dataset.urlLogos),
              estetica.pluginValoresSobreBarras(datos.comercios, (c) => formatear(c.total, decimales)),
            ]
            : [],
          options: {
            responsive: true,
            // mismo motivo que en evolucion.js: sin esto, Chart.js le impone su propia
            // relación de aspecto al canvas sin importar el contenedor flex.
            maintainAspectRatio: false,
            layout: { padding: { top: 24 } },
            plugins: {
              legend: { display: false },
              title: { display: false }, // va en el h3 de la tarjeta (ver tituloGrafico)
              tooltip: {
                titleFont: { size: 15 },
                bodyFont: { size: 20, weight: "bold" },
                padding: 10,
              },
            },
            scales: {
              x: estetica
                ? { ticks: { display: false }, afterFit: (escala) => { escala.height = 68; } }
                : { ticks: { font: { size: 13 } } },
              y: {
                title: { display: true, text: `Total (${datos.moneda})`, font: { size: 14 } },
                ticks: { callback: (valor) => formatear(valor, decimales), font: { size: 13 } },
              },
            },
          },
        });
        if (estetica) estetica.registrar(grafico);
        igualarAltoGrafico();
      })
      .catch(() => {
        if (pedido === numeroPedidoTotal) estado.textContent = "No se pudo calcular el total. Probá de nuevo.";
      });
  }

  selectorComponente.addEventListener("change", () => {
    if (selectorComponente.value) cargarPresentaciones(selectorComponente.value);
    else limpiarPresentaciones("Presentación");
  });

  botonAgregar.addEventListener("click", () => {
    const componenteId = selectorComponente.value;
    const cantidadBase = parseFloat(selectorPresentacion.value);
    if (!componenteId || !selectorPresentacion.value) {
      estado.textContent = "Elegí un componente y una presentación antes de agregarlo.";
      return;
    }
    const nombreComponente = selectorComponente.selectedOptions[0].textContent;
    const textoPresentacion = selectorPresentacion.selectedOptions[0].textContent;
    const marca = marcaId.value || null;
    const nombreMarca = marcaTexto.value.trim();

    const clave = `${componenteId}::${marca || ""}`;
    const etiqueta = `${textoPresentacion} de ${nombreComponente}${marca ? ` (${nombreMarca})` : ""}`;
    carrito.set(clave, { componenteId, cantidad: cantidadBase, marcaId: marca, etiqueta });

    estado.textContent = "";
    actualizarSeleccionUI();
    actualizarTotales();

    // Deja el formulario listo para agregar otro ítem.
    selectorComponente.value = "";
    limpiarPresentaciones("Presentación");
    marcaTexto.value = "";
    marcaId.value = "";
  });

  botonLimpiarSeleccion.addEventListener("click", () => {
    carrito.clear();
    actualizarSeleccionUI();
    limpiarGrafico();
    estado.textContent = "Agregá componentes al carrito para comparar.";
  });

  // Autocompletado de marca (igual que en el resto del comparador: hay miles, se busca a medida que se escribe).
  marcaTexto.addEventListener("input", () => {
    marcaId.value = "";
    clearTimeout(temporizadorMarca);
    const texto = marcaTexto.value.trim();
    if (texto.length < 2) {
      sugerenciasMarca.hidden = true;
      return;
    }
    temporizadorMarca = setTimeout(() => {
      fetch(`${section.dataset.urlMarcas}?q=${encodeURIComponent(texto)}`)
        .then((r) => r.json())
        .then(({ marcas }) => {
          sugerenciasMarca.replaceChildren();
          for (const marca of marcas) {
            const li = document.createElement("li");
            const boton = document.createElement("button");
            boton.type = "button";
            boton.textContent = marca.nombre;
            boton.addEventListener("click", () => {
              marcaId.value = marca.id;
              marcaTexto.value = marca.nombre;
              sugerenciasMarca.hidden = true;
            });
            li.append(boton);
            sugerenciasMarca.append(li);
          }
          sugerenciasMarca.hidden = marcas.length === 0;
        });
    }, 250);
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest("#carrito .campo-marca")) sugerenciasMarca.hidden = true;
  });

  limpiarPresentaciones("Presentación");
  actualizarSeleccionUI();

  igualarAltoGrafico();
  let temporizadorResize = null;
  window.addEventListener("resize", () => {
    clearTimeout(temporizadorResize);
    temporizadorResize = setTimeout(igualarAltoGrafico, 150);
  });
});
