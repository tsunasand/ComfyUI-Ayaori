// ノード上のstatus欄の共通部品。
//
// 左寄せで、ノードの幅で折り返す。マウスを乗せると全文を出す。
// status欄は伸び縮みする欄（最小 STATUS_MIN_LINES 行、最大 STATUS_MAX_LINES 行）。ノードの
// 大きさは使う人が決め、statusの中身が変わってもノードの大きさは変えない。
// 見える行数はfrontendが欄に割り当てた高さ（widget.computedHeight）から決め、
// 収まらない分は最後に見えている行の末尾を「…」にする。
// DOM widget なので canvas表示とVue表示のどちらでも動く。workflowへは保存しない。
// ComfyUIのappをimportしない。

import { excludeFromVueSpare, hideWidget, makeFlexible } from "./node_layout.js";

// 最小の行数は実機で3行に決めた（2行では止まった理由が読めず、マウスを乗せないと分からなかった）
export const STATUS_MIN_LINES = 3;
export const STATUS_MAX_LINES = 6;
export const STATUS_PADDING = 6;
export const STATUS_LINE_HEIGHT = 15;
// ノード上の表示欄（status欄、Show Anythingの表示欄、Ayaori Profile Managerのprofile情報・接続図・要約）の色。
// 色の値はここだけに書き、各欄はこれを読む（2026-11-28、欄ごとに値が違っていたのを揃えた）。
// 文字: 状態を出す欄は橙。文字の多い情報欄（Managerのprofile情報）は読みやすい灰
export const DISPLAY_COLORS = Object.freeze({
    text: "#FF9800",
    background: "rgba(0,0,0,0.4)",
    infoText: "#ccc",
});
const STATUS_FONT = "bold 11px monospace";
const ELLIPSIS = "…";

// 外周の余白と欄の内側の余白を左右から引いた、文字を置ける幅
export function statusTextWidth(nodeWidth) {
    return Math.max(0, Number(nodeWidth) || 0) - 4 * STATUS_PADDING;
}

let measureContext;
export function defaultMeasure(text) {
    if (measureContext === undefined) {
        try {
            const canvas = globalThis.document?.createElement?.("canvas");
            measureContext = canvas?.getContext?.("2d") || null;
            if (measureContext) measureContext.font = STATUS_FONT;
        } catch (_) {
            measureContext = null;
        }
    }
    return measureContext ? measureContext.measureText(String(text)).width : String(text).length * 7;
}

// 幅に収まる最長の先頭部分（1文字も入らなくても1文字は取る）
function fittingPrefix(text, width, measure) {
    let end = text.length;
    while (end > 1 && measure(text.slice(0, end)) > width) end--;
    return text.slice(0, Math.max(1, end));
}

function wrapParagraph(paragraph, width, measure) {
    const lines = [];
    let line = null;
    const pushWord = (word) => {
        let rest = word;
        while (measure(rest) > width && rest.length > 1) {
            const head = fittingPrefix(rest, width, measure);
            lines.push(head);
            rest = rest.slice(head.length);
        }
        line = rest;
    };
    for (const word of paragraph.split(" ")) {
        if (line === null) {
            pushWord(word);
            continue;
        }
        const candidate = `${line} ${word}`;
        if (measure(candidate) <= width) {
            line = candidate;
        } else {
            lines.push(line);
            pushWord(word);
        }
    }
    if (line !== null) lines.push(line);
    return lines;
}

export function layoutStatusText(text, { width, measure = defaultMeasure, maxLines = STATUS_MAX_LINES } = {}) {
    const source = String(text ?? "");
    if (source === "") return { lines: [], truncated: false };
    const limit = Number.isFinite(maxLines) && maxLines >= 1 ? Math.floor(maxLines) : STATUS_MAX_LINES;
    const lines = [];
    for (const paragraph of source.replace(/\r\n?/g, "\n").split("\n")) {
        lines.push(...wrapParagraph(paragraph, width, measure));
    }
    if (lines.length <= limit) return { lines, truncated: false };
    const kept = lines.slice(0, limit);
    let last = kept[limit - 1];
    while (last.length > 0 && measure(last + ELLIPSIS) > width) last = last.slice(0, -1);
    kept[limit - 1] = last + ELLIPSIS;
    return { lines: kept, truncated: true };
}

