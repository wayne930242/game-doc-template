/** 分享連結時來抓預覽的爬蟲。User-Agent 可以偽造，所以只給預覽頁，不給內文。 */
const SOCIAL_CRAWLERS =
  /facebookexternalhit|Twitterbot|LinkedInBot|Slackbot|Discordbot|TelegramBot|WhatsApp/i;

export function isSocialCrawler(userAgent: string | null): boolean {
  return SOCIAL_CRAWLERS.test(userAgent ?? "");
}

/** 網頁對應的預覽頁（由 docs/build/social-preview.mjs 產生）；圖片、樣式等檔案沒有預覽頁。 */
export function previewPath(pathname: string): string | null {
  const page = pathname.replace(/\/(?:index\.html)?$/, "");
  return /\.[a-z0-9]+$/i.test(page) ? null : `/_preview${page}/index.html`;
}
