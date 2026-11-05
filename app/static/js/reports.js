const feedback = document.querySelector("#reports-feedback");
const refreshButton = document.querySelector("#refresh-reports");
const startDateInput = document.querySelector("#report-start-date");
const endDateInput = document.querySelector("#report-end-date");
const applyFiltersButton = document.querySelector("#apply-report-filters");
const resetFiltersButton = document.querySelector("#reset-report-filters");
const stockFilter = document.querySelector("#report-stock-filter");
const stockList = document.querySelector("#report-stock-list");
const stockPreviousButton = document.querySelector("#report-stock-previous");
const stockNextButton = document.querySelector("#report-stock-next");

const STOCK_PAGE_SIZE = 20;

let stockOffset = 0;
let stockHasNextPage = false;

const statusLabels = {
    PENDING: "Pendente",
    CONFIRMED: "Confirmado",
    PROCESSING: "Em preparação",
    SHIPPED: "Enviado",
    DELIVERED: "Entregue",
    CANCELLED: "Cancelado",
};

const currencyFormatter = new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
});

const numberFormatter = new Intl.NumberFormat("pt-BR");

function showFeedback(message) {
    feedback.textContent = message;
    feedback.classList.add("is-visible");
}

function clearFeedback() {
    feedback.textContent = "";
    feedback.classList.remove("is-visible");
}

function formatCurrency(value) {
    return currencyFormatter.format(Number(value || 0));
}

function formatNumber(value) {
    return numberFormatter.format(Number(value || 0));
}

