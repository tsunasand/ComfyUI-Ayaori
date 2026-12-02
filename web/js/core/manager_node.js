// Ayaori Control Centerのノード（コードの中の短い呼び名は Manager）。
//
// ウインドウは廃止し、ノード上に並べる。
// 上から input_prompt_type、quality_tag_position、LoRA trigger wordの要約の行、trigger wordのボタンの欄、
// profile情報、status欄。display_info と display_lora_words は隠し、値と保存はwidgetに残す。
// trigger wordのボタンの欄と profile情報の間に接続図の欄（pipe_map.js）を置き、接続の誤りを status欄の
// 入力元の行の後に出す。
//
// スイッチは promptの入力元（prompt_source.js）で決める。入力元の行は status欄の最後の行に、
// display_status の値とは別に持つ。
//
// 上流のtrigger wordの取込み: Manager全体で1つの周期確認を持ち、上流の文字列が
// 前回から変わった時だけ取り込む。他のノードのwidgetのcallback等は書き換えない。graphは
// 公開API（graph.nodes、getNodeById、node.getInputNode、getInputLink）だけを使う。
//
// ComfyUIのappをimportしない。必要なものは installManagerNode の deps で受け取る
// （Nodeのtestから偽のノードへ当てるため）。canvas表示とVue表示のどちらでも動く。

import { findWidget, writeWidget } from "../ui/window/widget_bridge.js";
import { DISPLAY_COLORS, bindStatusWidget } from "../shared/node_status.js";
import {
    addGapBefore, applySectionLabel, excludeFromVueSpare, firstVisibleWidget, hideWidget, makeFlexible,
    SECTION_LABEL_HEIGHT, vueNodesEnabled,
} from "../shared/node_layout.js";
import { resolveLanguage, translate, LANGUAGE_SETTING_ID } from "../ui/window/i18n.js";
import { managerPromptState } from "./prompt_source.js";
import { buildPipeMap, pipeMapStatusLines, renderPipeMap, mapHeight, MAP_MIN_ROWS } from "./pipe_map.js";
import {
    parseWordStates, serializeWordStates, mergeUpstream, mergeUpstreamKeepingOthers, toggleWord,
    readSourceText, summarize,
} from "./manager_lora_words.js";

// quality_tag_position はノード上に出す。ウインドウは廃止
export const HIDDEN_WIDGETS = Object.freeze([
    "display_info", "display_lora_words",
]);
export const LORA_SYNC_MS = 500;

const MANAGER_CLASS = "AyaoriControlCenter";
const NODE_MIN_WIDTH = 400;
// core/profile_nodes.py の display_info の既定値と同じ文字列（testで一致を確かめる）
export const PROFILE_INFO_DEFAULT = "Run to load profile info...";

// ノード上の欄の寸法（実機で決めた）
const WORD_BUTTON_HEIGHT = 22;       // trigger wordのボタン1つの高さ（枠線を含む）
const WORD_GAP = 4;
const WORD_MIN_ROWS = 2;
const WORD_MAX_ROWS = 6;
const INFO_LINE_HEIGHT = 15;
const INFO_MIN_LINES = 5;            // 実機で3行は読みにくかった
const BOX_PADDING = 4;
// LoRA Wordsの箱の要約の1行（見出しの下）
const SUMMARY_HEIGHT = 18;

