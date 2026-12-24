// Ayaori Prompt Serverのウインドウ。
//
// 左はfolderの木、右は選んだfolderのprompt一覧（thumbnail付きのタイル、見えている分だけ
// 読み込む）、上は全folder横断の名前検索。下に保存先、名前、属性、positive／negative／memoの編集欄、
// thumbnailの追加と削除、Save、Reload、Delete、画像folderを開く操作を置く。
//
// タイルのクリックは選択だけで、読込は「読込」ボタン。ダブルクリックとプレビュー欄は
// やめた。タイルにマウスを乗せて約0.4秒たつと、prompt名とpositiveの本文の浮き枠を出す。選択が読込中と違う時は
// 「読込」以外の操作を押せなくする（見えているものと操作の対象が食い違う状態を作らない）。書きかけがある時に
// タイルを押すと「保存」「キャンセル」「保存しない」の確認を出す（初期の選択はキャンセル）。入力欄は本文に合わせて
// 伸ばし、手で変えた高さはウインドウの種類と欄ごとにブラウザへ保存する。
//
// 値はノードのwidgetに持ち、編集はすぐwidgetへ書き込む。ウインドウ表示中に
// widgetが別の経路で変わったら表示を更新し、編集中（入力欄にfocusがある）の欄は上書き
// せず変更があったことを示す。DOMはui/windowの部品で組み立て、文字列は
// textContentで入れる。

import { app } from "../../../../scripts/app.js";
import { api } from "../../../../scripts/api.js";
import { createWindow } from "../ui/window/panel.js";
import { openServerHelp } from "./server_help_window.js";
import { el, clear, option } from "../ui/window/dom.js";
import { writeWidget } from "../ui/window/widget_bridge.js";
import { getScale } from "../ui/window/scale.js";
import { getTextHeight, setTextHeight } from "../ui/window/text_height.js";
import { askChoice } from "../ui/window/choice.js";
import { buildFolderTree, searchPrompts, layersToFolderPath, stateForTarget, childFolderPath,
         operationState, hoverPosition, textAreaHeight, relativePathOf, loadedRelativePath }
    from "./server_window_model.js";
import * as actions from "./server_actions.js";
import { FIELDS, beginOperation, captureState, clearNeedsConfirm, hasUnsavedEdits } from "./server_overwrite_guard.js";
import { configConnected, effectiveModelFamily, familiesChanged, familyChoice, loadFamilies,
         onFamiliesChanged } from "./model_family_source.js";

const DICTIONARY = {
    en: {
        title: "Ayaori Prompt Server", target: "Target", noTarget: "(no target)", language: "Language",
        close: "Close", search: "Search prompts", folders: "Folders", prompts: "Prompts",
        results: "Search results", empty: "No prompts here.", noNode: "Select a Ayaori Prompt Server.",
        load: "Load", reload: "Reload", save: "Save", deletePrompt: "Delete prompt",
        clear: "Clear", clearNothing: "Nothing to clear.",
        clearQuestion: "The current prompt is not saved.\nClearing discards your edits. Continue?",
        saveTo: "Save to", newFolder: "New folder", newFolderName: "New folder name", rootRow: "..", rootNoSave: "Prompts cannot be saved without a folder. Select or create a folder.",
        name: "Prompt name", modelFamily: "Model family", contentRating: "Content rating",
        delimiter: "Delimiter", positive: "Prompt", negative: "Negative Prompt", memo: "Memo",
        thumbnail: "Thumbnail", dropHere: "Drop an image here", deleteThumbnail: "Delete thumbnail",
        thumbHeld: 'When you save, this image becomes the thumbnail of "{name}".',
        openFolder: "Open image folder", changedElsewhere: "Changed elsewhere while you were editing.",
        loading: "Loading…", status: "Status",
        invalid_folder_name: "Invalid folder name.", folder_depth_exceeded: "Folders can be at most 3 levels deep.",
        folderCreateFailed: "Could not create the folder.",
        folderCaseConflict: '"{name}" already exists. Names that differ only in upper/lower case cannot be used.',
        imageFolderReserved: '"image" is where thumbnails are kept, so it cannot be a top-level folder.',
        needLoaded: "Select the loaded prompt to use this.", loadedBadge: "Loaded", hoverError: "Could not read this prompt ({code})",
        deleteQuestion: 'Delete the prompt "{path}"?',
        choiceQuestion: 'The current prompt is not saved. Save it before opening "{name}"?',
        choiceSave: "Save", choiceCancel: "Cancel", choiceDiscard: "Don't save",
        unregistered: "{value} (unregistered)", registerFamily: "Register this family (name: {value})",
    },
    ja: {
        title: "Ayaori Prompt Server", target: "対象", noTarget: "（対象なし）", language: "言語",
        close: "閉じる", search: "promptを検索", folders: "フォルダ", prompts: "prompt",
        results: "検索結果", empty: "promptがありません。", noNode: "Ayaori Prompt Serverを選んでください。",
        load: "読込", reload: "再読込", save: "保存", deletePrompt: "promptを削除",
        clear: "クリア", clearNothing: "クリアするものがありません",
        clearQuestion: "今のpromptは保存されていません。\nクリアすると編集した内容は失われます。続けますか？",
        saveTo: "保存先", newFolder: "新しいフォルダ", newFolderName: "新しいフォルダの名前", rootRow: "..", rootNoSave: "フォルダ無しでは保存できません。フォルダを選ぶか作ってください",
        name: "prompt名", modelFamily: "Model family", contentRating: "Content rating",
        delimiter: "区切り", positive: "Prompt", negative: "Negative Prompt", memo: "Memo",
        thumbnail: "サムネイル", dropHere: "ここに画像をドロップ", deleteThumbnail: "サムネイルを削除",
        thumbHeld: "保存すると、この画像が「{name}」のサムネイルになります",
        openFolder: "画像フォルダを開く", changedElsewhere: "編集中に別の経路で変更されました。",
        loading: "読み込み中…", status: "状態",
        invalid_folder_name: "フォルダ名が正しくありません。", folder_depth_exceeded: "フォルダは3階層までです。",
        folderCreateFailed: "フォルダを作成できませんでした。",
        folderCaseConflict: "「{name}」が既にあります。大文字・小文字だけ違う名前は使えません。",
        imageFolderReserved: "image はサムネイルの置き場所なので、一番上のフォルダには使えません。",
        needLoaded: "読み込んだpromptを選ぶと操作できます", loadedBadge: "読込中", hoverError: "読み込めませんでした（{code}）",
        deleteQuestion: "prompt『{path}』を削除しますか？",
        choiceQuestion: "今のpromptは保存されていません。『{name}』を開く前に保存しますか？",
        choiceSave: "保存", choiceCancel: "キャンセル", choiceDiscard: "保存しない",
        unregistered: "{value}（未登録）", registerFamily: "このfamilyを登録する（名前: {value}）",
    },
    "zh-CN": {
        title: "Ayaori Prompt Server", target: "对象", noTarget: "（无对象）", language: "语言",
        close: "关闭", search: "搜索prompt", folders: "文件夹", prompts: "prompt",
        results: "搜索结果", empty: "这里没有prompt。", noNode: "请选择Ayaori Prompt Server。",
        load: "加载", reload: "重新加载", save: "保存", deletePrompt: "删除prompt",
        clear: "清空", clearNothing: "没有可清空的内容。",
        clearQuestion: "当前的prompt尚未保存。\n清空后，编辑的内容将丢失。要继续吗？",
        saveTo: "保存到", newFolder: "新建文件夹", newFolderName: "新文件夹名称", rootRow: "..", rootNoSave: "没有文件夹时无法保存。请选择或新建文件夹",
        name: "prompt名称", modelFamily: "Model family", contentRating: "Content rating",
        delimiter: "分隔符", positive: "Prompt", negative: "Negative Prompt", memo: "Memo",
        thumbnail: "缩略图", dropHere: "将图片拖放到这里", deleteThumbnail: "删除缩略图",
        thumbHeld: "保存后，此图片将成为「{name}」的缩略图",
        openFolder: "打开图片文件夹", changedElsewhere: "编辑期间已在其他地方被修改。",
        loading: "加载中…", status: "状态",
        invalid_folder_name: "文件夹名称无效。", folder_depth_exceeded: "文件夹最多3层。",
        folderCreateFailed: "无法创建文件夹。",
        folderCaseConflict: "“{name}”已存在。不能使用仅大小写不同的名称。",
        imageFolderReserved: "image 是存放缩略图的位置，不能用作最上层文件夹。",
        needLoaded: "选择已加载的prompt后即可操作", loadedBadge: "已加载", hoverError: "无法读取（{code}）",
        deleteQuestion: "删除prompt『{path}』？",
        choiceQuestion: "当前prompt尚未保存。打开『{name}』之前要保存吗？",
        choiceSave: "保存", choiceCancel: "取消", choiceDiscard: "不保存",
        unregistered: "{value}（未注册）", registerFamily: "注册此family（名称: {value}）",
    },
    "zh-TW": {
        title: "Ayaori Prompt Server", target: "對象", noTarget: "（無對象）", language: "語言",
        close: "關閉", search: "搜尋prompt", folders: "資料夾", prompts: "prompt",
        results: "搜尋結果", empty: "這裡沒有prompt。", noNode: "請選擇Ayaori Prompt Server。",
        load: "載入", reload: "重新載入", save: "儲存", deletePrompt: "刪除prompt",
        clear: "清除", clearNothing: "沒有可清除的內容。",
        clearQuestion: "目前的prompt尚未儲存。\n清除後，編輯的內容將遺失。要繼續嗎？",
        saveTo: "儲存到", newFolder: "新增資料夾", newFolderName: "新資料夾名稱", rootRow: "..", rootNoSave: "沒有資料夾時無法儲存。請選擇或新增資料夾",
        name: "prompt名稱", modelFamily: "Model family", contentRating: "Content rating",
        delimiter: "分隔符號", positive: "Prompt", negative: "Negative Prompt", memo: "Memo",
        thumbnail: "縮圖", dropHere: "將圖片拖放到這裡", deleteThumbnail: "刪除縮圖",
        thumbHeld: "儲存後，此圖片將成為「{name}」的縮圖",
        openFolder: "開啟圖片資料夾", changedElsewhere: "編輯期間已在其他地方被修改。",
        loading: "載入中…", status: "狀態",
        invalid_folder_name: "資料夾名稱無效。", folder_depth_exceeded: "資料夾最多3層。",
        folderCreateFailed: "無法建立資料夾。",
        folderCaseConflict: "「{name}」已存在。不能使用僅大小寫不同的名稱。",
        imageFolderReserved: "image 是存放縮圖的位置，不能用作最上層資料夾。",
        needLoaded: "選擇已載入的prompt後即可操作", loadedBadge: "已載入", hoverError: "無法讀取（{code}）",
        deleteQuestion: "刪除prompt『{path}』？",
        choiceQuestion: "目前的prompt尚未儲存。開啟『{name}』之前要儲存嗎？",
        choiceSave: "儲存", choiceCancel: "取消", choiceDiscard: "不儲存",
        unregistered: "{value}（未註冊）", registerFamily: "註冊此family（名稱: {value}）",
    },
};

