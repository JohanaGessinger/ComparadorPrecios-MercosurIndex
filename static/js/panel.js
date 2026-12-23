// Dashboard: precio promedio por componente (por kg/l/unidad), filtrable por moneda y comercio.
document.addEventListener("DOMContentLoaded", () => {
  const panel = document.getElementById("panel");
  if (!panel) return;

  const selectorMoneda = document.getElementById("moneda");
  const selectorComercio = document.getElementById("comercio");
  const selectorComponente = document.getElementById("componente");
  const tipoTexto = document.getElementById("tipo-texto");
  const tipoId = document.getElementById("tipo-id");
  const tipoSugerencias = document.getElementById("tipo-sugerencias");
  const estado = document.getElementById("estado");
  const contenedorTarjetas = document.getElementById("tarjetas");
  const panelFiltros = panel.querySelector(".panel-promedio-panel:not(.panel-promedio-panel-resultado)");
  const panelResultado = panel.querySelector(".panel-promedio-panel-resultado");
  let numeroPedido = 0;

  // Mismo truco que evolucion.js/carrito.js: el panel de resultado copia el alto ya
  // resuelto del de filtros, para ocupar el mismo lugar que el gráfico en esas otras
  // 2 secciones en vez de quedar con su propio alto (mucho más chico, solo un número).
  function igualarAltoResultado() {
    if (!panelFiltros || !panelResultado) return;
    panelResultado.style.height = `${panelFiltros.offsetHeight}px`;
  }

  const formatear = (numero, decimales) =>
    numero.toLocaleString("es-AR", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });

  function el(etiqueta, texto, clase) {
    const nodo = document.createElement(etiqueta);
    if (texto !== undefined && texto !== null) nodo.textContent = texto;
    if (clase) nodo.className = clase;
    return nodo;
  }

  function crearTarjeta(fila, decimales, moneda) {
    const tarjeta = el("article", null, "tarjeta");
    const cuerpo = el("div", null, "tarjeta-cuerpo");

    const titulo = el("h3", fila.componente, "tarjeta-titulo");
    cuerpo.append(titulo);

    const bloquePrecio = el("div", null, "tarjeta-bloque-precio");
    const precio = el("div", null, "tarjeta-precio");
    precio.append(el("strong", `${formatear(fila.promedio, decimales)} ${moneda}`));
    precio.append(document.createTextNode(` / ${fila.unidad === "unidades" ? "unidad" : fila.unidad === "litros" ? "litro" : "kg"}`));
    bloquePrecio.append(precio);
    cuerpo.append(bloquePrecio);

    tarjeta.append(cuerpo);
    return tarjeta;
  }

  function dibujar(datos) {
    contenedorTarjetas.replaceChildren();
    if (datos.filas.length === 0) {
      contenedorTarjetas.hidden = true;
      estado.textContent = "No hay datos para ese filtro.";
      igualarAltoResultado();
      return;
    }
    const decimales = datos.moneda === "USD" ? 3 : 2;
    for (const fila of datos.filas) contenedorTarjetas.append(crearTarjeta(fila, decimales, datos.moneda));
    contenedorTarjetas.hidden = false;
    estado.textContent = `${datos.filas.length} componente${datos.filas.length === 1 ? "" : "s"}`;
    igualarAltoResultado();
  }

  function buscar() {
    const pedido = ++numeroPedido;
    estado.textContent = "Calculando…";
    const consulta = new URLSearchParams({
      moneda: selectorMoneda.value,
      comercio: selectorComercio.value,
      componente: selectorComponente.value,
      tipo: tipoId.value,
    });
    fetch(`${panel.dataset.url}?${consulta}`)
      .then((r) => {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      })
      .then((datos) => {
        if (pedido === numeroPedido) dibujar(datos);
      })
      .catch(() => {
        if (pedido === numeroPedido) estado.textContent = "No se pudo calcular. Probá de nuevo.";
      });
  }

  // El tipo depende del componente elegido (ej: "integral" solo tiene sentido dentro de Arroz);
  // hay decenas por componente, así que se busca por texto en vez de listarlos todos.
  function limpiarTipo() {
    tipoId.value = "";
    tipoTexto.value = "";
    tipoSugerencias.hidden = true;
  }

  function actualizarCampoTipo() {
    limpiarTipo();
    const hayComponente = !!selectorComponente.value;
    tipoTexto.disabled = !hayComponente;
    tipoTexto.placeholder = hayComponente ? "Escribí para buscar…" : "Elegí un componente";
  }

  let temporizadorTipo = null;
  tipoTexto.addEventListener("input", () => {
    tipoId.value = "";
    clearTimeout(temporizadorTipo);
    const texto = tipoTexto.value.trim();
    if (texto.length < 2) {
      tipoSugerencias.hidden = true;
      if (texto.length === 0) buscar();
      return;
    }
    temporizadorTipo = setTimeout(() => {
      const consulta = new URLSearchParams({ componente: selectorComponente.value, q: texto });
      fetch(`${panel.dataset.urlTipos}?${consulta}`)
        .then((r) => r.json())
        .then(({ tipos }) => {
          tipoSugerencias.replaceChildren();
          for (const tipo of tipos) {
            const li = document.createElement("li");
            const boton = document.createElement("button");
            boton.type = "button";
            boton.textContent = tipo.valor;
            boton.addEventListener("click", () => {
              tipoId.value = tipo.id;
              tipoTexto.value = tipo.valor;
              tipoSugerencias.hidden = true;
              buscar();
            });
            li.append(boton);
            tipoSugerencias.append(li);
          }
          tipoSugerencias.hidden = tipos.length === 0;
        });
    }, 250);
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".campo-marca")) tipoSugerencias.hidden = true;
  });

  selectorMoneda.addEventListener("change", buscar);
  selectorComercio.addEventListener("change", buscar);
  selectorComponente.addEventListener("change", () => {
    actualizarCampoTipo();
    buscar();
  });

  actualizarCampoTipo();
  buscar();

  igualarAltoResultado();
  let temporizadorResize = null;
  window.addEventListener("resize", () => {
    clearTimeout(temporizadorResize);
    temporizadorResize = setTimeout(igualarAltoResultado, 150);
  });
});
