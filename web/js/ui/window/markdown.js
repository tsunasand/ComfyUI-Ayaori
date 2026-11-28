// 最小限のMarkdown描画。
//
// Markdownから許可要素だけの木を作る純関数（parseMarkdown）と、木をDOMにする関数
// （renderMarkdown）に分ける。木のnodeは {tag, children} か {text} だけで、属性を
// 持たない。DOMは createElement / createTextNode で組み立て、HTML文字列を生成も解釈も
// しない。raw HTMLは文字列のまま text になる。linkはclickできる要素にせず label だけを
// 残す。描画に失敗したら source をそのまま text として表示する（plain）。
//
// ComfyUIのappをimportしない（Nodeのtestから読み込むため）。

export const ALLOWED_TAGS = Object.freeze([
    "h1", "h2", "h3", "h4", "h5", "h6", "p", "br", "ul", "ol", "li",
    "table", "thead", "tbody", "tr", "th", "td", "blockquote", "strong", "em", "code", "pre",
]);
const ALLOWED = new Set(ALLOWED_TAGS);

// 入れ子の上限。深い入力で再帰が暴走しないようにし、超えた分は text として扱う。
const MAX_BLOCK_DEPTH = 8;
const MAX_INLINE_DEPTH = 6;

const FENCE_RE = /^\s{0,3}```/;
const HEADING_RE = /^\s{0,3}(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$/;
const UL_RE = /^(\s*)[-*+][ \t]+(.*)$/;
const OL_RE = /^(\s*)\d{1,9}[.)][ \t]+(.*)$/;
const QUOTE_RE = /^\s{0,3}>[ \t]?(.*)$/;
const TABLE_SEPARATOR_RE = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;

function element(tag, children) {
    return { tag, children };
}
function textNode(text) {
    return { text };
}

// ── inline ─────────────────────────────────────────────────────────────

function pushText(out, text) {
    if (!text) return;
    const last = out[out.length - 1];
    if (last && last.tag === undefined) last.text += text;
    else out.push(textNode(text));
}

export function parseInline(source, depth = 0) {
    const out = [];
    if (depth > MAX_INLINE_DEPTH) {
        pushText(out, source);
        return out;
    }
    let i = 0;
    let plain = "";
    const flush = () => { pushText(out, plain); plain = ""; };
    while (i < source.length) {
        const ch = source[i];
        if (ch === "`") {
            const end = source.indexOf("`", i + 1);
            if (end > i + 1) {
                flush();
                out.push(element("code", [textNode(source.slice(i + 1, end))]));
                i = end + 1;
                continue;
            }
        } else if (ch === "*" && source[i + 1] === "*") {
            const end = source.indexOf("**", i + 2);
            if (end > i + 2) {
                flush();
                out.push(element("strong", parseInline(source.slice(i + 2, end), depth + 1)));
                i = end + 2;
                continue;
            }
        } else if (ch === "*" && source[i + 1] !== " " && source[i + 1] !== undefined) {
            let end = source.indexOf("*", i + 1);
            // "**" の片割れは強調の終わりとして使わない
            while (end !== -1 && source[end + 1] === "*") end = source.indexOf("*", end + 2);
            if (end > i + 1) {
                flush();
                out.push(element("em", parseInline(source.slice(i + 1, end), depth + 1)));
                i = end + 1;
                continue;
            }
        } else if (ch === "[") {
            // 宛先は括弧を1段まで含められる（`javascript:alert(1)` の `)` で切れないように）
            const match = /^\[([^\]\n]*)\]\(((?:[^()\n]|\([^()\n]*\))*)\)/.exec(source.slice(i));
            if (match) {
                // linkはclickできる要素にせず、labelだけを残す（宛先は捨てる）
                flush();
                for (const node of parseInline(match[1], depth + 1)) {
                    if (node.tag === undefined) pushText(out, node.text);
                    else out.push(node);
                }
                i += match[0].length;
                continue;
            }
        }
        plain += ch;
        i++;
    }
    flush();
    return out;
}

// ── block ──────────────────────────────────────────────────────────────

function splitRow(line) {
    let row = line.trim();
    if (row.startsWith("|")) row = row.slice(1);
    if (row.endsWith("|")) row = row.slice(0, -1);
    return row.split("|").map(cell => cell.trim());
}

function isTableStart(lines, i) {
    return lines[i].trim().startsWith("|") && i + 1 < lines.length
        && lines[i + 1].includes("-") && TABLE_SEPARATOR_RE.test(lines[i + 1]);
}

function startsBlock(lines, i) {
    const line = lines[i];
    return FENCE_RE.test(line) || HEADING_RE.test(line) || UL_RE.test(line) || OL_RE.test(line)
        || QUOTE_RE.test(line) || isTableStart(lines, i);
}

function parseList(lines, i, re, tag, depth) {
    const items = [];
    while (i < lines.length) {
        const match = re.exec(lines[i]);
        if (!match) break;
        let text = match[2];
        i++;
        // 字下げした続きの行は同じ項目の続き（折り返し）として扱う
        while (i < lines.length && lines[i].trim() !== "" && /^\s+\S/.test(lines[i])
               && !UL_RE.test(lines[i]) && !OL_RE.test(lines[i])) {
            text += " " + lines[i].trim();
            i++;
        }
        items.push(element("li", parseInline(text, 0)));
    }
    return [element(tag, items), i];
}