const STYLE_ID = "ayaori-server-window-style";
const STYLE = `
.ayaori-sv-search { width: 100%; box-sizing: border-box; margin-bottom: 6px; }
.ayaori-sv-browser { display: flex; gap: 8px; height: 300px; }
.ayaori-sv-tree { width: 34%; overflow: auto; border: 1px solid var(--border-color, #555); border-radius: 4px; padding: 4px; }
.ayaori-sv-tree-row { cursor: pointer; padding: 1px 4px; border-radius: 3px; white-space: nowrap; }
.ayaori-sv-tree-row.ayaori-selected { background: rgba(76,139,245,.3); }
.ayaori-sv-list { flex: 1; overflow: auto; border: 1px solid var(--border-color, #555); border-radius: 4px; padding: 6px; }
.ayaori-sv-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); grid-auto-rows: 1fr; gap: 6px; }
.ayaori-sv-tile { position: relative; cursor: pointer; border: 2px solid transparent; border-radius: 4px; padding: 3px; text-align: center; }
.ayaori-sv-tile.ayaori-selected { background: rgba(76,139,245,.35); outline: 3px solid #4c8bf5; outline-offset: 1px; }
.ayaori-sv-loaded-badge { position: absolute; top: 6px; right: 6px; z-index: 1; padding: 1px 5px; border-radius: 3px;
  background: #33ee66; color: #000; font-size: 10px; font-weight: bold; line-height: 1.4; pointer-events: none; }
.ayaori-sv-tile-thumb { width: 100%; aspect-ratio: 2 / 3; object-fit: cover; object-position: center;
  background: rgba(0,0,0,.3); border-radius: 3px; display: block; }
.ayaori-sv-thumb { width: 96px; height: 96px; object-fit: cover; background: rgba(0,0,0,.3); border-radius: 3px; display: block; margin: 0 auto; }
.ayaori-sv-tile-name { font-size: 11px; overflow-wrap: anywhere; }
.ayaori-sv-tile-folder { font-size: 10px; opacity: .6; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ayaori-sv-hover { position: absolute; z-index: 5; width: 300px; overflow: hidden; padding: 6px 8px;
  display: flex; flex-direction: column;
  background: var(--comfy-menu-bg, #2b2b2b); border: 1px solid var(--border-color, #666); border-radius: 4px;
  box-shadow: 0 4px 12px rgba(0,0,0,.5); font-size: 12px; pointer-events: none; }
.ayaori-sv-hover strong { display: block; margin-bottom: 4px; flex: none; }
.ayaori-sv-hover pre { white-space: pre-wrap; word-break: break-word; margin: 0; font-family: monospace; overflow: hidden; min-height: 0; flex: 1 1 auto; }
.ayaori-sv-hover-more { flex: none; text-align: right; }
.ayaori-sv-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 6px 0; }
.ayaori-sv-row input[type=text] { flex: 1; min-width: 120px; }
.ayaori-sv-field { margin: 6px 0; }
.ayaori-sv-field label { display: block; font-size: 11px; color: #33ee66; font-weight: bold; }
.ayaori-sv-field textarea { width: 100%; box-sizing: border-box; resize: vertical;
  background: var(--comfy-input-bg, #333); color: var(--input-text, #ddd);
  border: 1px solid var(--border-color, #555); border-radius: 4px; font-family: monospace; font-size: 12px; }
.ayaori-sv-thumbbox { display: flex; gap: 8px; align-items: center; }
.ayaori-sv-held { margin-top: 4px; font-size: 12px; }
.ayaori-sv-drop { flex: 1; min-height: 72px; border: 2px dashed rgba(255,255,255,.2); border-radius: 4px;
  display: flex; align-items: center; justify-content: center; font-size: 11px; color: #888; }
.ayaori-sv-drop.ayaori-over { border-color: #4CAF50; }
.ayaori-sv-drop[data-disabled="true"] { opacity: .4; cursor: not-allowed; }
.ayaori-sv-status { font-family: monospace; font-size: 11px; color: #FF9800; margin-top: 6px; white-space: pre-wrap; }
.ayaori-sv-window input[type=text], .ayaori-sv-window select { background: var(--comfy-input-bg, #333);
  color: var(--input-text, #ddd); border: 1px solid var(--border-color, #555); border-radius: 4px; padding: 2px 6px; }
`;

const SYNC_MS = 500;
const HOVER_DELAY_MS = 400;
const WINDOW_TYPE = "AyaoriPromptServer";
const TEXT_FIELDS = [["prompt_text", "positive", 12], ["negative_prompt", "negative", 5], ["memo", "memo", 3]];

