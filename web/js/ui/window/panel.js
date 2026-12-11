// ウインドウの外枠。
//
// 本ノード自前のモードレスなpanel。開いたままグラフを操作できる。見出し、対象ノードの
// 選択欄、文字の倍率の選択欄、閉じるボタンを持ち、中身は呼び出し側が render で描く。
// DOMは dom.js で組み立て、文字列は textContent で入れる。graphとcanvasは呼び出し側が
// 渡す関数から受け取り、公開API（graph.nodes、getNodeById、canvas.selectNode）だけを使う。
// canvasの描画処理に頼らないので、canvas表示とVue表示のどちらでも動く。
//
// 言語はComfyUIの設定（shared/settings.js が setLanguageSource で渡す）で決め、ウインドウに
// 言語の選択欄は置かない。倍率は外枠にCSSの zoom で掛ける（各ウインドウの固定のpx指定もまとめて
// 拡大される）。Chromeは zoom を掛けた要素の left・top・width・max-height にも倍率を掛けるので、
// 見た目の値を倍率で割って入れる。閉じた状態から開くたびに画面の中央に出す。

import { el, clear, option } from "./dom.js";
import { listTargetNodes, createTargetState } from "./nodes.js";
import { resolveLanguage, translate } from "./i18n.js";
import { SCALE_VALUES, getScale, setScale, subscribeScale } from "./scale.js";

const STYLE_ID = "ayaori-window-style";
const REFRESH_MS = 1000;
const MARGIN = 16;
const DEFAULT_WIDTH = 560;

const STYLE = `
.ayaori-window { position: fixed; width: 560px;
  display: flex; flex-direction: column; z-index: 1000;
  background: var(--comfy-menu-bg, #202020); color: var(--fg-color, #ddd);
  border: 1px solid var(--border-color, #555); border-radius: 8px;
  box-shadow: 0 8px 24px rgba(0,0,0,.45); font-size: 13px; }
.ayaori-window-header { display: flex; align-items: center; gap: 8px; padding: 8px 10px;
  border-bottom: 1px solid var(--border-color, #555); cursor: move; user-select: none; }
.ayaori-window-title { font-weight: bold; flex: 1; min-width: 0; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap; }
.ayaori-window-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 6px 10px;
  border-bottom: 1px solid var(--border-color, #555); }
.ayaori-window-bar label { display: flex; align-items: center; gap: 4px; }
.ayaori-window select, .ayaori-window button { background: var(--comfy-input-bg, #333);
  color: var(--input-text, #ddd); border: 1px solid var(--border-color, #555);
  border-radius: 4px; padding: 2px 6px; font-size: 12px; }
.ayaori-window button { cursor: pointer; }
.ayaori-window button:disabled, .ayaori-window select:disabled, .ayaori-window input:disabled { opacity: 0.4; cursor: not-allowed; }
.ayaori-window-body { overflow: auto; padding: 10px 12px; flex: 1; min-height: 120px; }
.ayaori-window-grip { position: absolute; right: 0; bottom: 0; width: 16px; height: 16px; cursor: nwse-resize;
  z-index: 1; touch-action: none;
  background: linear-gradient(135deg, transparent 55%, var(--border-color, #777) 55%, var(--border-color, #777) 62%,
    transparent 62%, transparent 75%, var(--border-color, #777) 75%, var(--border-color, #777) 82%, transparent 82%);
  border-bottom-right-radius: 8px; }
.ayaori-window.ayaori-resizable .ayaori-window-body { margin-bottom: 16px; }
.ayaori-window-notice { color: #e9b44c; }
.ayaori-window-error { color: #ff7b72; white-space: pre-wrap; }
`;

function ensureStyle(doc) {
    if (doc.getElementById(STYLE_ID)) return;
    const style = doc.createElement("style");
    style.id = STYLE_ID;
    style.textContent = STYLE;
    doc.head.appendChild(style);
}

// 見た目の位置（倍率を掛けた後のpx）
export function centerPosition({ viewportWidth, viewportHeight, width, height, margin = MARGIN }) {
    const left = Math.max(margin, (viewportWidth - width) / 2);
    const top = height > viewportHeight - 2 * margin ? margin : (viewportHeight - height) / 2;
    return { left, top };
}

