import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

// Keeps a `game-doc-status` section in the system prompt: glossary, style decisions and
// translation progress from scripts/project_status.py. Refreshed before each user run; pi patches
// only a changed section, so an unchanged status costs no cache.
export default function gameDocStatus(pi: ExtensionAPI): void {
	pi.on("before_agent_start", async (event, ctx) => {
		if (event.messageType !== "user") return;
		const result = await pi.exec("uv", ["run", "--quiet", "python", "scripts/project_status.py"], {
			cwd: ctx.cwd,
			timeout: 20_000,
		});
		const text = result.code === 0 ? result.stdout.trim() : `project_status.py failed (exit ${result.code}): ${result.stderr.trim()}`;
		event.systemPromptOptions.sections["game-doc-status"] = text;
	});
}
