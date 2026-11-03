const loginForm = document.querySelector("#login-form");
const emailInput = document.querySelector("#email");
const passwordInput = document.querySelector("#password");
const togglePassword = document.querySelector("#toggle-password");
const feedback = document.querySelector("#login-feedback");
const submitButton = document.querySelector("#login-submit");

togglePassword.addEventListener("click", () => {
    const isPassword = passwordInput.type === "password";

    passwordInput.type = isPassword ? "text" : "password";
    togglePassword.textContent = isPassword ? "Ocultar" : "Mostrar";
    togglePassword.setAttribute(
        "aria-label",
        isPassword ? "Ocultar senha" : "Mostrar senha"
    );
});

loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    feedback.textContent = "";
    feedback.classList.remove("is-visible");
    submitButton.disabled = true;
    submitButton.querySelector("span:first-child").textContent =
        "Verificando acesso...";

    const credentials = {
        email: emailInput.value.trim(),
        password: passwordInput.value,
    };

    try {
        const response = await fetch("/auth/login", {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify(credentials),
        });

        const data = await response.json();

        if (!response.ok) {
            const message = typeof data.detail === "string"
                ? data.detail
                : "Não foi possível realizar o login. Verifique os dados.";

            throw new Error(message);
        }

        window.location.assign("/dashboard");
    } catch (error) {
        feedback.textContent = error instanceof Error
            ? error.message
            : "Erro inesperado ao conectar com o servidor.";

        feedback.classList.add("is-visible");
    } finally {
        submitButton.disabled = false;
        submitButton.querySelector("span:first-child").textContent =
            "Entrar na plataforma";
    }
});