let serverWindow = null;
// selected: 選んだタイルの "folder/name"。null は「読込中を選んでいる」（読込中が無ければ選択なし）
const state = {
    folders: [], prompts: {}, listLoaded: false,
    targetId: null, query: "", preview: null,
    expanded: new Set(), thumbCache: new Map(), syncTimer: null, observer: null,
    selected: null, hoverCache: new Map(), hoverTimer: null, hoverEl: null, choosing: false, pendingChoice: null,
    // 浮き枠とタイルのクリックの世代。消す・描き直す・閉じる時に進め、待っていた古い答えを捨てる
    hoverTicket: 0, clickTicket: 0,
    // 窓の世代と、描いた対象のノード（実体）。閉じる時と、描く対象が替わる時（別のノード、対象なし、同じIDの別の実体）に
    // 世代を進める。待っている「クリア」は、世代が替わっていたら何もしない（閉じて同じノードで開き直しても反映しない）
    windowTicket: 0, targetNode: null,
    // 木の一番上（..）を選んでいる。folder layer は空を default と読むので欄へは書かず、ウインドウだけで持つ
    atRoot: false,
    // 一覧と木のスクロール位置。key は見ている中身（keepScroll を見る）
    listScroll: { key: null, top: 0 }, treeScroll: { key: null, top: 0 },
    // 別名保存の前（名前欄が読込中のpromptの名前と違う時）にドロップした画像 { node, file, url }。
    // すぐ送ると読込中のpromptのthumbnailが確認なしで置き換わったので、窓の中に持ち、窓からの保存が
    // 成功した後に保存した名前で送る。読込・再読込・クリア・閉じる・対象の替わりで捨てる
    heldThumb: null, followHeldName: null,
    // 窓からの保存の返事を待っている間。待つ間のドロップは受け付けない（保存の成功で名前欄が保存した名前に
    // 戻るので、待つ間に預けた画像の付く先が先の名前になり、次の保存で先のpromptのthumbnailを置き換えた）。
    // 真偽でなく数で持つ: 保存を続けて押すと返事を待つ保存が重なり、先に返った方が待ちを解くと、
    // もう一方がまだ待っている間にドロップを受け付けてしまうため
    savingCount: 0,
    // 「新しいフォルダ」の返事を待っている間。描き直しで替わったボタンとエラーの欄を、返事の後に戻すため持つ
    creatingFolder: false, newFolderButton: null, folderErrorEl: null,
};

function dropHeldThumbnail() {
    const held = state.heldThumb;
    state.heldThumb = null;
    if (held?.url) {
        try { URL.revokeObjectURL(held.url); } catch (_) { /* 見せるためだけのURL */ }
    }
}

function holdThumbnail(node, file) {
    dropHeldThumbnail();
    let url = "";
    try { url = URL.createObjectURL(file); } catch (_) { url = ""; }
    state.heldThumb = { node, file, url };
}

function heldThumbnailFor(node) {
    return state.heldThumb && state.heldThumb.node === node ? state.heldThumb : null;
}

// 窓からの保存が成功した後に呼ぶ。held は保存を押した時に預けていた画像（heldThumbnailFor で控えたもの）。
// 送る時に預けている画像を使うと、保存の返事を待つ間に別の名前で預けた画像が先の保存の Prompt に付いた。
// 待つ間に預けた次の画像は残す。保存した名前（今の読込中）で送り、一覧の覚えを捨てる。
// 付けられなかった時は false（送るものが無い時は true）
async function attachHeldThumbnail(node, t, held) {
    if (!held || held.node !== node) return true;
    if (state.heldThumb === held) {
        dropHeldThumbnail();
    } else if (held.url) {
        try { URL.revokeObjectURL(held.url); } catch (_) { /* 見せるためだけのURL */ }
    }
    const name = loadedName(node);
    const attached = await actions.uploadThumbnail(node, held.file, deps(t), { afterSave: true });
    state.thumbCache.delete(name);
    return attached;
}

// 描き直しても一覧と木のスクロール位置を保つ。描き直しは入れ物を作り直すので、保たないと先頭へ戻る
// （実機で、下の方のタイルを選ぶと一覧が先頭へ戻り、選んだタイルが見えなくなった）。
// 見ている中身（keyOf の値）が替わった時は先頭から見せる
function keepScroll(box, memo, keyOf) {
    const key = keyOf();
    if (memo.key === key) {
        box.scrollTop = memo.top;
    } else {
        memo.key = key;
        memo.top = 0;
        box.scrollTop = 0;
    }
    box.addEventListener("scroll", () => {
        memo.key = keyOf();
        memo.top = box.scrollTop;
    });
}

// 一覧の中身は、窓の世代（対象のノードと開き直し）・表示するfolder・検索語で決まる
function listScrollKey(node) {
    return `${state.windowTicket}|${loadedFolder(node)}|${state.query}`;
}

function ensureStyle() {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement("style");
    style.id = STYLE_ID;
    style.textContent = STYLE;
    document.head.appendChild(style);
}

function comfyLocale() {
    try {
        return app.extensionManager?.setting?.get?.("Comfy.Locale")
            ?? app.ui?.settings?.getSettingValue?.("Comfy.Locale") ?? null;
    } catch (_) {
        return null;
    }
}

function deps(t) {
    return {
        fetchApi: (url, options) => api.fetchApi(url, options),
        confirm: (message) => window.confirm(message),
        graph: app.graph,
        canvas: app.canvas,
        FormData: window.FormData,
        ...(t ? { deleteQuestion: path => t("deleteQuestion").replace("{path}", path) } : {}),
    };
}

function widget(node, name) {
    return (node.widgets || []).find(w => w.name === name) || null;
}

function value(node, name) {
    const w = widget(node, name);
    return w && w.value !== undefined && w.value !== null ? w.value : "";
}

function loadedFolder(node) {
    return layersToFolderPath(value(node, "folder_layer_1"), value(node, "folder_layer_2"),
                              value(node, "folder_layer_3"));
}

// 読込中の "folder/name"（無ければ null）
function loadedPathOf(node) {
    return loadedRelativePath(node.properties && node.properties.ayaori_loaded_prompt_path);
}

function selectedPathOf(node) {
    return state.selected ?? loadedPathOf(node);
}

function splitPath(path) {
    const cut = path.lastIndexOf("/");
    return { folder: path.slice(0, cut), name: path.slice(cut + 1) };
}

// 読込中のprompt名（thumbnailの操作の対象。読込中が無ければ ""）
function loadedName(node) {
    const path = loadedPathOf(node);
    return path ? splitPath(path).name : "";
}

async function fetchJson(url) {
    try {
        const response = await api.fetchApi(url);
        return await response.json();
    } catch (error) {
        console.warn("[Ayaori] Server window request failed", url, error);
        return null;
    }
}

async function refreshList() {
    const data = await fetchJson("/ayaori/list_prompts");
    if (data && data.status === "success") {
        state.folders = data.folders || [];
        state.prompts = data.prompts || {};
    }
    state.listLoaded = true;
    serverWindow?.redraw();
}

// 「新しいフォルダ」が断られた時の文。名前の誤りは今の名前の文、大文字・小文字だけ違う既存のfolderは
// その名前を入れた文、それ以外（作れない、通信の失敗）は作れなかった文
function folderCreateErrorText(t, data) {
    const kind = data && data.error_kind;
    if (kind === "invalid_folder_layer" || kind === "path_outside_prompts_root") return t("invalid_folder_name");
    if (kind === "folder_name_case_conflict") return t("folderCaseConflict").replace("{name}", () => String(data.existing || ""));
    return t("folderCreateFailed");
}

function expandTo(path) {
    const parts = String(path || "").split("/").filter(Boolean);
    for (let i = 1; i <= parts.length; i++) state.expanded.add(parts.slice(0, i).join("/"));
}

// ── thumbnail（見えている分だけ読み込む） ───────────────────────────────────

// 覚えるのは file 名と版（server が返す file の更新時刻）。無ければ null
async function thumbnailFor(name) {
    if (state.thumbCache.has(name)) return state.thumbCache.get(name);
    const ticket = state.windowTicket;
    const data = await fetchJson(`/ayaori/prompt_thumbnail?prompt_name=${encodeURIComponent(name)}`);
    const filename = data && data.status === "success" ? data.filename || null : null;
    const entry = filename ? { filename, version: data.version } : null;
    // 窓を閉じた後に返った答えは覚えない（閉じる時に覚えを捨てた後で、開き直した窓へ古い版が入るため）
    if (ticket === state.windowTicket) state.thumbCache.set(name, entry);
    return entry;
}

function thumbUrl(filename) {
    return api.apiURL(`/ayaori/view_prompt_thumbnail?filename=${encodeURIComponent(filename)}`);
}

