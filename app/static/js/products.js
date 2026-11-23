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
const categorySelect = document.querySelector("#product-category-id");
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
const productSyncModal = document.querySelector("#product-sync-modal");
const productSyncDescription = document.querySelector("#product-sync-description");
const productSyncIssues = document.querySelector("#product-sync-issues");
const cancelProductSyncButton = document.querySelector("#cancel-product-sync");
const confirmProductSyncButton = document.querySelector("#confirm-product-sync");
const productImageInput = document.querySelector("#product-image-input");
const productImagePending = document.querySelector("#product-image-pending");
const productImageGallery = document.querySelector("#product-image-gallery");

let selectedImageFiles = [];
let selectedImageObjectUrls = [];
let savedProductImages = [];
let galleryProductId = null;

let products = [];
let brands = [];
let categories = [];
let productSyncStatuses = new Map();
let pendingSyncProduct = null;
let brandsLoaded = false;
let categoriesLoaded = false;
let categoriesLoadError = null;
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



function clearPendingImagePreviews() {
    selectedImageObjectUrls.forEach((url) => URL.revokeObjectURL(url));
    selectedImageObjectUrls = [];
    productImagePending.replaceChildren();
}

function clearProductImageState() {
    clearPendingImagePreviews();
    selectedImageFiles = [];
    savedProductImages = [];
    galleryProductId = null;
    productImageInput.value = "";
    productImageGallery.replaceChildren();
}

function renderPendingProductImages() {
    clearPendingImagePreviews();

    selectedImageFiles.forEach((file, index) => {
        const card = document.createElement("article");
        card.className = "product-image-card is-pending";

        const url = URL.createObjectURL(file);
        selectedImageObjectUrls.push(url);

        const image = document.createElement("img");
        image.src = url;
        image.alt = file.name;

        const details = document.createElement("div");
        details.className = "product-image-card-details";

        const name = document.createElement("strong");
        name.textContent = file.name;

        const status = document.createElement("span");
        status.textContent = "Aguardando envio";

        const removeButton = document.createElement("button");
        removeButton.type = "button";
        removeButton.className = "product-image-action is-danger";
        removeButton.textContent = "Remover";
        removeButton.addEventListener("click", () => {
            selectedImageFiles.splice(index, 1);
            renderPendingProductImages();
        });

        details.append(name, status, removeButton);
        card.append(image, details);
        productImagePending.append(card);
    });
}

