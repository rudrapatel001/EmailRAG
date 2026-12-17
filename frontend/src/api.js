const API_BASE_URL =
  process.env.REACT_APP_API_BASE_URL || "http://localhost:5000";

async function parseJsonResponse(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      data.error || `Request failed with status ${response.status}`,
    );
  }
  return data;
}

export async function fetchHealth() {
  const response = await fetch(`${API_BASE_URL}/api/health`);
  return parseJsonResponse(response);
}

export async function queryEmails({ question, apiKey, topK, sender }) {
  const body = { question };
  if (apiKey && apiKey.trim()) {
    body.nvidia_api_key = apiKey.trim();
  }
  if (topK) {
    body.top_k = topK;
  }
  if (sender) {
    body.sender = sender;
  }

  const response = await fetch(`${API_BASE_URL}/api/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return parseJsonResponse(response);
}

export async function summarizeEmails({ count = 15, emailIds, apiKey }) {
  const body =
    emailIds && emailIds.length ? { email_ids: emailIds } : { count };
  if (apiKey && apiKey.trim()) {
    body.nvidia_api_key = apiKey.trim();
  }

  const response = await fetch(`${API_BASE_URL}/api/summarize`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return parseJsonResponse(response);
}

export async function categorizeEmails({ count = 25, apiKey }) {
  const body = { count };
  if (apiKey && apiKey.trim()) {
    body.nvidia_api_key = apiKey.trim();
  }

  const response = await fetch(`${API_BASE_URL}/api/categories`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return parseJsonResponse(response);
}

export async function streamIndexing({
  email,
  appPassword,
  apiKey,
  maxEmails = 50,
  batchSize = 25,
  signal,
  onProgress,
  onReady,
  onError,
}) {
  const params = new URLSearchParams({
    max_emails: String(maxEmails),
    batch_size: String(batchSize),
  });

  const headers = {
    Accept: "text/event-stream",
    "X-Gmail-Address": email.trim(),
    "X-Gmail-App-Password": appPassword.trim(),
  };
  if (apiKey && apiKey.trim()) {
    headers["X-NVIDIA-API-Key"] = apiKey.trim();
  }

  const response = await fetch(
    `${API_BASE_URL}/api/index?${params.toString()}`,
    {
      method: "GET",
      headers,
      signal,
    },
  );

  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(
      data.error || `Indexing failed with status ${response.status}`,
    );
  }

  if (!response.body) {
    throw new Error("Streaming response is not supported by this browser.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const dispatchEventBlock = (block) => {
    const lines = block.split("\n");
    let eventName = "message";
    const dataLines = [];

    for (const rawLine of lines) {
      const line = rawLine.replace(/\r$/, "");
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }

    if (dataLines.length === 0) {
      return;
    }

    let payload;
    try {
      payload = JSON.parse(dataLines.join("\n"));
    } catch {
      return;
    }

    if (eventName === "progress" && onProgress) {
      onProgress(payload);
    } else if (eventName === "ready" && onReady) {
      onReady(payload);
    } else if (eventName === "error" && onError) {
      onError(payload);
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });

    let boundary = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const block = buffer.slice(0, boundary).trim();
      buffer = buffer.slice(boundary + 2);
      if (block) {
        dispatchEventBlock(block);
      }
      boundary = buffer.indexOf("\n\n");
    }
  }

  if (buffer.trim()) {
    dispatchEventBlock(buffer.trim());
  }
}
