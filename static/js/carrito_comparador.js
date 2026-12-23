// Carrito lateral del comparador: el usuario suma productos puntuales con el "+" de cada
// tarjeta y acá se agrupan por supermercado, con subtotal por súper y total general.
// No tiene que ver con el carrito del dashboard (static/js/carrito.js), que compara
// cantidades de componentes entre comercios.
//
// Se guarda en el navegador (localStorage): sobrevive a recargar o a buscar otra cosa.
// Cada producto guarda su precio ORIGINAL y la moneda del comercio; la conversión a la
// moneda elegida en el filtro se hace acá con las cotizaciones que manda la página
// (json_script "tasas-cotizacion", {moneda: unidades por 1 USD}), así cambiar de moneda
// recalcula todo el carrito sin volver a pedir nada al servidor.
window.CarritoComparador = (() => {
  const CLAVE_STORAGE = "mercosurindex-carrito-comparador";
  const suscriptores = [];
  let items = [];

  try {
    items = JSON.parse(localStorage.getItem(CLAVE_STORAGE)) || [];
  } catch {
    items = [];
  }

  const claveDe = (item) => `${item.slug}|${item.comercio_id}`;

  function guardar() {
    try {
      localStorage.setItem(CLAVE_STORAGE, JSON.stringify(items));
    } catch {
      // sin localStorage (modo privado, bloqueado): el carrito funciona igual, solo no se guarda
    }
    suscriptores.forEach((fn) => fn());
  }

  function cambiarUnidades(clave, delta) {
    const existente = items.find((i) => i.clave === clave);
    if (!existente) return;
    existente.unidades += delta;
    if (existente.unidades <= 0) items = items.filter((i) => i.clave !== clave);
    guardar();
  }

  return {
    claveDe,
    items: () => items,
    unidadesDe: (clave) => items.find((i) => i.clave === clave)?.unidades || 0,
    agregar(item) {
      const clave = claveDe(item);
      if (items.some((i) => i.clave === clave)) return cambiarUnidades(clave, 1);
      items.push({
        clave,
        producto: item.producto,
        slug: item.slug,
        cantidad: item.cantidad,
        comercio: item.comercio,
        comercio_id: item.comercio_id,
        pais: item.pais,
        precio: item.precio,
        moneda: item.moneda,
        imagen_url: item.imagen_url,
        url: item.url,
        unidades: 1,
      });
      guardar();
    },
    sumar: (clave) => cambiarUnidades(clave, 1),
    restar: (clave) => cambiarUnidades(clave, -1),
    vaciar() {
      items = [];
      guardar();
    },
    suscribir: (fn) => suscriptores.push(fn),
  };
})();

