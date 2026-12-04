// Ayaori Prompt Serverのウインドウで使う純関数。
//
// folderの木、検索、folder pathとlayerの変換、Load応答の適用、警告の整形。
// ComfyUIのappをimportしない（Nodeのtestから読み込むため）。

export const DEFAULT_FOLDER = "default";

// Load応答で書き換えるwidget。folder、名前、
// Random、seed等は保存対象ではないため触らない。
export const LOADED_WIDGETS = Object.freeze([
    "model_family", "content_rating", "delimiter", "prompt_text", "negative_prompt", "memo",
]);

function byName(a, b) {
    return a.localeCompare(b, undefined, { sensitivity: "base" }) || (a < b ? -1 : a > b ? 1 : 0);
}

function makeNode(name, path) {
    return { name, path, children: [], prompts: [] };
}

// list_promptsの応答（folderの一覧と、folderごとのprompt名）からfolderの木を作る
export function buildFolderTree(folders, promptsByFolder) {
    const root = makeNode("", "");
    const index = new Map([["", root]]);
    const ensure = (path) => {
        if (index.has(path)) return index.get(path);
        const cut = path.lastIndexOf("/");
        const parent = ensure(cut < 0 ? "" : path.slice(0, cut));
        const node = makeNode(cut < 0 ? path : path.slice(cut + 1), path);
        parent.children.push(node);
        index.set(path, node);
        return node;
    };
    const prompts = promptsByFolder || {};
    for (const path of [DEFAULT_FOLDER, ...(folders || []), ...Object.keys(prompts)]) {
        if (path) ensure(path);
    }
    for (const [path, names] of Object.entries(prompts)) {
        if (path) ensure(path).prompts = [...(names || [])].sort(byName);
    }
    const sortTree = (node) => {
        node.children.sort((a, b) => byName(a.name, b.name));
        node.children.forEach(sortTree);
    };
    sortTree(root);
    return root;
}

// 全folderを横断して名前で絞り込む（大文字・小文字を区別しない部分一致）
export function searchPrompts(promptsByFolder, query) {
    const needle = String(query || "").trim().toLowerCase();
    if (!needle) return [];
    const found = [];
    for (const [folder, names] of Object.entries(promptsByFolder || {})) {
        for (const name of names || []) {
            if (name.toLowerCase().includes(needle)) found.push({ folder, name });
        }
    }
    return found.sort((a, b) => byName(a.name, b.name) || byName(a.folder, b.folder));
}

export function folderPathToLayers(path) {
    const parts = String(path || "").split("/").filter(Boolean);
    return {
        folder_layer_1: parts[0] || DEFAULT_FOLDER,
        folder_layer_2: parts[1] || "",
        folder_layer_3: parts[2] || "",
    };
}

export function layersToFolderPath(l1, l2, l3) {
    const parts = [l1 || DEFAULT_FOLDER];
    if (l2) parts.push(l2);
    if (l2 && l3) parts.push(l3);
    return parts.join("/");
}

function findWidget(node, name) {
    return (node.widgets || []).find(w => w.name === name) || null;
}

function setValue(node, name, value) {
    const w = findWidget(node, name);
    if (!w) return;
    w.value = value;
    if (w.inputEl) w.inputEl.value = value;
}

// Load応答を適用する。成功応答だけを適用し、失敗時は何も変えない
export function applyLoadResponse(node, response) {
    if (!response || response.status !== "success" || !response.data) return false;
    const data = response.data;
    for (const name of LOADED_WIDGETS) {
        if (data[name] !== undefined) setValue(node, name, data[name]);
    }
    if (!node.properties) node.properties = {};
    node.properties.ayaori_loaded_prompt_path = response.loaded_path || "";
    setValue(node, "sample_image", response.thumbnail || "");
    return true;
}

// [{kind, value}] を実行時の状態表示と同じ形へ整形する
export function formatWarnings(warnings) {
    const grouped = new Map();
    for (const item of warnings || []) {
        if (!item || !item.kind) continue;
        if (!grouped.has(item.kind)) grouped.set(item.kind, []);
        const values = grouped.get(item.kind);
        if (item.value !== null && item.value !== undefined && !values.includes(String(item.value))) {
            values.push(String(item.value));
        }
    }
    return [...grouped].map(([kind, values]) => values.length ? `${kind}: ${values.join(", ")}` : kind)
        .join(" | ");
}

