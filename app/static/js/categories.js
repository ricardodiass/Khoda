const categoryForm = document.querySelector("#category-form");
const categoryList = document.querySelector("#category-list");
const categoryPanel = document.querySelector("#category-form-panel");
const categorySearch = document.querySelector("#category-search");
const categoryStatus = document.querySelector("#category-status");
const categoryCount = document.querySelector("#category-count");
const categoryFeedback = document.querySelector("#category-feedback");
const dashboardFeedback = document.querySelector("#dashboard-feedback");
const saveButton = document.querySelector("#save-category-button");
const parentSelect = document.querySelector("#category-parent");

const confirmationOverlay = document.querySelector("#category-confirmation");
const confirmationTitle = document.querySelector("#category-confirmation-title");
const confirmationMessage = document.querySelector("#category-confirmation-message");
const confirmActionButton = document.querySelector("#confirm-category-action");
const cancelConfirmationButton = document.querySelector(
    "#cancel-category-confirmation"
);

let categories = [];
let pendingCategory = null;
let pendingCategoryAction = "status";
let confirmationReturnFocus = null;
let originalParentId = "";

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

function createActionButton(label, action) {
    const button = document.createElement("button");

    button.type = "button";
    button.textContent = label;
    button.dataset.action = action;
    button.className = "supplier-action-button";

    return button;
}

function getCategoryMap() {
    return new Map(categories.map((category) => [category.id, category]));
}

function getCategoryDepth(category, categoryMap) {
    let depth = 0;
    let parentId = category.parent_id;
    const visited = new Set([category.id]);

    while (parentId !== null && parentId !== undefined) {
        if (visited.has(parentId)) {
            break;
        }

        const parent = categoryMap.get(parentId);

        if (!parent) {
            break;
        }

        visited.add(parentId);
        depth += 1;
        parentId = parent.parent_id;
    }

    return depth;
}

function getOrderedCategories() {
    const categoryMap = getCategoryMap();
    const children = new Map();

    categories.forEach((category) => {
        const parentId = categoryMap.has(category.parent_id)
            ? category.parent_id
            : null;

        if (!children.has(parentId)) {
            children.set(parentId, []);
        }

        children.get(parentId).push(category);
    });

    children.forEach((items) => {
        items.sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
    });

    const ordered = [];
    const visited = new Set();

    function visit(parentId) {
        const items = children.get(parentId) || [];

        items.forEach((category) => {
            if (visited.has(category.id)) {
                return;
            }

            visited.add(category.id);
            ordered.push(category);
            visit(category.id);
        });
    }

    visit(null);

    categories.forEach((category) => {
        if (!visited.has(category.id)) {
            visited.add(category.id);
            ordered.push(category);
            visit(category.id);
        }
    });

    return ordered;
}

function getDescendantIds(categoryId) {
    const descendants = new Set();
    const pending = [categoryId];

    while (pending.length > 0) {
        const parentId = pending.pop();

        categories.forEach((category) => {
            if (
                category.parent_id === parentId
                && !descendants.has(category.id)
            ) {
                descendants.add(category.id);
                pending.push(category.id);
            }
        });
    }

    return descendants;
}

function populateParentOptions(excludedCategoryId = null, selectedParentId = null) {
    const categoryMap = getCategoryMap();
    const descendants = excludedCategoryId === null
        ? new Set()
        : getDescendantIds(excludedCategoryId);

    parentSelect.replaceChildren();

    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = "Categoria principal";
    parentSelect.append(placeholder);

    const ordered = getOrderedCategories();

    ordered.forEach((category) => {
        if (
            category.id === excludedCategoryId
            || descendants.has(category.id)
        ) {
            return;
        }

        if (!category.is_active && category.id !== selectedParentId) {
            return;
        }

        const option = document.createElement("option");
        const depth = getCategoryDepth(category, categoryMap);

        option.value = category.id;
        option.textContent =
            `${"— ".repeat(depth)}${category.name}`;

        if (!category.is_active) {
            option.textContent += " (inativa)";
        }

        parentSelect.append(option);
    });

    parentSelect.value = selectedParentId === null
        ? ""
        : String(selectedParentId);
}

