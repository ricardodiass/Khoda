const inventoryList = document.querySelector("#inventory-list");
const movementList = document.querySelector("#movement-list");
const inventorySearch = document.querySelector("#inventory-search");
const stockFilter = document.querySelector("#inventory-stock-filter");
const inventoryCount = document.querySelector("#inventory-count");
const movementCount = document.querySelector("#movement-count");
const movementPanel = document.querySelector("#movement-panel");
const minimumPanel = document.querySelector("#minimum-panel");
const movementForm = document.querySelector("#movement-form");
const minimumForm = document.querySelector("#minimum-form");
const dashboardFeedback = document.querySelector("#dashboard-feedback");
const movementFeedback = document.querySelector("#movement-feedback");
const minimumFeedback = document.querySelector("#minimum-feedback");
const refreshButton = document.querySelector("#refresh-inventory");
const saveMovementButton = document.querySelector("#save-movement-button");
const saveMinimumButton = document.querySelector("#save-minimum-button");

let inventoryItems = [];
let searchTimeout = null;

const movementLabels = {
    IN: "Entrada",
    OUT: "Saída",
    RETURN: "Devolução",
    ADJUSTMENT_IN: "Ajuste positivo",
    ADJUSTMENT_OUT: "Ajuste negativo",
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
    const method = options.method || "GET";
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
    cell.textContent = content ?? "—";
    return cell;
}

function createBadge(label, active) {
    const badge = document.createElement("span");
    badge.className = active
        ? "supplier-status-badge active"
        : "supplier-status-badge inactive";
    badge.textContent = label;
    return badge;
}

function createActionButton(label, action, variantId) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "supplier-action-button";
    button.textContent = label;
    button.dataset.action = action;
    button.dataset.variantId = variantId;
    return button;
}

function variantLabel(variant) {
    const details = [variant.size, variant.color].filter(Boolean);
    const suffix = details.length ? ` · ${details.join(" / ")}` : "";

    return `${variant.product.name}${suffix} (${variant.sku})`;
}

function renderSummary(summary) {
    document.querySelector("#inventory-total-variants").textContent =
        summary.total_variants.toLocaleString("pt-BR");

    document.querySelector("#inventory-total-on-hand").textContent =
        summary.total_quantity_on_hand.toLocaleString("pt-BR");

    document.querySelector("#inventory-total-available").textContent =
        summary.total_quantity_available.toLocaleString("pt-BR");

    document.querySelector("#inventory-low-stock").textContent =
        summary.low_stock_variants.toLocaleString("pt-BR");
}

function renderInventory(items) {
    inventoryList.replaceChildren();

    if (items.length === 0) {
        const row = document.createElement("tr");
        const cell = createCell(
            "Nenhuma variante de estoque corresponde à pesquisa."
        );
        cell.colSpan = 8;
        row.append(cell);
        inventoryList.append(row);
    }

    items.forEach((item) => {
        const row = document.createElement("tr");
        const variant = item.variant;
        const available = item.quantity_available;
        const isOutOfStock = available <= 0;
        const isLowStock = available <= item.minimum_quantity;

        const productCell = document.createElement("td");
        const productName = document.createElement("strong");
        const productDetails = document.createElement("small");

        productName.textContent = variant.product.name;
        productDetails.textContent = [
            variant.size,
            variant.color,
        ].filter(Boolean).join(" / ") || "Variante padrão";

        productCell.append(productName, productDetails);

        row.append(
            productCell,
            createCell(variant.sku),
            createCell(item.quantity_on_hand.toLocaleString("pt-BR")),
            createCell(item.quantity_reserved.toLocaleString("pt-BR")),
            createCell(available.toLocaleString("pt-BR")),
            createCell(item.minimum_quantity.toLocaleString("pt-BR")),
        );

        const statusCell = document.createElement("td");

        statusCell.append(
            createBadge(
                isOutOfStock
                    ? "Sem estoque"
                    : isLowStock
                        ? "Estoque baixo"
                        : "Normal",
                !isLowStock,
            )
        );

        row.append(statusCell);

        const actionsCell = document.createElement("td");
        const actions = document.createElement("div");
        actions.className = "supplier-actions";

        actions.append(
            createActionButton("Movimentar", "movement", item.variant_id),
            createActionButton("Estoque mínimo", "minimum", item.variant_id),
        );

        actionsCell.append(actions);
        row.append(actionsCell);
        inventoryList.append(row);
    });

    inventoryCount.textContent =
        `${items.length} variante(s) exibida(s)`;
}

function renderMovements(movements) {
    movementList.replaceChildren();

    movementCount.textContent = `${movements.length} registro(s)`;

    if (movements.length === 0) {
        const row = document.createElement("tr");
        const cell = createCell("Nenhuma movimentação registrada.");
        cell.colSpan = 7;
        row.append(cell);
        movementList.append(row);
        return;
    }

    movements.forEach((movement) => {
        const row = document.createElement("tr");
        const date = new Date(movement.created_at);

        const formattedDate = Number.isNaN(date.getTime())
            ? "Data indisponível"
            : new Intl.DateTimeFormat("pt-BR", {
                dateStyle: "short",
                timeStyle: "short",
            }).format(date);

        const typeLabel = movementLabels[movement.movement_type]
            || movement.movement_type;

        const isIncrease = ["IN", "RETURN", "ADJUSTMENT_IN"].includes(
            movement.movement_type
        );

        const typeCell = document.createElement("td");
        typeCell.append(createBadge(typeLabel, isIncrease));

        const quantity = `${isIncrease ? "+" : "-"}${movement.quantity}`;

        row.append(
            createCell(formattedDate),
            createCell(movement.variant.product.name),
            createCell(movement.variant.sku),
            typeCell,
            createCell(quantity),
            createCell(
                movement.created_by_user_id === null
                    ? "Sistema"
                    : `Administrador #${movement.created_by_user_id}`
            ),
            createCell(movement.reason || "—"),
        );

        movementList.append(row);
    });
}

