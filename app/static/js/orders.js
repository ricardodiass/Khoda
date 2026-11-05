const ordersList = document.querySelector("#orders-list");
const ordersSearch = document.querySelector("#orders-search");
const ordersStatusFilter = document.querySelector("#orders-status-filter");
const ordersFeedback = document.querySelector("#orders-feedback");
const ordersResultsCount = document.querySelector("#orders-results-count");
const ordersEmptyState = document.querySelector("#orders-empty-state");
const refreshOrdersButton = document.querySelector("#refresh-orders");

const detailsPanel = document.querySelector("#order-details-panel");
const detailsTitle = document.querySelector("#order-details-title");
const detailsContent = document.querySelector("#order-details-content");
const closeDetailsButton = document.querySelector("#close-order-details");

const statusForm = document.querySelector("#order-status-form");
const newStatusSelect = document.querySelector("#order-new-status");
const statusReason = document.querySelector("#order-status-reason");
const statusFeedback = document.querySelector("#order-status-feedback");
const saveStatusButton = document.querySelector("#save-order-status");
const cancelStatusButton = document.querySelector("#cancel-order-status");

const PAGE_SIZE = 50;

const statusLabels = {
    PENDING: "Pendente",
    CONFIRMED: "Confirmado",
    PROCESSING: "Em preparação",
    SHIPPED: "Enviado",
    DELIVERED: "Entregue",
    CANCELLED: "Cancelado",
};

const paymentLabels = {
    PENDING: "Pendente",
    PAID: "Pago",
    FAILED: "Falhou",
    REFUNDED: "Reembolsado",
};

const allowedTransitions = {
    PENDING: ["CONFIRMED", "CANCELLED"],
    CONFIRMED: ["PROCESSING", "CANCELLED"],
    PROCESSING: ["SHIPPED", "CANCELLED"],
    SHIPPED: ["DELIVERED"],
    DELIVERED: [],
    CANCELLED: [],
};

let currentPage = 1;
let pageOrders = [];
let hasNextPage = false;
let currentOrder = null;
let searchTimeout = null;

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
        ...(options.body ? { "Content-Type": "application/json" } : {}),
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
            message = message.map((item) => item.msg).join(" ");
        }

        throw new Error(message);
    }

    return data;
}

function createElement(tag, className, text) {
    const element = document.createElement(tag);

    if (className) {
        element.className = className;
    }

    if (text !== undefined && text !== null) {
        element.textContent = String(text);
    }

    return element;
}

function createCell(value) {
    return createElement("td", "", value ?? "—");
}

function formatCurrency(value) {
    return Number(value || 0).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL",
    });
}

function formatDate(value) {
    if (!value) {
        return "—";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "Data indisponível";
    }

    return new Intl.DateTimeFormat("pt-BR", {
        dateStyle: "short",
        timeStyle: "short",
    }).format(date);
}

function getStatusBadge(status, payment = false) {
    const labels = payment ? paymentLabels : statusLabels;
    const badge = createElement(
        "span",
        `supplier-status-badge order-status-badge status-${String(status).toLowerCase()}`,
        labels[status] || status,
    );

    return badge;
}

function getRecipient(order) {
    const address = order.addresses?.find(
        (item) => item.address_type === "SHIPPING",
    ) || order.addresses?.[0];

    if (address?.recipient_name) {
        return address.recipient_name;
    }

    return order.customer_id
        ? `Cliente #${order.customer_id}`
        : "Venda sem cadastro";
}

function renderPagination() {
    paginationContainer.replaceChildren();

    const previous = createElement(
        "button",
        "secondary-button",
        "Anterior",
    );
    previous.type = "button";
    previous.disabled = currentPage === 1;
    previous.addEventListener("click", () => {
        if (currentPage > 1) {
            currentPage -= 1;
            loadOrders();
        }
    });

    const pageLabel = createElement(
        "span",
        "",
        `Página ${currentPage}`,
    );

    const next = createElement(
        "button",
        "secondary-button",
        "Próxima",
    );
    next.type = "button";
    next.disabled = !hasNextPage;
    next.addEventListener("click", () => {
        if (hasNextPage) {
            currentPage += 1;
            loadOrders();
        }
    });

    paginationContainer.append(previous, pageLabel, next);
}