function renderCategories() {
    const categoryMap = getCategoryMap();
    const searchTerm = categorySearch.value.trim().toLowerCase();
    const statusFilter = categoryStatus.value;

    const filteredCategories = getOrderedCategories().filter((category) => {
        const parent = categoryMap.get(category.parent_id);

        const searchableText = [
            category.name,
            category.description,
            parent?.name,
        ].filter(Boolean).join(" ").toLowerCase();

        const matchesSearch = searchableText.includes(searchTerm);
        const matchesStatus = statusFilter === "all"
            || String(category.is_active) === statusFilter;

        return matchesSearch && matchesStatus;
    });

    categoryList.replaceChildren();

    if (filteredCategories.length === 0) {
        const row = document.createElement("tr");
        const cell = document.createElement("td");

        cell.colSpan = 5;
        cell.textContent = categories.length === 0
            ? "Nenhuma categoria cadastrada."
            : "Nenhuma categoria corresponde à pesquisa.";

        row.append(cell);
        categoryList.append(row);
    }

    filteredCategories.forEach((category) => {
        const row = document.createElement("tr");
        const categoryCell = document.createElement("td");
        const categoryName = document.createElement("strong");

        const depth = getCategoryDepth(category, categoryMap);
        categoryName.textContent = category.name;
        categoryName.style.paddingLeft = `${depth * 18}px`;

        categoryCell.append(categoryName);

        const parent = categoryMap.get(category.parent_id);

        const statusCell = document.createElement("td");
        const statusBadge = document.createElement("span");

        statusBadge.textContent = category.is_active ? "Ativa" : "Inativa";
        statusBadge.className = category.is_active
            ? "supplier-status-badge active"
            : "supplier-status-badge inactive";

        statusCell.append(statusBadge);

        const actionsCell = document.createElement("td");
        const actions = document.createElement("div");

        actions.className = "supplier-actions";

        const editButton = createActionButton("Editar", "edit");
        editButton.dataset.id = category.id;

        const statusButton = createActionButton(
            category.is_active ? "Desativar" : "Reativar",
            "toggle-status"
        );
        statusButton.dataset.id = category.id;

        const deleteButton = createActionButton(
            "Excluir",
            "delete"
        );
        deleteButton.dataset.id = category.id;
        deleteButton.classList.add("delete-action-button");

        actions.append(editButton, statusButton, deleteButton);
        actionsCell.append(actions);

        row.append(
            categoryCell,
            createCell(category.description),
            createCell(parent?.name || "Principal"),
            statusCell,
            actionsCell
        );

        categoryList.append(row);
    });

    categoryCount.textContent =
        `${filteredCategories.length} categoria(s)`;
}

async function loadCategories() {
    clearFeedback(dashboardFeedback);

    categoryList.innerHTML =
        '<tr><td colspan="5">Carregando categorias...</td></tr>';

    try {
        const loadedCategories = [];
        const pageSize = 100;
        let offset = 0;

        while (true) {
            const query = new URLSearchParams({
                limit: String(pageSize),
                offset: String(offset),
            });

            const page = await apiRequest(`/categories?${query.toString()}`);

            loadedCategories.push(...page);

            if (page.length < pageSize) {
                break;
            }

            offset += pageSize;
        }

        categories = loadedCategories;
        renderCategories();
    } catch (error) {
        categoryList.replaceChildren();

        showFeedback(dashboardFeedback, error.message);
        categoryCount.textContent = "Erro ao carregar";
    }
}

function openNewCategoryForm() {
    categoryForm.reset();

    document.querySelector("#category-id").value = "";
    document.querySelector("#category-form-title").textContent =
        "Nova categoria";

    saveButton.textContent = "Salvar categoria";
    originalParentId = "";

    populateParentOptions();
    clearFeedback(categoryFeedback);

    categoryPanel.hidden = false;
    document.querySelector("#category-name").focus();
}

function openEditCategoryForm(category) {
    categoryForm.reset();

    document.querySelector("#category-id").value = category.id;
    document.querySelector("#category-name").value = category.name;
    document.querySelector("#category-description").value =
        category.description || "";

    document.querySelector("#category-form-title").textContent =
        "Editar categoria";

    saveButton.textContent = "Salvar alterações";
    originalParentId = category.parent_id === null
        ? ""
        : String(category.parent_id);

    populateParentOptions(category.id, category.parent_id);

    clearFeedback(categoryFeedback);

    categoryPanel.hidden = false;
    document.querySelector("#category-name").focus();
}

function closeCategoryForm() {
    categoryPanel.hidden = true;
    categoryForm.reset();
    clearFeedback(categoryFeedback);
}

async function saveCategory(event) {
    event.preventDefault();

    clearFeedback(categoryFeedback);
    saveButton.disabled = true;
    saveButton.textContent = "Salvando...";

    const categoryId = document.querySelector("#category-id").value;
    const selectedParentId = parentSelect.value;

    const payload = {
        name: document.querySelector("#category-name").value.trim(),
        description: document.querySelector("#category-description").value.trim()
            || null,
    };

    if (!categoryId || selectedParentId !== originalParentId) {
        payload.parent_id = selectedParentId
            ? Number(selectedParentId)
            : null;
    }

    try {
        const isEditing = Boolean(categoryId);

        await apiRequest(
            isEditing
                ? `/categories/${categoryId}`
                : "/categories",
            {
                method: isEditing ? "PATCH" : "POST",
                body: JSON.stringify(payload),
            }
        );

        closeCategoryForm();
        await loadCategories();

        showFeedback(
            dashboardFeedback,
            isEditing
                ? "Categoria atualizada com sucesso."
                : "Categoria cadastrada com sucesso."
        );
    } catch (error) {
        showFeedback(categoryFeedback, error.message);
    } finally {
        saveButton.disabled = false;
        saveButton.textContent = categoryId
            ? "Salvar alterações"
            : "Salvar categoria";
    }
}