async function loadInventory() {
    refreshButton.disabled = true;

    try {
        const params = new URLSearchParams({
            limit: "100",
        });

        const search = inventorySearch.value.trim();

        if (search) {
            params.set("search", search);
        }

        if (stockFilter.value !== "all") {
            params.set("low_stock", stockFilter.value);
        }

        const [summary, items, movements] = await Promise.all([
            apiRequest("/inventory/summary"),
            apiRequest(`/inventory?${params}`),
            apiRequest("/inventory/movements?limit=100"),
        ]);

        inventoryItems = items;

        renderSummary(summary);
        renderInventory(inventoryItems);
        renderMovements(movements);

        clearFeedback(dashboardFeedback);
    } catch (error) {
        showFeedback(
            dashboardFeedback,
            error instanceof Error
                ? error.message
                : "Não foi possível carregar o estoque.",
        );
    } finally {
        refreshButton.disabled = false;
    }
}

function closePanels() {
    movementPanel.hidden = true;
    minimumPanel.hidden = true;
    clearFeedback(movementFeedback);
    clearFeedback(minimumFeedback);
}

function openMovementForm(item) {
    closePanels();
    movementForm.reset();

    document.querySelector("#movement-variant-id").value = item.variant_id;
    document.querySelector("#movement-variant-label").value =
        variantLabel(item.variant);

    movementPanel.hidden = false;
    movementPanel.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });

    document.querySelector("#movement-type").focus();
}

function openMinimumForm(item) {
    closePanels();
    minimumForm.reset();

    document.querySelector("#minimum-variant-id").value = item.variant_id;
    document.querySelector("#minimum-variant-label").value =
        variantLabel(item.variant);

    document.querySelector("#minimum-quantity").value =
        item.minimum_quantity;

    minimumPanel.hidden = false;
    minimumPanel.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });

    document.querySelector("#minimum-quantity").focus();
}

inventoryList.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");

    if (!button) {
        return;
    }

    const item = inventoryItems.find(
        (entry) => entry.variant_id === Number(button.dataset.variantId)
    );

    if (!item) {
        return;
    }

    if (button.dataset.action === "movement") {
        openMovementForm(item);
    }

    if (button.dataset.action === "minimum") {
        openMinimumForm(item);
    }
});

movementForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFeedback(movementFeedback);

    const variantId = document.querySelector(
        "#movement-variant-id"
    ).value;

    const referenceType = document.querySelector(
        "#movement-reference-type"
    ).value;

    const referenceId = document.querySelector(
        "#movement-reference-id"
    ).value.trim();

    if (Boolean(referenceType) !== Boolean(referenceId)) {
        showFeedback(
            movementFeedback,
            "Informe o tipo e o identificador da referência juntos.",
        );
        return;
    }

    const payload = {
        movement_type: document.querySelector("#movement-type").value,
        quantity: Number(
            document.querySelector("#movement-quantity").value
        ),
        reason: document.querySelector("#movement-reason").value.trim() || null,
        reference_type: referenceType || null,
        reference_id: referenceId ? Number(referenceId) : null,
    };

    saveMovementButton.disabled = true;

    try {
        await apiRequest(`/inventory/${variantId}/movements`, {
            method: "POST",
            body: JSON.stringify(payload),
        });

        closePanels();
        showFeedback(dashboardFeedback, "Movimentação registrada com sucesso.");
        await loadInventory();
    } catch (error) {
        showFeedback(
            movementFeedback,
            error instanceof Error
                ? error.message
                : "Não foi possível registrar a movimentação.",
        );
    } finally {
        saveMovementButton.disabled = false;
    }
});

minimumForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFeedback(minimumFeedback);

    const variantId = document.querySelector(
        "#minimum-variant-id"
    ).value;

    const payload = {
        minimum_quantity: Number(
            document.querySelector("#minimum-quantity").value
        ),
    };

    saveMinimumButton.disabled = true;

    try {
        await apiRequest(`/inventory/${variantId}/minimum`, {
            method: "PATCH",
            body: JSON.stringify(payload),
        });

        closePanels();
        showFeedback(
            dashboardFeedback,
            "Estoque mínimo atualizado com sucesso.",
        );

        await loadInventory();
    } catch (error) {
        showFeedback(
            minimumFeedback,
            error instanceof Error
                ? error.message
                : "Não foi possível atualizar o estoque mínimo.",
        );
    } finally {
        saveMinimumButton.disabled = false;
    }
});

document.querySelectorAll(
    "#close-movement-form, #cancel-movement-form, " +
    "#close-minimum-form, #cancel-minimum-form"
).forEach((button) => {
    button.addEventListener("click", closePanels);
});

inventorySearch.addEventListener("input", () => {
    window.clearTimeout(searchTimeout);
    searchTimeout = window.setTimeout(loadInventory, 300);
});

stockFilter.addEventListener("change", loadInventory);
refreshButton.addEventListener("click", loadInventory);

loadInventory();