// 一覧のタイルの URL には版を付ける。同じ file 名で置き換えると URL が変わらず、
// ブラウザが同じページの中で読んだ画像を no-cache を見ずに使い回し、登録し直しても古いままだったため
function tileThumbUrl(entry) {
    return `${thumbUrl(entry.filename)}&v=${encodeURIComponent(entry.version)}`;
}

function observeThumbnails(container) {
    state.observer?.disconnect();
    if (typeof IntersectionObserver !== "function") return;
    state.observer = new IntersectionObserver(entries => {
        for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            const image = entry.target;
            state.observer.unobserve(image);
            thumbnailFor(image.dataset.prompt).then(entry => {
                if (entry) image.src = tileThumbUrl(entry);
            });
        }
    }, { root: container, rootMargin: "64px" });
    for (const image of container.querySelectorAll("img[data-prompt]")) state.observer.observe(image);
}

// ── 浮き枠 ──────────────────────────────────────────────────────────────────

function hideHover() {
    state.hoverTicket++;
    if (state.hoverTimer) clearTimeout(state.hoverTimer);
    state.hoverTimer = null;
    state.hoverEl?.remove();
    state.hoverEl = null;
}

// 本文は最初に乗せた時に読み、ウインドウを閉じるまで覚える
async function hoverBody(item) {
    const path = relativePathOf(item.folder, item.name);
    if (state.hoverCache.has(path)) return state.hoverCache.get(path);
    const layers = item.folder.split("/");
    const query = new URLSearchParams({
        folder_layer_1: layers[0] || "default", folder_layer_2: layers[1] || "", folder_layer_3: layers[2] || "",
        prompt_name: item.name,
    }).toString();
    const data = await fetchJson(`/ayaori/load_prompt?${query}`);
    const entry = data && data.status === "success"
        ? { text: data.data?.prompt_text || "" }
        : { error: (data && (data.error_kind || data.error)) || "request_failed" };
    if (!entry.error) state.hoverCache.set(path, entry);
    return entry;
}

function forgetHover(path) {
    if (path) state.hoverCache.delete(path);
}

function showHover(doc, t, host, tile, item) {
    hideHover();
    const ticket = state.hoverTicket;
    state.hoverTimer = setTimeout(async () => {
        state.hoverTimer = null;
        const entry = await hoverBody(item);
        // 本文を待つ間にマウスが離れた・別のタイルへ移った・描き直された
        if (ticket !== state.hoverTicket || tile.isConnected === false) return;
        hideHover();
        const box = el(doc, "div", { className: "ayaori-sv-hover" });
        box.setAttribute("data-ayaori", "server_hover");
        const name = el(doc, "strong", { text: relativePathOf(item.folder, item.name) });
        name.setAttribute("data-ayaori", "server_hover_name");
        const body = el(doc, "pre", { text: entry.error ? t("hoverError").replace("{code}", entry.error) : entry.text });
        body.setAttribute("data-ayaori", "server_hover_body");
        box.appendChild(name);
        box.appendChild(body);
        // スクロールさせない。見た目の上限はウインドウの高さの約6割で、収まらない本文は切って「…」を出す
        const viewport = Number(globalThis.window?.innerHeight ?? globalThis.innerHeight) || 0;
        box.style.maxHeight = `${Math.floor(viewport * 0.6 / ((getScale() / 100) || 1))}px`;
        box.style.overflow = "hidden";
        host.appendChild(box);
        state.hoverEl = box;
        if (Number(body.scrollHeight) > Number(body.clientHeight)) {
            const more = el(doc, "div", { className: "ayaori-sv-hover-more", text: "…" });
            more.setAttribute("data-ayaori", "server_hover_more");
            box.appendChild(more);
        }
        // 位置はタイルの右、はみ出せば左。ウインドウの倍率を掛ける前の値で置く
        try {
            const factor = getScale() / 100 || 1;
            const tileRect = tile.getBoundingClientRect();
            const hostRect = host.getBoundingClientRect();
            const boxRect = box.getBoundingClientRect();
            const position = hoverPosition({
                tile: { left: tileRect.left, top: tileRect.top, width: tileRect.width, height: tileRect.height },
                popup: { width: boxRect.width || 300 * factor, height: boxRect.height || 0 },
                container: { left: hostRect.left, top: hostRect.top, width: hostRect.width, height: hostRect.height },
            });
            box.style.left = `${(position.left - hostRect.left) / factor + (host.scrollLeft || 0)}px`;
            box.style.top = `${(position.top - hostRect.top) / factor + (host.scrollTop || 0)}px`;
        } catch (_) {
            // 位置が測れなくても本文は出す
        }
    }, HOVER_DELAY_MS);
}

// ── 各部の描画 ──────────────────────────────────────────────────────────

// 木で選んだfolderは、対象ノードのfolder layer（保存先、Randomの範囲）へすぐ書き込む。
// 選択（state.selected）は変えない（読み込んだpromptを別のfolderへ移す操作のため）
function renderTree(doc, t, holder, server) {
    const tree = buildFolderTree(state.folders, state.prompts);
    const selectedPath = state.atRoot ? null : loadedFolder(server);
    // 一番上（実在しないfolder）。選ぶと「新しいフォルダ」を第一階層に作れる。ここへは保存できない。
    // folder layer は空を default と読むため、選んだことは欄へ書かない（state.atRoot）
    const rootRow = el(doc, "div", {
        className: `ayaori-sv-tree-row${state.atRoot ? " ayaori-selected" : ""}`,
        text: t("rootRow"),
    });
    rootRow.setAttribute("data-ayaori", "server_tree_root");
    rootRow.addEventListener("click", () => {
        state.atRoot = true;
        state.query = "";
        serverWindow.redraw();
    });
    holder.appendChild(rootRow);
    const walk = (node, depth) => {
        for (const child of node.children) {
            const open = state.expanded.has(child.path);
            const row = el(doc, "div", {
                className: `ayaori-sv-tree-row${child.path === selectedPath ? " ayaori-selected" : ""}`,
            });
            row.setAttribute("data-ayaori", "server_tree_folder");
            // 開閉の印は幅の決まった枠に入れる。▼・▶ と空白は font で幅が違い、
            // 印を名前の前に続けて書くと、印の有無や種類で名前の位置がそろわなかったため
            const marker = el(doc, "span", { text: child.children.length ? (open ? "▼" : "▶") : "" });
            marker.setAttribute("data-ayaori", "server_tree_marker");
            marker.style.display = "inline-block";
            marker.style.width = "1.2em";
            marker.style.textAlign = "center";
            const label = el(doc, "span", { text: `${child.name} (${child.prompts.length})` });
            label.setAttribute("data-ayaori", "server_tree_name");
            row.appendChild(marker);
            row.appendChild(label);
            // 一段ごとの字下げは、段の違いが一目で分かる幅にする（14px では読み取りにくかった）
            row.style.paddingLeft = `${4 + depth * 20}px`;
            row.addEventListener("click", () => {
                if (child.children.length) {
                    if (open && child.path === selectedPath) state.expanded.delete(child.path);
                    else state.expanded.add(child.path);
                }
                state.atRoot = false;
                actions.selectFolder(server, child.path, deps());
                state.query = "";
                serverWindow.redraw();
            });
            holder.appendChild(row);
            if (open) walk(child, depth + 1);
        }
    };
    walk(tree, 0);
}

// 処理中のタイルのクリックを終わらせる。世代を進めて古い判定の答えを捨て、出している3択はキャンセルにする
function endClick() {
    const pending = state.pendingChoice;
    state.pendingChoice = null;
    state.clickTicket++;
    state.choosing = false;
    pending?.cancel?.();
}

