document.addEventListener("DOMContentLoaded", () => {
    const widget = document.querySelector(".shalom-chat");
    if (!widget) return;

    const panel = widget.querySelector(".shalom-chat__panel");
    const toggle = widget.querySelector(".shalom-chat__toggle");
    const close = widget.querySelector(".shalom-chat__close");
    const form = widget.querySelector(".shalom-chat__form");
    const input = widget.querySelector("#shalom-chat-input");
    const messages = widget.querySelector(".shalom-chat__messages");
    const interviewStart = widget.querySelector(".shalom-chat__interview-start");
    const history = [];
    let interviewMode = false;

    const adminResults = widget.querySelector("[data-admin-results]");
    const adminList = widget.querySelector("[data-admin-list]");
    const adminTitle = widget.querySelector("[data-admin-title]");
    const adminClose = widget.querySelector("[data-admin-close]");
    const adminButtons = widget.querySelectorAll("[data-admin-view]");
    const adminCount = widget.querySelector("[data-admin-count]");
    let adminCache = null;
    let adminLoading = false;

    const STATUS_LABELS = {
        pendiente: "Pendiente",
        contactar: "Contactar",
        no_seleccionado: "No seleccionada",
    };

    const escapeHtml = (value) =>
        String(value == null ? "" : value).replace(/[&<>"']/g, (char) => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;",
        }[char]));

    function renderAdmin(view) {
        if (!adminList || !adminCache) return;

        const items = view === "top" ? adminCache.top : adminCache.applications;
        if (adminTitle) {
            adminTitle.textContent = view === "top" ? "Mejores candidatas" : "Postulaciones recibidas";
        }
        adminButtons.forEach((button) => {
            button.classList.toggle("is-active", button.dataset.adminView === view);
        });

        if (!items.length) {
            adminList.innerHTML = `<p class="shalom-chat__admin-empty">${
                view === "top"
                    ? "Aún no hay candidatas para destacar."
                    : "Todavía no hay postulaciones recibidas."
            }</p>`;
            return;
        }

        adminList.innerHTML = items
            .map((item, index) => {
                const isTop = view === "top";
                const rank = isTop ? index + 1 : null;
                const status = STATUS_LABELS[item.status] || item.status;
                const contact =
                    isTop && item.email
                        ? `<p class="shalom-chat__candidate-contact">
                               <i class="bi bi-envelope"></i> ${escapeHtml(item.email)}
                               ${item.phone ? ` · <i class="bi bi-telephone"></i> ${escapeHtml(item.phone)}` : ""}
                           </p>`
                        : "";

                return `
                    <article class="shalom-chat__candidate${isTop ? " shalom-chat__candidate--top" : ""}">
                        <div class="shalom-chat__candidate-top">
                            <span class="shalom-chat__candidate-name">
                                ${rank ? `<span class="shalom-chat__candidate-rank">${rank}</span>` : ""}
                                ${escapeHtml(item.name)}
                            </span>
                            <span class="shalom-chat__candidate-score">${item.score}%</span>
                        </div>
                        <p class="shalom-chat__candidate-meta">
                            ${escapeHtml(item.position)} ·
                            <span class="shalom-chat__candidate-status shalom-chat__candidate-status--${escapeHtml(item.status)}">${escapeHtml(status)}</span>
                        </p>
                        <p>${escapeHtml(item.summary)}</p>
                        <div class="shalom-chat__candidate-bar"><span style="width:${Math.max(4, item.score)}%"></span></div>
                        ${contact}
                    </article>`;
            })
            .join("");
    }

    async function loadAdmin(view) {
        if (!adminResults || !adminList) return;
        adminResults.hidden = false;
        panel.classList.add("is-reviewing");

        if (adminCache) {
            renderAdmin(view);
            return;
        }
        if (adminLoading) return;

        adminLoading = true;
        adminList.innerHTML = '<p class="shalom-chat__admin-empty">Cargando postulaciones…</p>';

        try {
            const response = await fetch("/api/chatbot/applications", {
                headers: { Accept: "application/json" },
            });
            if (!response.ok) throw new Error("No se pudieron cargar las postulaciones.");

            adminCache = await response.json();
            if (adminCount) {
                adminCount.textContent = `${adminCache.total} postulación(es) · ${adminCache.pending} pendiente(s)`;
            }
            renderAdmin(view);
        } catch (error) {
            adminList.innerHTML = `<p class="shalom-chat__admin-empty">${escapeHtml(error.message)}</p>`;
        } finally {
            adminLoading = false;
        }
    }

    const setOpen = (open) => {
        panel.hidden = !open;
        toggle.setAttribute("aria-expanded", String(open));
        if (open) {
            input.focus();
            if (adminResults && !adminCache) loadAdmin("top");
        }
    };

    const addMessage = (text, role, isError = false) => {
        const element = document.createElement("p");
        element.className = `shalom-chat__message shalom-chat__message--${role}`;
        if (isError) element.classList.add("shalom-chat__message--error");
        element.textContent = text;
        messages.append(element);
        messages.scrollTop = messages.scrollHeight;
    };

    toggle.addEventListener("click", () => setOpen(panel.hidden));
    close.addEventListener("click", () => setOpen(false));

    adminButtons.forEach((button) => {
        button.addEventListener("click", () => loadAdmin(button.dataset.adminView || "all"));
    });

    if (adminClose) {
        adminClose.addEventListener("click", () => {
            panel.classList.remove("is-reviewing");
            if (adminResults) adminResults.hidden = true;
            input.focus();
        });
    }

    if (interviewStart) {
        interviewStart.addEventListener("click", async () => {
            interviewStart.disabled = true;
            try {
                const response = await fetch("/api/chatbot/interview", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ action: "start" }),
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.error || "No se pudo iniciar la pre-entrevista.");

                interviewMode = true;
                addMessage(data.notice, "assistant");
                addMessage(`Pregunta ${data.progress} de ${data.total}: ${data.question}`, "assistant");
                input.placeholder = "Escribe tu respuesta...";
                input.focus();
            } catch (error) {
                addMessage(error.message, "assistant", true);
                interviewStart.disabled = false;
            }
        });
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const message = input.value.trim();
        if (!message) return;

        addMessage(message, "user");
        input.value = "";
        const sendButton = form.querySelector("button[type='submit']");
        sendButton.disabled = true;

        try {
            if (interviewMode) {
                const response = await fetch("/api/chatbot/interview", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ answer: message }),
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.error || "No se pudo enviar la respuesta.");

                if (data.completed) {
                    addMessage(data.response, "assistant");
                    interviewMode = false;
                    if (interviewStart) interviewStart.disabled = false;
                    input.placeholder = "Escribe tu mensaje...";
                } else {
                    addMessage(`Pregunta ${data.progress} de ${data.total}: ${data.question}`, "assistant");
                }
                return;
            }

            const response = await fetch("/api/chatbot", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ message, history: history.slice(-10) }),
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || "No se pudo enviar el mensaje.");

            addMessage(data.response, "assistant");
            history.push({ role: "user", text: message }, { role: "assistant", text: data.response });
        } catch (error) {
            addMessage(error.message, "assistant", true);
            if (interviewMode) input.value = message;
        } finally {
            sendButton.disabled = false;
            input.focus();
        }
    });
});
