(() => {
    "use strict";

    const isLocal =
        ["localhost", "127.0.0.1"].includes(
            window.location.hostname
        );

    const isProduction =
        window.location.origin === "https://saeedesai.github.io" &&
        window.location.pathname === "/personal-portfolio-saee/";

    if (!isLocal && !isProduction) return;

    const API = isLocal
        ? "http://localhost:8001"
        : "https://portfoliopulse-rev3.onrender.com";

    const byId = id => document.getElementById(id);

    const section = byId("professional-introduction");
    const form = byId("introduction-form");
    const organization = byId("intro-organization");
    const role = byId("intro-role");
    const domain = byId("intro-domain");
    const storageConsent = byId("intro-storage-consent");
    const associationConsent = byId("intro-association-consent");
    const associationNote = byId("intro-association-note");

    const submitButton = byId("intro-submit");
    const status = byId("intro-status");
    const receipt = byId("intro-receipt");
    const receiptCode = byId("intro-receipt-code");

    const deletionForm = byId("intro-deletion-form");
    const deletionCode = byId("intro-deletion-code");
    const deletionStatus = byId("intro-deletion-status");
    const deleteButton = byId("intro-delete-submit");

    const codePattern = /^ppi_[A-Za-z0-9_-]{43}$/;

    const uuidPattern =
        /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

    let submitting = false;
    let deleting = false;
    let receiptExpiry = null;
    let lifecycleGeneration = 0;

    function feedback(node, message, kind = "") {
        node.textContent = message;
        node.dataset.kind = kind;
    }

    function eligibleSession() {
        try {
            if (
                navigator.globalPrivacyControl === true ||
                navigator.doNotTrack === "1" ||
                window.doNotTrack === "1" ||
                localStorage.getItem(
                    "pp_analytics_opt_out"
                ) === "true"
            ) {
                return null;
            }

            const id = sessionStorage.getItem("pp_session_id");

            return id && uuidPattern.test(id)
                ? id
                : null;

        } catch {
            return null;
        }
    }

    function synchronizeConsent() {
        const available = Boolean(eligibleSession());

        associationConsent.disabled = !available;

        if (!available) {
            associationConsent.checked = false;

            associationNote.textContent =
                "Activity association is unavailable with your " +
                "current privacy preferences or session settings. " +
                "You can still submit a standalone introduction.";

        } else {
            associationNote.textContent =
                "Activity association is optional and off by default.";
        }

        submitButton.disabled =
            submitting || !storageConsent.checked;
    }

    function normalizeOrganization(value) {
        return value.normalize("NFKC").trim();
    }

    function validOrganization(value) {
        return (
            value.length >= 2 &&
            value.length <= 120 &&
            /\p{L}/u.test(value) &&
            /^[\p{L}\p{N} &.,'’()-]+$/u.test(value) &&
            !/(?:\d[\s().-]*){7,}/.test(value) &&
            !/\b(?:https?|mailto|www)\b/i.test(value)
        );
    }

    function validDomain(value) {
        if (!value) return true;

        if (value.length > 253) return false;

        const labels = value.split(".");

        if (labels.length < 2) return false;

        if (!labels.every(label =>
            /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label)
        )) {
            return false;
        }

        if (!/^[a-z]{2,63}$/.test(labels.at(-1))) {
            return false;
        }

        if (/\.(local|localhost|internal|invalid)$/.test(value)) {
            return false;
        }

        return !new Set([
            "gmail.com", "yahoo.com", "outlook.com",
            "hotmail.com", "icloud.com", "proton.me",
            "protonmail.com", "aol.com"
        ]).has(value);
    }

    async function post(path, payload) {
        return fetch(API + path, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            credentials: "omit",
            cache: "no-store",
            referrerPolicy: "no-referrer",
            body: JSON.stringify(payload)
        });
    }

    function requestError(response) {
        if (response.status === 429) {
            return "Too many requests. Please try again in a minute.";
        }

        if (response.status === 422) {
            return "Please check the information and consent selections.";
        }

        return "Unable to complete the request. Please try again.";
    }

    function clearReceipt() {
        receiptCode.value = "";
        receiptExpiry = null;
        byId("intro-receipt-description").textContent = "";
        receipt.hidden = true;
        form.hidden = false;
    }

    storageConsent.addEventListener(
        "change", synchronizeConsent
    );

    section.addEventListener(
        "toggle", synchronizeConsent
    );

    window.addEventListener(
        "focus", synchronizeConsent
    );

    window.addEventListener(
        "storage", synchronizeConsent
    );

    document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible") {
            synchronizeConsent();
        }
    });

    const preference = byId("analytics-preference");

    if (preference) {
        preference.addEventListener(
            "click",
            () => queueMicrotask(synchronizeConsent)
        );
    }

    form.addEventListener("submit", async event => {
        event.preventDefault();

        if (submitting) return;

        synchronizeConsent();

        if (!storageConsent.checked) return;

        const organizationValue =
            normalizeOrganization(organization.value);

        const domainValue =
            domain.value.trim().toLowerCase();

        if (!validOrganization(organizationValue)) {
            feedback(
                status,
                "Provide an organization name only, " +
                "without email addresses, phone numbers or URLs.",
                "error"
            );
            organization.focus();
            return;
        }

        if (!validDomain(domainValue)) {
            feedback(
                status,
                "Provide an organization domain such as " +
                "example.com, not an email address or URL.",
                "error"
            );
            domain.focus();
            return;
        }

        // Evaluate privacy preferences again at submission.
        const sessionId = associationConsent.checked
            ? eligibleSession()
            : null;

        const payload = {
            organization: organizationValue,
            professional_role: role.value || null,
            organization_domain: domainValue || null,
            storage_consent: true,
            consent_version: "1.0",
            association_consent: Boolean(sessionId),
            ...(sessionId ? { session_id: sessionId } : {})
        };

        const generation = lifecycleGeneration;

        submitting = true;
        synchronizeConsent();

        feedback(status, "Submitting introduction...");

        try {
            const response = await post(
                "/introductions", payload
            );

            if (generation !== lifecycleGeneration) return;

            if (response.status !== 201) {
                feedback(
                    status,
                    requestError(response),
                    "error"
                );
                return;
            }

            const result = await response.json();

            if (generation !== lifecycleGeneration) return;

            if (!codePattern.test(result.deletion_code)) {
                throw new Error("Invalid receipt");
            }

            receiptCode.value = result.deletion_code;
            receiptExpiry = result.expires_at;

            const count = result.associated_event_count;

            byId("intro-receipt-description").textContent =
                count > 0
                    ? `${count} previously recorded events associated. ` +
                      "Future activity will not be linked."
                    : "Saved without an activity association.";

            form.reset();
            form.hidden = true;
            receipt.hidden = false;

            feedback(status, "Introduction saved.", "success");

        } catch {
            if (generation !== lifecycleGeneration) return;

            feedback(
                status,
                "The submission could not be confirmed. " +
                "Please try again later or use the contact links.",
                "error"
            );

        } finally {
            if (generation === lifecycleGeneration) {
                submitting = false;
                synchronizeConsent();
            }
        }
    });

    byId("intro-copy-code").addEventListener(
        "click",
        async () => {
            const generation = lifecycleGeneration;

            if (!codePattern.test(receiptCode.value)) return;

            try {
                await navigator.clipboard.writeText(
                    receiptCode.value
                );

                if (generation !== lifecycleGeneration) return;

                feedback(
                    status,
                    "Deletion code copied. Keep it private.",
                    "success"
                );

            } catch {
                if (generation !== lifecycleGeneration) return;

                receiptCode.focus();
                receiptCode.select();

                feedback(
                    status,
                    "Select and copy the deletion code manually."
                );
            }
        }
    );


    byId("intro-save-receipt").addEventListener(
        "click", () => {
            const code = receiptCode.value;

            if (!codePattern.test(code) || !receiptExpiry) {
                feedback(
                    status,
                    "A deletion receipt is not available.",
                    "error"
                );
                return;
            }

            let objectURL = null;
            let link = null;

            try {
                const expiry = new Date(receiptExpiry);

                if (Number.isNaN(expiry.getTime())) {
                    throw new Error("Invalid expiry");
                }

                const receiptText = [
                    "PRIVATE PROFESSIONAL INTRODUCTION RECEIPT",
                    "",
                    "Keep this file secure. Anyone with the code",
                    "below can delete your introduction.",
                    "",
                    "Deletion code:",
                    code,
                    "",
                    "Expiration:",
                    expiry.toISOString(),
                    "",
                    "To delete your introduction:",
                    window.location.origin +
                        window.location.pathname +
                        "#contact",
                    "",
                    "1. Open the professional introduction section.",
                    "2. Expand Delete a previous introduction.",
                    "3. Enter your private deletion code.",
                    "4. Confirm deletion.",
                    "",
                    "No account is required.",
                    "Deleting an introduction does not delete",
                    "independently collected analytics.",
                    "",
                    "Introductions expire after 30 days.",
                    "Physical cleanup may occur later during",
                    "periodic maintenance.",
                    "",
                    "This receipt was created locally in your",
                    "browser. It was not uploaded to the server."
                ].join("\n");

                const file = new Blob(
                    [receiptText],
                    { type: "text/plain;charset=utf-8" }
                );

                objectURL = URL.createObjectURL(file);

                link = document.createElement("a");
                link.href = objectURL;
                link.download = "private-introduction-receipt.txt";

                document.body.append(link);
                link.click();

                feedback(
                    status,
                    "Receipt download requested. Keep the file private.",
                    "success"
                );

            } catch {
                feedback(
                    status,
                    "Unable to save the receipt. Copy your code instead.",
                    "error"
                );

            } finally {
                if (link) link.remove();

                if (objectURL) {
                    const url = objectURL;

                    setTimeout(
                        () => URL.revokeObjectURL(url),
                        1000
                    );
                }
            }
        }
    );

    byId("intro-done").addEventListener("click", () => {
        clearReceipt();
        feedback(status, "");
        synchronizeConsent();
    });

    deletionForm.addEventListener(
        "submit", async event => {
            event.preventDefault();

            if (deleting) return;

            const code = deletionCode.value.trim();

            if (!codePattern.test(code)) {
                feedback(
                    deletionStatus,
                    "Enter a valid private deletion code.",
                    "error"
                );
                return;
            }

            if (!window.confirm(
                "Delete the introduction and its activity associations?"
            )) {
                return;
            }

            const generation = lifecycleGeneration;

            deleting = true;
            deleteButton.disabled = true;

            feedback(
                deletionStatus,
                "Processing deletion..."
            );

            try {
                const response = await post(
                    "/introductions/delete",
                    { deletion_code: code }
                );

                if (generation !== lifecycleGeneration) return;

                if (response.status !== 204) {
                    feedback(
                        deletionStatus,
                        requestError(response),
                        "error"
                    );
                    return;
                }

                if (receiptCode.value === code) {
                    clearReceipt();
                    feedback(status, "");
                }

                deletionForm.reset();

                feedback(
                    deletionStatus,
                    "Deletion request completed. If the code " +
                    "matched a stored introduction, it has been removed.",
                    "success"
                );

            } catch {
                if (generation !== lifecycleGeneration) return;

                feedback(
                    deletionStatus,
                    "Unable to confirm deletion. Please try again.",
                    "error"
                );

            } finally {
                if (generation === lifecycleGeneration) {
                    deleting = false;
                    deleteButton.disabled = false;
                }
            }
        }
    );

    // Invalidate asynchronous UI operations and clear sensitive
    // form state before navigation or back-forward caching.
    function resetPageState() {
        lifecycleGeneration += 1;

        submitting = false;
        deleting = false;
        deleteButton.disabled = false;

        clearReceipt();
        deletionForm.reset();
        form.reset();

        receiptCode.value = "";
        deletionCode.value = "";

        feedback(status, "");
        feedback(deletionStatus, "");

        synchronizeConsent();
    }

    window.addEventListener("pagehide", resetPageState);

    window.addEventListener("pageshow", event => {
        if (event.persisted) {
            resetPageState();
        }
    });

    form.reset();
    deletionForm.reset();
    synchronizeConsent();

    // Reveal only after both submit handlers are installed.
    section.hidden = false;
})();
