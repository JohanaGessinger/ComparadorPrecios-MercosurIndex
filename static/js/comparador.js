// Comparador: pide los resultados a la API a medida que el usuario elige filtros.
// El estado vive en la URL (?componente=3&q=arroz...), así se puede compartir o recargar.
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("filtros");
  if (!form) return;

  const estado = document.getElementById("estado");
  const paginacion = document.getElementById("paginacion");
  const paginaInfo = document.getElementById("pagina-info");
  const botonAnterior = document.getElementById("anterior");
  const botonSiguiente = document.getElementById("siguiente");
  const marcaTexto = document.getElementById("marca-texto");
  const marcaId = document.getElementById("marca-id");
  const sugerencias = document.getElementById("marca-sugerencias");
  // "Ver ofertas" es un botón que se prende/apaga; el valor que viaja a la API está en un
  // <input hidden name="ofertas"> (vacío = apagado, "1" = solo ofertas).
  const botonOfertas = document.getElementById("ver-ofertas");
  const campoOfertas = document.getElementById("ofertas");

  const contenedorTarjetas = document.getElementById("tarjetas");
  const contenedorChips = document.getElementById("chips-filtros");
  const ETIQUETAS_CHIP = { componente: "Componente", categoria: "Categoría", pais: "País", comercio: "Comercio", moneda: "Moneda" };
  const carrito = window.CarritoComparador;
  const ETIQUETA_FAMILIA = { kg: "kg", l: "litro", u: "unidad" };
  // Ícono genérico donde va a ir la foto del producto (por ahora no se guardan fotos).
  const ICONO_PRODUCTO =
    `<svg viewBox="0 0 24 24" width="44" height="44" fill="none" stroke="currentColor" stroke-width="1.4" ` +
    `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7l9-4 9 4v10l-9 4-9-4z"/>` +
    `<path d="M3 7l9 4 9-4M12 11v10"/></svg>`;
  let pagina = 1;
  let temporizador = null;
  let numeroPedido = 0;

  const formatear = (numero, decimales = 2) =>
    numero.toLocaleString("es-AR", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });

  function parametros() {
    const datos = new URLSearchParams();
    for (const [clave, valor] of new FormData(form)) {
      if (valor !== "") datos.set(clave, valor);
    }
    // "Ordenar por" son dos <select> separados (criterio + dirección) pero la API
    // (dashboard/busqueda.py) sigue esperando un solo "orden" combinado, ej. "base_asc"
    // — se arma acá así no hace falta tocar nada del lado del servidor.
    const criterio = datos.get("orden_criterio") || "precio";
    const direccion = datos.get("orden_direccion") || "asc";
    datos.delete("orden_criterio");
    datos.delete("orden_direccion");
    datos.set("orden", `${criterio}_${direccion}`);
    if (marcaId.value) datos.set("marca_nombre", marcaTexto.value); // solo para poder restaurar el texto al recargar
    if (pagina > 1) datos.set("pagina", pagina);
    return datos;
  }

  function el(etiqueta, texto, clase) {
    const nodo = document.createElement(etiqueta);
    if (texto !== undefined && texto !== null) nodo.textContent = texto;
    if (clase) nodo.className = clase;
    return nodo;
  }

  function crearChip(etiqueta, valor, alQuitar) {
    const chip = el("span", null, "chip");
    chip.append(document.createTextNode(`${etiqueta}: `));
    chip.append(el("strong", valor));
    const boton = document.createElement("button");
    boton.type = "button";
    boton.setAttribute("aria-label", `Quitar filtro ${etiqueta}`);
    boton.innerHTML =
      `<svg aria-hidden="true" width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" ` +
      `stroke-width="1.8" stroke-linecap="round"><path d="M2 2l6 6M8 2L2 8"/></svg>`;
    boton.addEventListener("click", alQuitar);
    chip.append(boton);
    return chip;
  }

  // Una "píldora" por cada filtro con valor puesto (Componente/Categoría/País/Comercio/
  // Marca/Moneda) — tocar la "x" lo saca sin tener que ir a buscarlo de nuevo en la caja
  // de filtros. "q"/"ofertas"/orden no cuentan como chip (ya tienen su propio control
  // visible: el buscador, el botón "Ver ofertas" y los selects de orden).
  function actualizarChips() {
    if (!contenedorChips) return;
    contenedorChips.replaceChildren();
    for (const campo of ["componente", "categoria", "pais", "comercio", "moneda"]) {
      const elemento = form.elements[campo];
      if (!elemento || !elemento.value) continue;
      const etiquetaValor = elemento.selectedOptions ? elemento.selectedOptions[0].textContent : elemento.value;
      contenedorChips.append(
        crearChip(ETIQUETAS_CHIP[campo], etiquetaValor, () => {
          elemento.value = "";
          pagina = 1;
          actualizarChips();
          programar();
        }),
      );
    }
    if (marcaId.value) {
      contenedorChips.append(
        crearChip("Marca", marcaTexto.value, () => {
          marcaId.value = "";
          marcaTexto.value = "";
          pagina = 1;
          actualizarChips();
          programar();
        }),
      );
    }
  }

  // Muestra "+" si el producto no está en el carrito, o "✓" (con las unidades si son más de 1).
  function actualizarBotonCarrito(boton, nombre = boton.dataset.nombre) {
    const unidades = carrito.unidadesDe(boton.dataset.clave);
    boton.dataset.nombre = nombre;
    boton.textContent = unidades === 0 ? "+" : unidades === 1 ? "✓" : `✓${unidades}`;
    boton.classList.toggle("en-carrito", unidades > 0);
    boton.setAttribute(
      "aria-label",
      unidades === 0 ? `Agregar ${nombre} al carrito` : `${nombre}: ${unidades} en el carrito, sumar otra unidad`,
    );
  }
  carrito.suscribir(() =>
    contenedorTarjetas.querySelectorAll(".boton-agregar-carrito").forEach((b) => actualizarBotonCarrito(b)),
  );

  // ¿Es la más barata de TODOS los resultados (no solo de esta página)? La API manda el
  // mínimo según el criterio de orden elegido: precio de góndola, o por kilo/litro (un
  // mínimo por familia: kg, l, u). Viene redondeado igual que cada resultado.
  function esMasBarato(item, masBarato) {
    if (!masBarato) return false;
    if (masBarato.criterio === "base") {
      const minimo = masBarato.minimos ? masBarato.minimos[item.familia] : undefined;
      return minimo !== undefined && item.precio_por_base === minimo;
    }
    return masBarato.minimo !== null && item.precio_convertido === masBarato.minimo;
  }

  function crearTarjeta(item, decimales, moneda, masBarata = false) {
    const tarjeta = el("article", null, item.disponible ? "tarjeta" : "tarjeta sin-stock");
    if (masBarata) tarjeta.classList.add("tarjeta-mas-barata");

    const foto = el("div", null, "tarjeta-foto");
    if (item.imagen_url) {
      // La foto se enlaza al sitio del comercio, no se guarda una copia (ver docs/ideas_pendientes.md).
      // Si el comercio la rechaza (algunos bloquean pedidos con referrer externo) o el link
      // ya no existe, se vuelve al ícono genérico en vez de mostrar un ícono roto.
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
    if (!item.disponible) foto.append(el("span", "Sin stock", "insignia-sin-stock"));
    else if (item.en_oferta) foto.append(el("span", "Oferta", "insignia-oferta"));

    // "+" para sumar el producto al carrito lateral (static/js/carrito_comparador.js).
    const botonCarrito = el("button", null, "boton-agregar-carrito");
    botonCarrito.type = "button";
    botonCarrito.dataset.clave = carrito.claveDe(item);
    botonCarrito.addEventListener("click", () => carrito.agregar(item));
    actualizarBotonCarrito(botonCarrito, item.producto);
    foto.append(botonCarrito);
    tarjeta.append(foto);

    const cuerpoTarjeta = el("div", null, "tarjeta-cuerpo");
    if (masBarata) cuerpoTarjeta.append(el("div", "Más barato", "insignia-mas-barato"));
    cuerpoTarjeta.append(el("div", item.componente, "tarjeta-componente"));

    // El nombre lleva directo al producto en el sitio del comercio (si lo tenemos).
    const titulo = el("h3", null, "tarjeta-titulo");
    const enlace = document.createElement("a");
    if (item.url) {
      enlace.href = item.url;
      enlace.target = "_blank";
      enlace.rel = "noopener noreferrer";
    } else {
      enlace.href = `/producto/${encodeURIComponent(item.slug)}/`;
    }
    enlace.textContent = item.producto;
    titulo.append(enlace);
    cuerpoTarjeta.append(titulo);

    if (item.cantidad) {
      const detalle = el("div", null, "comercio");
      detalle.append(el("span", item.cantidad, "insignia-cantidad"));
      cuerpoTarjeta.append(detalle);
    }

    // Bloque de precios (góndola + por kg/l/unidad) en su propio recuadro, separado del resto del texto.
    const bloquePrecio = el("div", null, "tarjeta-bloque-precio");

    const precioGondola = el("div", null, "tarjeta-precio");
    precioGondola.append(document.createTextNode("Góndola: "));
    precioGondola.append(el("strong", `${formatear(item.precio_convertido, decimales)} ${moneda}`));
    bloquePrecio.append(precioGondola);

    // Precio por kg/l/unidad: para comparar entre presentaciones distintas — más chico.
    const precioBase = el(
      "div",
      `${formatear(item.precio_por_base, decimales)} ${moneda} / ${ETIQUETA_FAMILIA[item.familia] || item.familia}`,
      "tarjeta-preciobase",
    );
    bloquePrecio.append(precioBase);
    cuerpoTarjeta.append(bloquePrecio);

    // El historial de precios lleva a la ficha interna del producto (con el gráfico).
    const pie = el("div", null, "tarjeta-pie");
    pie.append(el("span", `${item.comercio} (${item.pais})`, "tarjeta-comercio"));
    pie.append(el("span", "·", "tarjeta-pie-separador"));
    const historial = document.createElement("a");
    historial.href = `/producto/${encodeURIComponent(item.slug)}/`;
    historial.className = "tarjeta-enlace";
    historial.textContent = "Historial precio";
    pie.append(historial);
    cuerpoTarjeta.append(pie);
    tarjeta.append(cuerpoTarjeta);
    return tarjeta;
  }

  function dibujar(datos) {
    contenedorTarjetas.replaceChildren();
    document.querySelectorAll(".moneda-elegida").forEach((el) => (el.textContent = datos.moneda));

    if (!datos.hay_filtro) {
      contenedorTarjetas.hidden = true;
      paginacion.hidden = true;
      estado.textContent = "Elegí algún filtro para ver resultados.";
      return;
    }
    if (datos.total === 0) {
      contenedorTarjetas.hidden = true;
      paginacion.hidden = true;
      estado.textContent = "No hay productos para esos filtros.";
      return;
    }

    const decimales = datos.moneda === "USD" ? 3 : 2;
    for (const item of datos.resultados) {
      contenedorTarjetas.append(crearTarjeta(item, decimales, datos.moneda, esMasBarato(item, datos.mas_barato)));
    }

    contenedorTarjetas.hidden = false;
    let texto = `${datos.total.toLocaleString("es-AR")} resultado${datos.total === 1 ? "" : "s"}`;
    if (datos.fecha_cotizacion) texto += ` · cotización del ${datos.fecha_cotizacion}`;
    estado.textContent = texto;

    paginacion.hidden = datos.paginas <= 1;
    paginaInfo.textContent = `Página ${datos.pagina} de ${datos.paginas}`;
    botonAnterior.disabled = datos.pagina <= 1;
    botonSiguiente.disabled = datos.pagina >= datos.paginas;
    pagina = datos.pagina;
  }

  function buscar() {
    const datos = parametros();
    const consulta = datos.toString();
    history.replaceState(null, "", consulta ? `?${consulta}` : location.pathname);

    const pedido = ++numeroPedido;
    estado.textContent = "Buscando…";
    fetch(`${form.dataset.url}?${consulta}`)
      .then((respuesta) => {
        if (!respuesta.ok) throw new Error(respuesta.status);
        return respuesta.json();
      })
      .then((json) => {
        if (pedido === numeroPedido) dibujar(json); // ignora respuestas viejas
      })
      .catch(() => {
        if (pedido === numeroPedido) estado.textContent = "No se pudo cargar la búsqueda. Probá de nuevo.";
      });
  }

  function programar(demora = 0) {
    clearTimeout(temporizador);
    temporizador = setTimeout(buscar, demora);
  }

  // Cualquier cambio de filtro vuelve a la página 1
  form.addEventListener("change", () => {
    pagina = 1;
    actualizarChips();
    programar();
  });
  form.elements.q.addEventListener("input", () => {
    pagina = 1;
    programar(350);
  });
  form.addEventListener("submit", (e) => e.preventDefault());

  function marcarOfertas(prendido) {
    campoOfertas.value = prendido ? "1" : "";
    botonOfertas.setAttribute("aria-pressed", prendido ? "true" : "false");
  }
  botonOfertas.addEventListener("click", () => {
    marcarOfertas(campoOfertas.value !== "1");
    pagina = 1;
    programar();
  });

  botonAnterior.addEventListener("click", () => {
    pagina = Math.max(1, pagina - 1);
    buscar();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
  botonSiguiente.addEventListener("click", () => {
    pagina += 1;
    buscar();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  document.getElementById("limpiar").addEventListener("click", () => {
    form.reset();
    marcarOfertas(false); // reset() no vacía un <input hidden> cuyo valor se cambió por JS
    marcaId.value = "";
    marcaTexto.value = "";
    sugerencias.hidden = true;
    pagina = 1;
    actualizarChips();
    buscar();
  });

  // Autocompletado de marca: hay miles, se busca a medida que se escribe.
  let temporizadorMarca = null;
  marcaTexto.addEventListener("input", () => {
    marcaId.value = "";
    clearTimeout(temporizadorMarca);
    const texto = marcaTexto.value.trim();
    if (texto.length < 2) {
      sugerencias.hidden = true;
      if (texto.length === 0) {
        pagina = 1;
        actualizarChips();
        programar();
      }
      return;
    }
    temporizadorMarca = setTimeout(() => {
      fetch(`${form.dataset.urlMarcas}?q=${encodeURIComponent(texto)}`)
        .then((r) => r.json())
        .then(({ marcas }) => {
          sugerencias.replaceChildren();
          for (const marca of marcas) {
            const li = document.createElement("li");
            const boton = document.createElement("button");
            boton.type = "button";
            boton.textContent = marca.nombre;
            boton.addEventListener("click", () => {
              marcaId.value = marca.id;
              marcaTexto.value = marca.nombre;
              sugerencias.hidden = true;
              pagina = 1;
              actualizarChips();
              programar();
            });
            li.append(boton);
            sugerencias.append(li);
          }
          sugerencias.hidden = marcas.length === 0;
        });
    }, 250);
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".campo-marca")) sugerencias.hidden = true;
  });

  // Estado inicial desde la URL (?componente=3&q=...)
  const inicial = new URLSearchParams(location.search);
  for (const [clave, valor] of inicial) {
    if (clave === "pagina") pagina = parseInt(valor, 10) || 1;
    else if (clave === "marca_nombre") marcaTexto.value = valor;
    else if (clave === "orden") {
      // vuelve a separar el "base_asc" combinado de la URL en los dos <select>.
      const [criterio, direccion] = valor.split("_");
      if (criterio) form.elements.orden_criterio.value = criterio;
      if (direccion) form.elements.orden_direccion.value = direccion;
    } else if (clave === "ofertas") marcarOfertas(valor === "1");
    else if (form.elements[clave]) form.elements[clave].value = valor;
  }
  actualizarChips();
  if ([...inicial.keys()].some((k) => k !== "pagina")) buscar();
});
