// Show where the printed book turns to a new page, so readers can compare the site with it.
//
// The content pages carry no page numbers. book-pages.json, written by scripts/page_marks.py, lists, for each content file, the printed
// pages in the order the text meets them. Each entry is [page, start of the first line on it]; the
// first entry has no text because it covers the top of the file. A third value N means the Nth later
// line that starts that way. Keying by text instead of line number lets the content change freely.
// `_books` names the books when the site holds several, by the folder each one is in: 「starter-set」, or
// 「starter-set/players」 when two books share a top-level chapter. An empty file shows nothing.
//
// remarkFindBookPages must run before any plugin that rebuilds parts of the page (stat blocks, cards), while every line is still where the file has it. remarkMarkBookPages runs after them.
// The numbers are drawn by CSS (src/styles/book-pages.css), which keeps them out of the search index,
// the table of contents and copied text.
import path from 'node:path';
import pages from './book-pages.json' with { type: 'json' };

/** 「docs/src/content/docs/handbook/combat/index.md」 → 「handbook/combat/index」 */
const pageKey = (file) =>
	(file ?? '')
		.split(path.sep)
		.join('/')
		.replace(/^.*\/content\/docs\//, '')
		.replace(/\.mdx?$/, '');

/** The book a page belongs to, when the site holds several. */
export function bookName(key, books = pages._books ?? {}) {
	const at = `${key.replace(/^bilingual\//, '')}/`;
	const folder = Object.keys(books)
		.filter((start) => at.startsWith(`${start}/`))
		.sort((a, b) => b.length - a.length)[0];
	return folder && (/《/.test(books[folder]) ? books[folder] : `《${books[folder]}》`);
}

/** Only the letters and digits of a line, so new links, bold or punctuation do not matter. A heading keeps one #. Same as plain() in scripts/_source_pages.py. */
export const plain = (line) =>
	(/^#{1,6} /.test(line) ? '#' : '') +
	line
		.replace(/<!--.*?-->|<\/?[a-z][^>]*>/gi, '')
		.replace(/\]\([^)]*\)/g, ']')
		.replace(/[^\p{L}\p{N}]+/gu, '');

/** Find the line of each mark. Returns [page, line index] pairs and the marks whose text is gone. */
export function resolveMarks(marks, markdown) {
	const lines = markdown.split('\n').map(plain);
	const found = [];
	const missing = [];
	let last = -1;
	for (const [page, start = '', nth = 1] of marks) {
		let left = nth;
		const line = lines.findIndex((text, index) => index > last && text && text.startsWith(start) && --left === 0);
		if (line < 0) {
			missing.push([page, start]);
			continue;
		}
		found.push([page, line]);
		last = line;
	}
	return { found, missing };
}

/** The outermost block that starts on the line, or else the innermost list item, table row or block around it. */
function blockAt(parent, line) {
	const node = parent.children.find((child) => child.position && child.position.start.line <= line && line <= child.position.end.line);
	if (!node || node.position.start.line === line) return node;
	if (node.type === 'table') return node.children.find((row, index) => index > 0 && row.position.start.line === line) ?? node;
	if (['list', 'listItem', 'blockquote', 'containerDirective'].includes(node.type)) return blockAt(node, line) ?? node;
	return node;
}

/** A page that starts with an aside or a framed block is marked above its frame, not under its title. */
export function lift(root, node) {
	for (const [index, block] of root.children.entries()) {
		if (block === node) return node;
		if (block.type === 'containerDirective') {
			// A picture or comment at the top of an aside is not the first line of its text.
			const body = block.children.filter((child) => !child.data?.directiveLabel && child.type !== 'html' && child.children?.[0]?.type !== 'image');
			if (body[0] === node || (body[0]?.type === 'list' && body[0].children[0] === node)) return block;
		}
		if (block.type === 'html' && /^<div/.test(block.value) && root.children[index + 1] === node) return block;
	}
	return node;
}

