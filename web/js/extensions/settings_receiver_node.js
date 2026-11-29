// Ayaori Settings Receiverの画面: 値を選ぶ欄（select_N）とピン（value_N）の組の出し入れ。
//
// Python側は17組を先に宣言している（ComfyUIは出力の数を先に決める必要がある）。画面では、作った時は1組だけを
// 見せ、末尾に空き欄（(none)）を1つ保つ。最後の組で値を選ぶと次の組を1つ出し（17組まで）、末尾に (none) の組が
// 2つ以上並べば、1つになるまで線の無い組を末尾から隠す。途中の組は (none) にしても隠さない（番号がずれると、
// つないだ線が別の値を指すため）。線をつなぐだけでは組を足さない。選んだ値は線を外しても残す。
// ピンは末尾からだけ外す・足すので、つながっているピンの番号と select_N の番号は常に一致する。ピンの表示名は
// 選んだ値の名前（未選択なら value_N）。ノードは組が増えた時に伸ばすだけで、隠しても縮めない。
//
// 直すのは、作った時、出力の線をつないだ・外した時、値を選んだ時、workflowを開いた時・複製や貼り付けをした時
// （onConfigure で、保存された組の数に戻して表示名と隠す欄を計算し直す。最後の組に値があれば空き欄を1つ足す）。
//
// 読込では、frontend が保存されたピンを戻した後、欄の値を戻す前に、入力と出力の線ごとに onConnectionsChange を
// 呼ぶ。その時点では欄が全部 (none) に見えるので、arrange が末尾の線の無い組を隠してしまう（線のある組は隠さない）。
// そのため onConfigure では、今のピンの数ではなく保存されたピンの数（info.outputs）から組を戻す。
//
// import すると拡張を登録する（register.js から読み込む）。

import { app } from "../../../../scripts/app.js";
import { addGapBefore, hideWidget, showWidget } from "../shared/node_layout.js";

const NODE_CLASS = "AyaoriSettingsReceiver";
export const MAX_PAIRS = 17;
const NONE = "(none)";
const PIN_TYPE = "*";

const selectOf = (node, i) => (node?.widgets || []).find(w => w?.name === `select_${i}`);

function setHidden(w, hidden) {
    if (!w) return;
    if (hidden) hideWidget(w);
    else showWidget(w);
}

// 組を count 個にそろえ、表示名と隠す欄を直す
function showPairs(node, count) {
    const target = Math.max(1, Math.min(MAX_PAIRS, count));
    const outputs = node.outputs || (node.outputs = []);
    while (outputs.length > target) {
        const slot = outputs.length - 1;
        if (typeof node.removeOutput === "function") node.removeOutput(slot);
        else outputs.pop();
    }
    while (outputs.length < target) {
        const name = `value_${outputs.length + 1}`;
        if (typeof node.addOutput === "function") node.addOutput(name, PIN_TYPE);
        else outputs.push({ name, type: PIN_TYPE, links: [] });
    }
    for (let i = 1; i <= MAX_PAIRS; i++) setHidden(selectOf(node, i), i > target);
    outputs.forEach((output, index) => {
        const value = selectOf(node, index + 1)?.value;
        output.label = value && value !== NONE ? value : `value_${index + 1}`;
    });
    node.graph?.setDirtyCanvas?.(true, false);
}

// 見えている組が収まる高さ。幅は変えない。onlyGrow なら今より高い時だけ変える（縮めない）
function fitHeight(node, onlyGrow) {
    if (!node.size || typeof node.computeSize !== "function" || typeof node.setSize !== "function") return;
    const height = Number(node.computeSize()?.[1]);
    if (!Number.isFinite(height) || height <= 0) return;
    if (onlyGrow && node.size[1] >= height) return;
    node.setSize([node.size[0], height]);
}

const linked = output => Array.isArray(output?.links) && output.links.length > 0;
const chosen = (node, i) => {
    const value = selectOf(node, i)?.value;
    return value != null && value !== NONE;
};