function renderSavedProductImages(images = []) {
    savedProductImages = [...images].sort(
        (a, b) => a.sort_order - b.sort_order || a.id.localeCompare(b.id),
    );

    productImageGallery.replaceChildren();

    if (!galleryProductId || savedProductImages.length === 0) {
        const empty = document.createElement("p");
        empty.className = "product-image-empty";
        empty.textContent = galleryProductId
            ? "Nenhuma foto enviada para este produto."
            : "As fotos serão enviadas depois de salvar o produto.";
        productImageGallery.append(empty);
        return;
    }

    savedProductImages.forEach((image, index) => {
        const card = document.createElement("article");
        card.className = "product-image-card";

        const preview = document.createElement("img");
        preview.src =
            `/products/${galleryProductId}/images/${image.id}/content`;
        preview.alt = image.alt_text;

        const details = document.createElement("div");
        details.className = "product-image-card-details";

        const title = document.createElement("strong");
        title.textContent = image.is_primary
            ? "Foto principal"
            : `Foto ${index + 1}`;

        const size = document.createElement("span");
        size.textContent = `${(image.size_bytes / 1024).toFixed(0)} KB`;

        const actions = document.createElement("div");
        actions.className = "product-image-actions";

        if (!image.is_primary) {
            const primaryButton = document.createElement("button");
            primaryButton.type = "button";
            primaryButton.className = "product-image-action";
            primaryButton.textContent = "Definir principal";
            primaryButton.addEventListener("click", async () => {
                await runImageAction(async () => {
                    await apiRequest(
                        `/products/${galleryProductId}/images/${image.id}`,
                        {
                            method: "PATCH",
                            body: JSON.stringify({is_primary: true}),
                        },
                    );
                    await refreshProductImages(galleryProductId);
                });
            });
            actions.append(primaryButton);
        }

        const moveUpButton = document.createElement("button");
        moveUpButton.type = "button";
        moveUpButton.className = "product-image-action";
        moveUpButton.textContent = "↑";
        moveUpButton.title = "Mover para cima";
        moveUpButton.disabled = index === 0;
        moveUpButton.addEventListener("click", async () => {
            await moveProductImage(index, -1);
        });

        const moveDownButton = document.createElement("button");
        moveDownButton.type = "button";
        moveDownButton.className = "product-image-action";
        moveDownButton.textContent = "↓";
        moveDownButton.title = "Mover para baixo";
        moveDownButton.disabled = index === savedProductImages.length - 1;
        moveDownButton.addEventListener("click", async () => {
            await moveProductImage(index, 1);
        });

        const removeButton = document.createElement("button");
        removeButton.type = "button";
        removeButton.className = "product-image-action is-danger";
        removeButton.textContent = "Excluir";
        removeButton.addEventListener("click", async () => {
            if (!window.confirm("Excluir esta foto do produto?")) {
                return;
            }

            await runImageAction(async () => {
                await apiRequest(
                    `/products/${galleryProductId}/images/${image.id}`,
                    {method: "DELETE"},
                );
                await refreshProductImages(galleryProductId);
            });
        });

        actions.append(moveUpButton, moveDownButton, removeButton);
        details.append(title, size, actions);
        card.append(preview, details);
        productImageGallery.append(card);
    });
}

async function runImageAction(action) {
    clearFeedback(productFeedback);

    try {
        await action();
        const product = products.find((item) => item.id === galleryProductId);
        if (product) {
            product.images = [...savedProductImages];
        }
    } catch (error) {
        showFeedback(productFeedback, error.message);
    }
}

async function refreshProductImages(productId) {
    const images = await apiRequest(`/products/${productId}/images`);
    galleryProductId = productId;
    renderSavedProductImages(images);

    const product = products.find((item) => item.id === productId);
    if (product) {
        product.images = [...images];
    }
}

async function moveProductImage(index, direction) {
    const targetIndex = index + direction;

    if (
        targetIndex < 0 ||
        targetIndex >= savedProductImages.length
    ) {
        return;
    }

    const reordered = [...savedProductImages];
    [reordered[index], reordered[targetIndex]] =
        [reordered[targetIndex], reordered[index]];

    await runImageAction(async () => {
        for (let position = 0; position < reordered.length; position += 1) {
            await apiRequest(
                `/products/${galleryProductId}/images/${reordered[position].id}`,
                {
                    method: "PATCH",
                    body: JSON.stringify({sort_order: position}),
                },
            );
        }
        await refreshProductImages(galleryProductId);
    });
}

async function uploadPendingProductImages(productId) {
    const maxBatchSize = 10;

    while (selectedImageFiles.length > 0) {
        const batch = selectedImageFiles.slice(0, maxBatchSize);
        const formData = new FormData();

        batch.forEach((file) => formData.append("files", file, file.name));

        await apiRequest(`/products/${productId}/images`, {
            method: "POST",
            body: formData,
        });

        selectedImageFiles.splice(0, batch.length);
        renderPendingProductImages();
        await refreshProductImages(productId);
    }
}

productImageInput.addEventListener("change", () => {
    const incoming = Array.from(productImageInput.files || []);
    productImageInput.value = "";

    const total = savedProductImages.length + selectedImageFiles.length
        + incoming.length;

    if (total > 20) {
        showFeedback(
            productFeedback,
            "Cada produto pode ter no máximo 20 imagens.",
        );
        return;
    }

    selectedImageFiles.push(...incoming);
    renderPendingProductImages();
});

