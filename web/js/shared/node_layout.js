// ノード上の伸び縮みする欄の共通部品。
//
// ノードの大きさは使う人が決め、Ayaoriは変えない。高さを持つ欄（status欄、入力欄、thumbnailの表示域等）は
// 最小と最大の高さだけを持ち、ノードの余った高さはfrontendが伸び縮みする欄に分ける。
// frontend 1.55 は computeSize を持つ DOM widget を固定の高さとして並べ、持たないものだけに余りを分ける
// （ComfyUI標準の CLIPTextEncode の入力欄と同じ。実機の測定）ので、computeSize は消す。
// ComfyUIのappをimportしない。

export function makeFlexible(widget, { minHeight, maxHeight } = {}) {
    if (!widget) return widget;
    delete widget.computeSize;
    if (widget.computeSize !== undefined) widget.computeSize = undefined;   // prototype 側にある場合
    if (!widget.options) widget.options = {};
    const min = Number(minHeight);
    if (Number.isFinite(min)) widget.options.getMinHeight = () => min;
    const max = Number(maxHeight);
    if (maxHeight !== undefined && Number.isFinite(max)) widget.options.getMaxHeight = () => max;
    return widget;
}

// ── 欄の見出し ──
// 欄の左上に描く緑の太字の見出し（Ayaori Prompt Serverの入力欄、Ayaori Control Centerの箱）。文言は英語で固定し、
// 言語の設定によらない（ノードの欄の名前と同じく英語）。見出しの分だけ要素の上に内側の余白を取り、中身と重ねない
export const SECTION_LABEL_HEIGHT = 22;

export function sectionLabelImage(label) {
    const svg = "<svg xmlns='http://www.w3.org/2000/svg' width='250' height='20'>"
        + "<text x='4' y='14' fill='%2333ee66' font-family='sans-serif' font-size='10px' "
        + `font-weight='bold'>${label}</text></svg>`;
    return `url("data:image/svg+xml;utf8,${svg}")`;
}

export function applySectionLabel(element, label) {
    if (!element || !element.style) return false;
    element.style.paddingTop = `${SECTION_LABEL_HEIGHT}px`;
    element.style.boxSizing = "border-box";
    element.style.backgroundImage = sectionLabelImage(label);
    element.style.backgroundRepeat = "no-repeat";
    element.style.backgroundPosition = "left 2px top 2px";
    return true;
}

// ── 余白 ──
// canvas表示では出力pinの列と最初のwidget、ボタンの前に少し間を空ける。canvas表示だけの表示用のwidget
// （type "ayaori_gap"、保存しない）を対象の直前に置く。Vue表示（Nodes 2.0）は自分で間を取るので置かない。
// Vue表示かどうかはノードを作った時の設定（Comfy.VueNodes.Enabled）で決める。

export const GAP_TYPE = "ayaori_gap";
export const GAP_HEIGHT = 8;

export function vueNodesEnabled(app) {
    try {
        const value = app?.extensionManager?.setting?.get?.("Comfy.VueNodes.Enabled")
            ?? app?.ui?.settings?.getSettingValue?.("Comfy.VueNodes.Enabled");
        return value === true;
    } catch (_) {
        return false;
    }
}

// ── Vue表示の余りの配り方 ──
// Vue表示（frontend 1.57）は、computeLayoutSize を持つ欄の行にノードの余りの高さを均等に配る。中身の伸びない欄
// （status欄等）に余りが入ると隙間になるので、Vue表示の時は主な欄以外の computeLayoutSize を外す。frontend は欄の
// 登録時（描く前）に一度だけ読むので、欄を作った処理の中で外す。computeLayoutSize は frontend の prototype に
// あるので、自分の持ち物を undefined で上書きして隠す（delete では消えない）。canvas表示は毎回読むので外さない。
// Vue表示かどうかは外す時の設定で決め、後で設定が変わっても戻さない（表示の切替え直後の崩れは許容）。
// ComfyUIのappをimportしないので、appを持つ入口（shared/node_colors.js）が setLayoutApp で一度登録する
// （appを渡さない呼び出し、status欄の部品のため）。

