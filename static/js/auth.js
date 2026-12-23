// Pantallas de login/registro: botón de "mostrar/ocultar contraseña" en cada campo de tipo password.
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".auth-mostrar-pass").forEach((boton) => {
    const campo = boton.closest(".auth-input-wrap").querySelector("input");
    if (!campo) return;
    boton.addEventListener("click", () => {
      const oculto = campo.type === "password";
      campo.type = oculto ? "text" : "password";
      boton.textContent = oculto ? "🙈" : "👁";
      boton.setAttribute("aria-label", oculto ? "Ocultar contraseña" : "Mostrar contraseña");
    });
  });
});
