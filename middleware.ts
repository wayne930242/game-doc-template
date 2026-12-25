import { COOKIE_NAME, escapeHtml, verifyAuthCookieValue } from "./lib/site-auth-shared";
import { isSocialCrawler, previewPath } from "./lib/social-preview";

const PASSWORD = process.env.SITE_PASSWORD || "";

function getCookie(cookieHeader: string | null, name: string): string | null {
  if (!cookieHeader) return null;
  const match = cookieHeader.match(new RegExp(`(?:^|;\\s*)${name}=([^;]*)`));
  return match ? match[1] : null;
}

function getLoginHTML(redirectPath: string, error: boolean) {
  return `<!DOCTYPE html>
<html lang="zh-TW">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>請輸入密碼</title>
  <style>
    * { box-sizing: border-box; }
    body {
      font-family: system-ui, sans-serif;
      background: #1a1a2e;
      color: #eee;
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      margin: 0;
    }
    .container {
      background: #16213e;
      padding: 2rem;
      border-radius: 8px;
      width: 100%;
      max-width: 320px;
    }
    h1 { font-size: 1.25rem; margin: 0 0 1.5rem; text-align: center; }
    input {
      width: 100%;
      padding: 0.75rem;
      border: 1px solid #333;
      border-radius: 4px;
      background: #0f0f1a;
      color: #eee;
      font-size: 1rem;
      margin-bottom: 1rem;
    }
    input:focus { outline: none; border-color: #4a6fa5; }
    button {
      width: 100%;
      padding: 0.75rem;
      background: #4a6fa5;
      color: #fff;
      border: none;
      border-radius: 4px;
      font-size: 1rem;
      cursor: pointer;
    }
    button:hover { background: #3d5a80; }
    .error { color: #e74c3c; font-size: 0.875rem; margin-bottom: 1rem; text-align: center; }
  </style>
</head>
<body>
  <div class="container">
    <h1>請輸入密碼</h1>
    ${error ? '<p class="error">密碼錯誤</p>' : ''}
    <form method="POST" action="/api/site-auth">
      <input type="hidden" name="redirect" value="${escapeHtml(redirectPath)}" />
      <input type="password" name="password" placeholder="密碼" autofocus required />
      <button type="submit">進入</button>
    </form>
  </div>
</body>
</html>`;
}

export default async function middleware(request: Request) {
  // Skip if no password configured
  if (!PASSWORD) {
    return;
  }

  const url = new URL(request.url);
  const { pathname } = url;

  // Skip API routes
  if (pathname.startsWith("/api/")) {
    return;
  }

  const cookieHeader = request.headers.get("cookie");
  const authCookie = getCookie(cookieHeader, COOKIE_NAME);
  if (await verifyAuthCookieValue(authCookie, PASSWORD)) {
    return;
  }

  // 社群爬蟲只拿到標題、簡介與預覽圖。這個標頭就是 @vercel/functions 的 rewrite()
  const preview = previewPath(pathname);
  if (preview && isSocialCrawler(request.headers.get("user-agent"))) {
    return new Response(null, {
      headers: { "x-middleware-rewrite": new URL(preview, url).toString() },
    });
  }

  const error = url.searchParams.get("error") === "1";
  const cleanParams = new URLSearchParams(url.searchParams);
  cleanParams.delete("error");
  const cleanQuery = cleanParams.toString();
  const redirectPath = pathname + (cleanQuery ? `?${cleanQuery}` : "");
  return new Response(getLoginHTML(redirectPath, error), {
    status: 401,
    headers: { "Content-Type": "text/html; charset=utf-8" },
  });
}

// 不用密碼的只有：預覽頁、預覽圖、網站圖示、robots.txt 與登入用的 api。
// _astro 放書中圖片、樣式與程式，也要密碼；登入頁的樣式寫在頁面內，不會用到它。
export const config = {
  matcher: ["/((?!_preview/|og-image\\.(?:jpg|png|webp)$|favicon\\.[a-z]+$|robots\\.txt$|api/).*)"],
};