// ウインドウの対象が変わったら、プレビューと検索を空へ作り直す。同じ対象なら保つ。
// 保存先のfolderとprompt名はウインドウの状態に持たず、常に対象ノードのwidget
// （folder_layer_1〜3、prompt_name）を使う。ウインドウ側に保存先を持つと、
// 別のServerへ切り替えたときに前の選択で保存してしまう
export function stateForTarget(state, targetId) {
    if (state.targetId === targetId) return state;
    return { ...state, targetId, preview: null, query: "" };
}

export const MAX_FOLDER_DEPTH = 3;

// 選んでいるfolderの下に新しいfolderを作るときのpath。3階層を超える場合と、名前に
// pathの区切りを含む場合はerrorにする（rootへ作り直したりしない）。名前のそれ以外の
// 検査（Windowsの禁止文字等）は、folderを作る時にserverが行う
export function childFolderPath(parentPath, name) {
    const child = String(name || "").trim();
    if (!child) return { error: "invalid_folder_name" };
    if (/[\\/]/.test(child) || child === "." || child === "..") return { error: "invalid_folder_name" };
    const parts = String(parentPath || "").split("/").filter(Boolean);
    // 一番上の image はthumbnailの置き場所で、serverも断る。送る前に理由の文を出すため、ここでも断る
    if (!parts.length && child.toLowerCase() === "image") return { error: "imageFolderReserved" };
    if (parts.length >= MAX_FOLDER_DEPTH) return { error: "folder_depth_exceeded" };
    return { path: [...parts, child].join("/") };
}

export function withWarnings(text, warnings) {
    const formatted = formatWarnings(warnings);
    return formatted ? `${text} | WARNING: ${formatted}` : text;
}

// 押せる操作は「選択＝読込中」の時だけ。
// 選択が無ければ読込中を選んでいるものとする。何も読み込まず選択も無い時は保存（新規）だけ。
// 削除は選択しているタイルを消すので、選択が読込中と違う時も押せる（消したいのは読み込んでいない途中の版）
export function operationState({ selectedPath, loadedPath }) {
    const loaded = loadedPath || null;
    const selected = selectedPath ?? loaded;
    if (selected === null) return { load: false, save: true, reload: false, delete: false, thumbnail: false };
    if (selected === loaded) return { load: true, save: true, reload: true, delete: true, thumbnail: true };
    return { load: true, save: false, reload: false, delete: true, thumbnail: false };
}

// 浮き枠の位置。タイルの右、はみ出せば左、それも無理なら container の左端。下がはみ出せば上へずらす
export function hoverPosition({ tile, popup, container, gap = 6 }) {
    const right = container.left + container.width;
    const bottom = container.top + container.height;
    let left = tile.left + tile.width + gap;
    if (left + popup.width > right) {
        left = tile.left - gap - popup.width;
        if (left < container.left) left = container.left;
    }
    let top = tile.top;
    if (top + popup.height > bottom) top = bottom - popup.height;
    if (top < container.top) top = container.top;
    return { left, top };
}

// 入力欄の高さ（CSSのpx）。見た目の上限を画面の高さの6割にするため、倍率で割る
export function textAreaHeight({ contentHeight, manualHeight, viewportHeight, scale = 100 }) {
    const factor = (Number(scale) || 100) / 100;
    const cap = Math.floor((Number(viewportHeight) || 0) * 0.6 / factor);
    const content = Number(contentHeight) || 0;
    const wanted = Math.max(Number(manualHeight) || 0, content);
    const height = Math.min(cap, wanted);
    return { height: height > 0 ? height : null, scroll: content > cap };
}

export const relativePathOf = (folder, name) => `${folder}/${name}`;
export const loadedRelativePath = loadedPath => String(loadedPath || "").replace(/\.json$/i, "") || null;