async function apiRequest(url, options = {}) {
    const isFormData = options.body instanceof FormData;
    const headers = {
        ...(options.body && !isFormData
            ? {"Content-Type": "application/json"}
            : {}),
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
        createVariantField("Tamanho *", "size"),
        createVariantField("Cor *", "color"),
        createVariantField("Modelo", "model"),
        createVariantField("Preço (R$)", "price", "number"),
        createVariantField("Custo (R$)", "cost_price", "number"),
    );

    const sizeSystemLabel = document.createElement("label");
    const sizeSystemText = document.createElement("span");
    const sizeSystemSelect = document.createElement("select");

    sizeSystemText.textContent = "Sistema de numeração *";
    sizeSystemSelect.dataset.field = "size_system";
    sizeSystemSelect.required = true;
    sizeSystemSelect.add(new Option("Selecione", ""));

    [
        ["BR", "Brasil (BR)"],
        ["US", "Estados Unidos (US)"],
        ["EU", "Europa (EU)"],
        ["UK", "Reino Unido (UK)"],
    ].forEach(([value, label]) => {
        sizeSystemSelect.add(new Option(label, value));
    });

    sizeSystemLabel.append(sizeSystemText, sizeSystemSelect);
    fields.append(sizeSystemLabel);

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
            size_system: value("size_system"),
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

        cell.colSpan = 7;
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
        const syncButton = document.createElement("button");
        syncButton.type = "button";
        syncButton.textContent = "Enviar para loja";
        syncButton.className = "supplier-action-button";
        syncButton.dataset.action = "sync";
        syncButton.dataset.id = product.id;

        const syncCell = document.createElement("td");
        const syncStatus = productSyncStatuses.get(product.id);
        const syncBadge = document.createElement("span");
        syncBadge.className = "supplier-status-badge";

        const syncLabels = {
            pending: ["Aguardando", "inactive"],
            processing: ["Enviando", "active"],
            retry: ["Nova tentativa", "inactive"],
            succeeded: ["Sincronizado", "active"],
            blocked: ["Erro", "inactive"],
            reconciliation_required: ["Revisão necessária", "inactive"],
        };

        const [syncLabel, syncClass] = syncStatus
            ? (syncLabels[syncStatus.status] || ["Não identificado", "inactive"])
            : ["Não enviado", "inactive"];

        syncBadge.textContent = syncLabel;
        syncBadge.classList.add(syncClass);
        syncCell.append(syncBadge);

        if (syncStatus?.last_error_message) {
            const errorNote = document.createElement("small");
            errorNote.textContent = syncStatus.last_error_message;
            syncCell.append(errorNote);
        }

        actions.append(editButton, syncButton, deleteButton);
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
            syncCell,
            actionsCell,
        );

        productList.append(row);
    });

    productCount.textContent = `${products.length} produto(s)`;
}

async function loadProductSyncStatuses() {
    try {
        const statuses = await apiRequest("/products/sync/status");
        productSyncStatuses = new Map(
            statuses.map((item) => [item.product_id, item])
        );
    } catch (error) {
        productSyncStatuses = new Map();
        console.error(
            "Não foi possível carregar status de sincronização:",
            error,
        );
    }
}

