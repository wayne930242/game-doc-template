// 左側選單的整理見 build/sidebar-menu.mjs。
//
// 工具頁（角色卡等可填寫的畫面）只出現在側邊欄，不排進規則的「上一頁／下一頁」。
//
// Starlight 依側邊欄的順序串起上下頁，所以側邊欄裡的工具頁會接在最後一頁規則後面。
// 工具頁寫在 src/pages/，不在 content 裡，用這點就能分辨，新增工具頁時不必改這個檔案。
// 工具頁列在 chapters.json 的 sidebar_links，會排在側邊欄最下面；夾在規則中間時，前後兩頁規則之間的連結也會消失。
import { defineRouteMiddleware } from '@astrojs/starlight/route-data';
import { getCollection } from 'astro:content';
import { tidyMenu } from '../build/sidebar-menu.mjs';

let contentIds: Promise<Set<string>> | undefined;

export const onRequest = defineRouteMiddleware(async ({ locals }, next) => {
	// starlight-auto-sidebar 會重算上下頁，等它做完再處理
	await next();

	contentIds ??= getCollection('docs').then((entries) => new Set(entries.map((entry) => entry.id)));
	const ids = await contentIds;
	const isContent = (path: string) => ids.has(decodeURI(path).replace(/[?#].*$/, '').replace(/^\/|\/$/g, ''));

	const { id, pagination } = locals.starlightRoute;
	locals.starlightRoute.sidebar = tidyMenu(locals.starlightRoute.sidebar);
	const onTool = !isContent(id);
	if (onTool || (pagination.prev && !isContent(pagination.prev.href))) pagination.prev = undefined;
	if (onTool || (pagination.next && !isContent(pagination.next.href))) pagination.next = undefined;
});
