const brandForm = document.querySelector("#brand-form");
const brandList = document.querySelector("#brand-list");
const brandPanel = document.querySelector("#brand-form-panel");
const brandSearch = document.querySelector("#brand-search");
const brandStatus = document.querySelector("#brand-status");
const brandCount = document.querySelector("#brand-count");
const brandFeedback = document.querySelector("#brand-feedback");
const dashboardFeedback = document.querySelector("#dashboard-feedback");
const saveButton = document.querySelector("#save-brand-button");

const confirmationOverlay = document.querySelector("#brand-confirmation");
const confirmationTitle = document.querySelector("#brand-confirmation-title");
const confirmationMessage = document.querySelector("#brand-confirmation-message");
const confirmActionButton = document.querySelector("#confirm-brand-action");
const cancelConfirmationButton = document.querySelector(
    "#cancel-brand-confirmation"
);

let brands = [];
let pendingBrand = null;
let confirmationReturnFocus = null;
let originalBrandName = "";

function getCookie(name) {
    const prefix = `${name}=`;

    const cookie = document.cookie
        .split("; ")
        .find((item) => item.startsWith(prefix));

    return cookie
        ? decodeURIComponent(cookie.slice(prefix.length))
        : null;
}

function showFeedback(element, message) {
    element.textContent = message;
    element.classList.add("is-visible");
}

function clearFeedback(element) {
    element.textContent = "";
    element.classList.remove("is-visible");
}

async function apiRequest(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = {
        ...(options.body ? {"Content-Type": "application/json"} : {}),
        ...options.headers,
    };

    if (["POST", "PATCH", "DELETE"].includes(method)) {
        const csrfToken = getCookie("loja_csrf");

        if (!csrfToken) {
            throw new Error("Token de segurança não encontrado.");
        }

        headers["X-CSRF-Token"] = csrfToken;
    }

    const response = await fetch(url, {
        ...options,
        method,
        headers,
        credentials: "same-origin",
    });

    const responseText = await response.text();
    let data = {};

    if (responseText) {
        try {
            data = JSON.parse(responseText);
        } catch {
            throw new Error("O servidor retornou uma resposta inválida.");
        }
    }

    if (response.status === 401) {
        window.location.assign("/");
        throw new Error("Sua sessão expirou. Entre novamente.");
    }

    if (!response.ok) {
        let message = data.detail || "Não foi possível concluir a operação.";

        if (Array.isArray(message)) {
            message = message.map((error) => error.msg).join(" ");
        }

        throw new Error(message);
    }

    return data;
}

function createCell(content) {
    const cell = document.createElement("td");
    cell.textContent = content || "—";
    return cell;
}

function createActionButton(label, action, brandId) {
    const button = document.createElement("button");

    button.type = "button";
    button.textContent = label;
    button.dataset.action = action;
    button.dataset.id = brandId;
    button.className = "supplier-action-button";

    return button;
}

function formatDate(value) {
    if (!value) {
        return "—";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "—";
    }

    return new Intl.DateTimeFormat("pt-BR", {
        dateStyle: "short",
    }).format(date);
}