async function loadProducts() {
    clearFeedback(dashboardFeedback);

    productList.innerHTML =
        '<tr><td colspan="7">Carregando produtos...</td></tr>';

    try {
        const query = new URLSearchParams({limit: "100"});

        if (productSearch.value.trim()) {
            query.set("search", productSearch.value.trim());
        }

        if (productStatus.value !== "all") {
            query.set("is_active", productStatus.value);
        }

        products = await apiRequest(`/products?${query.toString()}`);
        await loadProductSyncStatuses();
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

function renderCategoryOptions(selectedCategoryId = null) {
    categorySelect.replaceChildren();
    categorySelect.add(new Option("Selecione uma categoria", ""));

    categories.forEach((category) => {
        categorySelect.add(new Option(category.name, String(category.id)));
    });

    if (
        selectedCategoryId !== null &&
        !categories.some((category) => category.id === selectedCategoryId)
    ) {
        const existing = new Option(
            "Categoria atual indisponível — selecione outra",
            String(selectedCategoryId),
        );
        existing.disabled = true;
        categorySelect.add(existing);
    }

    categorySelect.value = selectedCategoryId
        ? String(selectedCategoryId)
        : "";
}

async function loadCategories() {
    categoriesLoaded = false;
    categoriesLoadError = null;
    categorySelect.disabled = true;

    try {
        const loaded = [];
        let offset = 0;

        while (true) {
            const page = await apiRequest(
                `/categories?is_active=true&offset=${offset}&limit=100`
            );
            loaded.push(...page);

            if (page.length < 100) {
                break;
            }
            offset += page.length;
        }

        categories = loaded;
        categoriesLoaded = true;
        categorySelect.disabled = false;

        const currentProduct = products.find(
            (product) => product.id === editingProductId
        );
        renderCategoryOptions(currentProduct?.category_id ?? null);
    } catch (error) {
        categoriesLoadError = error.message;
        categorySelect.replaceChildren(
            new Option("Categorias indisponíveis", "")
        );
        categorySelect.disabled = true;
        showFeedback(
            dashboardFeedback,
            `Não foi possível carregar as categorias: ${error.message}`,
        );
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
    clearProductImageState();
    renderPendingProductImages();
    renderSavedProductImages([]);
    variantList.replaceChildren();
    document.querySelector("#existing-variants").replaceChildren();
    renderBrandOptions();
    renderCategoryOptions();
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
            variant.size
                ? `Nº ${variant.size} (${variant.size_system || "sistema não definido"})`
                : "Padrão",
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
    clearProductImageState();
    galleryProductId = product.id;
    renderSavedProductImages(product.images || []);

    document.querySelector("#product-name").value = product.name;
    renderBrandOptions(product.brand_entity || null);
    renderCategoryOptions(product.category_id);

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
    clearProductImageState();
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

    if (!categoriesLoaded) {
        showFeedback(
            productFeedback,
            categoriesLoadError
                ? `Erro ao carregar categorias: ${categoriesLoadError}`
                : "Aguarde o carregamento das categorias.",
        );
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

    const selectedCategoryId = categorySelect.value
        ? Number(categorySelect.value)
        : null;

    if (
        !isEditing ||
        selectedCategoryId !== currentProduct?.category_id
    ) {
        payload.category_id = selectedCategoryId;
    }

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
    let savedProductId = productId;
    let productUpdated = false;
    let productSaved = false;

    saveButton.disabled = true;
    saveButton.textContent = "Salvando...";

    try {
        if (isEditing) {
            await apiRequest(`/products/${productId}`, {
                method: "PATCH",
                body: JSON.stringify(payload),
            });
            productUpdated = true;
            productSaved = true;

            for (const variant of variantsToAdd) {
                await apiRequest(`/products/${productId}/variants`, {
                    method: "POST",
                    body: JSON.stringify(variant),
                });
            }
        } else {
            const created = await apiRequest("/products", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            savedProductId = created.id;
            editingProductId = savedProductId;
            productSaved = true;

            variantList.replaceChildren();
            renderExistingVariants(created.variants || []);
            await loadProducts();
        }

        if (selectedImageFiles.length > 0) {
            saveButton.textContent = "Enviando fotos...";
            await uploadPendingProductImages(savedProductId);
        }

        closeProductForm();
        await loadProducts();

        showFeedback(
            dashboardFeedback,
            isEditing
                ? "Produto, variantes e fotos atualizados com sucesso."
                : "Produto cadastrado com sucesso.",
        );
    } catch (error) {
        if (productSaved && savedProductId !== null) {
            editingProductId = savedProductId;
            await loadProducts();

            const savedProduct = products.find(
                (item) => item.id === savedProductId
            );
            if (savedProduct) {
                renderExistingVariants(savedProduct.variants || []);
                renderSavedProductImages(savedProduct.images || []);
            }

            showFeedback(
                productFeedback,
                `Produto salvo, mas uma etapa de fotos ou variantes falhou: ${error.message}`,
            );
        } else {
            showFeedback(
                productFeedback,
                productUpdated
                    ? `Produto atualizado, mas houve falha ao adicionar variante: ${error.message}`
                    : error.message,
            );
            await loadProducts();
        }
    } finally {
        saveButton.disabled = !brandsLoaded;
        saveButton.textContent = editingProductId !== null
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

function closeProductSyncModal() {
    productSyncModal.hidden = true;
    productSyncModal.setAttribute("aria-hidden", "true");
    pendingSyncProduct = null;
    confirmProductSyncButton.disabled = true;
}

async function openProductSyncPreview(product) {
    pendingSyncProduct = product;
    productSyncModal.hidden = false;
    productSyncModal.setAttribute("aria-hidden", "false");
    productSyncDescription.textContent =
        `Validando "${product.name}" antes do envio...`;
    productSyncIssues.replaceChildren();
    confirmProductSyncButton.disabled = true;
    confirmProductSyncButton.textContent = "Validando...";

    try {
        const preview = await apiRequest(
            `/products/${product.id}/sync/preview`
        );

        productSyncDescription.textContent = preview.ready
            ? "Dados validados. O produto será enviado como rascunho, sem publicação automática."
            : "O produto ainda não pode ser enviado. Corrija os itens abaixo.";

        if (preview.issues.length) {
            preview.issues.forEach((issue) => {
                const item = document.createElement("li");
                item.textContent = issue;
                productSyncIssues.append(item);
            });
        } else {
            const item = document.createElement("li");
            item.textContent = "Pronto para sincronização.";
            productSyncIssues.append(item);
        }

        confirmProductSyncButton.disabled = !preview.ready;
        confirmProductSyncButton.textContent = "Enviar para loja";
    } catch (error) {
        productSyncDescription.textContent =
            "Não foi possível validar o produto.";
        const item = document.createElement("li");
        item.textContent = error.message;
        productSyncIssues.append(item);
        confirmProductSyncButton.disabled = true;
        confirmProductSyncButton.textContent = "Envio indisponível";
    }
}

async function confirmProductSync() {
    if (!pendingSyncProduct || confirmProductSyncButton.disabled) {
        return;
    }

    const product = pendingSyncProduct;
    confirmProductSyncButton.disabled = true;
    confirmProductSyncButton.textContent = "Enviando...";

    try {
        const result = await apiRequest(`/products/${product.id}/sync`, {
            method: "POST",
        });

        closeProductSyncModal();
        await loadProducts();

        showFeedback(
            dashboardFeedback,
            result.message || "Produto registrado na fila de sincronização.",
        );
    } catch (error) {
        productSyncDescription.textContent =
            "Não foi possível registrar o envio.";
        productSyncIssues.replaceChildren();

        const item = document.createElement("li");
        item.textContent = error.message;
        productSyncIssues.append(item);

        confirmProductSyncButton.textContent = "Tentar novamente";
        confirmProductSyncButton.disabled = false;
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

    if (button.dataset.action === "sync") {
        await openProductSyncPreview(product);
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

confirmProductSyncButton.addEventListener(
    "click",
    confirmProductSync,
);

cancelProductSyncButton.addEventListener(
    "click",
    closeProductSyncModal,
);

productSyncModal.addEventListener("click", (event) => {
    if (event.target === productSyncModal) {
        closeProductSyncModal();
    }
});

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
    if (event.key === "Escape" && !productSyncModal.hidden) {
        closeProductSyncModal();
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
loadCategories();
