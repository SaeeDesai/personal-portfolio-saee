
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(
    path.join(__dirname, "..", "analytics.js"),
    "utf8"
);

const TOKEN_A = "pp_" + "a".repeat(43);
const TOKEN_B = "pp_" + "b".repeat(43);

const SESSION_ID = "11111111-1111-4111-8111-111111111111";

const RESUME_LINK = "resume/SaeeDesai_Resume_AIML.pdf";

const PROJECT_LINK =
    "https://github.com/SaeeDesai/inference-reliability-gateway";


function createStorage(values = new Map()) {
    return {
        getItem(key) {
            return values.get(key) ?? null;
        },

        setItem(key, value) {
            values.set(key, String(value));
        },

        removeItem(key) {
            values.delete(key);
        },
    };
}


function createEventTarget() {
    const listeners = new Map();

    return {
        addEventListener(type, callback) {
            if (!listeners.has(type)) {
                listeners.set(type, []);
            }

            listeners.get(type).push(callback);
        },

        emit(type, event = {}) {
            for (const callback of listeners.get(type) || []) {
                callback(event);
            }
        },
    };
}


function createBrowser(options = {}) {
    const requests = [];
    const timers = [];
    const sessionValues = options.sessionValues || new Map();
    const localValues = new Map();

    if (options.optOut) {
        localValues.set("pp_analytics_opt_out", "true");
    }

    const location = new URL(
        options.url || "http://localhost:8000/"
    );

    const navigator = {
        globalPrivacyControl: options.gpc || false,
        doNotTrack: options.dnt || null,
    };

    const localStorage = createStorage(localValues);

    if (options.blockStorage) {
        localStorage.getItem = () => {
            throw new Error("Storage unavailable");
        };
    }

    const sessionStorage = createStorage(sessionValues);

    const window = Object.assign(createEventTarget(), {
        location,
        screen: { width: 1440 },
        doNotTrack: options.windowDnt || null,
        innerHeight: 1000,
        scrollY: 0,
    });

    const document = Object.assign(createEventTarget(), {
        referrer: options.referrer || "",
        documentElement: {
            scrollHeight: 3000,
        },
        visibilityState: "visible",
        hasFocus: () => true,
    });

    const context = vm.createContext({
        window,
        document,
        navigator,
        localStorage,
        sessionStorage,
        URL,
        URLSearchParams,

        crypto: {
            randomUUID: () => SESSION_ID,
        },

        setInterval(callback, milliseconds) {
            timers.push({ callback, milliseconds });
            return timers.length;
        },

        async fetch(url, requestOptions) {
            requests.push({
                url,
                method: requestOptions.method,
                credentials: requestOptions.credentials,
                referrerPolicy: requestOptions.referrerPolicy,
                keepalive: requestOptions.keepalive,
                body: JSON.parse(requestOptions.body),
            });

            if (options.rejectFetch) {
                throw new Error("Simulated network failure");
            }

            return { ok: true, status: 201 };
        },
    });

    vm.runInContext(source, context, {
        filename: "analytics.js",
    });

    return {
        requests,
        timers,
        sessionValues,
        localValues,
        localStorage,
        navigator,
        window,
        document,

        click(href) {
            document.emit("click", {
                target: {
                    closest() {
                        return {
                            getAttribute() {
                                return href;
                            },
                        };
                    },
                },
            });
        },

        scrollTo(depth) {
            window.scrollY = (
                document.documentElement.scrollHeight -
                window.innerHeight
            ) * depth / 100;

            window.emit("scroll");
        },

        eventBodies() {
            return requests.map(request => request.body);
        },
    };
}


// Campaign attribution


test("valid campaign token is included in page views", () => {
    const browser = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
    });

    assert.equal(browser.requests.length, 1);

    const body = browser.requests[0].body;

    assert.equal(body.event_type, "page_view");
    assert.equal(body.campaign_token, TOKEN_A);
});


test("campaign token is included in tracked link clicks", () => {
    const browser = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
    });

    browser.click(RESUME_LINK);
    browser.click(PROJECT_LINK);

    const events = browser.eventBodies();

    assert.deepEqual(
        events.map(event => event.event_type),
        ["page_view", "resume_click", "project_click"]
    );

    for (const event of events) {
        assert.equal(event.campaign_token, TOKEN_A);
    }
});


