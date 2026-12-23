// Dashboard: comparar la evolución de precio de hasta 5 productos en un mismo gráfico.
// Se puede elegir productos de cualquier comercio (cada selección es un par producto+comercio,
// porque el mismo producto puede tener precios distintos en cada comercio); el servidor
// convierte todo a la moneda elegida para poder comparar.
document.addEventListener("DOMContentLoaded", () => {
  const section = document.getElementById("evolucion");
  if (!section) return;

  const LIMITE = 5;
  const PALETA = ["#0076FC", "#FB1E25", "#07A751", "#FEBD0B", "#003078", "#8CC1FD", "#8FD7B0", "#8B6706", "#0A0A27"];
  const COLOR_OFERTA = "#17A34A"; // verde, para marcar puntos en oferta sin importar el color de la serie
  const form = document.getElementById("evo-filtros");
  const selectorMoneda = document.getElementById("evo-moneda");
  const estado = document.getElementById("evo-estado");
  const tarjetasWrap = document.getElementById("evo-tarjetas-wrap");
  const contenedorTarjetas = document.getElementById("evo-tarjetas");
  const flechaPrev = document.getElementById("evo-flecha-prev");
  const flechaNext = document.getElementById("evo-flecha-next");
  // Leyenda propia debajo del gráfico (color + nombre) y el botón "Eliminar producto".
  const bloqueSeleccion = document.getElementById("evo-seleccion");
  const seleccionLista = document.getElementById("evo-seleccion-lista");
  const botonEliminar = document.getElementById("evo-eliminar-producto");
  let productoMarcado = null; // clave del producto tocado (línea o nombre), para eliminarlo
  const canvas = document.getElementById("evo-grafico");
  const graficoVacio = document.getElementById("evo-grafico-vacio");
  const panelFiltros = document.querySelector(".evo-panel:not(.evo-panel-grafico):not(.evo-panel-productos)");
  const panelGrafico = document.querySelector(".evo-panel-grafico");
  const panelProductos = document.querySelector(".evo-panel-productos");

  const tarjetaEvolucion = document.querySelector("#evolucion .evo-contenedor");
  const tituloEvolucion = document.querySelector("#evolucion .evo-titulo");

  // Alto del gráfico (y la columna de productos): NO copiado de filtros (desde que
  // filtros pasó a 2 columnas quedó bastante más bajo que antes, y el gráfico copiaba
  // ese alto chico — se veía aplastado) — ahora se usa el alto que sobra de verdad en la
  // tarjeta (su alto total, fijo, menos el título), con el alto de filtros solo como
  // piso mínimo por si esa cuenta da algo raro. A mano (no con CSS align-items:stretch):
  // con Chart.js adentro, estirar por contenido arma un loop de resize (el canvas crece
  // -> el grid ve una tarjeta más alta -> estira la otra -> Chart.js la redimensiona de
  // nuevo -> crece más...) y terminaba gigante.
  function igualarAltoGrafico() {
    if (!panelFiltros || !panelGrafico) return;
    let disponible = panelFiltros.offsetHeight;
    if (tarjetaEvolucion && tituloEvolucion) {
      const estilo = getComputedStyle(tarjetaEvolucion);
      const paddingVertical = parseFloat(estilo.paddingTop) + parseFloat(estilo.paddingBottom);
      // Lo que ocupa arriba: la píldora "Ver resumen" o, si está abierto, el resumen en su
      // lugar (con su margen de abajo).
      const cajaResumen = document.getElementById("evo-resumen");
      const arriba = cajaResumen && !cajaResumen.hidden
        ? cajaResumen.offsetHeight + parseFloat(getComputedStyle(cajaResumen).marginBottom || 0)
        : tituloEvolucion.offsetHeight;
      const libre = tarjetaEvolucion.clientHeight - paddingVertical - arriba - 45;
      disponible = Math.max(disponible, libre);
    }
    panelGrafico.style.height = `${disponible}px`;
    // Productos va DEBAJO de los filtros (misma columna, ver .evo-paneles en styles.css):
    // ocupa lo que queda de ese alto después de los filtros y el espacio entre los dos.
    if (panelProductos) {
      const paneles = panelProductos.parentElement;
      const espacio = parseFloat(getComputedStyle(paneles).rowGap) || 0;
      const enColumna = getComputedStyle(paneles).gridTemplateColumns.split(" ").length === 1;
      const altoProductos = enColumna ? disponible : disponible - panelFiltros.offsetHeight - espacio;
      panelProductos.style.height = `${Math.max(altoProductos, 220)}px`;
    }
    if (grafico) grafico.resize();
  }

  const seleccionados = new Map(); // "slug::comercioId" -> etiqueta, en orden de selección (color de cada línea)
  let grafico = null;
  let temporizador = null;
  let numeroPedidoBusqueda = 0;
  let numeroPedidoGrafico = 0;

  const clave = (slug, comercioId) => `${slug}::${comercioId}`;

  function el(etiqueta, texto, clase) {
    const nodo = document.createElement(etiqueta);
    if (texto !== undefined && texto !== null) nodo.textContent = texto;
    if (clase) nodo.className = clase;
    return nodo;
  }

  const ICONO_PRODUCTO =
    `<svg viewBox="0 0 24 24" width="32" height="32" fill="none" stroke="currentColor" stroke-width="1.4" ` +
    `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7l9-4 9 4v10l-9 4-9-4z"/>` +
    `<path d="M3 7l9 4 9-4M12 11v10"/></svg>`;

  const formatear = (numero, decimales) =>
    numero.toLocaleString("es-AR", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });

  // Marca las tarjetas elegidas (borde verde) y apaga las demás si ya se llegó al tope de 5.
  function marcarTarjetas() {
    contenedorTarjetas.querySelectorAll(".tarjeta[data-clave]").forEach((tarjeta) => {
      const elegida = seleccionados.has(tarjeta.dataset.clave);
      tarjeta.classList.toggle("evo-elegida", elegida);
      tarjeta.setAttribute("aria-pressed", elegida ? "true" : "false");
      tarjeta.classList.toggle("evo-bloqueada", !elegida && seleccionados.size >= LIMITE);
    });
  }

  // La tarjeta entera es el botón: tocarla suma el producto al gráfico (o lo saca si ya
  // estaba). Solo muestra foto, nombre, precio y comercio.
  function crearTarjeta(item, decimales, moneda) {
    const claveItem = clave(item.slug, item.comercio_id);
    const tarjeta = el("article", null, item.disponible ? "tarjeta evo-tarjeta" : "tarjeta evo-tarjeta sin-stock");
    tarjeta.dataset.clave = claveItem;
    tarjeta.dataset.nombre = `${item.producto} (${item.comercio})`;
    tarjeta.tabIndex = 0;
    tarjeta.setAttribute("role", "button");
    tarjeta.title = "Tocá para verlo en el gráfico";

    // Foto chiquita del producto (enlazada al sitio del comercio, como en el comparador);
    // si no hay o el sitio la bloquea, queda el ícono genérico.
    const foto = el("div", null, "evo-tarjeta-foto");
    if (item.imagen_url) {
      const img = document.createElement("img");
      img.src = item.imagen_url;
      img.alt = item.producto;
      img.loading = "lazy";
      img.referrerPolicy = "no-referrer";
      img.onerror = () => {
        img.remove();
        foto.innerHTML = ICONO_PRODUCTO;
      };
      foto.append(img);
    } else {
      foto.innerHTML = ICONO_PRODUCTO; // constante fija, no lleva datos del sitio
    }
    tarjeta.append(foto);

    const cuerpo = el("div", null, "tarjeta-cuerpo");
    cuerpo.append(el("h3", item.producto, "tarjeta-titulo"));

    const bloquePrecio = el("div", null, "tarjeta-bloque-precio");
    const precio = el("div", null, "tarjeta-precio");
    precio.append(el("strong", `${formatear(item.precio_convertido, decimales)} ${moneda}`));
    bloquePrecio.append(precio);
    cuerpo.append(bloquePrecio);
    cuerpo.append(el("div", `${item.comercio} (${item.pais})`, "tarjeta-comercio"));

    tarjeta.append(cuerpo);
    tarjeta.classList.toggle("evo-elegida", seleccionados.has(claveItem));
    tarjeta.setAttribute("aria-pressed", seleccionados.has(claveItem) ? "true" : "false");
    tarjeta.classList.toggle("evo-bloqueada", !seleccionados.has(claveItem) && seleccionados.size >= LIMITE);
    return tarjeta;
  }

  function quitarSeleccion(claveItem) {
    seleccionados.delete(claveItem);
    actualizarSeleccionUI(); // también desmarca su tarjeta, si está visible
    actualizarGrafico();
  }

  // Leyenda de abajo del gráfico: un renglón por producto elegido, con su color fijo y su
  // nombre. Tocarlo lo marca (igual que tocar su línea) y habilita "Eliminar producto".
  function actualizarSeleccionUI() {
    asignarColores();
    if (productoMarcado && !seleccionados.has(productoMarcado)) productoMarcado = null;
    bloqueSeleccion.hidden = seleccionados.size === 0;

    seleccionLista.replaceChildren();
    for (const [claveItem, etiqueta] of seleccionados) {
      const li = document.createElement("li");
      const boton = el("button", null, "evo-leyenda-item");
      boton.type = "button";
      boton.title = etiqueta;
      boton.setAttribute("aria-pressed", claveItem === productoMarcado ? "true" : "false");
      const muestra = el("span", null, "evo-leyenda-color");
      muestra.style.background = coloresAsignados.get(claveItem);
      boton.append(muestra, el("span", etiqueta, "evo-leyenda-nombre"));
      boton.addEventListener("click", () => marcarProducto(claveItem));
      li.append(boton);
      seleccionLista.append(li);
    }
    botonEliminar.disabled = !productoMarcado;

    marcarTarjetas();
    resaltarLinea();
  }

  // Marca (o desmarca, si ya lo estaba) un producto: se resalta su línea y se habilita
  // "Eliminar producto".
  function marcarProducto(claveItem) {
    productoMarcado = productoMarcado === claveItem ? null : claveItem;
    actualizarSeleccionUI();
  }

  // Con un producto marcado, su línea va más gruesa y las demás se atenúan.
  function resaltarLinea() {
    if (!grafico || !grafico.data || typeof grafico.update !== "function") return;
    for (const serie of grafico.data.datasets) {
      const atenuada = productoMarcado && serie.clave !== productoMarcado;
      const color = serie.colorBase + (atenuada ? "40" : ""); // "40" = ~25% de opacidad
      serie.borderColor = color;
      serie.backgroundColor = color;
      serie.borderWidth = serie.clave === productoMarcado ? 5 : 2;
      serie.pointBackgroundColor = serie.ofertas.map((o) => (o ? COLOR_OFERTA : color));
      serie.pointBorderColor = serie.ofertas.map((o) => (o ? COLOR_OFERTA : color));
    }
    grafico.update();
  }

  function limpiarGrafico() {
    if (grafico) {
      grafico.destroy();
      grafico = null;
    }
    ultimasSeries = null;
    mostrarResumen(false);
    canvas.hidden = true;
    graficoVacio.hidden = false; // vuelve el estado vacío — la tarjeta del gráfico nunca desaparece del todo
  }

  // Color FIJO por producto elegido: se asigna al elegirlo (el primero de la paleta que no
  // esté en uso) y lo conserva hasta que se lo saca. Antes salía de la posición de la
  // serie en la respuesta, y al agregar o sacar otro producto los colores se corrían.
  const coloresAsignados = new Map(); // clave -> color

  function asignarColores() {
    for (const claveItem of coloresAsignados.keys()) {
      if (!seleccionados.has(claveItem)) coloresAsignados.delete(claveItem);
    }
    for (const claveItem of seleccionados.keys()) {
      if (coloresAsignados.has(claveItem)) continue;
      const enUso = new Set(coloresAsignados.values());
      const libre = PALETA.find((color) => !enUso.has(color)) || PALETA[coloresAsignados.size % PALETA.length];
      coloresAsignados.set(claveItem, libre);
    }
  }

  // El servidor nombra cada serie "Producto (Comercio)", igual que el nombre que se guarda
  // al elegir la tarjeta — con eso se encuentra de qué producto es y qué color le toca.
  function colorDeSerie(etiqueta, indice) {
    for (const [claveItem, nombre] of seleccionados) {
      if (nombre === etiqueta) return coloresAsignados.get(claveItem);
    }
    return PALETA[indice % PALETA.length];
  }

  function claveDeSerie(etiqueta) {
    for (const [claveItem, nombre] of seleccionados) {
      if (nombre === etiqueta) return claveItem;
    }
    return null;
  }

  // ---- Días: un punto por día (no por fecha y hora) ----
  const dosDigitos = (n) => String(n).padStart(2, "0");

  // Precios de un producto agrupados por día (fecha local "AAAA-MM-DD"); si ese día hubo
  // más de un relevamiento queda el último (los puntos vienen ordenados por fecha).
  function porDia(puntos) {
    const mapa = new Map();
    for (const p of puntos) {
      const f = new Date(p.fecha);
      const dia = `${f.getFullYear()}-${dosDigitos(f.getMonth() + 1)}-${dosDigitos(f.getDate())}`;
      mapa.set(dia, { precio: p.precio, en_oferta: p.en_oferta });
    }
    return mapa;
  }

  // "2026-10-23" -> "23/10" (etiqueta del eje X)
  const etiquetaDia = (dia) => `${dia.slice(8, 10)}/${dia.slice(5, 7)}`;

  // ---- "Resumen": cómo varió cada producto, contado en días ----
  // Con los mismos datos del gráfico (un precio por día, ya en la moneda elegida) se
  // cuenta cuántos días estuvo a cada precio:
  //   - un solo precio todos los días -> constante
  //   - la mayoría de los días (70%+) al mismo precio -> estable (y qué pasó los otros)
  //   - todos los cambios para el mismo lado -> subió / bajó
  //   - si no -> fluctúa (varios precios que van y vienen)
  // y si hubo días en oferta se aclara, porque puede explicar las bajas.
  const resumen = document.getElementById("evo-resumen");
  const resumenLista = document.getElementById("evo-resumen-lista");
  const botonResumen = document.getElementById("evo-boton-resumen");
  let ultimasSeries = null; // {etiqueta: [{dia, precio, en_oferta}]}
  let ultimaMoneda = "ARS";
  const PROPORCION_ESTABLE = 0.7;

  function describirVariacion(dias, plata) {
    const n = dias.length;
    const precios = dias.map((d) => d.precio);
    const conteo = new Map();
    for (const precio of precios) conteo.set(precio, (conteo.get(precio) || 0) + 1);
    const diasOferta = dias.filter((d) => d.en_oferta).length;
    const notaOferta = diasOferta
      ? ` Estuvo en oferta ${diasOferta} de ${n} día${n === 1 ? "" : "s"}, eso puede explicar las bajas.`
      : "";

    if (n < 2) return `solo tiene ${n} día relevado (${plata(precios[0])}), todavía no se puede ver cómo varía.`;
    if (conteo.size === 1) return `se mantuvo constante: ${plata(precios[0])} los ${n} días.${notaOferta}`;

    const [precioHabitual, diasHabitual] = [...conteo.entries()].sort((a, b) => b[1] - a[1])[0];
    if (diasHabitual / n >= PROPORCION_ESTABLE) {
      const otros = precios.filter((p) => p !== precioHabitual);
      const lado = otros.every((p) => p < precioHabitual) ? "más bajo"
        : otros.every((p) => p > precioHabitual) ? "más alto" : "distinto";
      return `se mantiene estable: ${diasHabitual} de ${n} días a ${plata(precioHabitual)}; ` +
        `los otros ${n - diasHabitual} estuvo ${lado}.${notaOferta}`;
    }

    // Solo los cambios (día a día, ignorando los días que repiten el precio anterior).
    const cambios = precios.slice(1).map((p, i) => p - precios[i]).filter((d) => d !== 0);
    if (cambios.every((d) => d > 0)) {
      return `subió: de ${plata(precios[0])} a ${plata(precios[n - 1])}, sin bajar nunca en el medio.${notaOferta}`;
    }
    if (cambios.every((d) => d < 0)) {
      return `bajó: de ${plata(precios[0])} a ${plata(precios[n - 1])}, sin subir nunca en el medio.${notaOferta}`;
    }
    return `fluctúa: tuvo ${conteo.size} precios distintos en ${n} días, entre ` +
      `${plata(Math.min(...precios))} y ${plata(Math.max(...precios))}.${notaOferta}`;
  }

  function dibujarResumen() {
    resumenLista.replaceChildren();
    // El botón "Ver resumen" está siempre a la vista (es la píldora de arriba): sin
    // productos elegidos, el resumen explica qué hacer.
    if (!ultimasSeries || !Object.keys(ultimasSeries).length) {
      resumenLista.append(el("li", "Tocá productos de la lista para ver acá cómo varió el precio de cada uno."));
      return;
    }
    const decimales = ultimaMoneda === "USD" ? 3 : 2;
    const plata = (n) => `${formatear(n, decimales)} ${ultimaMoneda}`;
    for (const [etiqueta, dias] of Object.entries(ultimasSeries)) {
      if (!dias.length) continue;
      const li = document.createElement("li");
      li.append(el("strong", etiqueta), ` ${describirVariacion(dias, plata)}`);
      resumenLista.append(li);
    }
  }

  // El resumen aparece en el lugar de la píldora (que se oculta) y el gráfico y la lista
  // se achican para dejarle lugar — igualarAltoGrafico descuenta su alto.
  function mostrarResumen(abrir) {
    if (abrir) dibujarResumen();
    resumen.hidden = !abrir;
    botonResumen.hidden = abrir;
    botonResumen.setAttribute("aria-expanded", abrir ? "true" : "false");
    igualarAltoGrafico();
    if (!abrir) botonResumen.focus({ preventScroll: true });
  }
  botonResumen.addEventListener("click", () => mostrarResumen(resumen.hidden));
  document.getElementById("evo-resumen-cerrar").addEventListener("click", () => mostrarResumen(false));

  function actualizarGrafico() {
    asignarColores();
    if (seleccionados.size === 0) {
      limpiarGrafico();
      return;
    }
    const pedido = ++numeroPedidoGrafico;
    const consulta = new URLSearchParams({
      moneda: selectorMoneda.value,
      items: [...seleccionados.keys()].map((k) => k.replace("::", ":")).join(","),
    });
    fetch(`${section.dataset.urlHistorial}?${consulta}`)
      .then((r) => r.json())
      .then((datos) => {
        if (pedido !== numeroPedidoGrafico) return; // ignora respuestas viejas
        if (grafico) {
          grafico.destroy();
          grafico = null;
        }
        // Un punto por DÍA (no por fecha y hora) y en el eje X solo los días en que se
        // scrapeó alguno de los productos elegidos — sin los días vacíos del medio.
        const seriesDiarias = Object.entries(datos.series).map(([etiqueta, puntos]) => [etiqueta, porDia(puntos)]);
        const dias = [...new Set(seriesDiarias.flatMap(([, mapa]) => [...mapa.keys()]))].sort();
        ultimasSeries = Object.fromEntries(
          seriesDiarias.map(([etiqueta, mapa]) => [etiqueta, [...mapa.entries()].map(([dia, v]) => ({ dia, ...v }))]),
        );
        ultimaMoneda = datos.moneda || "ARS";
        if (!resumen.hidden) dibujarResumen(); // si está abierto, se actualiza con la selección nueva
        const datasets = seriesDiarias.map(([etiqueta, mapa], i) => {
          const color = colorDeSerie(etiqueta, i);
          const ofertas = dias.map((dia) => !!(mapa.get(dia) && mapa.get(dia).en_oferta));
          return {
            label: etiqueta,
            clave: claveDeSerie(etiqueta), // para marcar/eliminar el producto tocando su línea
            colorBase: color,
            // null los días en que ESTE producto no se relevó (otro sí); spanGaps une
            // la línea por encima de ese hueco.
            data: dias.map((dia) => (mapa.has(dia) ? mapa.get(dia).precio : null)),
            spanGaps: true,
            // qué días estuvo en oferta (para el tooltip y el color del punto)
            ofertas,
            tension: 0.2,
            borderColor: color,
            backgroundColor: color,
            // Los puntos en oferta se pintan de verde (el color de la serie se nota en
            // la línea igual) — se ve de entrada sin pasar el mouse.
            pointBackgroundColor: ofertas.map((o) => (o ? COLOR_OFERTA : color)),
            pointBorderColor: ofertas.map((o) => (o ? COLOR_OFERTA : color)),
          };
        });
        canvas.hidden = false;
        graficoVacio.hidden = true;
        grafico = new Chart(canvas, {
          type: "line",
          data: { labels: dias.map(etiquetaDia), datasets },
          options: {
            responsive: true,
            // sin esto, Chart.js le impone su propia relación de aspecto (ancho/alto)
            // al canvas sin importar el contenedor flex — con 2+ productos (más
            // leyenda) terminaba estirando la tarjeta entera cada vez más alta.
            maintainAspectRatio: false,
            // Sin esto, Chart.js por default exige pasar el mouse justo pixel a pixel
            // sobre el puntito para que aparezca el tooltip (intersect:true) — con
            // "nearest"+intersect:false alcanza con acercarse al punto más cercano de
            // esa columna del día, mucho más fácil de disparar sin apuntar fino.
            interaction: { mode: "nearest", intersect: false },
            // Tocar una línea (el punto más cercano al click) marca ese producto, igual
            // que tocar su nombre en la leyenda de abajo.
            onClick: (evento, _elementos, chart) => {
              const [cercano] = chart.getElementsAtEventForMode(evento, "nearest", { intersect: false }, true);
              if (cercano) marcarProducto(chart.data.datasets[cercano.datasetIndex].clave);
            },
            onHover: (evento, _elementos, chart) => {
              chart.canvas.style.cursor = "pointer";
            },
            scales: {
              // Categorías (no escala de tiempo): un lugar por día scrapeado, sin huecos.
              x: {
                type: "category",
                title: { display: true, text: "Día de relevamiento", font: { size: 16 } },
                ticks: { font: { size: 13 } },
              },
              y: {
                title: { display: true, text: `Precio (${datos.moneda || ""})`, font: { size: 16 } },
                ticks: { font: { size: 13 } },
              },
            },
            plugins: {
              title: { display: false }, // va en el h3 de la tarjeta (.titulo-grafico)
              // La leyenda va abajo, armada a mano (#evo-seleccion), con "Eliminar producto".
              legend: { display: false },
              tooltip: {
                // Más grande que el tamaño por default de Chart.js — es el único dato
                // que importa acá (solo el precio), tiene que leerse bien de entrada.
                bodyFont: { size: 22, weight: "bold" },
                padding: 16,
                callbacks: {
                  // Solo el precio — nada de fecha (título) ni nombre del producto, eso
                  // ya se ve en el eje X y en la leyenda de abajo (#evo-seleccion).
                  title: () => "",
                  label: (contexto) => {
                    const enOferta = contexto.dataset.ofertas[contexto.dataIndex];
                    return enOferta ? `${contexto.formattedValue} (Oferta)` : contexto.formattedValue;
                  },
                },
              },
            },
          },
        });
        resaltarLinea(); // si había un producto marcado, sigue resaltado en el gráfico nuevo
      })
      .catch(() => {
        if (pedido === numeroPedidoGrafico) estado.textContent = "No se pudo cargar el gráfico. Probá de nuevo.";
      });
  }

  function dibujarResultados(datos) {
    contenedorTarjetas.replaceChildren();
    if (!datos.hay_filtro) {
      tarjetasWrap.hidden = true;
      estado.textContent = "Escribí en el buscador para ver productos.";
      return;
    }
    if (datos.total === 0) {
      tarjetasWrap.hidden = true;
      estado.textContent = "No hay productos para esos filtros.";
      return;
    }
    const decimales = datos.moneda === "USD" ? 3 : 2;
    for (const item of datos.resultados) {
      contenedorTarjetas.append(crearTarjeta(item, decimales, datos.moneda));
    }
    tarjetasWrap.hidden = false;
    contenedorTarjetas.scrollLeft = 0; // vuelve al principio del deslizador en cada búsqueda nueva
    estado.textContent = `${datos.total.toLocaleString("es-AR")} resultado${datos.total === 1 ? "" : "s"}`;
  }

  function buscarProductos() {
    const datos = new FormData(form);
    const params = new URLSearchParams();
    for (const [clave, valor] of datos) {
      if (valor !== "") params.set(clave, valor);
    }
    const pedido = ++numeroPedidoBusqueda;
    estado.textContent = "Buscando…";
    fetch(`${section.dataset.urlBuscar}?${params.toString()}`)
      .then((r) => {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      })
      .then((json) => {
        if (pedido === numeroPedidoBusqueda) dibujarResultados(json);
      })
      .catch(() => {
        if (pedido === numeroPedidoBusqueda) estado.textContent = "No se pudo cargar la búsqueda. Probá de nuevo.";
      });
  }

  function programar(demora = 0) {
    clearTimeout(temporizador);
    temporizador = setTimeout(buscarProductos, demora);
  }

  form.addEventListener("submit", (e) => e.preventDefault());

  // Filtros: solo el buscador por nombre y la moneda (se sacaron Comercio/Componente/
  // Categoría/País/Marca).
  document.getElementById("evo-texto").addEventListener("input", () => programar(350));
  selectorMoneda.addEventListener("change", () => {
    programar();
    actualizarGrafico(); // los precios ya elegidos también se reconvierten a la nueva moneda
  });

  // Tocar una tarjeta la suma al gráfico (o la saca si ya estaba); con teclado, Enter o
  // espacio sobre la tarjeta enfocada hacen lo mismo.
  function alternarTarjeta(tarjeta) {
    const claveItem = tarjeta.dataset.clave;
    if (seleccionados.has(claveItem)) {
      seleccionados.delete(claveItem);
    } else {
      if (seleccionados.size >= LIMITE) return;
      seleccionados.set(claveItem, tarjeta.dataset.nombre);
    }
    actualizarSeleccionUI();
    actualizarGrafico();
  }

  contenedorTarjetas.addEventListener("click", (e) => {
    const tarjeta = e.target.closest(".tarjeta[data-clave]");
    if (tarjeta) alternarTarjeta(tarjeta);
  });
  contenedorTarjetas.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    const tarjeta = e.target.closest(".tarjeta[data-clave]");
    if (!tarjeta) return;
    e.preventDefault();
    alternarTarjeta(tarjeta);
  });

  // "Eliminar producto": saca del gráfico el producto marcado (línea o nombre tocado).
  botonEliminar.addEventListener("click", () => {
    if (!productoMarcado) return;
    const claveItem = productoMarcado;
    productoMarcado = null;
    quitarSeleccion(claveItem);
  });

  // Deslizador: cada click avanza/retrocede el ancho de una tarjeta (230px + el gap de 1rem).
  const PASO_DESLIZADOR = 246;
  flechaPrev.addEventListener("click", () => {
    contenedorTarjetas.scrollBy({ left: -PASO_DESLIZADOR, behavior: "smooth" });
  });
  flechaNext.addEventListener("click", () => {
    contenedorTarjetas.scrollBy({ left: PASO_DESLIZADOR, behavior: "smooth" });
  });

  actualizarSeleccionUI();
  dibujarResultados({ hay_filtro: false, resultados: [], total: 0 });

  igualarAltoGrafico();
  let temporizadorResize = null;
  window.addEventListener("resize", () => {
    clearTimeout(temporizadorResize);
    temporizadorResize = setTimeout(igualarAltoGrafico, 150);
  });
});