// CSSの width（倍率を掛ける前のpx）。見た目の幅が画面の幅から左右の余白を引いた幅を超えない
export function windowWidth({ baseWidth, scale, viewportWidth, margin = MARGIN }) {
    return Math.min(baseWidth, (viewportWidth - 2 * margin) / (scale / 100));
}

// 画面の大きさ。ブラウザでは window と globalThis は同じ。Nodeのtestで window が無い時は既定の大きさ
function viewport() {
    const host = globalThis.window || globalThis;
    return { width: Number(host.innerWidth) || 1280, height: Number(host.innerHeight) || 800 };
}

// 言語の設定の値の受け口と、開いているウインドウの一覧
let languageSource = null;
const openRefreshers = new Set();

export function setLanguageSource(fn) {
    languageSource = typeof fn === "function" ? fn : null;
}

export function refreshWindowLanguage() {
    for (const refresh of [...openRefreshers]) {
        try { refresh(); } catch (error) { console.warn("[Ayaori] window redraw failed", error); }
    }
}

function settingValue() {
    try {
        return languageSource ? languageSource() : undefined;
    } catch (_) {
        return undefined;
    }
}

// 外枠を見た目の位置（倍率を掛けた後のpx）へ置く。Chromeは zoom を掛けた要素の left・top にも倍率を掛けるので
// 倍率で割って入れる。ブラウザによって扱いが違うことがあるため、置いた後に測り、ずれていれば合わせ直す
// （実機確認）
function placeAt(win, left, top) {
    const zoom = Number(win.style.zoom) || 1;
    win.style.left = `${left / zoom}px`;
    win.style.top = `${top / zoom}px`;
    win.style.right = "auto";
    const rect = win.getBoundingClientRect();
    const refit = (actual, wanted, css, property) => {
        if (Math.abs(actual - wanted) > 1 && actual > 0 && css > 0) win.style[property] = `${wanted * css / actual}px`;
    };
    refit(rect.left, left, left / zoom, "left");
    refit(rect.top, top, top / zoom, "top");
}

// 右下のつまみで大きさを変える。CSSの resize は、つまみが中身のスクロールバーの下端と
// 重なり、つまんだ間スクロールバーの溝を押し続けて中身が最下段まで進んだので、専用のつまみにした。
// 大きさは見た目のpxで動かし、zoom で割ってCSSへ入れる
const MIN_WIDTH = 320;
const MIN_HEIGHT = 200;
function makeResizable(win, grip, onResized) {
    let start = null;
    grip.addEventListener("pointerdown", event => {
        event.preventDefault();
        event.stopPropagation();
        const rect = win.getBoundingClientRect();
        start = { x: event.clientX, y: event.clientY, width: rect.width, height: rect.height };
        onResized?.();
        grip.setPointerCapture?.(event.pointerId);
    });
    grip.addEventListener("pointermove", event => {
        if (!start) return;
        const zoom = Number(win.style.zoom) || 1;
        const rect = win.getBoundingClientRect();
        const maxWidth = viewport().width - rect.left - MARGIN / 2;
        const maxHeight = viewport().height - rect.top - MARGIN / 2;
        const width = Math.max(MIN_WIDTH * zoom, Math.min(maxWidth, start.width + event.clientX - start.x));
        const height = Math.max(MIN_HEIGHT * zoom, Math.min(maxHeight, start.height + event.clientY - start.y));
        win.style.width = `${width / zoom}px`;
        win.style.height = `${height / zoom}px`;
    });
    const stop = event => {
        start = null;
        grip.releasePointerCapture?.(event.pointerId);
    };
    grip.addEventListener("pointerup", stop);
    grip.addEventListener("pointercancel", stop);
}

function makeDraggable(win, handle, onMoved) {
    let start = null;
    handle.addEventListener("pointerdown", event => {
        if (event.target.closest("button, select")) return;
        const rect = win.getBoundingClientRect();
        start = { x: event.clientX, y: event.clientY, left: rect.left, top: rect.top };
        onMoved?.();
        handle.setPointerCapture?.(event.pointerId);
    });
    handle.addEventListener("pointermove", event => {
        if (!start) return;
        const left = Math.max(0, Math.min(viewport().width - 80, start.left + event.clientX - start.x));
        const top = Math.max(0, Math.min(viewport().height - 40, start.top + event.clientY - start.y));
        placeAt(win, left, top);
    });
    const stop = event => {
        start = null;
        handle.releasePointerCapture?.(event.pointerId);
    };
    handle.addEventListener("pointerup", stop);
    handle.addEventListener("pointercancel", stop);
}

