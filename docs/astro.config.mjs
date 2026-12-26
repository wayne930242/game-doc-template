// @ts-check
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';
import remarkCjkFriendly from 'remark-cjk-friendly';
import starlightAutoSidebar from 'starlight-auto-sidebar';
import { bookImagesScript } from './build/book-images.mjs';
import { bookPagesScript, remarkFindBookPages, remarkMarkBookPages } from './build/book-pages.mjs';

// ============================================
// 遊戲文件設定
// ============================================

const SITE_CONFIG = {
	// 網站標題（顯示在導航列）：由 generate_nav.py 依 style-decisions.json 的 site.title 寫入
	title: '遊戲規則文件',
	// 預設語言
	defaultLocale: 'zh-TW',
	localeLabel: '繁體中文',
	// SEO：設為 true 允許搜尋引擎索引
	allowIndexing: false,
};

// ============================================
// Astro 設定（通常不需修改）
// ============================================

export default defineConfig({
	markdown: {
		smartypants: false,
		// 粗體、斜體緊鄰中文標點時也能正確顯示，例如 **重點。**接著寫
		// 原書頁碼：會重組頁面的外掛請放在 remarkFindBookPages 與 remarkMarkBookPages 之間
		remarkPlugins: [remarkCjkFriendly, remarkFindBookPages, remarkMarkBookPages],
	},
	integrations: [
		starlight({
			title: SITE_CONFIG.title,
			head: [
				// SEO 設定
				{
					tag: 'meta',
					attrs: {
						name: 'robots',
						content: SITE_CONFIG.allowIndexing ? 'index, follow' : 'noindex, nofollow',
					},
				},
				// 等側邊欄捲到定位再畫出頁面，換頁時才不會閃（見 src/components/Sidebar.astro）
				{
					tag: 'link',
					attrs: { rel: 'expect', href: '#sidebar-ready', blocking: 'render' },
				},
				// 原書頁碼：右下角的目前頁碼與隱藏按鈕（build/book-pages.json 沒有資料時不顯示）
				{ tag: 'script', content: bookPagesScript },
				// 書中圖片：點一下在同一頁放大檢視
				{ tag: 'script', content: bookImagesScript },
			],
			defaultLocale: 'root',
			locales: {
				root: { label: SITE_CONFIG.localeLabel, lang: SITE_CONFIG.defaultLocale },
			},
			// ============================================
			// 側邊欄設定
			// TODO: 根據您的內容結構修改
			// ============================================
			sidebar: [],
			components: { Pagination: './src/components/Pagination.astro', Sidebar: './src/components/Sidebar.astro' },
			plugins: [starlightAutoSidebar()],
			// 整理左側選單；工具頁（角色卡等）不排進規則的上下頁
			routeMiddleware: './src/route-data.ts',
			customCss: ['./src/styles/custom.css', './src/styles/book-pages.css', './src/styles/book-images.css', './src/styles/home.css'],
		}),
	],
});
