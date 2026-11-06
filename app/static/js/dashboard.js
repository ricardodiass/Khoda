(() => {
const logoutButton = document.querySelector("#logout-button");
const feedback = document.querySelector("#dashboard-feedback") || document.querySelector("#reports-feedback") || document.querySelector(".feedback");
const updatedAt = document.querySelector("#dashboard-updated-at");

const metricElements = {
    products: document.querySelector("#metric-products"),
    orders: document.querySelector("#metric-orders"),
    active_suppliers: document.querySelector("#metric-active-suppliers"),
    available_stock: document.querySelector("#metric-available-stock"),
};

let summaryRequestInProgress = false;

function getCookie(name) {
    const prefix = `${name}=`;
    const cookie = document.cookie
        .split("; ")
        .find((item) => item.startsWith(prefix));

    return cookie
        ? decodeURIComponent(cookie.slice(prefix.length))
        : null;
}

async function refreshDashboardSummary() {
    if (summaryRequestInProgress || document.hidden) {
        return;
    }

    summaryRequestInProgress = true;

    try {
        const response = await fetch("/dashboard/summary", {
            method: "GET",
            credentials: "same-origin",
            cache: "no-store",
            headers: {
                Accept: "application/json",
            },
        });

        if (response.status === 401) {
            window.location.assign("/");
            return;
        }

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || "Não foi possível atualizar os indicadores."
            );
        }

        for (const [key, element] of Object.entries(metricElements)) {
            const value = Number(data[key]);

            if (element && Number.isFinite(value)) {
                element.textContent = new Intl.NumberFormat("pt-BR").format(
                    value
                );
            }
        }

        if (updatedAt) {
            const time = new Date().toLocaleTimeString("pt-BR", {
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
            });

            updatedAt.textContent = `Atualizado às ${time}`;
        }
    } catch {
        if (updatedAt) {
            updatedAt.textContent = "Atualização indisponível";
        }
    } finally {
        summaryRequestInProgress = false;
    }
}

const hasDashboardMetrics = Object.values(metricElements).some(Boolean);

if (hasDashboardMetrics) {
    refreshDashboardSummary();
    window.setInterval(refreshDashboardSummary, 30_000);

    document.addEventListener("visibilitychange", () => {
        if (!document.hidden) {
            refreshDashboardSummary();
        }
    });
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
})();