export function remarkFindBookPages() {
	return (root, file) => {
		const key = pageKey(file?.path);
		const marks = pages[key];
		if (!marks) return;
		const { found, missing } = resolveMarks(marks, String(file.value));
		for (const [page, start] of missing) console.warn(`[book-pages] ${key}：找不到第 ${page} 頁開頭的「${start}」，請執行 scripts/page_marks.py --write`);
		for (const [page, line] of found) {
			const node = blockAt(root, line + 1);
			if (node) lift(root, node).bookPage = page;
		}
		file.data.bookPages = found.map(([page]) => page);
		file.data.bookName = bookName(key);
	};
}

function mark(tag, page, used, book = '原書') {
	const id = `p${page}`;
	const properties = { className: ['book-page'], role: 'doc-pagebreak', ariaLabel: `${book}第 ${page} 頁`, dataPage: String(page) };
	// A page comes up twice where the site puts text in another order than the book. The link goes to the first.
	if (!used.has(id)) properties.id = id;
	used.add(id);
	return { type: 'bookPage', data: { hName: tag, hProperties: properties }, children: [] };
}

export function remarkMarkBookPages() {
	return (root, file) => {
		const numbers = file?.data?.bookPages;
		if (!numbers?.length) return;
		const used = new Set();
		(function visit(parent) {
			parent.children = parent.children.flatMap((node) => {
				const before = [];
				if (node.bookPage) {
					// Nothing may stand between two list items or two table rows, so the mark goes inside.
					const inside = { listItem: node.children?.find((child) => child.type === 'paragraph'), tableRow: node.children?.[0] }[node.type];
					if (inside) inside.children.unshift(mark('span', node.bookPage, used, file.data.bookName));
					else before.push(mark('div', node.bookPage, used, file.data.bookName));
				}
				if (node.children) visit(node);
				return [...before, node];
			});
		})(root);
		const [first, last] = [Math.min(...numbers), Math.max(...numbers)];
		root.children.unshift({
			type: 'bookPageRange',
			data: { hName: 'div', hProperties: { className: ['book-range'], dataPages: first === last ? `${first}` : `${first}–${last}`, dataBook: file.data.bookName ?? '原書' } },
			children: [],
		});
	};
}

/** Runs in the browser: the current page in a corner, and the button that hides or shows the numbers. */
function client() {
	const root = document.documentElement;
	const KEY = 'book-pages';
	try {
		if (localStorage.getItem(KEY) === 'off') root.dataset.bookPages = 'off';
	} catch {}
	const start = () => {
		const marks = [...document.querySelectorAll('.book-page')];
		if (!marks.length) return;
		const toggle = () => {
			const button = document.createElement('button');
			button.type = 'button';
			button.addEventListener('click', () => {
				const off = root.dataset.bookPages !== 'off';
				if (off) root.dataset.bookPages = 'off';
				else delete root.dataset.bookPages;
				try {
					if (off) localStorage.setItem(KEY, 'off');
					else localStorage.removeItem(KEY);
				} catch {}
				label();
				update();
			});
			return button;
		};
		const book = document.querySelector('.book-range')?.dataset.book ?? '原書';
		const now = document.createElement('div');
		now.className = 'book-now';
		const [name, number] = [document.createElement('span'), document.createElement('span')];
		name.className = 'book-name';
		name.textContent = book;
		const buttons = [toggle(), toggle()];
		now.append(name, number, buttons[0]);
		document.body.append(now);
		document.querySelector('.book-range')?.append(buttons[1]);
		const label = () => {
			for (const button of buttons) button.textContent = root.dataset.bookPages === 'off' ? '顯示頁碼' : '隱藏頁碼';
		};
		const update = () => {
			let current = marks[0];
			for (const mark of marks) if (mark.getBoundingClientRect().top < innerHeight * 0.4) current = mark;
			number.textContent = `p. ${current.dataset.page}`;
		};
		let waiting = false;
		const later = () => {
			if (waiting) return;
			waiting = true;
			requestAnimationFrame(() => {
				waiting = false;
				update();
			});
		};
		addEventListener('scroll', later, { passive: true });
		addEventListener('resize', later);
		label();
		update();
	};
	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
	else start();
}

export const bookPagesScript = `(${client})();`;