function renderBrands() {
    const searchTerm = brandSearch.value.trim().toLocaleLowerCase("pt-BR");
    const statusFilter = brandStatus.value;

    const filteredBrands = brands.filter((brand) => {
        const matchesSearch = [
            brand.name,
            brand.slug,
        ].some((value) => (
            value || ""
        ).toLocaleLowerCase("pt-BR").includes(searchTerm));

        const matchesStatus = statusFilter === "all"
            || String(brand.is_active) === statusFilter;

        return matchesSearch && matchesStatus;
    });

    brandList.replaceChildren();

    if (filteredBrands.length === 0) {
        const row = document.createElement("tr");
        const cell = document.createElement("td");

        cell.colSpan = 5;
        cell.textContent = brands.length === 0
            ? "Nenhuma marca cadastrada."
            : "Nenhuma marca corresponde à pesquisa.";

        row.append(cell);
        brandList.append(row);
    }

    filteredBrands.forEach((brand) => {
        const row = document.createElement("tr");
        const nameCell = document.createElement("td");
        const name = document.createElement("strong");

        name.textContent = brand.name;
        nameCell.append(name);

        const statusCell = document.createElement("td");
        const statusBadge = document.createElement("span");

        statusBadge.textContent = brand.is_active ? "Ativa" : "Inativa";
        statusBadge.className = brand.is_active
            ? "supplier-status-badge active"
            : "supplier-status-badge inactive";

        statusCell.append(statusBadge);

        const actionsCell = document.createElement("td");
        const actions = document.createElement("div");

        actions.className = "supplier-actions";

        actions.append(
            createActionButton("Editar", "edit", brand.id),
            createActionButton(
                brand.is_active ? "Desativar" : "Reativar",
                "toggle-status",
                brand.id
            )
        );

        actionsCell.append(actions);

        row.append(
            nameCell,
            createCell(brand.slug),
            createCell(formatDate(brand.created_at)),
            statusCell,
            actionsCell
        );

        brandList.append(row);
    });

    brandCount.textContent = `${filteredBrands.length} marca(s)`;
}

async function loadBrands() {
    clearFeedback(dashboardFeedback);
    brandList.innerHTML =
        '<tr><td colspan="5">Carregando marcas...</td></tr>';

    try {
        const loadedBrands = [];
        const pageSize = 100;
        let offset = 0;

        while (true) {
            const query = new URLSearchParams({
                limit: String(pageSize),
                offset: String(offset),
            });

            const page = await apiRequest(`/brands?${query.toString()}`);
            loadedBrands.push(...page);

            if (page.length < pageSize) {
                break;
            }

            offset += pageSize;
        }

        brands = loadedBrands;
        renderBrands();
    } catch (error) {
        brandList.replaceChildren();
        showFeedback(dashboardFeedback, error.message);
        brandCount.textContent = "Erro ao carregar";
    }
}

function openNewBrandForm() {
    brandForm.reset();

    document.querySelector("#brand-id").value = "";
    document.querySelector("#brand-form-title").textContent = "Nova marca";

    saveButton.textContent = "Salvar marca";
    originalBrandName = "";

    clearFeedback(brandFeedback);

    brandPanel.hidden = false;
    document.querySelector("#brand-name").focus();
}

function openEditBrandForm(brand) {
    brandForm.reset();

    document.querySelector("#brand-id").value = brand.id;
    document.querySelector("#brand-name").value = brand.name;
    document.querySelector("#brand-form-title").textContent = "Editar marca";

    saveButton.textContent = "Salvar alterações";
    originalBrandName = brand.name;

    clearFeedback(brandFeedback);

    brandPanel.hidden = false;
    document.querySelector("#brand-name").focus();
}

function closeBrandForm() {
    brandPanel.hidden = true;
    brandForm.reset();
    originalBrandName = "";
    clearFeedback(brandFeedback);
}

async function saveBrand(event) {
    event.preventDefault();

    clearFeedback(brandFeedback);

    const brandId = document.querySelector("#brand-id").value;
    const name = document.querySelector("#brand-name").value.trim();
    const isEditing = Boolean(brandId);

    if (!name) {
        showFeedback(brandFeedback, "Informe o nome da marca.");
        return;
    }

    if (isEditing && name === originalBrandName) {
        closeBrandForm();
        showFeedback(dashboardFeedback, "Nenhuma alteração foi necessária.");
        return;
    }

    saveButton.disabled = true;
    saveButton.textContent = "Salvando...";

    try {
        await apiRequest(
            isEditing ? `/brands/${brandId}` : "/brands",
            {
                method: isEditing ? "PATCH" : "POST",
                body: JSON.stringify({name}),
            }
        );

        closeBrandForm();
        await loadBrands();

        showFeedback(
            dashboardFeedback,
            isEditing
                ? "Marca atualizada com sucesso."
                : "Marca cadastrada com sucesso. Sincronização registrada."
        );
    } catch (error) {
        showFeedback(brandFeedback, error.message);
    } finally {
        saveButton.disabled = false;
        saveButton.textContent = brandId
            ? "Salvar alterações"
            : "Salvar marca";
    }
}

