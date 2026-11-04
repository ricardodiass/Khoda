const conversationList = document.querySelector("#conversation-list");
const messagesContainer = document.querySelector("#assistant-messages");
const messageForm = document.querySelector("#assistant-message-form");
const messageInput = document.querySelector("#assistant-message-input");
const sendButton = document.querySelector("#assistant-send-button");
const newConversationButton = document.querySelector("#new-conversation-button");
const conversationTitle = document.querySelector("#conversation-title");
const feedback = document.querySelector("#assistant-feedback");
const logoutButton = document.querySelector("#logout-button");

let conversations = [];
let activeConversationId = null;
let isBusy = false;

function getCookie(name) {
    const prefix = `${name}=`;
    const cookie = document.cookie
        .split("; ")
        .find((item) => item.startsWith(prefix));

    return cookie
        ? decodeURIComponent(cookie.slice(prefix.length))
        : null;
}

function showFeedback(message) {
    feedback.textContent = message;
    feedback.classList.add("is-visible");
}

function clearFeedback() {
    feedback.textContent = "";
    feedback.classList.remove("is-visible");
}

async function apiRequest(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = {
        ...(options.body ? {"Content-Type": "application/json"} : {}),
        ...options.headers,
    };

    if (["POST", "PATCH", "PUT", "DELETE"].includes(method)) {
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

function formatDate(value) {
    if (!value) {
        return "Data indisponível";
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

function renderConversations() {
    conversationList.replaceChildren();

    if (!conversations.length) {
        const empty = document.createElement("p");
        empty.className = "assistant-list-empty";
        empty.textContent = "Suas conversas aparecerão aqui.";
        conversationList.append(empty);
        return;
    }

    for (const conversation of conversations) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "assistant-conversation-item";

        if (conversation.id === activeConversationId) {
            button.classList.add("is-active");
        }

        button.setAttribute(
            "aria-pressed",
            String(conversation.id === activeConversationId),
        );

        const title = document.createElement("strong");
        title.textContent = conversation.title || "Nova conversa";

        const date = document.createElement("span");
        date.textContent = formatDate(conversation.updated_at);

        button.append(title, date);

        button.addEventListener("click", () => {
            selectConversation(conversation.id);
        });

        conversationList.append(button);
    }
}

function renderEmptyState(
    title = "Conversa vazia",
    description = "Envie uma mensagem para começar.",
) {
    messagesContainer.replaceChildren();

    const empty = document.createElement("div");
    empty.className = "assistant-empty-state";

    const image = document.createElement("img");
    image.src = "/static/img/khoda-bear.svg";
    image.alt = "Mascote Khoda";

    const heading = document.createElement("h3");
    heading.textContent = title;

    const paragraph = document.createElement("p");
    paragraph.textContent = description;

    const note = document.createElement("span");
    note.textContent =
        "A geração de respostas por inteligência artificial ainda não está integrada.";

    empty.append(image, heading, paragraph, note);
    messagesContainer.append(empty);
}

function renderMessages(messages) {
    messagesContainer.replaceChildren();

    if (!messages.length) {
        renderEmptyState();
        return;
    }

    for (const message of messages) {
        const item = document.createElement("article");
        item.className = "assistant-message";

        if (message.role === "user") {
            item.classList.add("is-user");
        }

        const content = document.createElement("div");
        content.className = "assistant-message-content";
        content.textContent = message.content;

        const meta = document.createElement("span");
        meta.className = "assistant-message-meta";

        const author = {
            user: "Você",
            assistant: "Khoda",
            system: "Sistema",
            tool: "Ferramenta",
        }[message.role] || "Mensagem";

        meta.textContent = `${author} · ${formatDate(message.created_at)}`;

        item.append(content, meta);
        messagesContainer.append(item);
    }

    messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

async function loadConversations() {
    conversations = await apiRequest("/assistant/conversations");
    renderConversations();
}

async function selectConversation(conversationId) {
    activeConversationId = conversationId;
    renderConversations();

    conversationTitle.textContent = "Carregando conversa...";
    messagesContainer.replaceChildren();

    const loading = document.createElement("p");
    loading.className = "assistant-list-empty";
    loading.textContent = "Carregando mensagens...";
    messagesContainer.append(loading);

    const conversation = await apiRequest(
        `/assistant/conversations/${conversationId}`,
    );

    if (activeConversationId !== conversationId) {
        return;
    }

    conversationTitle.textContent = conversation.title || "Nova conversa";
    renderMessages(conversation.messages);
    renderConversations();
}

function startNewConversation() {
    activeConversationId = null;
    conversationTitle.textContent = "Nova conversa";
    renderConversations();
    renderEmptyState(
        "Nova conversa",
        "Escreva sua primeira mensagem para iniciar uma conversa.",
    );
    clearFeedback();
    messageInput.focus();
}

async function sendMessage(event) {
    event.preventDefault();

    const content = messageInput.value.trim();

    if (!content || isBusy) {
        return;
    }

    isBusy = true;
    sendButton.disabled = true;
    newConversationButton.disabled = true;
    messageInput.disabled = true;
    clearFeedback();

    try {
        if (activeConversationId === null) {
            const title = content.split("\n")[0].slice(0, 180);

            const conversation = await apiRequest(
                "/assistant/conversations",
                {
                    method: "POST",
                    body: JSON.stringify({title}),
                },
            );

            activeConversationId = conversation.id;
        }

        const conversationId = activeConversationId;

        const submission = await apiRequest(
            `/assistant/conversations/${conversationId}/messages`,
            {
                method: "POST",
                body: JSON.stringify({content}),
            },
        );

        messageInput.value = "";

        await loadConversations();
        await selectConversation(conversationId);

        showFeedback(
            submission.notice
                || (
                    submission.assistant_message
                        ? "Resposta gerada pelo Khoda."
                        : "Mensagem registrada."
                ),
        );
    } catch (error) {
        showFeedback(
            error instanceof Error
                ? error.message
                : "Erro inesperado ao enviar a mensagem.",
        );
    } finally {
        isBusy = false;
        sendButton.disabled = false;
        newConversationButton.disabled = false;
        messageInput.disabled = false;
        messageInput.focus();
    }
}

async function logout() {
    logoutButton.disabled = true;
    clearFeedback();

    try {
        await apiRequest("/auth/logout", {
            method: "POST",
        });

        window.location.assign("/");
    } catch (error) {
        showFeedback(
            error instanceof Error
                ? error.message
                : "Não foi possível encerrar a sessão.",
        );

        logoutButton.disabled = false;
    }
}

messageForm.addEventListener("submit", sendMessage);

newConversationButton.addEventListener("click", startNewConversation);

messageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        messageForm.requestSubmit();
    }
});

logoutButton.addEventListener("click", logout);

async function initializeAssistant() {
    try {
        await loadConversations();

        if (conversations.length) {
            await selectConversation(conversations[0].id);
        }
    } catch (error) {
        showFeedback(
            error instanceof Error
                ? error.message
                : "Não foi possível carregar o histórico.",
        );
    }
}

initializeAssistant();