// 末尾に空き欄を1つ保つ。addOnChoice（値を選んだ時）なら、最後の組に値があれば1組足す。
// 末尾の (none) が2つ以上なら、線の無い組を末尾から隠す（最後の組に線があればそこで止める）。
// frontend の addOutput もノードを伸ばすが、それは新しい欄を見せる前なので欄1つ分溢れる。欄を見せた後に伸ばし直す
// （使う人が組を足して伸ばしている扱い。隠しても縮めない）
function arrange(node, addOnChoice) {
    const before = (node.outputs || []).length;
    let count = Math.max(1, before);
    if (addOnChoice && count < MAX_PAIRS && chosen(node, count)) {
        count += 1;
        const added = selectOf(node, count);
        if (added) added.value = NONE;    // 隠していた欄に古い値が残っていても空き欄として出す
    }
    while (count > 1 && !chosen(node, count) && !chosen(node, count - 1) && !linked(node.outputs?.[count - 1])) count -= 1;
    showPairs(node, count);
    if ((node.outputs || []).length > before) fitHeight(node, true);
}

// workflowを開いた時・複製や貼り付けをした時。保存されたピンの数（無ければ今の数）の組を戻し、最後の組に値が
// あれば空き欄を1つ足す（空き欄の無い保存も、読み込めば項目を足せる形に戻る）。
// 大きさは frontend が保存の大きさを入れた後なので、ピンを戻す addOutput が広げた幅と高さを元に戻す。空き欄を
// 足した時だけ、幅はそのままで、足した組が収まるまで高さを伸ばす（値を選んで組が増えた時と同じく縮めない）
function restorePairs(node, info) {
    const saved = Array.isArray(info?.outputs) && info.outputs.length ? info.outputs.length : (node.outputs || []).length;
    let count = Math.max(1, Math.min(MAX_PAIRS, saved));
    let added = false;
    if (count < MAX_PAIRS && chosen(node, count)) {
        count += 1;
        added = true;
        const empty = selectOf(node, count);
        if (empty) empty.value = NONE;    // 隠れていた欄に古い値が残っていても空き欄として出す
    }
    const size = Array.isArray(node.size) ? [node.size[0], node.size[1]] : null;
    showPairs(node, count);
    if (size && typeof node.setSize === "function") node.setSize(size);
    if (added) fitHeight(node, true);
}

function safely(fn, node) {
    try { fn(node); }
    catch (error) { console.warn("[Ayaori] Settings Receiver pins update failed", error); }
}

export function installSettingsReceiverNode(nodeType) {
    const proto = nodeType.prototype;
    const created = proto.onNodeCreated;
    proto.onNodeCreated = function () {
        const result = created ? created.apply(this, arguments) : undefined;
        const node = this;
        for (let i = 1; i <= MAX_PAIRS; i++) {
            const w = selectOf(node, i);
            if (!w) continue;
            const callback = w.callback;
            w.callback = function () {
                const out = callback ? callback.apply(this, arguments) : undefined;
                safely(n => arrange(n, true), node);
                return out;
            };
        }
        // canvas表示では出力pinの列と最初の欄の間に余白を置く（ほかのAyaoriのノードと同じ。Vue表示では置かない）
        safely(n => addGapBefore(n, selectOf(n, 1), { app }), node);
        safely(n => showPairs(n, 1), node);
        // frontend は17組を見せた状態で大きさを決めるので、新しく置いた時だけ見えている1組の高さにする。
        // workflowの読込では、この後に frontend が保存した大きさを入れる（onConfigure では大きさを変えない）
        safely(n => fitHeight(n, false), node);
        return result;
    };
    const connections = proto.onConnectionsChange;
    proto.onConnectionsChange = function () {
        const result = connections ? connections.apply(this, arguments) : undefined;
        safely(n => arrange(n, false), this);
        return result;
    };
    const configure = proto.onConfigure;
    proto.onConfigure = function (info) {
        const result = configure ? configure.apply(this, arguments) : undefined;
        safely(n => restorePairs(n, info), this);
        return result;
    };
}

app.registerExtension({
    name: "Ayaori.SettingsReceiver",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData?.name === NODE_CLASS) installSettingsReceiverNode(nodeType);
    },
});
