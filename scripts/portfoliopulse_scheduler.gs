/**
 * PortfolioPulse shared email scheduler.
 *
 * Private Apps Script properties:
 *   RECIPIENT_EMAIL
 *   SCHEDULER_TOKEN
 *
 * Never commit real property values.
 */

const PP_BACKEND =
  "https://portfoliopulse-rev3.onrender.com";

const PP_MAX_PRE_SEND_MS = 5 * 60 * 1000;


function ppReadConfiguration() {
  const properties =
    PropertiesService.getScriptProperties();

  const recipient =
    properties.getProperty("RECIPIENT_EMAIL") || "";

  const token =
    properties.getProperty("SCHEDULER_TOKEN") || "";

  if (
    !/^[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+$/.test(recipient)
  ) {
    throw new Error("Invalid recipient configuration.");
  }

  if (!/^[A-Za-z0-9_-]{43}$/.test(token)) {
    throw new Error("Invalid scheduler configuration.");
  }

  return { recipient, token };
}


function ppRequest(path, token, payload) {
  if (
    path !== "/scheduler/claim" &&
    path !== "/scheduler/acknowledge"
  ) {
    throw new Error("Unsupported scheduler endpoint.");
  }

  const response = UrlFetchApp.fetch(
    PP_BACKEND + path,
    {
      method: "post",
      contentType: "application/json",
      headers: {
        Authorization: "Bearer " + token
      },
      payload: JSON.stringify(payload),
      followRedirects: false,
      validateHttpsCertificates: true,
      muteHttpExceptions: true
    }
  );

  const status = response.getResponseCode();

  if (status !== 200) {
    throw new Error(
      "Scheduler HTTP status: " + status
    );
  }

  return JSON.parse(
    response.getContentText()
  );
}


function ppValidClaimId(value) {
  return (
    typeof value === "string" &&
    /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i
      .test(value)
  );
}


function ppValidDelivery(delivery) {
  return (
    delivery !== null &&
    typeof delivery === "object" &&
    ppValidClaimId(delivery.claim_id) &&
    typeof delivery.subject === "string" &&
    delivery.subject.startsWith("PortfolioPulse | ") &&
    delivery.subject.length <= 150 &&
    !/[\r\n]/.test(delivery.subject) &&
    typeof delivery.body === "string" &&
    delivery.body.length > 0 &&
    delivery.body.length <= 15000
  );
}


function ppAcknowledge(token, claimId, outcome) {
  const payload = {
    claim_id: claimId,
    outcome: outcome
  };

  // Retry only the acknowledgement.
  // Never retry MailApp.sendEmail here.

  for (let attempt = 1; attempt <= 2; attempt++) {
    try {
      const response = ppRequest(
        "/scheduler/acknowledge",
        token,
        payload
      );

      if (response.status === "accepted") {
        console.log("Acknowledgement accepted.");
        return true;
      }
    } catch (_) {
      // Do not log response bodies or exception details.
    }
  }

  console.log("Acknowledgement unresolved.");
  return false;
}


function pollPortfolioPulse() {
  const startedAt = Date.now();

  const lock = LockService.getScriptLock();

  if (!lock.tryLock(1000)) {
    console.log("Overlapping execution skipped.");
    return;
  }

  try {
    const config = ppReadConfiguration();

    if (MailApp.getRemainingDailyQuota() < 1) {
      console.log("Email quota unavailable. Poll skipped.");
      return;
    }

    const claimStartedAt = Date.now();

    let response;

    try {
      response = ppRequest(
        "/scheduler/claim",
        config.token,
        {}
      );
    } catch (_) {
      // The backend may have committed a claim.
      // Do not immediately request another claim.
      throw new Error("Scheduler claim request failed.");
    }

    if (response && response.delivery === null) {
      console.log("No eligible email delivery.");
      return;
    }

    const delivery = response && response.delivery;

    if (!ppValidDelivery(delivery)) {
      if (
        delivery &&
        ppValidClaimId(delivery.claim_id)
      ) {
        ppAcknowledge(
          config.token,
          delivery.claim_id,
          "pre_send_failure"
        );
      }

      throw new Error("Invalid scheduler response.");
    }

    // Do not begin sending when too much time has
    // elapsed since the claim request started.
    // This leaves a conservative margin before the
    // backend's 15-minute claim timeout.

    let safeToSend = false;

    try {
      safeToSend = (
        MailApp.getRemainingDailyQuota() >= 1 &&
        Date.now() - claimStartedAt <
          PP_MAX_PRE_SEND_MS
      );
    } catch (_) {
      safeToSend = false;
    }

    if (!safeToSend) {
      ppAcknowledge(
        config.token,
        delivery.claim_id,
        "pre_send_failure"
      );

      console.log(
        "Delivery skipped before MailApp invocation."
      );

      return;
    }

    let outcome;

    try {
      MailApp.sendEmail({
        to: config.recipient,
        subject: delivery.subject,
        body: delivery.body,
        name: "PortfolioPulse"
      });

      outcome = "sent";

      console.log(
        "MailApp send request completed."
      );

    } catch (_) {
      // Once sendEmail has been invoked, an exception
      // does not prove that delivery failed.

      outcome = "ambiguous";

      console.log(
        "MailApp outcome ambiguous. No resend."
      );
    }

    const acknowledged = ppAcknowledge(
      config.token,
      delivery.claim_id,
      outcome
    );

    if (!acknowledged) {
      throw new Error(
        "Delivery acknowledgement unresolved. No resend."
      );
    }

    if (outcome === "ambiguous") {
      throw new Error(
        "Ambiguous email delivery. No resend."
      );
    }

  } finally {
    lock.releaseLock();

    console.log(
      "Execution duration (ms): " +
      (Date.now() - startedAt)
    );
  }
}