test("campaign token is included in scroll events", () => {
    const browser = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
    });

    browser.scrollTo(100);

    const events = browser.eventBodies().filter(
        event => event.event_type === "scroll_depth"
    );

    assert.equal(events.length, 4);

    assert.deepEqual(
        events.map(event => event.scroll_depth),
        [25, 50, 75, 100]
    );

    for (const event of events) {
        assert.equal(event.campaign_token, TOKEN_A);
    }
});


test("campaign token is included in active duration events", () => {
    const browser = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
    });

    const tick = browser.timers.find(
        timer => timer.milliseconds === 1000
    );

    const report = browser.timers.find(
        timer => timer.milliseconds === 15000
    );

    for (let i = 0; i < 5; i++) {
        tick.callback();
    }

    report.callback();

    const event = browser.eventBodies().find(
        body => body.event_type === "active_duration"
    );

    assert.ok(event);
    assert.equal(event.active_seconds, 5);
    assert.equal(event.campaign_token, TOKEN_A);
});


test("ordinary visits omit the campaign token field", () => {
    const browser = createBrowser();

    browser.click(RESUME_LINK);

    for (const body of browser.eventBodies()) {
        assert.equal(
            Object.hasOwn(body, "campaign_token"),
            false
        );
    }
});


for (const [name, value] of [
    ["empty", ""],
    ["invalid prefix", "invalid_campaign"],
    ["too short", "pp_" + "a".repeat(42)],
    ["too long", "pp_" + "a".repeat(44)],
    ["invalid character", "pp_" + "a".repeat(42) + "!"],
    ["whitespace", TOKEN_A + " "],
]) {
    test(`malformed token ignored: ${name}`, () => {
        const browser = createBrowser({
            url:
                "http://localhost:8000/?c=" +
                encodeURIComponent(value),
        });

        assert.equal(browser.requests.length, 1);

        assert.equal(
            Object.hasOwn(
                browser.requests[0].body,
                "campaign_token"
            ),
            false
        );
    });
}


test("duplicate campaign parameters are ignored", () => {
    const browser = createBrowser({
        url:
            `http://localhost:8000/?c=${TOKEN_A}` +
            `&c=${TOKEN_B}`,
    });

    assert.equal(
        Object.hasOwn(
            browser.requests[0].body,
            "campaign_token"
        ),
        false
    );
});


test("identical duplicate campaign parameters are ignored", () => {
    const browser = createBrowser({
        url:
            `http://localhost:8000/?c=${TOKEN_A}` +
            `&c=${TOKEN_A}`,
    });

    assert.equal(
        Object.hasOwn(
            browser.requests[0].body,
            "campaign_token"
        ),
        false
    );
});


test("attribution changes between documents in the same session", () => {
    const sessionValues = new Map();

    const first = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
        sessionValues,
    });

    const second = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_B}`,
        sessionValues,
    });

    const ordinary = createBrowser({
        sessionValues,
    });

    const a = first.requests[0].body;
    const b = second.requests[0].body;
    const untagged = ordinary.requests[0].body;

    assert.equal(a.session_id, b.session_id);
    assert.equal(b.session_id, untagged.session_id);

    assert.equal(a.campaign_token, TOKEN_A);
    assert.equal(b.campaign_token, TOKEN_B);

    assert.equal(
        Object.hasOwn(untagged, "campaign_token"),
        false
    );
});


test("campaign tokens are not written to browser storage", () => {
    const browser = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
    });

    assert.deepEqual(
        Array.from(browser.sessionValues.entries()),
        [["pp_session_id", SESSION_ID]]
    );

    assert.equal(browser.localValues.size, 0);
});


test("legacy UTM attribution works alongside managed campaigns", () => {
    const browser = createBrowser({
        url:
            `http://localhost:8000/?c=${TOKEN_A}` +
            "&utm_source=linkedin" +
            "&utm_medium=social" +
            "&utm_campaign=portfolio_test",
    });

    const body = browser.requests[0].body;

    assert.equal(body.campaign_token, TOKEN_A);
    assert.equal(body.utm_source, "linkedin");
    assert.equal(body.utm_medium, "social");
    assert.equal(body.utm_campaign, "portfolio_test");
});


