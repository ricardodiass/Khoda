const productForm = document.querySelector("#product-form");
const productList = document.querySelector("#product-list");
const productPanel = document.querySelector("#product-form-panel");
const productSearch = document.querySelector("#product-search");
const productStatus = document.querySelector("#product-status");
const productCount = document.querySelector("#product-count");
const variantList = document.querySelector("#variant-list");
const variantEditor = document.querySelector("#variant-editor");
const productFeedback = document.querySelector("#product-feedback");
const brandSelect = document.querySelector("#product-brand-id");
const legacyBrandNote = document.querySelector("#legacy-brand-note");
const dashboardFeedback = document.querySelector("#dashboard-feedback");
const saveButton = document.querySelector("#save-product-button");
const logoutButton = document.querySelector("#logout-button");
const confirmationOverlay = document.querySelector("#product-confirmation");
const confirmationTitle = document.querySelector("#product-confirmation-title");
const confirmationMessage = document.querySelector("#product-confirmation-message");
const confirmActionButton = document.querySelector("#confirm-product-action");
const cancelConfirmationButton = document.querySelector(
    "#cancel-product-confirmation"
);

let products = [];
let brands = [];
let brandsLoaded = false;
let brandsLoadError = null;
let editingProductId = null;
let pendingProduct = null;
let confirmationReturnFocus = null;

saveButton.disabled = true;

function showBrandLoadError() {
    const message = `Não foi possível carregar as marcas. O formulário não pode ser salvo. ${brandsLoadError}`;
    showFeedback(dashboardFeedback, message);

    if (!productPanel.hidden) {
        showFeedback(productFeedback, message);
    }
}

function showBrandLoadingMessage() {
    const message = "As marcas ainda estão sendo carregadas. Aguarde para salvar.";
    showFeedback(productFeedback, message);
}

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

function createVariantField(labelText, fieldName, type = "text") {
    const label = document.createElement("label");
    const text = document.createElement("span");
    const input = document.createElement("input");

    text.textContent = labelText;
    input.type = type;
    input.dataset.field = fieldName;

    if (type === "number") {
        input.min = "0";
        input.step = "0.01";
    }

    if (fieldName === "sku") {
        input.required = true;
        input.maxLength = 64;
        input.placeholder = "Ex.: KHD-CAM-001";
    }

    label.append(text, input);

    return label;
}

function addVariantRow(values = {}) {
    const row = document.createElement("div");
    row.className = "product-variant-card";
    row.dataset.variantRow = "";

    const heading = document.createElement("div");
    heading.className = "product-variant-card-heading";

    const title = document.createElement("strong");
    title.textContent = `Variante ${variantList.children.length + 1}`;

    const removeButton = document.createElement("button");
    removeButton.type = "button";
    removeButton.className = "remove-variant-button";
    removeButton.textContent = "Remover";

    removeButton.addEventListener("click", () => {
        row.remove();
        updateVariantTitles();
    });

    heading.append(title, removeButton);

    const fields = document.createElement("div");
    fields.className = "product-variant-fields";

    fields.append(
        createVariantField("SKU *", "sku"),
        createVariantField("Tamanho", "size"),
        createVariantField("Cor", "color"),
        createVariantField("Modelo", "model"),
        createVariantField("Preço (R$)", "price", "number"),
        createVariantField("Custo (R$)", "cost_price", "number"),
    );

    const modeLabel = document.createElement("label");
    const modeText = document.createElement("span");
    const modeSelect = document.createElement("select");

    modeText.textContent = "Modalidade de atendimento";

    modeSelect.dataset.field = "fulfillment_mode";

    const ownStock = document.createElement("option");
    ownStock.value = "OWN_STOCK";
    ownStock.textContent = "Estoque próprio";

    const supplierDirect = document.createElement("option");
    supplierDirect.value = "SUPPLIER_DIRECT";
    supplierDirect.textContent = "Envio direto pelo fornecedor";

    modeSelect.append(ownStock, supplierDirect);
    modeLabel.append(modeText, modeSelect);
    fields.append(modeLabel);

    for (const [field, value] of Object.entries(values)) {
        const input = row.querySelector(`[data-field="${field}"]`);

        if (input) {
            input.value = value ?? "";
        }
    }

    const barcodeLabel = createVariantField("Código de barras", "barcode");
    fields.append(barcodeLabel);

    row.append(heading, fields);
    variantList.append(row);
    updateVariantTitles();
}

function updateVariantTitles() {
    variantList.querySelectorAll("[data-variant-row]").forEach((row, index) => {
        row.querySelector("strong").textContent = `Variante ${index + 1}`;
    });
}