// タイルを押した時。書きかけが無ければ選択だけ、あれば3択の確認
async function clickTile(doc, t, host, node, item) {
    if (state.choosing) return;
    const path = relativePathOf(item.folder, item.name);
    if (path === selectedPathOf(node)) return;
    // 書きかけの判定を待つ間から処理中とする（待つ間の連続クリックで判定も確認も二重になった）。
    // 描き直し・閉じる・対象の変更で世代が進んだら、古い判定の答えは捨てる
    state.choosing = true;
    const ticket = state.clickTicket;
    let dirty;
    try {
        dirty = await hasUnsavedEdits(node, deps(t));
    } catch (error) {
        if (ticket === state.clickTicket) state.choosing = false;
        throw error;
    }
    if (ticket !== state.clickTicket) return;
    if (!dirty) {
        state.choosing = false;
        state.selected = path === loadedPathOf(node) ? null : path;
        serverWindow.redraw();
        return;
    }
    let choice;
    try {
        // 描き直しと閉じる時に、キャンセルとして終わらせるため覚えておく（答え待ちで固まらないように）
        state.pendingChoice = askChoice(doc, host, {
            marker: "server_choice",
            question: t("choiceQuestion").replace("{name}", path),
            defaultKey: "cancel",
            choices: [{ key: "save", label: t("choiceSave") }, { key: "cancel", label: t("choiceCancel") },
                      { key: "discard", label: t("choiceDiscard"), apart: true }],
        });
        choice = await state.pendingChoice;
    } finally {
        if (ticket === state.clickTicket) {
            state.choosing = false;
            state.pendingChoice = null;
        }
    }
    if (ticket !== state.clickTicket || choice === "cancel") return;
    if (choice === "save") {
        const held = heldThumbnailFor(node);
        let saved;
        state.savingCount += 1;
        try {
            saved = await actions.savePrompt(node, { folderPath: loadedFolder(node),
                name: String(value(node, "prompt_name")).trim(), confirmed: true }, deps(t));
        } finally {
            state.savingCount -= 1;
        }
        forgetHover(loadedPathOf(node));
        if (!saved) {
            serverWindow.redraw();
            return;
        }
        // 次の読込で預けた画像を捨てる前に、保存した名前へ送り終える。付けられなかった時は読み込まずに止める
        // （読み込むと status が「Loaded: …」に替わり、画像を付けられなかったことが見えなくなった。
        // 保存が失敗した時と同じ。本文は保存済みなので、もう一度タイルを押せば確認なしで読み込める）
        if (!await attachHeldThumbnail(node, t, held)) {
            await refreshList();
            return;
        }
    }
    await loadSelected(node, path, t, { skipCheck: true });
}

// 「クリア」を押せるか: 読込中があるか、本文3欄・prompt名のどれかに文字がある
function canClear(node) {
    return Boolean(loadedPathOf(node))
        || ["prompt_text", "negative_prompt", "memo", "prompt_name"].some(name => String(value(node, name)) !== "");
}

// 読込中のpromptを外して欄を空にする（ファイルは変えない）。本文が保存されていなければ窓の中で確認する（既定はキャンセル）。
// 読込・Random_Promptと世代を共有し、先に始まった読込の応答を古くする。判定と確認を待つ間に、窓が閉じられた・
// 対象が替わった、欄・prompt名・読込中・thumbnail・選択・Random_Prompt・世代のどれかが変わったら何もしない
async function clearLoaded(doc, t, host, node) {
    // 確認を伴う操作（タイルの選択とクリア）は、判定から確認の答えまで同時に1件だけ。タイルの判定・確認の途中なら何もしない
    if (state.choosing) return;
    state.choosing = true;
    const ticket = state.clickTicket;
    const windowTicket = state.windowTicket;
    try {
        beginOperation(node);
        const stillSame = captureState(node, [...FIELDS.clear, "prompt_name", "sample_image"]);
        const loadedAtStart = loadedPathOf(node);
        const selectedAtStart = state.selected;
        // 描き直し・閉じる（clickTicket）、対象の替わり（windowTicket、targetNode）の後は古い操作として捨てる。
        // 窓が対象の消滅や同じIDでの入替えに気づくのは次の見回り（1秒おき）なので、今のグラフでも同じ実体かを確かめる
        const valid = () => ticket === state.clickTicket && windowTicket === state.windowTicket
            && state.targetNode === node && app.graph?.getNodeById?.(node.id) === node && stillSame()
            && loadedPathOf(node) === loadedAtStart && state.selected === selectedAtStart;
        const confirmNeeded = await clearNeedsConfirm(node, deps(t));
        if (!valid()) return;
        if (confirmNeeded) {
            // 描き直しと閉じる時に、キャンセルとして終わらせるため覚えておく（タイルの3択と同じ）
            const asking = askChoice(doc, host, {
                marker: "server_clear_confirm",
                question: t("clearQuestion"),
                defaultKey: "cancel",
                choices: [{ key: "clear", label: t("clear") }, { key: "cancel", label: t("choiceCancel") }],
            });
            state.pendingChoice = asking;
            let choice;
            try {
                choice = await asking;
            } finally {
                if (state.pendingChoice === asking) state.pendingChoice = null;
            }
            if (choice !== "clear" || !valid()) return;
        }
        actions.clearPrompt(node, deps(t));
        dropHeldThumbnail();
        state.selected = null;
        forgetHover(loadedAtStart);
        serverWindow.redraw();
    } finally {
        // 描き直し・閉じる時は endClick が処理中を解いている
        if (ticket === state.clickTicket) state.choosing = false;
    }
}

// 選んだpromptを読み込む。読込の後は選択＝読込中
async function loadSelected(node, path, t, { skipCheck = false } = {}) {
    const { folder, name } = splitPath(path);
    const loaded = await actions.loadPrompt(node, { folderPath: folder, name, skipCheck }, deps(t));
    if (loaded) {
        dropHeldThumbnail();
        state.selected = null;
        state.atRoot = false;   // 読み込んだpromptのfolderが保存先になる
        forgetHover(path);
        expandTo(folder);
    }
    await refreshList();
    return loaded;
}

function renderTiles(doc, t, holder, node, host) {
    const folder = loadedFolder(node);
    const items = state.query
        ? searchPrompts(state.prompts, state.query)
        : (state.prompts[folder] || []).map(name => ({ folder, name }));
    if (!items.length) {
        holder.appendChild(el(doc, "div", { text: state.listLoaded ? t("empty") : t("loading") }));
        return;
    }
    // 「読込中」の印はloaded pathで判定する（folder layerとprompt名は保存先を表すため）
    const loadedPath = loadedPathOf(node);
    const selectedPath = selectedPathOf(node);
    // 名前は全文を折り返す。高さの決まらない入れ物にgridを持たせ、全行を一番高いタイルにそろえる
    // （scrollの入れ物自体に grid-auto-rows を当てると、タイルの少ない時にタイルが入れ物の高さまで伸びる）
    const grid = el(doc, "div", { className: "ayaori-sv-grid" });
    holder.appendChild(grid);
    for (const item of items) {
        const path = relativePathOf(item.folder, item.name);
        const image = el(doc, "img", { className: "ayaori-sv-tile-thumb" });
        image.dataset.prompt = item.name;
        image.alt = "";
        const tile = el(doc, "div", {
            className: `ayaori-sv-tile${path === selectedPath ? " ayaori-selected" : ""}${path === loadedPath ? " ayaori-loaded" : ""}`,
            children: [image, el(doc, "div", { className: "ayaori-sv-tile-name", text: item.name }),
                       state.query ? el(doc, "div", { className: "ayaori-sv-tile-folder", text: item.folder }) : null],
        });
        tile.setAttribute("data-ayaori", "server_tile");
        tile.setAttribute("data-prompt-path", path);
        // 読込中は右上の文字で示す（選択の輪と重なっても見えるように。実機で決めた）
        if (path === loadedPath) {
            const badge = el(doc, "span", { className: "ayaori-sv-loaded-badge", text: t("loadedBadge") });
            badge.setAttribute("data-ayaori", "server_loaded_badge");
            tile.appendChild(badge);
        }
        // クリックは選択だけ。ダブルクリックは何もしない
        tile.addEventListener("click", () => { clickTile(doc, t, host, node, item); });
        tile.addEventListener("mouseenter", () => showHover(doc, t, host, tile, item));
        tile.addEventListener("mouseleave", hideHover);
        grid.appendChild(tile);
    }
    observeThumbnails(holder);
}

