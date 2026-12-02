"use strict";

(() => {
    const API = "/analytics/sessions";

    const PAGE_SIZE = 20;
    const EVENT_PAGE_SIZE = 50;
    const MAX_OFFSET = 10000;

    const workspace = document.getElementById("session-activity");
    const list = document.getElementById("session-list");
    const status = document.getElementById("session-status");

    const dateRange = document.getElementById("date-range");
    const refreshButton = document.getElementById("refresh-btn");

    const attributionFilter = document.getElementById(
        "session-attribution-filter"
    );

    const periodLabel = document.getElementById(
        "session-period-label"
    );

    const previousButton = document.getElementById("session-prev");
    const nextButton = document.getElementById("session-next");
    const pageLabel = document.getElementById("session-page-label");

    const formatter = new Intl.NumberFormat("en-US");

    const dateFormatter = new Intl.DateTimeFormat(
        undefined,
        {
            dateStyle: "medium",
            timeStyle: "short",
        }
    );

    const timelineDateFormatter = new Intl.DateTimeFormat(
        undefined,
        {
            weekday: "long",
            year: "numeric",
            month: "long",
            day: "numeric",
        }
    );

    const timeFormatter = new Intl.DateTimeFormat(
        undefined,
        {
            hour: "numeric",
            minute: "2-digit",
            second: "2-digit",
        }
    );

    const attributionLabels = {
        single_campaign: "Single campaign",
        mixed: "Mixed attribution",
        unattributed: "Unattributed",
    };

    const attributionClasses = {
        single_campaign: "single-campaign",
        mixed: "mixed",
        unattributed: "unattributed",
    };

    const eventLabels = {
        page_view: "Portfolio opened",
        resume_click: "Resume link clicked",
        project_click: "Project link clicked",
        github_click: "GitHub link clicked",
        publication_click: "Publication link clicked",
        contact_click: "Contact link clicked",
        scroll_depth: "Scroll milestone recorded",
    };

    const iconPaths = {
        desktop: [
            "M3 4h18v13H3z",
            "M8 21h8M12 17v4",
        ],
        mobile: [
            "M7 2h10v20H7z",
            "M11 18h2",
        ],
        tablet: [
            "M5 2h14v20H5z",
            "M11 18h2",
        ],
        page_view: [
            "M3 4h18v16H3z",
            "M3 8h18",
        ],
        resume_click: [
            "M6 2h8l4 4v16H6z",
            "M9 12h6M9 16h6",
        ],
        project_click: [
            "M3 7h7l2 2h9v11H3z",
        ],
        github_click: [
            "M9 8l-4 4 4 4",
            "M15 8l4 4-4 4",
        ],
        publication_click: [
            "M12 5v15",
            "M3 4h5l4 3 4-3h5v15h-5l-4 2-4-2H3z",
        ],
        contact_click: [
            "M3 5h18v14H3z",
            "M3 6l9 7 9-7",
        ],
        scroll_depth: [
            "M12 3v17",
            "M6 14l6 6 6-6",
        ],
        unknown: [
            "M4 12h4l2-5 4 10 2-5h4",
        ],
    };

    let page = 0;
    let asOf = null;
    let hasNext = false;

    let requestVersion = 0;
    let listController = null;
    let detailControllers = new Set();

    let wasVisible = false;
    let detailNumber = 0;

    function element(tag, className = "", text = null) {
        const node = document.createElement(tag);

        if (className) {
            node.className = className;
        }

        if (text !== null) {
            node.textContent = String(text);
        }

        return node;
    }

    function icon(name) {
        const namespace = "http://www.w3.org/2000/svg";

        const svg = document.createElementNS(
            namespace, "svg"
        );

        svg.setAttribute("viewBox", "0 0 24 24");
        svg.setAttribute("fill", "none");
        svg.setAttribute("stroke", "currentColor");
        svg.setAttribute("stroke-width", "1.7");
        svg.setAttribute("stroke-linecap", "round");
        svg.setAttribute("stroke-linejoin", "round");
        svg.setAttribute("aria-hidden", "true");

        const paths = iconPaths[name] || iconPaths.unknown;

        paths.forEach(value => {
            const path = document.createElementNS(
                namespace, "path"
            );

            path.setAttribute("d", value);
            svg.appendChild(path);
        });

        return svg;
    }

    function feedback(node, message, kind = "") {
        node.textContent = message;
        node.dataset.kind = kind;
    }

    function formatDate(value) {
        return dateFormatter.format(new Date(value));
    }

    function duration(seconds) {
        const total = Math.max(
            0, Math.round(Number(seconds) || 0)
        );

        if (total >= 3600) {
            const hours = Math.floor(total / 3600);
            const minutes = Math.floor((total % 3600) / 60);

            return `${hours}h ${minutes}m`;
        }

        return formatDuration(total);
    }

    function formatDevice(value) {
        const devices = {
            desktop: "Desktop",
            mobile: "Mobile",
            tablet: "Tablet",
            unknown: "Unknown device",
        };

        return devices[value] || "Unknown device";
    }

    function formatSource(value) {
        if (!value || value === "direct_or_unknown") {
            return "Referrer unavailable";
        }

        const friendlySources = {
            "linkedin.com": "LinkedIn",
            "github.com": "GitHub",
            "google.com": "Google",
        };

        return Object.hasOwn(friendlySources, value)
            ? friendlySources[value]
            : formatLabel(value);
    }

    function sourceLabel(sources) {
        if (sources.length === 0) {
            return "Referrer unavailable";
        }

        if (sources.length > 1) {
            return "Multiple referral sources";
        }

        return formatSource(sources[0]);
    }

    function attributionDescription(summary) {
        if (summary.attribution === "unattributed") {
            return "No managed campaign association.";
        }

        const count = summary.campaign_count;

        const label = `${count} recorded campaign association` +
            (count === 1 ? "" : "s");

        return summary.has_unattributed_activity
            ? `${label} and unattributed activity.`
            : `${label} within this date range.`;
    }

    async function request(url, signal) {
        const response = await fetch(url, {
            credentials: "same-origin",
            cache: "no-store",
            signal,
        });

        if (response.status === 401) {
            window.location.replace("/login");
            throw new Error("Authentication required");
        }

        if (!response.ok) {
            const error = new Error("Unable to load activity");

            error.status = response.status;
            throw error;
        }

        return response.json();
    }

    function cancelRequests() {
        requestVersion++;

        listController?.abort();
        listController = null;

        detailControllers.forEach(controller => {
            controller.abort();
        });

        detailControllers.clear();
    }

    function updatePagination(loading = false) {
        previousButton.disabled = loading || page === 0;

        nextButton.disabled =
            loading ||
            !hasNext ||
            (page + 1) * PAGE_SIZE > MAX_OFFSET;

        pageLabel.textContent = `Page ${page + 1}`;
    }

    function metric(label, value) {
        const node = element("div", "session-metric");

        node.append(
            element("strong", "", value),
            element("span", "", label)
        );

        return node;
    }

    function renderEmpty() {
        const empty = element("div", "session-empty");

        empty.append(
            element("h3", "", "No recorded sessions"),
            element(
                "p",
                "",
                "Try another date range or attribution filter."
            )
        );

        list.appendChild(empty);
    }

    function eventDescription(event) {
        if (event.event_type === "page_view") {
            return formatSource(
                event.referrer_domain || "direct_or_unknown"
            );
        }

        if (event.event_target === "resume") {
            return "Resume";
        }

        return event.event_target
            ? formatLabel(event.event_target)
            : "";
    }

    function renderEvent(event) {
        const row = element("li", "session-event");

        const symbol = element("div", "session-event-icon");
        symbol.appendChild(icon(event.event_type));

        const content = element(
            "div", "session-event-content"
        );

        content.appendChild(
            element(
                "strong",
                "",
                eventLabels[event.event_type] ||
                    formatLabel(event.event_type)
            )
        );

        const description = eventDescription(event);

        if (description) {
            content.appendChild(
                element("p", "", description)
            );
        }

        content.appendChild(
            element(
                "p",
                "session-event-campaign",
                event.campaign
                    ? `${event.campaign.company} · ${event.campaign.role}`
                    : "Unattributed event"
            )
        );

        if (event.utm_source) {
            content.appendChild(
                element(
                    "p",
                    "",
                    `UTM source: ${formatLabel(event.utm_source)}`
                )
            );
        }

        const time = element(
            "time",
            "",
            timeFormatter.format(new Date(event.recorded_at))
        );

        time.dateTime = event.recorded_at;
        time.title = formatDate(event.recorded_at);

        row.append(symbol, content, time);

        return row;
    }

    function renderDetail(body, container, reload) {
        container.replaceChildren();

        if (body.campaigns.length > 0) {
            container.appendChild(
                element("h4", "", "Recorded campaign associations")
            );

            const campaigns = element(
                "div", "session-detail-campaigns"
            );

            body.campaigns.forEach(campaign => {
                const label = element(
                    "div", "session-campaign-label"
                );

                label.append(
                    element("strong", "", campaign.company),
                    element("span", "", campaign.role)
                );

                campaigns.appendChild(label);
            });

            container.appendChild(campaigns);

            if (body.summary.campaign_count > body.campaigns.length) {
                container.appendChild(
                    element(
                        "p",
                        "session-feedback",
                        "Additional campaign associations exist."
                    )
                );
            }
        }

        if (body.summary.has_unattributed_activity &&
            body.summary.campaign_count > 0) {
            container.appendChild(
                element(
                    "p",
                    "session-feedback",
                    "This session also includes unattributed activity."
                )
            );
        }

        const durationNote = element(
            "div", "session-duration-note"
        );

        const durationContent = element("div");

        durationContent.append(
            element(
                "strong",
                "",
                duration(body.summary.active_seconds)
            ),
            element(
                "span",
                "",
                " estimated active time · " +
                `${body.duration_event_count} duration reports summarized`
            )
        );

        durationNote.appendChild(durationContent);

        durationNote.appendChild(
            element(
                "p",
                "session-feedback",
                `${duration(body.summary.recorded_span_seconds)} recorded activity span`
            )
        );

        container.appendChild(durationNote);

        if (body.summary.scroll_event_count > 0) {
            const scrollNote = element(
                "div", "session-duration-note"
            );

            scrollNote.append(
                element(
                    "strong", "",
                    body.summary.max_scroll_depth == null
                        ? "Scroll depth unavailable"
                        : `${body.summary.max_scroll_depth}% maximum scroll`
                ),
                element(
                    "span", "",
                    ` · ${body.summary.scroll_event_count} scroll ` +
                    `milestone${body.summary.scroll_event_count === 1 ? "" : "s"} summarized`
                )
            );

            container.appendChild(scrollNote);
        }

        container.appendChild(
            element(
                "p",
                "session-feedback",
                `${body.summary.event_count} raw recorded events · ` +
                `${body.summary.timeline_event_count} individual interactions`
            )
        );

        container.appendChild(
            element("h4", "", "Recorded activity timeline")
        );

        container.appendChild(
            element(
                "p",
                "session-feedback",
                "Server-recorded timestamps displayed in your local time."
            )
        );

        if (body.events.length === 0) {
            const empty = element("div", "session-empty");

            empty.append(
                element("h3", "", "No individual interactions"),
                element(
                    "p",
                    "",
                    "No individual interactions are available on this page. Scroll and duration reports are summarized separately."
                )
            );

            container.appendChild(empty);

        } else {
            const timeline = element("ol", "session-timeline");

            let previousDate = null;

            body.events.forEach(event => {
                const localDate = timelineDateFormatter.format(
                    new Date(event.recorded_at)
                );

                if (localDate !== previousDate) {
                    const divider = element(
                        "li",
                        "session-feedback",
                        localDate
                    );

                    timeline.appendChild(divider);
                    previousDate = localDate;
                }

                timeline.appendChild(renderEvent(event));
            });

            container.appendChild(timeline);
        }

        if (body.offset > 0 || body.has_more) {
            const pagination = element(
                "div",
                "session-pagination session-detail-pagination"
            );

            const previous = element(
                "button", "secondary-btn", "Previous"
            );

            const next = element(
                "button", "secondary-btn", "Next"
            );

            previous.type = "button";
            next.type = "button";

            previous.disabled = body.offset === 0;

            next.disabled =
                !body.has_more ||
                body.offset + EVENT_PAGE_SIZE > MAX_OFFSET;

            previous.addEventListener("click", () => {
                reload(
                    Math.max(0, body.offset - EVENT_PAGE_SIZE)
                );
            });

            next.addEventListener("click", () => {
                reload(body.offset + EVENT_PAGE_SIZE);
            });

            pagination.append(
                previous,
                element(
                    "span",
                    "",
                    `Activity page ${
                        Math.floor(body.offset / EVENT_PAGE_SIZE) + 1
                    }`
                ),
                next
            );

            container.appendChild(pagination);
        }
    }

    function renderSession(summary, windowData, listVersion) {
        const card = element("article", "session-card");
        const body = element("div", "session-card-summary");

        const header = element("div", "session-card-header");

        const avatar = element("div", "session-avatar");

        avatar.appendChild(
            icon(
                summary.device_types.length === 1
                    ? summary.device_types[0]
                    : "unknown"
            )
        );

        const heading = element("div", "session-heading");

        const devices = summary.device_types.length > 1
            ? "Multiple device categories"
            : formatDevice(summary.device_types[0]);

        const campaigns = summary.campaigns || [];

        if (
            summary.attribution === "single_campaign" &&
            campaigns.length === 1
        ) {
            heading.append(
                element("h3", "", campaigns[0].company),
                element("p", "", campaigns[0].role),
                element(
                    "p", "",
                    formatDate(summary.first_recorded_at)
                )
            );

        } else if (summary.attribution === "mixed") {
            heading.append(
                element("h3", "", "Mixed campaign activity"),
                element(
                    "p", "",
                    formatDate(summary.first_recorded_at)
                )
            );

        } else {
            heading.append(
                element(
                    "h3", "",
                    formatDate(summary.first_recorded_at)
                )
            );
        }

        heading.append(
            element(
                "p",
                "",
                `${devices} · ${sourceLabel(summary.referral_sources)}`
            )
        );

        if (summary.resume_clicks > 0) {
            const engagement = element(
                "p", "session-resume-indicator"
            );

            engagement.append(
                icon("resume_click"),
                element("span", "", "Resume interaction")
            );

            heading.append(engagement);
        }

        const badge = element(
            "span",
            "session-attribution " +
                (attributionClasses[summary.attribution] || ""),
            attributionLabels[summary.attribution] || "Unknown"
        );

        header.append(avatar, heading, badge);

        const attribution = element(
            "p",
            "session-attribution-description",
            attributionDescription(summary)
        );

        const campaignPreview = element(
            "div", "session-detail-campaigns"
        );

        if (summary.attribution === "mixed") {
            campaigns.slice(0, 3).forEach(campaign => {
                const label = element(
                    "div", "session-campaign-label"
                );

                label.append(
                    element("strong", "", campaign.company),
                    element("span", "", campaign.role)
                );

                campaignPreview.append(label);
            });

            if (summary.campaign_count > 3) {
                campaignPreview.append(
                    element(
                        "p",
                        "session-feedback",
                        `+${summary.campaign_count - 3} additional campaigns`
                    )
                );
            }
        }

        const metrics = element("div", "session-metrics");

        metrics.append(
            metric(
                "Estimated active time",
                duration(summary.active_seconds)
            ),
            metric(
                "Recorded activity span",
                duration(summary.recorded_span_seconds)
            ),
            metric(
                "Interactions",
                formatter.format(summary.timeline_event_count)
            ),
            metric(
                "Maximum scroll",
                summary.max_scroll_depth == null
                    ? "Not recorded"
                    : `${summary.max_scroll_depth}%`
            ),
            metric(
                "Page views",
                formatter.format(summary.page_views)
            ),
            metric(
                "Resume clicks",
                formatter.format(summary.resume_clicks)
            ),
            metric(
                "Project clicks",
                formatter.format(summary.project_clicks)
            )
        );

        const footer = element("div", "session-card-footer");

        const info = element(
            "p",
            "",
            `${formatter.format(summary.timeline_event_count)} ` +
            `${summary.timeline_event_count === 1
                ? "interaction"
                : "interactions"} · Last recorded ` +
            formatDate(summary.last_recorded_at)
        );

        const toggle = element(
            "button",
            "session-expand-btn",
            "View activity ↓"
        );

        toggle.type = "button";
        toggle.setAttribute("aria-expanded", "false");

        const detail = element("div", "session-detail");

        // DOM identifier is generated locally, not from the session UUID.
        detail.id = `session-detail-${++detailNumber}`;

        detail.hidden = true;
        toggle.setAttribute("aria-controls", detail.id);

        let detailVersion = 0;
        let controller = null;

        async function loadDetail(offset = 0) {
            controller?.abort();

            const version = ++detailVersion;
            const currentController = new AbortController();

            controller = currentController;
            detailControllers.add(currentController);

            const isCurrent = () => (
                version === detailVersion &&
                listVersion === requestVersion &&
                !workspace.hidden &&
                !detail.hidden
            );

            detail.setAttribute("aria-busy", "true");

            const loading = element(
                "p", "session-feedback", "Loading recorded activity..."
            );

            loading.setAttribute("role", "status");
            detail.replaceChildren(loading);

            try {
                const params = new URLSearchParams({
                    days: String(windowData.days),
                    as_of: windowData.as_of,
                    limit: String(EVENT_PAGE_SIZE),
                    offset: String(offset),
                });

                const sessionId = encodeURIComponent(
                    summary.session_id
                );

                const data = await request(
                    `${API}/${sessionId}?${params}`,
                    currentController.signal
                );

                if (!isCurrent()) return;

                renderDetail(data, detail, loadDetail);

            } catch (error) {
                if (
                    error.name === "AbortError" ||
                    !isCurrent()
                ) {
                    return;
                }

                const message = element(
                    "p",
                    "session-feedback",
                    error.status === 404
                        ? "Activity is no longer available in this date range."
                        : "Unable to load activity. Please try again."
                );

                message.dataset.kind = "error";

                const retry = element(
                    "button", "secondary-btn", "Retry"
                );

                retry.type = "button";

                retry.addEventListener("click", () => {
                    loadDetail(offset);
                });

                detail.replaceChildren(message, retry);

            } finally {
                detailControllers.delete(currentController);

                if (isCurrent()) {
                    detail.setAttribute("aria-busy", "false");
                }
            }
        }

        toggle.addEventListener("click", () => {
            const expanded = detail.hidden;

            detail.hidden = !expanded;

            toggle.setAttribute(
                "aria-expanded",
                String(expanded)
            );

            toggle.textContent = expanded
                ? "Hide activity ↑"
                : "View activity ↓";

            card.classList.toggle("is-expanded", expanded);

            if (expanded) {
                loadDetail();
            } else {
                detailVersion++;
                controller?.abort();

                detail.replaceChildren();
                detail.setAttribute("aria-busy", "false");
            }
        });

        footer.append(info, toggle);

        body.append(header, attribution);

        if (campaignPreview.childElementCount > 0) {
            body.append(campaignPreview);
        }

        body.append(metrics, footer);

        card.append(body, detail);

        return card;
    }

    async function loadSessions() {
        if (workspace.hidden) return;

        cancelRequests();

        const version = requestVersion;
        const currentController = new AbortController();

        listController = currentController;

        const days = dateRange.value;

        list.replaceChildren();
        list.setAttribute("aria-busy", "true");

        feedback(status, "Loading recorded sessions...");
        updatePagination(true);

        try {
            const params = new URLSearchParams({
                days,
                attribution: attributionFilter.value,
                limit: String(PAGE_SIZE),
                offset: String(page * PAGE_SIZE),
            });

            if (asOf !== null) {
                params.set("as_of", asOf);
            }

            const data = await request(
                `${API}?${params}`,
                currentController.signal
            );

            if (
                version !== requestVersion ||
                workspace.hidden
            ) {
                return;
            }

            asOf = data.as_of;
            hasNext = data.has_more;

            periodLabel.textContent =
                `${formatDate(data.since)} — ${formatDate(data.as_of)}`;

            if (data.sessions.length === 0 && page > 0) {
                page--;
                return loadSessions();
            }

            if (data.sessions.length === 0) {
                renderEmpty();
            } else {
                data.sessions.forEach(summary => {
                    list.appendChild(
                        renderSession(summary, data, version)
                    );
                });
            }

            feedback(
                status,
                data.sessions.length
                    ? `Showing ${data.sessions.length} recorded sessions.`
                    : ""
            );

        } catch (error) {
            if (
                error.name === "AbortError" ||
                version !== requestVersion
            ) {
                return;
            }

            hasNext = false;

            feedback(
                status,
                "Unable to load sessions. Use Refresh to try again.",
                "error"
            );

        } finally {
            if (version === requestVersion) {
                list.setAttribute("aria-busy", "false");
                updatePagination();
            }
        }
    }

    function resetWindow() {
        page = 0;
        asOf = null;
        loadSessions();
    }

    attributionFilter.addEventListener("change", () => {
        page = 0;
        loadSessions();
    });

    dateRange.addEventListener("change", resetWindow);
    refreshButton.addEventListener("click", resetWindow);

    previousButton.addEventListener("click", () => {
        if (previousButton.disabled) return;

        page--;
        loadSessions();
    });

    nextButton.addEventListener("click", () => {
        if (nextButton.disabled) return;

        page++;
        loadSessions();
    });

    function updateVisibility() {
        const visible = !workspace.hidden;

        if (visible === wasVisible) return;

        wasVisible = visible;

        if (visible) {
            resetWindow();
        } else {
            cancelRequests();
            list.replaceChildren();
            list.setAttribute("aria-busy", "false");
            feedback(status, "");
        }
    }

    // Navigation remains controlled by campaigns.js.
    // Observe workspace visibility instead of competing with its router.
    const observer = new MutationObserver(updateVisibility);

    observer.observe(workspace, {
        attributes: true,
        attributeFilter: ["hidden"],
    });

    updateVisibility();
})();
