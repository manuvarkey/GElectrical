// SPDX-License-Identifier: GPL-3.0-or-later
// M13 workflow: the user enables and starts the MCP server from the
// Assistant tab, an assistant edits the drawing over Streamable HTTP, and the
// desktop shows the change at once in the drawing and under AI changes; one
// undo removes it (mcp.md §4, §6).
import { createServer } from "node:net";
import { expect, test } from "@playwright/test";
import { backend, header, ribbon, startApp, statusBar } from "./harness";

interface McpStatus {
  url: string;
  token: string;
  running: boolean;
}

function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      server.close(() => resolve(typeof address === "object" && address ? address.port : 0));
    });
  });
}

test.afterEach(async ({ page }) => {
  await backend(page.request, "mcp.stop");
  await backend(page.request, "mcp.configure", { values: { enabled: false, access: "read" } });
});

test("an assistant edits the open project through MCP and the user reviews and undoes it", async ({ page }) => {
  await startApp(page);
  await backend(page.request, "mcp.configure", { values: { port: await freePort() } });

  // Off by default: enable read and write access on the MCP page of the
  // program settings, then start the server from the ribbon
  const state = page.locator('.eui-ribbon [data-command="mcp-status"]');
  await ribbon(page, "Assistant", "mcp-settings");
  const dialog = page.getByRole("dialog", { name: "Settings" });
  await expect(dialog.getByTestId("mcp-panel")).toBeVisible();
  await expect(dialog.getByTestId("mcp-panel")).toContainText("Turned off");
  await expect(state).toHaveText("Turned off");
  await dialog.getByTestId("mcp-enabled").check();
  await dialog.getByRole("radio", { name: "Read and write" }).click();
  await expect(dialog.getByTestId("mcp-start")).toBeDisabled();
  await dialog.getByTestId("pages-apply").click();
  await expect(dialog).toBeHidden();
  await expect(state).toHaveText("Stopped");
  await page.locator('.eui-ribbon [data-command="mcp-toggle"]').click();
  await expect(state).toHaveText("Running");
  await expect(state).toHaveAttribute("data-tooltip", /Read and write/);
  await expect(statusBar(page)).toContainText("MCP read and write");

  // The assistant's request (JSON-RPC over Streamable HTTP with the token)
  const status = await backend<McpStatus>(page.request, "mcp.status");
  const headers = {
    Authorization: `Bearer ${status.token}`,
    Accept: "application/json, text/event-stream",
    "Content-Type": "application/json",
    "MCP-Protocol-Version": "2025-11-25",
  };
  const denied = await page.request.post(status.url, {
    headers: { ...headers, Authorization: "Bearer wrong" },
    data: { jsonrpc: "2.0", id: 1, method: "tools/list" },
  });
  expect(denied.status()).toBe(401);
  const reply = await page.request.post(status.url, {
    headers,
    data: {
      jsonrpc: "2.0",
      id: 2,
      method: "tools/call",
      params: {
        name: "edit_drawing",
        arguments: {
          ops: [
            { op: "insert", code: "element_grid", x: 400, y: 96, ref: "grid", fields: { ref: "G1" } },
            { op: "insert", code: "element_load", at: { uid: "$grid", port: 0 }, fields: { ref: "X1" } },
          ],
        },
      },
    },
  });
  expect(reply.ok()).toBe(true);
  const result = (await reply.json()).result;
  expect(result.isError).toBe(false);
  expect(result.structuredContent.data.undo_label).toBe("AI: Edit drawing (2 operations)");

  // The desktop shows the change and lists it for review
  await expect(page.getByTestId("schematic")).toHaveAttribute("aria-label", /2 elements/);
  await ribbon(page, "Assistant", "ai-changes");
  const panel = page.getByRole("region", { name: "AI changes" });
  await expect(panel).toContainText("AI: Edit drawing (2 operations)");
  await panel.locator(".ai-changes__item").first().click();
  await expect(statusBar(page)).toContainText("2 selected");

  // One undo removes the whole assistant call
  await header(page, "undo");
  await expect(page.getByTestId("schematic")).toHaveAttribute("aria-label", /0 elements/);
  await panel.getByTestId("ai-review").click();
  await expect(panel).toContainText("No AI changes to review");
});
