
"use strict";

(() => {
    const API = "/analytics/managed-campaigns";
    const PAGE_SIZE = 12;

    const isLocal = ["localhost", "127.0.0.1"].includes(
        window.location.hostname
    );

    document.getElementById("environment-label").textContent =
        isLocal ? "Local development" : "Private analytics workspace";

    const portfolioURL = isLocal
        ? "http://localhost:8000/"
        : "https://saeedesai.github.io/personal-portfolio-saee/";

    const manager = document.getElementById("campaign-manager");
    const overview = document.getElementById("overview-workspace");
    const sessionWorkspace = document.getElementById("session-activity");
    const introductionsWorkspace = document.getElementById("introductions");
    const introductionDateRange = document.getElementById("date-range");
    const workspaceTitle = document.getElementById("workspace-title");
    const workspaceSubtitle = document.getElementById("workspace-subtitle");
    const exportButton = document.getElementById("export-btn");

    const dateRange = document.getElementById("date-range");
    const refreshButton = document.getElementById("refresh-btn");

    const newButton = document.getElementById("new-campaign-btn");
    const createPanel = document.getElementById("campaign-create-panel");
    const createdPanel = document.getElementById("campaign-created-panel");

    const form = document.getElementById("campaign-form");
    const companyInput = document.getElementById("campaign-company");
    const submitButton = document.getElementById("create-campaign-btn");
    const cancelButton = document.getElementById("cancel-campaign-btn");
    const formStatus = document.getElementById("campaign-form-status");

    const createdLink = document.getElementById("created-campaign-link");
    const createdLinkStatus = document.getElementById("created-link-status");
    const copyCreatedButton = document.getElementById("copy-created-link");

    const list = document.getElementById("managed-campaign-list");
    const status = document.getElementById("campaign-status");
    const periodLabel = document.getElementById("campaign-period-label");

    const previousButton = document.getElementById("campaign-prev");
    const nextButton = document.getElementById("campaign-next");
    const pageLabel = document.getElementById("campaign-page-label");

    const filters = document.querySelectorAll("[data-campaign-state]");

    const navLinks = document.querySelectorAll(".nav-link");

    const formatter = new Intl.NumberFormat("en-US");

    const channelLabels = {
        job_application: "Job application",
        recruiter_outreach: "Recruiter outreach",
        referral: "Referral",
        linkedin: "LinkedIn",
        networking: "Networking",
        other: "Other",
    };

    let state = "active";
    let page = 0;
    let hasNext = false;
    let requestVersion = 0;
    let creating = false;

    function element(tag, className, text) {
        const node = document.createElement(tag);

        if (className) {
            node.className = className;
        }

        if (text !== undefined) {
            node.textContent = String(text);
        }

        return node;
    }

    function feedback(node, message, kind = "") {
        node.textContent = message;
        node.dataset.kind = kind;
    }

    function campaignLink(token) {
        const url = new URL(portfolioURL);
        url.searchParams.set("c", token);
        return url.toString();
    }

    function formatDate(value) {
        return new Date(value).toLocaleDateString("en-US", {
            year: "numeric",
            month: "short",
            day: "numeric",
        });
    }

    async function request(url, options = {}) {
        const response = await fetch(url, {
            ...options,
            credentials: "same-origin",
            cache: "no-store",
        });

        if (response.status === 401) {
            window.location.replace("/login");
            throw new Error("Session expired");
        }

        if (!response.ok) {
            const error = new Error("Campaign request failed");
            error.status = response.status;
            throw error;
        }

        return response.json();
    }

    async function copyLink(input, messageNode) {
        try {
            await navigator.clipboard.writeText(input.value);

            feedback(
                messageNode,
                "Link copied to clipboard!",
                "success"
            );

        } catch {
            input.focus();
            input.select();

            feedback(
                messageNode,
                "Link selected. Use your device's copy command."
            );
        }
    }

    function toggleCreate(show) {
        createPanel.hidden = !show;

        newButton.setAttribute(
            "aria-expanded",
            String(show)
        );

        newButton.textContent = show
            ? "Close form"
            : "+ New campaign";

        if (show) {
            companyInput.focus();
        }
    }

    function updateFilters() {
        filters.forEach(button => {
            button.setAttribute(
                "aria-pressed",
                String(button.dataset.campaignState === state)
            );
        });
    }

    function updatePagination(loading = false) {
        previousButton.disabled = loading || page === 0;
        nextButton.disabled = loading || !hasNext;

        pageLabel.textContent = `Page ${page + 1}`;
    }

    function renderEmpty() {
        const empty = element("div", "campaign-empty");

        let heading;
        let description;

        if (state === "archived") {
            heading = "No archived campaigns";
            description =
                "Completed campaigns will appear here after archiving.";
        } else {
            heading = "Ready for your next opportunity?";
            description =
                "Create a dedicated portfolio link to start measuring " +
                "engagement with your applications and outreach.";
        }

        empty.append(
            element("h3", "", heading),
            element("p", "", description)
        );

        if (state !== "archived") {
            const button = element(
                "button",
                "",
                "Create your first campaign"
            );

            button.type = "button";

            button.addEventListener("click", () => {
                toggleCreate(true);
                createPanel.scrollIntoView({ block: "start" });
            });

            empty.appendChild(button);
        }

        list.appendChild(empty);
    }

    function metric(label, value) {
        const wrapper = element("div", "campaign-card-metric");

        wrapper.append(
            element("strong", "", formatter.format(value)),
            element("span", "", label)
        );

        return wrapper;
    }

    function renderCampaign(campaign) {
        const archived = campaign.archived_at !== null;
        const metrics = campaign.metrics;

        const card = element(
            "article",
            archived
                ? "managed-campaign-card is-archived"
                : "managed-campaign-card"
        );

        const header = element("div", "campaign-card-header");

        const avatar = element(
            "div",
            "campaign-avatar",
            Array.from(campaign.company)[0].toUpperCase()
        );

        avatar.setAttribute("aria-hidden", "true");

        const heading = element("div", "campaign-card-heading");

        heading.append(
            element("h3", "", campaign.company),
            element("p", "", campaign.role)
        );

        header.append(
            avatar,
            heading,
            element(
                "span",
                "campaign-state",
                archived ? "Archived" : "Active"
            )
        );

        const channel = element(
            "span",
            "campaign-channel-label",
            channelLabels[campaign.channel] || "Other"
        );

        const metricGrid = element("div", "campaign-card-metrics");

        metricGrid.append(
            metric("Sessions", metrics.sessions),
            metric("Resume clicks", metrics.resume_clicks),
            metric("Project clicks", metrics.project_clicks),
            metric("Page views", metrics.page_views),
            metric("Publication clicks", metrics.publication_clicks),
            metric("Contact clicks", metrics.contact_clicks)
        );

        const conversion = element("div", "campaign-conversion");

        const conversionHeader = element(
            "div",
            "campaign-conversion-header"
        );

        conversionHeader.append(
            element("span", "metric-label", "Resume conversion"),
            element(
                "strong",
                "",
                metrics.sessions
                    ? `${metrics.resume_conversion_rate.toFixed(1)}%`
                    : "—"
            )
        );

        conversion.appendChild(conversionHeader);

        if (metrics.sessions > 0) {
            const progress = element("progress");

            progress.max = 100;
            progress.value = metrics.resume_conversion_rate;

            progress.setAttribute(
                "aria-label",
                "Percentage of attributed sessions with resume clicks"
            );

            conversion.append(
                progress,
                element(
                    "p",
                    "campaign-meta",
                    `${metrics.resume_click_sessions} of ` +
                    `${metrics.sessions} recorded sessions ` +
                    "included a resume click."
                )
            );
        } else {
            conversion.appendChild(
                element(
                    "p",
                    "campaign-meta",
                    "No attributed sessions in this date range yet."
                )
            );
        }

        const createdDate = element(
            "p",
            "campaign-meta",
            `Created ${formatDate(campaign.created_at)}`
        );

        const footer = element("div", "campaign-card-footer");

        if (!archived) {
            const linkRow = element("div", "campaign-link-row");

            const input = element("input");
            input.type = "text";
            input.readOnly = true;
            input.value = campaignLink(campaign.public_token);

            input.setAttribute(
                "aria-label",
                `Shareable link for ${campaign.company}`
            );

            const copyButton = element(
                "button",
                "",
                "Copy link"
            );

            copyButton.type = "button";

            const copyStatus = element("p", "campaign-feedback");
            copyStatus.setAttribute("role", "status");

            copyButton.addEventListener("click", () => {
                copyLink(input, copyStatus);
            });

            linkRow.append(input, copyButton);

            const archiveButton = element(
                "button",
                "campaign-archive-btn",
                "Archive campaign"
            );

            archiveButton.type = "button";

            archiveButton.addEventListener("click", async () => {
                const confirmed = window.confirm(
                    `Archive the campaign for ${campaign.company}?\n\n` +
                    "Historical analytics will be preserved, but " +
                    "future events will no longer be attributed."
                );

                if (!confirmed) return;

                archiveButton.disabled = true;

                try {
                    await request(
                        `${API}/${campaign.id}/archive`,
                        { method: "POST" }
                    );

                    if (
                        createdLink.value ===
                        campaignLink(campaign.public_token)
                    ) {
                        createdPanel.hidden = true;
                        createdLink.value = "";
                    }

                    await loadCampaigns();

                } catch {
                    feedback(
                        copyStatus,
                        "Unable to archive. Please try again.",
                        "error"
                    );

                    archiveButton.disabled = false;
                }
            });

            footer.append(
                linkRow,
                copyStatus,
                archiveButton
            );
        } else {
            footer.appendChild(
                element(
                    "p",
                    "campaign-meta",
                    `Archived ${formatDate(campaign.archived_at)}. ` +
                    "Historical analytics are retained."
                )
            );
        }

        card.append(
            header,
            channel,
            metricGrid,
            conversion,
            createdDate,
            footer
        );

        return card;
    }

    async function loadCampaigns() {
        if (manager.hidden) return;

        const version = ++requestVersion;

        const selectedDays = dateRange.value;

        periodLabel.textContent =
            `Showing engagement for the selected range: ` +
            `${dateRange.selectedOptions[0].textContent}.`;

        list.setAttribute("aria-busy", "true");
        list.replaceChildren();

        feedback(status, "Loading campaigns...");
        updatePagination(true);

        try {
            const params = new URLSearchParams({
                days: selectedDays,
                state,
                limit: String(PAGE_SIZE + 1),
                offset: String(page * PAGE_SIZE),
            });

            const campaigns = await request(`${API}?${params}`);

            if (version !== requestVersion) return;

            if (campaigns.length === 0 && page > 0) {
                page--;
                return loadCampaigns();
            }

            hasNext = campaigns.length > PAGE_SIZE;

            const visibleCampaigns = campaigns.slice(0, PAGE_SIZE);

            if (visibleCampaigns.length === 0) {
                renderEmpty();
            } else {
                visibleCampaigns.forEach(campaign => {
                    list.appendChild(renderCampaign(campaign));
                });
            }

            feedback(
                status,
                visibleCampaigns.length
                    ? `Showing ${visibleCampaigns.length} ` +
                    `campaign${visibleCampaigns.length === 1 ? "" : "s"}.`
                    : ""
            );

        } catch {
            if (version !== requestVersion) return;

            hasNext = false;

            feedback(
                status,
                "Unable to load campaigns. Use Refresh to try again.",
                "error"
            );

        } finally {
            if (version === requestVersion) {
                list.setAttribute("aria-busy", "false");
                updatePagination();
            }
        }
    }

    newButton.addEventListener("click", () => {
        toggleCreate(createPanel.hidden);
    });

    cancelButton.addEventListener("click", () => {
        if (creating) return;

        toggleCreate(false);
        newButton.focus();
    });

    form.addEventListener("submit", async event => {
        event.preventDefault();

        if (creating) return;

        const payload = {
            company: form.elements.company.value.trim(),
            role: form.elements.role.value.trim(),
            channel: form.elements.channel.value,
        };

        if (!payload.company || !payload.role) {
            feedback(
                formStatus,
                "Enter both a company and a role or purpose.",
                "error"
            );
            return;
        }

        creating = true;
        submitButton.disabled = true;
        cancelButton.disabled = true;
        newButton.disabled = true;

        feedback(formStatus, "Creating your campaign...");

        try {
            const campaign = await request(API, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify(payload),
            });

            createdLink.value = campaignLink(campaign.public_token);
            createdPanel.hidden = false;

            feedback(
                createdLinkStatus,
                "Campaign created successfully.",
                "success"
            );

            form.reset();
            feedback(formStatus, "");
            toggleCreate(false);

            state = "active";
            page = 0;

            updateFilters();

            copyCreatedButton.focus();

            await loadCampaigns();

        } catch (error) {
            feedback(
                formStatus,
                error.status === 422
                    ? "Check your campaign details and try again."
                    : "Unable to confirm creation. Refresh before retrying.",
                "error"
            );

        } finally {
            creating = false;
            submitButton.disabled = false;
            cancelButton.disabled = false;
            newButton.disabled = false;
        }
    });

    copyCreatedButton.addEventListener("click", () => {
        copyLink(createdLink, createdLinkStatus);
    });

    document.getElementById("dismiss-created-panel")
        .addEventListener("click", () => {
            createdPanel.hidden = true;
            createdLink.value = "";
            newButton.focus();
        });

    filters.forEach(button => {
        button.addEventListener("click", () => {
            state = button.dataset.campaignState;
            page = 0;

            updateFilters();
            loadCampaigns();
        });
    });

    previousButton.addEventListener("click", () => {
        if (page === 0) return;

        page--;
        loadCampaigns();
    });

    nextButton.addEventListener("click", () => {
        if (!hasNext) return;

        page++;
        loadCampaigns();
    });

    dateRange.addEventListener("change", () => {
        page = 0;
        loadCampaigns();
    });

    refreshButton.addEventListener("click", loadCampaigns);

    function updateWorkspace() {
        const hash = window.location.hash;
        const showCampaigns = hash === "#campaign-manager";
        const showSessions = hash === "#session-activity";
        const showIntroductions = hash === "#introductions";

        manager.hidden = !showCampaigns;
        sessionWorkspace.hidden = !showSessions;
        introductionsWorkspace.hidden = !showIntroductions;
        introductionDateRange.hidden = showIntroductions;

        overview.hidden =
            showCampaigns || showSessions || showIntroductions;

        workspaceTitle.textContent = showCampaigns
            ? "Campaign Manager"
            : showSessions
                ? "Session Activity"
                : showIntroductions
                    ? "Professional Introductions"
                    : "Analytics Overview";

        workspaceSubtitle.textContent = showCampaigns
            ? "Manage your outreach links and understand campaign engagement."
            : showSessions
                ? "Explore recorded interactions across temporary browsing sessions."
                : showIntroductions
                    ? "Manage voluntary, consent-based professional introductions."
                    : "Understand how visitors engage with your work.";

        exportButton.hidden =
            showCampaigns || showSessions || showIntroductions;

        document.getElementById("dashboard-status").hidden =
            showCampaigns || showSessions || showIntroductions;

        const activeHash = hash || "#overview";

        navLinks.forEach(link => {
            const selected =
                link.getAttribute("href") === activeHash;

            link.classList.toggle("active", selected);

            if (selected) {
                link.setAttribute("aria-current", "location");
            } else {
                link.removeAttribute("aria-current");
            }
        });

        if (showCampaigns) {
            window.scrollTo(0, 0);
            loadCampaigns();
        } else {
            requestVersion++;

            if (showSessions || showIntroductions) {
                window.scrollTo(0, 0);
                return;
            }

            const sectionId = {
                "#overview": "overview",
                "#traffic": "traffic",
                "#engagement": "engagement",
                "#acquisition": "acquisition",
            }[hash];

            if (sectionId) {
                requestAnimationFrame(() => {
                    document.getElementById(sectionId)
                        ?.scrollIntoView({ block: "start" });
                });
            }
        }
    }

    window.addEventListener("hashchange", updateWorkspace);

    updateWorkspace();
})();