function collectVariants() {
    return Array.from(
        variantList.querySelectorAll("[data-variant-row]")
    ).map((row) => {
        const value = (field) => {
            const element = row.querySelector(`[data-field="${field}"]`);
            return element?.value.trim() || null;
        };

        return {
            sku: value("sku"),
            size: value("size"),
            color: value("color"),
            model: value("model"),
            price: value("price"),
            cost_price: value("cost_price"),
            barcode: value("barcode"),
            fulfillment_mode: value("fulfillment_mode"),
        };
    });
}

function renderProducts() {
    productList.replaceChildren();

    if (products.length === 0) {
        const row = document.createElement("tr");
        const cell = document.createElement("td");

        cell.colSpan = 6;
        cell.textContent = "Nenhum produto encontrado.";

        row.append(cell);
        productList.append(row);
    }

    products.forEach((product) => {
        const row = document.createElement("tr");

        const nameCell = document.createElement("td");
        const name = document.createElement("strong");
        const description = document.createElement("small");

        name.textContent = product.name;
        description.textContent = product.description || "Sem descrição";
        nameCell.append(name, description);

        const statusCell = document.createElement("td");
        const badge = document.createElement("span");

        badge.className = product.is_active
            ? "supplier-status-badge active"
            : "supplier-status-badge inactive";

        badge.textContent = product.is_active ? "Ativo" : "Inativo";
        statusCell.append(badge);

        const actionsCell = document.createElement("td");
        const editButton = document.createElement("button");

        editButton.type = "button";
        editButton.textContent = "Editar";
        editButton.className = "supplier-action-button";
        editButton.dataset.action = "edit";
        editButton.dataset.id = product.id;

        const deleteButton = document.createElement("button");
        deleteButton.type = "button";
        deleteButton.textContent = "Excluir";
        deleteButton.className = "supplier-action-button product-delete-button";
        deleteButton.dataset.action = "delete";
        deleteButton.dataset.id = product.id;

        const actions = document.createElement("div");
        actions.className = "supplier-actions product-actions";
        actions.append(editButton, deleteButton);
        actionsCell.append(actions);

        row.append(
            nameCell,
            createCell(product.brand_entity?.name || product.brand || "—"),
            createCell(String(product.variants.length)),
            createCell(
                Number(product.base_price).toLocaleString("pt-BR", {
                    style: "currency",
                    currency: "BRL",
                })
            ),
            statusCell,
            actionsCell,
        );

        productList.append(row);
    });

    productCount.textContent = `${products.length} produto(s)`;
}

async function loadProducts() {
    clearFeedback(dashboardFeedback);

    productList.innerHTML =
        '<tr><td colspan="6">Carregando produtos...</td></tr>';

    try {
        const query = new URLSearchParams({limit: "100"});

        if (productSearch.value.trim()) {
            query.set("search", productSearch.value.trim());
        }

        if (productStatus.value !== "all") {
            query.set("is_active", productStatus.value);
        }

        products = await apiRequest(`/products?${query.toString()}`);
        renderProducts();
    } catch (error) {
        productList.replaceChildren();
        showFeedback(dashboardFeedback, error.message);
        productCount.textContent = "Erro ao carregar";
    }
}

async function loadBrands() {
    const loadedBrands = [];
    let offset = 0;
    brandsLoaded = false;
    brandsLoadError = null;
    saveButton.disabled = true;
    renderBrandOptions();

    try {
        while (true) {
            const page = await apiRequest(
                `/brands?is_active=true&offset=${offset}&limit=100`
            );
            loadedBrands.push(...page);

            if (page.length < 100) {
                break;
            }

            offset += page.length;
        }

        brands = loadedBrands;
        brandsLoaded = true;
        saveButton.disabled = false;
        renderBrandOptions();

        if (!productPanel.hidden && editingProductId !== null) {
            const currentProduct = products.find(
                (product) => product.id === editingProductId
            );
            renderBrandOptions(currentProduct?.brand_entity || null);
        }
    } catch (error) {
        brandsLoadError = error.message;
        renderBrandOptions();
        showBrandLoadError();
    }
}

function renderBrandOptions(selectedBrand = null) {
    brandSelect.replaceChildren();

    if (!brandsLoaded) {
        const label = brandsLoadError
            ? "Marcas indisponíveis"
            : "Carregando marcas...";
        brandSelect.add(new Option(label, ""));
        brandSelect.disabled = true;
        return;
    }

    brandSelect.disabled = false;
    brandSelect.add(new Option("Sem marca associada", ""));

    brands.forEach((brand) => {
        brandSelect.add(new Option(brand.name, String(brand.id)));
    });

    if (
        selectedBrand &&
        !brands.some((brand) => brand.id === selectedBrand.id)
    ) {
        const stateLabel = brandsLoaded
            ? "inativa — associação existente"
            : "associação atual — lista indisponível";
        const inactiveOption = new Option(
            `${selectedBrand.name} (${stateLabel})`,
            String(selectedBrand.id),
        );
        inactiveOption.disabled = true;
        brandSelect.add(inactiveOption);
    }

    brandSelect.value = selectedBrand ? String(selectedBrand.id) : "";
}