function openCategoryConfirmation(category, action = "status") {
    pendingCategory = category;
    pendingCategoryAction = action;
    confirmationReturnFocus = document.activeElement;

    confirmActionButton.classList.toggle("is-danger", action === "delete");

    if (action === "delete") {
        confirmationTitle.textContent = "Excluir categoria permanentemente?";
        confirmationMessage.textContent =
            `${category.name} será excluída permanentemente. `
            + "Essa ação não pode ser desfeita. Categorias com produtos, "
            + "subcategorias ou histórico de sincronização não podem ser "
            + "excluídas. Nesses casos, desative a categoria para preservar "
            + "os vínculos e o histórico.";

        confirmActionButton.textContent = "Excluir categoria";
    } else {
        const willDeactivate = category.is_active;

        confirmationTitle.textContent = willDeactivate
            ? "Desativar categoria?"
            : "Reativar categoria?";

        confirmationMessage.textContent = willDeactivate
            ? "A categoria deixará de ficar disponível para novos cadastros. Seus dados serão preservados."
            : "A categoria voltará a ficar disponível para utilização.";

        confirmActionButton.textContent = willDeactivate
            ? "Desativar categoria"
            : "Reativar categoria";
    }

    confirmationOverlay.hidden = false;
    confirmationOverlay.setAttribute("aria-hidden", "false");

    cancelConfirmationButton.focus();
}

function closeCategoryConfirmation() {
    confirmationOverlay.hidden = true;
    confirmationOverlay.setAttribute("aria-hidden", "true");
    pendingCategory = null;
    pendingCategoryAction = "status";

    if (confirmationReturnFocus) {
        confirmationReturnFocus.focus();
        confirmationReturnFocus = null;
    }
}

async function confirmCategoryAction() {
    if (!pendingCategory) {
        return;
    }

    const category = pendingCategory;
    const action = pendingCategoryAction;

    confirmActionButton.disabled = true;
    confirmActionButton.textContent = "Processando...";

    try {
        if (action === "delete") {
            await apiRequest(`/categories/${category.id}`, {
                method: "DELETE",
            });
        } else {
            await apiRequest(`/categories/${category.id}`, {
                method: "PATCH",
                body: JSON.stringify({
                    is_active: !category.is_active,
                }),
            });
        }

        closeCategoryConfirmation();
        await loadCategories();

        const message = action === "delete"
            ? "Categoria excluída permanentemente."
            : category.is_active
                ? "Categoria desativada com sucesso."
                : "Categoria reativada com sucesso.";

        showFeedback(dashboardFeedback, message);
    } catch (error) {
        closeCategoryConfirmation();
        showFeedback(dashboardFeedback, error.message);
    } finally {
        confirmActionButton.disabled = false;
        confirmActionButton.textContent = action === "delete"
            ? "Excluir categoria"
            : category.is_active
                ? "Desativar categoria"
                : "Reativar categoria";
    }
}

document
    .querySelector("#new-category-button")
    .addEventListener("click", openNewCategoryForm);

document
    .querySelector("#close-category-form")
    .addEventListener("click", closeCategoryForm);

document
    .querySelector("#cancel-category-form")
    .addEventListener("click", closeCategoryForm);

categoryForm.addEventListener("submit", saveCategory);

categorySearch.addEventListener("input", renderCategories);
categoryStatus.addEventListener("change", renderCategories);

categoryList.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");

    if (!button) {
        return;
    }

    const category = categories.find(
        (item) => item.id === Number(button.dataset.id)
    );

    if (!category) {
        return;
    }

    if (button.dataset.action === "edit") {
        openEditCategoryForm(category);
        return;
    }

    if (button.dataset.action === "toggle-status") {
        openCategoryConfirmation(category);
        return;
    }

    if (button.dataset.action === "delete") {
        openCategoryConfirmation(category, "delete");
    }
});

confirmActionButton.addEventListener("click", confirmCategoryAction);
cancelConfirmationButton.addEventListener(
    "click",
    closeCategoryConfirmation
);

confirmationOverlay.addEventListener("click", (event) => {
    if (event.target === confirmationOverlay) {
        closeCategoryConfirmation();
    }
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !confirmationOverlay.hidden) {
        closeCategoryConfirmation();
    }
});

document.querySelector("#logout-button").addEventListener(
    "click",
    async (event) => {
        const button = event.currentTarget;
        button.disabled = true;

        try {
            await apiRequest("/auth/logout", {
                method: "POST",
            });

            window.location.assign("/");
        } catch (error) {
            showFeedback(dashboardFeedback, error.message);
            button.disabled = false;
        }
    }
);

loadCategories();
