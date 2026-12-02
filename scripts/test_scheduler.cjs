const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

const source = fs.readFileSync(
  path.join(
    __dirname,
    "portfoliopulse_scheduler.gs"
  ),
  "utf8"
);

const TOKEN = "A".repeat(43);
const RECIPIENT = "synthetic@example.com";

const DELIVERY = {
  claim_id: "550e8400-e29b-41d4-a716-446655440000",
  subject: "PortfolioPulse | New engagement",
  body: "Synthetic engagement message"
};

function response(status, body) {
  return {
    getResponseCode: () => status,
    getContentText: () => JSON.stringify(body)
  };
}

function setup(options = {}) {
  const calls = {
    requests: [],
    emails: [],
    logs: [],
    releases: 0,
    quota: 0
  };

  const properties = {
    RECIPIENT_EMAIL: RECIPIENT,
    SCHEDULER_TOKEN: TOKEN,
    ...(options.properties || {})
  };

  let ackAttempts = 0;
  let clock = 1000000;

  const sandbox = {
    console: {
      log: (value) => {
        calls.logs.push(String(value));
      }
    },

    Date: {
      now: () => clock
    },

    PropertiesService: {
      getScriptProperties: () => ({
        getProperty: (name) => properties[name]
      })
    },

    LockService: {
      getScriptLock: () => ({
        tryLock: () => options.lock !== false,
        releaseLock: () => {
          calls.releases++;
        }
      })
    },

    MailApp: {
      getRemainingDailyQuota: () => {
        calls.quota++;

        if (options.quota) {
          return options.quota(calls.quota);
        }

        return 100;
      },

      sendEmail: (message) => {
        calls.emails.push(message);

        if (options.sendError) {
          throw new Error("Sensitive simulated error");
        }
      }
    },

    UrlFetchApp: {
      fetch: (url, request) => {
        calls.requests.push({
          url,
          request,
          payload: JSON.parse(request.payload)
        });

        if (url.endsWith("/scheduler/claim")) {
          if (options.claimError) {
            throw new Error(
              "Sensitive simulated network error"
            );
          }

          if (options.claimDelay) {
            clock += options.claimDelay;
          }

          return options.claimResponse ||
            response(200, {
              delivery: DELIVERY
            });
        }

        ackAttempts++;

        if (
          options.ackFailures &&
          ackAttempts <= options.ackFailures
        ) {
          throw new Error(
            "Sensitive acknowledgement failure"
          );
        }

        return response(200, {
          status: "accepted"
        });
      }
    }
  };

  vm.createContext(sandbox);
  vm.runInContext(source, sandbox);

  return {
    calls,
    run: () => sandbox.pollPortfolioPulse()
  };
}

test("sends one email and acknowledges", () => {
  const { run, calls } = setup();

  run();

  assert.equal(calls.emails.length, 1);
  assert.equal(calls.requests.length, 2);
  assert.equal(calls.releases, 1);

  assert.equal(
    calls.emails[0].to,
    RECIPIENT
  );

  assert.equal(
    calls.requests[1].payload.outcome,
    "sent"
  );

  assert.equal(
    calls.requests[1].payload.claim_id,
    DELIVERY.claim_id
  );
});

test("uses fixed HTTPS host and secure options", () => {
  const { run, calls } = setup();

  run();

  for (const call of calls.requests) {
    assert.ok(
      call.url.startsWith(
        "https://portfoliopulse-rev3.onrender.com/scheduler/"
      )
    );

    assert.equal(
      call.request.followRedirects,
      false
    );

    assert.equal(
      call.request.validateHttpsCertificates,
      true
    );

    assert.equal(
      call.request.headers.Authorization,
      "Bearer " + TOKEN
    );
  }
});

test("empty poll sends nothing", () => {
  const { run, calls } = setup({
    claimResponse: response(200, {
      delivery: null
    })
  });

  run();

  assert.equal(calls.emails.length, 0);
  assert.equal(calls.requests.length, 1);
  assert.equal(calls.releases, 1);
});

test("overlapping execution skipped", () => {
  const { run, calls } = setup({
    lock: false
  });

  run();

  assert.equal(calls.emails.length, 0);
  assert.equal(calls.requests.length, 0);
  assert.equal(calls.releases, 0);
});

test("invalid credential rejected before request", () => {
  const { run, calls } = setup({
    properties: {
      SCHEDULER_TOKEN: "invalid"
    }
  });

  assert.throws(run, /Invalid scheduler/);

  assert.equal(calls.requests.length, 0);
  assert.equal(calls.releases, 1);
});

test("multiple recipients rejected", () => {
  const { run, calls } = setup({
    properties: {
      RECIPIENT_EMAIL: "a@b.com,c@d.com"
    }
  });

  assert.throws(run, /Invalid recipient/);

  assert.equal(calls.requests.length, 0);
  assert.equal(calls.emails.length, 0);
});

test("exhausted quota skips claim", () => {
  const { run, calls } = setup({
    quota: () => 0
  });

  run();

  assert.equal(calls.requests.length, 0);
  assert.equal(calls.emails.length, 0);
});

