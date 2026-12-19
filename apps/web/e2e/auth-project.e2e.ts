import { expect, test } from "@playwright/test";

const BACKEND_API_URL = (
  process.env.INDEX0_BACKEND_API_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "http://127.0.0.1:8001/api/v1"
).replace(/\/+$/, "");

const ACCESS_COOKIE_NAME = "index0_access_token";
const REFRESH_COOKIE_NAME = "index0_refresh_token";
const CSRF_COOKIE_NAME = "index0_csrf_token";

interface UserPublicResponse {
  id: string;
  full_name: string;
  email: string;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
  updated_at: string;
}

interface OrganizationResponse {
  id: string;
  name: string;
  slug: string;
  created_by: string;
  created_at: string;
  updated_at: string;
}

interface ProjectResponse {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
  created_at: string;
}

test.describe("INDEX_0 end-to-end authentication and project workflow", () => {
  test("register -> login -> session restoration & refresh -> create organization -> create project -> logout -> revoked cookie rejection", async ({
    page,
    baseURL,
    request,
  }) => {
    const appOrigin = new URL(baseURL ?? "http://localhost:3001").origin;
    const uniqueSuffix = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    const fullName = `E2E Operator ${uniqueSuffix}`;
    const email = `e2e.operator.${uniqueSuffix}@index0.local`;
    const password = "E2eStrongPass!987";
    const orgName = `INDEX_0 E2E Org ${uniqueSuffix}`;
    const orgSlug = `index0-e2e-${uniqueSuffix}`.toLowerCase();
    const projectName = `E2E Project ${uniqueSuffix}`;
    const projectDescription = `Automated E2E verification project ${uniqueSuffix}`;

    const unexpectedPageErrors: string[] = [];
    const unexpectedConsoleErrors: string[] = [];

    page.on("pageerror", (error) => {
      unexpectedPageErrors.push(error.message);
    });
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        // Ignore the deliberate 401 failed-login check below; capture anything unexpected.
        const text = msg.text();
        if (!text.includes("401")) {
          unexpectedConsoleErrors.push(text);
        }
      }
    });

    async function assertNoBrowserTokenStorage() {
      const storageState = await page.evaluate(() => ({
        localKeys: Object.keys(window.localStorage),
        sessionKeys: Object.keys(window.sessionStorage),
        visibleCookies: document.cookie,
      }));
      expect(storageState.localKeys).toEqual([]);
      expect(storageState.sessionKeys).toEqual([]);
      expect(storageState.visibleCookies).not.toContain(ACCESS_COOKIE_NAME);
      expect(storageState.visibleCookies).not.toContain(REFRESH_COOKIE_NAME);
    }

    // Verify unauthenticated user is redirected away from protected route
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login\?next=%2Fdashboard$/);

    // Step A: Register
    await page.goto("/register");
    await expect(
      page.getByRole("heading", { level: 1, name: "Create account" }),
    ).toBeVisible();

    await page.getByLabel("Full name").fill(fullName);
    await page.getByLabel("Email address").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(password);

    const registerResponsePromise = page.waitForResponse(
      (res) =>
        res.url().endsWith("/api/v1/auth/register") &&
        res.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Create account" }).click();

    const registerResponse = await registerResponsePromise;
    expect(registerResponse.status()).toBe(201);
    const registeredUser =
      (await registerResponse.json()) as UserPublicResponse;
    expect(registeredUser.email).toBe(email);
    expect(registeredUser.full_name).toBe(fullName);

    await expect(page).toHaveURL(/\/login\?registered=1$/);
    await expect(page.getByRole("status")).toContainText(
      "Account created successfully. Sign in with your new credentials.",
    );
    await assertNoBrowserTokenStorage();

    // Verify failed login does not authenticate or set auth cookies
    await page.getByLabel("Email address").fill(email);
    await page
      .getByLabel("Password", { exact: true })
      .fill("WrongPassword!123");

    const failedLoginPromise = page.waitForResponse(
      (res) =>
        res.url().endsWith("/api/v1/auth/login") &&
        res.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Sign in" }).click();
    const failedLoginResponse = await failedLoginPromise;
    expect(failedLoginResponse.status()).toBe(401);
    await expect(
      page.getByRole("alert").filter({ hasText: "Invalid email or password." }),
    ).toBeVisible();
    await expect(page).toHaveURL(/\/login/);

    const cookiesAfterFailedLogin = await page.context().cookies();
    expect(
      cookiesAfterFailedLogin.find((c) => c.name === ACCESS_COOKIE_NAME),
    ).toBeUndefined();
    expect(
      cookiesAfterFailedLogin.find((c) => c.name === REFRESH_COOKIE_NAME),
    ).toBeUndefined();
    await assertNoBrowserTokenStorage();

    // Step B: Login with registered credentials via HttpOnly BFF cookies + CSRF
    await page.getByLabel("Password", { exact: true }).fill(password);

    const loginResponsePromise = page.waitForResponse(
      (res) =>
        res.url().endsWith("/api/v1/auth/login") &&
        res.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Sign in" }).click();

    const loginResponse = await loginResponsePromise;
    expect(loginResponse.status()).toBe(200);
    expect(loginResponse.request().headers()["x-csrf-token"]).toBeTruthy();

    const loginBody = (await loginResponse.json()) as Record<string, unknown>;
    expect(loginBody.authenticated).toBe(true);
    expect(loginBody.access_token).toBeUndefined();
    expect(loginBody.refresh_token).toBeUndefined();

    await expect(page).toHaveURL(/\/dashboard$/);
    await expect(
      page.getByRole("heading", { level: 1, name: `Welcome, ${fullName}` }),
    ).toBeVisible();
    await expect(page.getByRole("region", { name: "User menu" })).toContainText(
      email,
    );

    await assertNoBrowserTokenStorage();

    const cookiesAfterLogin = await page.context().cookies();
    const accessCookie = cookiesAfterLogin.find(
      (c) => c.name === ACCESS_COOKIE_NAME,
    );
    const refreshCookie = cookiesAfterLogin.find(
      (c) => c.name === REFRESH_COOKIE_NAME,
    );
    const csrfCookie = cookiesAfterLogin.find(
      (c) => c.name === CSRF_COOKIE_NAME,
    );

    expect(accessCookie?.httpOnly).toBe(true);
    expect(accessCookie?.sameSite).toBe("Lax");
    expect(accessCookie?.path).toBe("/");
    expect(accessCookie?.value).toBeTruthy();

    expect(refreshCookie?.httpOnly).toBe(true);
    expect(refreshCookie?.sameSite).toBe("Lax");
    expect(refreshCookie?.path).toBe("/api/v1/auth");
    expect(refreshCookie?.value).toBeTruthy();

    expect(csrfCookie?.httpOnly).toBe(false);
    expect(csrfCookie?.sameSite).toBe("Lax");
    expect(csrfCookie?.value).toBeTruthy();

    // Verify full reload restores authenticated session cleanly via /api/v1/auth/session
    const sessionRestorePromise = page.waitForResponse(
      (res) =>
        res.url().endsWith("/api/v1/auth/session") &&
        res.request().method() === "GET",
    );
    await page.reload();
    const sessionRestoreResponse = await sessionRestorePromise;
    expect(sessionRestoreResponse.status()).toBe(200);
    await expect(
      page.getByRole("heading", { level: 1, name: `Welcome, ${fullName}` }),
    ).toBeVisible();

    // Verify token refresh rotates access cookie without exposing JWTs to JS
    const refreshResult = await page.request.post(`${appOrigin}/api/v1/auth/refresh`, {
      headers: {
        Origin: appOrigin,
        "X-CSRF-Token": csrfCookie?.value ?? "",
      },
    });
    expect(refreshResult.status()).toBe(200);
    const refreshBody = (await refreshResult.json()) as Record<string, unknown>;
    expect(refreshBody.authenticated).toBe(true);
    expect(refreshBody.access_token).toBeUndefined();

    // Verify CSRF protection blocks unsafe BFF call missing X-CSRF-Token
    const csrfBlockedOrg = await page.request.post(
      `${appOrigin}/api/v1/organizations`,
      {
        headers: {
          Origin: appOrigin,
          "Content-Type": "application/json",
        },
        data: { name: orgName, slug: orgSlug },
      },
    );
    expect(csrfBlockedOrg.status()).toBe(403);

    // Step C: Create organization via authenticated BFF proxy
    const createOrgResponse = await page.request.post(
      `${appOrigin}/api/v1/organizations`,
      {
        headers: {
          Origin: appOrigin,
          "X-CSRF-Token": csrfCookie?.value ?? "",
          "Content-Type": "application/json",
        },
        data: {
          name: orgName,
          slug: orgSlug,
        },
      },
    );
    expect(createOrgResponse.status()).toBe(201);

    const createdOrg = (await createOrgResponse.json()) as OrganizationResponse;
    expect(createdOrg.name).toBe(orgName);
    expect(createdOrg.slug).toBe(orgSlug);
    expect(createdOrg.created_by).toBe(registeredUser.id);
    expect(createdOrg.id).toBeTruthy();

    const getOrgResponse = await page.request.get(
      `${appOrigin}/api/v1/organizations/${createdOrg.id}`,
    );
    expect(getOrgResponse.status()).toBe(200);

    // Step D: Verify dashboard organization listing & select the organization
    const orgListPromise = page.waitForResponse(
      (res) =>
        res.url().endsWith("/api/v1/organizations") &&
        res.request().method() === "GET",
    );
    await page.goto("/dashboard");
    const orgListResponse = await orgListPromise;
    expect(orgListResponse.status()).toBe(200);

    const orgCard = page
      .getByRole("listitem")
      .filter({ hasText: createdOrg.id });
    await expect(orgCard).toBeVisible();
    await expect(orgCard).toContainText(orgName);
    await expect(orgCard).toContainText(orgSlug);

    await orgCard.getByRole("button", { name: "Select organization" }).click();
    await expect(
      page.getByRole("region", { name: "Organization summary" }),
    ).toContainText(orgName);

    // Step E: Navigate to /dashboard/projects & create a project via UI
    const initialProjectsPromise = page.waitForResponse(
      (res) =>
        res
          .url()
          .endsWith(`/api/v1/organizations/${createdOrg.id}/projects`) &&
        res.request().method() === "GET",
    );
    await page
      .getByRole("link", { name: "Projects", exact: true })
      .click();
    await expect(page).toHaveURL(/\/dashboard\/projects$/);
    const initialProjectsResponse = await initialProjectsPromise;
    expect(initialProjectsResponse.status()).toBe(200);

    await expect(
      page.getByRole("heading", { level: 1, name: "Projects" }),
    ).toBeVisible();
    await expect(page.getByText(`Scoped to ${orgName}`)).toBeVisible();

    await page.getByRole("button", { name: "Create project" }).click();
    await page.getByLabel("Project name").fill(projectName);
    await page.getByLabel(/Description/i).fill(projectDescription);

    const createProjectPromise = page.waitForResponse(
      (res) =>
        res
          .url()
          .endsWith(`/api/v1/organizations/${createdOrg.id}/projects`) &&
        res.request().method() === "POST",
    );
    const refreshedProjectsPromise = page.waitForResponse(
      (res) =>
        res
          .url()
          .endsWith(`/api/v1/organizations/${createdOrg.id}/projects`) &&
        res.request().method() === "GET",
    );

    await page.getByRole("button", { name: "Create project" }).click();

    const createProjectResponse = await createProjectPromise;
    expect(createProjectResponse.status()).toBe(201);
    const refreshedProjectsResponse = await refreshedProjectsPromise;
    expect(refreshedProjectsResponse.status()).toBe(200);

    await expect(page.getByRole("status")).toContainText(
      `Project "${projectName}" created.`,
    );
    const projectCard = page
      .getByRole("listitem")
      .filter({ hasText: projectName });
    await expect(projectCard).toBeVisible();
    await expect(projectCard).toContainText(projectDescription);

    // Step F: Verify backend project persistence via authenticated BFF & API
    const persistedProjectsResponse = await page.request.get(
      `${appOrigin}/api/v1/organizations/${createdOrg.id}/projects`,
    );
    expect(persistedProjectsResponse.status()).toBe(200);
    const persistedProjects =
      (await persistedProjectsResponse.json()) as ProjectResponse[];

    const persistedProject = persistedProjects.find(
      (item) => item.name === projectName,
    );
    expect(persistedProject).toBeDefined();
    expect(persistedProject?.organization_id).toBe(createdOrg.id);
    expect(persistedProject?.description).toBe(projectDescription);

    // Capture current HttpOnly access cookie value in Node test runner before logout
    const preLogoutCookies = await page.context().cookies();
    const tokenForRevocationCheck = preLogoutCookies.find(
      (c) => c.name === ACCESS_COOKIE_NAME,
    )?.value;
    expect(tokenForRevocationCheck).toBeTruthy();

    // Step G: Logout clears cookies, revokes server token, and blocks protected routes
    const logoutPromise = page.waitForResponse(
      (res) =>
        res.url().endsWith("/api/v1/auth/logout") &&
        res.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Sign out" }).click();

    const logoutResponse = await logoutPromise;
    expect(logoutResponse.status()).toBe(204);
    await expect(page).toHaveURL(/\/login$/);
    await assertNoBrowserTokenStorage();

    const logoutSetCookies = (await logoutResponse.headersArray())
      .filter((h) => h.name.toLowerCase() === "set-cookie")
      .map((h) => h.value)
      .join("\n");
    expect(logoutSetCookies).toContain(`${ACCESS_COOKIE_NAME}=;`);
    expect(logoutSetCookies).toContain(`${REFRESH_COOKIE_NAME}=;`);
    expect(logoutSetCookies).toContain(`${CSRF_COOKIE_NAME}=;`);
    expect(logoutSetCookies).toContain("Max-Age=0");

    const cookiesAfterLogout = await page.context().cookies();
    expect(
      cookiesAfterLogout.find((c) => c.name === ACCESS_COOKIE_NAME),
    ).toBeUndefined();
    expect(
      cookiesAfterLogout.find((c) => c.name === REFRESH_COOKIE_NAME),
    ).toBeUndefined();

    // Verify captured token was revoked server-side in Redis
    const revokedBackendMe = await request.get(`${BACKEND_API_URL}/auth/me`, {
      headers: {
        Authorization: `Bearer ${tokenForRevocationCheck}`,
      },
    });
    expect(revokedBackendMe.status()).toBe(401);

    // Verify protected BFF endpoint rejects cleared session
    const unauthBffMe = await page.request.get(`${appOrigin}/api/v1/auth/me`);
    expect(unauthBffMe.status()).toBe(401);

    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login\?next=%2Fdashboard$/);
    await expect(
      page.getByRole("heading", { level: 1, name: `Welcome, ${fullName}` }),
    ).toHaveCount(0);

    expect(unexpectedPageErrors).toEqual([]);
    expect(unexpectedConsoleErrors).toEqual([]);
  });
});
