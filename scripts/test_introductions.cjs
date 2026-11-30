"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(
    path.join(__dirname, "..", "introductions.js"),
    "utf8"
);

const CODE_A = "ppi_" + "a".repeat(43);
const CODE_B = "ppi_" + "b".repeat(43);

const SESSION_ID =
    "11111111-1111-4111-8111-111111111111";


function deferred() {
    let resolve;
    let reject;

    const promise = new Promise((res, rej) => {
        resolve = res;
        reject = rej;
    });

    return { promise, resolve, reject };
}


function eventTarget() {
    const listeners = new Map();

    return {
        addEventListener(type, handler) {
            if (!listeners.has(type)) {
                listeners.set(type, []);
            }

            listeners.get(type).push(handler);
        },

        emit(type, event = {}) {
            return Promise.all(
                (listeners.get(type) || []).map(
                    handler => handler(event)
                )
            );
        },
    };
}


function element() {
    return Object.assign(eventTarget(), {
        value: "",
        textContent: "",
        checked: false,
        disabled: false,
        hidden: false,
        dataset: {},
        focus() {},
        select() {},
    });
}


function receiptResponse(code = CODE_A) {
    return {
        status: 201,

        async json() {
            return {
                deletion_code: code,
                expires_at: "2026-12-30T18:00:00Z",
                associated_event_count: 3,
            };
        },
    };
}