function renderOrders() {
    ordersList.replaceChildren();

    const term = ordersSearch.value.trim().toLocaleLowerCase("pt-BR");

    const filteredOrders = pageOrders.filter((order) => {
        if (!term) {
            return true;
        }

        const searchable = [
            order.order_number,
            getRecipient(order),
            order.customer_id,
            statusLabels[order.status],
            paymentLabels[order.payment_status],
        ].join(" ").toLocaleLowerCase("pt-BR");

        return searchable.includes(term);
    });

    filteredOrders.forEach((order) => {
        const row = document.createElement("tr");

        const numberCell = document.createElement("td");
        const number = createElement("strong", "", order.order_number);
        const identifier = createElement("small", "", `ID #${order.id}`);
        numberCell.append(number, identifier);

        const statusCell = document.createElement("td");
        statusCell.append(getStatusBadge(order.status));

        const paymentCell = document.createElement("td");
        paymentCell.append(getStatusBadge(order.payment_status, true));

        const actionsCell = document.createElement("td");
        const detailsButton = createElement(
            "button",
            "supplier-action-button",
            "Detalhes",
        );
        detailsButton.type = "button";
        detailsButton.dataset.orderId = order.id;
        actionsCell.append(detailsButton);

        row.append(
            numberCell,
            createCell(getRecipient(order)),
            createCell(formatDate(order.created_at)),
            statusCell,
            paymentCell,
            createCell(formatCurrency(order.total_amount)),
            actionsCell,
        );

        ordersList.append(row);
    });

    ordersEmptyState.hidden = filteredOrders.length > 0;
    ordersResultsCount.textContent =
        `${filteredOrders.length} pedido(s) exibido(s)`;

    renderPagination();
}

async function loadOrders() {
    refreshOrdersButton.disabled = true;
    clearFeedback(ordersFeedback);

    try {
        const params = new URLSearchParams({
            offset: String((currentPage - 1) * PAGE_SIZE),
            limit: String(PAGE_SIZE + 1),
        });

        if (ordersStatusFilter.value !== "all") {
            params.set("status", ordersStatusFilter.value);
        }

        const result = await apiRequest(`/orders?${params}`);
        hasNextPage = result.length > PAGE_SIZE;
        pageOrders = result.slice(0, PAGE_SIZE);

        renderOrders();
    } catch (error) {
        showFeedback(
            ordersFeedback,
            error instanceof Error
                ? error.message
                : "Não foi possível carregar os pedidos.",
        );
    } finally {
        refreshOrdersButton.disabled = false;
    }
}

function addDetailCard(container, label, value) {
    const card = createElement("div", "order-detail-card");
    card.append(
        createElement("span", "order-detail-label", label),
        createElement("strong", "order-detail-value", value ?? "—"),
    );
    container.append(card);
}

function renderOrderItems(order) {
    const section = createElement("section", "order-detail-section");
    section.append(createElement("h3", "", "Produtos do pedido"));

    const wrapper = createElement("div", "supplier-table-scroll");
    const table = createElement("table", "supplier-table orders-items-table");
    const head = document.createElement("thead");
    const headerRow = document.createElement("tr");

    [
        "Produto",
        "SKU",
        "Tamanho / Cor",
        "Quantidade",
        "Valor unitário",
        "Subtotal",
    ].forEach((label) => {
        headerRow.append(createElement("th", "", label));
    });

    head.append(headerRow);
    table.append(head);

    const body = document.createElement("tbody");

    order.items.forEach((item) => {
        const row = document.createElement("tr");
        const variation = [
            item.size_snapshot,
            item.color_snapshot,
        ].filter(Boolean).join(" / ");

        row.append(
            createCell(item.product_name_snapshot),
            createCell(item.sku_snapshot),
            createCell(variation || "—"),
            createCell(item.quantity),
            createCell(formatCurrency(item.unit_price)),
            createCell(formatCurrency(item.subtotal)),
        );

        body.append(row);
    });

    table.append(body);
    wrapper.append(table);
    section.append(wrapper);

    const totals = createElement("div", "order-detail-totals");

    [
        ["Subtotal", formatCurrency(order.subtotal)],
        ["Desconto", formatCurrency(order.discount_amount)],
        ["Frete", formatCurrency(order.shipping_amount)],
        ["Total", formatCurrency(order.total_amount)],
    ].forEach(([label, value]) => {
        addDetailCard(totals, label, value);
    });

    section.append(totals);
    return section;
}

function renderOrderAddresses(order) {
    const section = createElement("section", "order-detail-section");
    section.append(createElement("h3", "", "Endereços"));

    if (!order.addresses.length) {
        section.append(createElement("p", "order-detail-muted", "Nenhum endereço registrado."));
        return section;
    }

    const grid = createElement("div", "order-address-grid");

    order.addresses.forEach((address) => {
        const card = createElement("article", "order-address-card");
        const title = address.address_type === "SHIPPING"
            ? "Entrega"
            : "Cobrança";

        card.append(
            createElement("h4", "", title),
            createElement("strong", "", address.recipient_name),
            createElement(
                "p",
                "",
                `${address.street}, ${address.number}${address.complement ? `, ${address.complement}` : ""}`,
            ),
            createElement(
                "p",
                "",
                `${address.neighborhood} · ${address.city}/${address.state}`,
            ),
            createElement("p", "", `CEP ${address.postal_code}`),
        );

        grid.append(card);
    });

    section.append(grid);
    return section;
}