// options:
//   nodeType, displayName: 対象にするノードの種類と、タイトルが無いときの表示名
//   dictionary: {en: {...}, ja: {...}, ...}。共通の文言（target、noTarget、close、scale）も含める
//   titleKey: 見出しの文言のkey
//   getGraph(), getCanvas(), getComfyLocale(): ComfyUIから値を受け取る関数
//   render(body, context): 中身を描く。context = {doc, language, t, target, targetId}
//   width: 任意。ウインドウの横幅（px、倍率100%の時）
//   onClose(): 任意。閉じた時（閉じるボタンでも close() でも）に呼ぶ。中身が持つ同期等を手放す
//   resizable: 任意。右下をつまんで大きさを変えられる。大きさは覚えない
//   onHelp(node, windowRect): 任意。見出しの下の段に「Help」ボタンを置き、押すと呼ぶ
//   beforeClose(proceed): 任意。見出しの閉じるボタンで閉じる前に呼ぶ。閉じてよければ proceed() を呼ぶ
//     （書きかけの確認のため。close() を直接呼ぶ時は呼ばない）
//   beforeTargetChange(proceed, revert): 任意。見出しの下の対象の選択欄で替える前に呼ぶ。替えてよければ
//     proceed()、やめるなら revert()（選択欄を今の対象へ戻す）
export function createWindow(options) {
    const doc = document;
    ensureStyle(doc);

    const targetState = createTargetState();
    let win = null;
    let body = null;
    let titleNode = null;
    let targetSelect = null;
    let targetLabel = null;
    let scaleLabel = null;
    let scaleSelect = null;
    let closeButton = null;
    let helpButton = null;
    let timer = null;
    let lastListKey = "";
    let unsubscribeScale = null;
    // 使う人が見出しをドラッグしたか（倍率の変更で中央へ戻すかを決める）。開き直すと戻す
    let movedByUser = false;
    // 最後に描いたときの対象のノード（object）。同じidでも別のobjectに替わったら描き直す
    let renderedTarget = null;

    const language = () => resolveLanguage({ setting: settingValue(), comfyLocale: options.getComfyLocale?.() });
    const t = (key, params) => translate(options.dictionary, language(), key, params);

    function graph() {
        return options.getGraph?.() || null;
    }

    function fillTargets() {
        const items = listTargetNodes(graph(), options.nodeType, options.displayName);
        const key = JSON.stringify([items, targetState.targetId, language()]);
        if (key === lastListKey) return false;
        lastListKey = key;
        clear(targetSelect);
        targetSelect.appendChild(option(doc, "", t("noTarget"), targetState.targetId === null));
        for (const item of items) {
            targetSelect.appendChild(option(doc, item.id, item.label,
                String(item.id) === String(targetState.targetId)));
        }
        return true;
    }

    function drawBody() {
        if (!body) return;
        clear(body);
        renderedTarget = targetState.resolve(graph());
        options.render(body, {
            doc,
            language: language(),
            t,
            targetId: targetState.targetId,
            target: renderedTarget,
        });
    }

    function redraw() {
        if (!win) return;
        titleNode.textContent = t(options.titleKey);
        targetLabel.textContent = t("target");
        scaleLabel.textContent = translate(SCALE_LABELS, language(), "scale");
        closeButton.textContent = t("close");
        closeButton.title = t("close");
        if (helpButton) helpButton.textContent = translate(SCALE_LABELS, language(), "help");
        lastListKey = "";
        fillTargets();
        drawBody();
    }

    // 倍率: 外枠の zoom、幅、最大の高さ。選択欄の値も揃える。
    // 開いている間に倍率が変わると、zoom が left・top にも掛かって位置がずれる（実機確認）。使う人が
    // 動かしていなければ中央へ置き直し、動かしていれば見た目の左上の位置を保つ（画面の外へは出さない）
    function applyScale() {
        if (!win) return;
        const shown = Boolean(win.parentNode);
        const before = shown ? win.getBoundingClientRect() : null;
        const scale = getScale();
        const zoom = scale / 100;
        win.style.zoom = String(zoom);
        win.style.width = `${windowWidth({ baseWidth: options.width || DEFAULT_WIDTH, scale,
                                           viewportWidth: viewport().width })}px`;
        win.style.maxHeight = `${(viewport().height - 2 * MARGIN) / zoom}px`;
        if (scaleSelect && scaleSelect.value !== String(scale)) scaleSelect.value = String(scale);
        if (!shown) return;
        if (!movedByUser) {
            center();
            return;
        }
        const rect = win.getBoundingClientRect();
        const { width, height } = viewport();
        const left = Math.max(MARGIN, Math.min(before.left, width - rect.width - MARGIN));
        const top = Math.max(MARGIN, Math.min(before.top, height - rect.height - MARGIN));
        placeAt(win, left, top);
    }

    function center() {
        if (!win) return;
        const rect = win.getBoundingClientRect();
        const { left, top } = centerPosition({ viewportWidth: viewport().width, viewportHeight: viewport().height,
                                               width: rect.width, height: rect.height });
        placeAt(win, left, top);
    }

    // 中身を後から読み込むウインドウ（Server、Help等）は、開いた直後に大きさが変わる。使う人が動かすまでの
    // 短い間だけ、大きさが変わるたびに中央へ置き直す（下端が画面から出ないように）。別のウインドウの横に
    // 置いた時は、横に置き直す（place を渡す）
    let recenterObserver = null;
    let recenterTimer = null;
    function stopRecentering() {
        recenterObserver?.disconnect();
        recenterObserver = null;
        if (recenterTimer !== null) clearTimeout(recenterTimer);
        recenterTimer = null;
    }
    function recenterWhileLoading(place = center) {
        stopRecentering();
        if (typeof globalThis.ResizeObserver !== "function") return;
        recenterObserver = new globalThis.ResizeObserver(() => place());
        recenterObserver.observe(win);
        recenterTimer = setTimeout(stopRecentering, 2000);
    }

    function selectOnCanvas() {
        const node = targetState.resolve(graph());
        const canvas = options.getCanvas?.();
        if (node && canvas && typeof canvas.selectNode === "function") {
            canvas.selectNode(node);
            canvas.setDirty?.(true, true);
        }
    }

    // 対象の一覧を更新し、対象が消えていたら対象なしにする。
    // workflowの読込はノードを同じidの新しいobjectで置き換えるので、idが同じでもobjectが替わって
    // いれば描き直す（実機確認で発見。古いobjectを表示し、そこへ書き込むと編集が黙って失われる）
    function tick() {
        if (!win) return;
        const before = targetState.targetId;
        targetState.refresh(graph(), options.nodeType);
        const listChanged = fillTargets();
        if (before !== targetState.targetId || targetState.resolve(graph()) !== renderedTarget) drawBody();
        else if (listChanged) options.onTargetsChanged?.();
    }

    function build() {
        titleNode = el(doc, "div", { className: "ayaori-window-title" });
        closeButton = el(doc, "button", { text: "×" });
        closeButton.addEventListener("click", () => {
            if (typeof options.beforeClose === "function") options.beforeClose(() => close());
            else close();
        });
        const header = el(doc, "div", { className: "ayaori-window-header", children: [titleNode, closeButton] });

        targetLabel = el(doc, "span");
        targetSelect = el(doc, "select");
        targetSelect.addEventListener("change", () => {
            const value = targetSelect.value;
            const apply = () => {
                if (!win) return;
                targetState.openFrom(value === "" ? null : value);
                const node = targetState.resolve(graph());
                if (node) targetState.openFrom(node.id);
                selectOnCanvas();
                lastListKey = "";
                fillTargets();
                drawBody();
            };
            const revert = () => {
                if (!win) return;
                lastListKey = "";
                fillTargets();
            };
            if (typeof options.beforeTargetChange === "function") options.beforeTargetChange(apply, revert);
            else apply();
        });

        scaleLabel = el(doc, "span");
        scaleSelect = el(doc, "select");
        scaleSelect.setAttribute("data-ayaori", "window_scale");
        for (const value of SCALE_VALUES) {
            scaleSelect.appendChild(option(doc, String(value), `${value}%`, value === getScale()));
        }
        scaleSelect.addEventListener("change", () => setScale(Number(scaleSelect.value)));

        const barChildren = [
            el(doc, "label", { children: [targetLabel, targetSelect] }),
            el(doc, "label", { children: [scaleLabel, scaleSelect] }),
        ];
        if (typeof options.onHelp === "function") {
            helpButton = el(doc, "button", { text: "Help" });
            helpButton.setAttribute("data-ayaori", "window_help");
            helpButton.addEventListener("click", () => {
                options.onHelp(targetState.resolve(graph()), win?.getBoundingClientRect() || null);
            });
            barChildren.push(helpButton);
        }
        const bar = el(doc, "div", { className: "ayaori-window-bar", children: barChildren });
        body = el(doc, "div", { className: "ayaori-window-body" });
        win = el(doc, "div", { className: `ayaori-window${options.resizable ? " ayaori-resizable" : ""}`,
                               children: [header, bar, body] });
        // canvasへのキー入力（Delete等）がウインドウ内の操作で発火しないようにする
        win.addEventListener("keydown", event => event.stopPropagation());
        makeDraggable(win, header, () => { movedByUser = true; stopRecentering(); });
        if (options.resizable) {
            const grip = el(doc, "div", { className: "ayaori-window-grip" });
            grip.setAttribute("data-ayaori", "window_grip");
            win.appendChild(grip);
            makeResizable(win, grip, () => { movedByUser = true; stopRecentering(); });
        }
        applyScale();
        doc.body.appendChild(win);
        unsubscribeScale = subscribeScale(() => applyScale());
        openRefreshers.add(redraw);
    }

    // 別のウインドウ（besideRect、見た目のpx）の横に置く。右、左の順に収まる側へ。
    // どちらにも収まらなければ中央
    function placeBeside(besideRect) {
        const rect = win.getBoundingClientRect();
        const { width, height } = viewport();
        const top = Math.max(MARGIN, Math.min(besideRect.top, height - rect.height - MARGIN));
        if (besideRect.right + MARGIN / 2 + rect.width <= width - MARGIN) {
            placeAt(win, besideRect.right + MARGIN / 2, top);
            return true;
        }
        if (besideRect.left - MARGIN / 2 - rect.width >= MARGIN) {
            placeAt(win, besideRect.left - MARGIN / 2 - rect.width, top);
            return true;
        }
        return false;
    }

    function open(node, openOptions = {}) {
        const fresh = !win;
        if (fresh) build();
        if (node) targetState.openFrom(node.id);
        if (timer === null) timer = setInterval(tick, REFRESH_MS);
        redraw();
        if (fresh) {
            if (openOptions.besideRect && placeBeside(openOptions.besideRect)) {
                movedByUser = true;
                // 本文を読み込んで背が伸びると、開いた時の位置のままでは下端が画面から出る。読込の間は横に
                // 置き直し（上端はそろえたまま、下が出る分だけ上へ）、左右に入らなくなれば中央に置く
                const besideRect = openOptions.besideRect;
                recenterWhileLoading(() => { if (!placeBeside(besideRect)) center(); });
            } else {
                center();
                recenterWhileLoading();
            }
        }
        selectOnCanvas();
    }

    function close() {
        if (timer !== null) clearInterval(timer);
        timer = null;
        win?.remove();
        win = null;
        body = null;
        // A closed
        // window keeps no detached DOM and no node. The next open builds again.
        titleNode = null;
        targetSelect = null;
        targetLabel = null;
        scaleLabel = null;
        scaleSelect = null;
        closeButton = null;
        helpButton = null;
        renderedTarget = null;
        lastListKey = "";
        stopRecentering();
        movedByUser = false;
        unsubscribeScale?.();
        unsubscribeScale = null;
        openRefreshers.delete(redraw);
        // The window's own sync state goes too, whichever way it was closed.
        options.onClose?.();
    }

    return {
        open,
        close,
        redraw,
        isOpen: () => win !== null,
        get language() { return language(); },
        get targetId() { return targetState.targetId; },
    };
}

// 倍率の選択欄の見出し。各ウインドウの辞書に足さずに済むよう外枠で持つ
const SCALE_LABELS = Object.freeze({
    en: { scale: "Text size", help: "Help" },
    ja: { scale: "文字の大きさ", help: "Help" },
    "zh-CN": { scale: "文字大小", help: "Help" },
    "zh-TW": { scale: "文字大小", help: "Help" },
});