function openNewProductForm() {
    editingProductId = null;
    productForm.reset();
    variantList.replaceChildren();
    document.querySelector("#existing-variants").replaceChildren();
    renderBrandOptions();
    legacyBrandNote.hidden = true;
    legacyBrandNote.textContent = "";

    productPanel.hidden = false;
    variantEditor.hidden = false;

    document.querySelector("#product-form-title").textContent =
        "Novo produto";

    saveButton.textContent = "Salvar produto";

    clearFeedback(productFeedback);
    if (brandsLoadError) {
        showBrandLoadError();
    }
    addVariantRow();

    document.querySelector("#product-name").focus();
}

function renderExistingVariants(variants) {
    const container = document.querySelector("#existing-variants");
    container.replaceChildren();

    if (!variants.length) {
        const empty = document.createElement("p");
        empty.textContent = "Nenhuma variante cadastrada.";
        container.append(empty);
        return;
    }

    const heading = document.createElement("strong");
    heading.textContent = "Numerações cadastradas";
    container.append(heading);

    variants.forEach((variant) => {
        const row = document.createElement("div");
        row.className = "product-existing-variant";

        const details = document.createElement("span");
        details.textContent = [
            variant.size ? `Nº ${variant.size}` : "Padrão",
            variant.color,
            variant.sku,
        ].filter(Boolean).join(" · ");

        const status = document.createElement("span");
        status.className = variant.is_active
            ? "supplier-status-badge active"
            : "supplier-status-badge inactive";
        status.textContent = variant.is_active ? "Ativa" : "Inativa";

        row.append(details, status);
        container.append(row);
    });
}

function openEditProductForm(product) {
    editingProductId = product.id;
    productForm.reset();

    document.querySelector("#product-name").value = product.name;
    renderBrandOptions(product.brand_entity || null);

    if (product.brand) {
        legacyBrandNote.textContent = product.brand_id
            ? `Texto legado preservado: ${product.brand}. ` +
              `Associação atual: ${product.brand_entity?.name || "marca"}. ` +
              "O texto antigo não será alterado."
            : `Texto legado preservado: ${product.brand}. ` +
              "Valide o registro e selecione uma marca para associá-lo.";
        legacyBrandNote.hidden = false;
    } else {
        legacyBrandNote.textContent = "";
        legacyBrandNote.hidden = true;
    }
    document.querySelector("#product-description").value =
        product.description || "";
    document.querySelector("#product-base-price").value = product.base_price;

    document.querySelector("#product-form-title").textContent =
        "Editar produto";

    saveButton.textContent = "Salvar alterações";

    variantList.replaceChildren();
    renderExistingVariants(product.variants);
    variantEditor.hidden = false;

    productPanel.hidden = false;
    clearFeedback(productFeedback);
    if (brandsLoadError) {
        showBrandLoadError();
    }

    document.querySelector("#product-name").focus();
}

function closeProductForm() {
    productPanel.hidden = true;
    productForm.reset();
    variantList.replaceChildren();
    document.querySelector("#existing-variants").replaceChildren();
    legacyBrandNote.hidden = true;
    legacyBrandNote.textContent = "";
    clearFeedback(productFeedback);
    editingProductId = null;
}

