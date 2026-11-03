const logoutButton = document.querySelector("#logout-button");
const feedback = document.querySelector("#dashboard-feedback");

function getCookie(name) {
    const prefix = `${name}=`;
    const cookie = document.cookie
        .split("; ")
        .find((item) => item.startsWith(prefix));

    return cookie
        ? decodeURIComponent(cookie.slice(prefix.length))
        : null;
}

logoutButton.addEventListener("click", async () => {
    logoutButton.disabled = true;

    try {
        const csrfToken = getCookie("loja_csrf");

        if (!csrfToken) {
            throw new Error("Token de segurança não encontrado.");
        }

        const response = await fetch("/auth/logout", {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "X-CSRF-Token": csrfToken,
            },
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || "Não foi possível encerrar a sessão."
            );
        }

        window.location.assign("/");
    } catch (error) {
        feedback.textContent = error instanceof Error
            ? error.message
            : "Erro inesperado ao encerrar a sessão.";

        feedback.classList.add("is-visible");
        logoutButton.disabled = false;
    }
});