// ノード上の文
const TEXT = {
    en: {
        sourceServer: "prompt: input from Ayaori Prompt Server",
        sourcePositive: "prompt: input from positive_prompt",
        sourceNone: "No prompt input (only quality tags will be used).",
        loraConnected: "connected: {title}",
        loraNone: "not connected",
        loraWordsNone: "LoRA words: none",
        loraWordsCount: "LoRA words: {on}/{total} on",
        profileInfoPending: "Run to load profile info...",
    },
    ja: {
        sourceServer: "prompt: Ayaori Prompt Server から入力",
        sourcePositive: "prompt: positive_prompt から入力",
        sourceNone: "promptの入力がありません（品質tagだけになります）",
        loraConnected: "接続: {title}",
        loraNone: "未接続",
        loraWordsNone: "LoRA word: なし",
        loraWordsCount: "LoRA word: {on}/{total} ON",
        profileInfoPending: "実行するとprofile情報を読み込みます",
    },
    "zh-CN": {
        sourceServer: "prompt: 从 Ayaori Prompt Server 输入",
        sourcePositive: "prompt: 从 positive_prompt 输入",
        sourceNone: "没有prompt输入（只会使用质量tag）",
        loraConnected: "已连接: {title}",
        loraNone: "未连接",
        loraWordsNone: "LoRA word: 无",
        loraWordsCount: "LoRA word: {on}/{total} 开启",
        profileInfoPending: "运行后读取profile信息",
    },
    "zh-TW": {
        sourceServer: "prompt: 從 Ayaori Prompt Server 輸入",
        sourcePositive: "prompt: 從 positive_prompt 輸入",
        sourceNone: "沒有prompt輸入（只會使用品質tag）",
        loraConnected: "已連接: {title}",
        loraNone: "未連接",
        loraWordsNone: "LoRA word: 無",
        loraWordsCount: "LoRA word: {on}/{total} 開啟",
        profileInfoPending: "執行後讀取profile資訊",
    },
};

function settingOf(app, id) {
    try {
        return app?.extensionManager?.setting?.get?.(id) ?? app?.ui?.settings?.getSettingValue?.(id) ?? null;
    } catch (_) {
        return null;
    }
}

function languageOf(app) {
    return resolveLanguage({ setting: settingOf(app, LANGUAGE_SETTING_ID), comfyLocale: settingOf(app, "Comfy.Locale") });
}

function text(app, key, params) {
    return translate(TEXT, languageOf(app), key, params);
}

const SOURCE_KEYS = { server: "sourceServer", positive: "sourcePositive", none: "sourceNone" };

export function isManager(node) {
    return Boolean(node) && (node.comfyClass === MANAGER_CLASS || node.type === MANAGER_CLASS);
}

function inputIndex(node, name) {
    return (node.inputs || []).findIndex(input => input.name === name);
}

function graphOf(node, fallback) {
    return node.graph || fallback || null;
}

function sourceLabel(node, app) {
    const source = loraSource(node);
    if (source.kind === "connected") {
        // 同じタイトルのノードを見分けるためノード番号を付ける（実機で指摘）
        const label = source.id != null ? `#${source.id} ${source.title || ""}`.trim() : (source.title || "?");
        return text(app, "loraConnected", { title: label });
    }
    return text(app, "loraNone");
}

function updateSummary(node) {
    const element = node.ayaoriLoraSummary;
    const app = node.ayaoriApp;
    if (element) {
        const format = { none: text(app, "loraWordsNone"), count: text(app, "loraWordsCount") };
        element.textContent = `${summarize(findWidget(node, "display_lora_words")?.value ?? "", format)} ・ ${sourceLabel(node, app)}`;
    }
    renderWordButtons(node);
    node.onManagerStateChanged?.();
}

// trigger wordのボタン。押すとON／OFF、OFFは薄く
function renderWordButtons(node) {
    const box = node.ayaoriWordBox;
    if (!box) return;
    const doc = box.ownerDocument;
    const states = parseWordStates(findWidget(node, "display_lora_words")?.value ?? "");
    node.ayaoriWordCount = states.length;
    box.replaceChildren();
    for (const state of states) {
        const button = doc.createElement("button");
        button.type = "button";
        button.textContent = state.word;
        button.setAttribute("data-ayaori", "lora_word");
        button.setAttribute("data-word", state.word);
        button.setAttribute("data-on", state.on ? "true" : "false");
        const s = button.style;
        s.height = `${WORD_BUTTON_HEIGHT}px`;
        s.boxSizing = "border-box";
        s.lineHeight = `${WORD_BUTTON_HEIGHT - 2}px`;
        s.padding = "0 8px";
        s.border = `1px solid ${DISPLAY_COLORS.text}`;
        s.borderRadius = "10px";
        s.background = state.on ? "rgba(255,152,0,0.25)" : "transparent";
        s.color = "#FFB74D";
        s.opacity = state.on ? "1" : "0.4";
        s.fontSize = "11px";
        s.cursor = "pointer";
        s.whiteSpace = "nowrap";
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            toggleLoraWord(node, state.word, graphOf(node, node.ayaoriApp && node.ayaoriApp.graph),
                           node.ayaoriApp && node.ayaoriApp.canvas);
        });
        box.appendChild(button);
    }
    fitWordBox(node);
    node.setDirtyCanvas?.(true, true);
}

