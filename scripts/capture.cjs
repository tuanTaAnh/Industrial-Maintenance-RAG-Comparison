const fs = require("node:fs");
const { chromium } = require("playwright");

async function main() {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(process.env.DASHBOARD_URL || "http://127.0.0.1:8501");
    const tabs = page.getByRole("tab");
    await tabs.first().waitFor();
    const assistant = page.getByRole("tabpanel", { name: "Maintenance Assistant", exact: true });
    fs.mkdirSync("screenshots", { recursive: true });

    async function capture(name, bottom) {
      await bottom.waitFor();
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      const bounds = await bottom.boundingBox();
      if (bounds.y + bounds.height > 875) {
        await page.addStyleTag({ content: ".block-container { zoom: .83; max-width: 1490px; }" });
      }
      await page.screenshot({ path: `screenshots/${name}.png`, animations: "disabled" });
    }

    async function captureKnowledgeBase() {
      await page.getByRole("tab", { name: "Knowledge Base", exact: true }).click();
      const knowledge = page.getByRole("tabpanel", { name: "Knowledge Base", exact: true });
      const table = knowledge.getByRole("table", { name: "Indexed manual passages" });
      await table.waitFor();
      const rows = table.locator("tbody tr");
      if (await rows.count() !== 12) throw new Error("Expected 12 indexed passages");
      if (await knowledge.getByText("Slide view", { exact: true }).count()) {
        throw new Error("Expected a single Knowledge Base view");
      }
      const presentation = await page.addStyleTag({
        content: ".hero { display: none; } .kb-table th, .kb-table td { padding-block: 8px; }",
      });
      await capture("03-knowledge-base", rows.last());
      await presentation.evaluate(node => node.remove());
      const search = knowledge.getByRole("textbox", { name: "Search passages" });
      await search.fill("UR5E-011");
      await search.press("Enter");
      await rows.first().getByText("UR5E-011", { exact: true }).waitFor();
      if (await rows.count() !== 1) throw new Error("Expected one matching passage");
      await knowledge.getByRole("combobox", { name: "Read a full passage" }).click();
      await page.getByRole("option", { name: /^UR5E-011 ·/ }).click();
      await knowledge.getByText(/IP classification \| IP54/).waitFor();
      await knowledge.getByRole("link", { name: "Open official source", exact: true }).waitFor();
    }

    if (process.argv.includes("--knowledge-only")) {
      await captureKnowledgeBase();
      if (errors.length) throw new Error(errors.join("\n"));
      return;
    }

    const reviewOnly = process.argv.includes("--review-only");
    if (!reviewOnly) {
      await assistant.getByRole("button", { name: "Compare answers", exact: true }).click();
      await assistant.getByText("Retrieved manual sections", { exact: true }).waitFor({ timeout: 150_000 });
      if (await assistant.getByText("Response time", { exact: true }).count() !== 2) {
        throw new Error("Expected both live answers and response times");
      }
      await assistant.getByText("Verified reference answer", { exact: true }).click();
      await assistant.getByText(/The specified ambient range/).waitFor();
      await capture("01-maintenance-assistant", assistant.getByText(/Research prototype · Confirm guidance/));
    }

    await page.getByRole("tab", { name: "Research Results", exact: true }).click();
    const overview = page.getByRole("tabpanel", { name: "Overview", exact: true });
    const pending = overview.getByText(/Pilot results are pending/);
    if (await pending.isVisible()) {
      await capture("02-research-results-pending", overview.getByText(/Use both quality measures/));
    } else {
      await overview.getByText("Error patterns", { exact: true }).waitFor();
      if (!reviewOnly) {
        await overview.getByTestId("stVegaLiteChart").first().locator("canvas, svg.marks").first().waitFor();
        await capture("02-research-results", overview.getByText("Error patterns", { exact: true }));
      }
      await page.getByRole("tab", { name: "Answer Review", exact: true }).click();
      const review = page.getByRole("tabpanel", { name: "Answer Review", exact: true });
      await review.getByRole("heading", { name: /What ingress protection rating/ }).waitFor();
      await review.getByText("Without RAG", { exact: true }).waitFor();
      await review.getByText("With RAG", { exact: true }).waitFor();
      if (await review.getByText("Review note", { exact: true }).count() !== 2) {
        throw new Error("Expected one review note per condition");
      }
      const presentation = await page.addStyleTag({ content: ".hero { display: none; }" });
      await capture("04-answer-review", review.getByText(/Technical Specifications UR5e · UR5E-011 · Reference evidence/));
      await presentation.evaluate(node => node.remove());
      await review.getByText(/Technical Specifications UR5e · UR5E-011 · Reference evidence/).click();
      await review.getByRole("link", { name: "Open official source" }).waitFor();
      await review.getByText(/IP classification \| IP54/).waitFor();
      const question = review.getByRole("combobox");
      await question.click();
      await question.fill("C03");
      await page.getByRole("option", { name: /^C03 ·/ }).click();
      await review.getByRole("heading", { name: /planning space for a Control Box/ }).waitFor();
      await review.getByText(/1 of 2 reference passages retrieved/).waitFor();
    }

    if (!reviewOnly) {
      await captureKnowledgeBase();
    }
    if (errors.length) throw new Error(errors.join("\n"));
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
