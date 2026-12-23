// Buscador en vivo de Gestión de componentes: a medida que se tipea (con una pequeña
// pausa, para no pedirle al servidor letra por letra) o al cambiar la categoría, trae
// de nuevo solo la tabla+paginación (ComponenteMarcaListView con el header de fetch
// devuelve ese pedacito nomás, ver _componente_resultados.html) y la reemplaza, sin
// recargar la página entera. El botón "Buscar" y los links de paginación siguen
// funcionando igual si JS está desactivado (son un <form>/<a> normales).
(function () {
  const formulario = document.getElementById("form-buscador-componentes");
  const contenedor = document.getElementById("componente-resultados");
  const campoTexto = document.getElementById("id-busqueda-componente");
  const selectCategoria = document.getElementById("id-categoria-filtro");
  if (!formulario || !contenedor) return;

  let temporizador = null;

  function buscar() {
    const datos = new URLSearchParams(new FormData(formulario));
    const url = `${window.location.pathname}?${datos.toString()}`;
    fetch(url, { headers: { "X-Requested-With": "fetch" } })
      .then((r) => r.text())
      .then((html) => {
        contenedor.innerHTML = html;
        history.replaceState(null, "", url);
      });
  }

  campoTexto.addEventListener("input", () => {
    clearTimeout(temporizador);
    temporizador = setTimeout(buscar, 350);
  });

  selectCategoria.addEventListener("change", buscar);

  // Click en un link de paginación (adentro del contenedor, que se reemplaza entero) —
  // por delegación, para que siga andando después de cada reemplazo de innerHTML. Ojo:
  // solo paginación, no "Editar"/"Borrar" (esos tienen que navegar normal, no por fetch).
  contenedor.addEventListener("click", (e) => {
    const link = e.target.closest(".paginacion a");
    if (!link) return;
    e.preventDefault();
    clearTimeout(temporizador);
    fetch(link.href, { headers: { "X-Requested-With": "fetch" } })
      .then((r) => r.text())
      .then((html) => {
        contenedor.innerHTML = html;
        history.replaceState(null, "", link.href);
      });
  });

  formulario.addEventListener("submit", (e) => {
    e.preventDefault();
    clearTimeout(temporizador);
    buscar();
  });
})();
