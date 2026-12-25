// 書中的圖片：點一下就在同一頁放大檢視，不離開正在讀的地方。版面在 src/styles/book-images.css。
// 圖片外面仍包著連到原圖的連結，所以 Ctrl／滑鼠中鍵點擊還是能另開分頁。
// 小圖示、已經在連結裡的圖，以及 `.no-zoom` 裡的圖不處理。

/** 在瀏覽器裡執行，所以要自成一體，不能用到外面的變數。 */
function client() {
	const SMALL = 200;
	const MAX = 6;
	const links = [];
	let viewer = null;

	function build() {
		const dialog = document.createElement('dialog');
		dialog.className = 'book-viewer';
		dialog.setAttribute('aria-label', '圖片放大檢視');
		dialog.innerHTML =
			'<div class="book-viewer-stage"><img alt="" draggable="false"></div>' +
			'<p class="book-viewer-caption"></p>' +
			'<button type="button" class="book-viewer-close" aria-label="關閉">✕</button>' +
			'<button type="button" class="book-viewer-prev" aria-label="上一張圖">‹</button>' +
			'<button type="button" class="book-viewer-next" aria-label="下一張圖">›</button>';
		document.body.append(dialog);
		const $ = (name) => dialog.querySelector(name);
		const stage = $('.book-viewer-stage');
		const img = $('img');
		const caption = $('.book-viewer-caption');
		const pointers = new Map();
		let index = 0;
		let view = { scale: 1, x: 0, y: 0 };
		let gesture = null;

		/** 圖片不會被拖到看不見：比畫面大多少，就只能移動多少 */
		function draw() {
			view.scale = Math.min(MAX, Math.max(1, view.scale));
			const room = (size, full) => Math.max(0, (size * view.scale - full) / 2);
			const limit = (value, most) => Math.min(most, Math.max(-most, value));
			view.x = limit(view.x, room(img.offsetWidth, stage.clientWidth));
			view.y = limit(view.y, room(img.offsetHeight, stage.clientHeight));
			img.style.transform = `translate(${view.x}px, ${view.y}px) scale(${view.scale})`;
			dialog.classList.toggle('is-zoomed', view.scale > 1);
		}
		/** 還沒放大時的大小：放滿畫面，小圖最多放到原尺寸的兩倍；寬螢幕兩側留位置給按鈕 */
		function fit() {
			if (!img.naturalWidth) return;
			const side = stage.clientWidth > 800 ? 144 : 0;
			const ratio = Math.min((stage.clientWidth - side) / img.naturalWidth, stage.clientHeight / img.naturalHeight, 2);
			img.style.width = `${img.naturalWidth * ratio}px`;
			img.style.height = `${img.naturalHeight * ratio}px`;
			draw();
		}
		const reset = () => ((view = { scale: 1, x: 0, y: 0 }), draw());
		/** 以畫面上的一點為中心縮放 */
		function zoom(scale, clientX, clientY) {
			const box = stage.getBoundingClientRect();
			const [px, py] = [clientX - box.left - box.width / 2, clientY - box.top - box.height / 2];
			const next = Math.min(MAX, Math.max(1, scale));
			const ratio = next / view.scale;
			view = { scale: next, x: px - (px - view.x) * ratio, y: py - (py - view.y) * ratio };
			draw();
		}
		function show(to) {
			index = (to + links.length) % links.length;
			const { href, alt, caption: text } = links[index];
			img.src = href;
			img.alt = alt;
			caption.textContent = text;
			reset();
			if (img.complete) fit();
		}
		const step = (by) => links.length > 1 && show(index + by);

		// 關閉一律經過瀏覽紀錄，這樣手機的返回鍵只會關掉圖片，不會離開這一頁
		const close = () => (history.state?.bookViewer ? history.back() : dialog.close());
		window.addEventListener('popstate', () => dialog.open && !history.state?.bookViewer && dialog.close());
		dialog.addEventListener('cancel', (event) => (event.preventDefault(), close()));
		dialog.addEventListener('close', () => (pointers.clear(), links[index].link.focus({ preventScroll: true })));
		$('.book-viewer-close').addEventListener('click', close);
		$('.book-viewer-prev').addEventListener('click', () => step(-1));
		$('.book-viewer-next').addEventListener('click', () => step(1));
		dialog.addEventListener('keydown', ({ key }) => {
			const box = stage.getBoundingClientRect();
			const middle = [box.left + box.width / 2, box.top + box.height / 2];
			if (key === 'ArrowLeft') step(-1);
			else if (key === 'ArrowRight') step(1);
			else if (key === '+' || key === '=') zoom(view.scale * 1.4, ...middle);
			else if (key === '-') zoom(view.scale / 1.4, ...middle);
			else if (key === '0') reset();
		});

		stage.addEventListener('wheel', (event) => (event.preventDefault(), zoom(view.scale * Math.exp(-event.deltaY / 400), event.clientX, event.clientY)), { passive: false });

		// 一指（或滑鼠）：放大後拖曳、沒放大時左右滑換圖、輕點放大或還原；兩指：縮放
		const center = () => {
			const all = [...pointers.values()];
			return { x: all.reduce((sum, p) => sum + p.x, 0) / all.length, y: all.reduce((sum, p) => sum + p.y, 0) / all.length };
		};
		const spread = () => {
			const [a, b] = [...pointers.values()];
			return Math.hypot(a.x - b.x, a.y - b.y);
		};
		stage.addEventListener('pointerdown', (event) => {
			if (event.button) return;
			stage.setPointerCapture(event.pointerId);
			pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
			if (pointers.size === 1) gesture = { moved: false, dx: 0, dy: 0, onImage: event.target === img, touch: event.pointerType === 'touch' };
			else gesture.moved = true;
		});
		stage.addEventListener('pointermove', (event) => {
			if (!pointers.has(event.pointerId) || pointers.size > 2) return;
			const [before, wide] = [center(), pointers.size === 2 ? spread() : 0];
			pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
			const after = center();
			gesture.dx += after.x - before.x;
			gesture.dy += after.y - before.y;
			if (Math.hypot(gesture.dx, gesture.dy) > 6) gesture.moved = true;
			view.x += after.x - before.x;
			view.y += after.y - before.y;
			if (wide) zoom((view.scale * spread()) / wide, after.x, after.y);
			else draw();
			if (pointers.size === 2 || view.scale > 1) gesture.held = true;
		});
		const release = (event) => {
			if (!pointers.delete(event.pointerId) || pointers.size) return;
			if (event.type === 'pointercancel') return;
			if (!gesture.moved) {
				if (!gesture.onImage) close();
				else if (view.scale > 1) reset();
				else zoom(Math.max(2, Math.min(4, img.naturalWidth / img.offsetWidth)), event.clientX, event.clientY);
			} else if (gesture.touch && !gesture.held && Math.abs(gesture.dx) > 50 && Math.abs(gesture.dx) > 1.5 * Math.abs(gesture.dy)) step(gesture.dx < 0 ? 1 : -1);
		};
		stage.addEventListener('pointerup', release);
		stage.addEventListener('pointercancel', release);
		img.addEventListener('load', fit);
		window.addEventListener('resize', () => dialog.open && fit());

		return {
			open(at) {
				dialog.classList.toggle('is-single', links.length < 2);
				dialog.showModal();
				show(at);
				history.pushState({ ...history.state, bookViewer: true }, '');
			},
		};
	}

	/** 圖片正下方整行斜體的圖說；同一段有好幾張圖時不知道說的是哪一張，就用圖片的替代文字 */
	function captionOf(paragraph) {
		const next = paragraph?.nextElementSibling;
		if (!next || paragraph.querySelectorAll('img').length > 1) return undefined;
		const only = next.tagName === 'P' && next.children.length === 1 && next.firstElementChild;
		return only && only.tagName === 'EM' && only.textContent === next.textContent.trim() ? only.textContent : undefined;
	}

	function start() {
		// 圖片開著時重新整理，紀錄裡還留著「圖片開著」；不清掉的話，下次要按兩次才關得掉
		if (history.state?.bookViewer) history.replaceState({ ...history.state, bookViewer: undefined }, '');
		for (const img of document.querySelectorAll('.sl-markdown-content img')) {
			if (img.closest('a, button, .no-zoom')) continue;
			if ((Number(img.getAttribute('width')) || img.naturalWidth || SMALL) < SMALL) continue;
			const paragraph = img.closest('p');
			const link = document.createElement('a');
			const at = links.length;
			link.href = img.currentSrc || img.src;
			link.className = 'book-image';
			link.setAttribute('aria-label', `放大圖片：${img.alt}`);
			img.replaceWith(link);
			link.append(img);
			links.push({ link, href: link.href, alt: img.alt, caption: captionOf(paragraph) ?? img.alt });
			link.addEventListener('click', (event) => {
				if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
				event.preventDefault();
				viewer ??= build();
				viewer.open(at);
			});
		}
	}
	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
	else start();
}

export const bookImagesScript = `(${client})();`;