function createBrowser(options = {}) {
    const elements = new Map();
    const requests = [];
    const clipboard = [];

    const localValues = new Map();

    const sessionValues = new Map([
        ["pp_session_id", SESSION_ID],
    ]);

    if (options.optOut) {
        localValues.set("pp_analytics_opt_out", "true");
    }

    function byId(id) {
        if (!elements.has(id)) {
            elements.set(id, element());
        }

        return elements.get(id);
    }

    byId("professional-introduction").hidden = true;
    byId("intro-receipt").hidden = true;

    byId("introduction-form").reset = () => {
        for (const id of [
            "intro-organization",
            "intro-role",
            "intro-domain",
        ]) {
            byId(id).value = "";
        }

        byId("intro-storage-consent").checked = false;
        byId("intro-association-consent").checked = false;
    };

    byId("intro-deletion-form").reset = () => {
        byId("intro-deletion-code").value = "";
    };

    const window = Object.assign(eventTarget(), {
        location: new URL("http://localhost:8000/"),
        confirm: () => true,
    });

    const document = Object.assign(eventTarget(), {
        getElementById: byId,
        visibilityState: "visible",
    });

    const navigator = {
        globalPrivacyControl: false,
        doNotTrack: null,

        clipboard: {
            writeText(value) {
                const pending = deferred();

                clipboard.push({
                    value,
                    ...pending,
                });

                return pending.promise;
            },
        },
    };

    function createStorage(values) {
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

    const context = vm.createContext({
        window,
        document,
        navigator,
        localStorage: createStorage(localValues),
        sessionStorage: createStorage(sessionValues),
        URL,
        queueMicrotask,
        setTimeout,

        fetch(url, options) {
            const pending = deferred();

            requests.push({
                url,
                body: JSON.parse(options.body),
                credentials: options.credentials,
                cache: options.cache,
                referrerPolicy: options.referrerPolicy,
                ...pending,
            });

            return pending.promise;
        },
    });

    vm.runInContext(source, context, {
        filename: "introductions.js",
    });

    return {
        byId,
        window,
        document,
        requests,
        clipboard,
        localValues,
        sessionValues,

        submit(association = true) {
            byId("intro-organization").value =
                "Synthetic Research Lab";

            byId("intro-role").value = "researcher";
            byId("intro-domain").value = "example.com";

            byId("intro-storage-consent").checked = true;

            byId("intro-association-consent").checked =
                association;

            return byId("introduction-form").emit(
                "submit",
                { preventDefault() {} }
            );
        },

        delete(code) {
            byId("intro-deletion-code").value = code;

            return byId("intro-deletion-form").emit(
                "submit",
                { preventDefault() {} }
            );
        },

        hidePage() {
            return window.emit("pagehide", {
                persisted: true,
            });
        },

        restorePage() {
            return window.emit("pageshow", {
                persisted: true,
            });
        },
    };
}


function assertReceiptCleared(browser) {
    assert.equal(
        browser.byId("intro-receipt-code").value,
        ""
    );

    assert.equal(
        browser.byId("intro-receipt").hidden,
        true
    );

    assert.equal(
        browser.byId("introduction-form").hidden,
        false
    );

    assert.equal(
        browser.byId("intro-receipt-description")
            .textContent,
        ""
    );
}


test("normal submission displays a private receipt", async () => {
    const browser = createBrowser();

    const pending = browser.submit();

    assert.equal(browser.requests.length, 1);

    const request = browser.requests[0];

    assert.equal(request.body.storage_consent, true);
    assert.equal(request.body.association_consent, true);
    assert.equal(request.body.session_id, SESSION_ID);

    assert.equal(request.credentials, "omit");
    assert.equal(request.cache, "no-store");
    assert.equal(request.referrerPolicy, "no-referrer");

    request.resolve(receiptResponse());

    await pending;

    assert.equal(
        browser.byId("intro-receipt-code").value,
        CODE_A
    );

    assert.equal(
        browser.byId("intro-receipt").hidden,
        false
    );

    for (const storage of [
        browser.localValues,
        browser.sessionValues,
    ]) {
        assert.equal(
            [...storage.values()].includes(CODE_A),
            false
        );
    }
});


test("standalone submission omits session reference", async () => {
    const browser = createBrowser();

    const pending = browser.submit(false);

    const request = browser.requests[0];

    assert.equal(request.body.association_consent, false);

    assert.equal(
        Object.hasOwn(request.body, "session_id"),
        false
    );

    request.resolve(receiptResponse());

    await pending;
});


test("analytics opt-out prevents activity association", async () => {
    const browser = createBrowser({ optOut: true });

    assert.equal(
        browser.byId("intro-association-consent").disabled,
        true
    );

    const pending = browser.submit(true);

    const request = browser.requests[0];

    assert.equal(request.body.association_consent, false);

    assert.equal(
        Object.hasOwn(request.body, "session_id"),
        false
    );

    request.resolve(receiptResponse());

    await pending;
});


test("late submission response cannot restore receipt", async () => {
    const browser = createBrowser();

    const pending = browser.submit();

    await browser.hidePage();

    browser.requests[0].resolve(receiptResponse());

    await pending;

    assertReceiptCleared(browser);

    assert.equal(
        browser.byId("intro-status").textContent,
        ""
    );
});


test("late response body cannot restore receipt", async () => {
    const browser = createBrowser();

    const pending = browser.submit();
    const body = deferred();
    const bodyStarted = deferred();

    browser.requests[0].resolve({
        status: 201,

        json() {
            bodyStarted.resolve();
            return body.promise;
        },
    });

    await bodyStarted.promise;

    await browser.hidePage();

    body.resolve({
        deletion_code: CODE_A,
        expires_at: "2026-12-30T18:00:00Z",
        associated_event_count: 3,
    });

    await pending;

    assertReceiptCleared(browser);
});


test("late submission failure cannot restore stale feedback", async () => {
    const browser = createBrowser();

    const pending = browser.submit();

    await browser.hidePage();

    browser.requests[0].reject(
        new Error("Synthetic network failure")
    );

    await pending;

    assertReceiptCleared(browser);

    assert.equal(
        browser.byId("intro-status").textContent,
        ""
    );
});


test("cached page restoration clears sensitive fields", async () => {
    const browser = createBrowser();

    const pending = browser.submit();

    browser.requests[0].resolve(receiptResponse());

    await pending;

    browser.byId("intro-deletion-code").value = CODE_A;

    await browser.restorePage();

    assertReceiptCleared(browser);

    assert.equal(
        browser.byId("intro-deletion-code").value,
        ""
    );

    assert.equal(
        browser.byId("intro-storage-consent").checked,
        false
    );

    assert.equal(
        browser.byId("intro-association-consent").checked,
        false
    );

    assert.equal(
        browser.byId("intro-submit").disabled,
        true
    );
});


test("stale submission cannot interfere with a new submission", async () => {
    const browser = createBrowser();

    const first = browser.submit();

    await browser.hidePage();
    await browser.restorePage();

    const second = browser.submit();

    assert.equal(browser.requests.length, 2);

    browser.requests[0].resolve(receiptResponse(CODE_A));

    await first;

    assertReceiptCleared(browser);

    assert.equal(
        browser.byId("intro-submit").disabled,
        true
    );

    browser.requests[1].resolve(receiptResponse(CODE_B));

    await second;

    assert.equal(
        browser.byId("intro-receipt-code").value,
        CODE_B
    );
});


test("stale deletion response cannot reset newer input", async () => {
    const browser = createBrowser();

    const first = browser.delete(CODE_A);

    await browser.hidePage();
    await browser.restorePage();

    const second = browser.delete(CODE_B);

    assert.equal(browser.requests.length, 2);

    browser.requests[0].resolve({ status: 204 });

    await first;

    assert.equal(
        browser.byId("intro-deletion-code").value,
        CODE_B
    );

    assert.equal(
        browser.byId("intro-delete-submit").disabled,
        true
    );

    browser.requests[1].resolve({ status: 204 });

    await second;

    assert.equal(
        browser.byId("intro-deletion-code").value,
        ""
    );

    assert.equal(
        browser.byId("intro-delete-submit").disabled,
        false
    );
});


test("late clipboard feedback cannot repopulate cleared UI", async () => {
    const browser = createBrowser();

    const submission = browser.submit();

    browser.requests[0].resolve(receiptResponse());

    await submission;

    const copying = browser.byId("intro-copy-code")
        .emit("click");

    assert.equal(browser.clipboard.length, 1);

    assert.equal(
        browser.clipboard[0].value,
        CODE_A
    );

    await browser.hidePage();
    await browser.restorePage();

    browser.clipboard[0].resolve();

    await copying;

    assertReceiptCleared(browser);

    assert.equal(
        browser.byId("intro-status").textContent,
        ""
    );
});
