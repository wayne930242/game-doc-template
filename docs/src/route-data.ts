// 左側選單的整理見 build/sidebar-menu.mjs。
//
// 上一頁／下一頁照左側選單的順序重算：starlight-auto-sidebar 算跨章節的連結時，後面的章節還沒照
// order 排好，一本書的最後一頁會連到下一本書的中間，不是第一頁。
//
// 工具頁（角色卡等可填寫的畫面）只出現在側邊欄，不排進規則的「上一頁／下一頁」。
// 工具頁寫在 src/pages/，不在 content 裡，用這點就能分辨，新增工具頁時不必改這個檔案。
// 工具頁列在 chapters.json 的 sidebar_links，會排在側邊欄最下面。
import { defineRouteMiddleware } from '@astrojs/starlight/route-data';
import { getCollection } from 'astro:content';
import { contentId, neighbours, tidyMenu } from '../build/sidebar-menu.mjs';

let contentIds: Promise<Set<string>> | undefined;

export const onRequest = defineRouteMiddleware(async ({ locals }, next) => {
	// starlight-auto-sidebar 會排好選單並重算上下頁，等它做完再處理
	await next();

	contentIds ??= getCollection('docs').then((entries) => new Set(entries.map((entry) => entry.id)));
	const ids = await contentIds;

	const { entry, pagination, sidebar } = locals.starlightRoute;
	const around = neighbours(sidebar, (entry) => ids.has(contentId(entry.href, import.meta.env.BASE_URL)));
	// 頁面自己在 frontmatter 寫了 prev 或 next 時，照它的設定
	if (entry.data.prev === undefined) pagination.prev = around?.prev;
	if (entry.data.next === undefined) pagination.next = around?.next;
	locals.starlightRoute.sidebar = tidyMenu(sidebar);
});
