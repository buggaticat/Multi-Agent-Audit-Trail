import assert from "node:assert/strict";
import test from "node:test";

import { GET as chatHistoryGET, POST as chatPOST } from "@/app/api/chat/route";
import { GET as dashboardGET } from "@/app/api/dashboard/route";
import { GET as healthGET } from "@/app/api/health/route";
import { GET as logsGET } from "@/app/api/logs/route";
import { backendUrl, forward, projectId, unavailable } from "@/lib/backend";

const ORIGINAL_ENV = {
  AUDITAGENT_API_URL: process.env.AUDITAGENT_API_URL,
  BACKEND_URL: process.env.BACKEND_URL,
  NEXT_PUBLIC_AUDITAGENT_API_URL: process.env.NEXT_PUBLIC_AUDITAGENT_API_URL,
  AUDIT_TRAIL_PROJECT_ID: process.env.AUDIT_TRAIL_PROJECT_ID,
  NEXT_PUBLIC_AUDIT_TRAIL_PROJECT_ID: process.env.NEXT_PUBLIC_AUDIT_TRAIL_PROJECT_ID,
  AUDITAGENT_PROJECT_ID: process.env.AUDITAGENT_PROJECT_ID,
  NEXT_PUBLIC_AUDITAGENT_PROJECT_ID: process.env.NEXT_PUBLIC_AUDITAGENT_PROJECT_ID,
  CHATBOT_AUTH_KEY: process.env.CHATBOT_AUTH_KEY,
  AUDITAGENT_CHATBOT_AUTH_KEY: process.env.AUDITAGENT_CHATBOT_AUTH_KEY,
  BACKEND_CHATBOT_AUTH_KEY: process.env.BACKEND_CHATBOT_AUTH_KEY,
};

function resetEnv() {
  const restore = (key: keyof typeof ORIGINAL_ENV) => {
    const value = ORIGINAL_ENV[key];
    if (value === undefined) {
      delete process.env[key];
    } else {
      process.env[key] = value;
    }
  };

  restore("AUDITAGENT_API_URL");
  restore("BACKEND_URL");
  restore("NEXT_PUBLIC_AUDITAGENT_API_URL");
  restore("AUDIT_TRAIL_PROJECT_ID");
  restore("NEXT_PUBLIC_AUDIT_TRAIL_PROJECT_ID");
  restore("AUDITAGENT_PROJECT_ID");
  restore("NEXT_PUBLIC_AUDITAGENT_PROJECT_ID");
  restore("CHATBOT_AUTH_KEY");
  restore("AUDITAGENT_CHATBOT_AUTH_KEY");
  restore("BACKEND_CHATBOT_AUTH_KEY");
}

function setFetchMock(handler: (url: string, init?: RequestInit) => Response | Promise<Response>) {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    return handler(url, init);
  }) as typeof fetch;
  return () => {
    globalThis.fetch = originalFetch;
  };
}

test.afterEach(() => {
  resetEnv();
});

test("backendUrl and projectId honor environment overrides", () => {
  process.env.AUDITAGENT_API_URL = "https://api.example.com/";
  process.env.AUDITAGENT_PROJECT_ID = "project-x";
  assert.equal(backendUrl("/health"), "https://api.example.com/health");
  assert.equal(projectId(), "project-x");
});

test("projectId prefers AUDIT_TRAIL_PROJECT_ID when present", () => {
  process.env.AUDIT_TRAIL_PROJECT_ID = "sdk-project";
  process.env.AUDITAGENT_PROJECT_ID = "ui-project";
  assert.equal(projectId(), "sdk-project");
});

test("forward and unavailable preserve the public transport shape", async () => {
  const response = await forward(new Response("hello", { status: 201, headers: { "content-type": "text/plain" } }));
  assert.equal(response.status, 201);
  assert.equal(await response.text(), "hello");
  assert.equal(response.headers.get("content-type"), "text/plain");

  const fallback = unavailable(new Error("offline"));
  assert.equal(fallback.status, 502);
  assert.equal((await fallback.json()).detail, "Backend unavailable: offline");
});

test("health route proxies the backend health check", async () => {
  process.env.AUDITAGENT_API_URL = "https://api.example.com";
  const restoreFetch = setFetchMock(async (url) => {
    assert.equal(url, "https://api.example.com/health");
    return new Response("ok", { status: 200, headers: { "content-type": "text/plain" } });
  });
  try {
    const response = await healthGET();
    assert.equal(response.status, 200);
    assert.equal(await response.text(), "ok");
  } finally {
    restoreFetch();
  }
});

test("logs and dashboard routes inject the current project id", async () => {
  process.env.AUDITAGENT_API_URL = "https://api.example.com";
  process.env.AUDITAGENT_PROJECT_ID = "project-123";

  const restoreFetch = setFetchMock(async (url) => {
    assert.match(url, /^https:\/\/api\.example\.com\/api\/(logs|dashboard)\?/);
    assert.match(url, /project_id=project-123/);
    return new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  });

  try {
    const logsResponse = await logsGET(new Request("http://localhost/api/logs?search=error"));
    assert.equal(logsResponse.status, 200);
    assert.equal((await logsResponse.json()).ok, true);

    const dashboardResponse = await dashboardGET(new Request("http://localhost/api/dashboard?period=24h"));
    assert.equal(dashboardResponse.status, 200);
    assert.equal((await dashboardResponse.json()).ok, true);
  } finally {
    restoreFetch();
  }
});

