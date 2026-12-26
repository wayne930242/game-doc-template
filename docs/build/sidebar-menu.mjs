// The left menu follows the printed contents, which can nest several levels deep. This tidies it for reading:
// - a nested group that holds a single page becomes a plain link with the name of the group;
// - the first page of a group is 「總覽」 when it has the group's own name, so the name is not listed twice;
// - nested groups start closed, and so do the top groups of a long menu. Starlight opens the ones around the current page.
// The names and the order come from chapters.json (see scripts/split_chapters.py and scripts/generate_nav.py).
const LONG = 40;

const count = (entries) => entries.reduce((sum, entry) => sum + (entry.type === 'group' ? count(entry.entries) : 1), 0);

function tidy(entry, depth, long) {
	if (entry.type !== 'group') return entry;
	const entries = entry.entries.map((child) => tidy(child, depth + 1, long));
	if (depth && entries.length === 1 && entries[0].type === 'link') return { ...entries[0], label: entry.label };
	const [first, ...rest] = entries;
	const overview = rest.length && first.type === 'link' && first.label === entry.label;
	return { ...entry, collapsed: depth > 0 || long || entry.collapsed, entries: overview ? [{ ...first, label: '總覽' }, ...rest] : entries };
}

/** The sidebar of a Starlight route, tidied. The entries that come in are left as they are. */
export function tidyMenu(sidebar) {
	const long = count(sidebar) > LONG;
	return sidebar.map((entry) => tidy(entry, 0, long));
}

/** The links just before and after the current page in the menu, among those that `keep` lets through; undefined when the page is not listed. */
export function neighbours(sidebar, keep = () => true) {
	const flat = (entries) => entries.flatMap((entry) => (entry.type === 'group' ? flat(entry.entries) : keep(entry) ? [entry] : []));
	const links = flat(sidebar);
	const at = links.findIndex((entry) => entry.isCurrent);
	return at < 0 ? undefined : { prev: links[at - 1], next: links[at + 1] };
}

/** The id a content page would have at this address: 「/repo/rules/combat/」 → 「rules/combat」 on a site under 「/repo」. */
export function contentId(address, base = '/') {
	const [route, root] = [decodeURI(address).replace(/[?#].*$/, ''), base.replace(/\/+$/, '')];
	return (root && `${route}/`.startsWith(`${root}/`) ? route.slice(root.length) : route).replace(/^\/|\/$/g, '');
}