function renderOrderHistory(order) {
    const section = createElement("section", "order-detail-section");
    section.append(createElement("h3", "", "Histórico de status"));

    const list = createElement("div", "order-history-list");

    order.status_history.forEach((entry) => {
        const item = createElement("article", "order-history-item");
        const heading = createElement("div", "order-history-heading");

        heading.append(
            getStatusBadge(entry.new_status),
            createElement("time", "", formatDate(entry.created_at)),
        );

        item.append(
            heading,
            createElement(
                "p",
                "",
                entry.reason || "Status atualizado sem justificativa.",
            ),
            createElement(
                "small",
                "",
                entry.changed_by_user_id === null
                    ? "Sistema"
                    : `Administrador #${entry.changed_by_user_id}`,
            ),
        );

        list.append(item);
    });

    section.append(list);
    return section;
}

function renderOrderDetails(order) {
    detailsContent.replaceChildren();

    const summary = createElement("div", "order-detail-grid");

    addDetailCard(summary, "Número", order.order_number);
    addDetailCard(summary, "Criado em", formatDate(order.created_at));
    addDetailCard(summary, "Status", statusLabels[order.status]);
    addDetailCard(summary, "Pagamento", paymentLabels[order.payment_status]);

    detailsContent.append(
        summary,
        renderOrderItems(order),
        renderOrderAddresses(order),
    );

    if (order.notes) {
        const notes = createElement("section", "order-detail-section");
        notes.append(
            createElement("h3", "", "Observações"),
            createElement("p", "order-detail-notes", order.notes),
        );
        detailsContent.append(notes);
    }

    detailsContent.append(renderOrderHistory(order));

    detailsTitle.textContent = `Pedido ${order.order_number}`;

    const transitions = allowedTransitions[order.status] || [];
    newStatusSelect.replaceChildren(
        createElement("option", "", "Selecione um status"),
    );
    newStatusSelect.options[0].value = "";

    transitions.forEach((status) => {
        const option = createElement(
            "option",
            "",
            statusLabels[status],
        );
        option.value = status;
        newStatusSelect.append(option);
    });

    statusForm.reset();
    statusForm.hidden = transitions.length === 0;
    clearFeedback(statusFeedback);

    detailsPanel.hidden = false;
    detailsPanel.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });
}

async function openOrderDetails(orderId) {
    clearFeedback(ordersFeedback);

    try {
        currentOrder = await apiRequest(`/orders/${orderId}`);
        renderOrderDetails(currentOrder);
    } catch (error) {
        showFeedback(
            ordersFeedback,
            error instanceof Error
                ? error.message
                : "Não foi possível carregar os detalhes do pedido.",
        );
    }
}

async function updateOrderStatus(event) {
    event.preventDefault();
    clearFeedback(statusFeedback);

    if (!currentOrder) {
        return;
    }

    const newStatus = newStatusSelect.value;

    if (!newStatus) {
        showFeedback(statusFeedback, "Selecione o novo status.");
        return;
    }

    if (
        newStatus === "CANCELLED"
        && !window.confirm(
            "Confirma o cancelamento deste pedido? As reservas de estoque serão liberadas.",
        )
    ) {
        return;
    }

    saveStatusButton.disabled = true;

    try {
        await apiRequest(`/orders/${currentOrder.id}/status`, {
            method: "PATCH",
            body: JSON.stringify({
                status: newStatus,
                reason: statusReason.value.trim() || null,
            }),
        });

        const orderId = currentOrder.id;

        await loadOrders();
        await openOrderDetails(orderId);
        showFeedback(ordersFeedback, "Status do pedido atualizado com sucesso.");
    } catch (error) {
        showFeedback(
            statusFeedback,
            error instanceof Error
                ? error.message
                : "Não foi possível atualizar o status.",
        );
    } finally {
        saveStatusButton.disabled = false;
    }
}

ordersList.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-order-id]");

    if (button) {
        openOrderDetails(Number(button.dataset.orderId));
    }
});

ordersSearch.addEventListener("input", () => {
    window.clearTimeout(searchTimeout);
    searchTimeout = window.setTimeout(renderOrders, 200);
});

ordersStatusFilter.addEventListener("change", () => {
    currentPage = 1;
    loadOrders();
});

refreshOrdersButton.addEventListener("click", loadOrders);
closeDetailsButton.addEventListener("click", () => {
    detailsPanel.hidden = true;
    currentOrder = null;
});
cancelStatusButton.addEventListener("click", () => {
    statusForm.reset();
    clearFeedback(statusFeedback);
});
statusForm.addEventListener("submit", updateOrderStatus);

const tableContainer = ordersList.closest(".supplier-table-container");
const paginationContainer = createElement(
    "div",
    "reports-pagination orders-pagination",
);
tableContainer.after(paginationContainer);

loadOrders();