// 入力欄の高さ。測る前に "auto" へ戻す（実ブラウザの scrollHeight は今の高さより小さくならない）
function fitTextArea(area, name) {
    // DOMに無い欄は測れない（scrollHeight が0）。置かれた後の同期で測る
    area.ayaoriFitPending = area.isConnected === false;
    if (area.ayaoriFitPending) return;
    const manual = getTextHeight(WINDOW_TYPE, name);
    area.style.height = "auto";
    const content = Number(area.scrollHeight) || 0;
    const viewport = Number(globalThis.window?.innerHeight ?? globalThis.innerHeight) || 0;
    const { height, scroll } = textAreaHeight({ contentHeight: content, manualHeight: manual,
                                                viewportHeight: viewport, scale: getScale() });
    if (height !== null) {
        area.style.height = `${height}px`;
        area.ayaoriSetHeight = `${height}px`;
    } else {
        area.ayaoriSetHeight = area.style.height;
    }
    area.style.overflowY = scroll ? "auto" : "";
}

// 編集欄とwidgetの同期
function bindTextField(doc, node, name, label, rows, syncs) {
    const area = el(doc, "textarea");
    area.rows = rows;
    area.setAttribute("data-ayaori", `server_field_${name}`);
    area.value = value(node, name);
    const notice = el(doc, "div", { className: "ayaori-window-notice", text: "" });
    let lastWritten = area.value;
    area.addEventListener("input", () => {
        lastWritten = area.value;
        notice.textContent = "";
        writeWidget(node, name, area.value, app.graph, app.canvas);
        fitTextArea(area, name);
    });
    // 手で引き伸ばした高さは、ウインドウの種類と欄ごとにブラウザへ保存する
    const rememberManual = () => {
        const px = parseFloat(area.style.height);
        if (area.style.height && area.style.height !== area.ayaoriSetHeight && Number.isFinite(px) && px > 0) {
            setTextHeight(WINDOW_TYPE, name, px);
            area.ayaoriSetHeight = area.style.height;
        }
    };
    area.addEventListener("pointerup", rememberManual);
    area.addEventListener("mouseup", rememberManual);
    // 引き伸ばしてウインドウがスクロールするほど伸ばすと、マウスを離す所が欄の外になる。押した後は画面のどこで
    // 離しても覚える（実機で、離す所が欄の外だと保存されなかった）
    area.addEventListener("pointerdown", () => {
        const view = globalThis.window;
        view?.addEventListener?.("pointerup", rememberManual, { once: true });
        view?.addEventListener?.("mouseup", rememberManual, { once: true });
    });
    area.addEventListener("blur", () => {
        // 編集を終えた時点のwidgetの値へ揃える
        const current = value(node, name);
        if (current !== area.value) area.value = current;
        lastWritten = current;
        notice.textContent = "";
    });
    syncs.push((t) => {
        const current = value(node, name);
        if (current === lastWritten) {
            if (area.ayaoriFitPending && area.isConnected) fitTextArea(area, name);   // DOMに置く前で測れなかった分
            return;
        }
        if (doc.activeElement === area) {
            notice.textContent = t("changedElsewhere");   // 編集中の欄は上書きしない
        } else {
            area.value = current;
            lastWritten = current;
            notice.textContent = "";   // 表示を最新の値へ揃えたので、通知は不要
            fitTextArea(area, name);
        }
    });
    const field = el(doc, "div", { className: "ayaori-sv-field",
                                   children: [el(doc, "label", { text: label }), area, notice] });
    // 高さはDOMに置いてから測る（置く前の scrollHeight は0）。呼ぶ側が置いた後に呼ぶ
    field.ayaoriFit = () => fitTextArea(area, name);
    return field;
}

function comboOptions(node, name) {
    const w = widget(node, name);
    const values = w && w.options && Array.isArray(w.options.values) ? w.options.values : [];
    return values.length ? values : [value(node, name)];
}

// 押せない操作。disabled の時は押されても何もしない
function guarded(button, enabled, t, handler) {
    button.disabled = !enabled;
    if (!enabled) button.title = t("needLoaded");
    button.addEventListener("click", (event) => {
        if (button.disabled) return;
        handler(event);
    });
    return button;
}

function renderEditor(doc, t, holder, node, syncs) {
    // 保存先とprompt名は対象ノードのwidgetそのもの（ウインドウには別の状態を持たない）
    const target = loadedFolder(node);
    const nameInput = el(doc, "input");
    nameInput.type = "text";
    nameInput.value = value(node, "prompt_name");
    nameInput.placeholder = t("name");
    nameInput.addEventListener("input", () => {
        actions.setPromptName(node, nameInput.value, deps());
        state.followHeldName?.();   // 預けた画像の付く先の名前を、打つたびに追従させる
    });
    syncs.push(() => {
        if (doc.activeElement !== nameInput && nameInput.value !== value(node, "prompt_name")) {
            nameInput.value = value(node, "prompt_name");
        }
    });
    const folderError = el(doc, "span", { className: "ayaori-window-error", text: "" });
    const newFolder = el(doc, "button", { text: t("newFolder") });
    // 押した時にディスクへ作る（画面の中だけに足すと、何も保存しないままF5すると消えるため）。
    // 木は作れた後に読み直した一覧から作る。断られた時は木にも保存先にも足さない
    // 返事を待つ間は押せない。window.prompt が止めるのは名前の入力中だけで、続けて作ると遅れた返事が
    // 後に作ったfolderの選択を巻き戻すため、作る処理は一度に1つだけにする
    newFolder.disabled = state.creatingFolder;
    state.newFolderButton = newFolder;
    state.folderErrorEl = folderError;
    newFolder.addEventListener("click", async () => {
        if (state.creatingFolder) return;
        const name = window.prompt(t("newFolderName"), "");
        if (name === null) return;
        const result = childFolderPath(state.atRoot ? "" : target, name);
        if (result.error) {
            folderError.textContent = t(result.error);   // rootへ作り直さない
            return;
        }
        // 待つ間に使う人が別のfolderを選ぶ・.. を押す・対象を替えたら、返事が成功でも保存先を書き換えない
        const sentFrom = { atRoot: state.atRoot, folder: loadedFolder(node), targetId: state.targetId };
        state.creatingFolder = true;
        newFolder.disabled = true;
        let data = null;
        try {
            data = await actions.createFolder(result.path, deps());
        } finally {
            state.creatingFolder = false;
            // 待つ間に描き直されていれば、ボタンとエラーの欄は新しい物に替わっている
            if (state.newFolderButton) state.newFolderButton.disabled = false;
        }
        if (!data || data.status !== "success") {
            if (state.folderErrorEl) state.folderErrorEl.textContent = folderCreateErrorText(t, data);
            return;
        }
        const unchanged = state.atRoot === sentFrom.atRoot && loadedFolder(node) === sentFrom.folder
            && state.targetId === sentFrom.targetId;
        if (unchanged) {
            state.atRoot = false;
            actions.selectFolder(node, result.path, deps());
            expandTo(result.path);
        }
        await refreshList();
    });
    holder.appendChild(el(doc, "div", { className: "ayaori-sv-row", children: [
        el(doc, "span", { text: `${t("saveTo")}: ${state.atRoot ? "../" : `${target}/`}` }), newFolder, folderError]}));

    // ayaori_profile_config の接続中は Config の family が使われるため、選択欄を無効にして
    // その family を表示する（widget へは書かない）。接続の変化は表示の同期で追従し、切断後は
    // widget の family へ戻す（選択欄の変更は即座に widget へ書くので、未接続時も同じ値になる）
    // 選択肢は family の登録の今の名前。当否（別名、表記の揺れ）は backend に聞く
    const shownFamily = () => String((configConnected(node) && effectiveModelFamily(node)) || value(node, "model_family"));
    const family = el(doc, "select");
    family.setAttribute("data-ayaori", "server_model_family");
    let askedFor = null;
    const fill = (families, matched) => {
        const choice = familyChoice(families, shownFamily(), { unregistered: t("unregistered"), matched });
        clear(family);
        for (const o of choice.options) family.appendChild(option(doc, o.value, o.label, o.value === choice.selected));
        family.value = choice.selected;
    };
    // 答えは開いている間 state.familyAnswer に持ち、描き直し（タイルのクリック等）では聞き直さない。一覧は保存済みの
    // promptを数えるため全promptを読む。聞き直すのは値が変わった時と、登録が変わった時だけ
    // 問い合わせごとの番号（state.familyTicket）。後から出した問い合わせ、選び直し、値の変化が
    // あれば古い答えは捨てる
    const refill = () => {
        const asked = shownFamily();
        askedFor = asked;
        const mine = state.familyTicket = (state.familyTicket || 0) + 1;
        const current = () => mine === state.familyTicket && asked === shownFamily();
        return loadFamilies([asked]).then(({ families, matches }) => {
            if (!current()) return;
            state.families = families;
            state.familyAnswer = { asked, families, matched: matches[asked] };
            if (family.isConnected !== false) fill(families, matches[asked]);
        }).catch(error => {
            console.warn("[Ayaori] family list failed", error);
            if (!current()) return;
            // 読めなかった時も、描き直しのたびに聞き直さない（手持ちの一覧で同じ名前だけを当たりとする）
            state.familyAnswer = { asked, families: state.families || [], matched: undefined };
        });
    };
    const known = state.familyAnswer;
    if (known && known.asked === shownFamily()) {
        askedFor = known.asked;
        fill(known.families, known.matched);
    } else {
        fill(state.families || [], undefined);
        refill();
    }
    state.refillFamily = refill;
    family.disabled = configConnected(node);
    syncs.push(() => {
        family.disabled = configConnected(node);
        if (doc.activeElement !== family && askedFor !== shownFamily()) {
            // 答えが来るまでは手持ちの一覧で、同じ名前だけを当たりとして描く（接続の変化にすぐ追従する）
            fill(state.families || [], undefined);
            refill();
        }
    });
    const rating = el(doc, "select");
    for (const v of comboOptions(node, "content_rating")) rating.appendChild(option(doc, v, v, v === value(node, "content_rating")));
    // delimiterは隠しwidgetに持つだけで表示しない。promptの区切りは profile の値で、
    // family を変えても問い合わせず、書かない
    family.addEventListener("change", () => {
        writeWidget(node, "model_family", family.value, app.graph, app.canvas);
        askedFor = family.value;
        state.familyTicket = (state.familyTicket || 0) + 1;
        // 選んだのは一覧の今の名前（または未登録の値そのもの）なので、答えは聞かずに分かる
        const families = state.families || [];
        state.familyAnswer = { asked: family.value, families,
                               matched: families.some(f => f.name === family.value) ? family.value : null };
    });
    rating.addEventListener("change", () => writeWidget(node, "content_rating", rating.value, app.graph, app.canvas));
    holder.appendChild(el(doc, "div", { className: "ayaori-sv-row", children: [
        el(doc, "span", { text: t("name") }), nameInput,
        el(doc, "span", { text: t("modelFamily") }), family,
        el(doc, "span", { text: t("contentRating") }), rating]}));
    renderRefusedFamily(doc, t, holder, node);

    for (const [name, key, rows] of TEXT_FIELDS) {
        const field = bindTextField(doc, node, name, t(key), rows, syncs);
        holder.appendChild(field);
        field.ayaoriFit();
    }

    const ops = operationState({ selectedPath: state.selected, loadedPath: loadedPathOf(node) });
    const mark = (button, name) => { button.setAttribute("data-ayaori", name); return button; };
    renderThumbnailField(doc, t, holder, node, ops, mark, syncs);

    const status = el(doc, "div", { className: "ayaori-sv-status", text: value(node, "display_status") });
    syncs.push(() => { status.textContent = value(node, "display_status"); });
    holder.appendChild(status);
}