// frontendが欄に割り当てた高さ（widget の上下の margin を含む）から、見える行数。
// 高さが分からない時（まだ並べていない、Vue表示等）は最小の行数
export function statusVisibleLines(computedHeight, margin) {
    const height = Number(computedHeight);
    if (!Number.isFinite(height)) return STATUS_MIN_LINES;
    const outer = Number.isFinite(Number(margin)) ? Number(margin) : STATUS_PADDING;
    const lines = Math.floor((height - 2 * outer - 2 * STATUS_PADDING) / STATUS_LINE_HEIGHT);
    return Math.min(STATUS_MAX_LINES, Math.max(STATUS_MIN_LINES, lines));
}

export function statusHeight(lineCount) {
    return 2 * STATUS_PADDING + Math.max(1, lineCount) * STATUS_LINE_HEIGHT;
}

// 実行がそのノードで止まった時、止まった理由をそのノードのstatus欄に出す。ComfyUIは止まった理由を
// 画面の通知（「View details」の先）にしか出さず、status欄には前の結果（保存の結果等）が残って紛らわしいため
// （実機で判明）。api の execution_error（detail.node_id、detail.exception_message）を受ける
const errorHandlers = new Map();   // node -> 文を受け取る関数
const listenedApis = new WeakSet();

export function showExecutionErrors(api, node, show) {
    if (!api || typeof api.addEventListener !== "function" || !node || typeof show !== "function") return;
    errorHandlers.set(node, show);
    if (!listenedApis.has(api)) {
        listenedApis.add(api);
        api.addEventListener("execution_error", (event) => {
            const detail = event?.detail || {};
            for (const [target, handler] of errorHandlers) {
                if (String(target.id) !== String(detail.node_id)) continue;
                try { handler(String(detail.exception_message ?? "")); }
                catch (error) { console.warn("[Ayaori] status update failed", error); }
            }
        });
    }
    // 消されたノードは覚えない
    const originalRemoved = node.onRemoved;
    node.onRemoved = function () {
        errorHandlers.delete(this);
        return originalRemoved ? originalRemoved.apply(this, arguments) : undefined;
    };
}

// ノードの大きさが変わった時に並べ直す。onResize は1つのノードに1回だけ包む。
// frontendが欄の高さ（computedHeight）を決めるのは描画の時なので、描画の時にも高さが変わっていれば並べ直す
function hookResize(node) {
    if (node.ayaoriStatusViews) return;
    node.ayaoriStatusViews = [];
    const original = node.onResize;
    node.onResize = function () {
        const result = original ? original.apply(this, arguments) : undefined;
        for (const view of this.ayaoriStatusViews || []) view.relayout();
        return result;
    };
    const originalDraw = node.onDrawForeground;
    node.onDrawForeground = function () {
        const result = originalDraw ? originalDraw.apply(this, arguments) : undefined;
        for (const view of this.ayaoriStatusViews || []) view.followHeight();
        return result;
    };
}