function openBrandConfirmation(brand) {
    pendingBrand = brand;
    confirmationReturnFocus = document.activeElement;

    const willDeactivate = brand.is_active;

    confirmationTitle.textContent = willDeactivate
        ? "Desativar marca?"
        : "Reativar marca?";

    confirmationMessage.textContent = willDeactivate
        ? `A marca ${brand.name} ficará indisponível para novos cadastros.`
        : `A marca ${brand.name} voltará a ficar disponível no catálogo.`;

    confirmActionButton.textContent = willDeactivate
        ? "Desativar marca"
        : "Reativar marca";

    confirmActionButton.classList.toggle("is-danger", willDeactivate);

    confirmationOverlay.hidden = false;
    confirmationOverlay.setAttribute("aria-hidden", "false");

    cancelConfirmationButton.focus();
}

function closeBrandConfirmation() {
    confirmationOverlay.hidden = true;
    confirmationOverlay.setAttribute("aria-hidden", "true");
    pendingBrand = null;

    if (confirmationReturnFocus) {
        confirmationReturnFocus.focus();
        confirmationReturnFocus = null;
    }
}

async function confirmBrandAction() {
    if (!pendingBrand) {
        return;
    }

    const brand = pendingBrand;
    const nextStatus = !brand.is_active;

    confirmActionButton.disabled = true;
    confirmActionButton.textContent = "Processando...";

    try {
        await apiRequest(`/brands/${brand.id}`, {
            method: "PATCH",
            body: JSON.stringify({is_active: nextStatus}),
        });

        closeBrandConfirmation();
        await loadBrands();

        showFeedback(
            dashboardFeedback,
            nextStatus
                ? "Marca reativada com sucesso."
                : "Marca desativada com sucesso."
        );
    } catch (error) {
        closeBrandConfirmation();
        showFeedback(dashboardFeedback, error.message);
    } finally {
        confirmActionButton.disabled = false;
        confirmActionButton.textContent = brand.is_active
            ? "Desativar marca"
            : "Reativar marca";
    }
}

document
    .querySelector("#new-brand-button")
    .addEventListener("click", openNewBrandForm);

document
    .querySelector("#close-brand-form")
    .addEventListener("click", closeBrandForm);

document
    .querySelector("#cancel-brand-form")
    .addEventListener("click", closeBrandForm);

brandForm.addEventListener("submit", saveBrand);
brandSearch.addEventListener("input", renderBrands);
brandStatus.addEventListener("change", renderBrands);

brandList.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");

    if (!button) {
        return;
    }

    const brand = brands.find(
        (item) => item.id === Number(button.dataset.id)
    );

    if (!brand) {
        return;
    }

    if (button.dataset.action === "edit") {
        openEditBrandForm(brand);
        return;
    }

    if (button.dataset.action === "toggle-status") {
        openBrandConfirmation(brand);
    }
});

confirmActionButton.addEventListener("click", confirmBrandAction);
cancelConfirmationButton.addEventListener("click", closeBrandConfirmation);

confirmationOverlay.addEventListener("click", (event) => {
    if (event.target === confirmationOverlay) {
        closeBrandConfirmation();
    }
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !confirmationOverlay.hidden) {
        closeBrandConfirmation();
    }

    if (event.key === "Escape" && !brandPanel.hidden) {
        closeBrandForm();
    }
});

document.querySelector("#logout-button").addEventListener(
    "click",
    async (event) => {
        const button = event.currentTarget;
        button.disabled = true;

        try {
            await apiRequest("/auth/logout", {method: "POST"});
            window.location.assign("/");
        } catch (error) {
            showFeedback(dashboardFeedback, error.message);
            button.disabled = false;
        }
    }
);

loadBrands();