// 読込が未登録の family で拒否された時、その family を登録して読み直すボタン
function renderRefusedFamily(doc, t, holder, node) {
    const refused = node.ayaoriRefusedFamily;
    if (!refused || !refused.value) return;
    const button = el(doc, "button", { text: t("registerFamily").replace("{value}", refused.value) });
    button.setAttribute("data-ayaori", "server_register_family");
    button.addEventListener("click", async () => {
        let data = null;
        try {
            const response = await api.fetchApi("/ayaori/model_families/register", {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ name: refused.value, structure: null }) });
            data = await response.json();
        } catch (error) {
            console.warn("[Ayaori] family registration failed", error);
        }
        if (!data || data.status !== "success") {
            writeWidget(node, "display_status", String(data?.message || data?.error_kind || "Error"),
                        app.graph, app.canvas);
            serverWindow.redraw();
            return;
        }
        node.ayaoriRefusedFamily = null;
        familiesChanged(data.families || []);
        await loadSelected(node, relativePathOf(refused.folderPath, refused.name), t, { skipCheck: true });
    });
    holder.appendChild(el(doc, "div", { className: "ayaori-sv-row", children: [button] }));
}

// 開いている間に登録が変わったら、family の選択欄を読み直す
onFamiliesChanged(() => {
    state.familyAnswer = null;
    state.refillFamily?.();
});

// 「読込」「保存」「再読込」「クリア」「promptを削除」の段。folderの木とprompt一覧のすぐ下に置く（下にあると気づけなかった）
function renderOperations(doc, t, holder, node, host, syncs) {
    const ops = operationState({ selectedPath: state.selected, loadedPath: loadedPathOf(node) });
    const mark = (button, name) => { button.setAttribute("data-ayaori", name); return button; };
    const load = guarded(mark(el(doc, "button", { text: t("load") }), "server_load"), ops.load, t, async () => {
        const path = selectedPathOf(node);
        if (path) await loadSelected(node, path, t);
    });
    const atRoot = state.atRoot;   // 一番上には保存できない
    const save = guarded(mark(el(doc, "button", { text: t("save") }), "server_save"), ops.save && !atRoot, t, async () => {
        const held = heldThumbnailFor(node);
        let saved;
        state.savingCount += 1;
        try {
            saved = await actions.savePrompt(node,
                { folderPath: loadedFolder(node), name: String(value(node, "prompt_name")).trim() }, deps(t));
        } finally {
            state.savingCount -= 1;
        }
        if (saved) {
            state.selected = null;
            forgetHover(loadedPathOf(node));
            await attachHeldThumbnail(node, t, held);
            state.thumbCache.delete(value(node, "prompt_name"));
        }
        await refreshList();
    });
    const reload = guarded(mark(el(doc, "button", { text: t("reload") }), "server_reload"), ops.reload, t, async () => {
        const path = loadedPathOf(node);
        if (path) await loadSelected(node, path, t);
    });
    // 削除は選択しているタイル（選択が無ければ読込中）を消す。保存先とprompt名の欄は使わない
    const remove = guarded(mark(el(doc, "button", { text: t("deletePrompt") }), "server_delete"), ops.delete, t, async () => {
        const path = selectedPathOf(node);
        if (!path) return;
        const { folder, name } = splitPath(path);
        const deleted = await actions.deletePrompt(node, { folderPath: folder, name }, deps(t));
        if (deleted) {
            state.selected = null;
            forgetHover(path);
            state.thumbCache.delete(name);
        }
        await refreshList();
    });
    if (ops.save && atRoot) save.title = t("rootNoSave");
    // クリアは読込・保存・再読込の並び、削除は右端へ離す（誤って削除を押さないように）
    const clearButton = mark(el(doc, "button", { text: t("clear") }), "server_clear");
    const followClear = () => {
        clearButton.disabled = !canClear(node);
        clearButton.title = clearButton.disabled ? t("clearNothing") : "";
    };
    followClear();
    clearButton.addEventListener("click", () => {
        if (clearButton.disabled) return;
        clearLoaded(doc, t, host, node);
    });
    // 窓を開いたまま欄が変わった時（窓・ノードのどちらの入力でも）に、押せるかを追従させる
    syncs.push(followClear);
    remove.style.marginLeft = "auto";
    const row = el(doc, "div", { className: "ayaori-sv-row", children: [load, save, reload, clearButton, remove] });
    row.setAttribute("data-ayaori", "server_operations");
    holder.appendChild(row);
}

