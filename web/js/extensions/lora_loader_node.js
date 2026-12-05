// Ayaori LoRA Loaderのノード。
//
// 実行の結果（当てたLoRAの数と、名前・強さの一覧）を共通のstatus欄（shared/node_status.js）に出す。
// Ayaori Control Centerのprofile情報には、Control Centerの外から足したLoRAは出ないので、
// 実際に当てたLoRAの全部はこの欄で見る。実行がこのノードで止まった時は、止まった理由を出す。
// status欄は置いた時に作る（実行の後に欄が増えて、ノードの中の並びが動かないように）。
// status欄は workflow にも queue の prompt にも保存しない。
//
// ComfyUIのappをimportしない。必要なものは installLoraLoaderNode の deps で受け取る
// （Nodeのtestから偽のノードへ当てるため）。

import { attachStatus, showExecutionErrors } from "../shared/node_status.js";

const STATUS_NAME = "loader_status";

function statusOf(node, deps) {
    if (!node.ayaoriLoaderStatus) node.ayaoriLoaderStatus = attachStatus(node, { name: STATUS_NAME, doc: deps.document });
    return node.ayaoriLoaderStatus;
}

function showStatus(node, deps, text) {
    statusOf(node, deps).setText(String(text ?? ""));
    node.graph?.setDirtyCanvas?.(true, true);
}

export function installLoraLoaderNode(nodeType, deps = {}) {
    const onNodeCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
        const result = onNodeCreated?.apply(this, arguments);
        statusOf(this, deps);
        showExecutionErrors(deps.api, this, (message) => showStatus(this, deps, message));
        return result;
    };

    // Python側は ui の text に、出力の info と同じ文を1つ入れて返す
    const onExecuted = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (message) {
        onExecuted?.apply(this, arguments);
        const text = message?.text?.[0];
        if (typeof text === "string") showStatus(this, deps, text);
    };
}