function createCell(value) {
    const cell = document.createElement("td");
    cell.textContent = value === null || value === undefined || value === ""
        ? "—"
        : String(value);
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

function getPeriodParams() {
    const params = new URLSearchParams();

    if (startDateInput.value) {
        params.set("start_date", startDateInput.value);
    }

    if (endDateInput.value) {
        params.set("end_date", endDateInput.value);
    }

    return params;
}

function validatePeriod() {
    if (
        startDateInput.value
        && endDateInput.value
        && endDateInput.value < startDateInput.value
    ) {
        throw new Error("A data final não pode ser anterior à data inicial.");
    }
}

async function apiRequest(url) {
    const response = await fetch(url, {
        method: "GET",
        credentials: "same-origin",
        headers: {
            Accept: "application/json",
        },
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
        let message = data.detail || "Não foi possível carregar os relatórios.";

        if (Array.isArray(message)) {
            message = message.map((error) => error.msg).join(" ");
        }

        throw new Error(message);
    }

    return data;
}

function renderSummary(summary) {
    document.querySelector("#report-total-orders").textContent =
        formatNumber(summary.total_orders);

    document.querySelector("#report-order-value").textContent =
        formatCurrency(summary.non_cancelled_order_value);

    document.querySelector("#report-average-order").textContent =
        formatCurrency(summary.average_order_value);

    document.querySelector("#report-total-items").textContent =
        formatNumber(summary.non_cancelled_items);

    const statuses = [
        ["PENDING", summary.pending_orders],
        ["CONFIRMED", summary.confirmed_orders],
        ["PROCESSING", summary.processing_orders],
        ["SHIPPED", summary.shipped_orders],
        ["DELIVERED", summary.delivered_orders],
        ["CANCELLED", summary.cancelled_orders],
    ];

    const statusList = document.querySelector("#report-status-list");
    statusList.replaceChildren();

    statuses.forEach(([status, quantity]) => {
        const row = document.createElement("tr");
        row.append(
            createCell(statusLabels[status]),
            createCell(formatNumber(quantity)),
        );
        statusList.append(row);
    });

    document.querySelector("#report-status-count").textContent =
        `${formatNumber(summary.total_orders)} pedido(s)`;

    const inventory = summary.inventory;

    document.querySelector("#report-stock-variants").textContent =
        formatNumber(inventory.total_variants);

    document.querySelector("#report-stock-on-hand").textContent =
        formatNumber(inventory.total_quantity_on_hand);

    document.querySelector("#report-stock-available").textContent =
        formatNumber(inventory.total_quantity_available);

    document.querySelector("#report-stock-low").textContent =
        formatNumber(inventory.low_stock_variants);

    const start = summary.start_date
        ? new Date(`${summary.start_date}T12:00:00`)
            .toLocaleDateString("pt-BR")
        : null;

    const end = summary.end_date
        ? new Date(`${summary.end_date}T12:00:00`)
            .toLocaleDateString("pt-BR")
        : null;

    let periodLabel = "Considerando todos os períodos disponíveis.";

    if (start && end) {
        periodLabel = `Período de ${start} a ${end}.`;
    } else if (start) {
        periodLabel = `A partir de ${start}.`;
    } else if (end) {
        periodLabel = `Até ${end}.`;
    }

    document.querySelector("#reports-period-label").textContent =
        `${periodLabel} Valores de pedidos não cancelados.`;
}

function renderTopProducts(products) {
    const list = document.querySelector("#report-top-products");
    list.replaceChildren();

    document.querySelector("#report-products-count").textContent =
        `${formatNumber(products.length)} produto(s)`;

    if (products.length === 0) {
        const row = document.createElement("tr");
        const cell = createCell("Nenhum produto vendido no período selecionado.");
        cell.colSpan = 5;
        row.append(cell);
        list.append(row);
        return;
    }

    products.forEach((product, index) => {
        const row = document.createElement("tr");

        row.append(
            createCell(formatNumber(index + 1)),
            createCell(product.product_name),
            createCell(product.sku),
            createCell(formatNumber(product.total_quantity)),
            createCell(formatCurrency(product.total_value)),
        );

        list.append(row);
    });
}

function renderStock(items) {
    stockList.replaceChildren();

    if (items.length === 0) {
        const row = document.createElement("tr");
        const cell = createCell("Nenhuma variante encontrada neste filtro.");
        cell.colSpan = 8;
        row.append(cell);
        stockList.append(row);
    }

    items.forEach((item) => {
        const row = document.createElement("tr");
        const details = [item.size, item.color].filter(Boolean).join(" / ");
        const isLowStock = item.quantity_available <= item.minimum_quantity;
        const isOutOfStock = item.quantity_available <= 0;

        row.append(
            createCell(item.product_name),
            createCell(item.sku),
            createCell(details || "Variante padrão"),
            createCell(formatNumber(item.quantity_on_hand)),
            createCell(formatNumber(item.quantity_reserved)),
            createCell(formatNumber(item.quantity_available)),
            createCell(formatNumber(item.minimum_quantity)),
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
            ),
        );

        row.append(statusCell);
        stockList.append(row);
    });

    const currentPage = Math.floor(stockOffset / STOCK_PAGE_SIZE) + 1;

    document.querySelector("#report-stock-count").textContent =
        `${formatNumber(items.length)} variante(s) nesta página`;

    document.querySelector("#report-stock-page").textContent =
        `Página ${currentPage}`;

    stockPreviousButton.disabled = stockOffset === 0;
    stockNextButton.disabled = !stockHasNextPage;
}

async function loadSummaryAndProducts() {
    const params = getPeriodParams();
    const query = params.toString() ? `?${params}` : "";

    const [summary, products] = await Promise.all([
        apiRequest(`/reports/summary${query}`),
        apiRequest(`/reports/top-products${query}`),
    ]);

    renderSummary(summary);
    renderTopProducts(products);
}

async function loadStock() {
    const params = new URLSearchParams({
        offset: String(stockOffset),
        limit: String(STOCK_PAGE_SIZE + 1),
    });

    if (stockFilter.value !== "all") {
        params.set("low_stock", stockFilter.value);
    }

    const items = await apiRequest(`/reports/stock?${params}`);

    stockHasNextPage = items.length > STOCK_PAGE_SIZE;
    renderStock(items.slice(0, STOCK_PAGE_SIZE));
}

async function loadReports() {
    refreshButton.disabled = true;
    applyFiltersButton.disabled = true;
    clearFeedback();

    try {
        validatePeriod();

        await Promise.all([
            loadSummaryAndProducts(),
            loadStock(),
        ]);
    } catch (error) {
        showFeedback(
            error instanceof Error
                ? error.message
                : "Não foi possível carregar os relatórios.",
        );
    } finally {
        refreshButton.disabled = false;
        applyFiltersButton.disabled = false;
    }
}

async function exportReport(reportType) {
    clearFeedback();

    const params = new URLSearchParams({
        report_type: reportType,
    });

    if (reportType !== "stock") {
        const period = getPeriodParams();

        period.forEach((value, key) => {
            params.set(key, value);
        });
    } else if (stockFilter.value !== "all") {
        params.set("low_stock", stockFilter.value);
    }

    try {
        validatePeriod();

        const response = await fetch(`/reports/export?${params}`, {
            method: "GET",
            credentials: "same-origin",
        });

        if (response.status === 401) {
            window.location.assign("/");
            throw new Error("Sua sessão expirou. Entre novamente.");
        }

        if (!response.ok) {
            const data = await response.json();
            throw new Error(
                data.detail || "Não foi possível exportar o relatório.",
            );
        }

        const blob = await response.blob();
        const disposition = response.headers.get("Content-Disposition") || "";
        const filenameMatch = disposition.match(/filename="([^"]+)"/);
        const filename = filenameMatch
            ? filenameMatch[1]
            : `khoda-${reportType}.csv`;

        const downloadUrl = URL.createObjectURL(blob);
        const link = document.createElement("a");

        link.href = downloadUrl;
        link.download = filename;
        document.body.append(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(downloadUrl);
    } catch (error) {
        showFeedback(
            error instanceof Error
                ? error.message
                : "Não foi possível exportar o relatório.",
        );
    }
}

applyFiltersButton.addEventListener("click", () => {
    loadReports();
});

resetFiltersButton.addEventListener("click", () => {
    startDateInput.value = "";
    endDateInput.value = "";
    loadReports();
});

refreshButton.addEventListener("click", loadReports);

stockFilter.addEventListener("change", () => {
    stockOffset = 0;
    loadStock().catch((error) => {
        showFeedback(
            error instanceof Error
                ? error.message
                : "Não foi possível carregar o estoque.",
        );
    });
});

stockPreviousButton.addEventListener("click", () => {
    stockOffset = Math.max(0, stockOffset - STOCK_PAGE_SIZE);

    loadStock().catch(showStockError);
});

stockNextButton.addEventListener("click", () => {
    if (!stockHasNextPage) {
        return;
    }

    stockOffset += STOCK_PAGE_SIZE;
    loadStock().catch(showStockError);
});

function showStockError(error) {
    showFeedback(
        error instanceof Error
            ? error.message
            : "Não foi possível carregar o estoque.",
    );
}

document.querySelector("#export-summary").addEventListener(
    "click",
    () => exportReport("summary"),
);

document.querySelector("#export-products").addEventListener(
    "click",
    () => exportReport("top-products"),
);

document.querySelector("#export-stock").addEventListener(
    "click",
    () => exportReport("stock"),
);

loadReports();
