// Marca con color las filas de candidatos cuyo producto ya se abrió (link "Nombre
// crudo" -> url_origen, target=_blank), para que el gestor no pierda el hilo al volver
// de la otra pestaña. Se guarda en localStorage (por navegador, no por servidor) la
// lista de pk ya visitados; no hace falta limpiarla nunca: un candidato aprobado o
// descartado sale de "pendientes" y no vuelve a aparecer en esta tabla.
(function () {
  const CLAVE = "candidatos_vistos";

  function leerVistos() {
    try {
      return new Set(JSON.parse(localStorage.getItem(CLAVE)) || []);
    } catch {
      return new Set();
    }
  }

  function guardarVisto(pk) {
    const vistos = leerVistos();
    vistos.add(pk);
    try {
      localStorage.setItem(CLAVE, JSON.stringify([...vistos]));
    } catch {
      // localStorage lleno o bloqueado (navegación privada) — no es crítico, se sigue sin marcar.
    }
  }

  const vistos = leerVistos();
  document.querySelectorAll("tr[data-pk]").forEach((fila) => {
    if (vistos.has(fila.dataset.pk)) {
      fila.classList.add("fila-vista");
    }
  });

  document.querySelectorAll("a.enlace-producto").forEach((enlace) => {
    enlace.addEventListener("click", () => {
      const fila = enlace.closest("tr[data-pk]");
      if (!fila) return;
      guardarVisto(fila.dataset.pk);
      fila.classList.add("fila-vista");
    });
  });
})();

// Edición directo en la fila (Componente/Marca/Tipo/Cantidad/Unidad) — antes había que
// entrar a "Modificar" (página aparte) para cada candidato. Todo por delegación de
// eventos en el <tbody> en vez de un listener por fila (son hasta 25 filas por página,
// no vale la pena repetir el armado 25 veces).
(function () {
  const cuerpo = document.getElementById("cuerpo-candidatos");
  if (!cuerpo) return;

  const urlTipos = cuerpo.dataset.urlTipos;

  function obtenerCookie(nombre) {
    const match = document.cookie.match(`(?:^|; )${nombre}=([^;]*)`);
    return match ? decodeURIComponent(match[1]) : "";
  }
  const csrftoken = obtenerCookie("csrftoken");

  function actualizarVentanitaPalabra(fila) {
    const select = fila.querySelector(".fila-componente");
    const bloque = fila.querySelector(".fila-palabra-excluir");
    const cambio = select.value !== fila.dataset.componenteOriginal;
    bloque.hidden = !cambio;
    if (!cambio) bloque.querySelector(".fila-palabra-excluir-texto").value = "";
  }

  // Tipo es un campo de texto con sugerencias (<datalist>): al cambiar el componente se
  // vacía (el tipo de antes era de otro componente) y se cargan los tipos del nuevo.
  function recargarTipo(fila) {
    const componenteId = fila.querySelector(".fila-componente").value;
    const campoTipo = fila.querySelector(".fila-tipo");
    const listaTipos = document.getElementById(campoTipo.getAttribute("list"));
    campoTipo.value = "";
    listaTipos.replaceChildren();
    if (!componenteId) return;
    fetch(`${urlTipos}?componente=${componenteId}`)
      .then((r) => r.json())
      .then(({ tipos }) => {
        for (const tipo of tipos) {
          const opcion = document.createElement("option");
          opcion.value = tipo.valor;
          listaTipos.append(opcion);
        }
      });
  }

  cuerpo.addEventListener("change", (e) => {
    if (!e.target.matches(".fila-componente")) return;
    const fila = e.target.closest("tr[data-pk]");
    recargarTipo(fila);
    actualizarVentanitaPalabra(fila);
  });

  function guardarFila(fila) {
    const pk = fila.dataset.pk;
    const estado = fila.querySelector(".fila-guardar-estado");
    const boton = fila.querySelector(".fila-guardar");

    const datos = new URLSearchParams();
    datos.set("csrfmiddlewaretoken", csrftoken);
    datos.set("componente_buscado", fila.querySelector(".fila-componente").value);
    datos.set("marca_texto", fila.querySelector(".fila-marca-texto").value.trim());
    // El tipo viaja como texto: el servidor usa el que ya existe con ese nombre en el
    // componente, o lo crea si es nuevo (CandidatoProductoForm.tipo_texto).
    datos.set("tipo", "");
    datos.set("tipo_texto", fila.querySelector(".fila-tipo").value.trim());
    datos.set("cantidad_referencia", fila.querySelector(".fila-cantidad").value);
    datos.set("unidad_medida", fila.querySelector(".fila-unidad").value);
    // disponible/en_oferta no tienen campo en la fila (checkboxes, raro tocarlos acá) —
    // se mandan tal cual estaban, para no perderlos: un checkbox ausente en el POST
    // Django lo interpreta como False, así que si estaban en True hay que mandar "on".
    if (fila.dataset.disponible === "true") datos.set("disponible", "on");
    if (fila.dataset.enOferta === "true") datos.set("en_oferta", "on");
    const bloquePalabra = fila.querySelector(".fila-palabra-excluir");
    if (bloquePalabra && !bloquePalabra.hidden) {
      datos.set("palabra_excluir", bloquePalabra.querySelector(".fila-palabra-excluir-texto").value.trim());
    }

    boton.disabled = true;
    estado.textContent = "Guardando…";
    estado.className = "fila-guardar-estado";

    fetch(fila.dataset.urlEditar, {
      method: "POST",
      headers: { "X-CSRFToken": csrftoken, "X-Requested-With": "fetch", "Content-Type": "application/x-www-form-urlencoded" },
      body: datos.toString(),
    })
      .then((r) => r.json().then((cuerpo) => ({ ok: r.ok, cuerpo })))
      .then(({ ok, cuerpo }) => {
        boton.disabled = false;
        if (ok && cuerpo.ok) {
          estado.textContent = "Guardado ✓";
          estado.className = "fila-guardar-estado fila-guardar-estado-ok";
          fila.dataset.componenteOriginal = fila.querySelector(".fila-componente").value;
          actualizarVentanitaPalabra(fila);
        } else {
          const primerError = cuerpo.errores ? Object.values(cuerpo.errores)[0]?.[0]?.message : null;
          estado.textContent = primerError || "No se pudo guardar.";
          estado.className = "fila-guardar-estado fila-guardar-estado-error";
        }
      })
      .catch(() => {
        boton.disabled = false;
        estado.textContent = "Error de conexión.";
        estado.className = "fila-guardar-estado fila-guardar-estado-error";
      });
  }

  cuerpo.addEventListener("click", (e) => {
    const boton = e.target.closest(".fila-guardar");
    if (!boton) return;
    guardarFila(boton.closest("tr[data-pk]"));
  });
})();