document.addEventListener("DOMContentLoaded", () => {
  const carrito = window.CarritoComparador;
  const panel = document.getElementById("carrito-lateral");
  if (!panel) return;

  const grupos = document.getElementById("carrito-grupos");
  const vacio = document.getElementById("carrito-vacio");
  const pie = document.getElementById("carrito-pie");
  const total = document.getElementById("carrito-total");
  const flotante = document.getElementById("carrito-flotante");
  const flotanteTexto = document.getElementById("carrito-flotante-texto");
  const selectMoneda = document.querySelector('#filtros select[name="moneda"]');
  const elementoTasas = document.getElementById("tasas-cotizacion");
  const tasas = elementoTasas ? JSON.parse(elementoTasas.textContent) : {};

  const ICONO_PRODUCTO =
    `<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.4" ` +
    `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7l9-4 9 4v10l-9 4-9-4z"/>` +
    `<path d="M3 7l9 4 9-4M12 11v10"/></svg>`;

  const monedaElegida = () => (selectMoneda && selectMoneda.value) || "ARS";

  // precio original (en la moneda del comercio) -> moneda elegida, pasando por USD.
  function convertir(monto, origen, destino) {
    if (origen === destino || !tasas[origen] || !tasas[destino]) return monto;
    return (monto / tasas[origen]) * tasas[destino];
  }

  function formatear(numero, moneda) {
    const decimales = moneda === "USD" ? 3 : 2;
    const texto = numero.toLocaleString("es-AR", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });
    return `${texto} ${moneda}`;
  }

  function el(etiqueta, texto, clase) {
    const nodo = document.createElement(etiqueta);
    if (texto !== undefined && texto !== null) nodo.textContent = texto;
    if (clase) nodo.className = clase;
    return nodo;
  }

  function botonCantidad(texto, etiqueta, accion) {
    const boton = el("button", texto, "carrito-item-boton");
    boton.type = "button";
    boton.setAttribute("aria-label", etiqueta);
    boton.addEventListener("click", accion);
    return boton;
  }

  function crearMiniTarjeta(item, moneda) {
    const fila = el("div", null, "carrito-item");

    const foto = el("div", null, "carrito-item-foto");
    if (item.imagen_url) {
      const img = document.createElement("img");
      img.src = item.imagen_url;
      img.alt = "";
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
    fila.append(foto);

    const cuerpo = el("div", null, "carrito-item-cuerpo");
    const nombre = el("a", item.producto, "carrito-item-nombre");
    nombre.href = item.url || `/producto/${encodeURIComponent(item.slug)}/`;
    if (item.url) {
      nombre.target = "_blank";
      nombre.rel = "noopener noreferrer";
    }
    cuerpo.append(nombre);
    if (item.cantidad) cuerpo.append(el("span", item.cantidad, "carrito-item-cantidad"));

    const precioUnitario = convertir(item.precio, item.moneda, moneda);
    const renglon = el("div", null, "carrito-item-renglon");
    const controles = el("div", null, "carrito-item-controles");
    controles.append(
      botonCantidad("−", `Quitar una unidad de ${item.producto}`, () => carrito.restar(item.clave)),
      el("span", String(item.unidades), "carrito-item-unidades"),
      botonCantidad("+", `Sumar una unidad de ${item.producto}`, () => carrito.sumar(item.clave)),
    );
    renglon.append(controles);
    renglon.append(el("span", formatear(precioUnitario * item.unidades, moneda), "carrito-item-subtotal"));
    cuerpo.append(renglon);
    if (item.unidades > 1) {
      cuerpo.append(el("span", `${item.unidades} × ${formatear(precioUnitario, moneda)}`, "carrito-item-detalle"));
    }

    fila.append(cuerpo);
    return fila;
  }

  function dibujar() {
    const items = carrito.items();
    const moneda = monedaElegida();
    grupos.replaceChildren();

    // Agrupa por súper, en el orden en que se agregó el primer producto de cada uno.
    const porComercio = new Map();
    for (const item of items) {
      if (!porComercio.has(item.comercio_id)) porComercio.set(item.comercio_id, []);
      porComercio.get(item.comercio_id).push(item);
    }

    let totalGeneral = 0;
    let unidadesTotales = 0;
    for (const productos of porComercio.values()) {
      const grupo = el("section", null, "carrito-grupo");
      grupo.append(el("h3", `${productos[0].comercio} (${productos[0].pais})`, "carrito-grupo-titulo"));
      let subtotal = 0;
      for (const item of productos) {
        grupo.append(crearMiniTarjeta(item, moneda));
        subtotal += convertir(item.precio, item.moneda, moneda) * item.unidades;
        unidadesTotales += item.unidades;
      }
      const pieGrupo = el("div", null, "carrito-grupo-subtotal");
      pieGrupo.append(el("span", "Subtotal"), el("strong", formatear(subtotal, moneda)));
      grupo.append(pieGrupo);
      grupos.append(grupo);
      totalGeneral += subtotal;
    }

    vacio.hidden = items.length > 0;
    pie.hidden = items.length === 0;
    total.textContent = formatear(totalGeneral, moneda);
    flotanteTexto.textContent = items.length
      ? `${unidadesTotales} · ${formatear(totalGeneral, moneda)}`
      : "Carrito vacío";
  }

  // Panel desplegable en pantallas angostas (en las anchas el panel está siempre a la vista).
  function abrir(abierto) {
    panel.classList.toggle("abierto", abierto);
    flotante.setAttribute("aria-expanded", abierto ? "true" : "false");
  }
  flotante.addEventListener("click", () => abrir(!panel.classList.contains("abierto")));
  document.getElementById("carrito-cerrar").addEventListener("click", () => abrir(false));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") abrir(false);
  });

  document.getElementById("carrito-vaciar").addEventListener("click", () => carrito.vaciar());
  if (selectMoneda) {
    selectMoneda.addEventListener("change", dibujar);
    // "Limpiar filtros" hace form.reset(), que vuelve la moneda a ARS sin disparar "change".
    selectMoneda.form.addEventListener("reset", () => setTimeout(dibujar));
  }
  carrito.suscribir(dibujar);
  dibujar();
});
