// Dashboard: tres gráficos sobre ofertas (precios que el scraper relevó marcados como
// "en oferta") — cuántas hay por comercio, en qué día de scrapeo hay más, y qué
// porcentaje de descuento promedian.
document.addEventListener("DOMContentLoaded", () => {
  // Antes cada barra tenía un color distinto (PALETA abajo) — lindo, pero no decía
  // nada: el nombre del comercio ya está en el eje X, un color por barra solo sumaba
  // ruido. Ahora solo se destaca la barra del líder (ya viene primera, la API ordena
  // descendente) en verde; el resto queda en un celeste del mismo azul de la marca
  // (no gris: un gris leído al lado de uno a todo color da sensación de "deshabilitado",
  // y estas barras son datos normales, no algo apagado) — así quien no lee ejes/leyendas
  // igual ve de un vistazo "quién gana" sin tener que comparar alturas.
  const COLOR_LIDER = "#07A751";
  const COLOR_RESTO = "#8CC1FD";

  // Nombre de Comercio (tal cual lo devuelve la API) -> archivo de su logo en
  // static/img/comercios/ (mismos archivos que ya usa la landing, ver landing.html).
  // "Almacén Misionero (demo)" no tiene logo real — en ese caso queda el nombre como
  // texto (ver obtenerLogo).
  const MAPA_LOGOS = {
    "5 Hermanos": "cinco_hermanos.jpg",
    "Atacadão": "atacadao.jpg",
    "California Supermercados": "california.jpg",
    "Ítalo": "italo.jpg",
    "La Anónima": "la_anonima.jpg",
    "MultiExpress": "multiexpress.jpg",
    "Stock": "stock.jpg",
    "Super Muffato": "super_muffato.jpg",
    "Súper Vivar": "supervivar.jpg",
    "Superseis": "superseis.jpg",
  };
  const cacheLogos = new Map();
  // Gráficos activos ahora mismo (uno por sección) — cuando una imagen de logo
  // termina de cargar (es asíncrono) hay que forzar un redibujado para que aparezca,
  // porque la primera pasada del plugin la salteó (todavía no estaba lista).
  const graficosActivos = new Set();

  function obtenerLogo(nombreComercio, urlBase) {
    const archivo = MAPA_LOGOS[nombreComercio];
    if (!archivo || !urlBase) return null;
    if (!cacheLogos.has(nombreComercio)) {
      const img = new Image();
      img.src = `${urlBase}${archivo}`;
      img.onload = () => graficosActivos.forEach((g) => g.draw());
      cacheLogos.set(nombreComercio, img);
    }
    return cacheLogos.get(nombreComercio);
  }

  // Dibuja el logo de cada comercio debajo de su barra en vez del nombre en texto
  // (más fácil de reconocer de un vistazo que leer 9 nombres) — comercios sin logo
  // mapeado (ej. el comercio demo) se saltean solos, sin romper nada.
  function pluginLogosEjeX(comercios, urlLogos) {
    return {
      id: "logosEjeX",
      afterDraw(chart) {
        const ejeX = chart.scales.x;
        if (!ejeX) return;
        const ctx = chart.ctx;
        const anchoCategoria = ejeX.width / comercios.length;
        const altoLogo = 52;
        const anchoMax = Math.min(anchoCategoria - 6, 110);
        comercios.forEach((c, i) => {
          const img = obtenerLogo(c.comercio, urlLogos);
          if (!img || !img.complete || !img.naturalWidth) return;
          const ratio = img.naturalWidth / img.naturalHeight;
          let ancho = altoLogo * ratio;
          let alto = altoLogo;
          if (ancho > anchoMax) {
            ancho = anchoMax;
            alto = ancho / ratio;
          }
          const xCentro = ejeX.getPixelForTick(i);
          ctx.drawImage(img, xCentro - ancho / 2, ejeX.top + 6, ancho, alto);
        });
      },
    };
  }

  // Compartido con carrito.js (se carga después que este archivo, ver panel.html) para
  // que su gráfico por comercio tenga la misma estética: logos en el eje X, número
  // arriba de cada barra y el líder en verde. registrar/quitar mantienen el redibujado
  // cuando termina de cargar un logo.
  window.GraficosOfertas = {
    COLOR_LIDER,
    COLOR_RESTO,
    pluginLogosEjeX: (...args) => pluginLogosEjeX(...args),
    pluginValoresSobreBarras: (...args) => pluginValoresSobreBarras(...args),
    registrar: (grafico) => graficosActivos.add(grafico),
    quitar: (grafico) => graficosActivos.delete(grafico),
  };

  // Número de cada barra escrito arriba de ella — así el valor exacto se ve de
  // entrada, sin tener que pasar el mouse (el tooltip sigue andando igual, por si
  // alguien lo tapa sin querer con el dedo en el celular).
  function pluginValoresSobreBarras(comercios, formatear) {
    return {
      id: "valoresSobreBarras",
      afterDatasetsDraw(chart) {
        const ctx = chart.ctx;
        const barras = chart.getDatasetMeta(0).data;
        ctx.save();
        ctx.fillStyle = "#0A0A27";
        ctx.font = "bold 16px sans-serif"; /* antes 13px */
        ctx.textAlign = "center";
        ctx.textBaseline = "bottom";
        comercios.forEach((c, i) => {
          const barra = barras[i];
          if (!barra) return;
          ctx.fillText(formatear(c), barra.x, barra.y - 6);
        });
        ctx.restore();
      },
    };
  }

  // "Ofertas por comercio" y "Porcentaje de descuento por comercio" comparten la misma
  // forma (filtros de Componente/Marca/Tipo/Día/Última actualización + un gráfico de
  // barras por comercio) — una sola función arma las dos, solo cambia qué campo del
  // JSON se grafica y cómo se etiqueta.
  function inicializarGraficoPorComercio(prefijo, opciones) {
    const seccion = document.getElementById(prefijo);
    if (!seccion) return;

    const form = document.getElementById(`${prefijo}-filtros`);
    const selectorComponente = document.getElementById(`${prefijo}-componente`);
    const marcaTexto = document.getElementById(`${prefijo}-marca-texto`);
    const marcaId = document.getElementById(`${prefijo}-marca-id`);
    const sugerenciasMarca = document.getElementById(`${prefijo}-marca-sugerencias`);
    const tipoTexto = document.getElementById(`${prefijo}-tipo-texto`);
    const tipoId = document.getElementById(`${prefijo}-tipo-id`);
    const sugerenciasTipo = document.getElementById(`${prefijo}-tipo-sugerencias`);
    const canvas = document.getElementById(`${prefijo}-grafico`);
    const graficoVacio = document.getElementById(`${prefijo}-grafico-vacio`);
    const resumen = document.getElementById(`${prefijo}-resumen`);
    const resumenTexto = resumen ? resumen.querySelector(".resumen-sencillo-texto") : null;
    const panelFiltros = seccion.querySelector(`.${prefijo}-panel:not(.${prefijo}-panel-grafico)`);
    const panelGrafico = seccion.querySelector(`.${prefijo}-panel-grafico`);

    let grafico = null;
    let temporizador = null;
    let temporizadorMarca = null;
    let temporizadorTipo = null;
    let numeroPedido = 0;

    // Mismo truco que evolucion.js/carrito.js: el alto de la tarjeta del gráfico lo
    // copia JS del de filtros (no CSS align-items:stretch, que con Chart.js adentro
    // arma un loop de resize).
    // Piso de 460px: con los filtros en tarjetitas la de filtros quedó más baja, y
    // copiando solo su alto las barras salían petisas.
    function igualarAltoGrafico() {
      if (!panelFiltros || !panelGrafico) return;
      panelGrafico.style.height = `${Math.max(panelFiltros.offsetHeight, 460)}px`;
      if (grafico) grafico.resize();
    }

    function actualizarCampoTipo() {
      if (!selectorComponente || !tipoTexto) return; // ninguna de las dos secciones tiene ya el campo Tipo
      tipoId.value = "";
      tipoTexto.value = "";
      sugerenciasTipo.hidden = true;
      const hayComponente = !!selectorComponente.value;
      tipoTexto.disabled = !hayComponente;
      tipoTexto.placeholder = hayComponente ? "Escribí para buscar…" : "Elegí un componente";
    }

    function dibujar(comercios) {
      if (grafico) {
        graficosActivos.delete(grafico);
        grafico.destroy();
        grafico = null;
      }
      if (resumen) resumen.hidden = true;
      if (resumenTexto) resumenTexto.replaceChildren();
      if (!comercios.length) {
        canvas.hidden = true;
        graficoVacio.hidden = false;
        igualarAltoGrafico();
        return;
      }
      canvas.hidden = false;
      graficoVacio.hidden = true;

      // La API ya devuelve ordenado de mayor a menor, así que comercios[0] es el líder —
      // la frase arriba del gráfico dice la conclusión en palabras, sin que haga falta
      // leer el gráfico para entenderla.
      if (resumenTexto) {
        const lider = comercios[0];
        const destacado = document.createElement("strong");
        destacado.textContent = opciones.valorDestacado(lider);
        resumenTexto.append(`${lider.comercio} ${opciones.verbo}: `, destacado, ".");
        resumen.hidden = false;
      }

      grafico = new Chart(canvas, {
        type: "bar",
        data: {
          labels: comercios.map((c) => `${c.comercio} (${c.pais})`),
          datasets: [{
            label: opciones.etiquetaDataset,
            data: comercios.map((c) => c[opciones.campoValor]),
            backgroundColor: comercios.map((_, i) => (i === 0 ? COLOR_LIDER : COLOR_RESTO)),
            // Espacio ENTRE barras a la mitad, con las barras del MISMO ancho que antes:
            // la tarjeta del gráfico se angostó a ~75% (ver .ofertas-comercio-paneles en
            // styles.css) y la barra ocupa más de su lugar (0.736 en vez de 0.55) — así
            // su ancho real no cambia y solo se achica el hueco.
            barPercentage: 0.736,
            categoryPercentage: 0.9,
            // Puntas redondeadas (solo arriba, el extremo opuesto a la base — Chart.js
            // no redondea ahí por default, "borderSkipped" ya lo deja así).
            borderRadius: 8,
          }],
        },
        // Plugin a nivel gráfico (no de "options.plugins", que es para configurar
        // plugins ya registrados) — logo de cada comercio debajo de su barra + el
        // valor exacto escrito arriba.
        plugins: [
          pluginLogosEjeX(comercios, seccion.dataset.urlLogos),
          pluginValoresSobreBarras(comercios, opciones.formatearValor),
        ],
        options: {
          responsive: true,
          // mismo motivo que en evolucion.js/carrito.js: sin esto, Chart.js le impone
          // su propia relación de aspecto al canvas sin importar el contenedor flex.
          maintainAspectRatio: false,
          // Aire arriba para que el número que pluginValoresSobreBarras escribe sobre
          // la barra más alta no quede pegado/cortado contra el borde del canvas.
          layout: { padding: { top: 24 } },
          plugins: {
            legend: { display: false },
            // El título va arriba de la tarjeta (h3 .titulo-grafico de panel.html), no
            // adentro del gráfico.
            title: { display: false },
            // Tooltip con el número bien grande — es el dato que importa al pasar el
            // mouse sobre una barra, no tiene que haber que entrecerrar los ojos para
            // leerlo.
            tooltip: {
              titleFont: { size: 15 },
              bodyFont: { size: 20, weight: "bold" },
              padding: 10,
            },
          },
          scales: {
            x: {
              // Sin texto: el logo del comercio (pluginLogosEjeX, arriba) ocupa este
              // lugar en su lugar — más fácil de reconocer de un vistazo que leer 9
              // nombres. El nombre sigue disponible al pasar el mouse (tooltip).
              ticks: { display: false },
              afterFit: (escala) => { escala.height = 68; },
            },
            y: {
              type: opciones.escalaLog ? "logarithmic" : "linear",
              title: { display: true, text: opciones.etiquetaEje, font: { size: 14 } },
              ticks: { font: { size: 13 }, ...(opciones.escalaLog ? {} : { precision: 0 }) },
              // Tope a mano en la escala log: en automático salta a la potencia de 10
              // siguiente (10.000 para un máximo de 2.392) y las barras quedaban bajas. Con
              // ~60% de aire sobre la barra más alta, redondeado a 500 (hoy: 4.000), quedan
              // más altas y sigue sobrando lugar para el número de arriba.
              ...(opciones.escalaLog
                ? { max: Math.ceil((Math.max(...comercios.map((c) => c[opciones.campoValor])) * 1.6) / 500) * 500 }
                : {}),
            },
          },
        },
      });
      graficosActivos.add(grafico);
      igualarAltoGrafico();
    }

    function buscar() {
      const pedido = ++numeroPedido;
      const datosForm = new FormData(form);
      const params = new URLSearchParams();
      // Un campo con varios valores marcados (los chips de días) viaja como uno solo
      // separado por comas: ?dia=lunes,viernes.
      for (const clave of new Set(datosForm.keys())) {
        const valores = datosForm.getAll(clave).filter((v) => v !== "");
        if (valores.length) params.set(clave, valores.join(","));
      }
      fetch(`${seccion.dataset.urlOfertas}?${params.toString()}`)
        .then((r) => r.json())
        .then((datos) => {
          if (pedido === numeroPedido) dibujar(datos.comercios);
        });
    }

    function programar() {
      clearTimeout(temporizador);
      temporizador = setTimeout(buscar, 200);
    }

    form.addEventListener("submit", (e) => e.preventDefault());
    if (selectorComponente) {
      selectorComponente.addEventListener("change", () => {
        actualizarCampoTipo();
        programar();
      });
    }
    // Categoría, días (select o chips) y el checkbox de "última actualización" — los de
    // texto (marca/tipo) se manejan aparte, al elegir una sugerencia.
    form.addEventListener("change", (e) => {
      if (e.target.matches("select, input[type='checkbox']") && e.target !== selectorComponente) programar();
    });

    // "Solo la última actualización" como botón que se prende/apaga (en "Ofertas por
    // comercio"); el valor viaja en un <input hidden> con el mismo name que antes.
    const botonUltima = document.getElementById(`${prefijo}-ultima-boton`);
    const campoUltima = document.getElementById(`${prefijo}-ultima`);
    if (botonUltima && campoUltima) {
      botonUltima.addEventListener("click", () => {
        const prendido = campoUltima.value !== "1";
        campoUltima.value = prendido ? "1" : "";
        botonUltima.setAttribute("aria-pressed", prendido ? "true" : "false");
        programar();
      });
    }

    // Autocompletado de marca y tipo (mismo patrón que evolucion.js: hay miles, se
    // busca a medida que se escribe).
    marcaTexto.addEventListener("input", () => {
      marcaId.value = "";
      clearTimeout(temporizadorMarca);
      const texto = marcaTexto.value.trim();
      if (texto.length < 2) {
        sugerenciasMarca.hidden = true;
        if (texto.length === 0) programar();
        return;
      }
      temporizadorMarca = setTimeout(() => {
        fetch(`${seccion.dataset.urlMarcas}?q=${encodeURIComponent(texto)}`)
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
                programar();
              });
              li.append(boton);
              sugerenciasMarca.append(li);
            }
            sugerenciasMarca.hidden = marcas.length === 0;
          });
      }, 250);
    });

    // (solo si la sección tiene campo Tipo — hoy ninguna, se sacó de las dos)
    if (tipoTexto) tipoTexto.addEventListener("input", () => {
      tipoId.value = "";
      clearTimeout(temporizadorTipo);
      const texto = tipoTexto.value.trim();
      if (texto.length < 2) {
        sugerenciasTipo.hidden = true;
        if (texto.length === 0) programar();
        return;
      }
      temporizadorTipo = setTimeout(() => {
        const params = new URLSearchParams({ componente: selectorComponente.value, q: texto });
        fetch(`${seccion.dataset.urlTipos}?${params.toString()}`)
          .then((r) => r.json())
          .then(({ tipos }) => {
            sugerenciasTipo.replaceChildren();
            for (const tipo of tipos) {
              const li = document.createElement("li");
              const boton = document.createElement("button");
              boton.type = "button";
              boton.textContent = tipo.valor;
              boton.addEventListener("click", () => {
                tipoId.value = tipo.id;
                tipoTexto.value = tipo.valor;
                sugerenciasTipo.hidden = true;
                programar();
              });
              li.append(boton);
              sugerenciasTipo.append(li);
            }
            sugerenciasTipo.hidden = tipos.length === 0;
          });
      }, 250);
    });

    document.addEventListener("click", (e) => {
      if (!e.target.closest(`#${prefijo} .campo-marca`)) {
        sugerenciasMarca.hidden = true;
        if (sugerenciasTipo) sugerenciasTipo.hidden = true;
      }
    });

    actualizarCampoTipo();
    buscar();

    igualarAltoGrafico();
    let temporizadorResize = null;
    window.addEventListener("resize", () => {
      clearTimeout(temporizadorResize);
      temporizadorResize = setTimeout(igualarAltoGrafico, 150);
    });
  }

  inicializarGraficoPorComercio("ofertas-comercio", {
    campoValor: "cantidad",
    etiquetaDataset: "Ofertas",
    tituloGrafico: "Ofertas por comercio",
    etiquetaEje: "Cantidad de ofertas",
    // logarítmica: hay comercios con 10x-20x más ofertas que otros — en una escala
    // lineal las barras chicas quedan pegadas al piso, invisibles.
    escalaLog: true,
    // Sin "ahora mismo": el número depende de los filtros (días, categoría, histórico o
    // última actualización), no siempre es el dato de hoy.
    verbo: "es el que más ofertas tiene",
    valorDestacado: (c) => `${c.cantidad} ${c.cantidad === 1 ? "oferta" : "ofertas"}`,
    formatearValor: (c) => c.cantidad.toLocaleString("es-AR"),
  });

  inicializarGraficoPorComercio("ofertas-porcentaje", {
    campoValor: "porcentaje",
    etiquetaDataset: "% de descuento",
    tituloGrafico: "Porcentaje de descuento por comercio",
    etiquetaEje: "% de descuento promedio",
    // acá no hace falta: los porcentajes andan todos en el mismo orden de magnitud
    // (10%-30%), no hay barras que desaparezcan como con las cantidades crudas.
    escalaLog: false,
    verbo: "da el mayor descuento en promedio",
    valorDestacado: (c) => `${c.porcentaje}%`,
    formatearValor: (c) => `${c.porcentaje}%`,
  });

  // --- Día con más ofertas ---
  const seccionDia = document.getElementById("ofertas-dia");
  if (seccionDia) {
    const formDia = document.getElementById("ofertas-dia-filtros");
    const botonSemanas = document.getElementById("ofertas-dia-semanas");
    const canvas = document.getElementById("ofertas-dia-grafico");
    const graficoVacio = document.getElementById("ofertas-dia-grafico-vacio");
    const panelFiltros = seccionDia.querySelector(".ofertas-dia-panel:not(.ofertas-dia-panel-grafico)");
    const panelGrafico = seccionDia.querySelector(".ofertas-dia-panel-grafico");
    const resumen = document.getElementById("ofertas-dia-resumen");
    const resumenTexto = resumen ? resumen.querySelector(".resumen-sencillo-texto") : null;
    let grafico = null;
    let numeroPedido = 0;

    // Acá el panel de filtros solo tiene un campo (Comercio) — mucho más bajo que el
    // resto, y copiarle la altura tal cual dejaba el gráfico aplastado a unos 60px.
    // Con un piso mínimo, el gráfico se ve bien igual aunque el panel de al lado sea
    // chico.
    const ALTO_MINIMO_GRAFICO = 460; // igual que Ofertas por comercio (antes 320): barras más altas

    function igualarAltoGrafico() {
      if (!panelFiltros || !panelGrafico) return;
      panelGrafico.style.height = `${Math.max(panelFiltros.offsetHeight, ALTO_MINIMO_GRAFICO)}px`;
      if (grafico) grafico.resize();
    }

    // Logos de los comercios del filtro (tarjetitas con tilde): mismo MAPA_LOGOS que los
    // gráficos. Si un comercio no tiene logo (o no carga) queda el nombre en texto.
    formDia.querySelectorAll("img[data-logo-de]").forEach((img) => {
      const archivo = MAPA_LOGOS[img.dataset.logoDe];
      if (!archivo) return;
      img.onload = () => {
        img.hidden = false;
        img.closest(".logo-check").classList.add("con-logo");
      };
      img.src = `${seccionDia.dataset.urlLogos}${archivo}`;
    });

    // Botón "Solo la última semana": prendido, el gráfico cuenta solo la última semana CON
    // DATOS (los 7 días que terminan en el último día scrapeado, ver api_ofertas_dia) en vez
    // de todo el histórico.
    const soloUltimaSemana = () => botonSemanas.getAttribute("aria-pressed") === "true";
    const fechaCorta = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : "");

    function dibujar(dias, ultimaSemana = false, desde = null, hasta = null) {
      const tituloGrafico = document.getElementById("ofertas-dia-titulo-grafico");
      if (tituloGrafico) {
        tituloGrafico.textContent = ultimaSemana
          ? `Ofertas por día (última semana: ${fechaCorta(desde)} al ${fechaCorta(hasta)})`
          : "Ofertas por día (histórico)";
      }
      if (grafico) {
        grafico.destroy();
        grafico = null;
      }
      const total = dias.reduce((acumulado, d) => acumulado + d.cantidad, 0);
      if (resumen) resumen.hidden = true;
      if (resumenTexto) resumenTexto.replaceChildren();
      if (!total) {
        canvas.hidden = true;
        graficoVacio.hidden = false;
        igualarAltoGrafico();
        return;
      }
      canvas.hidden = false;
      graficoVacio.hidden = true;

      // Misma frase-conclusión que las otras secciones de ofertas: el día líder en palabras.
      if (resumenTexto) {
        const lider = dias.reduce((a, b) => (b.cantidad > a.cantidad ? b : a));
        const dia = document.createElement("strong");
        dia.textContent = lider.dia.toLowerCase();
        const cantidad = document.createElement("strong");
        cantidad.textContent = lider.cantidad.toLocaleString("es-AR");
        if (ultimaSemana) resumenTexto.append("En la última semana, el ", dia, " fue el día con más ofertas: ", cantidad, ".");
        else resumenTexto.append("El ", dia, " es el día con más ofertas: ", cantidad, ".");
        resumen.hidden = false;
      }
      // Tope del eje Y a mano: dejado en automático, Chart.js redondeaba a múltiplos
      // "lindos" (ej. 2000 para un máximo real de 1064) y las barras quedaban con
      // medio gráfico de aire vacío arriba.
      const maximo = Math.max(...dias.map((d) => d.cantidad));
      // Misma estética que los gráficos de "Ofertas por comercio" / "% de descuento":
      // el líder en verde, el resto celeste, barras finas redondeadas y el número arriba.
      grafico = new Chart(canvas, {
        type: "bar",
        data: {
          labels: dias.map((d) => d.dia),
          datasets: [{
            label: "Ofertas",
            data: dias.map((d) => d.cantidad),
            backgroundColor: dias.map((d) => (d.cantidad === maximo ? COLOR_LIDER : COLOR_RESTO)),
            barPercentage: 0.736, // igual que Ofertas por comercio: mismas barras, más juntas (tarjeta más angosta)
            categoryPercentage: 0.9,
            borderRadius: 8,
          }],
        },
        plugins: [pluginValoresSobreBarras(dias, (d) => d.cantidad.toLocaleString("es-AR"))],
        options: {
          responsive: true,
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
            y: {
              title: { display: true, text: "Cantidad de ofertas", font: { size: 14 } },
              ticks: { precision: 0, font: { size: 13 } },
              max: Math.ceil(maximo * 1.1),
            },
            x: {
              ticks: { font: { size: 13 } },
            },
          },
        },
      });
      igualarAltoGrafico();
    }

    function buscar() {
      const pedido = ++numeroPedido;
      const params = new URLSearchParams();
      // Varios comercios marcados -> "?comercio=2,7,11" (ninguno = todos).
      const marcados = [...formDia.querySelectorAll('input[name="comercio"]:checked')].map((c) => c.value);
      if (marcados.length) params.set("comercio", marcados.join(","));
      const ultimaSemana = soloUltimaSemana();
      if (ultimaSemana) params.set("ultima_semana", "1");
      fetch(`${seccionDia.dataset.urlOfertas}?${params.toString()}`)
        .then((r) => r.json())
        .then((datos) => {
          if (pedido === numeroPedido) dibujar(datos.dias, ultimaSemana, datos.desde, datos.hasta);
        });
    }

    formDia.addEventListener("change", buscar);
    botonSemanas.addEventListener("click", () => {
      botonSemanas.setAttribute("aria-pressed", soloUltimaSemana() ? "false" : "true");
      buscar();
    });
    buscar();

    igualarAltoGrafico();
    let temporizadorResize = null;
    window.addEventListener("resize", () => {
      clearTimeout(temporizadorResize);
      temporizadorResize = setTimeout(igualarAltoGrafico, 150);
    });
  }
});