// rows 行のボタンがちょうど入る内側の高さ
function wordBoxHeight(rows) {
    return rows * WORD_BUTTON_HEIGHT + Math.max(0, rows - 1) * WORD_GAP + 2 * BOX_PADDING;
}

// 割り当てられた高さに入る整数の行数へ内側の高さをそろえる（Vue表示では computedHeight が無いので最小の行数）
function fitWordBox(node) {
    const box = node.ayaoriWordBox;
    const widget = node.ayaoriWordsWidget;
    if (!box || !widget) return;
    // 箱は見出しと要約の1行があるので、語が無くても隠さない（ボタンの所だけ高さ0）
    if (widget.hidden) {
        widget.hidden = false;
        if (widget.options) widget.options.hidden = false;
        node.setDirtyCanvas?.(true, true);
    }
    if (!node.ayaoriWordCount) {
        box.style.height = "0px";
        return;
    }
    const allotted = Number(widget.computedHeight);
    let rows = WORD_MIN_ROWS;
    if (Number.isFinite(allotted) && allotted > 0) {
        const inner = allotted - 2 * (node.ayaoriWordOuter ?? 10) - SECTION_LABEL_HEIGHT - SUMMARY_HEIGHT
            - 2 * BOX_PADDING + WORD_GAP;
        rows = Math.min(WORD_MAX_ROWS, Math.max(WORD_MIN_ROWS, Math.floor(inner / (WORD_BUTTON_HEIGHT + WORD_GAP))));
    }
    const next = `${wordBoxHeight(rows)}px`;
    if (box.style.height !== next) box.style.height = next;
}

function infoLineCount(node) {
    const value = String(findWidget(node, "display_info")?.value ?? "");
    return Math.max(INFO_MIN_LINES, value.split("\n").length);
}

function renderProfileInfo(node) {
    const box = node.ayaoriInfoBox;
    if (!box) return;
    const value = String(findWidget(node, "display_info")?.value ?? "");
    // 実行前の既定値は workflow に保存される値なので、Python側では言語で変えず、表示だけ辞書の文にする
    box.textContent = value === PROFILE_INFO_DEFAULT ? text(node.ayaoriApp, "profileInfoPending") : value;
    node.setDirtyCanvas?.(true, true);
}

// 値の書込み（どの経路でも）を拾う
function watchValue(widget, onChange) {
    if (!widget) return;
    let descriptor = null;
    for (let o = widget; o && !descriptor; o = Object.getPrototypeOf(o)) {
        descriptor = Object.getOwnPropertyDescriptor(o, "value");
    }
    if (descriptor && (descriptor.get || descriptor.set)) {
        Object.defineProperty(widget, "value", {
            configurable: true, enumerable: true,
            get() { return descriptor.get ? descriptor.get.call(this) : undefined; },
            set(next) { descriptor.set?.call(this, next); onChange(); },
        });
    } else {
        let current = widget.value;
        Object.defineProperty(widget, "value", {
            configurable: true, enumerable: true,
            get() { return current; },
            set(next) { current = next; onChange(); },
        });
    }
}

// 取込み元: 接続していれば接続元ノード、未接続なら上流の語は無い
export function loraSource(node) {
    const index = inputIndex(node, "LoRA_trigger_words");
    if (index >= 0 && node.inputs[index].link != null) {
        const source = typeof node.getInputNode === "function" ? node.getInputNode(index) : null;
        const link = typeof node.getInputLink === "function" ? node.getInputLink(index) : null;
        return {
            kind: "connected",
            text: readSourceText(source, link ? link.origin_slot : 0),
            title: source ? (source.title || source.comfyClass || source.type || "") : "",
            id: source ? source.id : null,
        };
    }
    return { kind: "none", text: "", title: "" };
}

