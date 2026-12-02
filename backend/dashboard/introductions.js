(() => {
    "use strict";

    const byId = id => document.getElementById(id);

    const workspace = byId("introductions");
    const container = byId("introductions-list");
    const status = byId("introductions-status");
    const previous = byId("introductions-previous");
    const next = byId("introductions-next");
    const pageLabel = byId("introductions-page");
    const notification = byId("introduction-notification");
    const notificationTitle = byId("introduction-notification-title");

    function dismissNotification() {
        notification.hidden = true;
        notificationTitle.textContent = "";
    }

    byId("introduction-notification-dismiss")
        .addEventListener("click", dismissNotification);

    const API = "/analytics/introductions";
    const PAGE_SIZE = 20;

    let offset = 0;
    let version = 0;
    let controller = null;
    let busy = false;
    let hasMore = false;

    const detailControllers = new Set();

    const roles = {
        recruiter: "Recruiter / Talent Acquisition",
        hiring_manager: "Hiring Manager",
        engineer: "Engineer",
        researcher: "Researcher",
        student: "Student",
        other_professional: "Other professional",
        prefer_not_to_say: "Prefer not to say"
    };

    const eventNames = {
        page_view: "Portfolio opened",
        resume_click: "Resume link clicked",
        project_click: "Project link clicked",
        publication_click: "Publication link clicked",
        contact_click: "Contact link clicked",
        github_click: "GitHub link clicked",
        scroll_depth: "Scroll milestone",
        active_duration: "Active viewing report"
    };

    const dateFormatter = new Intl.DateTimeFormat(
        undefined,
        {
            dateStyle: "medium",
            timeStyle: "medium"
        }
    );

    function formattedDate(value) {
        return dateFormatter.format(new Date(value));
    }

    function element(tag, className, content) {
        const node = document.createElement(tag);

        if (className) node.className = className;

        if (content !== undefined && content !== null) {
            node.textContent = String(content);
        }

        return node;
    }

    function visible() {
        return (
            !workspace.hidden &&
            window.location.hash === "#introductions"
        );
    }

    function clearDetails() {
        detailControllers.forEach(item => item.abort());
        detailControllers.clear();
    }

    function invalidate() {
        version++;

        if (controller) controller.abort();

        clearDetails();
        container.replaceChildren();
    }

    function pagination() {
        previous.disabled = busy || offset === 0;
        next.disabled =
            busy || !hasMore || offset + PAGE_SIZE > 10000;

        pageLabel.textContent =
            `Page ${Math.floor(offset / PAGE_SIZE) + 1}`;

        container.setAttribute(
            "aria-busy", String(busy)
        );
    }

    async function request(path, options = {}) {
        const response = await fetch(path, {
            cache: "no-store",
            credentials: "same-origin",
            ...options
        });

        if (response.status === 401) {
            window.location.replace("/login");
            throw new Error("Authentication required");
        }

        if (!response.ok) {
            throw new Error("Request failed");
        }

        return response;
    }

    function field(label, value) {
        const node = element("div", "intro-dashboard-field");

        node.append(
            element("span", "", label),
            element("strong", "", value)
        );

        return node;
    }

    function renderActivity(node, result) {
        node.replaceChildren();

        node.append(
            element(
                "h3", "",
                "Consented activity snapshot"
            ),
            element(
                "p", "intro-dashboard-muted",
                `Captured by ${formattedDate(
                    result.association_cutoff
                )}. Future activity is excluded.`
            ),
            element(
                "p", "intro-dashboard-muted",
                `${result.retained_event_count} retained of ` +
                `${result.captured_event_count} captured events.`
            )
        );

        const durationEvents = result.events.filter(
            event => event.event_type === "active_duration"
        );

        const duration = durationEvents.reduce(
            (sum, event) => sum + (event.active_seconds || 0),
            0
        );

        if (durationEvents.length) {
            node.append(
                element(
                    "p", "intro-dashboard-duration",
                    `${formatDuration(duration)} estimated active time · ` +
                    `${durationEvents.length} duration reports summarized`
                )
            );
        }

        const scrollEvents = result.events.filter(
            event => event.event_type === "scroll_depth"
        );

        const scrollDepths = scrollEvents
            .map(event => event.scroll_depth)
            .filter(value => Number.isFinite(value));

        if (scrollEvents.length) {
            const maximumScroll = scrollDepths.length
                ? `${Math.max(...scrollDepths)}% maximum scroll`
                : "Scroll depth unavailable";

            node.append(
                element(
                    "p", "intro-dashboard-duration",
                    `${maximumScroll} · ` +
                    `${scrollEvents.length} scroll ` +
                    `milestone${scrollEvents.length === 1 ? "" : "s"} summarized`
                )
            );
        }

        if (result.events.length) {
            const timestamps = result.events
                .map(event => Date.parse(event.recorded_at))
                .filter(value => Number.isFinite(value));

            if (timestamps.length) {
                const span = Math.max(
                    0,
                    Math.round(
                        (
                            Math.max(...timestamps) -
                            Math.min(...timestamps)
                        ) / 1000
                    )
                );

                node.append(
                    element(
                        "p", "intro-dashboard-muted",
                        `${formatDuration(span)} recorded activity span ` +
                        "within retained snapshot events."
                    )
                );
            }
        }

        const events = result.events.filter(
            event =>
                event.event_type !== "active_duration" &&
                event.event_type !== "scroll_depth"
        );

        node.append(
            element(
                "p", "intro-dashboard-muted",
                `${events.length} individual ` +
                `interaction${events.length === 1 ? "" : "s"} available.`
            )
        );

        if (!events.length) {
            node.append(
                element(
                    "p", "intro-dashboard-muted",
                    "No individual recorded interactions remain available."
                )
            );
            return;
        }

        const timeline = element(
            "ol", "intro-dashboard-timeline"
        );

        events.forEach(event => {
            const item = element(
                "li", "intro-dashboard-event"
            );

            item.append(
                element(
                    "strong",
                    "",
                    eventNames[event.event_type] ||
                        formatLabel(event.event_type)
                ),
                element(
                    "span",
                    "intro-dashboard-muted",
                    formattedDate(event.recorded_at)
                )
            );

            if (event.event_target) {
                item.append(
                    element(
                        "span", "",
                        event.event_target === "resume"
                        ? "Resume"
                        : formatLabel(event.event_target)
                    )
                );
            }

            if (event.campaign_company) {
                item.append(
                    element(
                        "span",
                        "intro-dashboard-campaign",
                        `${event.campaign_company} · ` +
                        `${event.campaign_role || "Campaign"}`
                    )
                );
            } else {
                item.append(
                    element(
                        "span", "intro-dashboard-muted",
                        "No managed campaign association"
                    )
                );
            }

            timeline.append(item);
        });

        node.append(timeline);
    }

    function renderCard(record) {
        const card = element(
            "article", "intro-dashboard-card"
        );

        const header = element(
            "div", "intro-dashboard-card-header"
        );

        const identity = element("div");

        identity.append(
            element("h3", "", record.organization),
            element(
                "p", "intro-dashboard-muted",
                `Submitted ${formattedDate(record.created_at)}`
            )
        );

        header.append(
            identity,
            element(
                "span",
                "intro-dashboard-badge",
                "Self-reported · Unverified"
            )
        );

        const fields = element(
            "div", "intro-dashboard-fields"
        );

        const roleName = Object.hasOwn(
            roles, record.professional_role
        )
            ? roles[record.professional_role]
            : "Not provided";

        let association = "Not associated";

        if (record.association_consented) {
            association = record.associated_event_count > 0
                ? `${record.associated_event_count} captured events`
                : "Consent provided; no events captured";
        }

        fields.append(
            field(
                "Professional role",
                roleName
            ),
            field(
                "Organization domain",
                record.organization_domain || "Not provided"
            ),
            field(
                "Activity association",
                association
            ),
            field(
                "Expires",
                formattedDate(record.expires_at)
            )
        );

        const actions = element(
            "div", "intro-dashboard-actions"
        );

        const detail = element(
            "div", "intro-dashboard-detail"
        );

        detail.hidden = true;

        let activeController = null;

        if (
            record.association_consented &&
            record.associated_event_count > 0
        ) {
            const viewButton = element(
                "button", "secondary-btn",
                "View consented activity ↓"
            );

            viewButton.type = "button";
            viewButton.setAttribute(
                "aria-expanded", "false"
            );

            viewButton.addEventListener(
                "click", async () => {
                    if (!detail.hidden) {
                        if (activeController) {
                            activeController.abort();
                        }

                        detail.replaceChildren();
                        detail.hidden = true;

                        viewButton.textContent =
                            "View consented activity ↓";

                        viewButton.setAttribute(
                            "aria-expanded", "false"
                        );

                        return;
                    }

                    const localVersion = version;

                    const aborter = new AbortController();

                    activeController = aborter;
                    detailControllers.add(aborter);

                    detail.hidden = false;

                    viewButton.textContent = "Hide activity ↑";

                    viewButton.setAttribute(
                        "aria-expanded", "true"
                    );

                    detail.replaceChildren(
                        element("p", "", "Loading recorded activity...")
                    );

                    try {
                        const response = await request(
                            `${API}/${encodeURIComponent(record.id)}/activity`,
                            { signal: aborter.signal }
                        );

                        const result = await response.json();

                        if (
                            localVersion !== version ||
                            aborter.signal.aborted ||
                            !visible() ||
                            detail.hidden
                        ) return;

                        renderActivity(detail, result);

                    } catch (error) {
                        if (
                            error.name !== "AbortError" &&
                            localVersion === version &&
                            visible() &&
                            !detail.hidden
                        ) {
                            detail.replaceChildren(
                                element(
                                    "p", "intro-dashboard-muted",
                                    "Activity is unavailable. " +
                                    "The introduction may have expired " +
                                    "or been deleted. Refresh to retry."
                                )
                            );
                        }

                    } finally {
                        detailControllers.delete(aborter);
                    }
                }
            );

            actions.append(viewButton);
        }

        const deleteButton = element(
            "button", "intro-dashboard-delete", "Delete introduction"
        );

        deleteButton.type = "button";

        deleteButton.addEventListener("click", async () => {
            if (!window.confirm(
                "Permanently delete this introduction and its " +
                "activity associations? Independently recorded " +
                "analytics will not be deleted."
            )) return;

            const localVersion = version;

            deleteButton.disabled = true;

            try {
                await request(
                    `${API}/${encodeURIComponent(record.id)}`,
                    { method: "DELETE" }
                );

                if (
                    localVersion === version &&
                    visible()
                ) {
                    notification.hidden = false;

                    notificationTitle.textContent =
                        "Introduction successfully removed";

                    await load(true);
                }

            } catch {
                if (
                    localVersion === version &&
                    visible()
                ) {
                    status.textContent =
                        "Unable to confirm deletion. Please retry.";

                    deleteButton.disabled = false;
                }
            }
        });

        actions.append(deleteButton);

        card.append(header, fields, actions, detail);

        return card;
    }

    async function load(reset = false) {
        if (!visible()) return;

        invalidate();

        if (reset) offset = 0;

        const localVersion = version;

        controller = new AbortController();
        const signal = controller.signal;

        busy = true;
        hasMore = false;

        pagination();

        status.textContent = "Loading introductions...";

        try {
            const response = await request(
                `${API}?limit=${PAGE_SIZE}&offset=${offset}`,
                { signal }
            );

            const result = await response.json();

            if (
                localVersion !== version ||
                signal.aborted ||
                !visible()
            ) return;

            if (!result.introductions.length && offset > 0) {
                offset = Math.max(0, offset - PAGE_SIZE);
                return load();
            }

            hasMore = result.has_more;

            const count = result.introductions.length;

            status.textContent =
                `Showing ${count} unexpired ` +
                `introduction${count === 1 ? "" : "s"}.`;

            if (!count) {
                const empty = element(
                    "div", "intro-dashboard-empty"
                );

                empty.append(
                    element(
                        "h3", "",
                        "No professional introductions yet"
                    ),
                    element(
                        "p", "intro-dashboard-muted",
                        "Voluntary introductions will appear here " +
                        "when someone chooses to share one."
                    )
                );

                container.append(empty);

            } else {
                result.introductions.forEach(record => {
                    container.append(renderCard(record));
                });
            }

        } catch (error) {
            if (
                error.name !== "AbortError" &&
                localVersion === version &&
                visible()
            ) {
                status.textContent =
                    "Unable to load introductions. Refresh to retry.";
            }

        } finally {
            if (localVersion === version) {
                busy = false;
                pagination();
            }
        }
    }

    previous.addEventListener("click", () => {
        if (busy || offset === 0) return;

        offset = Math.max(0, offset - PAGE_SIZE);
        load();
    });

    next.addEventListener("click", () => {
        if (
            busy ||
            !hasMore ||
            offset + PAGE_SIZE > 10000
        ) return;

        offset += PAGE_SIZE;
        load();
    });

    byId("refresh-btn").addEventListener(
        "click", () => load(true)
    );

    window.addEventListener("hashchange", () => {
        if (visible()) {
            load(true);
        } else {
            invalidate();
            dismissNotification();
            busy = false;
            status.textContent = "";
        }
    });

    window.addEventListener("pagehide", () => {
        invalidate();
        dismissNotification();
    });

    window.addEventListener("pageshow", event => {
        if (event.persisted && visible()) load(true);
    });

    if (visible()) load(true);
})();
