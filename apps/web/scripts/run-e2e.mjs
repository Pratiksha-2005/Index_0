import { spawn, spawnSync } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);
const webRoot = resolve(__dirname, "..");

const port = process.env.E2E_PORT ?? "3001";
const host = process.env.E2E_HOST ?? "localhost";
const frontendBaseUrl = (
  process.env.PLAYWRIGHT_BASE_URL ?? `http://${host}:${port}`
).replace(/\/+$/, "");
const backendApiUrl = (
  process.env.INDEX0_BACKEND_API_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "http://127.0.0.1:8001/api/v1"
).replace(/\/+$/, "");
const backendHealthUrl = `${new URL(backendApiUrl).origin}/health`;

const childEnv = {
  ...process.env,
  PLAYWRIGHT_BASE_URL: frontendBaseUrl,
  INDEX0_BACKEND_API_URL: backendApiUrl,
  NEXT_PUBLIC_API_BASE_URL: backendApiUrl,
};

function runSyncCommand(command, args) {
  const result = spawnSync(command, args, {
    cwd: webRoot,
    env: childEnv,
    stdio: "inherit",
    shell: process.platform === "win32",
  });
  if (result.status !== 0) {
    throw new Error(`${command} ${args.join(" ")} exited with ${result.status}`);
  }
}

async function checkHttpOk(url, timeoutMs = 2000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url, { signal: controller.signal });
    return response.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

async function waitForRoutes(urls, timeoutMs = 30_000) {
  const deadline = Date.now() + timeoutMs;
  for (const url of urls) {
    let ready = false;
    while (Date.now() < deadline) {
      if (await checkHttpOk(url)) {
        ready = true;
        break;
      }
      await new Promise((r) => setTimeout(r, 400));
    }
    if (!ready) {
      throw new Error(`Timed out waiting for readiness check: ${url}`);
    }
  }
}

function stopChildProcess(child) {
  if (!child || child.exitCode !== null) {
    return;
  }
  if (process.platform === "win32" && child.pid) {
    spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], {
      stdio: "ignore",
    });
  } else {
    child.kill("SIGTERM");
  }
}

async function main() {
  const backendHealthy = await checkHttpOk(backendHealthUrl, 3000);
  if (!backendHealthy) {
    throw new Error(
      `Backend health check failed at ${backendHealthUrl}. Start the isolated test backend first.`,
    );
  }

  if (process.env.E2E_SKIP_BUILD !== "1") {
    runSyncCommand("pnpm", ["build"]);
  }

  const nextServer = spawn(
    "pnpm",
    ["exec", "next", "start", "-H", host, "-p", String(port)],
    {
      cwd: webRoot,
      env: childEnv,
      stdio: "inherit",
      shell: process.platform === "win32",
    },
  );

  try {
    await waitForRoutes(
      [
        `${frontendBaseUrl}/`,
        `${frontendBaseUrl}/register`,
        `${frontendBaseUrl}/login`,
        `${frontendBaseUrl}/dashboard`,
        `${frontendBaseUrl}/dashboard/projects`,
      ],
      30_000,
    );

    runSyncCommand("pnpm", ["exec", "playwright", "test"]);
  } finally {
    stopChildProcess(nextServer);
  }
}

main().catch((err) => {
  console.error(err instanceof Error ? err.message : String(err));
  process.exit(1);
});
