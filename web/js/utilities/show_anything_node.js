// Ayaori Show Anythingのノード。
//
// 表示欄（show_value_display）は置いた時から空の欄を出す。伸び縮みする欄の部品（shared/node_layout.js）で、
// 実行の結果でノードの大きさを変えない。
// 表示だけで、読むだけ、保存しない。文字は橙の太字 monospace（旧版の見た目のまま）。
//
// ComfyUIのappをimportしない。必要なものは installShowAnythingNode の deps で受け取る
// （Nodeのtestから偽のノードへ当てるため）。

import { makeFlexible } from "../shared/node_layout.js";
import { DISPLAY_COLORS } from "../shared/node_status.js";

export const DISPLAY_NAME = "show_value_display";
// 最小の高さ（実機で決めた値）
export const SHOW_ANYTHING_MIN_HEIGHT = 60;

function styleDisplay(inputEl) {
    inputEl.readOnly = true;
    const style = inputEl.style;
    if (!style) return;
    style.opacity = 0.9;
    style.backgroundColor = DISPLAY_COLORS.background;
    style.color = DISPLAY_COLORS.text; // Orange text
    style.fontSize = "13px";
    style.fontWeight = "bold";
    style.fontFamily = "monospace";
    style.resize = "none";
    style.overflow = "auto";
}

// 表示欄は1つのノードに1つ。あれば使い、無ければ作る
function ensureDisplay(node, deps) {
    const existing = (node.widgets || []).find(w => w.name === DISPLAY_NAME);
    if (existing) return existing;
    const widget = deps.createTextWidget(node, DISPLAY_NAME);
    if (!widget) return null;
    widget.serialize = false;
    if (widget.options) widget.options.serialize = false;
    if (widget.inputEl) styleDisplay(widget.inputEl);
    makeFlexible(widget, { minHeight: SHOW_ANYTHING_MIN_HEIGHT });
    return widget;
}

// deps = {app, createTextWidget}（createTextWidget(node, name) は multiline の STRING widget を作って返す）
export function installShowAnythingNode(nodeType, deps) {
    const proto = nodeType.prototype;

    const originalCreated = proto.onNodeCreated;
    proto.onNodeCreated = function () {
        const result = originalCreated ? originalCreated.apply(this, arguments) : undefined;
        ensureDisplay(this, deps);
        return result;
    };

    const originalExecuted = proto.onExecuted;
    proto.onExecuted = function (message) {
        const result = originalExecuted ? originalExecuted.apply(this, arguments) : undefined;
        if (message?.text?.length > 0) {
            const widget = ensureDisplay(this, deps);
            if (widget) {
                const text = message.text[0];
                widget.value = text;
                if (widget.inputEl) widget.inputEl.value = text;
                // ノードの大きさは変えない。描き直しだけを頼む
                (this.graph || deps.app?.graph)?.setDirtyCanvas?.(true, false);
            }
        }
        return result;
    };
}