test("arbitrary UTM labels are normalized", () => {
    const browser = createBrowser({
        url:
            "http://localhost:8000/" +
            "?utm_source=private_company",
    });

    assert.equal(
        browser.requests[0].body.utm_source,
        "other"
    );
});


// Privacy controls


for (const [name, options] of [
    ["analytics opt-out", { optOut: true }],
    ["Global Privacy Control", { gpc: true }],
    ["navigator Do Not Track", { dnt: "1" }],
    ["window Do Not Track", { windowDnt: "1" }],
    ["unavailable local storage", { blockStorage: true }],
]) {
    test(`collector respects ${name}`, () => {
        const browser = createBrowser({
            ...options,
            url: `http://localhost:8000/?c=${TOKEN_A}`,
        });

        browser.click(RESUME_LINK);
        browser.scrollTo(100);

        assert.equal(browser.requests.length, 0);
        assert.equal(browser.sessionValues.size, 0);
    });
}


test("opting out after page load prevents further requests", () => {
    const browser = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
    });

    assert.equal(browser.requests.length, 1);

    browser.localStorage.setItem(
        "pp_analytics_opt_out",
        "true"
    );

    browser.click(RESUME_LINK);
    browser.scrollTo(100);

    assert.equal(browser.requests.length, 1);
});


test("enabling GPC after page load prevents further requests", () => {
    const browser = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
    });

    browser.navigator.globalPrivacyControl = true;

    browser.click(RESUME_LINK);
    browser.scrollTo(100);

    assert.equal(browser.requests.length, 1);
});


test("requests exclude credentials and referrer information", () => {
    const browser = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
    });

    const request = browser.requests[0];

    assert.equal(request.method, "POST");
    assert.equal(request.credentials, "omit");
    assert.equal(request.referrerPolicy, "no-referrer");
    assert.equal(request.keepalive, true);
});


test("full URL and arbitrary query data are not transmitted", () => {
    const browser = createBrowser({
        url:
            `http://localhost:8000/?c=${TOKEN_A}` +
            "&email=private@example.com&private=secret",
    });

    const body = browser.requests[0].body;

    assert.deepEqual(
        Object.keys(body).sort(),
        [
            "campaign_token",
            "device_type",
            "event_type",
            "page_path",
            "referrer_domain",
            "session_id",
            "utm_campaign",
            "utm_medium",
            "utm_source",
        ].sort()
    );

    assert.equal(
        body.page_path,
        "/personal-portfolio-saee/"
    );

    assert.equal(
        JSON.stringify(body).includes("private@example.com"),
        false
    );
});


// Environment and reliability checks


test("local requests use the local backend", () => {
    const browser = createBrowser();

    assert.equal(
        browser.requests[0].url,
        "http://localhost:8001/events"
    );
});


test("production requests use the approved backend", () => {
    const browser = createBrowser({
        url:
            "https://saeedesai.github.io/" +
            `personal-portfolio-saee/?c=${TOKEN_A}`,
    });

    assert.equal(
        browser.requests[0].url,
        "https://portfoliopulse-rev3.onrender.com/events"
    );

    assert.equal(
        browser.requests[0].body.campaign_token,
        TOKEN_A
    );
});


test("unapproved origins do not generate requests", () => {
    const browser = createBrowser({
        url: `https://example.com/?c=${TOKEN_A}`,
    });

    assert.equal(browser.requests.length, 0);
});


test("unapproved production paths do not generate requests", () => {
    const browser = createBrowser({
        url:
            "https://saeedesai.github.io/" +
            `another-project/?c=${TOKEN_A}`,
    });

    assert.equal(browser.requests.length, 0);
});


test("unrecognized links are not tracked", () => {
    const browser = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
    });

    browser.click("https://example.com/");

    assert.equal(browser.requests.length, 1);
});


test("scroll milestones are not reported twice", () => {
    const browser = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
    });

    browser.scrollTo(100);
    browser.scrollTo(50);
    browser.scrollTo(100);

    const events = browser.eventBodies().filter(
        event => event.event_type === "scroll_depth"
    );

    assert.equal(events.length, 4);
});


test("network failures do not escape the collector", async () => {
    const browser = createBrowser({
        url: `http://localhost:8000/?c=${TOKEN_A}`,
        rejectFetch: true,
    });

    browser.click(RESUME_LINK);

    await new Promise(resolve => setImmediate(resolve));

    assert.equal(browser.requests.length, 2);
});
