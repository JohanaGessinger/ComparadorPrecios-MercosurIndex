// Menú de usuario del header (desplegable "Hola, X" -> Bienvenido + Salir). Vive en
// base.html, así que se carga en TODAS las páginas; en las de invitado (sin sesión) los
// elementos no existen y esto no hace nada.
document.addEventListener("DOMContentLoaded", () => {
  const boton = document.getElementById("menu-usuario-boton");
  const panel = document.getElementById("menu-usuario-panel");
  if (!boton || !panel) return;

  function abrirCerrar(abierto) {
    panel.hidden = !abierto;
    boton.setAttribute("aria-expanded", abierto);
  }

  boton.addEventListener("click", (e) => {
    e.stopPropagation();
    abrirCerrar(panel.hidden);
  });

  document.addEventListener("click", (e) => {
    if (!panel.hidden && !panel.contains(e.target)) abrirCerrar(false);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") abrirCerrar(false);
  });
});