let layoutApp = null;

export function setLayoutApp(app) {
    layoutApp = app || null;
}

// Vue表示なら widget の computeLayoutSize を外す（余りを受け取らない欄にする）。widget を返す
export function excludeFromVueSpare(widget, app) {
    if (widget && vueNodesEnabled(app ?? layoutApp)) widget.computeLayoutSize = undefined;
    return widget;
}

// Vue表示（frontend 1.59.6）は伸び縮みする欄の行を auto にするだけで getMinHeight を読まず、中身に最小の無い欄
// （thumbnail の入れ物は height 100%）は縮めると行ごとつぶれる（実機で15pxまで縮んだ）。
// Vue表示の時だけ、入れ物の要素に min-height を付けて止める。従来表示は frontend が欄の高さを決めて外側に余白を取る
// ので付けない（付けると下の欄に重なる）。Vue表示かどうかは作った時の設定で決める（excludeFromVueSpare と同じ）。
// ノードの大きさは変えない
export function holdMinHeightInVue(widget, minHeight, app) {
    const element = widget?.element;
    if (element?.style && vueNodesEnabled(app ?? layoutApp)) element.style.minHeight = `${minHeight}px`;
    return widget;
}

// target の直前に余白を置く。Vue表示、target が無い時は何もしない。置いた widget を返す
export function addGapBefore(node, target, { app, height = GAP_HEIGHT } = {}) {
    if (!node || !Array.isArray(node.widgets) || !target || vueNodesEnabled(app)) return null;
    node.ayaoriGapCount = (node.ayaoriGapCount || 0) + 1;
    const gap = {
        type: GAP_TYPE,
        name: `ayaori_gap_${node.ayaoriGapCount}`,
        value: null,
        serialize: false,
        options: { serialize: false },
        draw() {},
        mouse() { return false; },
        computeSize(width) { return [Number(width) || 0, height]; },
    };
    // frontend は種類の分からない widget をそのまま使う（addCustomWidget）。無い環境では並びへ直接入れる
    let widget = gap;
    if (typeof node.addCustomWidget === "function") widget = node.addCustomWidget(gap) || gap;
    else node.widgets.push(gap);
    widget.serialize = false;
    const list = node.widgets;
    const at = list.indexOf(widget);
    if (at >= 0) list.splice(at, 1);
    const index = list.indexOf(target);
    list.splice(index >= 0 ? index : list.length, 0, widget);
    return widget;
}

// 欄を隠す（値と保存の位置は残す）。canvas表示は hidden と高さ、DOMの欄・入力欄は要素の display で消す。
// Ayaori Control Center・Ayaori Profile Selector・Ayaori Prompt Server と node_status.js に
// 同じ写しがあったのを、ここへまとめた（frontendの変更への追従を1か所にするため）
export function hideWidget(widget) {
    widget.hidden = true;
    if (widget.options) widget.options.hidden = true;
    widget.computeSize = () => [0, -4];
    const element = widget.inputEl || widget.element;
    if (element && element.style) element.style.display = "none";
}

// hideWidget で隠した widget を見せ直す（Ayaori Settings Receiverの組のように、隠したり見せたりする欄）。
// hideWidget が付けた computeSize を外して、widget の種類の既定の高さに戻す
export function showWidget(widget) {
    widget.hidden = false;
    if (widget.options) widget.options.hidden = false;
    if (Object.prototype.hasOwnProperty.call(widget, "computeSize")) delete widget.computeSize;
    const element = widget.inputEl || widget.element;
    if (element && element.style) element.style.display = "";
}

// 隠していない最初のwidget（余白を置く対象）
export function firstVisibleWidget(node) {
    return (node?.widgets || []).find(w => w && !w.hidden && !w.options?.hidden && w.type !== GAP_TYPE) || null;
}