async function saveProduct(event) {
    event.preventDefault();
    clearFeedback(productFeedback);

    if (!brandsLoaded) {
        if (brandsLoadError) {
            showBrandLoadError();
        } else {
            showBrandLoadingMessage();
        }
        return;
    }

    const isEditing = editingProductId !== null;
    const variantsToAdd = collectVariants();
    const currentProduct = products.find(
        (product) => product.id === editingProductId
    );

    const existingSkus = new Set(
        (currentProduct?.variants || []).map(
            (variant) => variant.sku.toUpperCase()
        )
    );
    const submittedSkus = new Set();

    for (const variant of variantsToAdd) {
        const sku = variant.sku?.toUpperCase();

        if (!sku) {
            showFeedback(productFeedback, "Informe o SKU de cada variante.");
            return;
        }

        if (existingSkus.has(sku) || submittedSkus.has(sku)) {
            showFeedback(productFeedback, `O SKU ${sku} já foi informado.`);
            return;
        }

        submittedSkus.add(sku);
    }

    const payload = {
        name: document.querySelector("#product-name").value.trim(),
        description:
            document.querySelector("#product-description").value.trim() || null,
        base_price: document.querySelector("#product-base-price").value,
    };

    const selectedBrandId = brandSelect.value
        ? Number(brandSelect.value)
        : null;

    if (
        brandsLoaded &&
        (!isEditing || selectedBrandId !== currentProduct?.brand_id)
    ) {
        payload.brand_id = selectedBrandId;
    }

    if (!isEditing) {
        payload.variants = variantsToAdd;
    }

    const productId = editingProductId;
    let productUpdated = false;

    saveButton.disabled = true;
    saveButton.textContent = "Salvando...";

    try {
        if (isEditing) {
            await apiRequest(`/products/${productId}`, {
                method: "PATCH",
                body: JSON.stringify(payload),
            });
            productUpdated = true;

            for (const variant of variantsToAdd) {
                await apiRequest(`/products/${productId}/variants`, {
                    method: "POST",
                    body: JSON.stringify(variant),
                });
            }
        } else {
            await apiRequest("/products", {
                method: "POST",
                body: JSON.stringify(payload),
            });
        }

        closeProductForm();
        await loadProducts();

        showFeedback(
            dashboardFeedback,
            isEditing
                ? "Produto e variantes atualizados com sucesso."
                : "Produto cadastrado com sucesso.",
        );
    } catch (error) {
        showFeedback(
            productFeedback,
            productUpdated
                ? `Produto atualizado, mas houve falha ao adicionar variante: ${error.message}`
                : error.message,
        );
        await loadProducts();
    } finally {
        saveButton.disabled = !brandsLoaded;
        saveButton.textContent = isEditing
            ? "Salvar alterações"
            : "Salvar produto";
    }
}

document
    .querySelector("#new-product-button")
    .addEventListener("click", openNewProductForm);

document
    .querySelector("#add-variant-button")
    .addEventListener("click", () => addVariantRow());

document
    .querySelector("#close-product-form")
    .addEventListener("click", closeProductForm);

document
    .querySelector("#cancel-product-form")
    .addEventListener("click", closeProductForm);

productForm.addEventListener("submit", saveProduct);

productSearch.addEventListener("input", loadProducts);
productStatus.addEventListener("change", loadProducts);

function openProductConfirmation(product) {
    pendingProduct = product;
    confirmationReturnFocus = document.activeElement;

    confirmationTitle.textContent = "Excluir produto?";
    confirmationMessage.textContent =
        `${product.name} será desativado junto com suas variantes. `
        + "O histórico e os registros relacionados serão preservados.";

    confirmActionButton.classList.add("is-danger");
    confirmActionButton.textContent = "Excluir produto";

    confirmationOverlay.hidden = false;
    confirmationOverlay.setAttribute("aria-hidden", "false");

    cancelConfirmationButton.focus();
}

function closeProductConfirmation() {
    confirmationOverlay.hidden = true;
    confirmationOverlay.setAttribute("aria-hidden", "true");

    pendingProduct = null;
    confirmActionButton.disabled = false;
    confirmActionButton.textContent = "Excluir produto";

    if (confirmationReturnFocus?.isConnected) {
        confirmationReturnFocus.focus();
    }

    confirmationReturnFocus = null;
}

async function confirmProductDeletion() {
    if (!pendingProduct) {
        return;
    }

    const product = pendingProduct;

    confirmActionButton.disabled = true;
    confirmActionButton.textContent = "Excluindo...";

    try {
        await apiRequest(`/products/${product.id}`, {
            method: "DELETE",
        });

        closeProductConfirmation();
        await loadProducts();

        showFeedback(
            dashboardFeedback,
            "Produto excluído. O histórico foi preservado.",
        );
    } catch (error) {
        closeProductConfirmation();
        showFeedback(dashboardFeedback, error.message);
    }
}

productList.addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-action]");

    if (!button) {
        return;
    }

    const product = products.find(
        (item) => item.id === Number(button.dataset.id)
    );

    if (!product) {
        return;
    }

    if (button.dataset.action === "edit") {
        openEditProductForm(product);
        return;
    }

    if (button.dataset.action === "delete") {
        openProductConfirmation(product);
    }
});

confirmActionButton.addEventListener(
    "click",
    confirmProductDeletion,
);

cancelConfirmationButton.addEventListener(
    "click",
    closeProductConfirmation,
);

confirmationOverlay.addEventListener("click", (event) => {
    if (event.target === confirmationOverlay) {
        closeProductConfirmation();
    }
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !confirmationOverlay.hidden) {
        closeProductConfirmation();
    }
});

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

loadProducts();
loadBrands();