export function syncLoraWords(node, graph, canvas) {
    const w = findWidget(node, "display_lora_words");
    if (!w) return false;
    const source = loraSource(node);
    // 取込み元の表示は語の取込みと分ける。語が同じでも、接続の種類・接続元の番号・
    // タイトルが変われば要約を書き直す（widget へは書かない）
    const label = `${source.kind}:${source.id ?? ""}:${source.title ?? ""}`;
    const labelChanged = node.ayaoriLoraSourceLabel !== label;
    node.ayaoriLoraSourceLabel = label;
    const current = String(w.value ?? "");
    const previous = node.ayaoriLoraUpstreamText;
    let next = current;
    if (previous === undefined) {
        // ノードを置いた直後・読込の直後の最初の確認。表示が空なら失う状態が無いので上流の語を
        // 書く（線がつながったまま貼り付けたノードにも語が出る）。空でなければ保存された表示を
        // 正として書かない。欄の値の復元より先に書いても復元が後から上書きし、次の確認は上流が
        // 同じなので書かないため、どちらの順でも復元した語は増えも減りもしない
        if (!current.trim()) next = serializeWordStates(mergeUpstream([], source.text));
    } else if (previous !== source.text) {
        // 上流が変わった時だけ書く。同じなら何もしない（backend が足した profile の語を消さないため）
        next = serializeWordStates(mergeUpstreamKeepingOthers(parseWordStates(current), previous, source.text));
    }
    node.ayaoriLoraUpstreamText = source.text;
    if (next === current) {
        if (labelChanged) updateSummary(node);
        return false;
    }
    writeWidget(node, "display_lora_words", next, graph, canvas);
    updateSummary(node);
    return true;
}

export function toggleLoraWord(node, word, graph, canvas) {
    const w = findWidget(node, "display_lora_words");
    if (!w) return false;
    const states = parseWordStates(w.value ?? "");
    if (!states.some(s => s.word === word)) return false;
    writeWidget(node, "display_lora_words", serializeWordStates(toggleWord(states, word)), graph, canvas);
    updateSummary(node);
    return true;
}

// 実行後の表示の更新。backend は返り値の ui の ayaori_profile_update に載せ、onExecuted が受け取った
// ノード自身へ渡す。キャッシュに当たってノードが実行されない時も、ComfyUI が前の実行の ui を送り直すので
// 表示が直る。中身にノード番号は無い（キャッシュの結果は同じ入力の別のノードの物のことがある）
export function applyProfileUpdate(node, detail) {
    if (!isManager(node) || !detail) return false;
    // backend が送る入力元で行を書き直す（行は display_status とは別に持つ）
    if (SOURCE_KEYS[detail.prompt_source]) node.ayaoriSourceLine = text(node.ayaoriApp, SOURCE_KEYS[detail.prompt_source]);
    for (const name of ["display_info", "display_status", "display_lora_words"]) {
        // display_lora_words も線の有無や空かどうかにかかわらず書く。backend が線の語と
        // profile の語から作り直した結果なので、空なら表示する語が無い
        if (detail[name] === undefined) continue;
        const w = findWidget(node, name);
        if (!w) continue;
        // ただし、今の値がその実行の受け取った値と同じ時だけ書く。違えば投入の後にユーザーのON/OFFや
        // 線の語の取込みが変えたので、先に投入したジョブの結果（キャッシュでも実行でも）で戻さない。
        // 書かなかった分は次の実行で backend が今の値から作り直す。受け取った値が無ければ今の値を守る
        if (name === "display_lora_words"
            && (typeof detail.display_lora_words_input !== "string"
                || String(w.value ?? "") !== detail.display_lora_words_input)) {
            continue;
        }
        w.value = detail[name];
        if (w.inputEl) w.inputEl.value = detail[name];
    }
    updateSummary(node);
    node.ayaoriStatusView?.setText(findWidget(node, "display_status")?.value);
    node.setDirtyCanvas?.(true, false);
    return true;
}