// status欄の DOM widget を足す
// doc はノードの処理が deps で受け取った document（無ければ globalThis.document）
export function attachStatus(node, { name = "ayaori_status", color = DISPLAY_COLORS.text, doc = globalThis.document } = {}) {
    const element = doc.createElement("div");
    element.setAttribute("data-ayaori", "status");
    const style = element.style;
    style.fontFamily = "monospace";
    style.fontSize = "11px";
    style.fontWeight = "bold";
    style.lineHeight = `${STATUS_LINE_HEIGHT}px`;
    style.color = color;
    style.backgroundColor = DISPLAY_COLORS.background;
    style.textAlign = "left";
    style.whiteSpace = "pre";
    style.overflow = "hidden";
    // 外周の余白は DOM widget の margin で取る（左右の内側の余白は widget を作った後に決める）
    style.margin = "0";
    // Vue表示（Nodes 2.0）では DOM widget の入れ物が子を flex: 1 で伸ばすため、欄がノードの余りの高さまで
    // 伸びる。伸び縮みさせず、高さは下の style.height と maxHeight で決める（実機確認で判明）
    style.flex = "0 0 auto";
    style.boxSizing = "border-box";
    style.boxSizing = "border-box";
    style.borderRadius = "4px";

    let full = "";
    let lines = [];
    // frontendのDOM widgetは、widgetとして取った高さの上下左右に margin（frontend 1.55では10px、書換え不可）を
    // 取って要素を置く。widgetとして取る高さを「欄の高さ + 上下の margin」にし、欄の上下にその分の隙間を残す
    // （欄の下端がノードの下端や次のwidgetに付かないように。実機確認で指摘、内蔵ブラウザで
    // 要素の位置が widget の y + margin になることを確かめた）。margin は widget を作った後に読む
    let outer = STATUS_PADDING;
    // 伸び縮みする欄。最小 STATUS_MIN_LINES 行、最大 STATUS_MAX_LINES 行の高さ（上下の margin を含む）を
    // options で返し、computeSize は持たない（node_layout.js）。ノードの大きさは変えない
    const widget = node.addDOMWidget(name, "ayaori_status", element, {
        serialize: false,
        getMinHeight: () => statusHeight(STATUS_MIN_LINES) + 2 * outer,
        getMaxHeight: () => statusHeight(STATUS_MAX_LINES) + 2 * outer,
    });
    if (widget) {
        widget.serialize = false;
        makeFlexible(widget, {});
        // 以前は Vue表示で欄がノードの余りまで伸びたため computeLayoutSize を消していた。伸び縮みする欄に
        // したので、frontendの DOM widget が持つ computeLayoutSize（options の getMinHeight・getMaxHeight を読む）を
        // そのまま使う。消すと canvas表示で並べる時に普通のwidgetの高さしか取られず、欄が次のボタンに重なる
        // （実機で判明）
        if (Object.prototype.hasOwnProperty.call(widget, "computeLayoutSize")
                && widget.computeLayoutSize === undefined) {
            delete widget.computeLayoutSize;
        }
        // Vue表示ではノードの余りを受け取らない（frontend の computeLayoutSize を隠す。canvas表示はそのまま）。
        // 実行の後に足すstatus欄も、足した直後（描く前）なら間に合う（実機で確認）
        excludeFromVueSpare(widget);
        // Vue表示は widget を足した時点で行の扱いを決めるので、同じ位置に入れ直して決め直させる
        // （実行の後に足すノード、Ayaori List 等のため）
        // 注記: frontend 1.57.6では、並びの中で入れ直しても行の扱いは決め直されない。害は無いので残す
        const index = node.widgets?.indexOf(widget) ?? -1;
        if (index >= 0) {
            node.widgets.splice(index, 1);
            node.widgets.splice(index, 0, widget);
        }
    }
    // frontendのDOM widgetは左右に margin（frontend 1.55では10px、書換え不可）を取って置く。左右の内側の余白を
    // その分だけ減らし、文字を置ける幅を statusTextWidth（ノードの幅 − 4 × STATUS_PADDING）と一致させる
    // （実機確認で判明）
    const margin = Number(widget?.margin);
    if (Number.isFinite(margin) && margin >= 0) outer = margin;
    const inner = Math.max(0, 2 * STATUS_PADDING - outer);
    style.padding = `${STATUS_PADDING}px ${inner}px`;

    let laidOutFor;
    const view = {
        element,
        widget,
        getText: () => full,
        relayout() {
            // Vue表示（Nodes 2.0）では frontend が computedHeight を入れないので、最小の行数で表示する。
            // 行の実際の高さに合わせる形は、欄を高くすると Vue が行をさらに高くして互いに伸び続けたため採らない
            // （実機で確かめた）
            const allotted = widget?.computedHeight;
            laidOutFor = allotted;
            const visible = statusVisibleLines(allotted, outer);
            lines = layoutStatusText(full, { width: statusTextWidth(node.size?.[0]), measure: defaultMeasure,
                                             maxLines: visible }).lines;
            element.textContent = lines.join("\n");
            element.title = full;
            // 欄は割り当てられた高さ（見える行数の分）を埋める。ノードの大きさには触らない
            const boxHeight = statusHeight(visible);
            element.style.height = `${boxHeight}px`;
            element.style.maxHeight = `${boxHeight}px`;
        },
        // 描画の時に、割り当てられた高さが前回と違えば並べ直す
        followHeight() {
            if (widget && widget.computedHeight !== laidOutFor) view.relayout();
        },
        setText(text) {
            full = String(text ?? "");
            view.relayout();
            node.setDirtyCanvas?.(true, false);
        },
    };
    hookResize(node);
    node.ayaoriStatusViews.push(view);
    return view;
}