test("logs and dashboard routes accept AUDIT_TRAIL_PROJECT_ID as the project id source", async () => {
  process.env.AUDITAGENT_API_URL = "https://api.example.com";
  process.env.AUDIT_TRAIL_PROJECT_ID = "project-trail";

  const restoreFetch = setFetchMock(async (url) => {
    assert.match(url, /^https:\/\/api\.example\.com\/api\/(logs|dashboard)\?/);
    assert.match(url, /project_id=project-trail/);
    return new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  });

  try {
    const logsResponse = await logsGET(new Request("http://localhost/api/logs"));
    assert.equal(logsResponse.status, 200);
    assert.equal((await logsResponse.json()).ok, true);

    const dashboardResponse = await dashboardGET(new Request("http://localhost/api/dashboard"));
    assert.equal(dashboardResponse.status, 200);
    assert.equal((await dashboardResponse.json()).ok, true);
  } finally {
    restoreFetch();
  }
});

test("chat routes forward project-scoped payloads and optional auth", async () => {
  process.env.AUDITAGENT_API_URL = "https://api.example.com";
  process.env.AUDITAGENT_PROJECT_ID = "project-123";
  process.env.CHATBOT_AUTH_KEY = "chat-secret";

  const restoreFetch = setFetchMock(async (url, init) => {
    if (url.endsWith("/api/chat/query")) {
      assert.equal(init?.method, "POST");
      assert.equal((init?.headers as Record<string, string>).authorization, "Bearer chat-secret");
      assert.equal((init?.headers as Record<string, string>)["content-type"], "application/json");
      const payload = JSON.parse(String(init?.body));
      assert.deepEqual(payload.project_id, "project-123");
      assert.deepEqual(payload.message, "Hello");
      return new Response(JSON.stringify({ answer: "ok" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }

    if (url.endsWith("/api/chat/history?thread_id=thread-1&project_id=project-123")) {
      assert.equal(init?.method, "GET");
      assert.equal((init?.headers as Record<string, string>).authorization, "Bearer chat-secret");
      return new Response(JSON.stringify({ thread_id: "thread-1", current_checkpoint_id: null, messages: [] }), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }

    throw new Error(`Unexpected backend request: ${url}`);
  });

  try {
    const postResponse = await chatPOST(
      new Request("http://localhost/api/chat", {
        method: "POST",
        body: JSON.stringify({ thread_id: "thread-1", message: "Hello" }),
      }),
    );
    assert.equal(postResponse.status, 200);
    assert.equal((await postResponse.json()).answer, "ok");

    const getResponse = await chatHistoryGET(
      new Request("http://localhost/api/chat?thread_id=thread-1", { method: "GET" }),
    );
    assert.equal(getResponse.status, 200);
    assert.equal((await getResponse.json()).thread_id, "thread-1");
  } finally {
    restoreFetch();
  }
});

test("chat routes still work when auth is not configured", async () => {
  process.env.AUDITAGENT_API_URL = "https://api.example.com";
  process.env.AUDITAGENT_PROJECT_ID = "project-123";
  process.env.CHATBOT_AUTH_KEY = "";
  process.env.AUDITAGENT_CHATBOT_AUTH_KEY = "";
  process.env.BACKEND_CHATBOT_AUTH_KEY = "";

  const restoreFetch = setFetchMock(async (url, init) => {
    if (!url.endsWith("/api/chat/query")) {
      throw new Error(`Unexpected backend request: ${url}`);
    }

    assert.equal((init?.headers as Record<string, string>).authorization, undefined);
    const payload = JSON.parse(String(init?.body));
    assert.deepEqual(payload.project_id, "project-123");
    return new Response(JSON.stringify({ answer: "ok" }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  });

  try {
    const postResponse = await chatPOST(
      new Request("http://localhost/api/chat", {
        method: "POST",
        body: JSON.stringify({ thread_id: "thread-1", message: "Hello" }),
      }),
    );
    assert.equal(postResponse.status, 200);
    assert.equal((await postResponse.json()).answer, "ok");
  } finally {
    restoreFetch();
  }
});

test("chat routes accept the documented fallback chatbot auth env vars", async () => {
  process.env.AUDITAGENT_API_URL = "https://api.example.com";
  process.env.AUDITAGENT_PROJECT_ID = "project-123";
  process.env.CHATBOT_AUTH_KEY = "";
  process.env.AUDITAGENT_CHATBOT_AUTH_KEY = "fallback-secret";

  const restoreFetch = setFetchMock(async (url, init) => {
    if (!url.endsWith("/api/chat/query")) {
      throw new Error(`Unexpected backend request: ${url}`);
    }

    assert.equal((init?.headers as Record<string, string>).authorization, "Bearer fallback-secret");
    const payload = JSON.parse(String(init?.body));
    assert.deepEqual(payload.project_id, "project-123");
    return new Response(JSON.stringify({ answer: "ok" }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  });

  try {
    const postResponse = await chatPOST(
      new Request("http://localhost/api/chat", {
        method: "POST",
        body: JSON.stringify({ thread_id: "thread-1", message: "Hello" }),
      }),
    );
    assert.equal(postResponse.status, 200);
    assert.equal((await postResponse.json()).answer, "ok");
  } finally {
    restoreFetch();
  }
});

test("chat route returns validation errors before calling the backend", async () => {
  process.env.CHATBOT_AUTH_KEY = "chat-secret";
  const missingThread = await chatHistoryGET(new Request("http://localhost/api/chat", { method: "GET" }));
  assert.equal(missingThread.status, 400);
  assert.equal((await missingThread.json()).detail, "A thread_id query parameter is required.");

  const invalidJson = await chatPOST(new Request("http://localhost/api/chat", { method: "POST", body: "{not json" }));
  assert.equal(invalidJson.status, 400);
  assert.equal((await invalidJson.json()).detail, "Invalid JSON request.");
});