// スイッチは promptの入力元のつながり方で決める（両方つながる時だけ切り替えられる）。
// 以前の「Server未接続の間だけ固定、接続時は値を変えない」を置き換える。
// force でない時（周期確認）は、判定（入力元とスイッチの固定）が前回から変わった時だけ書き直す
// （変わらなければ、実行後に backend が送った入力元の行を残す）
function applyServerPromptState(node, graph, canvas, { force = true } = {}) {
    const w = findWidget(node, "input_prompt_type");
    const state = managerPromptState(node);
    const key = `${state.source}|${state.fixed}`;
    if (!force && node.ayaoriPromptKey === key) return false;
    node.ayaoriPromptKey = key;
    if (w) {
        const locked = state.fixed !== null;
        // canvas表示は widget.disabled、Vue表示のon/off toggleは options.read_only で無効表示になる
        // （frontend 1.53 の WidgetToggleSwitch。実機確認で判明）
        w.disabled = locked;
        if (w.options) {
            w.options.disabled = locked;
            w.options.read_only = locked;
        }
        // 固定の値へは widget_bridge と同じ手順で書く（callback、graph.change）。値が違う時だけ
        if (locked && w.value !== state.fixed) writeWidget(node, "input_prompt_type", state.fixed, graph, canvas);
    }
    updateSourceLine(node, state.source);
    return true;
}

// 接続図を組み立て、前回から変わった時だけ描き直す。誤りの行は status欄を書く時に言語を読んで作る
function refreshPipeMap(node) {
    if (!node.ayaoriMapSvg || !node.graph) return false;
    const map = buildPipeMap(node);
    node.ayaoriMap = map;
    if (node.ayaoriMapSignature === map.signature) return false;
    node.ayaoriMapSignature = map.signature;
    node.ayaoriMapHeight = renderPipeMap(node.ayaoriMapSvg, map, node.ayaoriMapDoc);
    const view = node.ayaoriStatusView;
    if (view) view.setText(findWidget(node, "display_status")?.value);
    return true;
}

// status欄の最後の行に入力元を出す。display_status の値とは別に持つ
function updateSourceLine(node, source) {
    node.ayaoriSourceLine = text(node.ayaoriApp, SOURCE_KEYS[source ?? managerPromptState(node).source]);
    const view = node.ayaoriStatusView;
    if (view) view.setText(findWidget(node, "display_status")?.value);
}

// 周期確認は、同じtimerの元（setInterval）を使う installManagerNode 呼出しの間で1つにする
const syncByTimer = new WeakMap();

export function createLoraSync({ getGraph, getCanvas, setInterval, clearInterval }) {
    let handle = null;
    let running = false;
    const sync = {
        tick() {
            const graph = getGraph?.();
            const managers = ((graph && graph.nodes) || []).filter(isManager);
            if (managers.length === 0) {
                if (running) clearInterval(handle);
                running = false;
                handle = null;
                return;
            }
            for (const node of managers) {
                try {
                    const info = String(findWidget(node, "display_info")?.value ?? "");
                    if (node.ayaoriInfoBox && node.ayaoriInfoShown !== info) {
                        node.ayaoriInfoShown = info;
                        renderProfileInfo(node);
                    }
                    syncLoraWords(node, graph, getCanvas?.());
                    // 上流の mute・バイパスの切替えと途中の線の付け外しは Manager に知らせが来ない
                    applyServerPromptState(node, graph, getCanvas?.(), { force: false });
                    // 下流のつなぎ替え・スイッチの切替え・タイトルの変更も Manager に知らせが来ない
                    refreshPipeMap(node);
                } catch (error) {
                    console.warn("[Ayaori] LoRA trigger word sync failed", error);
                }
            }
        },
        ensure() {
            if (running) return;
            handle = setInterval(() => sync.tick(), LORA_SYNC_MS);
            running = true;
        },
        running: () => running,
    };
    return sync;
}

function sharedSync(deps) {
    const key = deps.setInterval;
    let sync = typeof key === "function" ? syncByTimer.get(key) : null;
    if (!sync) {
        sync = createLoraSync({
            getGraph: () => deps.app && deps.app.graph,
            getCanvas: () => deps.app && deps.app.canvas,
            setInterval: deps.setInterval,
            clearInterval: deps.clearInterval,
        });
        if (typeof key === "function") syncByTimer.set(key, sync);
    }
    return sync;
}

