// Ayaori Profile Managerのpromptの入力元。backend の core/prompt_source.py の decide の写し。
//
// 入力元は server_prompt と positive_prompt のつながり方で決め、両方つながる時だけスイッチ（input_prompt_type）の
// 値で決める。PythonとJSの規則は同じにしておく。
//
// ComfyUIのappをimportしない。

import { inputConnected } from "../shared/graph_links.js";

// switchValue は true／false、線（配列。実行前に値が分からない）、値なし（undefined）。
// 両方つながる時、false だけが positive で、true・線・値なしは server（backend と同じ）
export function promptSource(serverLinked, positiveLinked, switchValue) {
    if (serverLinked && positiveLinked) return switchValue === false ? "positive" : "server";
    if (serverLinked) return "server";
    if (positiveLinked) return "positive";
    return "none";
}

// frontend が固定するスイッチの値。null は固定しない（両方つながる時。切り替えられ、値は変えない）
export function fixedSwitchValue(serverLinked, positiveLinked) {
    if (serverLinked && positiveLinked) return null;
    return Boolean(serverLinked);
}

// Managerのノードの今の判定。「つながる」は backend の PROMPT と同じ答えになるよう shared/graph_links.js でたどる。
// スイッチは input_prompt_type の入力（frontend 1.57 では widget の入力も node.inputs にある）に線があれば線
export function managerPromptState(node) {
    const server = inputConnected(node, "server_prompt");
    const positive = inputConnected(node, "positive_prompt");
    const switchInput = (node?.inputs || []).find(i => i?.name === "input_prompt_type");
    const wired = switchInput && switchInput.link !== null && switchInput.link !== undefined;
    const widget = (node?.widgets || []).find(w => w?.name === "input_prompt_type");
    const switchValue = wired ? [] : widget?.value;
    return { server, positive, source: promptSource(server, positive, switchValue),
             fixed: fixedSwitchValue(server, positive) };
}

export function managerPromptSource(node) {
    return managerPromptState(node).source;
}
