// Form de "Modificar candidato" (Gestión): autocompletado de marca (mismo patrón que
// evolución/carrito/panel-promedio), recarga de los tipos conocidos cuando cambia el
// componente, y mostrar/ocultar la "ventanita" de palabra a excluir según si el
// componente cambió de verdad respecto al que tenía el candidato al abrir el form.
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("form-candidato");
  if (!form) return;

  const urlTipos = form.dataset.urlTipos;
  const urlMarcas = form.dataset.urlMarcas;
  const componenteOriginal = form.dataset.componenteOriginal;

  const selectComponente = document.getElementById("id_componente_buscado");
  const selectTipo = document.getElementById("id_tipo");
  const bloquePalabraExcluir = document.getElementById("bloque-palabra-excluir");

  const marcaTexto = document.getElementById("id_marca_texto");
  const marcaId = document.getElementById("id_marca");
  const sugerenciasMarca = document.getElementById("candidato-marca-sugerencias");
  // Puede haber más de un botón "Usar" — cuando la heurística deja varias palabras
  // sobrantes, candidato_form.html arma un chip por cada una (ver sugerencia_marca).
  const botonesUsarSugerencia = document.querySelectorAll(".boton-usar-sugerencia-marca");

  let temporizadorMarca = null;
  let temporizadorTipos = null;

  function recargarTipos() {
    const componenteId = selectComponente.value;
    const tipoActual = selectTipo.value;
    clearTimeout(temporizadorTipos);
    temporizadorTipos = setTimeout(() => {
      if (!componenteId) {
        selectTipo.replaceChildren(new Option("—", ""));
        return;
      }
      fetch(`${urlTipos}?componente=${componenteId}`)
        .then((r) => r.json())
        .then(({ tipos }) => {
          selectTipo.replaceChildren(new Option("—", ""));
          for (const tipo of tipos) {
            const opcion = new Option(tipo.valor, tipo.id);
            // si el tipo que ya tenía el candidato sigue existiendo para el nuevo
            // componente (poco probable si cambió de componente, pero por las dudas),
            // lo deja seleccionado en vez de resetear a "—" siempre.
            if (String(tipo.id) === tipoActual) opcion.selected = true;
            selectTipo.append(opcion);
          }
        });
    }, 150);
  }

  function actualizarBloquePalabraExcluir() {
    const cambio = componenteOriginal && selectComponente.value !== componenteOriginal;
    bloquePalabraExcluir.hidden = !cambio;
  }

  selectComponente.addEventListener("change", () => {
    recargarTipos();
    actualizarBloquePalabraExcluir();
  });

  // Autocompletado de marca — mismo comportamiento que en evolución/carrito: escribir
  // busca, clickear una sugerencia la fija; si no se clickea ninguna, el texto tal cual
  // se manda igual (el form crea la marca sola si no existe, ver CandidatoProductoForm).
  marcaTexto.addEventListener("input", () => {
    marcaId.value = "";
    clearTimeout(temporizadorMarca);
    const texto = marcaTexto.value.trim();
    if (texto.length < 2) {
      sugerenciasMarca.hidden = true;
      return;
    }
    temporizadorMarca = setTimeout(() => {
      fetch(`${urlMarcas}?q=${encodeURIComponent(texto)}`)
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
    if (!e.target.closest(".campo-marca")) sugerenciasMarca.hidden = true;
  });

  // "Usar" (ver sugerencia_marca en candidato_form.html): llena el campo como si el
  // gestor la hubiera escrito a mano — el form la crea sola si todavía no existe como
  // Marca (CandidatoProductoForm.clean()), así que no hace falta resolver acá si
  // matchea una ya cargada o no.
  botonesUsarSugerencia.forEach((boton) => {
    boton.addEventListener("click", () => {
      marcaTexto.value = boton.dataset.sugerencia;
      marcaId.value = "";
      sugerenciasMarca.hidden = true;
      marcaTexto.focus();
    });
  });
});