export function installManagerNode(nodeType, deps) {
    const proto = nodeType.prototype;
    const sync = sharedSync(deps);
    const canvas = () => deps.app && deps.app.canvas;

    const originalCreated = proto.onNodeCreated;
    proto.onNodeCreated = function () {
        const result = originalCreated ? originalCreated.apply(this, arguments) : undefined;
        const node = this;

        node.ayaoriApp = deps.app;
        for (const name of HIDDEN_WIDGETS) {
            const w = findWidget(node, name);
            if (w) hideWidget(w);
        }

        const toggle = findWidget(node, "input_prompt_type");
        if (toggle) {
            const originalCallback = toggle.callback;
            toggle.callback = function (value, ...rest) {
                const { fixed } = managerPromptState(node);
                if (fixed !== null && value !== fixed) {
                    toggle.value = fixed;
                    value = fixed;
                }
                const out = originalCallback ? originalCallback.call(this, value, ...rest) : undefined;
                // 両方つながる時の切替えで入力元が変わる。判定を控え直す（周期確認が書き直さないように）
                const state = managerPromptState(node);
                node.ayaoriPromptKey = `${state.source}|${state.fixed}`;
                updateSourceLine(node, state.source);
                return out;
            };
        }

        // LoRA Wordsの箱: 見出し、要約の1行、trigger wordのボタンの所（最小2行、最大6行、あふれた分はスクロール。
        // 語が無ければボタンの所は0）。要約・ボタンは保存しない（frontendはwidgetのserializeを見る）。
        // 外側はfrontendが大きさを決め、ボタンの所の高さはボタンの行の整数倍にそろえる（実機で2.5行に見えた）
        const loraBox = deps.document.createElement("div");
        Object.assign(loraBox.style, {
            boxSizing: "border-box", flex: "0 0 auto", overflow: "hidden", display: "flex", flexDirection: "column",
            backgroundColor: DISPLAY_COLORS.background, borderRadius: "4px",
        });
        applySectionLabel(loraBox, "LoRA Words");
        const summary = deps.document.createElement("div");
        Object.assign(summary.style, {
            fontFamily: "monospace", fontSize: "11px", color: DISPLAY_COLORS.text, textAlign: "left",
            padding: "2px 4px", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis",
            boxSizing: "border-box", height: `${SUMMARY_HEIGHT}px`, flex: "0 0 auto",
        });
        node.ayaoriLoraSummary = summary;
        const words = deps.document.createElement("div");
        words.setAttribute("data-ayaori", "lora_words_box");
        Object.assign(words.style, {
            display: "flex", flexWrap: "wrap", alignContent: "flex-start", gap: `${WORD_GAP}px`,
            padding: `${BOX_PADDING}px`, overflowY: "auto", boxSizing: "border-box", flex: "0 0 auto",
        });
        loraBox.append(summary, words);
        node.ayaoriWordBox = words;
        const wordsWidget = node.addDOMWidget("lora_words", "ayaori_words", loraBox, { serialize: false });
        if (wordsWidget) {
            wordsWidget.serialize = false;
            makeFlexible(wordsWidget, {});
            // Vue表示ではノードの余りを受け取らない（余りは接続図の欄だけ）
            excludeFromVueSpare(wordsWidget, deps.app);
            // DOM widget は上下に margin（frontend 1.57で10px）を取るので、その分も足す
            const margin = Number(wordsWidget.margin);
            const outer = Number.isFinite(margin) && margin >= 0 ? margin : 10;
            node.ayaoriWordOuter = outer;
            node.ayaoriWordsWidget = wordsWidget;
            const height = rows => SECTION_LABEL_HEIGHT + SUMMARY_HEIGHT + (rows ? wordBoxHeight(rows) : 0) + 2 * outer;
            wordsWidget.options.getMinHeight = () => height(node.ayaoriWordCount ? WORD_MIN_ROWS : 0);
            wordsWidget.options.getMaxHeight = () => height(node.ayaoriWordCount ? WORD_MAX_ROWS : 0);
        }

        // 接続図の欄（伸び縮みする欄。最小は箱5行分、最大は描いた図の高さ。あふれた分はスクロール）
        {
            const doc = deps.document;
            // 見出しと地の色は外側の箱に置き、図はその内側でスクロールする（見出しの上に図が重ならない）
            const outer = doc.createElement("div");
            Object.assign(outer.style, {
                boxSizing: "border-box", flex: "0 0 auto", overflow: "hidden",
                backgroundColor: DISPLAY_COLORS.background, borderRadius: "4px",
            });
            applySectionLabel(outer, "Connections");
            const holder = doc.createElement("div");
            holder.setAttribute("data-ayaori", "pipe_map_box");
            Object.assign(holder.style, {
                overflowY: "auto", overflowX: "auto", boxSizing: "border-box", height: "100%",
            });
            const svg = doc.createElementNS("http://www.w3.org/2000/svg", "svg");
            svg.setAttribute("data-ayaori", "pipe_map");
            // inline のままだと下に文字の行の隙間（約4px）が付き、中身が欄より高くなってスクロールバーが出る（実機）
            svg.style.display = "block";
            // 図の右に何も描かないので、欄の横幅の中央に置く（左寄せだと右が空いて見えた。実機）
            svg.style.margin = "0 auto";
            holder.appendChild(svg);
            outer.appendChild(holder);
            node.ayaoriMapSvg = svg;
            // Vue表示はframeworkが欄の高さを割り当てず、DOMの欄が中身の高さになる（図の全体を表示し、縮めない。
            // profile情報と同じ）。contain: size で縮めると、Vue表示はノードの余りを欄の行に均等に配るので、他の欄の
            // 隙間が広がった（実機）。Vue表示の余りの配り方は全ノード共通で扱う
            // （Vue表示ではこの欄が主な欄で、他の欄は余りを受け取らない。この欄の computeLayoutSize は外さない）
            node.ayaoriMapDoc = doc;
            const mapWidget = node.addDOMWidget("pipe_map", "ayaori_pipe_map", outer, { serialize: false });
            if (mapWidget) {
                mapWidget.serialize = false;
                makeFlexible(mapWidget, {});
                const margin = Number(mapWidget.margin);
                const outerMargin = 2 * (Number.isFinite(margin) && margin >= 0 ? margin : 10);
                mapWidget.options.getMinHeight = () => mapHeight(MAP_MIN_ROWS) + SECTION_LABEL_HEIGHT + outerMargin;
                mapWidget.options.getMaxHeight = () =>
                    Math.max(mapHeight(MAP_MIN_ROWS), Number(node.ayaoriMapHeight) || 0) + SECTION_LABEL_HEIGHT
                    + outerMargin;
            }
        }

        // Profile Infoの箱（実機の後に開閉をやめて常に表示。最小5行、あふれた分はスクロール）。
        // 見出しと地の色は外側の箱に置き、本文はその内側でスクロールする（スクロールしても見出しが残る）
        const doc = deps.document;
        const infoPanel = doc.createElement("div");
        Object.assign(infoPanel.style, {
            display: "flex", flexDirection: "column", boxSizing: "border-box", flex: "0 0 auto",
            backgroundColor: DISPLAY_COLORS.background, borderRadius: "4px",
        });
        applySectionLabel(infoPanel, "Profile Info");
        const info = doc.createElement("div");
        info.setAttribute("data-ayaori", "profile_info");
        Object.assign(info.style, {
            fontFamily: "monospace", fontSize: "11px", lineHeight: `${INFO_LINE_HEIGHT}px`, color: DISPLAY_COLORS.infoText,
            whiteSpace: "pre-wrap", wordBreak: "break-all", overflowY: "auto", padding: `${BOX_PADDING}px`,
            boxSizing: "border-box", flex: "1 1 auto", minHeight: "0",
        });
        infoPanel.append(info);
        node.ayaoriInfoBox = info;
        const infoWidget = node.addDOMWidget("profile_info", "ayaori_info", infoPanel, { serialize: false });
        if (infoWidget) {
            infoWidget.serialize = false;
            makeFlexible(infoWidget, {});
            excludeFromVueSpare(infoWidget, deps.app);
            // 上下の margin（frontend 1.57で10px）と見出しの分も足す（足さないと最小の行数が見えない）
            const margin = Number(infoWidget.margin);
            const outer = Number.isFinite(margin) && margin >= 0 ? margin : 10;
            const height = lines => lines * INFO_LINE_HEIGHT + 2 * BOX_PADDING + SECTION_LABEL_HEIGHT + 2 * outer;
            infoWidget.options.getMinHeight = () => height(INFO_MIN_LINES);
            infoWidget.options.getMaxHeight = () => height(infoLineCount(node));
        }
        // display_info の書換え（backendのpush、Selectorのpreview）は周期確認で拾う
        // （frontend 1.57 の複数行の欄は value を定義し直せない。実機で判明）

        // display_status は隠して値と保存を残し、共通のstatus欄に出す。
        // 一番下に置き、最後の行に入力元を足す
        const view = bindStatusWidget(node, findWidget(node, "display_status"), { doc: deps.document });
        if (view) {
            const originalSetText = view.setText;
            view.setText = (value) => {
                const main = String(value ?? "");
                const line = node.ayaoriSourceLine || "";
                // 入力元の行の後に接続図の案内の行（案内が無ければ行を出さない）
                const guides = node.ayaoriMap ? pipeMapStatusLines(node.ayaoriMap, languageOf(deps.app)) : [];
                return originalSetText([main, line, ...guides].filter(Boolean).join("\n"));
            };
            node.ayaoriStatusView = view;
        }

        // Ayaori Size Selectorと同じく、canvas表示では入力pinの列と最初の見えるwidgetの間に余白を置く（実機で詰まって見えた）
        addGapBefore(node, firstVisibleWidget(node), { app: deps.app });

        updateSummary(node);
        renderProfileInfo(node);
        applyServerPromptState(node, graphOf(node, deps.app && deps.app.graph), canvas());
        refreshPipeMap(node);
        if (node.size && node.setSize) {
            const min = node.computeSize?.() || [NODE_MIN_WIDTH, node.size[1]];
            node.setSize([Math.max(node.size[0], NODE_MIN_WIDTH, Number(min[0]) || 0),
                          Math.max(node.size[1], Number(min[1]) || 0)]);
        }
        sync.ensure();
        return result;
    };

    // 描画の時に、ボタンの欄の高さを割り当てに合わせて整数の行へそろえる
    const originalDraw = proto.onDrawForeground;
    proto.onDrawForeground = function () {
        const result = originalDraw ? originalDraw.apply(this, arguments) : undefined;
        fitWordBox(this);
        return result;
    };

    // canvas表示の最小の大きさ。高さは全部の欄の最小（frontendが足す）、幅は NODE_MIN_WIDTH。
    // Vue表示はframeworkの下限に任せる
    const originalComputeSize = proto.computeSize;
    proto.computeSize = function () {
        const size = originalComputeSize ? originalComputeSize.apply(this, arguments)
            : [this.size?.[0] ?? 0, this.size?.[1] ?? 0];
        if (vueNodesEnabled(deps.app)) return size;
        return [Math.max(Number(size?.[0]) || 0, NODE_MIN_WIDTH), Number(size?.[1]) || 0];
    };

    const originalConnections = proto.onConnectionsChange;
    proto.onConnectionsChange = function () {
        const result = originalConnections ? originalConnections.apply(this, arguments) : undefined;
        const graph = graphOf(this, deps.app && deps.app.graph);
        applyServerPromptState(this, graph, canvas());
        syncLoraWords(this, graph, canvas());
        refreshPipeMap(this);
        return result;
    };

    const originalExecuted = proto.onExecuted;
    proto.onExecuted = function (output) {
        const result = originalExecuted ? originalExecuted.apply(this, arguments) : undefined;
        const items = output && output.ayaori_profile_update;
        if (Array.isArray(items) && items.length > 0 && applyProfileUpdate(this, items[0])) {
            this.setDirtyCanvas?.(true, false);
        }
        return result;
    };

    const originalConfigure = proto.onConfigure;
    proto.onConfigure = function () {
        const result = originalConfigure ? originalConfigure.apply(this, arguments) : undefined;
        applyServerPromptState(this, graphOf(this, deps.app && deps.app.graph), canvas());
        updateSummary(this);
        renderProfileInfo(this);
        refreshPipeMap(this);
        return result;
    };
}
