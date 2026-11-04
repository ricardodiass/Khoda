const supplierForm = document.querySelector("#supplier-form");
const supplierList = document.querySelector("#supplier-list");
const supplierPanel = document.querySelector("#supplier-form-panel");
const supplierSearch = document.querySelector("#supplier-search");
const supplierStatus = document.querySelector("#supplier-status");
const supplierCount = document.querySelector("#supplier-count");
const supplierFeedback = document.querySelector("#supplier-feedback");
const dashboardFeedback = document.querySelector("#dashboard-feedback");
const saveButton = document.querySelector("#save-supplier-button");
const confirmationOverlay = document.querySelector("#supplier-confirmation");
const confirmationTitle = document.querySelector("#supplier-confirmation-title");
const confirmationMessage = document.querySelector("#supplier-confirmation-message");
const confirmActionButton = document.querySelector("#confirm-supplier-action");
const cancelConfirmationButton = document.querySelector("#cancel-supplier-confirmation");

let pendingSupplier = null;
let pendingSupplierAction = "status";
let confirmationReturnFocus = null;

let suppliers = [];

const fields = {
    name: "#supplier-name",
    document_number: "#supplier-document",
    email: "#supplier-email",
    phone: "#supplier-phone",
    website: "#supplier-website",
    default_lead_time_days: "#supplier-lead-time",
    address: "#supplier-address",
    city: "#supplier-city",
    state: "#supplier-state",
    postal_code: "#supplier-postal-code",
    notes: "#supplier-notes",
};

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
    const headers = {
        ...(options.body ? {"Content-Type": "application/json"} : {}),
        ...options.headers,
    };

    if (["POST", "PATCH", "DELETE"].includes(options.method)) {
        const csrfToken = getCookie("loja_csrf");

        if (!csrfToken) {
            throw new Error("Token de segurança não encontrado.");
        }

        headers["X-CSRF-Token"] = csrfToken;
    }

    const response = await fetch(url, {
        ...options,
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
            message = message
                .map((error) => error.msg)
                .join(" ");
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

function createActionButton(label, action, className = "") {
    const button = document.createElement("button");

    button.type = "button";
    button.textContent = label;
    button.dataset.action = action;
    button.className = className;

    return button;
}

function renderSuppliers() {
    const searchTerm = supplierSearch.value.trim().toLowerCase();

    const filteredSuppliers = suppliers.filter((supplier) => {
        const searchableText = [
            supplier.name,
            supplier.email,
            supplier.phone,
            supplier.city,
            supplier.state,
            supplier.document_number,
        ].filter(Boolean).join(" ").toLowerCase();

        return searchableText.includes(searchTerm);
    });

    supplierList.replaceChildren();

    if (filteredSuppliers.length === 0) {
        const row = document.createElement("tr");
        const cell = document.createElement("td");

        cell.colSpan = 6;
        cell.textContent = suppliers.length === 0
            ? "Nenhum fornecedor cadastrado."
            : "Nenhum fornecedor corresponde à pesquisa.";

        row.append(cell);
        supplierList.append(row);
    }

    filteredSuppliers.forEach((supplier) => {
        const row = document.createElement("tr");

        const nameCell = document.createElement("td");
        const name = document.createElement("strong");
        const documentNumber = document.createElement("small");

        name.textContent = supplier.name;
        documentNumber.textContent = supplier.document_number || "Sem documento";
        nameCell.append(name, documentNumber);

        const contactCell = document.createElement("td");
        const email = document.createElement("div");
        const phone = document.createElement("small");

        email.textContent = supplier.email || "Sem e-mail";
        phone.textContent = supplier.phone || "Sem telefone";
        contactCell.append(email, phone);

        const location = [
            supplier.city,
            supplier.state,
        ].filter(Boolean).join(" / ");

        const leadTime = supplier.default_lead_time_days === null
            ? "Não informado"
            : `${supplier.default_lead_time_days} dias`;

        const statusCell = document.createElement("td");
        const status = document.createElement("span");

        status.textContent = supplier.is_active ? "Ativo" : "Inativo";
        status.className = supplier.is_active
            ? "supplier-status-badge active"
            : "supplier-status-badge inactive";

        statusCell.append(status);

        const actionsCell = document.createElement("td");
        const actions = document.createElement("div");

        actions.className = "supplier-actions";

        const editButton = createActionButton(
            "Editar",
            "edit",
            "supplier-action-button"
        );

        editButton.dataset.id = supplier.id;

        const statusButton = createActionButton(
            supplier.is_active ? "Desativar" : "Reativar",
            "toggle-status",
            "supplier-action-button"
        );

        statusButton.dataset.id = supplier.id;

        const deleteButton = createActionButton(
            "Excluir",
            "delete",
            "supplier-action-button",
        );
        deleteButton.dataset.id = supplier.id;
        deleteButton.classList.add("delete-action-button");

        actions.append(editButton, statusButton, deleteButton);
        actionsCell.append(actions);

        row.append(
            nameCell,
            contactCell,
            createCell(location),
            createCell(leadTime),
            statusCell,
            actionsCell
        );

        supplierList.append(row);
    });

    supplierCount.textContent =
        `${filteredSuppliers.length} fornecedor(es)`;
}

async function loadSuppliers() {
    clearFeedback(dashboardFeedback);
    supplierList.innerHTML = '<tr><td colspan="6">Carregando fornecedores...</td></tr>';

    try {
        const statusFilter = supplierStatus.value;
        const query = new URLSearchParams({limit: "100"});

        if (statusFilter !== "all") {
            query.set("is_active", statusFilter);
        }

        suppliers = await apiRequest(`/suppliers?${query.toString()}`);
        renderSuppliers();
    } catch (error) {
        supplierList.replaceChildren();
        showFeedback(
            dashboardFeedback,
            error.message
        );
        supplierCount.textContent = "Erro ao carregar";
    }
}

function openNewSupplierForm() {
    supplierForm.reset();
    document.querySelector("#supplier-id").value = "";
    document.querySelector("#supplier-form-title").textContent =
        "Novo fornecedor";

    saveButton.textContent = "Salvar fornecedor";
    clearFeedback(supplierFeedback);
    supplierPanel.hidden = false;
    document.querySelector("#supplier-name").focus();
}

function openEditSupplierForm(supplier) {
    supplierForm.reset();

    document.querySelector("#supplier-id").value = supplier.id;
    document.querySelector("#supplier-form-title").textContent =
        "Editar fornecedor";

    saveButton.textContent = "Salvar alterações";

    Object.entries(fields).forEach(([field, selector]) => {
        const element = document.querySelector(selector);
        element.value = supplier[field] ?? "";
    });

    clearFeedback(supplierFeedback);
    supplierPanel.hidden = false;
    document.querySelector("#supplier-name").focus();
}

function closeSupplierForm() {
    supplierPanel.hidden = true;
    supplierForm.reset();
    clearFeedback(supplierFeedback);
}

function buildSupplierPayload() {
    const payload = {};

    Object.entries(fields).forEach(([field, selector]) => {
        const value = document.querySelector(selector).value.trim();

        if (field === "default_lead_time_days") {
            payload[field] = value === "" ? null : Number(value);
        } else if (field === "name") {
            payload[field] = value;
        } else {
            payload[field] = value || null;
        }
    });

    return payload;
}

async function saveSupplier(event) {
    event.preventDefault();
    clearFeedback(supplierFeedback);

    const supplierId = document.querySelector("#supplier-id").value;
    const isEditing = supplierId !== "";

    saveButton.disabled = true;
    saveButton.textContent = "Salvando...";

    try {
        const payload = buildSupplierPayload();

        const url = isEditing
            ? `/suppliers/${supplierId}`
            : "/suppliers";

        const method = isEditing ? "PATCH" : "POST";

        await apiRequest(url, {
            method,
            body: JSON.stringify(payload),
        });

        closeSupplierForm();
        await loadSuppliers();

        showFeedback(
            dashboardFeedback,
            isEditing
                ? "Fornecedor atualizado com sucesso."
                : "Fornecedor cadastrado com sucesso."
        );
    } catch (error) {
        showFeedback(supplierFeedback, error.message);
    } finally {
        saveButton.disabled = false;
        saveButton.textContent = isEditing
            ? "Salvar alterações"
            : "Salvar fornecedor";
    }
}

function openSupplierConfirmation(supplier, action = "status") {
    pendingSupplier = supplier;
    pendingSupplierAction = action;
    confirmationReturnFocus = document.activeElement;

    confirmActionButton.classList.toggle("is-danger", action === "delete");

    if (action === "delete") {
        confirmationTitle.textContent = "Excluir fornecedor permanentemente?";
        confirmationMessage.textContent =
            `${supplier.name} será excluído permanentemente. `
            + "Essa ação não pode ser desfeita. Fornecedores com ofertas "
            + "de produtos associadas não podem ser excluídos.";

        confirmActionButton.textContent = "Excluir fornecedor";
    } else {
        const activating = !supplier.is_active;

        confirmationTitle.textContent = activating
            ? "Reativar fornecedor?"
            : "Desativar fornecedor?";

        confirmationMessage.textContent = activating
            ? `${supplier.name} voltará a aparecer na lista de fornecedores ativos e poderá ser utilizado normalmente.`
            : `${supplier.name} deixará de aparecer na lista de ativos, mas seus dados e histórico serão preservados. Você poderá reativá-lo quando quiser.`;

        confirmActionButton.textContent = activating
            ? "Reativar fornecedor"
            : "Desativar fornecedor";
    }

    confirmationOverlay.hidden = false;
    confirmationOverlay.setAttribute("aria-hidden", "false");
    cancelConfirmationButton.focus();
}

function closeSupplierConfirmation() {
    confirmationOverlay.hidden = true;
    confirmationOverlay.setAttribute("aria-hidden", "true");
    pendingSupplier = null;
    pendingSupplierAction = "status";

    if (confirmationReturnFocus?.isConnected) {
        confirmationReturnFocus.focus();
    }

    confirmationReturnFocus = null;
}

async function confirmSupplierStatus() {
    if (!pendingSupplier) {
        return;
    }

    const supplier = pendingSupplier;
    const action = pendingSupplierAction;
    const activating = !supplier.is_active;

    confirmActionButton.disabled = true;
    confirmActionButton.textContent = action === "delete"
        ? "Excluindo..."
        : activating
            ? "Reativando..."
            : "Desativando...";

    try {
        if (action === "delete") {
            await apiRequest(`/suppliers/${supplier.id}`, {
                method: "DELETE",
            });
        } else {
            await apiRequest(`/suppliers/${supplier.id}`, {
                method: "PATCH",
                body: JSON.stringify({is_active: activating}),
            });
        }

        closeSupplierConfirmation();
        await loadSuppliers();

        const message = action === "delete"
            ? "Fornecedor excluído permanentemente."
            : activating
                ? "Fornecedor reativado com sucesso."
                : "Fornecedor desativado com sucesso.";

        showFeedback(dashboardFeedback, message);
    } catch (error) {
        closeSupplierConfirmation();
        showFeedback(dashboardFeedback, error.message);
    } finally {
        confirmActionButton.disabled = false;
    }
}

function toggleSupplierStatus(supplier) {
    openSupplierConfirmation(supplier);
}

document
    .querySelector("#new-supplier-button")
    .addEventListener("click", openNewSupplierForm);

document
    .querySelector("#close-supplier-form")
    .addEventListener("click", closeSupplierForm);

document
    .querySelector("#cancel-supplier-form")
    .addEventListener("click", closeSupplierForm);

supplierForm.addEventListener("submit", saveSupplier);

supplierSearch.addEventListener("input", renderSuppliers);
supplierStatus.addEventListener("change", loadSuppliers);

supplierList.addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-action]");

    if (!button) {
        return;
    }

    const supplier = suppliers.find(
        (item) => item.id === Number(button.dataset.id)
    );

    if (!supplier) {
        return;
    }

    if (button.dataset.action === "edit") {
        openEditSupplierForm(supplier);
    }

    if (button.dataset.action === "toggle-status") {
        await toggleSupplierStatus(supplier);
        return;
    }

    if (button.dataset.action === "delete") {
        openSupplierConfirmation(supplier, "delete");
    }
});


cancelConfirmationButton.addEventListener(
    "click",
    closeSupplierConfirmation,
);

confirmActionButton.addEventListener(
    "click",
    confirmSupplierStatus,
);

confirmationOverlay.addEventListener("click", (event) => {
    if (event.target === confirmationOverlay) {
        closeSupplierConfirmation();
    }
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !confirmationOverlay.hidden) {
        closeSupplierConfirmation();
    }
});

loadSuppliers();

const logoutButton = document.querySelector("#logout-button");

logoutButton.addEventListener("click", async () => {
    logoutButton.disabled = true;

    try {
        await apiRequest("/auth/logout", {
            method: "POST",
        });

        window.location.assign("/");
    } catch (error) {
        showFeedback(dashboardFeedback, error.message);
        logoutButton.disabled = false;
    }
});