test("quota exhausted after claim is safe failure", () => {
  const { run, calls } = setup({
    quota: (attempt) => attempt === 1 ? 1 : 0
  });

  run();

  assert.equal(calls.emails.length, 0);

  assert.equal(
    calls.requests[1].payload.outcome,
    "pre_send_failure"
  );
});

test("quota check failure after claim is safe failure", () => {
  const { run, calls } = setup({
    quota: (attempt) => {
      if (attempt === 2) {
        throw new Error("Private quota error");
      }

      return 100;
    }
  });

  run();

  assert.equal(calls.emails.length, 0);

  assert.equal(
    calls.requests[1].payload.outcome,
    "pre_send_failure"
  );
});

test("slow claim is not sent", () => {
  const { run, calls } = setup({
    claimDelay: 5 * 60 * 1000
  });

  run();

  assert.equal(calls.emails.length, 0);

  assert.equal(
    calls.requests[1].payload.outcome,
    "pre_send_failure"
  );
});

test("MailApp exception is ambiguous", () => {
  const { run, calls } = setup({
    sendError: true
  });

  assert.throws(run, /Ambiguous email/);

  assert.equal(calls.emails.length, 1);

  assert.equal(
    calls.requests[1].payload.outcome,
    "ambiguous"
  );
});

test("ack retry does not resend email", () => {
  const { run, calls } = setup({
    ackFailures: 1
  });

  run();

  assert.equal(calls.emails.length, 1);
  assert.equal(calls.requests.length, 3);

  assert.deepEqual(
    calls.requests[1].payload,
    calls.requests[2].payload
  );
});

test("unresolved acknowledgement never resends", () => {
  const { run, calls } = setup({
    ackFailures: 2
  });

  assert.throws(run, /acknowledgement unresolved/);

  assert.equal(calls.emails.length, 1);
  assert.equal(calls.requests.length, 3);
  assert.equal(calls.releases, 1);
});

test("claim network failure is not retried", () => {
  const { run, calls } = setup({
    claimError: true
  });

  assert.throws(run, /claim request failed/);

  assert.equal(calls.requests.length, 1);
  assert.equal(calls.emails.length, 0);
});

for (const status of [302, 401, 429, 503]) {
  test(`claim HTTP ${status} sends nothing`, () => {
    const { run, calls } = setup({
      claimResponse: response(status, {
        private: TOKEN
      })
    });

    assert.throws(run, /claim request failed/);

    assert.equal(calls.requests.length, 1);
    assert.equal(calls.emails.length, 0);
  });
}

test("malformed delivery with known claim is safe failure", () => {
  const { run, calls } = setup({
    claimResponse: response(200, {
      delivery: {
        ...DELIVERY,
        subject: "Invalid subject"
      }
    })
  });

  assert.throws(run, /Invalid scheduler response/);

  assert.equal(calls.emails.length, 0);

  assert.equal(
    calls.requests[1].payload.outcome,
    "pre_send_failure"
  );
});

test("unknown claim identifier is never acknowledged", () => {
  const { run, calls } = setup({
    claimResponse: response(200, {
      delivery: {
        ...DELIVERY,
        claim_id: "invalid"
      }
    })
  });

  assert.throws(run, /Invalid scheduler response/);

  assert.equal(calls.requests.length, 1);
  assert.equal(calls.emails.length, 0);
});

test("logs do not expose private configuration or payloads", () => {
  const { run, calls } = setup({
    sendError: true,
    ackFailures: 2
  });

  assert.throws(run);

  const logs = calls.logs.join("\n");

  for (const privateValue of [
    TOKEN,
    RECIPIENT,
    DELIVERY.claim_id,
    DELIVERY.body,
    "Sensitive simulated error",
    "Sensitive acknowledgement failure"
  ]) {
    assert.ok(!logs.includes(privateValue));
  }
});


test("weekly report delivery uses existing scheduler protocol", () => {
  const weekly = {
    ...DELIVERY,
    subject:
      "PortfolioPulse | Weekly report | 2026-11-30 to 2026-12-06",
    body:
      "Your PortfolioPulse weekly report. Recorded sessions: 0."
  };

  const { run, calls } = setup({
    claimResponse: response(200, {
      delivery: weekly
    })
  });

  run();

  assert.equal(calls.emails.length, 1);
  assert.equal(calls.requests.length, 2);
  assert.equal(calls.releases, 1);

  assert.equal(
    calls.emails[0].to,
    RECIPIENT
  );

  assert.equal(
    calls.emails[0].subject,
    weekly.subject
  );

  assert.equal(
    calls.emails[0].body,
    weekly.body
  );

  assert.equal(
    calls.requests[1].payload.claim_id,
    weekly.claim_id
  );

  assert.equal(
    calls.requests[1].payload.outcome,
    "sent"
  );

  assert.ok(
    calls.logs.includes("Acknowledgement accepted.")
  );
});