function parseBlocks(lines, depth) {
    const out = [];
    let i = 0;
    while (i < lines.length) {
        const line = lines[i];
        if (line.trim() === "") { i++; continue; }

        if (FENCE_RE.test(line)) {
            const body = [];
            i++;
            while (i < lines.length && !FENCE_RE.test(lines[i])) body.push(lines[i++]);
            if (i < lines.length) i++;  // 閉じのfence
            out.push(element("pre", [element("code", [textNode(body.join("\n"))])]));
            continue;
        }
        const heading = HEADING_RE.exec(line);
        if (heading) {
            out.push(element(`h${heading[1].length}`, parseInline(heading[2], 0)));
            i++;
            continue;
        }
        if (isTableStart(lines, i)) {
            const header = splitRow(lines[i]);
            i += 2;
            const rows = [];
            while (i < lines.length && lines[i].trim().startsWith("|")) rows.push(splitRow(lines[i++]));
            const thead = element("thead", [element("tr",
                header.map(cell => element("th", parseInline(cell, 0))))]);
            const tbody = element("tbody", rows.map(row => element("tr",
                row.map(cell => element("td", parseInline(cell, 0))))));
            out.push(element("table", [thead, tbody]));
            continue;
        }
        if (QUOTE_RE.test(line)) {
            const inner = [];
            while (i < lines.length && QUOTE_RE.test(lines[i])) inner.push(QUOTE_RE.exec(lines[i++])[1]);
            const children = depth < MAX_BLOCK_DEPTH
                ? parseBlocks(inner, depth + 1)
                : [element("p", [textNode(inner.join("\n"))])];
            out.push(element("blockquote", children));
            continue;
        }
        if (UL_RE.test(line)) {
            const [list, next] = parseList(lines, i, UL_RE, "ul", depth);
            out.push(list);
            i = next;
            continue;
        }
        if (OL_RE.test(line)) {
            const [list, next] = parseList(lines, i, OL_RE, "ol", depth);
            out.push(list);
            i = next;
            continue;
        }

        // 段落: 空行か別のblockまで。行末に空白2つがある行だけ改行（br）にする
        const children = [];
        let first = true;
        while (i < lines.length && lines[i].trim() !== "" && (first || !startsBlock(lines, i))) {
            const raw = lines[i];
            const hardBreak = / {2,}$/.test(raw);
            if (!first) {
                const prev = children[children.length - 1];
                if (!(prev && prev.tag === "br")) pushText(children, " ");
            }
            for (const node of parseInline(raw.trim(), 0)) {
                if (node.tag === undefined) pushText(children, node.text);
                else children.push(node);
            }
            if (hardBreak) children.push(element("br", []));
            first = false;
            i++;
        }
        out.push(element("p", children));
    }
    return out;
}

export function parseMarkdown(text) {
    const lines = String(text ?? "").replace(/\r\n?/g, "\n").split("\n");
    return parseBlocks(lines, 0);
}

// ── DOM ────────────────────────────────────────────────────────────────

function buildNode(node, doc) {
    if (node.tag === undefined) return doc.createTextNode(String(node.text));
    if (!ALLOWED.has(node.tag)) throw new Error(`markdown: tag not allowed: ${node.tag}`);
    const el = doc.createElement(node.tag);
    for (const child of node.children) el.appendChild(buildNode(child, doc));
    return el;
}

function plainNode(text, doc) {
    const el = doc.createElement("pre");
    el.textContent = String(text ?? "");
    return el;
}

export function renderMarkdown(text, doc, options = {}) {
    const parse = options.parse || parseMarkdown;
    try {
        const tree = parse(text);
        const root = doc.createDocumentFragment();
        for (const node of tree) root.appendChild(buildNode(node, doc));
        return { mode: "markdown", node: root };
    } catch (error) {
        // 表示はplain textへ切り替え、詳細はconsoleへ残す（実行は止めない）
        console.warn("[Ayaori] help markdown rendering failed; showing plain text", error);
        return { mode: "plain", node: plainNode(text, doc) };
    }
}

// ── Editing Helpの言語の切出し ──────────────────────────────────────────

export const LANGUAGE_HEADINGS = Object.freeze({
    "en": "## English",
    "ja": "## 日本語",
    "zh-CN": "## 简体中文",
    "zh-TW": "## 繁體中文",
});

function sectionFor(lines, heading) {
    const start = lines.findIndex(line => line.trimEnd() === heading);
    if (start < 0) return null;
    const headings = new Set(Object.values(LANGUAGE_HEADINGS));
    let end = start + 1;
    while (end < lines.length && !headings.has(lines[end].trimEnd())) end++;
    return lines.slice(start, end).join("\n");
}

export function extractLanguageSection(markdown, language) {
    const lines = String(markdown ?? "").replace(/\r\n?/g, "\n").split("\n");
    const wanted = LANGUAGE_HEADINGS[language];
    if (wanted) {
        const section = sectionFor(lines, wanted);
        if (section !== null) return section;
    }
    const english = sectionFor(lines, LANGUAGE_HEADINGS.en);
    return english !== null ? english : lines.join("\n");
}