// thumbnailの追加（drop）と削除。ノード上は表示だけ
function renderThumbnailField(doc, t, holder, node, ops, mark, syncs) {
    const drop = el(doc, "div", { className: "ayaori-sv-drop", text: t("dropHere") });
    drop.setAttribute("data-ayaori", "server_thumb_drop");
    if (!ops.thumbnail) {
        drop.setAttribute("data-disabled", "true");
        drop.title = t("needLoaded");
    }
    drop.addEventListener("dragover", e => {
        e.preventDefault();
        if (ops.thumbnail) drop.classList.add("ayaori-over");
    });
    drop.addEventListener("dragleave", () => drop.classList.remove("ayaori-over"));
    drop.addEventListener("drop", async e => {
        e.preventDefault();
        drop.classList.remove("ayaori-over");
        if (!ops.thumbnail || state.savingCount > 0) return;
        const file = e.dataTransfer?.files?.[0];
        if (!file) return;
        // 名前欄が読込中と違う時（別名保存の前）は送らずに預け、保存の後に保存した名前で送る。
        // すぐ送ると読込中のpromptのthumbnailが確認なしで置き換わっていた
        const name = loadedName(node);
        if (String(value(node, "prompt_name")).trim() !== name) {
            // 付く先はプレビューの下に名前で出す。status 欄には出さない（同じ内容が2つ並んだため）
            holdThumbnail(node, file);
            serverWindow.redraw();
            return;
        }
        // 覚えた画像は、操作した読込中のpromptの分を捨てる
        dropHeldThumbnail();
        await actions.uploadThumbnail(node, file, deps(t));
        state.thumbCache.delete(name);
        serverWindow.redraw();
    });
    const held = heldThumbnailFor(node);
    const current = value(node, "sample_image");
    const preview = el(doc, "img", { className: "ayaori-sv-thumb" });
    if (held) {
        if (held.url) preview.src = held.url;
    } else if (current) {
        preview.src = `${thumbUrl(current)}&t=${Date.now()}`;
    }
    // 預けた画像が保存した時に付く先。名前欄の今の名前で、名前欄が変わるたびに追従する
    let target = null;
    state.followHeldName = null;
    if (held) {
        target = el(doc, "div", { className: "ayaori-sv-held" });
        target.setAttribute("data-ayaori", "server_thumb_target");
        const follow = () => {
            // 名前は関数で渡す（文字列で渡すと、名前の中の "$&" 等を置換の記号として読む）
            const name = String(value(node, "prompt_name")).trim();
            target.textContent = t("thumbHeld").replace("{name}", () => name);
        };
        follow();
        state.followHeldName = follow;
        syncs.push(follow);
    }
    const delThumb = guarded(mark(el(doc, "button", { text: t("deleteThumbnail") }), "server_thumb_delete"),
                             ops.thumbnail, t, async () => {
        // 預けた画像がある時は、その取消しだけ（まだ何も送っていないので、確認も通信もしない）
        if (heldThumbnailFor(node)) {
            dropHeldThumbnail();
            serverWindow.redraw();
            return;
        }
        const name = loadedName(node);
        await actions.deleteThumbnail(node, deps(t));
        state.thumbCache.delete(name);
        serverWindow.redraw();
    });
    const openFolder = el(doc, "button", { text: t("openFolder") });
    openFolder.addEventListener("click", () => actions.openImageFolder(node, deps()));
    holder.appendChild(el(doc, "div", { className: "ayaori-sv-field", children: [
        el(doc, "label", { text: t("thumbnail") }),
        el(doc, "div", { className: "ayaori-sv-thumbbox", children: [preview, drop,
            el(doc, "div", { children: [delThumb, el(doc, "br"), openFolder] })] }),
        ...(target ? [target] : [])]}));
}

function render(body, { doc, t, target }) {
    if (state.syncTimer) clearInterval(state.syncTimer);
    state.syncTimer = null;
    hideHover();
    // 書きかけの3択を出したまま描き直す時は、キャンセルとして終わらせる（実機で、確認が消えても
    // 答え待ちが残り、タイルのクリックが効かなくなった）。書きかけの判定を待っているクリックも捨てる
    endClick();
    // 描く対象（実体）が替わったら窓の世代を進める（対象なしを選んだ時も）
    if (state.targetNode !== target) {
        state.targetNode = target || null;
        state.windowTicket++;
        dropHeldThumbnail();   // 預けた画像は、ドロップした対象のノードの窓の中だけのもの
    }
    if (!target) {
        body.appendChild(el(doc, "p", { text: t("noNode") }));
        return;
    }
    body.classList.add("ayaori-sv-window");
    if (body.style) body.style.position = "relative";
    // 対象のノードが変わったら、選択と検索を作り直し、そのノードの保存先folderを開く。
    // 保存先はノードのwidgetにあるので、別のServerの選択を引き継ぐことはない
    const next = stateForTarget(state, target.id);
    if (next !== state) {
        Object.assign(state, next);
        state.selected = null;
        state.atRoot = false;
        expandTo(loadedFolder(target));
    }

    const search = el(doc, "input", { className: "ayaori-sv-search" });
    search.type = "text";
    search.placeholder = t("search");
    search.value = state.query;
    search.addEventListener("input", () => {
        state.query = search.value;
        hideHover();
        clear(list);
        renderTiles(doc, t, list, target, body);
        // 検索語が替われば別の一覧なので先頭から
        list.scrollTop = 0;
        state.listScroll.key = listScrollKey(target);
        state.listScroll.top = 0;
    });
    body.appendChild(search);

    const tree = el(doc, "div", { className: "ayaori-sv-tree" });
    const list = el(doc, "div", { className: "ayaori-sv-list" });
    list.setAttribute("data-ayaori", "server_list");
    // 一覧の空いた所のクリックで、選択を読込中へ戻す（読込中が無ければ選択なし）。
    // タイルの無い所はgridの入れ物の上でもある
    list.addEventListener("click", (event) => {
        if ((event.target !== list && !event.target?.classList?.contains("ayaori-sv-grid")) || state.choosing) return;
        if (state.selected === null) return;
        state.selected = null;
        serverWindow.redraw();
    });
    renderTree(doc, t, tree, target);
    renderTiles(doc, t, list, target, body);
    body.appendChild(el(doc, "div", { className: "ayaori-sv-browser", children: [tree, list] }));
    // 位置はDOMに置いた後に戻す（置く前は高さが無く、scrollTop が0に切り詰められる）
    keepScroll(list, state.listScroll, () => listScrollKey(target));
    keepScroll(tree, state.treeScroll, () => String(state.windowTicket));
    const syncs = [];
    renderOperations(doc, t, body, target, body, syncs);
    renderEditor(doc, t, body, target, syncs);
    state.syncTimer = setInterval(() => {
        if (!body.isConnected) {
            clearInterval(state.syncTimer);
            state.syncTimer = null;
            return;
        }
        for (const sync of syncs) sync(t);
    }, SYNC_MS);
}

function releaseServerWindow() {
    state.windowTicket++;
    state.targetNode = null;
    if (state.syncTimer) clearInterval(state.syncTimer);
    state.syncTimer = null;
    state.observer?.disconnect();
    state.observer = null;
    state.preview = null;
    dropHeldThumbnail();
    state.followHeldName = null;
    // 閉じた窓のボタンとエラーの欄は持たない（待っている返事は、開き直した窓の物を戻す）
    state.newFolderButton = null;
    state.folderErrorEl = null;
    hideHover();
    state.hoverCache.clear();
    // 別のタブで置き換えたサムネイルを、開き直した窓が古い版の URL のまま出さないよう、版を問い合わせ直す
    state.thumbCache.clear();
    state.selected = null;
    // family の選択欄の読み直しは node と欄を抱えるので、閉じたら持たない
    state.refillFamily = null;
    state.familyAnswer = null;
    endClick();
}

export function openServerWindow(node) {
    ensureStyle();
    if (!serverWindow) {
        serverWindow = createWindow({
            nodeType: "AyaoriPromptServer",
            displayName: "Ayaori Prompt Server",
            dictionary: DICTIONARY,
            titleKey: "title",
            width: 820,
            getGraph: () => app.graph,
            getCanvas: () => app.canvas,
            getComfyLocale: comfyLocale,
            render,
            // A closed window stops its sync
            // and the thumbnail observer, and keeps no preview.
            onClose: releaseServerWindow,
            // 見出しの下の段のHelp。ウインドウを閉じずに、その横に開く（構文はpromptを書いている最中に見たいため）
            onHelp: (node, rect) => openServerHelp(node, { besideRect: rect }),
        });
    }
    // 開いたノードの読込中のfolderを最初から開く（render が対象の変化として作り直す）
    state.targetId = null;
    serverWindow.open(node);
    refreshList();
}