// 値を持つ status widget（display_status 等）を隠し、その値をstatus欄に出す。値と保存の位置は変えない。
// 値の書込みはどの経路（実行結果、backendのpush、workflowの読込）でも status欄へ届くよう、value を包む
export function bindStatusWidget(node, widget, { color, doc } = {}) {
    if (!node || !widget) return null;
    if (widget.ayaoriStatusView) return widget.ayaoriStatusView;
    hideWidget(widget);
    const view = attachStatus(node, { name: `${widget.name}_view`,
                                      ...(color ? { color } : {}), ...(doc ? { doc } : {}) });
    let descriptor = null;
    for (let o = widget; o && !descriptor; o = Object.getPrototypeOf(o)) {
        descriptor = Object.getOwnPropertyDescriptor(o, "value");
    }
    if (descriptor && (descriptor.get || descriptor.set)) {
        Object.defineProperty(widget, "value", {
            configurable: true, enumerable: true,
            get() { return descriptor.get ? descriptor.get.call(this) : undefined; },
            set(next) { descriptor.set?.call(this, next); view.setText(this.value); },
        });
    } else {
        let current = widget.value;
        Object.defineProperty(widget, "value", {
            configurable: true, enumerable: true,
            get() { return current; },
            set(next) { current = next; view.setText(next); },
        });
    }
    widget.ayaoriStatusView = view;
    view.setText(widget.value);
    return view;
}

// 以前は部品のファイル（エラー文と共用）にあった（status欄の部品なのでこのfileへ移した）。
// node を渡すと、widget を隠して共通のstatus欄（このfileの bindStatusWidget）にその値を出す。
// node が無い呼出しだけ、従来の1行の描画を使う
export function setupStatusWidget(widget, color, node, doc) {
    if (node) {
        bindStatusWidget(node, widget, { ...(color ? { color } : {}), ...(doc ? { doc } : {}) });
        return;
    }
    widget.disabled = true;
    widget.mouse = function() { return true; };
    widget.callback = function() {};

    widget.draw = function(ctx, node, widget_width, y, H) {
        const prev_alpha = ctx.globalAlpha;
        ctx.globalAlpha = 1.0;

        ctx.fillStyle = DISPLAY_COLORS.background;
        ctx.fillRect(15, y, widget_width - 30, H);

        ctx.fillStyle = color || DISPLAY_COLORS.text;
        ctx.font = "bold 11px monospace";
        ctx.textAlign = "center";
        ctx.fillText(this.value || "", widget_width / 2, y + H / 2 + 4);

        ctx.globalAlpha = prev_alpha;
    };

    if (widget.inputEl) {
        // Force the input element to NOT be disabled to avoid browser's forced gray-out.
        // We make it read-only and disable pointer events to prevent any user interaction.
        widget.inputEl.disabled = false;
        widget.inputEl.readOnly = true;

        // Use setProperty with "important" to ensure styles override any ComfyUI/browser defaults
        const textColor = color || DISPLAY_COLORS.text;
        widget.inputEl.style.setProperty("opacity", "1.0", "important");
        widget.inputEl.style.setProperty("color", textColor, "important");
        widget.inputEl.style.setProperty("-webkit-text-fill-color", textColor, "important");
        widget.inputEl.style.setProperty("text-shadow", `0 0 0 ${textColor}`, "important");
        widget.inputEl.style.setProperty("background-color", DISPLAY_COLORS.background, "important");
        widget.inputEl.style.setProperty("text-align", "center", "important");
        widget.inputEl.style.setProperty("font-weight", "bold", "important");
        widget.inputEl.style.setProperty("font-size", "11px", "important");
        widget.inputEl.style.setProperty("font-family", "monospace", "important");
        widget.inputEl.style.setProperty("pointer-events", "none", "important");

        // Also add a listener to keep it disabled = false if ComfyUI attempts to disable it
        if (widget.inputEl._statusObserver) {
            widget.inputEl._statusObserver.disconnect();
        }
        const observer = new MutationObserver(() => {
            if (widget.inputEl.disabled) {
                widget.inputEl.disabled = false;
            }
        });
        observer.observe(widget.inputEl, { attributes: true, attributeFilter: ["disabled"] });
        widget.inputEl._statusObserver = observer; // Store reference
    }
}
